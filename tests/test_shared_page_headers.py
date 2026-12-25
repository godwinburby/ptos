from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_shared_page_header_styles_are_defined():
    css = (ROOT / "web_static/css/base.css").read_text(encoding="utf-8")

    assert ".app-page-header {" in css
    assert ".app-page-header--stacked" in css
    assert ".app-page-header--journal" in css


def test_primary_pages_use_the_shared_header_pattern():
    expected = {
        "queries.html": "app-page-header",
        "browse.html": "app-page-header",
        "calendar.html": "app-page-header",
        "projects.html": "app-page-header",
        "areas.html": "app-page-header",
        "settings.html": "app-page-header",
        "routines.html": "app-page-header",
        "journal.html": "app-page-header--journal",
    }

    for filename, marker in expected.items():
        template = (ROOT / "web_templates" / filename).read_text(encoding="utf-8")
        assert marker in template, f"{filename} should use {marker}"


def test_shared_page_headers_do_not_replace_page_specific_controls():
    checks = {
        "calendar.html": "goCalendar(this.value)",
        "projects.html": "/projects/new",
        "settings.html": "saveSettings()",
        "routines.html": "setView('cards')",
        "journal.html": "_mdEditorTriggerSave(false)",
    }

    for filename, marker in checks.items():
        template = (ROOT / "web_templates" / filename).read_text(encoding="utf-8")
        assert marker in template, f"{filename} lost its page-specific control"
