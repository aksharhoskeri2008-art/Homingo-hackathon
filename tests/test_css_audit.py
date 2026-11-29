"""Test CSS audit to verify all CSS classes used across templates and JS are defined."""
from scripts.css_audit import run_audit


def test_no_missing_css_classes():
    """Verify that every CSS class used in Jinja templates or client JS files is defined in stylesheets."""
    used, defined, missing = run_audit()

    assert len(missing) == 0, (
        f"CSS audit failed: {len(missing)} undefined classes detected!\n"
        f"Missing classes:\n" + "\n".join(f"  .{cls}: used in {sorted(used[cls])}" for cls in missing)
    )
