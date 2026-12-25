from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS_PATH = ROOT / "web_static" / "css" / "base.css"


def test_cross_platform_semantic_colour_roles_use_existing_theme_tokens():
    css = CSS_PATH.read_text(encoding="utf-8")

    roles = (
        "--ptos-color-primary: var(--accent);",
        "--ptos-color-on-primary: var(--text-on-accent);",
        "--ptos-color-background: var(--bg);",
        "--ptos-color-on-background: var(--text);",
        "--ptos-color-surface: var(--card);",
        "--ptos-color-on-surface: var(--text);",
        "--ptos-color-outline: var(--border);",
        "--ptos-color-error: var(--error);",
    )
    for role in roles:
        assert role in css


def test_shared_design_roles_cover_type_shape_elevation_and_spacing():
    css = CSS_PATH.read_text(encoding="utf-8")

    for token in (
        "--ptos-type-display:",
        "--ptos-type-headline:",
        "--ptos-type-body:",
        "--ptos-type-label:",
        "--ptos-shape-control:",
        "--ptos-shape-card:",
        "--ptos-shape-pill:",
        "--ptos-elevation-low:",
        "--ptos-elevation-medium:",
        "--ptos-space-1:",
        "--ptos-space-6:",
    ):
        assert token in css


def test_design_roles_are_defined_once_and_remain_theme_aware():
    css = CSS_PATH.read_text(encoding="utf-8")

    assert css.count("--ptos-color-primary:") == 1
    assert ":root[data-theme=\"dark\"]" in css
    assert "@media (prefers-color-scheme: dark)" in css
    assert "--ptos-color-primary: var(--accent);" in css
