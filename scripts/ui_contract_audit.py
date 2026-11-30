"""Audit client JS API calls against OpenAPI specification.

Validates that:
  1. Every endpoint and HTTP method invoked by the UI exists in docs/openapi.json.
  2. Every top-level key of a literal request body is a property of the request schema.
  3. All required properties are present when the body is a plain object literal.

Run from the project root: python scripts/ui_contract_audit.py
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
from typing import Any

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
OPENAPI_SPEC = ROOT_DIR / "docs" / "openapi.json"
JS_STATIC_DIR = ROOT_DIR / "app" / "web" / "static" / "js"


def parse_object_literal_keys(obj_str: str) -> list[str]:
    """Extract top-level keys from a JavaScript object literal string."""
    keys: list[str] = []
    depth = 0
    clean_chars: list[str] = []
    for ch in obj_str:
        if ch in "{[":
            depth += 1
            if depth == 1:
                clean_chars.append(" ")
        elif ch in "}]":
            depth -= 1
            if depth == 0:
                clean_chars.append(" ")
        elif depth == 0:
            clean_chars.append(ch)

    flat = "".join(clean_chars)
    for part in re.split(r"[,;\n]+", flat):
        part = part.strip()
        if not part or part.startswith("//"):
            continue
        # Key: value
        m = re.match(r"^([a-zA-Z0-9_$]+)\s*:", part)
        if m:
            keys.append(m.group(1))
        else:
            # Shorthand property: { name, password }
            m_short = re.match(r"^([a-zA-Z0-9_$]+)$", part)
            if m_short:
                keys.append(m_short.group(1))
    return keys


def extract_body_keys_from_options(options_snippet: str, full_text: str, start_pos: int) -> list[str] | None:
    """If body is a plain object literal { ... }, return its top-level keys."""
    bm = re.search(r"\bbody\s*:\s*\{", options_snippet)
    if not bm:
        return None

    brace_start = start_pos + bm.end() - 1
    depth = 0
    brace_end = brace_start
    for i in range(brace_start, len(full_text)):
        if full_text[i] == "{":
            depth += 1
        elif full_text[i] == "}":
            depth -= 1
            if depth == 0:
                brace_end = i
                break

    inner = full_text[brace_start + 1 : brace_end]
    return parse_object_literal_keys(inner)


def resolve_schema(schema_ref: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    if "$ref" in schema_ref:
        ref_name = schema_ref["$ref"].split("/")[-1]
        return spec.get("components", {}).get("schemas", {}).get(ref_name, {})
    return schema_ref


def load_openapi_routes(spec_path: pathlib.Path = OPENAPI_SPEC) -> tuple[dict[str, Any], dict[str, Any]]:
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)

    openapi_routes = {}
    for path, methods in spec.get("paths", {}).items():
        regex_pattern = "^" + re.sub(r"\{[^}]+\}", r"[^/]+", path) + "$"
        valid_methods = {m.upper() for m in methods if m in ("get", "post", "put", "delete", "patch")}

        operations: dict[str, dict[str, Any]] = {}
        for m in ("get", "post", "put", "delete", "patch"):
            if m in methods:
                m_spec = methods[m]
                content = m_spec.get("requestBody", {}).get("content", {})
                json_content = content.get("application/json", {})
                schema = resolve_schema(json_content.get("schema", {}), spec)
                required = set(schema.get("required") or [])
                properties = set(schema.get("properties") or {}.keys())
                operations[m.upper()] = {
                    "required": required,
                    "properties": properties,
                }

        openapi_routes[path] = {
            "regex": re.compile(regex_pattern),
            "methods": valid_methods,
            "operations": operations,
        }
    return openapi_routes, spec


def extract_ui_api_calls(js_dir: pathlib.Path = JS_STATIC_DIR) -> list[tuple[str, str, str, list[str] | None]]:
    calls: list[tuple[str, str, str, list[str] | None]] = []
    for p in js_dir.rglob("*.js"):
        if p.name in ("api.js", "pcm-worklet.js"):
            continue
        text = p.read_text(encoding="utf-8")

        # 1. Direct path literal calls: apiFetch('/api/v1/...') or apiFetch(`/api/v1/...`)
        for m in re.finditer(r"apiFetch\s*\(\s*([`'\"][^`'\"]+[`'\"])", text):
            raw_url = m.group(1)[1:-1]
            if not raw_url.startswith("/api/v1"):
                continue

            start = m.end()
            snippet = text[start : start + 700]
            method = "GET"
            method_match = re.search(r"method\s*:\s*['\"]([A-Za-z]+)['\"]", snippet)
            if method_match:
                method = method_match.group(1).upper()

            body_keys = extract_body_keys_from_options(snippet, text, start)
            calls.append((p.name, method, raw_url, body_keys))

        # 2. Variable URL definitions: const url = '/api/v1/...' or const url = `/api/v1/...`
        for m in re.finditer(
            r"(?:url|endpoint)\s*=\s*(?:s\.check_endpoint\s*\|\|\s*)?([`'\"][^`'\"]+[`'\"])",
            text,
        ):
            raw_url = m.group(1)[1:-1]
            if not raw_url.startswith("/api/v1"):
                continue

            start = m.end()
            snippet = text[start : start + 700]
            method = "GET"
            method_match = re.search(r"method\s*:\s*['\"]([A-Za-z]+)['\"]", snippet)
            if method_match:
                method = method_match.group(1).upper()
            elif "/check" in raw_url:
                method = "POST"

            body_keys = extract_body_keys_from_options(snippet, text, start)
            calls.append((p.name, method, raw_url, body_keys))

    return calls


def run_audit(
    spec_path: pathlib.Path = OPENAPI_SPEC,
    js_dir: pathlib.Path = JS_STATIC_DIR,
) -> tuple[list[tuple[str, str, str, list[str] | None]], list[str]]:
    openapi_routes, _ = load_openapi_routes(spec_path)
    calls = extract_ui_api_calls(js_dir)

    problems = []
    for file_name, method, raw_url, body_keys in calls:
        clean_url = raw_url.split("?")[0]
        clean_url = re.sub(r"\$\{[^}]+\}", "placeholder", clean_url)
        clean_url = re.sub(
            r"'/api/v1/schemes/'\s*\+\s*[^/]+\s*\+\s*'/check'",
            "/api/v1/schemes/placeholder/check",
            clean_url,
        )

        matched_data = None
        for _path, data in openapi_routes.items():
            if data["regex"].match(clean_url):
                matched_data = data
                break

        if not matched_data:
            problems.append(f"{file_name}: {method} {raw_url} (endpoint not defined in OpenAPI schema)")
            continue

        if method not in matched_data["methods"]:
            problems.append(
                f"{file_name}: {method} {raw_url} (path exists in OpenAPI but method {method} not allowed; allowed: {matched_data['methods']})"
            )
            continue

        # If call sends an object literal body, audit properties against schema
        if body_keys is not None:
            op_info = matched_data["operations"].get(method, {})
            req_props = op_info.get("required") or set()
            allowed_props = op_info.get("properties") or set()

            # Verify all required properties are present
            missing_req = req_props - set(body_keys)
            if missing_req:
                problems.append(
                    f"{file_name}: {method} {raw_url} missing required schema field(s): {sorted(missing_req)}; got keys: {body_keys}"
                )

            # Verify every top-level key in the literal body is allowed
            if allowed_props:
                unknown_props = set(body_keys) - allowed_props
                if unknown_props:
                    problems.append(
                        f"{file_name}: {method} {raw_url} contains unknown body property(s): {sorted(unknown_props)}; allowed: {sorted(allowed_props)}"
                    )

    return calls, problems


if __name__ == "__main__":
    calls, problems = run_audit()
    print(f"Audit results: {len(calls)} endpoints checked, {len(problems)} problems found.")
    for pr in problems:
        print(f"  PROBLEM: {pr}")
    sys.exit(1 if problems else 0)
