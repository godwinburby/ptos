"""Workspace templates (templates/*.md): editor service, web routes, CLI."""

import os

import pytest

import ptos
import ptos_cli
import ptos_service as svc


def _write(stem, content):
    full = os.path.join(ptos.TEMPLATE_DIR, stem + ".md")
    os.makedirs(ptos.TEMPLATE_DIR, exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    return full


def _read(stem):
    with open(os.path.join(ptos.TEMPLATE_DIR, stem + ".md"),
              encoding="utf-8", newline="") as f:
        return f.read()


class TestTemplateService:
    def test_list_empty_folder(self):
        assert svc.list_templates() == []

    def test_list_missing_folder(self, monkeypatch, tmp_path):
        monkeypatch.setattr(ptos, "TEMPLATE_DIR", str(tmp_path / "nope"))
        assert svc.list_templates() == []

    def test_list_reads_markdown_only(self):
        _write("book", "# Book\n")
        _write("note", "# Note\n")
        with open(os.path.join(ptos.TEMPLATE_DIR, "ignore.txt"), "w",
                  encoding="utf-8") as f:
            f.write("not a template")
        names = [t["name"] for t in svc.list_templates()]
        assert names == ["book", "note"]

    def test_list_meta_shape(self):
        _write("weekly_review", "# Week\n")
        item = svc.list_templates()[0]
        assert item["name"] == "weekly_review"
        assert item["filename"] == "weekly_review.md"
        assert item["label"] == "Weekly Review"
        assert item["content"] == "# Week\n"
        assert item["size"] > 0
        assert item["modified"]

    def test_get_template(self):
        _write("youtube", "# Video\n")
        item = svc.get_template("youtube.md")
        assert item["name"] == "youtube"
        assert item["content"] == "# Video\n"

    def test_get_missing_raises(self):
        with pytest.raises(svc.PTOSError):
            svc.get_template("nope")

    def test_save_creates_file(self):
        item = svc.save_template("meeting", "# Meeting\n")
        assert item["content"] == "# Meeting\n"
        assert _read("meeting") == "# Meeting\n"

    def test_save_normalises_crlf_to_lf(self):
        svc.save_template("crlf", "# A\r\nline\r\n")
        raw = open(os.path.join(ptos.TEMPLATE_DIR, "crlf.md"), "rb").read()
        assert b"\r" not in raw
        assert raw == b"# A\nline\n"

    def test_save_overwrites_existing(self):
        _write("book", "old")
        svc.save_template("book", "new")
        assert _read("book") == "new"

    def test_create_refuses_existing(self):
        _write("book", "old")
        with pytest.raises(svc.PTOSError):
            svc.create_template("book", "new")
        assert _read("book") == "old"

    def test_create_strips_md_extension(self):
        item = svc.create_template("book.md", "# B\n")
        assert item["filename"] == "book.md"
        assert os.path.isfile(os.path.join(ptos.TEMPLATE_DIR, "book.md"))
        assert not os.path.exists(os.path.join(ptos.TEMPLATE_DIR, "book.md.md"))

    def test_delete_removes_file(self):
        _write("book", "x")
        svc.delete_template("book")
        assert not os.path.exists(os.path.join(ptos.TEMPLATE_DIR, "book.md"))

    def test_delete_missing_raises(self):
        with pytest.raises(svc.PTOSError):
            svc.delete_template("nope")

    @pytest.mark.parametrize("bad", ["", "   ", "a/b", "a\\b", "..", "a:b",
                                     "a*b", "a?", 'a"b', "a<b", "a>b", "a|b"])
    def test_bad_names_rejected(self, bad):
        with pytest.raises(svc.PTOSError):
            svc.template_full_path(bad)

    def test_template_path_cannot_escape_folder(self):
        full = svc.template_full_path("book")
        assert os.path.dirname(full) == os.path.realpath(ptos.TEMPLATE_DIR)

    def test_name_surrounding_space_trimmed(self):
        assert svc.template_full_path("  book  ") == \
            svc.template_full_path("book")


class TestNotesPageTemplates:
    def test_dynamic_files_listed(self):
        _write("book", "# Book\n")
        from ptos_web import _notes_page_templates
        files = _notes_page_templates()["files"]
        names = [f["name"] for f in files]
        assert "book" in names
        assert files[names.index("book")]["content"] == "# Book\n"

    def test_special_templates_not_duplicated(self):
        for stem in ("journal", "weekly_review", "monthly_review",
                     "quarterly_review", "yearly_review"):
            _write(stem, "# x\n")
        from ptos_web import _notes_page_templates
        names = [f["name"] for f in _notes_page_templates()["files"]]
        for stem in ("journal", "weekly_review", "monthly_review",
                     "quarterly_review", "yearly_review"):
            assert stem not in names

    def test_builtin_option_names_not_duplicated(self):
        for stem in ("blank", "dashboard", "project", "area", "folder"):
            _write(stem, "# x\n")
        from ptos_web import _notes_page_templates
        names = [f["name"] for f in _notes_page_templates()["files"]]
        for stem in ("blank", "dashboard", "project", "area", "folder"):
            assert stem not in names

    def test_note_sorts_first(self):
        _write("book", "# B\n")
        _write("note", "# N\n")
        from ptos_web import _notes_page_templates
        names = [f["name"] for f in _notes_page_templates()["files"]]
        assert names[0] == "note"


class TestTemplatesWeb:
    @pytest.fixture()
    def client(self):
        from ptos_web import app
        app.config["TESTING"] = True
        return app.test_client()

    def test_page_renders(self, client):
        resp = client.get("/templates")
        assert resp.status_code == 200
        assert b"Templates" in resp.data

    def test_page_lists_template(self, client):
        _write("book", "# Book\n")
        html = client.get("/templates").get_data(as_text=True)
        assert "book.md" in html
        assert "Book" in html

    def test_edit_page_shows_content(self, client):
        _write("book", "# Book body\n")
        html = client.get("/templates/book").get_data(as_text=True)
        assert "# Book body" in html

    def test_edit_missing_404(self, client):
        resp = client.get("/templates/nope")
        assert resp.status_code == 404

    def test_save_route(self, client):
        resp = client.post("/api/templates/save",
                           json={"name": "meeting", "content": "# M\n"})
        data = resp.get_json()
        assert data["ok"] is True
        assert data["name"] == "meeting"
        assert _read("meeting") == "# M\n"

    def test_save_requires_json(self, client):
        resp = client.post("/api/templates/save", data="nope",
                           content_type="text/plain")
        assert resp.status_code == 400
        assert resp.get_json()["ok"] is False

    def test_create_refuses_existing(self, client):
        _write("book", "old")
        data = client.post("/api/templates/save",
                           json={"name": "book", "content": "new",
                                 "create": True}).get_json()
        assert data["ok"] is False
        assert _read("book") == "old"

    def test_delete_requires_json(self, client):
        resp = client.post("/api/templates/delete", data="nope",
                           content_type="text/plain")
        assert resp.status_code == 400

    def test_delete_route(self, client):
        _write("book", "x")
        data = client.post("/api/templates/delete",
                           json={"name": "book"}).get_json()
        assert data["ok"] is True
        assert not os.path.exists(os.path.join(ptos.TEMPLATE_DIR, "book.md"))

    def test_notes_popup_offers_dynamic_template(self, client):
        _write("book", "# Book\n")
        html = client.get("/notes").get_data(as_text=True)
        assert '<option value="book">' in html
        assert "Manage templates" in html


def _run(monkeypatch, *argv):
    monkeypatch.setattr("sys.argv", ["ptos"] + list(argv))
    ptos_cli.main()


class TestTemplatesCli:
    def test_list_empty(self, monkeypatch, capsys):
        _run(monkeypatch, "--templates", "list")
        assert "No templates" in capsys.readouterr().out

    def test_list_shows_file(self, monkeypatch, capsys):
        _write("book", "# Book\n")
        _run(monkeypatch, "--templates", "list")
        out = capsys.readouterr().out
        assert "book.md" in out
        assert "templates/" in out

    def test_show(self, monkeypatch, capsys):
        _write("book", "# Book body\n")
        _run(monkeypatch, "--templates", "show", "book")
        assert "# Book body" in capsys.readouterr().out

    def test_show_missing_exits(self, monkeypatch):
        with pytest.raises(SystemExit):
            _run(monkeypatch, "--templates", "show", "nope")

    def test_new(self, monkeypatch, capsys):
        _run(monkeypatch, "--templates", "new", "meeting",
              "--content", "# M\n")
        assert "Created" in capsys.readouterr().out
        assert _read("meeting") == "# M\n"

    def test_new_refuses_existing(self, monkeypatch):
        _write("book", "old")
        with pytest.raises(SystemExit):
            _run(monkeypatch, "--templates", "new", "book", "--content", "x")
        assert _read("book") == "old"

    def test_delete(self, monkeypatch, capsys):
        _write("book", "x")
        _run(monkeypatch, "--templates", "delete", "book")
        assert "Deleted" in capsys.readouterr().out
        assert not os.path.exists(os.path.join(ptos.TEMPLATE_DIR, "book.md"))

    def test_unknown_action_exits(self, monkeypatch):
        with pytest.raises(SystemExit) as exc:
            _run(monkeypatch, "--templates", "bogus")
        assert "Unknown --templates action" in str(exc.value.code)

class TestSharedMobileFab:
    def test_fab_is_larger_and_always_opens_add_record(self):
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        css = (root / "web_static" / "css" / "base.css").read_text(
            encoding="utf-8"
        )
        template = (root / "web_templates" / "base.html").read_text(
            encoding="utf-8"
        )

        assert "width: 55px; height: 55px;" in css
        assert 'width="25" height="25"' in template
        assert "function floatingAddAction(){ location.href='/add'; }" in template
        assert "openTodoModal('add')" not in template
