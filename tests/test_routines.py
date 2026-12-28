"""
tests/test_routines.py  —  Tests for the routines view (checkbox cards over +routine todos)
"""

import datetime as dt, json, os, re, pytest
from pathlib import Path
import ptos
import ptos_todo
import ptos_service as svc
import ptos_web
from ptos_web import app


def _write_todo(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


_REPO_ROOT = Path(__file__).resolve().parents[1]


def _page_state(html):
    m = re.search(r"window\.PTOS_PAGE\s*=\s*(\{.*?\});\s*</script>", html, re.S)
    assert m, "window.PTOS_PAGE not found in page shell HTML"
    return json.loads(m.group(1))


def _page_data(html):
    m = re.search(
        r'<script type="application/json" id="page-data">(.*?)</script>',
        html, re.S)
    assert m, "page-data JSON not found in page shell HTML"
    return json.loads(m.group(1))


def _repo_text(rel):
    return (_REPO_ROOT / rel).read_text(encoding="utf-8")


TODAY = dt.date.today()
TODAY_S = TODAY.isoformat()
YESTERDAY = (TODAY - dt.timedelta(days=1)).isoformat()
TOMORROW = (TODAY + dt.timedelta(days=1)).isoformat()


class TestRoutinesPage:
    def test_empty_shows_empty_state(self, tmp_path, monkeypatch):
        monkeypatch.setattr(ptos, "TODO_PATH", str(tmp_path / "todo" / "todo.txt"))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(tmp_path / "todo" / "todo.txt"))
        client = app.test_client()
        resp = client.get("/routines")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "No routine todos found" in html

    def test_generic_attr_chips_render_in_modal(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(str(todo_path), [])
        resp = app.test_client().get("/routines")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'id="modal-attr-area-chips"' in html
        assert 'data-attr-key="area"' in html

    def test_cards_grouped_by_context(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Check mail +routine @morning due:{TODAY_S}",
            f"(B) {TODAY_S} Call clients +routine @morning due:{TODAY_S}",
            f"(A) {TODAY_S} Tally cash card +routine @evening due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert "morning" in html.lower()

    def test_recurrence_badge_shown_per_routine(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Check mail +routine @morning rec:1d due:{TODAY_S}",
            f"(B) {TODAY_S} Water plants +routine @wednesday rec:1w due:{TODAY_S}",
            f"(C) {TODAY_S} No repeat +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert 'class="routine-rec" title="Repeats daily">daily</span>' in html
        assert 'class="routine-rec" title="Repeats weekly">weekly</span>' in html
        assert "Repeats " not in html.replace('class="routine-rec" title="Repeats daily">daily', "").replace('class="routine-rec" title="Repeats weekly">weekly', "")

    def test_no_context_goes_to_other(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"{TODAY_S} Unsorted routine +routine due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert "other" in html.lower()

    def test_unknown_context_dropped_from_cards(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Custom ctx +routine @workout due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        cards_html = html.split('id="view-cards"')[1].split('id="view-day"')[0]
        assert "workout" not in cards_html.lower()

    def test_only_routine_todos_shown(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"{TODAY_S} Buy groceries +Home @errand due:{TODAY_S}",
            f"{TODAY_S} Check mail +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "Check mail" in html
        assert "Buy groceries" not in html

    def test_overdue_todos_appear(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {YESTERDAY} Overdue task +routine @morning due:{YESTERDAY}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert "Overdue task" in html

    def test_progress_bar_count(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        done_path = tmp_path / "done.txt"
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Check mail +routine @morning due:{TODAY_S}",
            f"(B) {TODAY_S} Call clients +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "2" in html

    def test_nav_entry_present(self, tmp_path, monkeypatch):
        monkeypatch.setattr(ptos, "TODO_PATH", str(tmp_path / "todo" / "todo.txt"))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(tmp_path / "todo" / "todo.txt"))
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "/routines" in html
        assert "Routines" in html


class TestRoutinesComplete:
    def test_complete_via_existing_endpoint(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Check mail +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.post("/todo/complete", json={"line_no": 1})
        data = resp.get_json()
        assert data["ok"] is True
        with open(todo_path) as f:
            remaining = f.read().strip()
        assert remaining == ""
        with open(done_path) as f:
            done = f.read()
        assert "Check mail" in done

    def test_undo_via_existing_endpoint(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Check mail +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        client.post("/todo/complete", json={"line_no": 1})
        resp = client.post("/todo/undo", json={"line_no": 1})
        data = resp.get_json()
        assert data["ok"] is True
        with open(todo_path) as f:
            restored = f.read()
        assert "Check mail" in restored


class TestRoutinesRecurrence:
    def test_rec1d_creates_next_day(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Check mail +routine @morning rec:1d due:{TODAY_S}",
        ])
        client = app.test_client()
        client.post("/todo/complete", json={"line_no": 1})
        with open(todo_path) as f:
            new_todo = f.read()
        assert "Check mail" in new_todo
        assert TOMORROW in new_todo


class TestRoutinesTimeView:
    def test_now_time_passed_to_template(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert "_nowTime" in html

    def test_due_time_shown_in_row(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Check mail +routine @morning due:{TODAY_S} due_time:09:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "6:00 AM" in html
        assert "9:00 AM" in html
        assert "routine-time" in html
        assert 'data-time="06:00"' in html
        assert 'data-time="09:00"' in html

    def test_no_due_time_no_time_badge(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Unsorted +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert '<span class="routine-time"' not in html

    def test_time_first_sort_order(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Late task +routine @morning due:{TODAY_S} due_time:14:00",
            f"(B) {TODAY_S} Early task +routine @morning due:{TODAY_S} due_time:06:00",
            f"(C) {TODAY_S} Mid task +routine @morning due:{TODAY_S} due_time:09:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        early_pos = html.index("Early task")
        mid_pos = html.index("Mid task")
        late_pos = html.index("Late task")
        assert early_pos < mid_pos < late_pos

    def test_no_time_todos_after_timed(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Timed task +routine @morning due:{TODAY_S} due_time:09:00",
            f"(B) {TODAY_S} Untimed task +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        timed_pos = html.index("Timed task")
        untimed_pos = html.index("Untimed task")
        assert timed_pos < untimed_pos

    def test_data_time_attribute_on_rows(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'data-time="06:00"' in html

    def test_now_line_js_present(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "_insertNowLines" in html
        assert "routine-now" in html


class TestRoutinesNowMarker:
    def test_period_of_time(self):
        assert ptos_web._period_of_time("08:15") == "morning"
        assert ptos_web._period_of_time("12:00") == "afternoon"
        assert ptos_web._period_of_time("18:30") == "evening"
        assert ptos_web._period_of_time("22:00") == "night"
        assert ptos_web._period_of_time("") == "morning"

    def _setup(self, tmp_path, monkeypatch, lines, now="10:30"):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_web, "_now_time_str", lambda: now)
        _write_todo(todo_path, lines)
        return app.test_client().get("/routines").get_data(as_text=True)

    def test_one_now_line_in_matching_card(self, tmp_path, monkeypatch):
        html = self._setup(tmp_path, monkeypatch, [
            f"(A) {TODAY_S} Morning thing +routine @morning due:{TODAY_S} due_time:11:00",
            f"(A) {TODAY_S} Afternoon thing +routine @afternoon due:{TODAY_S} due_time:13:00",
            f"(A) {TODAY_S} Evening thing +routine @evening due:{TODAY_S} due_time:19:00",
        ])
        assert html.count('class="routine-now"') == 1
        now_pos = html.index('class="routine-now"')
        morning_pos = html.index('routine-title">morning')
        afternoon_pos = html.index('routine-title">afternoon')
        assert morning_pos < now_pos < afternoon_pos

    def test_now_line_sits_after_past_items(self, tmp_path, monkeypatch):
        html = self._setup(tmp_path, monkeypatch, [
            f"(A) {TODAY_S} Early thing +routine @morning due:{TODAY_S} due_time:08:00",
            f"(A) {TODAY_S} Later thing +routine @morning due:{TODAY_S} due_time:11:00",
        ])
        assert html.count('class="routine-now"') == 1
        early = html.index("Early thing")
        now_pos = html.index('class="routine-now"')
        later = html.index("Later thing")
        assert early < now_pos < later

    def test_no_now_line_when_matching_context_has_no_card(self, tmp_path, monkeypatch):
        html = self._setup(tmp_path, monkeypatch, [
            f"(A) {TODAY_S} Morning thing +routine @morning due:{TODAY_S} due_time:08:00",
        ], now="14:30")
        assert 'class="routine-now"' not in html


class TestRoutinesDayView:
    def test_view_toggle_in_html(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'id="view-cards"' in html
        assert 'id="view-day"' in html

    def test_view_toggle_buttons(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'id="rv-cards"' in html
        assert 'id="rv-day"' in html
        assert "Cards" in html and "Day" in html

    def test_timed_blocks_in_timeline(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Check mail +routine @morning due:{TODAY_S} due_time:09:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "rv-block" in html
        assert 'data-time="06:00"' in html
        assert 'data-time="09:00"' in html

    def test_ampm_times_rendered(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Morning task +routine @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Afternoon task +routine @morning due:{TODAY_S} due_time:14:00",
            f"(C) {TODAY_S} Midnight task +routine @morning due:{TODAY_S} due_time:00:05",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "6:00 AM" in html
        assert "2:00 PM" in html
        assert "12:05 AM" in html
        assert "fmtAmpm" in html

    def test_ampm_day_view_block_times(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Evening task +routine @morning due:{TODAY_S} due_time:20:15",
            f"(B) {TODAY_S} Noon task +routine @morning due:{TODAY_S} due_time:12:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'data-time="20:15"' in html
        assert 'data-time="12:00"' in html
        assert "8:15 PM" in html
        assert "12:00 PM" in html

    def test_untimed_in_anytime_section(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Timed task +routine @morning due:{TODAY_S} due_time:09:00",
            f"(B) {TODAY_S} Untimed task +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "rv-anytime" in html
        assert "Untimed task" in html

    def test_project_color_classes(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine +gym @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Tidy up +routine +gym @evening due:{TODAY_S} due_time:20:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "ctx-blue" in html or "ctx-orange" in html or "ctx-green" in html

    def test_same_project_same_color(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine +gym @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Evening gym +routine +gym @night due:{TODAY_S} due_time:20:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        import re
        block_classes = re.findall(r'class="rv-block ([^"]+)"', html)
        assert block_classes
        colors = [c.split()[0] for c in block_classes]
        assert colors[0] == colors[1] != "ctx-other"

    def test_different_projects_different_colors(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Morning gym +routine +gym @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Morning meal +routine +meal @morning due:{TODAY_S} due_time:08:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        import re
        block_classes = re.findall(r'class="rv-block ([^"]+)"', html)
        assert block_classes
        colors = [c.split()[0] for c in block_classes]
        assert colors[0] != colors[1]

    def test_no_extra_project_is_ctx_other(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'class="rv-block ctx-other' in html

    def test_day_view_legend(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Morning gym +routine +gym @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Morning meal +routine +meal @morning due:{TODAY_S} due_time:08:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'class="rv-legend"' in html
        assert "gym" in html
        assert "meal" in html
        assert "other" in html

    def test_block_heights_nonzero(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Early +routine @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Late +routine @morning due:{TODAY_S} due_time:09:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        import re
        heights = re.findall(r'height:(\d+)px', html)
        assert any(int(h) > 0 for h in heights)

    def test_close_gap_blocks_do_not_overlap(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} First +routine @morning due:{TODAY_S} due_time:09:00",
            f"(B) {TODAY_S} Second +routine @morning due:{TODAY_S} due_time:09:15",
            f"(C) {TODAY_S} Third +routine @morning due:{TODAY_S} due_time:09:30",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        import re
        blocks = re.findall(r'class="rv-block [^"]*"\s*style="top:(\d+)px; height:(\d+)px"', html)
        assert len(blocks) == 3
        for i in range(1, len(blocks)):
            prev_top, prev_h = int(blocks[i - 1][0]), int(blocks[i - 1][1])
            top = int(blocks[i][0])
            assert top >= prev_top + prev_h

    def test_close_gap_blocks_min_height(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} First +routine @morning due:{TODAY_S} due_time:09:00",
            f"(B) {TODAY_S} Second +routine @morning due:{TODAY_S} due_time:09:04",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        import re
        blocks = re.findall(r'class="rv-block [^"]*"\s*style="top:(\d+)px; height:(\d+)px"', html)
        assert len(blocks) == 2
        h0, h1 = int(blocks[0][1]), int(blocks[1][1])
        assert h0 >= 30 and h1 >= 30

    def test_now_line_in_day_view(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_web, "_now_time_str", lambda: "06:30")
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Task +routine @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'id="rv-now"' in html
        assert "rv-now-label" in html

    def test_past_blocks_marked(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Task +routine @morning due:{TODAY_S} due_time:00:01",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "past" in html

    def test_hour_labels_present(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Task +routine @morning due:{TODAY_S} due_time:09:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "rv-hour-label" in html
        assert "9:00" in html

    def test_empty_day_view_message(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Untimed +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "No timed routines to show in day view" in html

    def test_total_height_computed(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Task +routine @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "rv-blocks" in html
        import re
        heights = re.findall(r'height:(\d+)px', html)
        assert any(int(h) >= 60 for h in heights)

    def test_timeline_trimmed_to_routine_span(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Early +routine @morning due:{TODAY_S} due_time:06:45",
            f"(B) {TODAY_S} Late +routine @evening due:{TODAY_S} due_time:20:15",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert ">6:00 AM</span>" in html
        assert ">9:00 PM</span>" in html
        assert ">12:00 AM</span>" not in html
        assert ">11:00 PM</span>" not in html

    def test_now_line_hidden_out_of_range(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_web, "_now_time_str", lambda: "14:00")
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Early +routine @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'id="rv-now"' not in html

    def test_single_line_is_past_without_line_through(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Early +routine @morning due:{TODAY_S} due_time:00:01",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "past" in html
        assert ".routine-item.past .routine-desc { text-decoration:line-through; }" not in html
        assert ".rv-block.past .rv-block-desc { text-decoration:line-through; }" not in html

    def test_delete_button_on_rows(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Timed +routine @morning due:{TODAY_S} due_time:09:00",
            f"(B) {TODAY_S} Untimed +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "routine-del" in html
        assert "deleteTodo(" in html

    def test_modal_delete_button_present_on_routines(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Task +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'id="todo-modal-delete"' in html

    def test_modal_actions_present_on_todo_page(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Task +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/todo")
        html = resp.get_data(as_text=True)
        assert 'id="todo-modal-complete"' in html
        assert 'id="todo-modal-delete"' in html

    def test_card_rows_colored_by_project(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine +gym @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Evening gym +routine +gym @night due:{TODAY_S} due_time:20:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        import re
        row_classes = re.findall(r'class="routine-item (ctx-\w+)"', html)
        assert row_classes
        assert row_classes[0] == row_classes[1] != "ctx-other"

    def test_card_rows_different_projects_different_colors(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Morning gym +routine +gym @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Morning meal +routine +meal @morning due:{TODAY_S} due_time:08:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        import re
        row_classes = re.findall(r'class="routine-item (ctx-\w+)"', html)
        assert row_classes
        assert row_classes[0] != row_classes[1]

    def test_anytime_rows_colored(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Untimed gym +routine +gym @morning due:{TODAY_S}",
            f"(B) {TODAY_S} Plain untimed +routine @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'class="routine-item ctx-blue' in html or 'class="routine-item ctx-orange' in html
        assert 'class="routine-item ctx-other' in html

    def test_done_rows_stay_in_card(self, tmp_path, monkeypatch):
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(done_path, [
            f"x {TODAY_S} Completed idle +routine @morning",
        ])
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine +gym @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "routine-done" not in html
        assert 'class="routine-item ctx-other completed"' in html
        assert 'class="todo-check checked"' in html
        assert "Completed idle" in html

    def test_done_rows_keep_project_color(self, tmp_path, monkeypatch):
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(done_path, [
            f"x {TODAY_S} Completed gym +routine +gym @morning",
        ])
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine +gym @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'class="routine-item ctx-blue completed"' in html or 'class="routine-item ctx-orange completed"' in html

    def test_old_done_routines_not_shown(self, tmp_path, monkeypatch):
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(done_path, [
            f"x {YESTERDAY} Old gym +routine +gym @morning",
        ])
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine +gym @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "Old gym" not in html

    def test_badge_counts_open_only(self, tmp_path, monkeypatch):
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(done_path, [
            f"x {TODAY_S} Completed gym +routine +gym @morning",
        ])
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine +gym @morning due:{TODAY_S} due_time:06:00",
            f"(B) {TODAY_S} Stretch +routine +gym @morning due:{TODAY_S} due_time:07:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'class="routine-badge">2</span>' in html

    def test_done_routine_renders_in_day_view(self, tmp_path, monkeypatch):
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(done_path, [
            f"x {TODAY_S} Completed gym +routine +gym @morning due:{TODAY_S} due_time:09:00",
        ])
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine +gym @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'class="rv-block ctx-blue done' in html
        assert "Completed gym" in html

    def test_done_routine_in_anytime(self, tmp_path, monkeypatch):
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(done_path, [
            f"x {TODAY_S} Completed idle +routine @morning",
        ])
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Wake up +routine @morning due:{TODAY_S} due_time:06:00",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "Completed idle" in html
        assert 'class="todo-check checked"' in html

    def test_legend_visible_in_cards_view(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(A) {TODAY_S} Untimed gym +routine +gym @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert 'class="rv-legend"' in html
        assert "gym" in html

    def test_legend_hidden_when_no_routines(self, tmp_path, monkeypatch):
        todo_path = tmp_path / "todo" / "todo.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        _write_todo(todo_path, [
            f"(B) {TODAY_S} Non-routine todo @morning due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/routines")
        html = resp.get_data(as_text=True)
        assert "No routine todos found." in html
        assert 'class="rv-legend"' not in html


class TestRoutinesCardCheckboxVisibility:
    def test_todo_check_uses_visible_tokens_and_tap_area(self):
        components = _repo_text("web_static/css/components.css")
        assert "border:2px solid var(--sub); background:var(--bg)" in components
        assert ".todo-check::before" in components
        assert "inset:-11px" in components
        base = _repo_text("web_static/css/base.css")
        assert ".todo-row .todo-check" not in base

    def test_routine_fades_text_not_the_checkbox(self):
        html = _repo_text("web_templates/routines.html")
        assert ".routine-item.past { opacity" not in html
        assert ".routine-item.completed { opacity" not in html
        assert ".routine-item.past .routine-desc" in html
        assert ".routine-item.completed .routine-desc" in html
        assert ".rv-block-check" in html


class TestTodoPageHideRoutines:
    def _setup(self, tmp_path, monkeypatch, lines):
        todo_path = tmp_path / "todo" / "todo.txt"
        done_path = tmp_path / "todo" / "done.txt"
        monkeypatch.setattr(ptos, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos_todo, "TODO_PATH", str(todo_path))
        monkeypatch.setattr(ptos, "DONE_PATH", str(done_path))
        monkeypatch.setattr(ptos_todo, "DONE_PATH", str(done_path))
        _write_todo(todo_path, lines)
        _write_todo(done_path, [])

    def _enable_config_default(self, monkeypatch):
        cfg_path = ptos.CONFIG_PATH
        with open(cfg_path, encoding="utf-8") as f:
            content = f.read()
        with open(cfg_path, "w", encoding="utf-8") as f:
            f.write(content.replace(
                "hide_routines = false", "hide_routines = true", 1))

    def test_chip_present_when_not_hiding(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch, [
            f"(A) {TODAY_S} Water plants +routine @morning due:{TODAY_S}",
            f"(B) {TODAY_S} Call client +Work @phone due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/todo")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert _page_state(html)["todo"]["hide_routines"] is False
        data = json.dumps(_page_data(html))
        assert "Water plants" in data
        assert "Call client" in data
        assert "todo_toolbar.js" in html
        assert "Hide routines" in _repo_text("web_static/js/todo_toolbar.js")

    def test_param_negative_hides_routines(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch, [
            f"(A) {TODAY_S} Water plants +routine @morning due:{TODAY_S}",
            f"(B) {TODAY_S} Call client +Work @phone due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/todo?project=-routine")
        html = resp.get_data(as_text=True)
        state = _page_state(html)["todo"]
        assert state["hide_routines"] is True
        assert state["filters"]["project"] == "-routine"
        data = json.dumps(_page_data(html))
        assert "Water plants" not in data
        assert "Call client" in data
        toolbar = _repo_text("web_static/js/todo_toolbar.js")

    def test_config_default_hides(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch, [
            f"(A) {TODAY_S} Water plants +routine @morning due:{TODAY_S}",
            f"(B) {TODAY_S} Call client +Work @phone due:{TODAY_S}",
        ])
        self._enable_config_default(monkeypatch)
        client = app.test_client()
        resp = client.get("/todo")
        html = resp.get_data(as_text=True)
        assert _page_state(html)["todo"]["hide_routines"] is True
        data = json.dumps(_page_data(html))
        assert "Water plants" not in data
        assert "Call client" in data

    def test_empty_param_overrides_config(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch, [
            f"(A) {TODAY_S} Water plants +routine @morning due:{TODAY_S}",
            f"(B) {TODAY_S} Call client +Work @phone due:{TODAY_S}",
        ])
        self._enable_config_default(monkeypatch)
        client = app.test_client()
        resp = client.get("/todo?project=")
        html = resp.get_data(as_text=True)
        assert _page_state(html)["todo"]["hide_routines"] is False
        data = json.dumps(_page_data(html))
        assert "Water plants" in data
        assert "Call client" in data

    def test_positive_routine_drills_in(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch, [
            f"(A) {TODAY_S} Water plants +routine @morning due:{TODAY_S}",
            f"(B) {TODAY_S} Call client +Work @phone due:{TODAY_S}",
        ])
        client = app.test_client()
        resp = client.get("/todo?project=%2Broutine")
        html = resp.get_data(as_text=True)
        assert "Water plants" in html
        assert "Call client" not in html

class TestRoutinesMobileDayTimeline:
    def test_mobile_day_timeline_uses_readable_cards_view_typography(self):
        html = _repo_text("web_templates/routines.html")
        mobile_css = html.split("@media (max-width:767px)", 1)[1].split("</style>", 1)[0]

        assert ".rv-hour-label { font-size:12px; }" in mobile_css
        assert ".rv-block-time { font-size:12px; }" in mobile_css
        assert "font-size:15px;" in mobile_css
        assert ".rv-block-meta .routine-rec," in mobile_css
        assert ".rv-block-meta .routine-due { font-size:12px; }" in mobile_css

    def test_mobile_day_typography_does_not_change_cards_or_desktop(self):
        html = _repo_text("web_templates/routines.html")
        mobile_css = html.split("@media (max-width:767px)", 1)[1].split("</style>", 1)[0]

        assert "#view-cards .rc-desc {" in mobile_css
        desktop_css = html.split("@media (max-width:767px)", 1)[0]
        assert ".rv-block-desc {\n    font-size:15px;" in desktop_css

    def test_mobile_day_view_keeps_hour_axis_and_absolute_time_blocks(self):
        html = _repo_text("web_templates/routines.html")
        mobile_css = html.split("@media (max-width:767px)", 1)[1].split("</style>", 1)[0]

        assert ".rv-timeline { grid-template-columns:64px minmax(0, 1fr); overflow-x:hidden; }" in mobile_css
        assert ".rv-hours { display:block; }" in mobile_css
        assert ".rv-hour-line { display:block; }" in mobile_css
        assert "position:absolute; left:4px; right:4px;" in mobile_css
        assert ".rv-now { position:absolute; margin:0; }" in mobile_css

    def test_mobile_day_view_does_not_turn_timeline_into_stacked_cards(self):
        html = _repo_text("web_templates/routines.html")
        mobile_css = html.split("@media (max-width:767px)", 1)[1].split("</style>", 1)[0]

        assert ".rv-hours { display:none; }" not in mobile_css
        assert "position:static; left:auto; right:auto; top:auto !important;" not in mobile_css
        assert "display:flex; flex-direction:column; gap:10px;" not in mobile_css
