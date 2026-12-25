from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_mobile_drawer_swipe_starts_anywhere_in_left_half_but_preserves_android_back_edge():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert "function initMobileDrawerEdgeSwipe()" in js
    assert "var ANDROID_BACK_EDGE_PX = 24;" in js
    assert "var leftHalfWidth = window.innerWidth / 2;" in js
    assert "var MIN_SWIPE_X = 72;" in js
    assert "if (touch.clientX < ANDROID_BACK_EDGE_PX) return;" in js
    assert "if (touch.clientX > leftHalfWidth) return;" in js
    assert 'window.matchMedia("(max-width: 767px)")' in js
    assert "toggleMoreMenu();" in js


def test_mobile_drawer_edge_swipe_requires_horizontal_rightward_motion():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert "Math.abs(dx) < MIN_SWIPE_X" in js
    assert "Math.abs(dx) <= dy * DIRECTION_RATIO" in js
    assert 'event.touches.length !== 1' in js
    assert 'event.changedTouches.length !== 1' in js


def test_mobile_drawer_edge_swipe_allows_controls_but_ignores_horizontal_scrollers():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert "function isEditableTarget" not in js
    assert "isInsideHorizontalScroller(target)" in js
    assert 'overflowX === "auto" || overflowX === "scroll" || overflowX === "overlay"' in js
    assert "node.scrollWidth > node.clientWidth + 1" in js


def test_mobile_drawer_edge_swipe_uses_passive_touch_listeners():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert 'document.addEventListener("touchstart"' in js
    assert 'document.addEventListener("touchend"' in js
    assert 'document.addEventListener("touchcancel"' in js
    assert js.count("{ passive: true }") >= 3


def test_mobile_drawer_left_swipe_closes_only_from_inside_open_panel():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert "function isInsideDrawerContent(target, menu)" in js
    assert 'gesture = { x: touch.clientX, y: touch.clientY, direction: "close" };' in js
    assert 'direction === "close" && dx < 0' in js
    assert "Math.abs(dx) < MIN_SWIPE_X" in js
    assert "touch.clientX < ANDROID_BACK_EDGE_PX" in js
    assert "isInsideHorizontalScroller(target)" in js
