"""List CSS classes used by templates/JS that no stylesheet defines.
Run from the project root:  python scripts/css_audit.py"""
import pathlib
import re
import sys

WEB = pathlib.Path(__file__).resolve().parent.parent / "app" / "web"

# Explicit short IGNORE list inside the script for hook classes that are intentionally unstyled
# (each documented as required):
IGNORE = {
    # Jinja template blocks and control flow keywords captured from raw template tags
    "block",
    "endblock",
    "body_class",
    "if",
    "endif",
    "else",
    "for",
    "endfor",
    "extends",
    "include",
    "set",
}


def read(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8", errors="ignore")


def run_audit(web_path: pathlib.Path = WEB, ignore_set: set[str] = IGNORE):
    css = "".join(read(p) for p in (web_path / "static" / "css").glob("*.css"))
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    defined = set(re.findall(r"\.(-?[A-Za-z_][\w-]*)", css))

    used: dict[str, set[str]] = {}

    def add(cls: str, where: str) -> None:
        for c in cls.split():
            if re.fullmatch(r"-?[A-Za-z_][\w-]*", c) and c not in ignore_set:
                used.setdefault(c, set()).add(where)

    for p in (web_path / "templates").rglob("*.html"):
        t = re.sub(r"\{%.*?%\}|\{\{.*?\}\}", " ", read(p), flags=re.S)
        for m in re.finditer(r'class\s*=\s*"([^"]*)"', t):
            add(m.group(1), str(p.relative_to(web_path)))
    for p in (web_path / "static" / "js").rglob("*.js"):
        t = read(p)
        for m in re.finditer(r'class(?:Name)?\s*=\s*[\'"`]([^\'"`$]*)[\'"`]', t):
            add(m.group(1), str(p.relative_to(web_path)))
        for m in re.finditer(r'classList\.(?:add|toggle|remove)\(([^)]*)\)', t):
            for s in re.findall(r'[\'"]([^\'"]+)[\'"]', m.group(1)):
                add(s, str(p.relative_to(web_path)))

    missing = sorted(c for c in used if c not in defined)
    return used, defined, missing


if __name__ == "__main__":
    used, defined, missing = run_audit()
    print(f"classes used: {len(used)} | defined: {len(used) - len(missing)} | MISSING: {len(missing)}")
    for c in missing:
        print(f"  .{c:32s} {', '.join(sorted(used[c]))[:90]}")
    sys.exit(1 if missing else 0)
