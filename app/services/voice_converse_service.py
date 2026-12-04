"""Database-grounded AI Voice Brain for JANASEVA AI (/api/v1/voice/converse & /audio)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import os
import re
from typing import Any, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.cost_guard import cost_guard
from app.core.guardrails import detect_injection, is_output_unsafe, sanitize_input_text
from app.models.entities import HealthcareFacility, HealthcareSlot
from app.schemas.voice import VoiceConverseAction, VoiceConverseResponse
from app.services.gemini_resilience import call_with_resilience, sanitize_text
from app.services.rule_engine import load_rules

logger = logging.getLogger(__name__)

SUPPORTED_LANGUAGES = {"en-IN", "kn-IN", "hi-IN"}

DEMO_PROMPTS: dict[str, list[str]] = {
    "en-IN": [
        "Register my retail shop with 4 employees",
        "Check Karnataka welfare schemes",
        "Find nearby healthcare support",
    ],
    "kn-IN": [
        "4 ನೌಕರರೊಂದಿಗೆ ನನ್ನ ಅಂಗಡಿಯನ್ನು ನೋಂದಾಯಿಸಿ",
        "ಕರ್ನಾಟಕ ಕಲ್ಯಾಣ ಯೋಜನೆಗಳನ್ನು ಪರಿಶೀಲಿಸಿ",
        "ಹತ್ತಿರದ ಆರೋಗ್ಯ ಕೇಂದ್ರಗಳನ್ನು ಹುಡುಕಿ",
    ],
    "hi-IN": [
        "4 कर्मचारियों के साथ मेरी दुकान पंजीकृत करें",
        "कर्नाटक कल्याण योजनाएं देखें",
        "नजदीकी स्वास्थ्य केंद्र खोजें",
    ],
}


def normalize_voice_language(raw_lang: Optional[str]) -> str:
    """Normalize language code to one of en-IN, kn-IN, hi-IN."""
    val = (raw_lang or "en-IN").strip().lower()
    if val.startswith("kn"):
        return "kn-IN"
    if val.startswith("hi"):
        return "hi-IN"
    return "en-IN"


def normalize_page_route(raw_page: Optional[str]) -> str:
    """Normalize frontend pathnames so /shop-registration and /shop map consistently."""
    page = (raw_page or "/").strip() or "/"
    if not page.startswith("/"):
        page = "/" + page
    path_only = page.split("?")[0].rstrip("/") or "/"
    if path_only == "/shop-registration":
        return "/shop"
    if path_only == "/welfare-schemes":
        return "/schemes"
    return path_only


def _is_gemini_configured(api_key: Optional[str]) -> bool:
    if not api_key:
        return False
    stripped = api_key.strip()
    if not stripped or stripped == "your_gemini_api_key_here":
        return False
    return True


async def load_db_grounding_context(db: AsyncSession) -> dict[str, Any]:
    """Load real schemes and live SQLite healthcare facilities & open slots."""
    schemes = load_rules()
    scheme_summaries: list[dict[str, Any]] = []
    for s in schemes:
        scheme_summaries.append(
            {
                "code": s.get("code"),
                "name": s.get("name"),
                "domain": s.get("domain"),
                "required_docs": s.get("required_docs", []),
                "user_inputs": [
                    {
                        "field": inp.get("field"),
                        "type": inp.get("type"),
                    }
                    for inp in (s.get("user_inputs") or [])
                    if isinstance(inp, dict) and inp.get("field")
                ],
                "criteria": [
                    c.get("reason")
                    for c in (s.get("criteria") or [])
                    if isinstance(c, dict) and c.get("reason")
                ],
            }
        )

    now_utc = datetime.now(timezone.utc)
    fac_stmt = select(HealthcareFacility).order_by(HealthcareFacility.id.asc())
    facilities = (await db.execute(fac_stmt)).scalars().all()

    slot_stmt = (
        select(
            HealthcareSlot.facility_id,
            func.count(HealthcareSlot.id),
        )
        .where(
            HealthcareSlot.slot_time > now_utc,
            HealthcareSlot.booked < HealthcareSlot.capacity,
        )
        .group_by(HealthcareSlot.facility_id)
    )
    slot_counts = dict((await db.execute(slot_stmt)).all())

    facility_summaries: list[dict[str, Any]] = []
    for fac in facilities:
        facility_summaries.append(
            {
                "id": fac.id,
                "name": fac.name,
                "type": fac.facility_type,
                "pincode": fac.pincode,
                "specialties": fac.specialties or [],
                "upcoming_open_slots": int(slot_counts.get(fac.id, 0)),
            }
        )

    return {
        "schemes": scheme_summaries,
        "facilities": facility_summaries,
        "routes": {
            "home": "/",
            "welfare_schemes": "/schemes",
            "healthcare": "/healthcare",
            "shop_registration": "/shop",
        },
    }


def _extract_shop_fields(text: str) -> dict[str, Any]:
    lower = text.lower()
    fields: dict[str, Any] = {}

    if any(kw in lower for kw in ("food", "stall", "kiosk", "bakery", "canteen", "tea", "snack", "ಆಹಾರ", "खाद्य")):
        fields["scheme_code"] = "FOOD_STALL_PERMIT"
    elif any(kw in lower for kw in ("retail", "msme", "store", "shop", "trade", "enterprise", "ಅಂಗಡಿ", "दुकान", "व्यापार")):
        fields["scheme_code"] = "MSME_RETAIL_SHOP"

    emp_match = re.search(
        r"(\d+)\s*(?:employees?|staff|workers?|people|persons|members|ನೌಕರ(?:ರು|ರ)?|कर्मचार(?:ी|ियों))",
        lower,
    )
    if not emp_match:
        emp_match = re.search(r"(?:with|having|has|employees?|staff)\s+(\d+)\b", lower)
    if emp_match:
        fields["employee_count"] = max(0, min(500, int(emp_match.group(1))))

    name_match = re.search(
        r'(?:named|called|name\s+is|shop\s+name\s+is|shop\s+name)\s+["\']?([A-Za-z0-9 &.\'-]{2,60})["\']?',
        text,
        re.IGNORECASE,
    )
    if not name_match:
        quoted = re.search(r'["\']([A-Za-z0-9 &.\'-]{2,60})["\']', text)
        if quoted:
            name_match = quoted
    if name_match:
        candidate = name_match.group(1).strip().strip("\"'.,!?")
        # Strip trailing employee clause if captured
        candidate = re.sub(r"\s+with\s+\d+.*$", "", candidate, flags=re.IGNORECASE).strip().strip("\"'.,!?")
        if len(candidate) >= 2:
            fields["shop_name"] = candidate

    if any(kw in lower for kw in ("not commercial", "non-commercial", "residential zone", "not in a commercial")):
        fields["commercial_zone"] = False
    elif any(kw in lower for kw in ("commercial zone", "commercial area", "authorized zone", "market area")):
        fields["commercial_zone"] = True
    elif "employee_count" in fields or "shop_name" in fields:
        # Default commercial_zone confirmation when user is actively filling shop registration via voice
        fields["commercial_zone"] = True

    return fields


def _extract_healthcare_fields(text: str) -> dict[str, Any]:
    lower = text.lower()
    fields: dict[str, Any] = {}

    pin_match = re.search(r"\b(\d{6})\b", text)
    if pin_match:
        fields["pincode"] = pin_match.group(1)

    if any(kw in lower for kw in ("pediatric", "child", "baby", "kids", "ಮಕ್ಕಳ", "बाल")):
        fields["specialty"] = "pediatrics"
    elif any(kw in lower for kw in ("gynecol", "women", "maternity", "pregnant", "ಸ್ತ್ರೀ", "स्त्री", "महिला")):
        fields["specialty"] = "gynecology"
    elif any(kw in lower for kw in ("dental", "tooth", "teeth", "dentist", "ದಂತ", "दंत", "दांत")):
        fields["specialty"] = "dental"
    elif any(kw in lower for kw in ("eye", "vision", "ophthalm", "ಕಣ್ಣು", "ನೇತ್ರ", "नेत्र", "आंख")):
        fields["specialty"] = "eye"
    elif any(kw in lower for kw in ("general", "fever", "doctor", "opd", "clinic", "phc", "chc")):
        fields["specialty"] = "general_medicine"

    return fields


def _extract_welfare_fields(text: str) -> dict[str, Any]:
    lower = text.lower()
    fields: dict[str, Any] = {}

    if any(kw in lower for kw in ("scholarship", "student", "merit", "tech", "puc", "ವಿದ್ಯಾರ್ಥಿ", "छात्रवृत्ति")):
        fields["domain"] = "scholarship"
        if "first" in lower or "tech" in lower:
            fields["search"] = "First Generation"
        elif "merit" in lower or "post" in lower:
            fields["search"] = "Merit"
    elif any(kw in lower for kw in ("pension", "senior", "elder", "ಪಿಂಚಣಿ", "पेंशन")):
        fields["domain"] = "welfare"
        fields["search"] = "Pension"
    elif any(kw in lower for kw in ("ration", "bpl", "food", "rice", "ರೇಷನ್", "राशन")):
        fields["domain"] = "welfare"
        fields["search"] = "Ration"
    elif any(kw in lower for kw in ("housing", "awas", "home", "ಮನೆ", "ವಸತಿ", "आवास")):
        fields["domain"] = "welfare"
        fields["search"] = "Housing"
    elif any(kw in lower for kw in ("welfare", "scheme", "yojana", "ಯೋಜನೆ", "योजना")):
        fields["domain"] = "welfare"

    return fields


def _detect_intent(text: str, current_page: str) -> str:
    lower = text.lower()

    shop_kws = (
        "shop", "store", "retail", "trade licen", "commercial", "food stall", "kiosk",
        "bakery", "msme", "employee", "staff", "dukan", "dukaan", "form a",
        "ಅಂಗಡಿ", "ವ್ಯಾಪಾರ", "ನೌಕರ", "दुकान", "व्यापार", "कर्मचारी",
    )
    health_kws = (
        "health", "hospital", "clinic", "phc", "chc", "doctor", "appointment",
        "slot", "medical", "dental", "eye", "pediatric", "gynecol", "ayushman",
        "ಆರೋಗ್ಯ", "ಆಸ್ಪತ್ರೆ", "ವೈದ್ಯ", "स्वास्थ्य", "अस्पताल", "डॉक्टर",
    )
    welfare_kws = (
        "welfare", "scheme", "pension", "ration", "bpl", "housing", "awas",
        "scholarship", "student", "merit", "subsidy", "grant",
        "ಯೋಜನೆ", "ಪಿಂಚಣಿ", "ರೇಷನ್", "ವಿದ್ಯಾರ್ಥಿ", "योजना", "पेंशन", "राशन", "छात्रवृत्ति",
    )

    if any(kw in lower for kw in shop_kws):
        return "shop_registration"
    if any(kw in lower for kw in health_kws):
        return "healthcare"
    if any(kw in lower for kw in welfare_kws):
        return "welfare"

    # Page-aware tie-breaker when user says "fill it" / "check eligibility" / gives a number
    if current_page == "/shop" and (re.search(r"\d+", lower) or "check" in lower or "eligible" in lower):
        return "shop_registration"
    if current_page == "/healthcare" and (re.search(r"\b\d{6}\b", lower) or "search" in lower):
        return "healthcare"
    if current_page == "/schemes" and ("filter" in lower or "search" in lower or "show" in lower):
        return "welfare"

    return "general"


def _localized_text(lang: str, en: str, kn: str, hi: str) -> str:
    if lang == "kn-IN":
        return kn
    if lang == "hi-IN":
        return hi
    return en


def rule_based_converse(
    transcript: str,
    language: str,
    current_page: str,
    grounding: dict[str, Any],
    session_id: Optional[str] = None,
) -> VoiceConverseResponse:
    """Deterministic SQLite-grounded fallback responder (never raises)."""
    lang = normalize_voice_language(language)
    page = normalize_page_route(current_page)
    clean_text = sanitize_input_text(transcript or "")
    sid = session_id or str(uuid.uuid4())

    if detect_injection(clean_text):
        msg = _localized_text(
            lang,
            "I can only help with Karnataka citizen welfare schemes, healthcare clinics, and shop registration.",
            "ನಾನು ಕರ್ನಾಟಕ ಕಲ್ಯಾಣ ಯೋಜನೆಗಳು, ಆರೋಗ್ಯ ಸೇವೆಗಳು ಮತ್ತು ಅಂಗಡಿ ನೋಂದಣಿಗೆ ಮಾತ್ರ ಸಹಾಯ ಮಾಡಬಲ್ಲೆ.",
            "मैं केवल कर्नाटक कल्याण योजनाओं, स्वास्थ्य सेवाओं और दुकान पंजीकरण में मदद कर सकता हूँ।",
        )
        return VoiceConverseResponse(
            reply_text=msg,
            spoken_text=msg,
            language=lang,
            intent="general",
            action=VoiceConverseAction(type="none", route=page, fields={}),
            suggested_prompts=DEMO_PROMPTS[lang],
            transcript=clean_text,
            session_id=sid,
        )

    intent = _detect_intent(clean_text, page)
    schemes = grounding.get("schemes", [])
    facilities = grounding.get("facilities", [])
    lower = clean_text.lower()

    if intent == "shop_registration":
        fields = _extract_shop_fields(clean_text)
        shop_schemes = [s for s in schemes if s.get("domain") == "shop"]
        target_code = fields.get("scheme_code") or (shop_schemes[0]["code"] if shop_schemes else "MSME_RETAIL_SHOP")
        if "scheme_code" not in fields:
            fields["scheme_code"] = target_code
        target_scheme = next((s for s in shop_schemes if s.get("code") == target_code), None)
        scheme_name = (target_scheme or {}).get("name", "MSME Retail Enterprise Trade Licence")
        req_docs = ", ".join((target_scheme or {}).get("required_docs", ["aadhaar", "shop_lease"]))

        wants_check = any(kw in lower for kw in ("check", "eligib", "verify", "submit", "ಪರಿಶೀಲ", "जांच"))
        if page != "/shop":
            action_type = "navigate"
        elif wants_check:
            action_type = "check_eligibility"
        else:
            action_type = "fill_form"

        emp_str = f" with {fields['employee_count']} employees" if "employee_count" in fields else ""
        en_reply = (
            f"For {scheme_name}{emp_str}, required vault documents are {req_docs}. "
            + ("Opening Shop Registration and filling your enterprise details now." if page != "/shop" else "I have filled your Shop Registration form fields.")
        )
        kn_reply = (
            f"{scheme_name} ನೋಂದಣಿಗೆ {req_docs} ದಾಖಲೆಗಳು ಅಗತ್ಯವಿದೆ. "
            + ("ಅಂಗಡಿ ನೋಂದಣಿ ಪುಟವನ್ನು ತೆರೆದು ವಿವರಗಳನ್ನು ಭರ್ತಿ ಮಾಡುತ್ತಿದ್ದೇನೆ." if page != "/shop" else "ಅಂಗಡಿ ನೋಂದಣಿ ಫಾರ್ಮ್ ವಿವರಗಳನ್ನು ಭರ್ತಿ ಮಾಡಲಾಗಿದೆ.")
        )
        hi_reply = (
            f"{scheme_name} के लिए {req_docs} दस्तावेज़ आवश्यक हैं। "
            + ("दुकान पंजीकरण पृष्ठ खोलकर विवरण भर रहा हूँ।" if page != "/shop" else "दुकान पंजीकरण फॉर्म के विवरण भर दिए गए हैं।")
        )
        reply = _localized_text(lang, en_reply, kn_reply, hi_reply)
        spoken = _localized_text(
            lang,
            f"Opening {scheme_name}{emp_str}." if page != "/shop" else f"Filled {scheme_name}{emp_str} on your form.",
            f"{scheme_name} ವಿವರಗಳನ್ನು ಭರ್ತಿ ಮಾಡಲಾಗುತ್ತಿದೆ.",
            f"{scheme_name} का विवरण भरा जा रहा है।",
        )
        return VoiceConverseResponse(
            reply_text=reply,
            spoken_text=spoken,
            language=lang,
            intent="shop_registration",
            action=VoiceConverseAction(type=action_type, route="/shop", fields=fields),
            suggested_prompts=[
                "Check trade licence eligibility",
                "Register a food stall with 3 employees",
                "What documents are required for shop registration?",
            ]
            if lang == "en-IN"
            else DEMO_PROMPTS[lang],
            transcript=clean_text,
            session_id=sid,
        )

    if intent == "healthcare":
        fields = _extract_healthcare_fields(clean_text)
        matched_facs = facilities
        if fields.get("pincode"):
            pin_matches = [f for f in facilities if f.get("pincode") == fields["pincode"]]
            if pin_matches:
                matched_facs = pin_matches
        if fields.get("specialty"):
            spec_matches = [f for f in matched_facs if fields["specialty"] in (f.get("specialties") or [])]
            if spec_matches:
                matched_facs = spec_matches

        top_names = ", ".join(f["name"] for f in matched_facs[:2]) or "Shivajinagar Primary Health Centre"
        total_slots = sum(int(f.get("upcoming_open_slots", 0)) for f in matched_facs)

        action_type = "navigate" if page != "/healthcare" else "fill_form"
        en_reply = (
            f"Found {len(matched_facs)} healthcare facilities ({top_names}) with {total_slots} upcoming consultation slots. "
            + ("Opening the Healthcare portal." if page != "/healthcare" else "Updated your Healthcare search filters.")
        )
        kn_reply = (
            f"{len(matched_facs)} ಆರೋಗ್ಯ ಕೇಂದ್ರಗಳು ({top_names}) ಮತ್ತು {total_slots} ಸ್ಲಾಟ್‌ಗಳು ಲಭ್ಯವಿವೆ. "
            + ("ಆರೋಗ್ಯ ಸೇವೆ ಪುಟವನ್ನು ತೆರೆಯುತ್ತಿದ್ದೇನೆ." if page != "/healthcare" else "ಆರೋಗ್ಯ ಹುಡುಕಾಟ ಫಿಲ್ಟರ್‌ಗಳನ್ನು ನವೀಕರಿಸಲಾಗಿದೆ.")
        )
        hi_reply = (
            f"{len(matched_facs)} स्वास्थ्य केंद्र ({top_names}) और {total_slots} उपलब्ध स्लॉट मिले हैं। "
            + ("स्वास्थ्य सेवा पृष्ठ खोल रहा हूँ।" if page != "/healthcare" else "स्वास्थ्य खोज फ़िल्टर अपडेट कर दिए गए हैं।")
        )
        reply = _localized_text(lang, en_reply, kn_reply, hi_reply)
        spoken = _localized_text(
            lang,
            f"Found {len(matched_facs)} facilities including {top_names}.",
            f"{top_names} ಸೇರಿದಂತೆ {len(matched_facs)} ಆರೋಗ್ಯ ಕೇಂದ್ರಗಳು ಕಂಡುಬಂದಿವೆ.",
            f"{top_names} सहित {len(matched_facs)} स्वास्थ्य केंद्र मिले हैं।",
        )
        return VoiceConverseResponse(
            reply_text=reply,
            spoken_text=spoken,
            language=lang,
            intent="healthcare",
            action=VoiceConverseAction(type=action_type, route="/healthcare", fields=fields),
            suggested_prompts=[
                "Find dental clinic in pincode 560001",
                "Show pediatrics healthcare centers",
                "Check Karnataka welfare schemes",
            ]
            if lang == "en-IN"
            else DEMO_PROMPTS[lang],
            transcript=clean_text,
            session_id=sid,
        )

    if intent == "welfare":
        fields = _extract_welfare_fields(clean_text)
        domain_filter = fields.get("domain")
        matching = [
            s for s in schemes
            if (not domain_filter or s.get("domain") == domain_filter)
            and s.get("domain") != "shop"
        ]
        if not matching:
            matching = [s for s in schemes if s.get("domain") in ("welfare", "scholarship", "health")]
        names_preview = ", ".join(s["name"] for s in matching[:3])
        action_type = "navigate" if page != "/schemes" else "fill_form"

        en_reply = (
            f"Karnataka offers {len(matching)} active public schemes in this category, including {names_preview}. "
            + ("Opening Welfare Schemes." if page != "/schemes" else "Filtered the Welfare Schemes catalog.")
        )
        kn_reply = (
            f"ಈ ವಿಭಾಗದಲ್ಲಿ {len(matching)} ಸಕ್ರಿಯ ಯೋಜನೆಗಳಿವೆ: {names_preview}. "
            + ("ಕಲ್ಯಾಣ ಯೋಜನೆಗಳ ಪುಟವನ್ನು ತೆರೆಯುತ್ತಿದ್ದೇನೆ." if page != "/schemes" else "ಯೋಜನೆಗಳ ಪಟ್ಟಿಯನ್ನು ಫಿಲ್ಟರ್ ಮಾಡಲಾಗಿದೆ.")
        )
        hi_reply = (
            f"इस श्रेणी में {len(matching)} सक्रिय योजनाएं उपलब्ध हैं, जिनमें {names_preview} शामिल हैं। "
            + ("कल्याण योजना पृष्ठ खोल रहा हूँ।" if page != "/schemes" else "योजना सूची फ़िल्टर कर दी गई है।")
        )
        reply = _localized_text(lang, en_reply, kn_reply, hi_reply)
        spoken = _localized_text(
            lang,
            f"Showing {len(matching)} Karnataka schemes including {matching[0]['name'] if matching else 'welfare programs'}.",
            f"{len(matching)} ಕರ್ನಾಟಕ ಯೋಜನೆಗಳನ್ನು ತೋರಿಸಲಾಗುತ್ತಿದೆ.",
            f"{len(matching)} कर्नाटक योजनाएं दिखाई जा रही हैं।",
        )
        return VoiceConverseResponse(
            reply_text=reply,
            spoken_text=spoken,
            language=lang,
            intent="welfare",
            action=VoiceConverseAction(type=action_type, route="/schemes", fields=fields),
            suggested_prompts=[
                "Show student scholarships",
                "Register my retail shop with 4 employees",
                "Find nearby healthcare support",
            ]
            if lang == "en-IN"
            else DEMO_PROMPTS[lang],
            transcript=clean_text,
            session_id=sid,
        )

    # General fallback grounded in DB totals
    en_reply = (
        f"Namaste! I am JanaSeva Voice Assistant. I can help you explore {len(schemes)} Karnataka schemes, "
        f"locate {len(facilities)} healthcare centres, or register a commercial shop."
    )
    kn_reply = (
        f"ನಮಸ್ಕಾರ! ನಾನು ಜನಸೇವಾ ಧ್ವನಿ ಸಹಾಯಕ. {len(schemes)} ಯೋಜನೆಗಳು, "
        f"{len(facilities)} ಆರೋಗ್ಯ ಕೇಂದ್ರಗಳು ಮತ್ತು ಅಂಗಡಿ ನೋಂದಣಿಗೆ ನಾನು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ."
    )
    hi_reply = (
        f"नमस्ते! मैं जनसेवा वॉइस असिस्टेंट हूँ। मैं {len(schemes)} योजनाओं, "
        f"{len(facilities)} स्वास्थ्य केंद्रों और दुकान पंजीकरण में आपकी सहायता कर सकता हूँ।"
    )
    reply = _localized_text(lang, en_reply, kn_reply, hi_reply)
    return VoiceConverseResponse(
        reply_text=reply,
        spoken_text=reply,
        language=lang,
        intent="general",
        action=VoiceConverseAction(type="none", route=page, fields={}),
        suggested_prompts=DEMO_PROMPTS[lang],
        transcript=clean_text,
        session_id=sid,
    )


def _build_system_prompt(language: str, current_page: str, grounding: dict[str, Any], is_audio: bool = False) -> str:
    lang_label = {"en-IN": "English (India)", "kn-IN": "Kannada", "hi-IN": "Hindi"}.get(language, "English (India)")
    grounding_json = json.dumps(grounding, ensure_ascii=False)
    audio_rule = (
        'Include "transcript": "<verbatim short user speech transcript>" in the JSON output. '
        if is_audio
        else ""
    )
    return (
        "You are JanaSeva Voice Assistant for Karnataka Citizen Welfare, Healthcare, and Commercial Shop Registration.\n"
        f"Respond strictly in {lang_label} ({language}). Current user page: {current_page}.\n"
        "You MUST ground every scheme, required document, facility name, pincode, and route strictly in this database snapshot:\n"
        f"{grounding_json}\n\n"
        "Valid routes are ONLY: '/', '/schemes', '/healthcare', '/shop'.\n"
        "For Shop Registration form fields, use keys inside action.fields from: "
        "'scheme_code' ('MSME_RETAIL_SHOP' or 'FOOD_STALL_PERMIT'), 'shop_name' (string), "
        "'employee_count' (integer), 'commercial_zone' (boolean).\n"
        "For Healthcare filters, use keys in action.fields: 'specialty' (general_medicine|pediatrics|gynecology|dental|eye), 'pincode' (6 digits).\n"
        "For Welfare Schemes filters, use keys in action.fields: 'domain' (welfare|scholarship|health), 'search' (string).\n"
        "Choose action.type:\n"
        "- 'navigate' when user asks about a domain whose route differs from current_page (include extracted fields too).\n"
        "- 'fill_form' when user is already on the target route and wants to populate/filter fields.\n"
        "- 'check_eligibility' when user is on '/shop' and explicitly asks to check eligibility.\n"
        "- 'none' for general greetings or pure Q&A.\n"
        f"{audio_rule}"
        "Return ONLY valid JSON with keys: "
        '"reply_text", "spoken_text" (short TTS sentence <= 25 words), "language", '
        '"intent" ("welfare"|"healthcare"|"shop_registration"|"general"), '
        '"action" ({"type", "route", "fields"}), and "suggested_prompts" (array of 3 short strings).'
    )


def _parse_gemini_json(
    raw_text: str,
    language: str,
    current_page: str,
    fallback_transcript: str,
    session_id: str,
) -> Optional[VoiceConverseResponse]:
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
    except Exception:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except Exception:
            return None

    if not isinstance(data, dict):
        return None

    reply_text = str(data.get("reply_text") or "").strip()
    spoken_text = str(data.get("spoken_text") or reply_text).strip()
    if not reply_text or is_output_unsafe(reply_text) or is_output_unsafe(spoken_text):
        return None

    intent = data.get("intent")
    if intent not in ("welfare", "healthcare", "shop_registration", "general"):
        intent = "general"

    raw_action = data.get("action") if isinstance(data.get("action"), dict) else {}
    action_type = raw_action.get("type")
    if action_type not in ("navigate", "fill_form", "check_eligibility", "none"):
        action_type = "none"

    route = normalize_page_route(str(raw_action.get("route") or current_page))
    if route not in ("/", "/schemes", "/healthcare", "/shop"):
        route = current_page

    fields = raw_action.get("fields") if isinstance(raw_action.get("fields"), dict) else {}
    prompts = [str(p).strip() for p in (data.get("suggested_prompts") or []) if str(p).strip()][:3]
    if not prompts:
        prompts = DEMO_PROMPTS[language]

    transcript_val = str(data.get("transcript") or fallback_transcript or "").strip() or None

    return VoiceConverseResponse(
        reply_text=reply_text,
        spoken_text=spoken_text,
        language=language,
        intent=intent,
        action=VoiceConverseAction(type=action_type, route=route, fields=fields),
        suggested_prompts=prompts,
        transcript=transcript_val,
        session_id=session_id,
    )


async def converse_text(
    db: AsyncSession,
    transcript: str,
    language: str = "en-IN",
    current_page: str = "/",
    session_id: Optional[str] = None,
) -> VoiceConverseResponse:
    """Handle a voice/text transcript via Gemini with bulletproof SQLite rule-based fallback."""
    lang = normalize_voice_language(language)
    page = normalize_page_route(current_page)
    sid = session_id or str(uuid.uuid4())
    clean_transcript = sanitize_input_text(transcript or "")

    grounding = await load_db_grounding_context(db)

    if detect_injection(clean_transcript):
        return rule_based_converse(clean_transcript, lang, page, grounding, sid)

    settings = get_settings()
    api_key = os.getenv("GEMINI_API_KEY") or settings.GEMINI_API_KEY
    if _is_gemini_configured(api_key) and cost_guard.can_call_llm():
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            sys_prompt = _build_system_prompt(lang, page, grounding, is_audio=False)
            configured_model = os.getenv("GEMINI_MODEL") or settings.GEMINI_MODEL or "gemini-3.5-flash-lite"

            async def _call(model_name: str) -> Any:
                target_model = configured_model or model_name
                return await client.aio.models.generate_content(
                    model=target_model,
                    contents=f"User says ({lang}): {clean_transcript}",
                    config=types.GenerateContentConfig(
                        system_instruction=sys_prompt,
                        temperature=0.2,
                        response_mime_type="application/json",
                    ),
                )

            cost_guard.record_llm_call()
            resp = await call_with_resilience(_call, purpose="chat")
            raw_text = getattr(resp, "text", "") or ""
            parsed = _parse_gemini_json(raw_text, lang, page, clean_transcript, sid)
            if parsed is not None:
                return parsed
        except Exception as exc:
            logger.warning("Voice converse Gemini fallback triggered: %s", sanitize_text(str(exc)))

    return rule_based_converse(clean_transcript, lang, page, grounding, sid)


async def converse_audio(
    db: AsyncSession,
    audio_bytes: bytes,
    mime_type: str,
    language: str = "en-IN",
    current_page: str = "/",
    session_id: Optional[str] = None,
) -> VoiceConverseResponse:
    """Handle uploaded microphone audio directly via Gemini multimodal API with safe fallback."""
    lang = normalize_voice_language(language)
    page = normalize_page_route(current_page)
    sid = session_id or str(uuid.uuid4())
    clean_mime = (mime_type or "audio/webm").split(";")[0].strip().lower()

    grounding = await load_db_grounding_context(db)
    settings = get_settings()
    api_key = os.getenv("GEMINI_API_KEY") or settings.GEMINI_API_KEY

    if _is_gemini_configured(api_key) and cost_guard.can_call_llm() and audio_bytes:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            sys_prompt = _build_system_prompt(lang, page, grounding, is_audio=True)
            configured_model = os.getenv("GEMINI_MODEL") or settings.GEMINI_MODEL or "gemini-3.5-flash-lite"
            audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=clean_mime)

            async def _call(model_name: str) -> Any:
                target_model = configured_model or model_name
                return await client.aio.models.generate_content(
                    model=target_model,
                    contents=[
                        audio_part,
                        f"Listen to this citizen voice query in {lang}, transcribe it, and respond with the structured JSON.",
                    ],
                    config=types.GenerateContentConfig(
                        system_instruction=sys_prompt,
                        temperature=0.2,
                        response_mime_type="application/json",
                    ),
                )

            cost_guard.record_llm_call()
            resp = await call_with_resilience(_call, purpose="chat")
            raw_text = getattr(resp, "text", "") or ""
            parsed = _parse_gemini_json(raw_text, lang, page, "", sid)
            if parsed is not None:
                return parsed
        except Exception as exc:
            logger.warning("Voice audio Gemini fallback triggered: %s", sanitize_text(str(exc)))

    # Fallback when offline / unconfigured / rate-limited: return a valid helpful response (never 500)
    fallback_msg = _localized_text(
        lang,
        "I received your audio clip, but cloud voice transcription is unavailable offline. Please type your request or tap a quick prompt below.",
        "ನಿಮ್ಮ ಆಡಿಯೋ ಸ್ವೀಕರಿಸಲಾಗಿದೆ, ಆದರೆ ಆಫ್‌ಲೈನ್ ಮೋಡ್‌ನಲ್ಲಿ ಧ್ವನಿ ಲಿಪ್ಯಂತರ ಲಭ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ಟೈಪ್ ಮಾಡಿ ಅಥವಾ ಕೆಳಗಿನ ಆಯ್ಕೆಯನ್ನು ಒತ್ತಿ.",
        "आपका ऑडियो प्राप्त हुआ, लेकिन ऑफ़लाइन मोड में वॉइस ट्रांसक्रिप्शन उपलब्ध नहीं है। कृपया टाइप करें या नीचे दिए गए विकल्प को चुनें।",
    )
    return VoiceConverseResponse(
        reply_text=fallback_msg,
        spoken_text=fallback_msg,
        language=lang,
        intent="general",
        action=VoiceConverseAction(type="none", route=page, fields={}),
        suggested_prompts=DEMO_PROMPTS[lang],
        transcript="",
        session_id=sid,
    )
