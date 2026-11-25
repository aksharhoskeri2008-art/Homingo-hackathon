from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
import re
from typing import Any, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import AssistSession, Citizen
from app.services.application_service import create_application
from app.services.i18n import t
from app.services.rule_engine import evaluate_eligibility, load_rules
from app.services.vault_service import get_citizen_vault

logger = logging.getLogger(__name__)


def classify_confirmation(message: str, lang: str = "en") -> str:
    """Classify confirmation or rejection intent matching whole words/phrases only in en, hi, kn.

    Returns:
        'CONFIRM', 'REJECT', or 'AMBIGUOUS'
    """
    text = message.strip().lower()

    # Negated or uncertain phrases: always NOT confirmation
    negated_pattern = re.compile(
        r"(?:\b(not\s+sure|unsure|maybe|confused|dont\s+know|don't\s+know|can't\s+say|cannot\s+say|not\s+really|gottilla|gothilla)\b)",
        re.IGNORECASE,
    )
    if negated_pattern.search(text):
        return "AMBIGUOUS"

    # Rejection patterns (whole words / phrases only)
    reject_pattern = re.compile(
        r"(?:\b(no|nope|cancel|stop|reject|don't|dont|do\s+not|not\s+now|never|nahi|nahin|na|mat\s+karo|illa|beda|bedave\s+beda)\b|नहीं|ना|मत\s*करो|ಇಲ್ಲ|ಬೇಡ)",
        re.IGNORECASE,
    )

    # Confirmation patterns (whole words / phrases only)
    confirm_pattern = re.compile(
        r"(?:\b(yes|yeah|yep|yup|sure|ok|okay|confirm|proceed|agree|please\s+submit|submit\s+now|submit|apply\s+now|apply|haan|ha|sahi|avashya|theek|houdu|haudu|sari|kandita)\b|हाँ|हां|सही|अवश्य|ठीक|ಹೌದು|ಸರಿ|ಖಂಡಿತ)",
        re.IGNORECASE,
    )

    is_reject = bool(reject_pattern.search(text))
    is_confirm = bool(confirm_pattern.search(text))

    # Rejection (e.g. "no", "don't", "don't submit", "nahi", "illa") always takes precedence over confirm words
    if is_reject:
        return "REJECT"
    if is_confirm:
        return "CONFIRM"
    return "AMBIGUOUS"


async def get_or_create_session(
    db: AsyncSession,
    citizen_id: int,
    session_id: Optional[str] = None,
) -> AssistSession:
    """Retrieve or create an AssistSession tied to a citizen, enforcing access control and expiration."""
    now = datetime.now(timezone.utc)
    if session_id:
        stmt = select(AssistSession).where(AssistSession.id == session_id)
        res = await db.execute(stmt)
        session_obj = res.scalar_one_or_none()
        if session_obj is not None:
            # Enforce requirement 5: citizen_id must match, 404 otherwise
            if session_obj.citizen_id != citizen_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Session not found or belongs to another citizen",
                )
            # Expire after 30 minutes idle
            up_time = session_obj.updated_at
            if up_time:
                if not up_time.tzinfo:
                    up_time = up_time.replace(tzinfo=timezone.utc)
                if (now - up_time).total_seconds() > 30 * 60:
                    session_obj.history = []
                    session_obj.pending_confirmation = None
                    session_obj.last_scheme_code = None
            return session_obj

    # Create new session if session_id is None or not found
    new_sid = session_id or str(uuid.uuid4())
    session_obj = AssistSession(
        id=new_sid,
        citizen_id=citizen_id,
        history=[],
        pending_confirmation=None,
        last_scheme_code=None,
        updated_at=now,
    )
    db.add(session_obj)
    await db.flush()
    return session_obj


def append_turn_and_cap_history(
    session_obj: AssistSession,
    role: str,
    content: str,
) -> None:
    """Append a conversational turn to session history and cap at 20 turns."""
    history = list(session_obj.history or [])
    history.append({
        "role": role,
        "content": content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    if len(history) > 20:
        history = history[-20:]
    session_obj.history = history
    session_obj.updated_at = datetime.now(timezone.utc)


def ensure_next_step(reply: str, default_next_step: str, lang: str = "en") -> str:
    """Enforce requirement (c): assistant response must always end with a single next step."""
    lower = reply.lower()
    markers = ["next step:", "next step", "अगला कदम:", "अगला कदम", "ಮುಂದಿನ ಹಂತ:", "ಮುಂದಿನ ಹಂತ"]
    if any(marker in lower for marker in markers):
        return reply.strip()

    prefix = t("common.next_step_prefix", lang)
    return f"{reply.strip()}\n\n{prefix} {default_next_step.strip()}"


class AssistService:
    def __init__(self) -> None:
        self.settings = get_settings()

    # --- Tool 1: list_schemes ---
    def list_schemes(self, domain: Optional[str] = None) -> list[dict[str, Any]]:
        """List available government welfare and scholarship schemes."""
        schemes = load_rules(domain=domain)
        return [
            {
                "code": s.get("code"),
                "name": s.get("name"),
                "domain": s.get("domain"),
                "required_docs": s.get("required_docs", []),
            }
            for s in schemes
        ]

    # --- Tool 2: check_eligibility ---
    async def check_eligibility(
        self,
        db: AsyncSession,
        citizen_id: int,
        scheme_code: str,
        extra_inputs: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Check citizen eligibility for a specific scheme using vault profile and documents."""
        vault = await get_citizen_vault(db, citizen_id)
        vault_profile = vault.get("verified_profile", {})
        vault_documents = vault.get("documents", [])
        verified_doc_types = [d["doc_type"] for d in vault_documents]

        eval_result = evaluate_eligibility(
            scheme_code=scheme_code,
            vault_profile=vault_profile,
            verified_doc_types=verified_doc_types,
            extra_inputs=extra_inputs,
            vault_documents=vault_documents,
        )
        return eval_result

    # --- Tool 3: get_vault_summary ---
    async def get_vault_summary(
        self,
        db: AsyncSession,
        citizen_id: int,
    ) -> dict[str, Any]:
        """Get summary of citizen's verified documents and profile."""
        vault = await get_citizen_vault(db, citizen_id)
        docs = vault.get("documents", [])
        return {
            "citizen_id": citizen_id,
            "verified_docs": [d["doc_type"] for d in docs if d.get("status") == "VERIFIED"],
            "pending_or_review_docs": [
                {"doc_type": d["doc_type"], "status": d.get("status"), "warnings": d.get("warnings", [])}
                for d in docs
                if d.get("status") != "VERIFIED"
            ],
            "verified_profile": vault.get("verified_profile", {}),
            "total_documents": len(docs),
        }

    # --- Tool 4: get_missing_docs ---
    async def get_missing_docs(
        self,
        db: AsyncSession,
        citizen_id: int,
        scheme_code: str,
    ) -> dict[str, Any]:
        """Get list of missing documents required for a scheme."""
        all_schemes = load_rules()
        target = next((s for s in all_schemes if s.get("code") == scheme_code), None)
        if not target:
            return {"scheme_code": scheme_code, "error": f"Unknown scheme {scheme_code}", "missing_docs": []}

        vault = await get_citizen_vault(db, citizen_id)
        verified_types = {
            d["doc_type"] for d in vault.get("documents", []) if d.get("status") == "VERIFIED"
        }
        required_docs = target.get("required_docs", [])
        missing = [doc for doc in required_docs if doc not in verified_types]
        return {
            "scheme_code": scheme_code,
            "scheme_name": target.get("name"),
            "required_docs": required_docs,
            "verified_docs": list(verified_types),
            "missing_docs": missing,
        }

    # --- Tool 5: submit_application ---
    async def submit_application(
        self,
        db: AsyncSession,
        citizen: Citizen,
        scheme_code: str,
        domain: Optional[str] = None,
        is_confirmed: bool = False,
        extra_inputs: Optional[dict[str, Any]] = None,
        transcript_snippet: Optional[str] = None,
    ) -> dict[str, Any]:
        """Submit an application after explicit citizen confirmation via unified application_service."""
        if not is_confirmed:
            return {
                "status": "CONFIRMATION_REQUIRED",
                "scheme_code": scheme_code,
                "message": (
                    f"Application submission for {scheme_code} requires explicit confirmation. "
                    "Ask the citizen to confirm by replying YES."
                ),
            }

        form_data = dict(extra_inputs) if extra_inputs else {}

        app_obj, _ = await create_application(
            db=db,
            citizen=citizen,
            scheme_code=scheme_code,
            form_data=form_data,
            channel="assist",
            transcript_snippet=transcript_snippet,
            domain=domain,
        )

        return {
            "status": "SUBMITTED",
            "ref_no": app_obj.ref_no,
            "scheme_code": app_obj.scheme_code,
            "application_status": app_obj.status,
            "recommendation": app_obj.rule_report.get("recommendation"),
            "explanation": app_obj.rule_report.get("explanation"),
            "ignored_inputs": app_obj.rule_report.get("ignored_inputs", []),
        }

    async def process_turn(
        self,
        db: AsyncSession,
        citizen: Citizen,
        message: str,
        lang: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Process a citizen message through Gemini function calling or deterministic fallback."""
        effective_lang = lang or citizen.preferred_lang or "en"
        session_obj = await get_or_create_session(db, citizen.id, session_id)

        # Store incoming user message in conversation turn history (capped at 20)
        append_turn_and_cap_history(session_obj, "user", message)
        await db.commit()

        # Try Gemini function calling first if API key is provided and not in DEMO_MODE
        if self.settings.GEMINI_API_KEY and not self.settings.DEMO_MODE:
            try:
                res = await self._gemini_function_calling_turn(
                    db=db,
                    citizen=citizen,
                    message=message,
                    lang=effective_lang,
                    session_obj=session_obj,
                )
                if res:
                    return res
            except Exception as e:
                logger.exception("Gemini assist turn encountered error, falling back to deterministic mode: %s", e)

        # Deterministic scripted fallback (guarantees zero demo failures)
        res = await self._deterministic_fallback_turn(
            db=db,
            citizen=citizen,
            message=message,
            lang=effective_lang,
            session_obj=session_obj,
        )
        return res

    async def _gemini_function_calling_turn(
        self,
        db: AsyncSession,
        citizen: Citizen,
        message: str,
        lang: str,
        session_obj: AssistSession,
    ) -> Optional[dict[str, Any]]:
        """Call Gemini model with client.aio and manual function calling loop."""
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.settings.GEMINI_API_KEY)

        # Define tool closures
        def tool_list_schemes(domain: Optional[str] = None) -> list[dict[str, Any]]:
            return self.list_schemes(domain=domain)

        async def tool_check_eligibility(
            scheme_code: str, extra_inputs: Optional[dict[str, Any]] = None
        ) -> dict[str, Any]:
            return await self.check_eligibility(db, citizen.id, scheme_code, extra_inputs=extra_inputs)

        async def tool_get_vault_summary() -> dict[str, Any]:
            return await self.get_vault_summary(db, citizen.id)

        async def tool_get_missing_docs(scheme_code: str) -> dict[str, Any]:
            return await self.get_missing_docs(db, citizen.id, scheme_code)

        async def tool_submit_application(scheme_code: str, domain: Optional[str] = None) -> dict[str, Any]:
            # Requirement 6: tool_submit_application must NEVER submit; only sets pending_confirmation
            all_schemes = load_rules()
            target_obj = next((s for s in all_schemes if s.get("code") == scheme_code), None)
            resolved_domain = (target_obj.get("domain") if target_obj else None) or domain or "welfare"
            session_obj.pending_confirmation = {"scheme_code": scheme_code, "domain": resolved_domain}
            return {
                "needs_confirmation": True,
                "summary": f"Application for {scheme_code} ({resolved_domain}) is prepared. Awaiting citizen confirmation.",
            }

        # Check if citizen is responding to a pending confirmation
        pending = session_obj.pending_confirmation
        if pending:
            decision = classify_confirmation(message, lang)
            if decision == "CONFIRM":
                scheme_code = pending["scheme_code"]
                domain = pending.get("domain")
                sub_res = await asyncio.shield(
                    self.submit_application(
                        db=db,
                        citizen=citizen,
                        scheme_code=scheme_code,
                        domain=domain,
                        is_confirmed=True,
                        transcript_snippet=message,
                    )
                )
                session_obj.pending_confirmation = None
                ref_no = sub_res.get("ref_no")
                reply = (
                    f"{t('assist.submitted', lang, scheme_name=scheme_code, ref_no=ref_no)}\n\n"
                    f"{t('common.next_step_prefix', lang)} {t('assist.submitted_next_step', lang, ref_no=ref_no)}"
                )
                append_turn_and_cap_history(session_obj, "assistant", reply)
                await db.commit()
                return {
                    "reply": ensure_next_step(reply, f"Track application with {ref_no}.", lang),
                    "suggested_actions": ["Track Application", "View My Vault", "Explore Other Schemes"],
                    "application_ref": ref_no,
                    "session_id": session_obj.id,
                    "mode": "live",
                }
            elif decision == "REJECT":
                session_obj.pending_confirmation = None
                reply = (
                    f"{t('assist.cancelled', lang, scheme_name=pending.get('scheme_code', ''))}\n\n"
                    f"{t('common.next_step_prefix', lang)} {t('assist.cancelled_next_step', lang)}"
                )
                append_turn_and_cap_history(session_obj, "assistant", reply)
                await db.commit()
                return {
                    "reply": reply,
                    "suggested_actions": ["List Schemes", "Check My Vault"],
                    "application_ref": None,
                    "session_id": session_obj.id,
                    "mode": "live",
                }
            else:
                # Ambiguous reply when confirmation is pending -> ask again, never submit
                scheme_code = pending["scheme_code"]
                reply = (
                    f"{t('assist.ambiguous_confirmation', lang, scheme_name=scheme_code)}\n\n"
                    f"{t('common.next_step_prefix', lang)} {t('assist.ambiguous_confirmation_next_step', lang)}"
                )
                append_turn_and_cap_history(session_obj, "assistant", reply)
                await db.commit()
                return {
                    "reply": reply,
                    "suggested_actions": ["YES, confirm and submit", "No, cancel"],
                    "application_ref": None,
                    "session_id": session_obj.id,
                    "mode": "live",
                }

        system_instruction = (
            f"You are GovAI Assistant, a friendly and official government assistant. "
            f"Citizen Preferred Language: {lang}. "
            f"CRITICAL RULES:\n"
            f"1. Answer ONLY from tool results. NEVER invent scheme rules, income limits, or document requirements.\n"
            f"2. Always respond in {lang}.\n"
            f"3. Always end your response with a single clear next step (e.g. 'Next step: Please upload your income certificate').\n"
            f"4. NEVER submit applications without explicit citizen confirmation. Call tool_submit_application to prepare submission and request confirmation.\n"
        )

        # Build contents from history
        contents: list[Any] = []
        for h in (session_obj.history or [])[-10:]:
            role = "user" if h["role"] == "user" else "model"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=h["content"])]))

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[
                tool_list_schemes,
                tool_check_eligibility,
                tool_get_vault_summary,
                tool_get_missing_docs,
                tool_submit_application,
            ],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.1,
        )

        # Manual function calling loop (max 4 tool rounds)
        rounds = 0
        max_rounds = 4
        while rounds < max_rounds:
            rounds += 1
            response = await client.aio.models.generate_content(
                model=self.settings.GEMINI_MODEL,
                contents=contents,
                config=config,
            )

            if not response.function_calls:
                reply_text = response.text or "I have processed your request."
                clean_reply = ensure_next_step(reply_text, "Tell me how I can assist you further.", lang)
                append_turn_and_cap_history(session_obj, "assistant", clean_reply)
                await db.commit()
                return {
                    "reply": clean_reply,
                    "suggested_actions": ["List Schemes", "Check Eligibility", "View Vault"],
                    "application_ref": None,
                    "session_id": session_obj.id,
                    "mode": "live",
                }

            if response.candidates and response.candidates[0].content:
                contents.append(response.candidates[0].content)

            parts = []
            for call in response.function_calls:
                fname = call.name
                fargs = call.args or {}
                if fname == "tool_list_schemes":
                    fres = tool_list_schemes(domain=fargs.get("domain"))
                elif fname == "tool_check_eligibility":
                    fres = await tool_check_eligibility(
                        scheme_code=fargs.get("scheme_code"),
                        extra_inputs=fargs.get("extra_inputs"),
                    )
                elif fname == "tool_get_vault_summary":
                    fres = await tool_get_vault_summary()
                elif fname == "tool_get_missing_docs":
                    fres = await tool_get_missing_docs(scheme_code=fargs.get("scheme_code"))
                elif fname == "tool_submit_application":
                    fres = await tool_submit_application(
                        scheme_code=fargs.get("scheme_code"),
                        domain=fargs.get("domain"),
                    )
                else:
                    fres = {"error": f"Unknown tool: {fname}"}
                parts.append(types.Part.from_function_response(name=fname, response={"result": fres}))

            contents.append(types.Content(role="user", parts=parts))

        return None

    async def _deterministic_fallback_turn(
        self,
        db: AsyncSession,
        citizen: Citizen,
        message: str,
        lang: str,
        session_obj: AssistSession,
    ) -> dict[str, Any]:
        """Deterministic scripted fallback covering all tools and rules with zero LLM dependence."""
        msg = message.strip().lower()
        pending = session_obj.pending_confirmation
        next_step_pfx = t("common.next_step_prefix", lang)

        # 1. Affirmative / Rejection confirmation of pending submission
        if pending:
            decision = classify_confirmation(message, lang)
            if decision == "REJECT":
                session_obj.pending_confirmation = None
                cancelled_msg = t("assist.cancelled", lang, scheme_name=pending.get("scheme_code", ""))
                next_step = t("assist.cancelled_next_step", lang)
                reply = f"{cancelled_msg}\n\n{next_step_pfx} {next_step}"
                append_turn_and_cap_history(session_obj, "assistant", reply)
                await db.commit()
                return {
                    "reply": reply,
                    "suggested_actions": ["List Schemes", "Check My Vault"],
                    "application_ref": None,
                    "session_id": session_obj.id,
                    "mode": "fallback",
                }

            if decision == "CONFIRM":
                scheme_code = pending["scheme_code"]
                domain = pending.get("domain")
                sub_res = await asyncio.shield(
                    self.submit_application(
                        db=db,
                        citizen=citizen,
                        scheme_code=scheme_code,
                        domain=domain,
                        is_confirmed=True,
                        transcript_snippet=message,
                    )
                )
                session_obj.pending_confirmation = None
                ref_no = sub_res.get("ref_no")

                submitted_msg = t("assist.submitted", lang, scheme_name=scheme_code, ref_no=ref_no)
                next_step = t("assist.submitted_next_step", lang, ref_no=ref_no)
                reply = f"{submitted_msg}\n\n{next_step_pfx} {next_step}"

                append_turn_and_cap_history(session_obj, "assistant", reply)
                await db.commit()
                return {
                    "reply": reply,
                    "suggested_actions": ["Track Application", "View My Vault", "List Schemes"],
                    "application_ref": ref_no,
                    "session_id": session_obj.id,
                    "mode": "fallback",
                }

            # Ambiguous reply during pending confirmation: ask again, NEVER submit!
            scheme_code = pending["scheme_code"]
            ambig_msg = t("assist.ambiguous_confirmation", lang, scheme_name=scheme_code)
            next_step = t("assist.ambiguous_confirmation_next_step", lang)
            reply = f"{ambig_msg}\n\n{next_step_pfx} {next_step}"
            append_turn_and_cap_history(session_obj, "assistant", reply)
            await db.commit()
            return {
                "reply": reply,
                "suggested_actions": ["YES, confirm and submit", "No, cancel"],
                "application_ref": None,
                "session_id": session_obj.id,
                "mode": "fallback",
            }

        # 2. Reordered Intent: Vault summary / My documents (comes before eligibility so "check my vault" works!)
        if any(w in msg for w in ["vault", "my docs", "documents", "document", "dastavej", "uploaded", "ದಾಖಲೆ"]):
            vault_info = await self.get_vault_summary(db, citizen.id)
            verified = vault_info["verified_docs"]
            verified_str = ", ".join(verified) if verified else "none"
            if verified:
                vault_msg = t("assist.vault_summary", lang, details=verified_str)
            else:
                vault_msg = t("assist.vault_empty", lang)
            next_step = t("assist.vault_next_step", lang)
            reply = f"{vault_msg}\n\n{next_step_pfx} {next_step}"
            append_turn_and_cap_history(session_obj, "assistant", reply)
            await db.commit()
            return {
                "reply": reply,
                "suggested_actions": ["List Schemes", "Check PENSION_SENIOR", "Check POST_MATRIC_MERIT"],
                "application_ref": None,
                "session_id": session_obj.id,
                "mode": "fallback",
            }

        # 3. Reordered Intent: List Schemes / Available schemes
        if any(w in msg for w in ["scheme", "schemes", "yojana", "list", "available", "what can", "ಯೋಜನೆ"]):
            domain = (
                "scholarship"
                if "scholarship" in msg
                else (
                    "welfare"
                    if "welfare" in msg
                    else ("shop" if any(k in msg for k in ["shop", "licence", "license", "stall", "trade", "msme", "ಅಂಗಡಿ"]) else None)
                )
            )
            schemes = self.list_schemes(domain=domain)
            items = [f"- {s['name']} ({s['code']})" for s in schemes]
            schemes_text = "\n".join(items)
            first_scheme = schemes[0]["code"] if schemes else "PENSION_SENIOR"

            schemes_msg = t("assist.schemes_list", lang, schemes="\n" + schemes_text)
            next_step = t("assist.schemes_list_next_step", lang, first_scheme=first_scheme)
            reply = f"{schemes_msg}\n\n{next_step_pfx} {next_step}"
            append_turn_and_cap_history(session_obj, "assistant", reply)
            await db.commit()
            return {
                "reply": reply,
                "suggested_actions": [f"Check {s['code']}" for s in schemes[:3]] + ["Check My Vault"],
                "application_ref": None,
                "session_id": session_obj.id,
                "mode": "fallback",
            }

        # 4. Detect requested scheme code if mentioned
        detected_scheme: Optional[str] = None
        for code in [
            "MSME_RETAIL_SHOP",
            "FOOD_STALL_PERMIT",
            "PENSION_SENIOR",
            "RATION_BPL",
            "HOUSING_SUBSIDY",
            "POST_MATRIC_MERIT",
            "FIRST_GEN_TECH",
        ]:
            if code.lower() in msg:
                detected_scheme = code
                break

        if not detected_scheme:
            if "pension" in msg or "senior" in msg:
                detected_scheme = "PENSION_SENIOR"
            elif "ration" in msg or "bpl" in msg:
                detected_scheme = "RATION_BPL"
            elif "housing" in msg or "awas" in msg:
                detected_scheme = "HOUSING_SUBSIDY"
            elif "merit" in msg or "post matric" in msg or "scholarship" in msg:
                detected_scheme = "POST_MATRIC_MERIT"
            elif "tech" in msg or "first gen" in msg:
                detected_scheme = "FIRST_GEN_TECH"
            elif "food stall" in msg or "stall" in msg or "kiosk" in msg:
                detected_scheme = "FOOD_STALL_PERMIT"
            elif "msme" in msg or "retail" in msg or "shop" in msg or "trade" in msg:
                detected_scheme = "MSME_RETAIL_SHOP"

        if detected_scheme:
            session_obj.last_scheme_code = detected_scheme

        # 5. Intent: Apply / Submit request (with explicit confirmation gate)
        if any(w in msg for w in ["apply", "submit", "application"]):
            target_scheme = detected_scheme or session_obj.last_scheme_code
            if not target_scheme:
                spec_msg = t("assist.specify_scheme", lang)
                next_step = t("assist.specify_scheme_next_step", lang)
                reply = f"{spec_msg}\n\n{next_step_pfx} {next_step}"
                append_turn_and_cap_history(session_obj, "assistant", reply)
                await db.commit()
                return {
                    "reply": reply,
                    "suggested_actions": ["Apply for PENSION_SENIOR", "Apply for POST_MATRIC_MERIT"],
                    "application_ref": None,
                    "session_id": session_obj.id,
                    "mode": "fallback",
                }

            all_schemes = load_rules()
            target_obj = next((s for s in all_schemes if s.get("code") == target_scheme), None)
            domain = target_obj.get("domain", "welfare") if target_obj else "welfare"

            eval_result = await self.check_eligibility(db, citizen.id, target_scheme)
            missing = eval_result.get("missing_docs", [])
            if missing:
                missing_str = ", ".join(missing)
                miss_msg = t("assist.eligibility_missing_docs", lang, scheme_name=target_scheme, missing_docs=missing_str)
                next_step = t("assist.eligibility_missing_docs_next_step", lang)
                reply = f"{miss_msg}\n\n{next_step_pfx} {next_step}"
                append_turn_and_cap_history(session_obj, "assistant", reply)
                await db.commit()
                return {
                    "reply": reply,
                    "suggested_actions": [f"Upload {d}" for d in missing] + ["Check My Vault"],
                    "application_ref": None,
                    "session_id": session_obj.id,
                    "mode": "fallback",
                }

            # Set confirmation pending with resolved domain
            session_obj.pending_confirmation = {"scheme_code": target_scheme, "domain": domain}
            confirm_msg = t("assist.confirm_prompt", lang, scheme_name=f"{target_scheme} ({domain})")
            next_step = t("assist.confirm_prompt_next_step", lang)
            reply = f"{confirm_msg}\n\n{next_step_pfx} {next_step}"
            append_turn_and_cap_history(session_obj, "assistant", reply)
            await db.commit()
            return {
                "reply": reply,
                "suggested_actions": ["YES, confirm and submit", "Cancel"],
                "application_ref": None,
                "session_id": session_obj.id,
                "mode": "fallback",
            }

        # 6. Intent: Check Eligibility
        if any(w in msg for w in ["eligible", "eligibility", "check", "qualify"]) or detected_scheme:
            target_scheme = detected_scheme or session_obj.last_scheme_code
            # Requirement 2: NEVER default to a scheme if none is detected!
            if not target_scheme:
                schemes = self.list_schemes()
                scheme_names = "\n".join([f"- {s['name']} ({s['code']})" for s in schemes[:4]])
                spec_msg = f"{t('assist.specify_scheme', lang)}\n{scheme_names}"
                next_step = t("assist.specify_scheme_next_step", lang)
                reply = f"{spec_msg}\n\n{next_step_pfx} {next_step}"
                append_turn_and_cap_history(session_obj, "assistant", reply)
                await db.commit()
                return {
                    "reply": reply,
                    "suggested_actions": [f"Check {s['code']}" for s in schemes[:3]] + ["List All Schemes"],
                    "application_ref": None,
                    "session_id": session_obj.id,
                    "mode": "fallback",
                }

            all_schemes = load_rules()
            target_obj = next((s for s in all_schemes if s.get("code") == target_scheme), None)
            domain = target_obj.get("domain", "welfare") if target_obj else "welfare"

            eval_result = await self.check_eligibility(db, citizen.id, target_scheme)
            status_val = eval_result.get("status")
            missing = eval_result.get("missing_docs", [])
            criteria_results = eval_result.get("criteria_results", [])
            failed_criteria = [c for c in criteria_results if not c.get("passed")]
            expired_docs = eval_result.get("expired_docs", [])
            low_conf_docs = eval_result.get("low_confidence_docs", [])

            if status_val == "MISSING_DOCS" or missing:
                missing_str = ", ".join(missing)
                miss_msg = t("assist.eligibility_missing_docs", lang, scheme_name=target_scheme, missing_docs=missing_str)
                next_step = t("assist.eligibility_missing_docs_next_step", lang)
                reply = f"{miss_msg}\n\n{next_step_pfx} {next_step}"
                actions = [f"Upload {d}" for d in missing] + ["Check My Vault"]

            elif status_val == "AUTO_APPROVED":
                session_obj.pending_confirmation = {"scheme_code": target_scheme, "domain": domain}
                auto_msg = t("assist.eligibility_auto_approved", lang, scheme_name=target_scheme)
                next_step = t("assist.eligibility_auto_approved_next_step", lang, scheme_name=target_scheme)
                reply = f"{auto_msg}\n\n{next_step_pfx} {next_step}"
                actions = ["YES, apply now", "View My Vault", "Explore other schemes"]

            elif status_val == "OFFICER_REVIEW":
                session_obj.pending_confirmation = {"scheme_code": target_scheme, "domain": domain}
                if failed_criteria:
                    failed_lines = [
                        f"- {c.get('field')}: expected {c.get('expected')}, actual {c.get('actual')} ({c.get('reason')})"
                        for c in failed_criteria
                    ]
                    failed_details = "\n".join(failed_lines)
                    rev_msg = t("assist.eligibility_officer_review_failed", lang, scheme_name=target_scheme, failed_details=failed_details)
                    next_step = t("assist.eligibility_officer_review_failed_next_step", lang)
                elif expired_docs:
                    expired_str = ", ".join(expired_docs)
                    rev_msg = t("assist.eligibility_officer_review_expired", lang, expired_docs=expired_str)
                    next_step = t("assist.eligibility_officer_review_expired_next_step", lang, first_expired_doc=expired_docs[0])
                elif low_conf_docs:
                    low_conf_str = ", ".join(low_conf_docs)
                    rev_msg = t("assist.eligibility_officer_review_low_conf", lang, low_conf_docs=low_conf_str)
                    next_step = t("assist.eligibility_officer_review_low_conf_next_step", lang)
                else:
                    explanation = eval_result.get("explanation") or "Criteria requires manual verification"
                    rev_msg = t("assist.eligibility_officer_review_generic", lang, scheme_name=target_scheme, explanation=explanation)
                    next_step = t("assist.eligibility_officer_review_generic_next_step", lang)

                reply = f"{rev_msg}\n\n{next_step_pfx} {next_step}"
                actions = ["YES, submit for review", "View My Vault", "List Other Schemes"]

            else:
                reasons = eval_result.get("explanation") or "Criteria not satisfied"
                not_elig_msg = t("assist.not_eligible", lang, scheme_name=target_scheme, reason=reasons)
                next_step = t("assist.not_eligible_next_step", lang)
                reply = f"{not_elig_msg}\n\n{next_step_pfx} {next_step}"
                actions = ["List Schemes", "Check My Vault"]

            append_turn_and_cap_history(session_obj, "assistant", reply)
            await db.commit()
            return {
                "reply": reply,
                "suggested_actions": actions,
                "application_ref": None,
                "session_id": session_obj.id,
                "mode": "fallback",
            }

        # 7. Default greeting / fallback
        greeting_msg = t("assist.greeting", lang)
        next_step = t("assist.greeting_next_step", lang)
        reply = f"{greeting_msg}\n\n{next_step_pfx} {next_step}"
        append_turn_and_cap_history(session_obj, "assistant", reply)
        await db.commit()
        return {
            "reply": reply,
            "suggested_actions": ["List Schemes", "Check PENSION_SENIOR", "View My Vault"],
            "application_ref": None,
            "session_id": session_obj.id,
            "mode": "fallback",
        }
