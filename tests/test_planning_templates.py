"""Daily and Weekly planning templates: starter content, journal wiring,
and creating a Weekly Review page from the Pages modal."""
import datetime as dt
import os
import re
import tomllib

import pytest

import ptos
import ptos_service as svc

_STARTERS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "starters")


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _widget_bodies(text):
    return re.findall(r"```ptos\n(.*?)\n```", text, re.S)


class TestDailyTemplate:
    def test_starter_has_the_new_sections(self):
        text = _read(os.path.join(_STARTERS, "starter_journal.md"))
        assert text.startswith("# Daily — {{date}}\n")
        for heading in ("## Intention", "## My 3 priorities", "## Remember",
                        "## Evening reflection (optional)"):
            assert heading in text
        assert not text.startswith("---")
        assert "ARRIVE" not in text

    def test_builtin_stub_matches_the_starter(self):
        assert ptos._load_starter("journal") == _read(
            os.path.join(_STARTERS, "starter_journal.md"))

    def test_journal_template_substitutes_the_date(self):
        os.makedirs(ptos.TEMPLATE_DIR, exist_ok=True)
        with open(os.path.join(ptos.TEMPLATE_DIR, "daily.md"),
                  "w", encoding="utf-8") as f:
            f.write(ptos._load_starter("journal"))
        content = ptos.get_journal_template_content("2026-07-21")
        assert "# Daily — 2026-07-21" in content
        assert "{{date}}" not in content

    def test_existing_journal_entry_is_never_rewritten(self):
        path = ptos.journal_path("2026-07-21")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("my own entry\n")
        assert ptos.get_journal_path("2026-07-21") == path
        assert _read(path) == "my own entry\n"

    def test_priorities_and_remember_are_todo_widgets(self):
        text = _read(os.path.join(_STARTERS, "starter_journal.md"))
        bodies = [tomllib.loads(b) for b in _widget_bodies(text)]
        assert len(bodies) == 2
        priorities, remember = bodies
        assert priorities["view"] == "todo"
        assert priorities["due"] == "today"
        assert priorities["add"] is True
        assert remember["view"] == "todo"
        assert remember["project"] == "remember"
        assert remember["add"] is True
        assert remember["title"] == "Remember"

    def test_both_daily_widgets_resolve(self):
        text = _read(os.path.join(_STARTERS, "starter_journal.md"))
        bodies = [tomllib.loads(b) for b in _widget_bodies(text)]
        priorities = svc.resolve_embed(bodies[0])
        remember = svc.resolve_embed(bodies[1])
        assert priorities["kind"] == "todo"
        assert priorities["add"] is True
        assert priorities["filters"]["due"] == "today"
        assert remember["kind"] == "todo"
        assert remember["add"] is True
        assert remember["filters"]["project"] == "remember"
        assert remember["title"] == "Remember"


class TestWeeklyTemplate:
    def test_starter_has_the_review_sections(self):
        text = _read(os.path.join(_STARTERS, "starter_weekly_review.md"))
        assert text.startswith("# Weekly Review — {{week}}\n")
        for heading in ("## 1. Life check", "## 2. This week's focus",
                        "## 3. Important actions", "## 4. Carry forward",
                        "## 5. Let go", "## My guiding thought for this week"):
            assert heading in text

    def test_builtin_stub_matches_the_starter(self):
        assert ptos._load_starter("weekly_review") == _read(
            os.path.join(_STARTERS, "starter_weekly_review.md"))

    def test_note_template_substitutes_the_week(self):
        os.makedirs(ptos.TEMPLATE_DIR, exist_ok=True)
        with open(os.path.join(ptos.TEMPLATE_DIR, "weekly_review.md"),
                  "w", encoding="utf-8") as f:
            f.write(ptos._load_starter("weekly_review"))
        content = ptos.get_note_template(
            "weekly_review", {"week": "2026-W50", "date": "2026-12-07"})
        assert "# Weekly Review — 2026-W50" in content
        assert "{{week}}" not in content


class TestWeeklyReviewPage:
    @pytest.fixture
    def client(self):
        import ptos_web
        return ptos_web.app.test_client()

    @pytest.fixture
    def week(self, monkeypatch):
        monkeypatch.setattr(ptos, "today", lambda: dt.date(2026, 12, 7))
        return "2026-W50"

    def test_page_offers_weekly_review(self, client, week):
        html = client.get("/notes").get_data(as_text=True)
        assert '<option value="weekly_review">Weekly Review</option>' in html
        assert week in html

    def test_page_templates_fall_back_to_the_starter(self, week):
        import ptos_web
        templates = ptos_web._notes_page_templates()
        assert templates["current_week"] == week
        assert templates["weekly_review"].startswith(
            "# Weekly Review — 2026-W50\n")

    def test_custom_template_wins_over_the_starter(self, week):
        import ptos_web
        os.makedirs(ptos.TEMPLATE_DIR, exist_ok=True)
        with open(os.path.join(ptos.TEMPLATE_DIR, "weekly_review.md"),
                  "w", encoding="utf-8") as f:
            f.write("# My Week {{week}}\n")
        templates = ptos_web._notes_page_templates()
        assert templates["weekly_review"] == "# My Week 2026-W50\n"

    def test_posting_creates_a_normal_page(self, client, week):
        content = "# Weekly Review — 2026-W50\n\n## 1. Life check\n"
        resp = client.post("/notes/new-file", json={
            "path": "Reviews", "name": week, "content": content})
        assert resp.get_json()["ok"] is True
        full = os.path.join(ptos.NOTES_DIR, "Reviews", f"{week}.md")
        assert _read(full) == content

    def test_created_page_saves_through_the_editor(self, client, week):
        client.post("/notes/new-file", json={
            "path": "Reviews", "name": week, "content": "# Weekly Review\n"})
        rel = f"Reviews/{week}.md"
        resp = client.post("/notes/save", json={
            "path": rel, "content": "# Weekly Review\n\nedited\n"})
        assert resp.get_json()["ok"] is True
        assert _read(os.path.join(ptos.NOTES_DIR, "Reviews", f"{week}.md")) == \
            "# Weekly Review\n\nedited\n"

    def test_page_is_browsable(self, client, week):
        client.post("/notes/new-file", json={
            "path": "Reviews", "name": week, "content": "# Weekly Review\n"})
        html = client.get("/notes/browse/Reviews").get_data(as_text=True)
        assert week in html
