from datetime import date, datetime
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"


class UserInputValidationError(ValueError):
    """Raised when user-supplied input fails type or range validation."""

    def __init__(self, field: str, message: str):
        super().__init__(f"{field}: {message}")
        self.field = field
        self.message = message


def validate_field_input(spec: dict[str, Any], value: Any) -> Any:
    field = spec.get("field", "unknown")
    field_type = spec.get("type", "string")

    if field_type == "integer":
        # Reject booleans (in Python, bool is a subclass of int)
        if isinstance(value, bool):
            raise UserInputValidationError(field, f"Field '{field}' must be an integer, got boolean")
        if isinstance(value, int):
            int_val = value
        elif isinstance(value, str):
            val_str = value.strip()
            if val_str.isdigit() or (val_str.startswith("-") and val_str[1:].isdigit()):
                int_val = int(val_str)
            else:
                raise UserInputValidationError(field, f"Field '{field}' must be an integer, got string '{value}'")
        else:
            raise UserInputValidationError(field, f"Field '{field}' must be an integer, got {type(value).__name__}")

        if "min" in spec and int_val < spec["min"]:
            raise UserInputValidationError(field, f"Field '{field}' must be at least {spec['min']}, got {int_val}")
        if "max" in spec and int_val > spec["max"]:
            raise UserInputValidationError(field, f"Field '{field}' must be at most {spec['max']}, got {int_val}")
        return int_val

    elif field_type == "string":
        if not isinstance(value, str):
            raise UserInputValidationError(field, f"Field '{field}' must be a string, got {type(value).__name__}")
        min_len = spec.get("min_length")
        if min_len is not None and len(value) < min_len:
            raise UserInputValidationError(field, f"Field '{field}' length must be at least {min_len}, got {len(value)}")
        max_len = spec.get("max_length")
        if max_len is not None and len(value) > max_len:
            raise UserInputValidationError(field, f"Field '{field}' length must be at most {max_len}, got {len(value)}")
        return value

    elif field_type == "boolean":
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            val_str = value.strip().lower()
            if val_str in ("true", "1", "yes", "y"):
                return True
            if val_str in ("false", "0", "no", "n"):
                return False
        raise UserInputValidationError(field, f"Field '{field}' must be a boolean (true/false)")

    elif field_type == "enum":
        allowed = spec.get("allowed") or spec.get("choices") or []
        if value not in allowed:
            raise UserInputValidationError(field, f"Field '{field}' must be one of {allowed}, got '{value}'")
        return value

    return value


def load_rules(domain: str | None = None) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    if not RULES_DIR.exists():
        return rules

    for json_file in sorted(RULES_DIR.glob("*_rules.json")):
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                items = data if isinstance(data, list) else data.get("schemes", [])
                for item in items:
                    if isinstance(item, dict):
                        if domain is None or item.get("domain") == domain:
                            rules.append(item)
        except Exception as exc:
            logger.error("Error reading rule file %s: %s", json_file, exc)

    return rules


def _derive_age(dob_val: Any) -> int | None:
    if not dob_val:
        return None
    try:
        if isinstance(dob_val, str):
            parsed_date = date.fromisoformat(dob_val[:10])
        elif isinstance(dob_val, datetime):
            parsed_date = dob_val.date()
        elif isinstance(dob_val, date):
            parsed_date = dob_val
        else:
            return None

        today = date.today()
        return today.year - parsed_date.year - (
            (today.month, today.day) < (parsed_date.month, parsed_date.day)
        )
    except Exception:
        return None


def _is_document_expired(doc: dict[str, Any]) -> tuple[bool, str | None]:
    valid_till = doc.get("valid_till")
    if not valid_till and isinstance(doc.get("extracted_data"), dict):
        valid_till = doc["extracted_data"].get("valid_till")

    if valid_till:
        try:
            valid_date = date.fromisoformat(str(valid_till)[:10])
            if valid_date < date.today():
                return True, f"expired on {valid_till}"
        except Exception:
            pass

    return False, None


def _compare(actual: Any, op: str, target: Any) -> bool:
    if actual is None:
        return False

    # Handle numeric comparisons
    if isinstance(target, (int, float)):
        try:
            actual = float(actual)
            target = float(target)
        except (ValueError, TypeError):
            return False

    # Handle date comparisons (e.g. YYYY-MM-DD)
    elif op in ("lt", "lte", "gt", "gte") and isinstance(actual, str) and isinstance(target, str):
        try:
            actual_d = date.fromisoformat(actual[:10])
            target_d = date.fromisoformat(target[:10])
            actual = actual_d
            target = target_d
        except Exception:
            pass

    # Operator evaluation
    if op == "eq":
        if isinstance(actual, str) and isinstance(target, str):
            return actual.strip().lower() == target.strip().lower()
        return actual == target
    if op == "lt":
        return actual < target
    if op == "lte":
        return actual <= target
    if op == "gt":
        return actual > target
    if op == "gte":
        return actual >= target
    if op == "in":
        if isinstance(target, (list, tuple, set)):
            if isinstance(actual, str):
                return actual.lower() in [str(x).lower() for x in target]
            return actual in target
        return actual in target

    return False


def evaluate_eligibility(
    scheme_code: str,
    vault_profile: dict[str, Any],
    verified_doc_types: list[str],
    extra_inputs: dict[str, Any] | None = None,
    vault_documents: list[dict[str, Any]] | None = None,
    profile_sources: dict[str, int] | None = None,
) -> dict[str, Any]:
    all_rules = load_rules()
    scheme = next((r for r in all_rules if r.get("code") == scheme_code), None)

    if scheme is None:
        return {
            "scheme_code": scheme_code,
            "status": "OFFICER_REVIEW",
            "recommendation": "OFFICER_REVIEW",
            "missing_docs": [],
            "missing_inputs": [],
            "self_declared_fields": [],
            "passed_rules": [],
            "failed_rules": [f"Unknown scheme code: {scheme_code}"],
            "criteria_results": [],
            "explanation": f"Unknown scheme code: {scheme_code}. Forwarded to officer.",
            "expired_docs": [],
            "low_confidence_docs": [],
            "ignored_inputs": [],
        }

    # Verify required documents
    required_docs = scheme.get("required_docs", [])
    doc_types_set = set(verified_doc_types or [])
    missing_docs = [doc for doc in required_docs if doc not in doc_types_set]

    # Map fields to their source document metadata
    field_to_doc: dict[str, dict[str, Any]] = {}
    if vault_documents:
        for doc in vault_documents:
            extracted = doc.get("extracted_data") if isinstance(doc, dict) else getattr(doc, "extracted_data", {})
            if isinstance(extracted, dict):
                for k in extracted.keys():
                    field_to_doc[k] = doc

    if "dob" in field_to_doc:
        field_to_doc["age"] = field_to_doc["dob"]
    if "address" in field_to_doc and "state" not in field_to_doc:
        field_to_doc["state"] = field_to_doc["address"]

    # Check expiration and confidence of required documents
    expired_docs: list[str] = []
    low_confidence_docs: list[str] = []

    if vault_documents:
        for doc in vault_documents:
            d_type = doc.get("doc_type") if isinstance(doc, dict) else getattr(doc, "doc_type", "")
            if d_type in required_docs:
                is_exp, exp_msg = _is_document_expired(doc)
                if is_exp:
                    expired_docs.append(f"{d_type}: {exp_msg}")

                conf = float(doc.get("confidence", 1.0) if isinstance(doc, dict) else getattr(doc, "confidence", 1.0))
                if conf < 0.9:
                    low_confidence_docs.append(f"{d_type} confidence ({conf:.2f}) is below 0.90")
    else:
        # Check vault_profile for valid_till if vault_documents not directly supplied
        vt = vault_profile.get("valid_till")
        if vt:
            try:
                if date.fromisoformat(str(vt)[:10]) < date.today():
                    expired_docs.append(f"document validity expired on {vt}")
            except Exception:
                pass

    # Build context starting with verified vault profile (verified vault values always win)
    context = dict(vault_profile)

    # Automatically derive age if dob exists
    if "dob" in context and "age" not in context:
        derived_age = _derive_age(context["dob"])
        if derived_age is not None:
            context["age"] = derived_age

    # Automatically derive state from address if not explicitly present
    if "state" not in context and "address" in context:
        addr = str(context.get("address") or "").lower()
        if "karnataka" in addr:
            context["state"] = "Karnataka"

    user_inputs_raw = scheme.get("user_inputs") or []
    user_input_specs: dict[str, dict[str, Any]] = {}
    allowed_user_inputs: set[str] = set()
    required_user_inputs: list[str] = []

    for item in user_inputs_raw:
        if isinstance(item, str):
            allowed_user_inputs.add(item)
        elif isinstance(item, dict) and "field" in item:
            f_name = item["field"]
            allowed_user_inputs.add(f_name)
            required_user_inputs.append(f_name)
            user_input_specs[f_name] = item

    ignored_inputs: list[str] = []

    if extra_inputs:
        for k, v in extra_inputs.items():
            if k in vault_profile or (k in context and k not in allowed_user_inputs):
                # Verified vault value always wins; duplicate or derived vault key is ignored
                ignored_inputs.append(k)
            elif k not in allowed_user_inputs:
                # Field not allowed as user input for this scheme
                ignored_inputs.append(k)
            else:
                spec = user_input_specs.get(k)
                if spec:
                    validated_val = validate_field_input(spec, v)
                    context[k] = validated_val
                else:
                    context[k] = v

    # Missing user inputs check (required inputs absent from context after merging validated extra_inputs)
    missing_inputs: list[str] = [
        f for f in required_user_inputs
        if context.get(f) is None or context.get(f) == ""
    ]

    criteria_results: list[dict[str, Any]] = []
    passed_rules: list[str] = []
    failed_rules: list[str] = []

    for criterion in scheme.get("criteria", []):
        field = criterion.get("field")
        op = criterion.get("op")
        target_value = criterion.get("value")
        reason = criterion.get("reason", "")

        actual_value = context.get(field)
        source_doc_id = None
        if profile_sources:
            source_doc_id = profile_sources.get(field)
            if source_doc_id is None and field == "age":
                source_doc_id = profile_sources.get("dob")
            if source_doc_id is None and field == "state" and "address" in profile_sources:
                source_doc_id = profile_sources.get("address")

        if source_doc_id is None:
            source_doc = field_to_doc.get(field)
            source_doc_id = (
                (source_doc.get("id") if isinstance(source_doc, dict) else getattr(source_doc, "id", None))
                if source_doc
                else None
            )

        is_passed = False
        failure_msg = ""

        if actual_value is None:
            is_passed = False
            failure_msg = f"{field} is missing from verified records: {reason}"
        elif _compare(actual_value, op, target_value):
            is_passed = True
        else:
            is_passed = False
            failure_msg = f"{field} ({actual_value}) does not satisfy {op} {target_value}: {reason}"

        crit_entry = {
            "field": field,
            "expected": f"{op} {target_value}",
            "actual": actual_value,
            "passed": is_passed,
            "reason": reason,
            "source_doc_id": source_doc_id,
        }
        if criterion.get("source"):
            crit_entry["source"] = criterion.get("source")
        criteria_results.append(crit_entry)

        if is_passed:
            passed_rules.append(reason)
        else:
            failed_rules.append(failure_msg)

    # Identify self-declared fields that contributed to criteria
    self_declared_fields = [
        c["field"] for c in criteria_results
        if c.get("source") == "self_declared"
    ]

    # Decision policy:
    # 1. Missing docs -> MISSING_DOCS
    # 2. Missing user inputs -> NEEDS_INPUT (returned only when no docs missing)
    # 3. Rule failure -> OFFICER_REVIEW with plain-language explanation (never auto-REJECT)
    # 4. Document expired or low confidence -> OFFICER_REVIEW
    # 5. All criteria pass but any self-declared criterion contributed -> OFFICER_REVIEW (never AUTO_APPROVED)
    # 6. All criteria pass with valid high-confidence verified documents -> AUTO_APPROVED
    if missing_docs:
        status = "MISSING_DOCS"
        recommendation = "MISSING_DOCS"
        explanation = f"Missing required document(s): {', '.join(missing_docs)}. Please upload them to proceed."
    elif missing_inputs:
        status = "NEEDS_INPUT"
        recommendation = "NEEDS_INPUT"
        explanation = f"Missing required user input(s): {', '.join(missing_inputs)}. Please provide them to proceed."
    elif failed_rules:
        status = "OFFICER_REVIEW"
        recommendation = "OFFICER_REVIEW"
        explanation = f"Forwarded for officer review due to rule mismatch: {'; '.join(failed_rules)}."
    elif expired_docs:
        status = "OFFICER_REVIEW"
        recommendation = "OFFICER_REVIEW"
        explanation = f"Forwarded for officer review due to expired document(s): {'; '.join(expired_docs)}."
    elif low_confidence_docs:
        status = "OFFICER_REVIEW"
        recommendation = "OFFICER_REVIEW"
        explanation = f"Forwarded for officer review due to document confidence below 0.90: {'; '.join(low_confidence_docs)}."
    elif self_declared_fields:
        status = "OFFICER_REVIEW"
        recommendation = "OFFICER_REVIEW"
        named_fields = ", ".join(sorted(list(set(self_declared_fields))))
        explanation = f"All eligibility rules passed, but forwarded for officer review to verify self-declared field(s): {named_fields}."
    else:
        status = "AUTO_APPROVED"
        recommendation = "AUTO_APPROVED"
        explanation = "All eligibility rules verified successfully with valid high-confidence documents. Auto-approved."

    return {
        "scheme_code": scheme_code,
        "status": status,
        "recommendation": recommendation,
        "missing_docs": missing_docs,
        "missing_inputs": missing_inputs,
        "self_declared_fields": sorted(list(set(self_declared_fields))),
        "passed_rules": passed_rules,
        "failed_rules": failed_rules,
        "criteria_results": criteria_results,
        "explanation": explanation,
        "expired_docs": expired_docs,
        "low_confidence_docs": low_confidence_docs,
        "ignored_inputs": sorted(list(set(ignored_inputs))),
    }
