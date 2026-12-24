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


def test_mobile_navigation_matches_android_toolbar_and_drawer():
    css = (REPO_ROOT / "web_static/css/base.css").read_text(encoding="utf-8")
    template = (REPO_ROOT / "web_templates/base.html").read_text(encoding="utf-8")

    assert 'class="mobile-nav-menu-button"' in template
    assert 'onclick="toggleMoreMenu(event)"' in template
    assert 'class="mobile-drawer-title">PTOS' in template
    assert 'class="mobile-drawer-theme-row"' in template
    assert 'class="mobile-drawer-scale-row"' in template
    assert "min-height: 68px;" in css
    assert "flex: 0 0 48px;" in css
    assert "width: min(300px, 80vw);" in css
    assert "height: 100dvh;" in css
    assert "#more-btn { display: none !important; }" in css


def test_native_android_navigation_does_not_duplicate_hamburger():
    template = (REPO_ROOT / "web_templates/base.html").read_text(encoding="utf-8")
    css = (REPO_ROOT / "web_static/css/base.css").read_text(encoding="utf-8")

    assert "PTOSNativePrefs" in template
    assert "html.ptos-native-app .mobile-nav-menu-button" in css
