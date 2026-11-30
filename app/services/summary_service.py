from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.cost_guard import cost_guard
from app.core.pii import mask_pii
from app.models.entities import CallSession, CallTurn
from app.services.gemini_resilience import call_with_resilience
from app.services.rule_engine import load_rules

logger = logging.getLogger(__name__)


class CallSummarySchema(BaseModel):
    intent: str
    schemes_discussed: list[str] = Field(default_factory=list)
    actions_taken: list[str] = Field(default_factory=list)
    application_refs: list[str] = Field(default_factory=list)
    documents_uploaded: list[str] = Field(default_factory=list)
    sentiment: Literal["positive", "neutral", "negative"] = "neutral"
    follow_up: Optional[str] = None
    language: str = "en"
    turn_count: int = 0
    duration_seconds: float = 0.0


def _deterministic_summary(session: CallSession, turns: list[CallTurn]) -> dict[str, Any]:
    """Generate deterministic summary without external LLM calls."""
    turn_count = len(turns)

    # Calculate duration
    start_time = session.started_at
    end_time = session.ended_at or session.last_activity_at or datetime.now(timezone.utc)
    if start_time and end_time:
        if not start_time.tzinfo:
            start_time = start_time.replace(tzinfo=timezone.utc)
        if not end_time.tzinfo:
            end_time = end_time.replace(tzinfo=timezone.utc)
        duration_seconds = max(0.0, (end_time - start_time).total_seconds())
    else:
        duration_seconds = 0.0

    user_turns = [t for t in turns if t.role == "user"]
    if not user_turns:
        return {
            "intent": "No user interaction",
            "schemes_discussed": [],
            "actions_taken": ["Call connected and ended without user speech"],
            "application_refs": [],
            "documents_uploaded": [],
            "sentiment": "neutral",
            "follow_up": None,
            "language": session.lang or "en",
            "turn_count": turn_count,
            "duration_seconds": round(duration_seconds, 2),
        }

    # Extract schemes discussed
    known_schemes = [s.get("code") for s in load_rules() if s.get("code")]
    schemes_found: set[str] = set()
    app_refs: set[str] = set()
    docs_uploaded: set[str] = set()
    actions: list[str] = []

    combined_text = " ".join(t.text for t in turns).lower()

    for sc in known_schemes:
        if sc and (sc.lower() in combined_text):
            schemes_found.add(sc)

    # Check turns tool_calls and application_ref
    for t in turns:
        if t.application_ref:
            app_refs.add(t.application_ref)

        for tc in t.tool_calls or []:
            if isinstance(tc, dict):
                args = tc.get("args") or tc.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except Exception:
                        args = {}
                sc = args.get("scheme_code")
                if sc:
                    schemes_found.add(sc)
                if tc.get("name") == "submit_application":
                    actions.append(f"Application submitted for {sc or 'scheme'}")
                elif tc.get("name") == "check_eligibility":
                    actions.append(f"Checked eligibility for {sc or 'scheme'}")
                elif tc.get("name") == "get_missing_docs":
                    actions.append(f"Checked missing documents for {sc or 'scheme'}")
                elif tc.get("name") == "get_vault_summary":
                    actions.append("Viewed citizen document vault")

        if t.source == "system_event" and "document" in t.text.lower():
            for dt in ["aadhaar", "income", "domicile", "caste", "marksheet", "shop_lease"]:
                if dt in t.text.lower():
                    docs_uploaded.add(dt)
                    actions.append(f"Uploaded and verified {dt} document")

    # App ref regex from text
    for ref_match in re.findall(r"\bAPP-[A-Z0-9-]+\b", combined_text.upper()):
        app_refs.add(ref_match)

    if app_refs and not any("submitted" in a.lower() for a in actions):
        actions.append(f"Application submitted (ref: {', '.join(sorted(app_refs))})")

    if not actions:
        if schemes_found:
            actions.append(f"Inquired about schemes: {', '.join(sorted(schemes_found))}")
        else:
            actions.append("General inquiry")

    # Intent detection
    if app_refs:
        intent = f"Apply for {', '.join(sorted(schemes_found)) or 'scheme'}"
    elif docs_uploaded:
        intent = "Mid-call document upload and verification"
    elif schemes_found:
        intent = f"Inquire and check eligibility for {', '.join(sorted(schemes_found))}"
    else:
        intent = "General scheme and citizen services inquiry"

    # Sentiment analysis (simple keyword heuristic)
    pos_words = {"thank", "thanks", "good", "great", "yes", "helpful", "धन्यवाद", "ಧನ್ಯವಾದ", "sukriya"}
    neg_words = {"bad", "angry", "wrong", "error", "fail", "failed", "problem", "issue", "ಸಮಸ್ಯೆ", "खराब"}

    has_pos = any(w in combined_text for w in pos_words)
    has_neg = any(w in combined_text for w in neg_words)

    if has_neg and not has_pos:
        sentiment = "negative"
    elif has_pos and not has_neg:
        sentiment = "positive"
    else:
        sentiment = "neutral"

    # Follow-up
    if app_refs:
        follow_up = f"Track status for application {sorted(app_refs)[0]}."
    elif docs_uploaded:
        follow_up = "Review newly verified documents in vault."
    elif schemes_found:
        follow_up = "Review eligibility criteria and required documents."
    else:
        follow_up = None

    summary = {
        "intent": mask_pii(intent),
        "schemes_discussed": sorted(list(schemes_found)),
        "actions_taken": [mask_pii(a) for a in actions],
        "application_refs": sorted(list(app_refs)),
        "documents_uploaded": sorted(list(docs_uploaded)),
        "sentiment": sentiment,
        "follow_up": mask_pii(follow_up) if follow_up else None,
        "language": session.lang or "en",
        "turn_count": turn_count,
        "duration_seconds": round(duration_seconds, 2),
    }

    return CallSummarySchema(**summary).model_dump()


async def generate_call_summary(session: CallSession, turns: list[CallTurn]) -> dict[str, Any]:
    """Generate call summary from MASKED turns using Gemini (if live) or deterministic fallback."""
    settings = get_settings()

    user_turns = [t for t in turns if t.role == "user"]
    if not user_turns or settings.DEMO_MODE or not settings.GEMINI_API_KEY:
        return _deterministic_summary(session, turns)

    if not cost_guard.can_call_llm():
        logger.info(
            "CostGuard: LLM_DAILY_CALL_LIMIT reached (%d calls today); falling back to deterministic summary",
            cost_guard.get_stats()["llm_calls_today"],
        )
        return _deterministic_summary(session, turns)

    # Live Gemini summarization
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        turns_repr = [
            {"role": t.role, "text": t.text, "application_ref": t.application_ref}
            for t in turns
        ]

        prompt = (
            "Analyze the following government assistance call transcript (all PII is masked) "
            "and output a concise summary JSON matching the required schema.\n"
            f"Transcript: {json.dumps(turns_repr)}\n"
            f"Language: {session.lang}\n"
        )

        async def _do_generate(model_name: str) -> Any:
            return await client.aio.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=CallSummarySchema,
                    temperature=0.1,
                ),
            )

        cost_guard.record_llm_call()
        response = await call_with_resilience(
            _do_generate,
            purpose="summary",
        )

        if response.text:
            parsed = json.loads(response.text)
            validated = CallSummarySchema(**parsed)
            # Ensure PII is masked in summary fields
            data = validated.model_dump()
            data["intent"] = mask_pii(data["intent"])
            data["actions_taken"] = [mask_pii(a) for a in data["actions_taken"]]
            if data["follow_up"]:
                data["follow_up"] = mask_pii(data["follow_up"])
            return data
    except Exception as exc:
        logger.warning("Gemini call summary failed: %s; falling back to deterministic summary", exc)

    return _deterministic_summary(session, turns)
