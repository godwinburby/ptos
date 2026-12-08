"""Daily and Weekly planning templates: starter content, journal wiring,
and creating a Weekly Review page from the Pages modal."""
import datetime as dt
import os

import pytest

import ptos

_STARTERS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "starters")


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class TestDailyTemplate:
    def test_starter_has_the_new_sections(self):
        text = _read(os.path.join(_STARTERS, "starter_journal.md"))
        assert text.startswith("# Daily — {{date}}\n")
        for heading in ("## Intention", "## My 3 priorities", "## Remember",
                        "## Project progress *(optional)*",
                        "## Evening reflection *(optional)*"):
            assert heading in text
        assert not text.startswith("---")
        assert "ARRIVE" not in text

    def test_builtin_stub_matches_the_starter(self):
        assert ptos._load_starter("journal") == _read(
            os.path.join(_STARTERS, "starter_journal.md"))

    def test_journal_template_substitutes_the_date(self):
        os.makedirs(ptos.TEMPLATE_DIR, exist_ok=True)
        with open(os.path.join(ptos.TEMPLATE_DIR, "journal.md"),
                  "w", encoding="utf-8") as f:
            f.write(ptos._load_starter("journal"))
        content = ptos.get_journal_template_content("2026-07-21")
        assert "# Daily — 2026-07-21" in content
        assert "{{date}}" not in content

    def test_legacy_daily_template_is_not_read(self):
        os.makedirs(ptos.TEMPLATE_DIR, exist_ok=True)
        with open(os.path.join(ptos.TEMPLATE_DIR, "daily.md"),
                  "w", encoding="utf-8") as f:
            f.write("# Legacy — {{date}}\n")
        content = ptos.get_journal_template_content("2026-07-21")
        assert content.startswith("# Daily — 2026-07-21\n")
        assert "Legacy" not in content

    def test_existing_journal_entry_is_never_rewritten(self):
        path = ptos.journal_path("2026-07-21")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("my own entry\n")
        assert ptos.get_journal_path("2026-07-21") == path
        assert _read(path) == "my own entry\n"

    def test_priorities_are_static_checkboxes(self):
        text = _read(os.path.join(_STARTERS, "starter_journal.md"))
        section = text.split("## My 3 priorities\n", 1)[1].split("\n## ", 1)[0]
        assert [ln for ln in section.splitlines() if ln.strip()] == [
            "- [ ]", "- [ ]", "- [ ]"]

    def test_remember_is_a_static_checklist(self):
        text = _read(os.path.join(_STARTERS, "starter_journal.md"))
        section = text.split("## Remember\n", 1)[1].split("\n## ", 1)[0]
        assert [ln for ln in section.splitlines() if ln.strip()] == ["- [ ]"]

    def test_daily_template_has_no_live_widgets(self):
        text = _read(os.path.join(_STARTERS, "starter_journal.md"))
        assert "```ptos" not in text


class TestWeeklyTemplate:
    def test_starter_has_the_review_sections(self):
        text = _read(os.path.join(_STARTERS, "starter_weekly_review.md"))
        assert text.startswith("# Weekly Review — {{week}}\n")
        for heading in ("## 1. LIFE CHECK", "## 2. PROJECT CHECK",
                        "## 3. THIS WEEK'S FOCUS", "## 4. IMPORTANT ACTIONS",
                        "## 5. CARRY FORWARD", "## 6. LET GO",
                        "## Guiding thought"):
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


class TestReviewTemplates:
    @pytest.fixture
    def day(self, monkeypatch):
        monkeypatch.setattr(ptos, "today", lambda: dt.date(2026, 12, 8))
        return dt.date(2026, 12, 8)

    def test_starters_have_the_review_sections(self):
        for name, header in (
            ("starter_monthly_review.md", "# Monthly Review — {{month}}\n"),
            ("starter_quarterly_review.md", "# Quarterly Review — {{quarter}}\n"),
            ("starter_yearly_review.md", "# Yearly Review — {{year}}\n"),
        ):
            assert _read(os.path.join(_STARTERS, name)).startswith(header)

    def test_builtin_stubs_match_the_starters(self):
        for name in ("journal", "weekly_review", "monthly_review",
                     "quarterly_review", "yearly_review"):
            assert ptos._load_starter(name) == _read(
                os.path.join(_STARTERS, f"starter_{name}.md"))

    def test_resolves_every_kind_with_period_names(self, day):
        import ptos_service as svc
        templates = svc.get_review_templates()
        kinds = templates["kinds"]
        assert set(kinds) == {"weekly", "monthly", "quarterly", "yearly"}
        assert kinds["weekly"]["default_name"] == "2026-W50"
        assert kinds["monthly"]["default_name"] == "2026-12"
        assert kinds["quarterly"]["default_name"] == "2026-Q4"
        assert kinds["yearly"]["default_name"] == "2026"
        assert templates["current_month"] == "2026-12"
        assert kinds["monthly"]["content"].startswith(
            "# Monthly Review — 2026-12\n")
        assert "{{month}}" not in kinds["monthly"]["content"]
        assert kinds["quarterly"]["content"].startswith(
            "# Quarterly Review — 2026-Q4\n")
        assert kinds["yearly"]["content"].startswith("# Yearly Review — 2026\n")

    def test_custom_template_wins_per_kind(self, day):
        import ptos_service as svc
        os.makedirs(ptos.TEMPLATE_DIR, exist_ok=True)
        with open(os.path.join(ptos.TEMPLATE_DIR, "monthly_review.md"),
                  "w", encoding="utf-8") as f:
            f.write("# My Month {{month}}\n")
        kinds = svc.get_review_templates()["kinds"]
        assert kinds["monthly"]["content"] == "# My Month 2026-12\n"
        assert kinds["quarterly"]["content"].startswith("# Quarterly Review — 2026-Q4\n")

    def test_missing_template_does_not_borrow_note_md(self, day):
        import ptos_service as svc
        os.makedirs(ptos.TEMPLATE_DIR, exist_ok=True)
        with open(os.path.join(ptos.TEMPLATE_DIR, "note.md"),
                  "w", encoding="utf-8") as f:
            f.write("# Generic note\n")
        kinds = svc.get_review_templates()["kinds"]
        assert kinds["yearly"]["content"].startswith("# Yearly Review — 2026\n")


class TestWeeklyReviewPage:
    @pytest.fixture
    def client(self):
        import ptos_web
        return ptos_web.app.test_client()

    @pytest.fixture
    def week(self, monkeypatch):
        monkeypatch.setattr(ptos, "today", lambda: dt.date(2026, 12, 7))
        return "2026-W50"

    def test_page_offers_every_review(self, client, week):
        html = client.get("/notes").get_data(as_text=True)
        for kind, label in (("weekly_review", "Weekly Review"),
                            ("monthly_review", "Monthly Review"),
                            ("quarterly_review", "Quarterly Review"),
                            ("yearly_review", "Yearly Review")):
            assert f'<option value="{kind}">{label}</option>' in html
        assert week in html

    def test_page_templates_fall_back_to_the_starter(self, week):
        import ptos_web
        templates = ptos_web._notes_page_templates()
        assert templates["current_week"] == week
        assert templates["current_month"] == "2026-12"
        assert templates["current_quarter"] == "2026-Q4"
        assert templates["current_year"] == "2026"
        assert templates["weekly_review"].startswith(
            "# Weekly Review — 2026-W50\n")
        assert templates["monthly_review"].startswith(
            "# Monthly Review — 2026-12\n")
        assert templates["reviews"]["yearly"]["default_name"] == "2026"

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
