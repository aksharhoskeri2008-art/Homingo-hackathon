"""Tests for Officer web routes, templates, and client-side modules."""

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


OFFICER_PAGES = [
    ("/officer", "officer_dashboard", "officer_dashboard.js"),
    ("/officer/queue", "officer_queue", "officer_queue.js"),
    ("/officer/applications/APP-TEST-2026-0001", "officer_review_detail", "officer_review_detail.js"),
    ("/officer/documents", "officer_documents", "officer_documents.js"),
    ("/officer/calls", "officer_calls", "officer_calls.js"),
    ("/officer/login", "officer_login", "officer_login.js"),
]


def test_officer_dashboard_route_renders():
    """Verify /officer renders 200, has stats and SLA elements, and links dashboard.js."""
    client = TestClient(app)
    res = client.get("/officer")
    assert res.status_code == 200
    html = res.text

    assert 'data-page="officer_dashboard"' in html
    assert 'src="/assets/js/pages/officer_dashboard.js"' in html
    assert 'type="module"' in html

    # Stat cards
    assert 'id="statTotalApps"' in html
    assert 'id="statOfficerReview"' in html
    assert 'id="statMissingDocs"' in html
    assert 'id="statApproved"' in html

    # SLA metrics
    assert 'id="statAutoRate"' in html
    assert 'id="statAutoProcTime"' in html
    assert 'id="statManualProcTime"' in html
    assert 'id="statHealthApts"' in html

    # Recent queue container
    assert 'id="officerRecentQueue"' in html


def test_officer_queue_route_renders():
    """Verify /officer/queue renders 200, has filters, pagination, and links officer_queue.js."""
    client = TestClient(app)
    res = client.get("/officer/queue")
    assert res.status_code == 200
    html = res.text

    assert 'data-page="officer_queue"' in html
    assert 'src="/assets/js/pages/officer_queue.js"' in html
    assert 'type="module"' in html

    # Filter controls
    assert 'id="queueStatusFilter"' in html
    assert 'id="queueDomainFilter"' in html
    assert 'id="queueSortFilter"' in html
    assert 'id="queueRefreshBtn"' in html

    # Table and pagination
    assert 'id="queueTableBody"' in html
    assert 'id="queuePrevBtn"' in html
    assert 'id="queueNextBtn"' in html
    assert 'id="queuePaginationInfo"' in html


def test_officer_application_detail_route_renders():
    """Verify /officer/applications/{ref_no} renders 200, has conflict alert and modal."""
    client = TestClient(app)
    res = client.get("/officer/applications/APP-TEST-9999")
    assert res.status_code == 200
    html = res.text

    assert 'data-page="officer_review_detail"' in html
    assert 'src="/assets/js/pages/officer_review_detail.js"' in html
    assert 'type="module"' in html

    # Conflict alert banner
    assert 'id="conflictAlertBanner"' in html

    # Dynamic dossier container
    assert 'id="reviewDetailContainer"' in html

    # Action modal & controls
    assert 'id="officerActionModalOverlay"' in html
    assert 'id="officerModalTitle"' in html
    assert 'id="officerRemarksGroup"' in html
    assert 'id="officerRemarksInput"' in html
    assert 'id="officerRequestDocsGroup"' in html
    assert 'name="reqDocType"' in html
    assert 'value="aadhaar"' in html
    assert 'value="income"' in html
    assert 'value="caste"' in html
    assert 'value="domicile"' in html
    assert 'value="marksheet"' in html
    assert 'value="shop_lease"' in html
    assert 'id="officerReqMessageInput"' in html
    assert 'id="officerModalSubmitBtn"' in html


def test_officer_documents_route_renders():
    """Verify /officer/documents renders 200, has status filter and decision modal."""
    client = TestClient(app)
    res = client.get("/officer/documents")
    assert res.status_code == 200
    html = res.text

    assert 'data-page="officer_documents"' in html
    assert 'src="/assets/js/pages/officer_documents.js"' in html
    assert 'type="module"' in html

    # Filter and list container
    assert 'id="docStatusFilter"' in html
    assert 'id="refreshDocsBtn"' in html
    assert 'id="officerDocsList"' in html

    # Decision modal
    assert 'id="docDecisionModalOverlay"' in html
    assert 'id="docDecisionRemarks"' in html
    assert 'id="docModalSubmitBtn"' in html


def test_officer_calls_route_renders():
    """Verify /officer/calls renders 200, has list view, filter, detail view, and transcript container."""
    client = TestClient(app)
    res = client.get("/officer/calls")
    assert res.status_code == 200
    html = res.text

    assert 'data-page="officer_calls"' in html
    assert 'src="/assets/js/pages/officer_calls.js"' in html
    assert 'type="module"' in html

    # List view
    assert 'id="callsListView"' in html
    assert 'id="callsStatusFilter"' in html
    assert 'id="callsCitizenIdInput"' in html
    assert 'id="refreshCallsBtn"' in html
    assert 'id="officerCallsList"' in html
    assert 'id="callsPaginationBar"' in html

    # Detail view
    assert 'id="callDetailView"' in html
    assert 'id="backToCallsListBtn"' in html
    assert 'id="callDetailContent"' in html


def test_officer_login_route_renders():
    """Verify /officer/login renders 200 and has credentials input fields."""
    client = TestClient(app)
    res = client.get("/officer/login")
    assert res.status_code == 200
    html = res.text

    assert 'data-page="officer_login"' in html
    assert 'src="/assets/js/pages/officer_login.js"' in html
    assert 'id="officerName"' in html
    assert 'id="officerPassword"' in html
    assert 'id="officerLoginBtn"' in html


@pytest.mark.parametrize("route,page_name,js_file", OFFICER_PAGES)
def test_officer_pages_no_inline_scripts_and_no_static_keys(route: str, page_name: str, js_file: str):
    """Verify strict CSP compliance and zero leakage of static officer keys across all officer pages."""
    client = TestClient(app)
    res = client.get(route)
    assert res.status_code == 200
    html = res.text

    # No inline script tags
    assert not re.search(r"<script(?![^>]*src=)[^>]*>(?!<\/script>)", html, re.I), f"Inline script found in {route}"

    # No inline on* event handlers (e.g. onclick, onload, onchange)
    assert not re.search(r"\son[a-zA-Z]+\s*=", html, re.I), f"Inline on* event handler found in {route}"

    # No static officer key in HTML
    assert "X-Officer-Key" not in html
    assert "OFFICER_API_KEY" not in html
    assert "officer_key" not in html

    # Verify matching JS module exists on disk
    js_path = (
        Path(__file__).resolve().parent.parent
        / "app"
        / "web"
        / "static"
        / "js"
        / "pages"
        / js_file
    )
    assert js_path.is_file(), f"Missing JS module: {js_path}"

    # Check JS module does not reference static officer keys
    js_content = js_path.read_text(encoding="utf-8")
    assert "X-Officer-Key" not in js_content
    assert "OFFICER_API_KEY" not in js_content
    assert "officer_key" not in js_content
