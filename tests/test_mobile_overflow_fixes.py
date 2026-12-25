import json
from datetime import date, timedelta
import os
from pathlib import Path

import ptos
import ptos_todo
import ptos_web
from ptos_web import app


REPO_ROOT = Path(__file__).resolve().parents[1]


def _repo_text(rel):
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def _write_todo(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))


class TestRoutinesMobileOverflow:
    def test_routine_cards_allow_shrinking_and_wrapping(self):
        html = _repo_text("web_templates/routines.html")
        item = html.split(".routine-item {", 1)[1].split("}", 1)[0]
        assert "flex-wrap: wrap;" not in item
        assert "min-width: 0;" in item
        desc_block = html.split(".routine-desc {", 1)[1].split("}", 1)[0]
        assert "min-width: 0;" in desc_block
        assert "overflow-wrap: anywhere;" in desc_block
        mobile_item = html.split("#view-cards .routine-item {", 1)[1].split("}", 1)[0]
        assert "flex-wrap:nowrap;" in mobile_item.replace(" ", "")

    def test_routine_day_view_uses_two_row_block_layout(self):
        html = _repo_text("web_templates/routines.html")
        block = html.split(".rv-block {", 1)[1].split("}", 1)[0]
        assert "min-width: 0;" in block
        assert "display:flex;" in block.replace(" ", "")
        main = html.split(".rv-block-main {", 1)[1].split("}", 1)[0]
        assert "display:flex;" in main.replace(" ", "")
        assert "min-width: 0;" in main
        meta = html.split(".rv-block-meta {", 1)[1].split("}", 1)[0]
        assert "display:flex;" in meta.replace(" ", "")
        assert "flex-wrap:wrap;" in meta.replace(" ", "")
        assert "min-width:0;" in meta.replace(" ", "")
        desc = html.split("  .rv-block-desc {", 1)[1].split("}", 1)[0]
        assert "min-width: 0;" in desc
        assert "flex: 1 1 0;" in desc
        assert "overflow-wrap:anywhere;" in desc.replace(" ", "")
        time = html.split(".rv-block-time {", 1)[1].split("}", 1)[0]
        assert "flex-shrink: 0;" in time
        # structure: title/delete are in main row, metadata in separate meta row
        assert "rv-block-main" in html
        assert "rv-block-meta" in html
        assert '<div class="rv-block-meta">' in html
        # delete control stays in main row (not in metadata row)
        main_section = html.split('<div class="rv-block-main">', 1)[1].split('<div class="rv-block-meta">', 1)[0]
        assert "routine-del" in main_section
        meta_section = html.split('<div class="rv-block-meta">', 1)[1].split("</div>", 1)[0]
        assert "routine-del" not in meta_section
        assert "rv-block-time" in meta_section

    def test_routine_timeline_prevents_horizontal_page_overflow(self):
        html = _repo_text("web_templates/routines.html")
        timeline = html.split(".rv-timeline {", 1)[1].split("}", 1)[0]
        assert "overflow-x:hidden;" in timeline.replace(" ", "")
        assert "minmax(0,1fr)" in timeline.replace(" ", "")
        mobile = html.split("@media (max-width:767px) {", 1)[1]
        # Day view keeps a narrow hour axis beside a shrinkable timeline column.
        assert "grid-template-columns:48pxminmax(0,1fr);" in mobile.replace(" ", "")
        assert "overflow-wrap:anywhere;" in mobile.replace(" ", "")
        assert "word-break:break-word;" in mobile.replace(" ", "")
        # Day blocks and the current-time marker remain positioned by timeline time.
        assert ".rv-block {\n      position:absolute;" in mobile
        assert ".rv-now { position:absolute;" in mobile
        assert "min-width:0;" in mobile.replace(" ", "")
        assert ".rv-block-main" in mobile
        assert ".rv-block-meta" in mobile
        # Keep the layout fluid at common phone widths; do not hard-code viewport widths.
        for width in ("320px", "360px", "412px"):
            assert width not in mobile

    def test_routines_day_view_renders_long_title_and_metadata(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        long_title = "A" * 70
        _write_todo(str(todo_path), [
            f"(A) 2026-12-22 {long_title} +routine @morning due:2026-12-22 due_time:07:00 rec:1d",
        ])
        client = app.test_client()
        resp = client.get("/routines?view=day")
        assert resp.status_code == 200
        body = resp.get_data(as_text=True)
        assert long_title in body
        assert "rv-block-main" in body
        assert "rv-block-meta" in body
        assert "routine-del" in body
        main_rows = body.split('<div class="rv-block-main">')[1:]
        assert any(
            long_title in row.split('<div class="rv-block-meta">', 1)[0]
            and "routine-del" in row.split('<div class="rv-block-meta">', 1)[0]
            for row in main_rows
        )

    def test_routines_day_metadata_combinations_stay_in_meta_row(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        today = date.today().isoformat()
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        _write_todo(str(todo_path), [
            f"(A) {yesterday} Brief +routine @morning due:{yesterday} due_time:07:00 rec:1d",
            f"(C) {today} Take a short walk around the block +routine @morning due:{today} due_time:08:30 rec:1w",
            f"{today} Plain routine with no priority or recurrence +routine @morning due:{today} due_time:09:15",
        ])
        resp = app.test_client().get("/routines?view=day")
        assert resp.status_code == 200
        body = resp.get_data(as_text=True)
        assert body.count('<div class="rv-block-main">') == 3
        assert body.count('<div class="rv-block-meta">') == 3
        assert 'class="routine-due overdue"' in body
        assert 'class="todo-pri A"' in body
        assert 'class="todo-pri C"' in body
        meta_rows = body.split('<div class="rv-block-meta">')[1:]
        assert len(meta_rows) == 3
        meta_html = [row.split("</div>", 1)[0] for row in meta_rows]
        assert sum('<span class="routine-rec"' in row for row in meta_html) == 2
        assert sum('class="todo-pri ' in row for row in meta_html) == 2
        assert sum('class="routine-due overdue"' in row for row in meta_html) == 1
        assert all('routine-del' not in row for row in meta_html)
        assert "Brief" in body
        assert "Take a short walk around the block" in body
        assert "Plain routine with no priority or recurrence" in body

    def test_routines_page_renders(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(str(todo_path), [])
        client = app.test_client()
        resp = client.get("/routines")
        assert resp.status_code == 200


class TestRoutinesCardsMobileLayout:
    def test_cards_markup_has_two_rows_per_routine(self):
        html = _repo_text("web_templates/routines.html")
        cards = html.split('<div id="view-cards">', 1)[1].split('{# ═', 1)[0]
        main = cards.split('<div class="rc-main">', 1)[1].split('<div class="rc-meta">', 1)[0]
        meta = cards.split('<div class="rc-meta">', 1)[1].split("</div>", 1)[0]
        assert "todo-check" in main
        assert "routine-desc rc-desc" in main
        assert "routine-del rc-del" in main
        assert "routine-time" in meta
        assert "routine-rec" in meta
        assert "routine-due" in meta
        assert "todo-pri" in meta
        assert "routine-del" not in meta

    def test_cards_mobile_css_structure(self):
        html = _repo_text("web_templates/routines.html")
        desktop = html.split("@media (min-width:768px) {", 1)[1].split("\n  }", 1)[0]
        assert "#view-cards .rc-main, #view-cards .rc-meta { display:contents; }" in desktop
        assert "#view-cards .rc-del { order:10; }" in desktop
        mobile = html.split("@media (max-width:767px) {", 1)[1].split("\n    .rv-timeline", 1)[0]
        assert "flex-direction:column;" in mobile
        assert "min-width:0;" in mobile.replace(" ", "")
        assert "overflow-wrap:break-word;" in mobile
        assert "word-break:normal;" in mobile
        assert "margin-left:auto;" in mobile
        assert "flex-wrap:wrap;" in mobile
        assert "padding-left:32px;" in mobile

    def test_cards_render_varied_titles_and_metadata(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        long_title = "A" * 70
        today = date.today().isoformat()
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        _write_todo(str(todo_path), [
            f"(A) {yesterday} Brief +routine @morning due:{yesterday} due_time:07:00 rec:1d",
            f"(C) {today} {long_title} +routine @morning due:{today} due_time:08:30 rec:1w",
            f"{today} Take a short walk around the block +routine @morning due:{today} due_time:09:15",
            f"(B) {today} Another morning routine with all metadata +routine @morning due:{today} due_time:10:00 rec:1m",
        ])
        _write_todo(str(done_path), [
            f"x {today} {today} Done routine +routine @morning",
        ])
        resp = app.test_client().get("/routines?view=cards")
        assert resp.status_code == 200
        body = resp.get_data(as_text=True)
        cards = body.split('<div id="view-cards">', 1)[1].split('<div id="view-day"', 1)[0]
        assert cards.count('<div class="rc-main">') == 5
        assert cards.count('<div class="rc-meta">') == 5
        assert long_title in cards
        assert "Brief" in cards
        assert "Take a short walk around the block" in cards
        assert 'class="routine-due overdue"' in cards
        assert 'class="todo-pri A"' in cards
        assert 'class="todo-pri B"' in cards
        assert 'class="todo-pri C"' in cards
        assert 'class="routine-time"' in cards
        assert 'class="routine-rec"' in cards
        main_sections = [
            part.split('<div class="rc-meta">', 1)[0]
            for part in cards.split('<div class="rc-main">')[1:]
        ]
        assert any(long_title in part and "routine-del rc-del" in part for part in main_sections)
        assert all("todo-check" in part for part in main_sections)
        meta_sections = [part.split("</div>", 1)[0] for part in cards.split('<div class="rc-meta">')[1:]]
        assert all("routine-del" not in part and "routine-desc" not in part for part in meta_sections)
        assert "rv-block-main" not in cards

    def test_day_view_two_row_structure_remains_intact(self):
        html = _repo_text("web_templates/routines.html")
        day = html.split('<div id="view-day"', 1)[1]
        assert '<div class="rv-block-main">' in day
        assert '<div class="rv-block-meta">' in day
        assert "rc-main" not in day


class TestHomeWidgetOverflow:
    def test_home_widget_host_constrains_width(self):
        js = _repo_text("web_static/js/widget_host.js")
        assert '.ph-widget{position:relative;min-width:0;max-width:100%;}' in js
        assert '.ph-head{display:flex;align-items:center;gap:10px;padding:10px 14px 0;min-width:0;}' in js
        assert '.ph-body{padding:8px 6px 6px;min-width:0;max-width:100%;}' in js
        assert '.ph-body .card{min-width:0;max-width:100%;}' in js

    def test_home_sections_constrain_width(self):
        css = _repo_text("web_static/css/components.css")
        assert "[data-home-section] { min-width:0; max-width:100%; }" in css
        assert ".home-widget-run {  display:grid;grid-template-columns:1fr;gap:12px;margin:0 0 12px;min-width:0;  }" in css

    def test_home_page_renders_widget_sections(self, monkeypatch):
        import ptos_service as svc
        monkeypatch.setattr(svc, "get_home_page", lambda: "")
        client = app.test_client()
        resp = client.get("/?fallback=1")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'data-home-section="today"' in html
        assert 'id="home-widget-specs"' in html
