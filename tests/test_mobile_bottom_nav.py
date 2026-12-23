from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_mobile_bottom_navigation_has_identical_theme_geometry():
    css = (REPO_ROOT / "web_static/css/base.css").read_text(encoding="utf-8")
    assert "--nav-h:     80px;" in css
    assert "--nav-h:80px;" in css
    assert ".nav-item svg    { width: 24px; height: 24px; display: block; }" in css


def test_mobile_bottom_navigation_keeps_safe_area_separate():
    css = (REPO_ROOT / "web_static/css/base.css").read_text(encoding="utf-8")
    bottom_nav = css.split(".bottom-nav {", 1)[1].split("}", 1)[0]
    assert "height: calc(var(--nav-h) + var(--safe-b));" in bottom_nav
    assert "padding-bottom: var(--safe-b);" in bottom_nav
