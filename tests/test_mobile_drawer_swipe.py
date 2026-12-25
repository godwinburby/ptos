from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_mobile_drawer_global_swipe_is_registered_on_document():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert "(function initMobileDrawerGlobalSwipe()" in js
    assert 'document.addEventListener("touchstart"' in js
    assert 'document.addEventListener("touchend"' in js
    assert 'document.addEventListener("touchcancel"' in js
    assert 'window.matchMedia("(max-width: 767px)")' in js


def test_mobile_drawer_global_swipe_uses_clear_horizontal_thresholds():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert "var MIN_SWIPE_X = 80;" in js
    assert "var DIRECTION_RATIO = 1.5;" in js
    assert "Math.abs(dx) < MIN_SWIPE_X" in js
    assert "Math.abs(dx) <= dy * DIRECTION_RATIO" in js
    assert "event.touches.length !== 1" in js
    assert "event.changedTouches.length !== 1" in js


def test_mobile_drawer_global_swipe_preserves_horizontal_scrollers_and_native_controls():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert "function isInsideHorizontalScroller(target)" in js
    assert "function isNativeInteractiveTarget(target)" in js
    assert 'overflowX === "auto" || overflowX === "scroll" || overflowX === "overlay"' in js
    assert "node.scrollWidth > node.clientWidth + 1" in js
    assert 'tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || node.isContentEditable' in js


def test_mobile_drawer_global_swipe_uses_passive_touch_listeners():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert 'document.addEventListener("touchstart"' in js
    assert 'document.addEventListener("touchend"' in js
    assert 'document.addEventListener("touchcancel"' in js
    assert js.count("{ passive: true }") >= 3


def test_mobile_drawer_global_swipe_opens_and_closes_based_on_initial_drawer_state():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert 'wasOpen: menu.style.display !== "none"' in js
    assert 'var wasOpen = gesture.wasOpen;' in js
    assert 'if (!menu || (menu.style.display !== "none") !== wasOpen) return;' in js
    assert 'if ((!wasOpen && dx > 0) || (wasOpen && dx < 0)) toggleMoreMenu();' in js
    assert "ANDROID_BACK_EDGE_PX" not in js
    assert "function isInsideDrawerContent(target, menu)" not in js
