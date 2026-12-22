from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_mobile_bottom_navigation_has_comfortable_proportions():
    css = (REPO_ROOT / "web_static/css/base.css").read_text(encoding="utf-8")
    assert "--nav-h:     90px;" in css
    assert ".nav-item svg    { width: 28px; height: 28px; display: block; }" in css
    nav_item = css.split(".nav-item {", 1)[1].split("}", 1)[0]
    assert "padding: 8px 0;" in nav_item
    assert "font-size: var(--fs-xs);" in nav_item


def test_mobile_bottom_navigation_keeps_safe_area_separate():
    css = (REPO_ROOT / "web_static/css/base.css").read_text(encoding="utf-8")
    bottom_nav = css.split(".bottom-nav {", 1)[1].split("}", 1)[0]
    assert "height: calc(var(--nav-h) + var(--safe-b));" in bottom_nav
    assert "padding-bottom: var(--safe-b);" in bottom_nav
