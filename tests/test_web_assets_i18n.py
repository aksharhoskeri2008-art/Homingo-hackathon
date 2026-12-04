"""Tests verifying i18n key completeness and asset reference validity across all web templates."""

from __future__ import annotations

import json
from pathlib import Path
import re

from fastapi.testclient import TestClient

from app.main import app

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = REPO_ROOT / "app" / "web" / "templates"
STATIC_DIR = REPO_ROOT / "app" / "web" / "static"
I18N_FILE = STATIC_DIR / "js" / "i18n.js"
SCHEME_META_FILE = STATIC_DIR / "data" / "scheme_meta.json"


def _extract_i18n_js_keys() -> tuple[set[str], set[str], set[str]]:
    """Extract translation keys for en, hi, and kn from i18n.js."""
    content = I18N_FILE.read_text(encoding="utf-8")
    hi_idx = content.find("hi:")
    kn_idx = content.find("kn:")
    assert hi_idx > 0 and kn_idx > hi_idx, "Could not locate language blocks in i18n.js"

    en_block = content[:hi_idx]
    hi_block = content[hi_idx:kn_idx]
    kn_block = content[kn_idx:]

    key_regex = re.compile(r"'([a-zA-Z0-9_\.]*)'\s*:")
    en_keys = set(key_regex.findall(en_block))
    hi_keys = set(key_regex.findall(hi_block))
    kn_keys = set(key_regex.findall(kn_block))
    return en_keys, hi_keys, kn_keys


def test_i18n_keys_match_in_all_languages():
    """Verify that every translation key defined in i18n.js exists in en, hi, and kn."""
    en_keys, hi_keys, kn_keys = _extract_i18n_js_keys()
    assert len(en_keys) > 0, "No English i18n keys found"

    # en vs hi
    missing_in_hi = en_keys - hi_keys
    extra_in_hi = hi_keys - en_keys
    assert not missing_in_hi, f"Keys present in en but missing in hi: {missing_in_hi}"
    assert not extra_in_hi, f"Keys present in hi but missing in en: {extra_in_hi}"

    # en vs kn
    missing_in_kn = en_keys - kn_keys
    extra_in_kn = kn_keys - en_keys
    assert not missing_in_kn, f"Keys present in en but missing in kn: {missing_in_kn}"
    assert not extra_in_kn, f"Keys present in kn but missing in en: {extra_in_kn}"


def test_templates_use_valid_i18n_keys():
    """Verify that all data-i18n and data-i18n-placeholder attributes reference valid keys."""
    en_keys, _, _ = _extract_i18n_js_keys()

    template_keys: set[str] = set()
    attr_regex = re.compile(r'data-i18n(?:-placeholder)?=["\']([^"\']+)["\']')

    for html_file in TEMPLATES_DIR.rglob("*.html"):
        text = html_file.read_text(encoding="utf-8")
        for key in attr_regex.findall(text):
            template_keys.add(key)

    assert len(template_keys) > 0, "No template i18n attributes found"
    missing_keys = template_keys - en_keys
    assert not missing_keys, f"Templates reference missing i18n keys: {missing_keys}"


def test_scheme_meta_i18n_completeness():
    """Verify that scheme_meta.json has en, hi, and kn entries for all fields."""
    assert SCHEME_META_FILE.is_file(), "scheme_meta.json file not found"
    data = json.loads(SCHEME_META_FILE.read_text(encoding="utf-8"))
    assert len(data) > 0, "No schemes found in scheme_meta.json"

    required_langs = {"en", "hi", "kn"}
    required_fields = {"title", "short_description", "benefits", "category"}

    for scheme_code, scheme_data in data.items():
        for field in required_fields:
            assert field in scheme_data, f"Scheme {scheme_code} missing field {field}"
            lang_dict = scheme_data[field]
            assert isinstance(lang_dict, dict), f"Scheme {scheme_code} field {field} must be a dict"
            missing_langs = required_langs - set(lang_dict.keys())
            assert not missing_langs, f"Scheme {scheme_code} field {field} missing langs: {missing_langs}"
            for lang in required_langs:
                assert lang_dict[lang].strip(), f"Scheme {scheme_code} field {field} [{lang}] is empty"


def test_no_template_references_missing_asset():
    """Verify that every /assets/... path referenced in templates exists on disk and resolves via HTTP."""
    client = TestClient(app)
    asset_regex = re.compile(r'/assets/([a-zA-Z0-9_\-\./]+)')

    referenced_assets: set[str] = set()
    for html_file in TEMPLATES_DIR.rglob("*.html"):
        content = html_file.read_text(encoding="utf-8")
        for match in asset_regex.findall(content):
            referenced_assets.add(match)

    assert len(referenced_assets) > 0, "No /assets/ references found in templates"

    # Disk existence check
    for asset_rel in sorted(referenced_assets):
        disk_path = STATIC_DIR / Path(asset_rel)
        assert disk_path.is_file(), f"Template references missing asset on disk: {disk_path} (from /assets/{asset_rel})"

    # HTTP route check
    for asset_rel in sorted(referenced_assets):
        res = client.get(f"/assets/{asset_rel}")
        assert res.status_code == 200, f"HTTP GET /assets/{asset_rel} returned {res.status_code}"


def test_home_public_service_domains_i18n_and_localstorage():
    """Verify home.html wires all Public Service Domains elements to data-i18n and i18n.js has kn/hi strings + localStorage."""
    home_html = (TEMPLATES_DIR / "citizen" / "home.html").read_text(encoding="utf-8")
    expected_keys = [
        "home.domains.heading",
        "home.domains.subtitle",
        "home.domains.welfare.title",
        "home.domains.welfare.desc",
        "home.domains.welfare.cta",
        "home.domains.healthcare.title",
        "home.domains.healthcare.desc",
        "home.domains.healthcare.cta",
        "home.domains.scholarship.title",
        "home.domains.scholarship.desc",
        "home.domains.scholarship.cta",
        "home.domains.shop.title",
        "home.domains.shop.desc",
        "home.domains.shop.cta",
        "home.domains.documents.title",
        "home.domains.documents.desc",
        "home.domains.documents.cta",
        "home.domains.officer.title",
        "home.domains.officer.desc",
        "home.domains.officer.cta",
    ]
    for key in expected_keys:
        assert f'data-i18n="{key}"' in home_html, f"Missing data-i18n=\"{key}\" in home.html"

    i18n_js = I18N_FILE.read_text(encoding="utf-8")
    assert "localStorage" in i18n_js
    assert "ಸಾರ್ವಜನಿಕ ಸೇವಾ ವಿಭಾಗಗಳು" in i18n_js
    assert "लोक सेवा क्षेत्र" in i18n_js
    assert "ಅಂಗಡಿ ನೋಂದಣಿ" in i18n_js
    assert "दुकान पंजीकरण" in i18n_js
    assert "ಅಧಿಕಾರಿಗಳ ವಿಭಾಗ" in i18n_js
    assert "अधिकारी डेस्क" in i18n_js
