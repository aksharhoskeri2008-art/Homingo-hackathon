"""Pre-deployment verification and security audit script.

Ensures the repository is clean and safe to deploy to production:
1. No sensitive/binary files (.env, *.db, *.wav, *.zip) are tracked by git.
2. No real-looking API keys (Gemini AIzaSy..., OpenAI sk_..., etc.) in tracked files or git history.
3. All dependencies in requirements.txt are pinned with exact versions (==).
4. docs/openapi.json is strictly in sync with the live application schema.
5. If DEMO_MODE=false, production secrets (OFFICER_PASSWORD, CITIZEN_TOKEN_SECRET) are not defaults.

Usage:
    python scripts/predeploy_check.py
Exits 0 on success, 1 on failure.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

FORBIDDEN_EXTENSIONS = (".db", ".wav", ".zip")
FORBIDDEN_EXACT_NAMES = (".env",)
API_KEY_REGEX = re.compile(r"\b(AIzaSy[A-Za-z0-9_-]{33}|sk_[A-Za-z0-9_-]{20,})\b")


def check_tracked_forbidden_files() -> bool:
    """Ensure no .env, *.db, *.wav, or *.zip files are tracked by git."""
    print("[1/5] Checking git-tracked files for forbidden extensions and secrets...")
    try:
        out = subprocess.check_output(["git", "ls-files"], cwd=str(REPO_ROOT), text=True)
    except Exception as exc:
        print(f"  FAIL: Failed to run git ls-files: {exc}")
        return False

    violations = []
    for line in out.splitlines():
        path_str = line.strip()
        if not path_str:
            continue
        p = Path(path_str)
        name = p.name.lower()
        if name in FORBIDDEN_EXACT_NAMES or (name.startswith(".env.") and name != ".env.example"):
            violations.append(path_str)
        elif any(name.endswith(ext) for ext in FORBIDDEN_EXTENSIONS):
            violations.append(path_str)

    if violations:
        print("  FAIL: The following forbidden files are tracked in git:")
        for v in violations:
            print(f"    - {v}")
        return False

    print("  PASS: No forbidden files tracked in git.")
    return True


def check_api_keys() -> bool:
    """Ensure no real-looking API keys exist in tracked files or git history."""
    print("[2/5] Scanning tracked files and git history for exposed API keys...")
    violations: list[tuple[str, str]] = []

    # 1. Check tracked files
    try:
        tracked = subprocess.check_output(["git", "ls-files"], cwd=str(REPO_ROOT), text=True).splitlines()
    except Exception as exc:
        print(f"  FAIL: Failed to get git tracked files: {exc}")
        return False

    for file_rel in tracked:
        file_path = REPO_ROOT / file_rel
        if not file_path.is_file():
            continue
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            for match in API_KEY_REGEX.finditer(content):
                key = match.group(1)
                prefix = f"{key[:6]}..."
                violations.append((file_rel, prefix))
        except Exception:
            pass

    # 2. Check git history (git log -p)
    try:
        log_p = subprocess.check_output(
            ["git", "log", "-p", "--no-color"],
            cwd=str(REPO_ROOT),
            text=True,
            errors="ignore",
        )
        current_file = "git-history"
        for line in log_p.splitlines():
            if line.startswith("+++ b/"):
                current_file = line[6:].strip()
            elif line.startswith("+") and not line.startswith("+++"):
                for match in API_KEY_REGEX.finditer(line):
                    key = match.group(1)
                    prefix = f"{key[:6]}..."
                    violations.append((f"{current_file} (git log)", prefix))
    except Exception as exc:
        print(f"  WARNING: Could not check git log -p: {exc}")

    if violations:
        print("  FAIL: Potential API keys detected (showing prefix only):")
        for loc, pref in violations:
            print(f"    - In {loc}: {pref}")
        return False

    print("  PASS: No exposed API keys found in tracked files or git history.")
    return True


def check_requirements_pinned() -> bool:
    """Ensure every dependency in requirements.txt is pinned with =="""
    print("[3/5] Verifying dependency version pinning in requirements.txt...")
    req_file = REPO_ROOT / "requirements.txt"
    if not req_file.exists():
        print("  FAIL: requirements.txt not found.")
        return False

    unpinned: list[str] = []
    lines = req_file.read_text(encoding="utf-8").splitlines()
    for idx, raw_line in enumerate(lines, 1):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("-r"):
            continue
        # Strip environment markers (e.g. ; sys_platform == 'win32')
        pkg_part = line.split(";")[0].strip()
        if "==" not in pkg_part:
            unpinned.append(f"Line {idx}: {line}")

    if unpinned:
        print("  FAIL: The following dependencies are unpinned in requirements.txt:")
        for u in unpinned:
            print(f"    - {u}")
        return False

    print("  PASS: All runtime dependencies in requirements.txt are strictly pinned.")
    return True


def check_openapi_up_to_date() -> bool:
    """Ensure docs/openapi.json matches the live application schema."""
    print("[4/5] Verifying docs/openapi.json synchronization...")
    openapi_file = REPO_ROOT / "docs" / "openapi.json"
    if not openapi_file.exists():
        print("  FAIL: docs/openapi.json does not exist. Run python -m scripts.export_openapi")
        return False

    try:
        from scripts.export_openapi import get_deterministic_openapi

        live_schema = get_deterministic_openapi()
        saved_schema = json.loads(openapi_file.read_text(encoding="utf-8"))

        if live_schema != saved_schema:
            print("  FAIL: docs/openapi.json is out of sync with current app routes/models.")
            print("        Run: python -m scripts.export_openapi")
            return False
    except Exception as exc:
        print(f"  FAIL: Error comparing OpenAPI schema: {exc}")
        return False

    print("  PASS: docs/openapi.json is up to date.")
    return True


def check_production_settings() -> bool:
    """If DEMO_MODE=false, ensure production secrets are not left at default dev values."""
    print("[5/5] Checking production security settings...")
    from app.core.config import get_settings

    settings = get_settings()
    if not settings.DEMO_MODE:
        errors = []
        if settings.OFFICER_PASSWORD == "dev-officer-password":
            errors.append("OFFICER_PASSWORD cannot use default 'dev-officer-password' when DEMO_MODE=false.")
        if len(settings.OFFICER_PASSWORD) < 12:
            errors.append("OFFICER_PASSWORD must be at least 12 characters when DEMO_MODE=false.")
        if settings.CITIZEN_TOKEN_SECRET == "gov-ai-citizen-jwt-secret-key-321":
            errors.append("CITIZEN_TOKEN_SECRET cannot use default dev secret when DEMO_MODE=false.")
        if len(settings.CITIZEN_TOKEN_SECRET) < 32:
            errors.append("CITIZEN_TOKEN_SECRET must be at least 32 characters when DEMO_MODE=false.")

        if errors:
            print("  FAIL: Insecure default credentials in non-demo mode:")
            for err in errors:
                print(f"    - {err}")
            return False
        print("  PASS: Production credentials properly configured for non-demo mode.")
    else:
        print("  PASS: Running in DEMO_MODE=true (demo credentials permitted for local testing).")

    return True


def main() -> int:
    print("=" * 65)
    print("GovAI Platform - Pre-Deployment Integrity & Secrets Check")
    print("=" * 65)

    checks = [
        check_tracked_forbidden_files,
        check_api_keys,
        check_requirements_pinned,
        check_openapi_up_to_date,
        check_production_settings,
    ]

    all_passed = True
    for check_fn in checks:
        passed = check_fn()
        if not passed:
            all_passed = False
        print()

    print("=" * 65)
    if all_passed:
        print("STATUS: ALL PRE-DEPLOYMENT CHECKS PASSED. READY FOR DEPLOY.")
        print("=" * 65)
        return 0
    else:
        print("STATUS: PRE-DEPLOYMENT CHECKS FAILED. PLEASE FIX ISSUES BEFORE DEPLOY.")
        print("=" * 65)
        return 1


if __name__ == "__main__":
    sys.exit(main())
