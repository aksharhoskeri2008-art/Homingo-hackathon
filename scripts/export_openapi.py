"""Export deterministic OpenAPI schema to docs/openapi.json for frontend code generation."""

from __future__ import annotations

import json
from pathlib import Path

from app.main import app


def get_deterministic_openapi() -> dict:
    """Return OpenAPI schema without nondeterministic fields."""
    schema = app.openapi()
    return schema


def export_openapi() -> Path:
    """Write deterministic OpenAPI JSON to docs/openapi.json."""
    output_path = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    schema = get_deterministic_openapi()
    content = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    output_path.write_text(content, encoding="utf-8")
    return output_path


if __name__ == "__main__":
    path = export_openapi()
    print(f"Successfully exported OpenAPI schema to {path}")
