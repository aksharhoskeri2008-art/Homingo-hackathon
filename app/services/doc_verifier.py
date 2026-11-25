import json
import logging
from typing import Any

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.schemas.vault_fields import CANONICAL_ALL_FIELDS, CANONICAL_REQUIRED_FIELDS

logger = logging.getLogger(__name__)

EXPECTED_KEYS: dict[str, list[str]] = CANONICAL_REQUIRED_FIELDS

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


def _get_mock_extraction(doc_type: str, extra_warning: str | None = None) -> dict[str, Any]:
    base = MOCK_EXTRACTIONS.get(
        doc_type,
        {
            "fields": {},
            "confidence": 0.5,
            "is_legible": True,
            "warnings": [f"Unrecognized doc_type: {doc_type}"],
            "source": "mock",
        },
    )
    result = json.loads(json.dumps(base))
    result["source"] = "mock"
    if extra_warning:
        result["warnings"].append(extra_warning)
    return result


async def extract_document_fields(
    file_bytes: bytes,
    mime_type: str,
    doc_type: str,
) -> dict[str, Any]:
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
        return _get_mock_extraction(doc_type)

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
        response = await client.aio.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=[part, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            ),
        )

        raw_text = response.text or "{}"
        parsed = json.loads(raw_text)

        fields = parsed.get("fields") if isinstance(parsed.get("fields"), dict) else {}
        confidence = float(parsed.get("confidence", 0.8))
        confidence = max(0.0, min(1.0, confidence))
        is_legible = bool(parsed.get("is_legible", True))
        warnings = parsed.get("warnings") if isinstance(parsed.get("warnings"), list) else []

        return {
            "fields": fields,
            "confidence": confidence,
            "is_legible": is_legible,
            "warnings": [str(w) for w in warnings],
            "source": "live",
        }
    except Exception as exc:
        logger.warning("Gemini document extraction failed: %s", exc)
        # NEVER return fabricated data on a real-mode failure
        if settings.DEMO_MODE:
            return _get_mock_extraction(doc_type, extra_warning=f"Demo fallback due to: {exc}")
        return {
            "fields": {},
            "confidence": 0.0,
            "is_legible": False,
            "warnings": [f"Extraction failed in real mode: {exc}"],
            "source": "live",
        }
