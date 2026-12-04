"""Tests for /healthcare and /shop web routes, templates, and client-side modules."""

from __future__ import annotations

import asyncio
from pathlib import Path
import re

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.rate_limit import global_rate_limiter
from app.db.seed import seed_database
import app.db.session as db_session
from app.db.session import get_db
from app.main import app
from app.models.entities import Citizen, HealthcareFacility


@pytest.fixture(autouse=True)
def reset_rate_limits():
    global_rate_limiter.reset()
    yield
    global_rate_limiter.reset()


def test_healthcare_route_renders_and_has_required_elements():
    """Verify /healthcare renders 200, links healthcare.js, has specialty select, pincode input, tabs, and modal."""
    client = TestClient(app)
    res = client.get("/healthcare")
    assert res.status_code == 200
    html = res.text

    assert 'data-page="healthcare"' in html
    assert 'src="/assets/js/pages/healthcare.js"' in html
    assert 'type="module"' in html

    # Specialty dropdown options
    for spec in ("general_medicine", "pediatrics", "gynecology", "dental", "eye"):
        assert f'value="{spec}"' in html

    # Pincode input and search form
    assert 'id="pincodeInput"' in html
    assert 'id="facilitySearchForm"' in html

    # Facilities and My Appointments tabs
    assert 'id="tabFacilitiesBtn"' in html
    assert 'id="tabAppointmentsBtn"' in html

    # Booking modal dialog
    assert 'id="bookingModalOverlay"' in html
    assert 'id="confirmBookingBtn"' in html

    # Verify no inline scripts or on* event handlers
    assert not re.search(r"<script(?![^>]*src=)[^>]*>(?!<\/script>)", html, re.I)
    assert not re.search(r"\son[a-zA-Z]+\s*=", html, re.I)

    # Disk file check
    js_path = (
        Path(__file__).resolve().parent.parent
        / "app"
        / "web"
        / "static"
        / "js"
        / "pages"
        / "healthcare.js"
    )
    assert js_path.is_file()


def test_shop_route_renders_and_has_required_elements():
    """Verify /shop renders 200, links shop.js, contains statutory officer review notice, and sections."""
    client = TestClient(app)
    res = client.get("/shop")
    assert res.status_code == 200
    html = res.text

    assert 'data-page="shop"' in html
    assert 'src="/assets/js/pages/shop.js"' in html
    assert 'type="module"' in html

    # Statutory officer review warning notice
    assert "Notice: Self-declared fields" in html or "data-i18n=\"shop.officer_review_notice\"" in html
    assert "independently audited and verified on-site by a municipal labour officer" in html

    # Containers for schemes, vault documents, dynamic user inputs, eligibility, and submission
    assert 'id="shopSchemesList"' in html
    assert 'id="shopRequiredDocsList"' in html
    assert 'id="dynamicFormFieldsContainer"' in html
    assert 'id="checkShopEligibilityBtn"' in html
    assert 'id="submitShopAppBtn"' in html

    # Verify no inline scripts or on* event handlers
    assert not re.search(r"<script(?![^>]*src=)[^>]*>(?!<\/script>)", html, re.I)
    assert not re.search(r"\son[a-zA-Z]+\s*=", html, re.I)

    # Disk file check
    js_path = (
        Path(__file__).resolve().parent.parent
        / "app"
        / "web"
        / "static"
        / "js"
        / "pages"
        / "shop.js"
    )
    assert js_path.is_file()


def test_fresh_sqlite_db_auto_seeds_and_serves_shop_schemes_healthcare(tmp_path: Path):
    """Regression test: booting against an empty SQLite DB auto-creates tables, seeds idempotently,
    and serves non-empty data for Shop Registration, Welfare Schemes, and Healthcare."""
    fresh_db_file = tmp_path / "fresh_render_boot.db"
    assert not fresh_db_file.exists()

    fresh_engine = create_async_engine(
        f"sqlite+aiosqlite:///{fresh_db_file}",
        echo=False,
        poolclass=NullPool,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(fresh_engine.sync_engine, "connect")
    def _set_fresh_sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    fresh_session_maker = async_sessionmaker(
        bind=fresh_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    orig_engine = db_session.engine
    orig_session_maker = db_session.async_session_maker
    orig_get_db_override = app.dependency_overrides.get(get_db)

    async def _fresh_get_db():
        async with fresh_session_maker() as session:
            yield session

    db_session.engine = fresh_engine
    db_session.async_session_maker = fresh_session_maker
    app.dependency_overrides[get_db] = _fresh_get_db

    try:
        # Boot app lifespan against the brand-new empty SQLite database
        with TestClient(app) as client:
            assert fresh_db_file.exists()

            # 1. Shop Registration page HTML + JS asset checks
            shop_html = client.get("/shop")
            assert shop_html.status_code == 200
            assert "1. Select Commercial Category" in shop_html.text
            assert "2. Required Vault Certificates" in shop_html.text
            assert "3. Commercial Enterprise Details" in shop_html.text

            shop_js_res = client.get("/assets/js/pages/shop.js")
            assert shop_js_res.status_code == 200
            shop_js = shop_js_res.text
            assert "getLanguage" in shop_js
            assert not re.search(r"\bgetLang\b", shop_js)
            assert "localhost" not in shop_js and "127.0.0.1" not in shop_js
            assert "/api/v1/schemes" in shop_js

            # 2. Backing API for Shop Registration (unauthenticated / public)
            schemes_res = client.get("/api/v1/schemes")
            assert schemes_res.status_code == 200
            all_schemes = schemes_res.json()
            assert len(all_schemes) >= 8

            shop_schemes = [s for s in all_schemes if s.get("domain") == "shop"]
            assert len(shop_schemes) >= 2
            shop_codes = {s["code"] for s in shop_schemes}
            assert {"MSME_RETAIL_SHOP", "FOOD_STALL_PERMIT"}.issubset(shop_codes)

            for s in shop_schemes:
                assert len(s.get("required_docs") or []) >= 2, f"{s['code']} missing required_docs"
                user_inputs = s.get("user_inputs") or []
                field_names = {inp["field"] for inp in user_inputs}
                assert {"shop_name", "employee_count", "commercial_zone"}.issubset(field_names)

            # 3. Welfare Schemes & Healthcare HTML + JS asset checks
            schemes_html = client.get("/schemes")
            assert schemes_html.status_code == 200
            assert 'id="schemesGrid"' in schemes_html.text
            schemes_js = client.get("/assets/js/pages/schemes.js").text
            assert "localhost" not in schemes_js and "127.0.0.1" not in schemes_js

            healthcare_html = client.get("/healthcare")
            assert healthcare_html.status_code == 200
            assert 'id="healthcareFacilitiesList"' in healthcare_html.text
            healthcare_js = client.get("/assets/js/pages/healthcare.js").text
            assert "next_available_slots" in healthcare_js
            assert "localhost" not in healthcare_js and "127.0.0.1" not in healthcare_js

            # 4. Verify auto-seeded citizen login + vault + shop check + healthcare facilities
            otp_req = client.post("/api/v1/auth/otp/request", json={"phone": "9876543212"})
            assert otp_req.status_code == 200
            otp_ver = client.post(
                "/api/v1/auth/otp/verify",
                json={"phone": "9876543212", "otp": "123456"},
            )
            assert otp_ver.status_code == 200
            auth_data = otp_ver.json()
            citizen_id = auth_data["citizen_id"]
            headers = {"X-Citizen-Token": auth_data["token"]}

            vault_res = client.get(f"/api/v1/citizens/{citizen_id}/vault", headers=headers)
            assert vault_res.status_code == 200
            doc_types = {d["doc_type"] for d in vault_res.json().get("documents", [])}
            assert {"aadhaar", "shop_lease"}.issubset(doc_types)

            shop_check = client.post(
                "/api/v1/shops/check",
                headers=headers,
                json={
                    "citizen_id": citizen_id,
                    "scheme_code": "MSME_RETAIL_SHOP",
                    "extra_inputs": {
                        "shop_name": "Murugan General Store",
                        "employee_count": 4,
                        "commercial_zone": True,
                    },
                },
            )
            assert shop_check.status_code == 200
            assert shop_check.json()["status"] == "OFFICER_REVIEW"

            fac_res = client.get("/api/v1/healthcare/facilities", headers=headers)
            assert fac_res.status_code == 200
            facilities = fac_res.json()
            assert len(facilities) >= 6
            assert any(len(f.get("next_available_slots", [])) > 0 for f in facilities)

        # 5. Verify idempotent re-seeding does not duplicate records
        async def _verify_idempotent_seed():
            async with fresh_session_maker() as session:
                c_before = await session.scalar(select(func.count(Citizen.id)))
                f_before = await session.scalar(select(func.count(HealthcareFacility.id)))
            await seed_database()
            async with fresh_session_maker() as session:
                c_after = await session.scalar(select(func.count(Citizen.id)))
                f_after = await session.scalar(select(func.count(HealthcareFacility.id)))
            assert c_before >= 10 and c_after == c_before
            assert f_before >= 6 and f_after == f_before

        asyncio.run(_verify_idempotent_seed())
    finally:
        if orig_get_db_override is not None:
            app.dependency_overrides[get_db] = orig_get_db_override
        else:
            app.dependency_overrides.pop(get_db, None)
        db_session.engine = orig_engine
        db_session.async_session_maker = orig_session_maker
        asyncio.run(fresh_engine.dispose())
