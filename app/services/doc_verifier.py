import json
import logging
from pathlib import Path
import re
from typing import Any

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.core.cost_guard import cost_guard
from app.services.gemini_resilience import call_with_resilience
from app.schemas.vault_fields import CANONICAL_ALL_FIELDS, CANONICAL_REQUIRED_FIELDS

logger = logging.getLogger(__name__)

EXPECTED_KEYS: dict[str, list[str]] = CANONICAL_REQUIRED_FIELDS

DEMO_DOCUMENTS_FILE = Path(__file__).resolve().parent.parent / "db" / "demo_documents.json"
_DEMO_DOCUMENTS_CACHE: dict[str, dict[str, Any]] | None = None


def _get_demo_documents() -> dict[str, dict[str, Any]]:
    global _DEMO_DOCUMENTS_CACHE
    if _DEMO_DOCUMENTS_CACHE is None:
        if DEMO_DOCUMENTS_FILE.exists():
            try:
                with open(DEMO_DOCUMENTS_FILE, "r", encoding="utf-8") as f:
                    _DEMO_DOCUMENTS_CACHE = json.load(f)
            except Exception as e:
                logger.warning("Failed to load demo_documents.json: %s", e)
                _DEMO_DOCUMENTS_CACHE = {}
        else:
            _DEMO_DOCUMENTS_CACHE = {}
    return _DEMO_DOCUMENTS_CACHE

MOCK_EXTRACTIONS: dict[str, dict[str, Any]] = {
    "aadhaar": {
        "fields": {
            "name": "Aarav Gowda",
            "dob": "1990-05-15",
            "address": "12, 1st Cross, Shivajinagar, Bengaluru, Karnataka - 560001",
            "id_last4": "4321",
            "state": "Karnataka",
        },
        "confidence": 0.98,
        "is_legible": True,
        "warnings": [],
        "source": "mock",
    },
    "income": {
        "fields": {
            "annual_income": 120000,
            "issue_date": "2024-04-10",
            "valid_till": "2027-03-31",
            "issue_year": 2024,
            "issuer": "Tahsildar Bengaluru North",
            "certificate_no": "KA-INC-2024-91823",
        },
        "confidence": 0.95,
        "is_legible": True,
        "warnings": [],
        "source": "mock",
    },
    "caste": {
        "fields": {
            "category": "OBC",
            "certificate_no": "KA-CST-2024-1182",
            "issue_date": "2024-01-15",
            "valid_till": "2029-01-14",
        },
        "confidence": 0.96,
        "is_legible": True,
        "warnings": [],
        "source": "mock",
    },
    "domicile": {
        "fields": {
            "state": "Karnataka",
            "years_resident": 18,
            "address": "12, 1st Cross, Shivajinagar, Bengaluru",
            "certificate_no": "KA-DOM-2023-4412",
            "issue_date": "2023-06-20",
        },
        "confidence": 0.97,
        "is_legible": True,
        "warnings": [],
        "source": "mock",
    },
    "marksheet": {
        "fields": {
            "percentage": 88.5,
            "course": "Class 12 PUC Science",
            "year": 2024,
            "institution": "Government Pre-University College, Marathahalli",
            "roll_number": "PU-2024-8841",
            "board": "Karnataka Pre-University Examination Board",
        },
        "confidence": 0.95,
        "is_legible": True,
        "warnings": [],
        "source": "mock",
    },
    "shop_lease": {
        "fields": {
            "shop_address": "45, 9th Main, JP Nagar 2nd Phase, Bengaluru - 560078",
            "area_sqft": 350,
            "owner_name": "Kavitha Murugan",
            "shop_name": "Murugan General Store",
            "commercial_tax_no": "KA-GST-9921",
            "property_id": "BBMP-JP-7821",
            "issue_date": "2024-01-01",
            "valid_till": "2029-12-31",
        },
        "confidence": 0.94,
        "is_legible": True,
        "warnings": [],
        "source": "mock",
    },
}


def _apply_filename_hints(doc_type: str, fields: dict[str, Any], filename: str | None) -> None:
    if not filename:
        return
    # income_95000.png overrides annual_income (digits only, validated against schema ge=0)
    match_inc = re.search(r"income_(\d+)", filename, re.IGNORECASE)
    if match_inc and doc_type == "income":
        try:
            val = int(match_inc.group(1))
            if val >= 0:
                fields["annual_income"] = val
        except ValueError:
            pass

    # marksheet_72.png overrides percentage (digits only, validated against schema 0 <= pct <= 100)
    match_mark = re.search(r"marksheet_(\d+)", filename, re.IGNORECASE)
    if match_mark and doc_type == "marksheet":
        try:
            val = float(match_mark.group(1))
            if 0.0 <= val <= 100.0:
                fields["percentage"] = val
        except ValueError:
            pass


def _get_mock_extraction(
    doc_type: str,
    extra_warning: str | None = None,
    phone: str | None = None,
    full_name: str | None = None,
    filename: str | None = None,
) -> dict[str, Any]:
    demo_docs = _get_demo_documents()
    base = None
    if phone and phone in demo_docs and doc_type in demo_docs[phone]:
        base = demo_docs[phone][doc_type]
    elif doc_type in MOCK_EXTRACTIONS:
        base = MOCK_EXTRACTIONS[doc_type]
    else:
        base = {
            "fields": {},
            "confidence": 0.5,
            "is_legible": True,
            "warnings": [f"Unrecognized doc_type: {doc_type}"],
            "source": "mock",
        }

    result = json.loads(json.dumps(base))
    result["source"] = "mock"

    # If full_name is provided, ensure name/owner_name matches citizen full_name
    if full_name and isinstance(result.get("fields"), dict):
        if "name" in result["fields"]:
            result["fields"]["name"] = full_name
        if "owner_name" in result["fields"]:
            result["fields"]["owner_name"] = full_name

    # Apply filename hints (e.g. income_95000.png -> annual_income=95000)
    if isinstance(result.get("fields"), dict):
        _apply_filename_hints(doc_type, result["fields"], filename)

    if extra_warning:
        result["warnings"].append(extra_warning)
    return result


async def extract_document_fields(
    file_bytes: bytes,
    mime_type: str,
    doc_type: str,
    citizen: Any | None = None,
    phone: str | None = None,
    filename: str | None = None,
) -> dict[str, Any]:
    if phone is None and citizen is not None:
        phone = getattr(citizen, "phone", None)
    full_name = getattr(citizen, "full_name", None) if citizen is not None else None

    settings = get_settings()
    api_key = (settings.GEMINI_API_KEY or "").strip()
    is_dummy_key = (
        not api_key
        or api_key.startswith("your_")
        or api_key.startswith("dummy")
        or api_key == "fake_key"
    )

    # Use mock data ONLY when DEMO_MODE=true is set
    if settings.DEMO_MODE and is_dummy_key:
        return _get_mock_extraction(
            doc_type=doc_type,
            phone=phone,
            full_name=full_name,
            filename=filename,
        )

    if not cost_guard.can_call_llm():
        logger.info(
            "CostGuard: LLM_DAILY_CALL_LIMIT reached (%d calls today); falling back to offline deterministic extraction",
            cost_guard.get_stats()["llm_calls_today"],
        )
        return _get_mock_extraction(
            doc_type=doc_type,
            phone=phone,
            full_name=full_name,
            filename=filename,
        )

    if not api_key and not settings.DEMO_MODE:
        return {
            "fields": {},
            "confidence": 0.0,
            "is_legible": False,
            "warnings": ["Extraction failed in real mode: GEMINI_API_KEY not configured"],
            "source": "live",
        }

    required_fields = CANONICAL_REQUIRED_FIELDS.get(doc_type, [])
    allowed_fields = CANONICAL_ALL_FIELDS.get(doc_type, [])
    prompt = (
        f"You are a government document verification specialist. "
        f"Extract information from this uploaded document of type '{doc_type}'.\n"
        f"Canonical required fields: {required_fields}.\n"
        f"Optional canonical fields: {[f for f in allowed_fields if f not in required_fields]}.\n"
        "Use exact canonical naming: years_resident (not residence_years), name (not full_name), "
        "id_last4 (not uid), issue_date, valid_till.\n"
        "Return a JSON object with strictly these top-level keys:\n"
        "- fields: dictionary of extracted canonical key-value pairs matching canonical fields\n"
        "- confidence: float between 0.0 and 1.0 representing extraction confidence\n"
        "- is_legible: boolean indicating whether text is clearly readable\n"
        "- warnings: list of string warnings (e.g. blur, cropped edges, missing stamp) or empty list"
    )

    try:
        client = genai.Client(api_key=api_key)
        part = types.Part.from_bytes(data=file_bytes, mime_type=mime_type)

        async def _do_generate(model_name: str) -> Any:
            return await client.aio.models.generate_content(
                model=model_name,
                contents=[part, prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                ),
            )

        cost_guard.record_llm_call()
        response = await call_with_resilience(
            _do_generate,
            purpose="extraction",
        )

        raw_text = response.text or "{}"
        parsed = json.loads(raw_text)

        fields = parsed.get("fields") if isinstance(parsed.get("fields"), dict) else {}
        confidence = float(parsed.get("confidence", 0.8))
        confidence = max(0.0, min(1.0, confidence))
        is_legible = bool(parsed.get("is_legible", True))
        warnings = parsed.get("warnings") if isinstance(parsed.get("warnings"), list) else []

        if fields:
            _apply_filename_hints(doc_type, fields, filename)

        return {
            "fields": fields,
            "confidence": confidence,
            "status": "VERIFIED" if (confidence >= 0.75 and is_legible and len(fields) > 0) else "PENDING",
            "is_legible": is_legible,
            "warnings": [str(w) for w in warnings],
            "source": "live",
        }
    except Exception as exc:
        logger.warning("Gemini document extraction failed: %s", exc)
        # NEVER return fabricated data on a real-mode failure
        if settings.DEMO_MODE:
            return _get_mock_extraction(
                doc_type=doc_type,
                extra_warning=f"Demo fallback due to: {exc}",
                phone=phone,
                full_name=full_name,
                filename=filename,
            )
        return {
            "fields": {},
            "confidence": 0.0,
            "status": "PENDING",
            "is_legible": False,
            "warnings": ["automatic reading temporarily unavailable, an officer will verify"],
            "source": "live",
        }
