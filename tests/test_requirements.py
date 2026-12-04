"""Tests ensuring all third-party imports in app/, scripts/, and tests/ are listed in requirements files."""

from __future__ import annotations

import ast
from pathlib import Path
import re
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS_TXT = REPO_ROOT / "requirements.txt"
REQUIREMENTS_DEV_TXT = REPO_ROOT / "requirements-dev.txt"

# Known mapping between Python import names / module paths and PyPI distribution names
IMPORT_TO_DIST: dict[str, str] = {
    "PIL": "pillow",
    "google": "google-genai",
    "google.genai": "google-genai",
    "pydantic_settings": "pydantic-settings",
    "multipart": "python-multipart",
}

# Standard library modules (Python 3.10+) plus OS-specific internal modules
STDLIB_MODULES: set[str] = set(sys.stdlib_module_names) | {
    "posixpath",
    "ntpath",
    "genericpath",
    "os.path",
    "_thread",
}

# Local package roots to exclude
LOCAL_PACKAGES: set[str] = {"app", "scripts", "tests"}


def parse_requirements(file_path: Path) -> set[str]:
    """Parse requirement file and return normalized set of distribution names."""
    if not file_path.is_file():
        return set()

    dists: set[str] = set()
    for raw_line in file_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-r "):
            sub_file = (file_path.parent / line[3:].strip()).resolve()
            dists.update(parse_requirements(sub_file))
            continue

        # Strip environment markers and version specifiers
        pkg_spec = line.split(";")[0].strip()
        # Split on standard comparison operators
        pkg_name = re.split(r"[=><~]", pkg_spec)[0].strip()
        # Remove extras like uvicorn[standard]
        pkg_name = re.sub(r"\[.*?\]", "", pkg_name).strip()
        if pkg_name:
            dists.add(pkg_name.lower().replace("_", "-"))
    return dists


def extract_third_party_imports(directory: Path) -> dict[str, set[str]]:
    """Scan all Python files in a directory and return a map of dist_name -> set of file paths."""
    usage: dict[str, set[str]] = {}

    for py_file in directory.rglob("*.py"):
        # Ignore virtualenv, git, or build directories if any
        if any(part in py_file.parts for part in (".venv", "venv", ".git", "build", "dist")):
            continue

        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        except Exception as exc:
            raise AssertionError(f"Failed to parse AST for {py_file}: {exc}") from exc

        rel_path = str(py_file.resolve().relative_to(REPO_ROOT))

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    full_name = alias.name
                    top_name = full_name.split(".")[0]
                    if top_name in STDLIB_MODULES or top_name in LOCAL_PACKAGES:
                        continue
                    dist = IMPORT_TO_DIST.get(full_name) or IMPORT_TO_DIST.get(top_name) or top_name.lower().replace("_", "-")
                    usage.setdefault(dist, set()).add(rel_path)

            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    full_name = node.module
                    top_name = full_name.split(".")[0]
                    if top_name in STDLIB_MODULES or top_name in LOCAL_PACKAGES:
                        continue
                    dist = IMPORT_TO_DIST.get(full_name) or IMPORT_TO_DIST.get(top_name) or top_name.lower().replace("_", "-")
                    usage.setdefault(dist, set()).add(rel_path)

    return usage


def test_requirements_files_exist_and_pinned():
    """Verify requirements.txt and requirements-dev.txt exist and pin versions."""
    assert REQUIREMENTS_TXT.is_file(), "requirements.txt not found"
    assert REQUIREMENTS_DEV_TXT.is_file(), "requirements-dev.txt not found"

    for req_file in (REQUIREMENTS_TXT, REQUIREMENTS_DEV_TXT):
        for raw_line in req_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or line.startswith("-r "):
                continue
            assert "==" in line, f"Package specification in {req_file.name} is not pinned with '==': '{line}'"


def test_app_runtime_imports_listed_in_requirements():
    """Verify all third-party packages imported under app/ are present in requirements.txt."""
    runtime_dists = parse_requirements(REQUIREMENTS_TXT)
    app_imports = extract_third_party_imports(REPO_ROOT / "app")

    missing: dict[str, list[str]] = {}
    for dist, files in sorted(app_imports.items()):
        if dist not in runtime_dists:
            missing[dist] = sorted(files)

    if missing:
        details = "\n".join(f"  - {dist} (used in: {', '.join(files)})" for dist, files in missing.items())
        raise AssertionError(
            f"The following runtime third-party packages imported in app/ are missing from requirements.txt:\n{details}"
        )


def test_all_imports_listed_in_dev_requirements():
    """Verify all third-party packages imported across app/, scripts/, and tests/ are in requirements-dev.txt."""
    dev_dists = parse_requirements(REQUIREMENTS_DEV_TXT)
    all_imports: dict[str, set[str]] = {}

    for folder in ("app", "scripts", "tests"):
        folder_imports = extract_third_party_imports(REPO_ROOT / folder)
        for dist, files in folder_imports.items():
            all_imports.setdefault(dist, set()).update(files)

    missing: dict[str, list[str]] = {}
    for dist, files in sorted(all_imports.items()):
        if dist not in dev_dists:
            missing[dist] = sorted(files)

    if missing:
        details = "\n".join(f"  - {dist} (used in: {', '.join(files)})" for dist, files in missing.items())
        raise AssertionError(
            f"The following third-party packages are missing from requirements-dev.txt:\n{details}"
        )


def test_dynamic_runtime_dependencies_present():
    """Verify dynamic runtime packages (Jinja2, uvicorn, aiosqlite, tzdata, python-multipart, greenlet) are listed."""
    runtime_dists = parse_requirements(REQUIREMENTS_TXT)
    essential_runtime = {
        "fastapi",
        "uvicorn",
        "sqlalchemy",
        "aiosqlite",
        "greenlet",
        "pydantic",
        "pydantic-settings",
        "jinja2",
        "python-multipart",
        "httpx",
        "websockets",
        "google-genai",
        "sarvamai",
        "tzdata",
    }
    missing = essential_runtime - runtime_dists
    assert not missing, f"Missing essential dynamic runtime packages in requirements.txt: {missing}"
