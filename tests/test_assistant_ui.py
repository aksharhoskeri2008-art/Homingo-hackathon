"""Tests for citizen assistant drawer and voice screen markup inclusion and exclusion."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.rate_limit import global_rate_limiter
from app.main import app

CITIZEN_PAGES_WITH_ASSISTANT = [
    "/",
    "/dashboard",
    "/schemes",
    "/schemes/RATION_BPL",
    "/documents",
    "/apply/RATION_BPL",
    "/applications",
    "/applications/APP-TEST-1234",
    "/notifications",
    "/healthcare",
    "/shop",
]

PAGES_WITHOUT_ASSISTANT = [
    "/login",
    "/register",
    "/officer/login",
    "/officer",
    "/officer/queue",
    "/officer/applications/APP-TEST-1234",
    "/officer/documents",
    "/officer/calls",
]


@pytest.fixture(autouse=True)
def reset_rate_limits():
    global_rate_limiter.reset()
    yield
    global_rate_limiter.reset()


@pytest.mark.parametrize("route", CITIZEN_PAGES_WITH_ASSISTANT)
def test_assistant_markup_present_in_citizen_pages(route: str):
    """Verify assistant and voice markup is rendered on citizen content pages."""
    client = TestClient(app)
    res = client.get(route)
    assert res.status_code == 200, f"Route {route} returned {res.status_code}"
    html = res.text

    assert 'id="janasevaAssistantContainer"' in html, (
        f"Route {route} missing janasevaAssistantContainer"
    )
    assert 'id="assistantDrawer"' in html, f"Route {route} missing assistantDrawer"
    assert 'id="voicePanelOverlay"' in html, f"Route {route} missing voicePanelOverlay"
    assert 'src="/assets/js/assistant.js"' in html, (
        f"Route {route} missing assistant.js module script tag"
    )


@pytest.mark.parametrize("route", PAGES_WITHOUT_ASSISTANT)
def test_assistant_markup_excluded_from_login_and_officer_pages(route: str):
    """Verify assistant markup is strictly excluded from login pages and officer layouts."""
    client = TestClient(app)
    res = client.get(route)
    assert res.status_code == 200, f"Route {route} returned {res.status_code}"
    html = res.text

    assert 'id="janasevaAssistantContainer"' not in html, (
        f"Route {route} should NOT contain janasevaAssistantContainer"
    )
    assert 'id="assistantDrawer"' not in html, (
        f"Route {route} should NOT contain assistantDrawer"
    )
    assert 'id="voicePanelOverlay"' not in html, (
        f"Route {route} should NOT contain voicePanelOverlay"
    )
    assert 'src="/assets/js/assistant.js"' not in html, (
        f"Route {route} should NOT reference assistant.js"
    )


def test_pcm_worklet_file_served_and_valid():
    """Verify pcm-worklet.js is served under /assets/js/ and registers pcm-worklet-processor."""
    client = TestClient(app)
    res = client.get("/assets/js/pcm-worklet.js")
    assert res.status_code == 200
    content = res.text
    assert "pcm-worklet-processor" in content
    assert "registerProcessor" in content
    assert "AudioWorkletProcessor" in content

    # Check file exists on disk
    worklet_path = (
        Path(__file__).resolve().parent.parent / "app" / "web" / "static" / "js" / "pcm-worklet.js"
    )
    assert worklet_path.is_file()
