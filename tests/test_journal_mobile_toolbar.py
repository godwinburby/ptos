from pathlib import Path


def test_journal_uses_compact_mobile_markdown_toolbar():
    root = Path(__file__).resolve().parents[1]
    journal = (root / "web_templates" / "journal.html").read_text(encoding="utf-8")
    editor = (root / "web_templates" / "_markdown_editor.html").read_text(encoding="utf-8")

    assert "{% set compact_mobile_toolbar = true %}" in journal
    assert 'id="btn-edit"' in editor
    assert 'id="btn-preview"' in editor
    assert 'class="md-toolbar-more"' in editor
    assert 'class="md-toolbar-menu"' in editor
    assert ".md-toolbar-journal .md-toolbar-secondary { display:none; }" in editor
    assert ".md-toolbar-journal .md-toolbar-menu .md-toolbar-secondary" in editor
    assert 'document.addEventListener("click", function(e)' in editor
    assert '_toolbarMore.contains(e.target)' in editor
    assert '_toolbarMore.open = false' in editor
    assert ".md-toolbar-journal .md-toolbar-more { display:block; }" in editor
    assert 'id="btn-syntax"' in editor
    assert 'id="btn-blocks"' in editor
    assert 'id="btn-insert"' in editor



def test_pages_use_compact_mobile_markdown_toolbar():
    root = Path(__file__).resolve().parents[1]
    pages = (root / "web_templates" / "notes_edit.html").read_text(encoding="utf-8")

    assert "{% set compact_mobile_toolbar = true %}" in pages
    assert '{% include "_markdown_editor.html" with context %}' in pages
