"""Tests for /healthcare and /shop web routes, templates, and client-side modules."""

from __future__ import annotations

from pathlib import Path
import re

from fastapi.testclient import TestClient
import pytest

from app.core.rate_limit import global_rate_limiter
from app.main import app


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
