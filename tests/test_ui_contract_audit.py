"""Test UI Contract Audit to verify all UI API calls exist in OpenAPI specification."""
import subprocess
import sys
from scripts.ui_contract_audit import run_audit


def test_ui_api_contract_matches_openapi():
    """Verify that every API endpoint invoked in client JavaScript exists in docs/openapi.json."""
    calls, problems = run_audit()
    assert len(calls) > 0, "No client UI API calls detected during contract audit."
    assert len(problems) == 0, (
        f"UI contract audit failed with {len(problems)} endpoint mismatches:\n"
        + "\n".join(f"  - {p}" for p in problems)
    )


def test_ui_contract_audit_cli_zero_exit_code():
    """Verify scripts/ui_contract_audit.py CLI exits with 0 and prints zero problems."""
    result = subprocess.run(
        [sys.executable, "scripts/ui_contract_audit.py"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"CLI exited non-zero ({result.returncode}):\n{result.stderr}\n{result.stdout}"
    assert "0 problems found" in result.stdout
