from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS_PATH = ROOT / "web_static" / "css" / "base.css"


def test_shared_control_tokens_and_base_styles_exist():
    css = CSS_PATH.read_text(encoding="utf-8")

    assert "--control-height: 42px;" in css
    assert "--control-height-sm: 36px;" in css
    assert ".btn {" in css
    assert ".btn-sm {" in css
    assert ".icon-btn," in css
    assert ".chip {" in css


def test_shared_controls_use_theme_aware_states():
    css = CSS_PATH.read_text(encoding="utf-8")

    assert ".btn:focus-visible" in css
    assert ".icon-btn:focus-visible" in css
    assert ".chip:focus-visible" in css
    assert "box-shadow: 0 0 0 2px var(--accent-lt);" in css
    assert "background: var(--accent-lt);" in css


def test_mobile_shared_controls_keep_comfortable_touch_targets():
    css = CSS_PATH.read_text(encoding="utf-8")
    mobile = css.rsplit("@media (max-width: 767px)", 1)[-1]

    assert ".btn," in mobile
    assert ".btn-sm," in mobile
    assert "min-height: 44px;" in mobile
    assert "min-width: 44px;" in mobile
    assert ".chip { min-height: 40px; }" in mobile


def test_shared_card_styles_remain_theme_driven():
    css = CSS_PATH.read_text(encoding="utf-8")

    assert ".card," in css
    assert "border-color: var(--border);" in css
    assert "border-radius: var(--radius-lg);" in css
