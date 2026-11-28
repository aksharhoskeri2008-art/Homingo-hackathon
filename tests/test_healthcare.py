import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import generate_citizen_token
from app.db.seed import reset_database, seed_database
from app.db.session import async_session_maker
from app.main import app
from app.models.entities import (
    AppointmentEvent,
    AssistSession,
    Citizen,
    ConsentRecord,
    HealthcareFacility,
    HealthcareSlot,
)
from app.core.timezone import get_kolkata_tz
from app.services.healthcare_service import (
    book_appointment,
    list_slots,
    search_facilities,
)
from app.services.healthcare_slots import ensure_future_slots, format_slot_time_ist


def test_health_rules_structure_and_top_level_note() -> None:
    rules_file = Path(__file__).resolve().parent.parent / "app" / "rules" / "health_rules.json"
    assert rules_file.exists(), "app/rules/health_rules.json does not exist"

    with open(rules_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert "note" in data, "health_rules.json must contain a top-level 'note'"
    assert "demo" in data["note"].lower(), "note must mention demo values"

    schemes = data.get("schemes", [])
    assert len(schemes) == 1, "Expected 1 scheme in health_rules.json"
    scheme = schemes[0]
    assert scheme["code"] == "AYUSHMAN_LITE"
    assert scheme["domain"] == "health"
    assert set(scheme["required_docs"]) == {"aadhaar", "income"}


@pytest.mark.asyncio
async def test_ensure_future_slots_idempotency_and_timing() -> None:
    await seed_database()

    async with async_session_maker() as db:
        # First call: already seeded, may have slots
        count1 = await ensure_future_slots(db, days=7)
        assert count1 >= 0
        # Second call: must be idempotent and create 0 slots
        count2 = await ensure_future_slots(db, days=7)
        assert count2 == 0

        # Check all slots
        slots_res = await db.execute(select(HealthcareSlot))
        slots = slots_res.scalars().all()
        assert len(slots) > 0

        now_utc = datetime.now(timezone.utc)
        for s in slots:
            assert s.slot_time.tzinfo is not None
            assert s.slot_time > now_utc
            assert s.booked >= 0
            assert s.booked <= s.capacity

            ist_time = s.slot_time.astimezone(get_kolkata_tz())
            assert ist_time.hour in [9, 10, 11, 12, 14, 15, 16]
            assert ist_time.hour != 13

            # Format spoken string test
            spoken = format_slot_time_ist(s.slot_time)
            assert "at" in spoken
            assert any(m in spoken for m in ["AM", "PM"])


@pytest.mark.asyncio
async def test_search_facilities_ordering_and_next_available_slots() -> None:
    await seed_database()

    async with async_session_maker() as db:
        # Pincode 560001
        facilities = await search_facilities(db, pincode="560001", specialty="general_medicine", limit=10)
        assert len(facilities) >= 2

        # Pincode exact match must come first
        exact_matches = [f for f in facilities if f.pincode == "560001"]
        prefix_matches = [f for f in facilities if f.pincode != "560001" and f.pincode.startswith("560")]
        assert len(exact_matches) >= 1
        assert len(prefix_matches) >= 1

        # Check ordering: exact first
        first_fac = facilities[0]
        assert first_fac.pincode == "560001"

        # Check next_available_slots
        assert len(first_fac.next_available_slots) <= 3
        now_plus_30 = datetime.now(timezone.utc) + timedelta(minutes=30)
        for sl in first_fac.next_available_slots:
            assert sl.booked < sl.capacity
            slot_dt = sl.slot_time
            assert slot_dt > now_plus_30
            assert sl.slot_time_ist != ""


@pytest.mark.asyncio
async def test_list_slots_by_facility_specialty_and_date() -> None:
    await seed_database()

    async with async_session_maker() as db:
        fac_res = await db.execute(select(HealthcareFacility).limit(1))
        facility = fac_res.scalar_one()

        tomorrow_ist = (datetime.now(timezone.utc) + timedelta(days=1)).astimezone(get_kolkata_tz()).date()
        date_str = tomorrow_ist.isoformat()

        slots = await list_slots(db, facility_id=facility.id, specialty="general_medicine", date_str=date_str)
        assert len(slots) > 0
        for s in slots:
            assert s.specialty == "general_medicine"
            assert s.slot_time_ist.startswith(tomorrow_ist.strftime("%A"))


@pytest.mark.asyncio
async def test_book_appointment_success_and_concurrency_safe() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Search facility and get an available slot
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=general_medicine",
            headers={"X-Citizen-Token": aarav_token},
        )
        assert fac_res.status_code == 200
        facs = fac_res.json()
        assert len(facs) > 0
        target_slot = facs[0]["next_available_slots"][0]
        slot_id = target_slot["id"]

        # 2. Book appointment
        idem_key = "test-idem-key-123"
        book_res = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token, "Idempotency-Key": idem_key},
            json={
                "citizen_id": 1,
                "slot_id": slot_id,
                "specialty": "general_medicine",
                "health_scheme_applied": "CLIENT_INJECTED_SCHEME",  # Must be ignored
            },
        )
        assert book_res.status_code == 201
        data = book_res.json()
        ref_no = data["ref_no"]
        assert ref_no.startswith("APT-")
        assert data["status"] == "BOOKED"
        assert data["specialty"] == "general_medicine"
        # Aarav has verified income 1.2L <= 5L in Karnataka -> AYUSHMAN_LITE evaluated and auto-applied
        assert data["health_scheme_applied"] == "AYUSHMAN_LITE"

        # 3. Verify database state
        async with async_session_maker() as db:
            slot_res = await db.execute(select(HealthcareSlot).where(HealthcareSlot.id == slot_id))
            slot = slot_res.scalar_one()
            assert slot.booked == 1

            event_res = await db.execute(
                select(AppointmentEvent).where(AppointmentEvent.appointment_id == data["id"])
            )
            event = event_res.scalar_one()
            assert event.action == "BOOKED"
            assert event.actor == "citizen"

        # 4. Idempotency key replay returns the exact same appointment
        idem_key = "test-idem-key-123"
        res_idem1 = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token, "Idempotency-Key": idem_key},
            json={
                "citizen_id": 1,
                "slot_id": slot_id,
                "specialty": "general_medicine",
            },
        )
        assert res_idem1.status_code == 201
        assert res_idem1.json()["ref_no"] == ref_no


@pytest.mark.asyncio
async def test_concurrent_bookings_last_capacity_race_condition() -> None:
    await seed_database()

    # Create a dedicated slot with capacity=1, booked=0
    slot_time = datetime.now(timezone.utc) + timedelta(days=2)
    async with async_session_maker() as db:
        fac = (await db.execute(select(HealthcareFacility).limit(1))).scalar_one()
        test_slot = HealthcareSlot(
            facility_id=fac.id,
            specialty="dental",
            slot_time=slot_time,
            capacity=1,
            booked=0,
        )
        db.add(test_slot)
        await db.commit()
        await db.refresh(test_slot)
        slot_id = test_slot.id

    # Citizen 1 and Citizen 2 attempt to book the exact same slot concurrently
    async def attempt_booking(citizen_id: int):
        async with async_session_maker() as db:
            cit = (await db.execute(select(Citizen).where(Citizen.id == citizen_id))).scalar_one()
            # Ensure consent
            cons = ConsentRecord(citizen_id=citizen_id, purpose="healthcare", evidence="test")
            db.add(cons)
            await db.commit()
            return await book_appointment(
                db=db,
                citizen=cit,
                slot_id=slot_id,
                specialty="dental",
                channel="assist",
            )

    results = await asyncio.gather(
        attempt_booking(1),
        attempt_booking(2),
        return_exceptions=True,
    )

    successes = [r for r in results if not isinstance(r, Exception)]
    failures = [r for r in results if isinstance(r, Exception)]

    assert len(successes) == 1, "Exactly one concurrent booking must succeed"
    assert len(failures) == 1, "The second concurrent booking must fail"
    from fastapi import HTTPException
    assert isinstance(failures[0], HTTPException)
    assert failures[0].status_code == 409
    assert failures[0].detail["code"] == "SLOT_FULL"

    # Verify database slot booked count is strictly 1 (not 2)
    async with async_session_maker() as db:
        slot = (await db.execute(select(HealthcareSlot).where(HealthcareSlot.id == slot_id))).scalar_one()
        assert slot.booked == 1


@pytest.mark.asyncio
async def test_past_or_too_soon_slot_returns_400() -> None:
    await seed_database()

    past_time = datetime.now(timezone.utc) - timedelta(hours=1)
    async with async_session_maker() as db:
        fac = (await db.execute(select(HealthcareFacility).limit(1))).scalar_one()
        past_slot = HealthcareSlot(
            facility_id=fac.id,
            specialty="eye",
            slot_time=past_time,
            capacity=2,
            booked=0,
        )
        db.add(past_slot)
        await db.commit()
        await db.refresh(past_slot)
        slot_id = past_slot.id

        cit = (await db.execute(select(Citizen).where(Citizen.id == 1))).scalar_one()
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await book_appointment(db, cit, slot_id, specialty="eye", channel="assist")
        assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_duplicate_booking_same_day_returns_409() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Get slots
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=dental",
            headers={"X-Citizen-Token": aarav_token},
        )
        slots = fac_res.json()[0]["next_available_slots"]
        slot1 = slots[0]["id"]
        slot2 = slots[1]["id"]

        # Book first slot
        res1 = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "slot_id": slot1, "specialty": "dental"},
        )
        assert res1.status_code == 201
        ref_no = res1.json()["ref_no"]

        # Attempt to book another dental slot on the same day -> 409 DUPLICATE_APPOINTMENT
        res2 = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "slot_id": slot2, "specialty": "dental"},
        )
        assert res2.status_code == 409
        data2 = res2.json()
        assert data2.get("code") == "DUPLICATE_APPOINTMENT"
        assert data2.get("ref_no") == ref_no


@pytest.mark.asyncio
async def test_cancellation_lifecycle_and_constraints() -> None:
    await reset_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Book appointment in future (> 2 hours)
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=eye",
            headers={"X-Citizen-Token": aarav_token},
        )
        fac_id = fac_res.json()[0]["id"]
        # Fetch slots and pick one at least 3 hours in the future
        slots_res = await client.get(
            f"/api/v1/healthcare/facilities/{fac_id}/slots?specialty=eye",
            headers={"X-Citizen-Token": aarav_token},
        )
        now_utc = datetime.now(timezone.utc)
        all_slots = slots_res.json()
        future_slots = [
            s for s in all_slots
            if datetime.fromisoformat(s["slot_time"]) > now_utc + timedelta(hours=3)
        ]
        slot_id = future_slots[0]["id"] if future_slots else all_slots[-1]["id"]

        book_res = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "slot_id": slot_id, "specialty": "eye"},
        )
        assert book_res.status_code == 201
        ref_no = book_res.json()["ref_no"]

        # 2. Cancel appointment
        cancel_res = await client.post(
            f"/api/v1/healthcare/appointments/{ref_no}/cancel",
            headers={"X-Citizen-Token": aarav_token},
        )
        assert cancel_res.status_code == 200
        canc_data = cancel_res.json()
        assert canc_data["status"] == "CANCELLED"
        assert canc_data["cancelled_at"] is not None

        # Slot capacity is restored
        async with async_session_maker() as db:
            slot = (await db.execute(select(HealthcareSlot).where(HealthcareSlot.id == slot_id))).scalar_one()
            assert slot.booked == 0

        # 3. Duplicate cancellation returns 409
        dup_cancel = await client.post(
            f"/api/v1/healthcare/appointments/{ref_no}/cancel",
            headers={"X-Citizen-Token": aarav_token},
        )
        assert dup_cancel.status_code == 409


@pytest.mark.asyncio
async def test_appointment_isolation_404_for_other_citizen() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)
    sunita_token = generate_citizen_token(citizen_id=2)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Aarav books appointment
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=pediatrics",
            headers={"X-Citizen-Token": aarav_token},
        )
        slot_id = fac_res.json()[0]["next_available_slots"][0]["id"]

        book_res = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "slot_id": slot_id, "specialty": "pediatrics"},
        )
        ref_no = book_res.json()["ref_no"]

        # Sunita attempts to GET Aarav's appointment -> 404
        get_res = await client.get(
            f"/api/v1/healthcare/appointments/{ref_no}",
            headers={"X-Citizen-Token": sunita_token},
        )
        assert get_res.status_code == 404

        # Sunita attempts to cancel Aarav's appointment -> 404
        canc_res = await client.post(
            f"/api/v1/healthcare/appointments/{ref_no}/cancel",
            headers={"X-Citizen-Token": sunita_token},
        )
        assert canc_res.status_code == 404


@pytest.mark.asyncio
async def test_officer_appointments_queue_and_stats() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)
    settings = get_settings()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Book an appointment
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=dental",
            headers={"X-Citizen-Token": aarav_token},
        )
        slot_id = fac_res.json()[0]["next_available_slots"][0]["id"]
        await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "slot_id": slot_id, "specialty": "dental"},
        )

        # Officer checks appointment queue
        off_res = await client.get(
            "/api/v1/officer/appointments",
            headers={"X-Officer-Key": settings.OFFICER_API_KEY},
        )
        assert off_res.status_code == 200
        off_data = off_res.json()
        assert off_data["total"] >= 1
        assert len(off_data["items"]) >= 1

        # Officer stats include appointment_counts
        stats_res = await client.get(
            "/api/v1/officer/stats",
            headers={"X-Officer-Key": settings.OFFICER_API_KEY},
        )
        assert stats_res.status_code == 200
        stats_data = stats_res.json()
        assert "appointment_counts" in stats_data
        assert stats_data["appointment_counts"].get("BOOKED", 0) >= 1


@pytest.mark.asyncio
async def test_assist_guided_doctor_booking_flow() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Turn 1: Trigger booking without specialty
        res1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "I want to see a doctor", "lang": "en"},
        )
        assert res1.status_code == 200
        data1 = res1.json()
        assert "specialty" in data1["reply"].lower() or "doctor" in data1["reply"].lower()
        sess_id = data1["session_id"]

        # Turn 2: Provide specialty ("eye")
        # Citizen profile has pincode 560001, so it automatically presents slots
        res2 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "eye", "lang": "en", "session_id": sess_id},
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert "1." in data2["reply"]
        assert "at" in data2["reply"]

        # Turn 3: Pick "second" slot
        res3 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "second", "lang": "en", "session_id": sess_id},
        )
        assert res3.status_code == 200
        data3 = res3.json()
        assert "confirm" in data3["reply"].lower()

        # Turn 4: Explicit confirmation "yes"
        res4 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "yes", "lang": "en", "session_id": sess_id},
        )
        assert res4.status_code == 200
        data4 = res4.json()
        assert data4["application_ref"] is not None
        assert data4["application_ref"].startswith("APT-")
        assert "booked" in data4["reply"].lower()


@pytest.mark.asyncio
async def test_assist_yes_with_no_pending_books_nothing() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "yes", "lang": "en"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["application_ref"] is None


@pytest.mark.asyncio
async def test_assist_switch_intent_clears_booking_without_booking() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Start booking and reach confirmation
        res1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "book doctor appointment for pediatrics", "lang": "en"},
        )
        sess_id = res1.json()["session_id"]

        # Pick slot 1
        res2 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "1", "lang": "en", "session_id": sess_id},
        )
        assert "confirm" in res2.json()["reply"].lower()

        # Instead of confirming, switch intent to apply for housing subsidy
        res3 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "apply for housing subsidy", "lang": "en", "session_id": sess_id},
        )
        assert res3.status_code == 200
        data3 = res3.json()
        assert data3["application_ref"] is None
        assert "housing" in data3["reply"].lower() or "awas" in data3["reply"].lower()


@pytest.mark.asyncio
async def test_assist_invalid_choice_retry_and_abort() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "book eye doctor appointment", "lang": "en"},
        )
        sess_id = res1.json()["session_id"]

        # Invalid choice 1
        res2 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "banana", "lang": "en", "session_id": sess_id},
        )
        assert "didn't recognize" in res2.json()["reply"].lower()

        # Invalid choice 2
        res3 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "apple", "lang": "en", "session_id": sess_id},
        )
        assert "didn't recognize" in res3.json()["reply"].lower()

        # Invalid choice 3 -> Aborted
        res4 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "orange", "lang": "en", "session_id": sess_id},
        )
        assert "cancelled" in res4.json()["reply"].lower() or "aborted" in res4.json()["reply"].lower()


@pytest.mark.asyncio
async def test_assist_my_appointments_and_cancel_intent() -> None:
    await reset_database()
    sunita_token = generate_citizen_token(citizen_id=2)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Check initial appointments (empty)
        res1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": sunita_token},
            json={"citizen_id": 2, "message": "my appointments", "lang": "en"},
        )
        assert res1.status_code == 200
        assert "do not have any upcoming appointments" in res1.json()["reply"].lower()

        # Book one appointment via API (> 2 hours in future so it can be cancelled)
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560037&specialty=dental",
            headers={"X-Citizen-Token": sunita_token},
        )
        fac_id = fac_res.json()[0]["id"]
        slots_res = await client.get(
            f"/api/v1/healthcare/facilities/{fac_id}/slots?specialty=dental",
            headers={"X-Citizen-Token": sunita_token},
        )
        now_utc = datetime.now(timezone.utc)
        all_slots = slots_res.json()
        future_slots = [
            s for s in all_slots
            if datetime.fromisoformat(s["slot_time"]) > now_utc + timedelta(hours=3)
        ]
        slot_id = future_slots[0]["id"] if future_slots else all_slots[-1]["id"]
        b_res = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": sunita_token},
            json={"citizen_id": 2, "slot_id": slot_id, "specialty": "dental"},
        )
        ref_no = b_res.json()["ref_no"]

        # Check appointments again
        res2 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": sunita_token},
            json={"citizen_id": 2, "message": "my appointments", "lang": "en"},
        )
        assert ref_no in res2.json()["reply"]

        # Cancel appointment via assist intent
        res3 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": sunita_token},
            json={"citizen_id": 2, "message": f"cancel appointment {ref_no}", "lang": "en"},
        )
        assert "successfully cancelled" in res3.json()["reply"].lower()


@pytest.mark.asyncio
async def test_assist_multilingual_booking_hi_and_kn() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Hindi flow: "मुझे डॉक्टर से मिलना है"
        res_hi1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "मुझे डॉक्टर से मिलना है", "lang": "hi"},
        )
        assert res_hi1.status_code == 200
        assert "डॉक्टर" in res_hi1.json()["reply"] or "विशेषता" in res_hi1.json()["reply"]

        # Kannada flow: "ವೈದ್ಯರ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬೇಕು"
        res_kn1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "ವೈದ್ಯರ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬೇಕು", "lang": "kn"},
        )
        assert res_kn1.status_code == 200
        assert "ವೈದ್ಯ" in res_kn1.json()["reply"] or "ವಿಭಾಗ" in res_kn1.json()["reply"]


@pytest.mark.asyncio
async def test_specialty_mismatch_returns_400_and_books_nothing() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Search for dental slot
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=dental",
            headers={"X-Citizen-Token": aarav_token},
        )
        assert fac_res.status_code == 200
        slot = fac_res.json()[0]["next_available_slots"][0]
        slot_id = slot["id"]
        initial_booked = slot["booked"]

        # Attempt to book specifying 'pediatrics' for a dental slot -> 400
        res = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token},
            json={
                "citizen_id": 1,
                "slot_id": slot_id,
                "specialty": "pediatrics",
            },
        )
        assert res.status_code == 400
        assert "mismatch" in res.json()["detail"].lower()

        # Verify booked capacity unchanged
        async with async_session_maker() as db:
            s_db = (await db.execute(select(HealthcareSlot).where(HealthcareSlot.id == slot_id))).scalar_one()
            assert s_db.booked == initial_booked


@pytest.mark.asyncio
async def test_concurrent_identical_bookings_one_201_one_409() -> None:
    await reset_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=dental",
            headers={"X-Citizen-Token": aarav_token},
        )
        slot = fac_res.json()[0]["next_available_slots"][0]
        slot_id = slot["id"]

        # Fire two concurrent identical requests from same citizen
        res1, res2 = await asyncio.gather(
            client.post(
                "/api/v1/healthcare/appointments",
                headers={"X-Citizen-Token": aarav_token},
                json={"citizen_id": 1, "slot_id": slot_id, "specialty": "dental"},
            ),
            client.post(
                "/api/v1/healthcare/appointments",
                headers={"X-Citizen-Token": aarav_token},
                json={"citizen_id": 1, "slot_id": slot_id, "specialty": "dental"},
            ),
        )

        statuses = sorted([res1.status_code, res2.status_code])
        assert statuses == [201, 409], f"Expected [201, 409], got {statuses}"
        assert res1.status_code != 500 and res2.status_code != 500

        # Verify booked incremented exactly once
        async with async_session_maker() as db:
            s_db = (await db.execute(select(HealthcareSlot).where(HealthcareSlot.id == slot_id))).scalar_one()
            assert s_db.booked == 1


@pytest.mark.asyncio
async def test_concurrent_bookings_same_specialty_same_day_one_201_one_409() -> None:
    await reset_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=dental",
            headers={"X-Citizen-Token": aarav_token},
        )
        slots = fac_res.json()[0]["next_available_slots"]
        slot1 = slots[0]["id"]
        slot2 = slots[1]["id"]

        # Fire two concurrent bookings for different slots on the same day for same specialty
        res1, res2 = await asyncio.gather(
            client.post(
                "/api/v1/healthcare/appointments",
                headers={"X-Citizen-Token": aarav_token},
                json={"citizen_id": 1, "slot_id": slot1, "specialty": "dental"},
            ),
            client.post(
                "/api/v1/healthcare/appointments",
                headers={"X-Citizen-Token": aarav_token},
                json={"citizen_id": 1, "slot_id": slot2, "specialty": "dental"},
            ),
        )

        statuses = sorted([res1.status_code, res2.status_code])
        assert statuses == [201, 409], f"Expected [201, 409], got {statuses}"
        assert res1.status_code != 500 and res2.status_code != 500


@pytest.mark.asyncio
async def test_idempotency_key_reuse_and_length_validation() -> None:
    await reset_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        fac_res = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=dental",
            headers={"X-Citizen-Token": aarav_token},
        )
        slots = fac_res.json()[0]["next_available_slots"]
        slot1 = slots[0]["id"]
        slot2 = slots[1]["id"]

        # Key exceeding 64 characters -> 422
        long_key = "a" * 65
        res_long = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token, "Idempotency-Key": long_key},
            json={"citizen_id": 1, "slot_id": slot1, "specialty": "dental"},
        )
        assert res_long.status_code == 422

        # Valid booking with idempotency key
        idem_key = "my-idempotent-key-001"
        res1 = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token, "Idempotency-Key": idem_key},
            json={"citizen_id": 1, "slot_id": slot1, "specialty": "dental"},
        )
        assert res1.status_code == 201

        # Reusing same idempotency key with a DIFFERENT slot_id -> 422
        res_reused = await client.post(
            "/api/v1/healthcare/appointments",
            headers={"X-Citizen-Token": aarav_token, "Idempotency-Key": idem_key},
            json={"citizen_id": 1, "slot_id": slot2, "specialty": "dental"},
        )
        assert res_reused.status_code == 422
        assert "Idempotency-Key reused with a different request" in res_reused.json()["detail"]


@pytest.mark.asyncio
async def test_unauthenticated_facilities_routes_return_401() -> None:
    await seed_database()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res1 = await client.get("/api/v1/healthcare/facilities")
        assert res1.status_code == 401

        res2 = await client.get("/api/v1/healthcare/facilities/1/slots")
        assert res2.status_code == 401


@pytest.mark.asyncio
async def test_assist_rejects_unoffered_slot_id() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Start flow to get slots
        r1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "book doctor for dental", "lang": "en"},
        )
        assert r1.status_code == 200
        sess_id = r1.json()["session_id"]

        # Send un-offered / foreign slot ID (e.g. 99999)
        r2 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "session_id": sess_id, "message": "slot 99999", "lang": "en"},
        )
        assert r2.status_code == 200
        reply = r2.json()["reply"]
        assert "not available or was not offered" in reply or "didn't recognize that choice" in reply


@pytest.mark.asyncio
async def test_assist_slot_full_at_confirmation_offers_alternatives_and_recovers() -> None:
    await reset_database()
    aarav_token = generate_citizen_token(citizen_id=1)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Aarav starts booking for dental and picks slot 1
        r1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "message": "book dental appointment", "lang": "en"},
        )
        assert r1.status_code == 200
        sess_id = r1.json()["session_id"]

        r2 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "session_id": sess_id, "message": "1", "lang": "en"},
        )
        assert r2.status_code == 200
        assert "confirm" in r2.json()["reply"].lower()

        # Find which slot Aarav picked from session pending_confirmation
        async with async_session_maker() as db:
            s_obj = (await db.execute(select(AssistSession).where(AssistSession.id == sess_id))).scalar_one()
            chosen_slot_id = s_obj.pending_confirmation["slot_id"]
            # Fill that slot to capacity!
            slot_db = (await db.execute(select(HealthcareSlot).where(HealthcareSlot.id == chosen_slot_id))).scalar_one()
            slot_db.booked = slot_db.capacity
            await db.commit()

        # 2. Aarav confirms ("YES") -> slot is full, returns alternatives, keeps booking state!
        r3 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "session_id": sess_id, "message": "yes", "lang": "en"},
        )
        assert r3.status_code == 200
        reply3 = r3.json()["reply"]
        assert "booked by someone else" in reply3.lower() or "alternative" in reply3.lower()

        # Check booking_state was preserved with alternative slots
        async with async_session_maker() as db:
            s_obj = (await db.execute(select(AssistSession).where(AssistSession.id == sess_id))).scalar_one()
            assert s_obj.booking_state is not None
            assert s_obj.booking_state.get("step") == "pick_slot"
            assert len(s_obj.booking_state.get("offered_slots", [])) > 0

        # 3. Aarav can now pick an alternative slot ("1")
        r4 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "session_id": sess_id, "message": "1", "lang": "en"},
        )
        assert r4.status_code == 200
        assert "confirm" in r4.json()["reply"].lower()

        # 4. Aarav confirms alternative -> Success!
        r5 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "session_id": sess_id, "message": "yes", "lang": "en"},
        )
        assert r5.status_code == 200
        assert "successfully booked" in r5.json()["reply"].lower()
