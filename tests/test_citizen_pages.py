"""Tests for citizen web pages, module script references, and data-page attributes."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.rate_limit import global_rate_limiter
from app.main import app

CITIZEN_ROUTES_AND_MODULES = [
    ("/dashboard", "dashboard", "/assets/js/pages/dashboard.js"),
    ("/schemes", "schemes", "/assets/js/pages/schemes.js"),
    ("/schemes/RATION_BPL", "scheme_detail", "/assets/js/pages/scheme_detail.js"),
    ("/documents", "documents", "/assets/js/pages/documents.js"),
    ("/apply/RATION_BPL", "apply", "/assets/js/pages/apply.js"),
    ("/applications", "applications", "/assets/js/pages/applications.js"),
    ("/applications/APP-TEST-1234", "application_detail", "/assets/js/pages/application_detail.js"),
    ("/notifications", "notifications", "/assets/js/pages/notifications.js"),
]


@pytest.fixture(autouse=True)
def reset_rate_limits():
    global_rate_limiter.reset()
    yield
    global_rate_limiter.reset()


@pytest.mark.parametrize("route,page_name,script_path", CITIZEN_ROUTES_AND_MODULES)
def test_citizen_page_route_renders_and_loads_module(route: str, page_name: str, script_path: str):
    """Verify each citizen HTML route returns 200, sets data-page, and links its JS module."""
    client = TestClient(app)
    res = client.get(route)
    assert res.status_code == 200, f"Route {route} returned status {res.status_code}"
    html = res.text

    assert f'data-page="{page_name}"' in html, (
        f"Route {route} does not have data-page=\"{page_name}\""
    )
    assert f'src="{script_path}"' in html, (
        f"Route {route} does not reference script {script_path}"
    )
    assert 'type="module"' in html, f"Route {route} module script tag missing type=\"module\""

    # Static assets linked must actually exist on disk
    workspace_root = Path(__file__).resolve().parent.parent
    rel_path = script_path.replace("/assets/", "app/web/static/")
    disk_file = workspace_root / rel_path
    assert disk_file.is_file(), f"Referenced module file does not exist on disk: {disk_file}"


def test_scheme_meta_json_coverage():
    """Verify scheme_meta.json covers all 8 canonical schemes in en, hi, and kn."""
    workspace_root = Path(__file__).resolve().parent.parent
    meta_path = workspace_root / "app" / "web" / "static" / "data" / "scheme_meta.json"
    assert meta_path.is_file(), f"scheme_meta.json missing at {meta_path}"

    with open(meta_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    expected_schemes = [
        "AYUSHMAN_LITE",
        "POST_MATRIC_MERIT",
        "FIRST_GEN_TECH",
        "MSME_RETAIL_SHOP",
        "FOOD_STALL_PERMIT",
        "PENSION_SENIOR",
        "RATION_BPL",
        "HOUSING_SUBSIDY",
    ]

    for code in expected_schemes:
        assert code in data, f"Scheme {code} missing in scheme_meta.json"
        entry = data[code]
        assert "title" in entry and "short_description" in entry
        for lang in ("en", "hi", "kn"):
            assert lang in entry["title"], f"Missing {lang} title for {code}"
            assert lang in entry["short_description"], f"Missing {lang} short_description for {code}"
