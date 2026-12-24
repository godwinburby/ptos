from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_mobile_drawer_swipe_restores_original_edge_start_range():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert "function initMobileDrawerEdgeSwipe()" in js
    assert "var START_MIN_X = 32;" in js
    assert "var START_MAX_X = 72;" in js
    assert "var MIN_SWIPE_X = 72;" in js
    assert "if (touch.clientX < START_MIN_X || touch.clientX > START_MAX_X) return;" in js
    assert 'window.matchMedia("(max-width: 767px)")' in js
    assert "toggleMoreMenu();" in js


def test_mobile_drawer_edge_swipe_requires_horizontal_rightward_motion():
    js = (REPO_ROOT / "web_static/js/nav_chords.js").read_text(encoding="utf-8")

    assert "dx >= MIN_SWIPE_X" in js
    assert "dx > dy * DIRECTION_RATIO" in js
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
