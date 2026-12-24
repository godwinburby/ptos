import os
import calendar as _cal
import datetime as dt
import tomli_w
import ptos
import ptos_service as svc
import pytest


def _write_records(year, lines):
    os.makedirs(ptos.RECORDS_DIR, exist_ok=True)
    with open(os.path.join(ptos.RECORDS_DIR, f"{year}.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _add_calendar(name, filters, time_window="this-month", display_fields=None):
    queries = ptos.get_queries()
    entry = {"filters": filters, "time_window": time_window}
    if display_fields is not None:
        entry["display_fields"] = display_fields
    queries[f"calendar.{name}"] = entry
    with ptos.AtomicWrite(ptos.QUERIES_PATH, "queries") as w:
        tomli_w.dump(queries, w.stream)
    ptos._invalidate_all()


def _clear_calendars():
    queries = {k: v for k, v in ptos.get_queries().items()
               if not k.startswith("calendar.")}
    with ptos.AtomicWrite(ptos.QUERIES_PATH, "queries") as w:
        tomli_w.dump(queries, w.stream)
    ptos._invalidate_all()


def _clean_cache():
    ptos._CACHE.clear()


class TestCalendarGrid:
    def test_records_land_in_correct_day_cell(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, [
            "2026-03-05 type=expense amount=100",
            "2026-03-21 type=expense amount=200",
        ])
        data = svc.get_calendar_data("exp", 2026, 3)
        cells = [c for w in data["weeks"] for c in w if c]
        by_day = {c["day"]: c for c in cells}
        assert by_day[5]["count"] == 1
        assert by_day[21]["count"] == 1
        assert by_day[5]["records"][0]["type"] == "expense"
        assert by_day[5]["records"][0]["fields"] == ["100"]
        assert by_day[21]["records"][0]["note"] == ""

    def test_record_shows_type_and_next_two_values(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, [
            '2026-03-05 type=expense amount=100 category=food merchant="Big Bazaar" extra=9 tag=__demo__ note="hello world"',
            "2026-03-06 type=expense",
        ])
        data = svc.get_calendar_data("exp", 2026, 3)
        cells = [c for w in data["weeks"] for c in w if c]
        by_day = {c["day"]: c for c in cells}
        rec = by_day[5]["records"][0]
        assert rec["type"] == "expense"
        assert rec["fields"] == ["100", "food"]
        assert rec["note"] == "hello world"
        bare = by_day[6]["records"][0]
        assert bare["type"] == "expense"
        assert bare["fields"] == []

    def test_outside_month_record_excluded(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, [
            "2026-03-05 type=expense amount=100",
            "2026-04-05 type=expense amount=999",
        ])
        data = svc.get_calendar_data("exp", 2026, 3)
        cells = [c for w in data["weeks"] for c in w if c]
        by_day = {c["day"]: c for c in cells}
        assert by_day[5]["count"] == 1
        assert data["total_records"] == 1

    def test_leading_and_trailing_blanks(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, ["2026-03-05 type=expense"])
        data = svc.get_calendar_data("exp", 2026, 3)
        first_weekday, days_in_month = _cal.monthrange(2026, 3)
        flattened = [c for w in data["weeks"] for c in w]
        assert len(flattened) % 7 == 0
        day_cells = [c for c in flattened if c]
        assert day_cells[0]["day"] == 1
        assert len(day_cells) == days_in_month
        none_count = sum(1 for c in flattened if c is None)
        assert none_count == first_weekday + (7 - (first_weekday + days_in_month) % 7) % 7

    def test_day_one_in_correct_weekday_column(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, ["2026-03-01 type=expense"])
        data = svc.get_calendar_data("exp", 2026, 3)
        first_weekday = _cal.monthrange(2026, 3)[0]
        assert data["weeks"][0][:first_weekday] == [None] * first_weekday
        assert data["weeks"][0][first_weekday]["day"] == 1

    def test_empty_month_still_multiple_of_seven(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, [])
        data = svc.get_calendar_data("exp", 2026, 2)
        flattened = [c for w in data["weeks"] for c in w]
        assert len(flattened) % 7 == 0
        assert data["total_records"] == 0


class TestCalendarDisplayFields:
    def test_display_fields_order_honoured(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"], display_fields=["category", "amount"])
        _write_records(2026, [
            "2026-03-05 type=expense amount=100 category=food merchant=bigbazaar",
        ])
        data = svc.get_calendar_data("exp", 2026, 3)
        cells = [c for w in data["weeks"] for c in w if c]
        rec = {c["day"]: c for c in cells}[5]["records"][0]
        assert rec["fields"] == ["food", "100"]

    def test_display_fields_skips_missing_and_empty(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"],
                      display_fields=["amount", "missing", "category"])
        _write_records(2026, [
            "2026-03-05 type=expense amount=100 category=food",
            "2026-03-06 type=expense amount=50",
        ])
        data = svc.get_calendar_data("exp", 2026, 3)
        cells = [c for w in data["weeks"] for c in w if c]
        by_day = {c["day"]: c for c in cells}
        assert by_day[5]["records"][0]["fields"] == ["100", "food"]
        assert by_day[6]["records"][0]["fields"] == ["50"]

    def test_display_fields_note_allowed(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"], display_fields=["amount", "note"])
        _write_records(2026, [
            '2026-03-05 type=expense amount=100 note="hello world"',
        ])
        data = svc.get_calendar_data("exp", 2026, 3)
        cells = [c for w in data["weeks"] for c in w if c]
        rec = {c["day"]: c for c in cells}[5]["records"][0]
        assert rec["fields"] == ["100", "hello world"]

    def test_absent_display_fields_falls_back_to_first_two(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, [
            "2026-03-05 type=expense amount=100 category=food merchant=bigbazaar",
        ])
        data = svc.get_calendar_data("exp", 2026, 3)
        cells = [c for w in data["weeks"] for c in w if c]
        rec = {c["day"]: c for c in cells}[5]["records"][0]
        assert rec["fields"] == ["100", "food"]

    def test_all_view_ignores_display_fields(self):
        _clean_cache()
        _write_records(2026, [
            "2026-03-05 type=expense amount=100 category=food",
        ])
        data = svc.get_calendar_data("__all__", 2026, 3)
        cells = [c for w in data["weeks"] for c in w if c]
        rec = {c["day"]: c for c in cells}[5]["records"][0]
        assert rec["fields"] == ["100", "food"]

    def test_config_change_takes_effect_without_invalidation(self):
        _clean_cache()
        queries = ptos.get_queries()
        queries["calendar.exp"] = {"filters": ["type=expense"], "display_fields": ["amount"]}
        with ptos.AtomicWrite(ptos.QUERIES_PATH, "queries") as w:
            tomli_w.dump(queries, w.stream)
        ptos._CACHE.clear()
        _write_records(2026, [
            "2026-03-05 type=expense amount=100 category=food",
        ])
        first = svc.get_calendar_data("exp", 2026, 3)
        cells = [c for w in first["weeks"] for c in w if c]
        assert {c["day"]: c for c in cells}[5]["records"][0]["fields"] == ["100"]
        # Change the config WITHOUT clearing the calendar cache (mirrors a
        # hand-edit / folder-sync delivery: the write path only invalidates the
        # "queries" resource key, not calendar:*).
        queries = ptos.get_queries()
        queries["calendar.exp"] = {"filters": ["type=expense"], "display_fields": ["category"]}
        with ptos.AtomicWrite(ptos.QUERIES_PATH, "queries") as w:
            tomli_w.dump(queries, w.stream)
        second = svc.get_calendar_data("exp", 2026, 3)
        cells = [c for w in second["weeks"] for c in w if c]
        assert {c["day"]: c for c in cells}[5]["records"][0]["fields"] == ["food"]


class TestAllRecordsCalendar:
    def test_all_records_includes_every_type_without_config(self):
        _clean_cache()
        _write_records(2026, [
            "2026-03-05 type=expense amount=100",
            "2026-03-05 type=prescription fit=binaural",
            "2026-03-21 type=habit name=exercise",
        ])
        data = svc.get_calendar_data("__all__", 2026, 3)
        assert data["total_records"] == 3
        cells = [c for w in data["weeks"] for c in w if c]
        by_day = {c["day"]: c for c in cells}
        assert by_day[5]["count"] == 2
        assert by_day[21]["count"] == 1
        assert data["filters"] == []

    def test_all_records_does_not_need_config_entry(self):
        _clean_cache()
        _write_records(2026, ["2026-03-05 type=expense"])
        data = svc.get_calendar_data("__all__", 2026, 3)
        assert data["total_records"] == 1
        assert data["calendar_name"] == "__all__"

    def test_all_records_not_listed_in_names(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        names = svc.get_calendar_names()
        assert "exp" in names
        assert "__all__" not in names

    def test_all_records_defaults_to_current_month(self):
        _clean_cache()
        today = dt.date.today()
        data = svc.get_calendar_data("__all__")
        assert (data["year"], data["month"]) == (today.year, today.month)


class TestCalendarNavigation:
    def test_prev_rolls_december_to_january(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, [])
        data = svc.get_calendar_data("exp", 2026, 1)
        assert data["prev"] == {"year": 2025, "month": 12}

    def test_next_rolls_january_to_december(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, [])
        data = svc.get_calendar_data("exp", 2025, 12)
        assert data["next"] == {"year": 2026, "month": 1}

    def test_prev_next_regular_month(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _write_records(2026, [])
        data = svc.get_calendar_data("exp", 2026, 3)
        assert data["prev"] == {"year": 2026, "month": 2}
        assert data["next"] == {"year": 2026, "month": 4}

    def test_time_window_sets_initial_month(self):
        _clean_cache()
        today = dt.date.today()
        last_month = dt.date(today.year, today.month, 1) - dt.timedelta(days=1)
        _add_calendar("exp", ["type=expense"], time_window="lm")
        _write_records(today.year, [f"{today} type=expense"])
        data = svc.get_calendar_data("exp")
        assert (data["year"], data["month"]) == (last_month.year, last_month.month)


class TestCalendarConfig:
    def test_unconfigured_calendar_raises(self):
        _clean_cache()
        with pytest.raises(svc.PTOSError):
            svc.get_calendar_data("does_not_exist")

    def test_calendar_names_lists_configured(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        _add_calendar("work", ["type=task"])
        names = svc.get_calendar_names()
        assert "exp" in names
        assert "work" in names

    def test_save_queries_full_round_trips(self):
        _clean_cache()
        svc.save_queries_full({}, {}, {},
            raw_calendars={"exp": {"filters": ["type=expense"], "time_window": "last-month"}})
        queries = ptos.get_queries()
        assert queries["calendar.exp"] == {"filters": ["type=expense"], "time_window": "last-month"}

    def test_save_queries_full_round_trips_display_fields(self):
        _clean_cache()
        svc.save_queries_full({}, {}, {},
            raw_calendars={"exp": {"filters": ["type=expense"],
                                   "display_fields": ["name", "amount"]}})
        queries = ptos.get_queries()
        assert queries["calendar.exp"]["display_fields"] == ["name", "amount"]

    def test_save_queries_full_omits_empty_display_fields(self):
        _clean_cache()
        svc.save_queries_full({}, {}, {},
            raw_calendars={"exp": {"filters": ["type=expense"], "display_fields": []}})
        queries = ptos.get_queries()
        assert "display_fields" not in queries["calendar.exp"]

    def test_save_calendar_persists_and_preserves_display_fields(self):
        _clean_cache()
        svc.save_calendar("exp", {"filters": ["type=expense"],
                                  "display_fields": ["amount"]})
        assert ptos.get_queries()["calendar.exp"]["display_fields"] == ["amount"]
        # A later save that omits display_fields must keep the existing value.
        svc.save_calendar("exp", {"filters": ["type=expense"], "time_window": "tm"})
        assert ptos.get_queries()["calendar.exp"]["display_fields"] == ["amount"]

    def test_save_queries_full_rejects_empty_filters(self):
        _clean_cache()
        with pytest.raises(svc.PTOSError):
            svc.save_queries_full({}, {}, {}, raw_calendars={"exp": {"filters": []}})

    def test_save_ignores_leaked_config_keys_in_queries(self):
        _clean_cache()
        svc.save_queries_full(
            {"habit.exercise": {"where": "", "time": "tm"},
             "board.client_sale_journey": {"where": "", "time": "tm"}},
            {},
            {},
            raw_habits={"exercise": {"filters": ["type=habit", "name=exercise"], "weeks": 12}},
            raw_calendars={"prescriptions": {"filters": ["type=prescription"]}},
        )
        queries = ptos.get_queries()
        assert queries["habit.exercise"] == {
            "filters": ["type=habit", "name=exercise"], "weeks": 12}
        assert queries["calendar.prescriptions"] == {"filters": ["type=prescription"]}

    def test_save_leaked_habit_key_no_longer_raises_invalid_name(self):
        _clean_cache()
        svc.save_queries_full(
            {"habit.exercise": {"where": "", "time": "tm"}},
            {},
            {},
            raw_habits={"exercise": {"filters": ["type=habit", "name=exercise"]}},
        )
        queries = ptos.get_queries()
        assert queries["habit.exercise"]["filters"] == ["type=habit", "name=exercise"]


class TestCalendarCaching:
    def test_append_record_invalidates(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        today = dt.date.today()
        _write_records(today.year, [f"{today} type=expense amount=1"])
        data = svc.get_calendar_data("exp", today.year, today.month)
        assert data["total_records"] == 1
        assert any(k.startswith(f"calendar:exp:{today.year}:{today.month}:")
                   for k in ptos._CACHE)
        svc.append_record(f"{today} type=expense amount=2")
        assert not any(k.startswith(f"calendar:exp:{today.year}:{today.month}:")
                       for k in ptos._CACHE)
        data2 = svc.get_calendar_data("exp", today.year, today.month)
        assert data2["total_records"] == 2

    def test_default_call_keys_on_resolved_month_not_none(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        today = dt.date.today()
        _write_records(today.year, [f"{today} type=expense amount=1"])
        svc.get_calendar_data("exp")
        assert any(k.startswith(f"calendar:exp:{today.year}:{today.month}:")
                   for k in ptos._CACHE)
        assert not any(k.startswith("calendar:exp:None") for k in ptos._CACHE)

    def test_second_call_no_rescan(self, monkeypatch):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        today = dt.date.today()
        _write_records(today.year, [f"{today} type=expense amount=1"])
        calls = []
        original = ptos.find_records_with_location
        def counting(*a, **kw):
            calls.append(a)
            return original(*a, **kw)
        monkeypatch.setattr(ptos, "find_records_with_location", counting)
        first = svc.get_calendar_data("exp", today.year, today.month)
        n_after_first = len(calls)
        second = svc.get_calendar_data("exp", today.year, today.month)
        assert len(calls) == n_after_first
        assert first == second


class TestCalendarWeb:
    def test_calendar_page_renders_empty_state(self):
        _clean_cache()
        _clear_calendars()
        from ptos_web import app
        client = app.test_client()
        resp = client.get("/calendar?legacy=1")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "All records" in html
        assert "showing" in html.lower()

    def test_calendar_page_renders_grid(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        today = dt.date.today()
        _write_records(today.year, [f"{today} type=expense amount=100"])
        from ptos_web import app
        client = app.test_client()
        resp = client.get("/calendar?legacy=1")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "exp" in html
        assert "record(s) this month" in html

    def test_calendar_named_route(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        today = dt.date.today()
        _write_records(today.year, [f"{today} type=expense amount=100"])
        from ptos_web import app
        client = app.test_client()
        resp = client.get(f"/calendar/exp?year={today.year}&month={today.month}&legacy=1")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "Open day in Browse" in html

    def test_global_view_shows_all_types_and_named_filters(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        today = dt.date.today()
        _write_records(today.year, [
            f"{today} type=expense amount=100",
            f"{today} type=prescription fit=binaural",
        ])
        from ptos_web import app
        client = app.test_client()
        html_all = client.get("/calendar?legacy=1").get_data(as_text=True)
        assert "prescription · binaural" in html_all
        html_exp = client.get(
            f"/calendar/exp?year={today.year}&month={today.month}&legacy=1").get_data(as_text=True)
        assert "prescription · binaural" not in html_exp

    def test_calendar_page_shell_inlines_selected_month_and_records(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"])
        today = dt.date.today()
        _write_records(today.year, [f"{today} type=expense amount=100"])
        from ptos_web import app
        response = app.test_client().get(
            f"/calendar/exp?year={today.year}&month={today.month}")
        body = response.get_data(as_text=True)
        assert response.status_code == 200
        assert 'data-page-shell' in body
        assert 'data-page-month-shift="-1"' in body
        payload = body.split('<script type="application/json" id="page-data">', 1)[1].split('</script>', 1)[0]
        import json
        data = json.loads(payload)
        assert data["kind"] == "calendar"
        assert data["calendar_name"] == "exp"
        assert data["total_records"] == 1
        assert data["year"] == today.year
        assert data["month"] == today.month

    def test_query_builder_includes_calendars(self):
        _clean_cache()
        _add_calendar("exp", ["type=expense"], time_window="last-month")
        import re
        from ptos_web import app
        client = app.test_client()
        resp = client.get("/query-builder")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        m = re.search(r"var _bkCalendars = (.*?);", html, re.S)
        assert m, "calendars JSON not found in rendered page"
        import json
        cals = json.loads(m.group(1))
        assert "exp" in cals
        assert cals["exp"]["filters"] == ["type=expense"]
        assert cals["exp"]["time_window"] == "last-month"
        assert cals["exp"]["display_fields"] == []



class TestCalendarResponsivePresentation:
    def test_dedicated_calendar_controls_use_compact_page_layout(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        template = (root / "web_templates" / "page_shell.html").read_text(encoding="utf-8")
        styles = (root / "web_static" / "css" / "page_shell.css").read_text(encoding="utf-8")
        assert "page-shell-calendar" in template
        assert ".page-shell-calendar .page-controls" in styles
        assert ".page-shell-calendar .page-month-nav" in styles
        assert ".page-shell-calendar .page-control-field" in styles
        assert ".page-shell-calendar .emb-calendar-card .emb-cal-view-switch" in styles

    def test_month_navigation_updates_dedicated_calendar_header(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        controller = (root / "web_static" / "js" / "page_shell.js").read_text(encoding="utf-8")
        assert 'controls.querySelector(".page-month-nav span")' in controller
        assert "monthLabel.textContent = date.toLocaleDateString" in controller
        assert 'month: "long"' in controller
        assert 'year: "numeric"' in controller

    def test_calendar_renderer_has_agenda_and_month_views(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        renderer = (root / "web_static" / "js" / "widgets.js").read_text(encoding="utf-8")
        styles = (root / "web_static" / "css" / "page_shell.css").read_text(encoding="utf-8")
        controller = (root / "web_static" / "js" / "page_shell.js").read_text(encoding="utf-8")
        assert 'data-calendar-panel="schedule"' in renderer
        assert 'data-calendar-panel="month"' in renderer
        assert 'data-calendar-day="' in renderer
        assert "ptos-calendar-view" in controller
        assert '.emb-calendar-card .emb-cal-schedule' in styles
        assert '.emb-calendar-card .emb-cal-month' in styles

    def test_calendar_agenda_preserves_browse_links_and_record_notes(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        renderer = (root / "web_static" / "js" / "widgets.js").read_text(encoding="utf-8")
        assert 'href="/browse?time=range&from_date=' in renderer
        assert 'record.note' in renderer
        assert 'record.fields || []' in renderer

    def test_dedicated_calendar_desktop_month_grid_hides_record_snippets(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        styles = (root / "web_static" / "css" / "page_shell.css").read_text(encoding="utf-8")
        assert "@media (min-width:768px)" in styles
        assert ".page-shell-calendar .emb-calendar-card .emb-cal-month .emb-calc-chip" in styles
        assert ".page-shell-calendar .emb-calendar-card .emb-cal-month .emb-calc-more" in styles
        assert "display:none;" in styles.split(
            ".page-shell-calendar .emb-calendar-card .emb-cal-month .emb-calc-chip,", 1
        )[1].split("}", 1)[0]
