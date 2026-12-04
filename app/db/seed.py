import asyncio
from datetime import datetime, timedelta, timezone
import os
import sys
import weakref

# Ensure root directory is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from sqlalchemy import select

import app.db.session as db_session
from app.db.session import Base, async_session_maker, engine, init_db
from app.models.entities import (
    Application,
    AuditLog,
    CallSession,
    CallTurn,
    Citizen,
    ConsentRecord,
    HealthcareFacility,
    VerifiedDocument,
)
from app.services.healthcare_slots import ensure_future_slots


CITIZENS_DATA = [
    {
        "full_name": "Aarav Gowda",
        "phone": "9876543210",
        "pincode": "560001",
        "preferred_lang": "kn-IN",
        "documents": [
            {
                "doc_type": "aadhaar",
                "doc_hash": "hash_aadhaar_aarav_9876543210",
                "extracted_data": {
                    "id_last4": "4321",
                    "name": "Aarav Gowda",
                    "dob": "1990-05-15",
                    "gender": "M",
                    "pincode": "560001",
                    "state": "Karnataka",
                    "address": "12, 1st Cross, Shivajinagar, Bengaluru, Karnataka - 560001",
                },
                "confidence": 0.99,
                "status": "VERIFIED",
            },
            {
                "doc_type": "income",
                "doc_hash": "hash_income_aarav_9876543210",
                "extracted_data": {
                    "certificate_no": "KA-INC-2024-91823",
                    "annual_income": 120000,
                    "issuer": "Tahsildar Bengaluru North",
                    "issue_date": "2024-04-10",
                    "valid_till": "2027-03-31",
                    "issue_year": 2024,
                },
                "confidence": 0.96,
                "status": "VERIFIED",
            },
            {
                "doc_type": "domicile",
                "doc_hash": "hash_domicile_aarav_9876543210",
                "extracted_data": {
                    "certificate_no": "KA-DOM-2023-4412",
                    "state": "Karnataka",
                    "years_resident": 18,
                    "address": "12, 1st Cross, Shivajinagar, Bengaluru",
                    "issue_date": "2023-06-20",
                },
                "confidence": 0.97,
                "status": "VERIFIED",
            },
        ],
    },
    {
        "full_name": "Sunita Sharma",
        "phone": "9876543211",
        "pincode": "560037",
        "preferred_lang": "hi-IN",
        "documents": [
            {
                "doc_type": "aadhaar",
                "doc_hash": "hash_aadhaar_sunita_9876543211",
                "extracted_data": {
                    "id_last4": "8765",
                    "name": "Sunita Sharma",
                    "dob": "2003-08-22",
                    "gender": "F",
                    "pincode": "560037",
                    "state": "Karnataka",
                    "address": "56, Outer Ring Road, Marathahalli, Bengaluru, Karnataka - 560037",
                },
                "confidence": 0.98,
                "status": "VERIFIED",
            },
            {
                "doc_type": "marksheet",
                "doc_hash": "hash_marksheet_sunita_9876543211",
                "extracted_data": {
                    "course": "Class 12 PUC Science",
                    "board": "Karnataka Pre-University Examination Board",
                    "roll_number": "PU-2024-8841",
                    "percentage": 88.5,
                    "year": 2024,
                    "institution": "Government Pre-University College, Marathahalli",
                },
                "confidence": 0.95,
                "status": "VERIFIED",
            },
        ],
    },
    {
        "full_name": "Rajesh Kumar",
        "phone": "9876543214",
        "pincode": "560001",
        "preferred_lang": "hi-IN",
        "documents": [
            {
                "doc_type": "aadhaar",
                "doc_hash": "hash_aadhaar_rajesh_9876543214",
                "extracted_data": {
                    "id_last4": "5512",
                    "name": "Rajesh Kumar",
                    "dob": "1964-03-10",
                    "gender": "M",
                    "pincode": "560001",
                    "state": "Karnataka",
                    "address": "88, Market Road, Bengaluru, Karnataka - 560001",
                },
                "confidence": 0.98,
                "status": "VERIFIED",
            },
            {
                "doc_type": "income",
                "doc_hash": "hash_income_rajesh_9876543214",
                "extracted_data": {
                    "certificate_no": "KA-INC-2024-55112",
                    "annual_income": 250000,
                    "issuer": "Tahsildar Bengaluru South",
                    "issue_date": "2024-02-15",
                    "valid_till": "2027-03-31",
                },
                "confidence": 0.95,
                "status": "VERIFIED",
            },
        ],
    },
    {
        "full_name": "Kavitha Murugan",
        "phone": "9876543212",
        "pincode": "560078",
        "preferred_lang": "ta-IN",
        "documents": [
            {
                "doc_type": "aadhaar",
                "doc_hash": "hash_aadhaar_kavitha_9876543212",
                "extracted_data": {
                    "id_last4": "9912",
                    "name": "Kavitha Murugan",
                    "dob": "1985-11-04",
                    "gender": "F",
                    "pincode": "560078",
                    "state": "Karnataka",
                    "address": "45, 9th Main, JP Nagar 2nd Phase, Bengaluru, Karnataka - 560078",
                },
                "confidence": 0.99,
                "status": "VERIFIED",
            },
            {
                "doc_type": "shop_lease",
                "doc_hash": "hash_lease_kavitha_9876543212",
                "extracted_data": {
                    "shop_name": "Murugan General Store",
                    "commercial_tax_no": "KA-GST-9921",
                    "property_id": "BBMP-JP-7821",
                    "area_sqft": 350,
                    "owner_name": "Kavitha Murugan",
                    "issue_date": "2024-01-01",
                    "valid_till": "2029-12-31",
                    "shop_address": "45, 9th Main, JP Nagar 2nd Phase, Bengaluru - 560078",
                },
                "confidence": 0.94,
                "status": "VERIFIED",
            },
        ],
    },
    {
        "full_name": "David Fernandes",
        "phone": "9876543213",
        "pincode": "560001",
        "preferred_lang": "en-IN",
        "documents": [
            {
                "doc_type": "aadhaar",
                "doc_hash": "hash_aadhaar_david_9876543213",
                "extracted_data": {
                    "id_last4": "3213",
                    "name": "David Fernandes",
                    "dob": "1990-05-15",
                    "gender": "M",
                    "pincode": "560001",
                    "state": "Karnataka",
                    "address": "101, Brigade Road, Bengaluru, Karnataka - 560001",
                },
                "confidence": 0.98,
                "status": "VERIFIED",
            },
        ],
    },
    {
        "full_name": "Priya Reddy",
        "phone": "9876543215",
        "pincode": "560037",
        "preferred_lang": "te-IN",
        "pre_grant_consent": False,
        "documents": [
            {
                "doc_type": "aadhaar",
                "doc_hash": "hash_aadhaar_priya_9876543215",
                "extracted_data": {
                    "id_last4": "4315",
                    "name": "Priya Reddy",
                    "dob": "2004-06-15",
                    "gender": "F",
                    "pincode": "560037",
                    "state": "Karnataka",
                    "address": "14, ITPL Main Road, Marathahalli, Bengaluru, Karnataka - 560037",
                },
                "confidence": 0.99,
                "status": "VERIFIED",
            },
            {
                "doc_type": "income",
                "doc_hash": "hash_income_priya_9876543215",
                "extracted_data": {
                    "certificate_no": "KA-INC-2024-88123",
                    "annual_income": 80000,
                    "issuer": "Tahsildar Bengaluru East",
                    "issue_date": "2024-06-01",
                    "valid_till": "2027-03-31",
                },
                "confidence": 0.96,
                "status": "VERIFIED",
            },
            {
                "doc_type": "caste",
                "doc_hash": "hash_caste_priya_9876543215",
                "extracted_data": {
                    "category": "OBC",
                    "certificate_no": "KA-CST-2024-5512",
                    "issue_date": "2024-02-10",
                    "valid_till": "2029-02-09",
                },
                "confidence": 0.96,
                "status": "VERIFIED",
            },
            {
                "doc_type": "marksheet",
                "doc_hash": "hash_marksheet_priya_9876543215",
                "extracted_data": {
                    "percentage": 92.0,
                    "course": "Class 12 PUC Science",
                    "board": "Karnataka Pre-University Examination Board",
                    "roll_number": "PU-2024-9182",
                    "year": 2024,
                    "institution": "CMR National Pre-University College, Bengaluru",
                },
                "confidence": 0.97,
                "status": "VERIFIED",
            },
            {
                "doc_type": "domicile",
                "doc_hash": "hash_domicile_priya_9876543215",
                "extracted_data": {
                    "certificate_no": "KA-DOM-2023-9912",
                    "state": "Karnataka",
                    "years_resident": 15,
                    "address": "14, ITPL Main Road, Marathahalli, Bengaluru",
                    "issue_date": "2023-05-12",
                },
                "confidence": 0.97,
                "status": "VERIFIED",
            },
        ],
    },
    {
        "full_name": "Mohammed Irfan",
        "phone": "9876543216",
        "pincode": "560001",
        "preferred_lang": "kn-IN",
        "pre_grant_consent": False,
        "documents": [
            {
                "doc_type": "aadhaar",
                "doc_hash": "hash_aadhaar_mohammed_9876543216",
                "extracted_data": {
                    "id_last4": "4316",
                    "name": "Mohammed Irfan",
                    "dob": "1960-04-12",
                    "gender": "M",
                    "pincode": "560001",
                    "state": "Karnataka",
                    "address": "33, Meenakshi Koil Street, Shivajinagar, Bengaluru, Karnataka - 560001",
                },
                "confidence": 0.99,
                "status": "VERIFIED",
            },
            {
                "doc_type": "income",
                "doc_hash": "hash_income_mohammed_9876543216",
                "extracted_data": {
                    "certificate_no": "KA-INC-2024-33129",
                    "annual_income": 90000,
                    "issuer": "Tahsildar Bengaluru North",
                    "issue_date": "2024-03-15",
                    "valid_till": "2027-03-31",
                },
                "confidence": 0.96,
                "status": "VERIFIED",
            },
            {
                "doc_type": "domicile",
                "doc_hash": "hash_domicile_mohammed_9876543216",
                "extracted_data": {
                    "certificate_no": "KA-DOM-2022-7714",
                    "state": "Karnataka",
                    "years_resident": 25,
                    "address": "33, Meenakshi Koil Street, Shivajinagar, Bengaluru",
                    "issue_date": "2022-04-10",
                },
                "confidence": 0.98,
                "status": "VERIFIED",
            },
        ],
    },
    {
        "full_name": "Anita Desai",
        "phone": "9876543217",
        "pincode": "560037",
        "preferred_lang": "hi-IN",
        "pre_grant_consent": False,
        "documents": [],
    },
    {
        "full_name": "Suresh Babu",
        "phone": "9876543218",
        "pincode": "560078",
        "preferred_lang": "kn-IN",
        "pre_grant_consent": False,
        "documents": [
            {
                "doc_type": "aadhaar",
                "doc_hash": "hash_aadhaar_suresh_9876543218",
                "extracted_data": {
                    "id_last4": "4318",
                    "name": "Suresh Babu",
                    "dob": "1982-08-10",
                    "gender": "M",
                    "pincode": "560078",
                    "state": "Karnataka",
                    "address": "22, 15th Cross, Sarakki Main Road, JP Nagar, Bengaluru, Karnataka - 560078",
                },
                "confidence": 0.98,
                "status": "VERIFIED",
            },
            {
                "doc_type": "income",
                "doc_hash": "hash_income_suresh_9876543218",
                "extracted_data": {
                    "certificate_no": "KA-INC-2024-150001",
                    "annual_income": 150001,
                    "issuer": "Tahsildar Bengaluru South",
                    "issue_date": "2024-05-10",
                    "valid_till": "2027-03-31",
                },
                "confidence": 0.95,
                "status": "VERIFIED",
            },
            {
                "doc_type": "domicile",
                "doc_hash": "hash_domicile_suresh_9876543218",
                "extracted_data": {
                    "certificate_no": "KA-DOM-2023-8821",
                    "state": "Karnataka",
                    "years_resident": 12,
                    "address": "22, 15th Cross, Sarakki Main Road, JP Nagar, Bengaluru",
                    "issue_date": "2023-03-14",
                },
                "confidence": 0.97,
                "status": "VERIFIED",
            },
        ],
    },
    {
        "full_name": "Fatima Begum",
        "phone": "9876543219",
        "pincode": "560001",
        "preferred_lang": "en-IN",
        "pre_grant_consent": False,
        "documents": [
            {
                "doc_type": "aadhaar",
                "doc_hash": "hash_aadhaar_fatima_9876543219",
                "extracted_data": {
                    "id_last4": "4319",
                    "name": "Fatima Begum",
                    "dob": "1994-07-19",
                    "gender": "F",
                    "pincode": "560001",
                    "state": "Karnataka",
                    "address": "72, Commercial Street, Tasker Town, Bengaluru, Karnataka - 560001",
                },
                "confidence": 0.98,
                "status": "VERIFIED",
            },
            {
                "doc_type": "income",
                "doc_hash": "hash_income_fatima_9876543219",
                "extracted_data": {
                    "name": "Fatimah Beegum Shaikh Ahmed",
                    "certificate_no": "KA-INC-2024-71289",
                    "annual_income": 110000,
                    "issuer": "Tahsildar Bengaluru North",
                    "issue_date": "2024-05-18",
                    "valid_till": "2027-03-31",
                },
                "confidence": 0.95,
                "status": "NEEDS_REVIEW",
                "warnings": [
                    "Name on document 'Fatimah Beegum Shaikh Ahmed' differs from profile 'Fatima Begum' (similarity 0.61 < 0.85)"
                ],
            },
        ],
    },
]

FACILITIES_DATA = [
    {
        "name": "Shivajinagar Primary Health Centre",
        "facility_type": "PHC",
        "pincode": "560001",
        "specialties": ["general_medicine", "pediatrics", "gynecology"],
        "slots_available": 0,
    },
    {
        "name": "Bowring Urban Community Health Centre",
        "facility_type": "CHC",
        "pincode": "560001",
        "specialties": ["general_medicine", "dental", "eye", "pediatrics"],
        "slots_available": 0,
    },
    {
        "name": "Marathahalli Primary Health Centre",
        "facility_type": "PHC",
        "pincode": "560037",
        "specialties": ["general_medicine", "pediatrics", "eye"],
        "slots_available": 0,
    },
    {
        "name": "HAL Welfare Clinic",
        "facility_type": "CLINIC",
        "pincode": "560037",
        "specialties": ["general_medicine", "dental", "gynecology"],
        "slots_available": 0,
    },
    {
        "name": "JP Nagar Community Health Centre",
        "facility_type": "CHC",
        "pincode": "560078",
        "specialties": ["general_medicine", "gynecology", "pediatrics", "dental"],
        "slots_available": 0,
    },
    {
        "name": "Sarakki Urban Health Clinic",
        "facility_type": "CLINIC",
        "pincode": "560078",
        "specialties": ["general_medicine", "eye", "dental"],
        "slots_available": 0,
    },
]


_SEED_LOCKS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = weakref.WeakKeyDictionary()


def _get_seed_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _SEED_LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _SEED_LOCKS[loop] = lock
    return lock


async def seed_database() -> None:
    async with _get_seed_lock():
        await _seed_database_unlocked()


async def _seed_database_unlocked() -> None:
    import app.models.entities  # noqa: F401 - ensure metadata is populated

    async with db_session.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    now = datetime.now(timezone.utc)

    async with db_session.async_session_maker() as session:
        # 1. Seed Citizens and VerifiedDocuments
        citizen_map: dict[str, int] = {}
        for c_data in CITIZENS_DATA:
            res = await session.execute(
                select(Citizen).where(Citizen.phone == c_data["phone"]).order_by(Citizen.id.asc())
            )
            citizen = res.scalars().first()

            if citizen is None:
                citizen = Citizen(
                    full_name=c_data["full_name"],
                    phone=c_data["phone"],
                    pincode=c_data["pincode"],
                    preferred_lang=c_data["preferred_lang"],
                )
                session.add(citizen)
                await session.flush()
            else:
                citizen.full_name = c_data["full_name"]
                citizen.pincode = c_data["pincode"]
                citizen.preferred_lang = c_data["preferred_lang"]

            citizen_map[c_data["phone"]] = citizen.id

            for d_data in c_data["documents"]:
                d_res = await session.execute(
                    select(VerifiedDocument).where(
                        VerifiedDocument.citizen_id == citizen.id,
                        VerifiedDocument.doc_type == d_data["doc_type"],
                        VerifiedDocument.is_current == True,
                    ).order_by(VerifiedDocument.id.desc())
                )
                doc = d_res.scalars().first()

                if doc is None:
                    doc = VerifiedDocument(
                        citizen_id=citizen.id,
                        doc_type=d_data["doc_type"],
                        doc_hash=d_data["doc_hash"],
                        extracted_data=d_data["extracted_data"],
                        confidence=d_data["confidence"],
                        status=d_data["status"],
                        source="mock",
                        warnings=d_data.get("warnings", []),
                        is_current=True,
                        verified_at=now,
                    )
                    session.add(doc)
                else:
                    doc.doc_hash = d_data["doc_hash"]
                    doc.extracted_data = d_data["extracted_data"]
                    doc.confidence = d_data["confidence"]
                    doc.status = d_data["status"]
                    doc.source = "mock"
                    doc.warnings = d_data.get("warnings", [])
                    doc.is_current = True
                    doc.verified_at = now

            # Ensure consent records exist for welfare, scholarship, shop, health, and healthcare purposes for existing personas
            if c_data.get("pre_grant_consent", True):
                for purpose in ["welfare", "scholarship", "shop", "health", "healthcare"]:
                    c_res = await session.execute(
                        select(ConsentRecord).where(
                            ConsentRecord.citizen_id == citizen.id,
                            ConsentRecord.purpose == purpose,
                        ).order_by(ConsentRecord.id.asc())
                    )
                    if c_res.scalars().first() is None:
                        session.add(ConsentRecord(citizen_id=citizen.id, purpose=purpose))

        # 2. Seed HealthcareFacilities
        for f_data in FACILITIES_DATA:
            f_res = await session.execute(
                select(HealthcareFacility).where(
                    HealthcareFacility.name == f_data["name"],
                    HealthcareFacility.pincode == f_data["pincode"],
                ).order_by(HealthcareFacility.id.asc())
            )
            facility = f_res.scalars().first()

            if facility is None:
                facility = HealthcareFacility(
                    name=f_data["name"],
                    facility_type=f_data["facility_type"],
                    pincode=f_data["pincode"],
                    specialties=f_data["specialties"],
                    slots_available=f_data["slots_available"],
                )
                session.add(facility)
            else:
                facility.facility_type = f_data["facility_type"]
                facility.specialties = f_data["specialties"]
                facility.slots_available = f_data["slots_available"]

        # 3. Seed the 3 standard outcome applications for Demo & Officer Queue
        aarav_id = citizen_map.get("9876543210")
        rajesh_id = citizen_map.get("9876543214")
        sunita_id = citizen_map.get("9876543211")

        demo_apps = [
            {
                "ref_no": "APP-DEMO-AUTO-01",
                "citizen_id": aarav_id,
                "domain": "welfare",
                "scheme_code": "RATION_BPL",
                "status": "AUTO_APPROVED",
                "rule_report": {
                    "status": "AUTO_APPROVED",
                    "recommendation": "AUTO_APPROVED",
                    "explanation": "All 2 eligibility criteria passed with high document confidence (>= 0.90) and active valid certificates.",
                    "passed_rules": [
                        "Annual family income must be under the BPL ceiling of Rs 1,50,000",
                        "Applicant must reside in Karnataka",
                    ],
                    "failed_rules": [],
                    "missing_docs": [],
                    "criteria_results": [
                        {
                            "field": "annual_income",
                            "expected": "<= 150000",
                            "actual": 120000,
                            "passed": True,
                            "reason": "Annual family income must be under the BPL ceiling of Rs 1,50,000",
                            "source_doc_id": "income",
                        },
                        {
                            "field": "state",
                            "expected": "== Karnataka",
                            "actual": "Karnataka",
                            "passed": True,
                            "reason": "Applicant must reside in Karnataka",
                            "source_doc_id": "aadhaar",
                        },
                    ],
                },
            },
            {
                "ref_no": "APP-DEMO-REVIEW-02",
                "citizen_id": rajesh_id,
                "domain": "welfare",
                "scheme_code": "RATION_BPL",
                "status": "OFFICER_REVIEW",
                "rule_report": {
                    "status": "OFFICER_REVIEW",
                    "recommendation": "OFFICER_REVIEW",
                    "explanation": "Criterion failure: Annual family income Rs 2,50,000 exceeds ceiling of Rs 1,50,000. Forwarded for manual officer review.",
                    "passed_rules": ["Applicant must reside in Karnataka"],
                    "failed_rules": ["Annual family income must be under the BPL ceiling of Rs 1,50,000"],
                    "missing_docs": [],
                    "criteria_results": [
                        {
                            "field": "annual_income",
                            "expected": "<= 150000",
                            "actual": 250000,
                            "passed": False,
                            "reason": "Annual family income Rs 2,50,000 exceeds ceiling of Rs 1,50,000",
                            "source_doc_id": "income",
                        },
                        {
                            "field": "state",
                            "expected": "== Karnataka",
                            "actual": "Karnataka",
                            "passed": True,
                            "reason": "Applicant must reside in Karnataka",
                            "source_doc_id": "aadhaar",
                        },
                    ],
                },
            },
            {
                "ref_no": "APP-DEMO-MISSING-03",
                "citizen_id": sunita_id,
                "domain": "scholarship",
                "scheme_code": "POST_MATRIC_MERIT",
                "status": "MISSING_DOCS",
                "rule_report": {
                    "status": "MISSING_DOCS",
                    "recommendation": "MISSING_DOCS",
                    "explanation": "Missing required scheme documents: income. Please upload required certificates.",
                    "passed_rules": [],
                    "failed_rules": [],
                    "missing_docs": ["income"],
                    "criteria_results": [],
                },
            },
        ]

        for app_data in demo_apps:
            if not app_data["citizen_id"]:
                continue
            a_res = await session.execute(
                select(Application).where(Application.ref_no == app_data["ref_no"])
            )
            existing_app = a_res.scalar_one_or_none()
            if existing_app is None:
                is_decided = app_data["status"] in ("APPROVED", "AUTO_APPROVED", "REJECTED")
                app_created_at = now - timedelta(seconds=45) if app_data["status"] == "AUTO_APPROVED" else now
                decided_time = now if is_decided else None
                app_obj = Application(
                    ref_no=app_data["ref_no"],
                    citizen_id=app_data["citizen_id"],
                    domain=app_data["domain"],
                    scheme_code=app_data["scheme_code"],
                    form_data={"source": "demo_seed"},
                    rule_report=app_data["rule_report"],
                    vault_doc_ids=[],
                    status=app_data["status"],
                    decided_at=decided_time,
                    created_at=app_created_at,
                )
                session.add(app_obj)
                await session.flush()

                audit_created_at = now - timedelta(seconds=42) if app_data["status"] == "AUTO_APPROVED" else now
                audit = AuditLog(
                    application_id=app_obj.id,
                    actor="system",
                    action="DEMO_APPLICATION_SEEDED",
                    details={"initial_status": app_data["status"]},
                    created_at=audit_created_at,
                )
                session.add(audit)
            else:
                existing_app.status = app_data["status"]
                existing_app.rule_report = app_data["rule_report"]
                if app_data["status"] in ("APPROVED", "AUTO_APPROVED", "REJECTED") and not existing_app.decided_at:
                    existing_app.decided_at = now

        # Seed one ended sample call with summary and masked turns for demo persona
        call_id = "seed-call-aarav-001"
        call_res = await session.execute(select(CallSession).where(CallSession.id == call_id))
        if not call_res.scalar_one_or_none() and aarav_id is not None:
            started_time = now - timedelta(minutes=15)
            ended_time = now - timedelta(minutes=12)
            sample_call = CallSession(
                id=call_id,
                citizen_id=aarav_id,
                channel="voice",
                lang="en",
                started_at=started_time,
                last_activity_at=ended_time,
                ended_at=ended_time,
                status="ENDED",
                end_reason="client",
                latency_stats={"stt": 120.0, "total": 450.0},
                summary={
                    "intent": "Check eligibility and apply for PM Awas Housing Subsidy",
                    "schemes_discussed": ["HOUSING_SUBSIDY"],
                    "actions_taken": [
                        "Evaluated eligibility for HOUSING_SUBSIDY",
                        "Application submitted (ref: APP-HOUSING-SEED)",
                    ],
                    "application_refs": ["APP-HOUSING-SEED"],
                    "documents_uploaded": [],
                    "sentiment": "positive",
                    "follow_up": "Track application status for APP-HOUSING-SEED.",
                    "language": "en",
                    "turn_count": 4,
                    "duration_seconds": 180.0,
                },
                summary_status="DONE",
                webhook_status="NONE",
            )
            session.add(sample_call)
            await session.flush()

            # Seed turns for this call
            turns = [
                CallTurn(
                    session_id=call_id,
                    role="user",
                    text="What schemes are available for me?",
                    ts=started_time,
                    tool_calls=[],
                    source="voice_ws",
                ),
                CallTurn(
                    session_id=call_id,
                    role="assistant",
                    text="Based on your profile, you may be eligible for HOUSING_SUBSIDY and welfare pensions.",
                    ts=started_time + timedelta(seconds=10),
                    tool_calls=[],
                    source="voice_ws",
                ),
                CallTurn(
                    session_id=call_id,
                    role="user",
                    text="Can you submit my application for HOUSING_SUBSIDY?",
                    ts=started_time + timedelta(seconds=30),
                    tool_calls=[],
                    source="voice_ws",
                ),
                CallTurn(
                    session_id=call_id,
                    role="assistant",
                    text="Your application for HOUSING_SUBSIDY has been submitted successfully with reference APP-HOUSING-SEED.",
                    ts=started_time + timedelta(seconds=45),
                    tool_calls=[{"name": "submit_application", "args": {"scheme_code": "HOUSING_SUBSIDY"}}],
                    application_ref="APP-HOUSING-SEED",
                    source="voice_ws",
                ),
            ]
            for t in turns:
                session.add(t)

        await ensure_future_slots(session)
        await session.commit()


async def reset_database() -> None:
    """Drop all tables and recreate and seed from scratch."""
    async with db_session.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await seed_database()


async def main() -> None:
    await seed_database()
    print("Database seeding completed successfully.")


if __name__ == "__main__":
    asyncio.run(main())
