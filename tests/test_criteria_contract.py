"""Python test wrapper for criteria, notification and healthcare slot contract tests."""

from __future__ import annotations

import pathlib
import subprocess

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent


def test_criteria_contract_js():
    """Execute tests/test_criteria_contract.mjs with Node.js and assert success."""
    mjs_path = ROOT_DIR / "tests" / "test_criteria_contract.mjs"
    res = subprocess.run(
        ["node", str(mjs_path)],
        capture_output=True,
        text=True,
        cwd=str(ROOT_DIR),
    )
    assert res.returncode == 0, f"JS contract test failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "ALL JS CONTRACT TESTS PASSED SUCCESSFULLY!" in res.stdout
