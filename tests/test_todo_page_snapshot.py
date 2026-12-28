"""Golden snapshot of /todo page behavior (Stage 1c guard).

Pins which todos land in which bucket for every page filter, via the
rendered template context — so extracting the shared query into
ptos_service.query_todos cannot silently change the page.
"""
import datetime as dt
import os
import shutil
import subprocess

import pytest
import tomli_w

import ptos
import ptos_service as svc
import ptos_todo

TODAY = dt.date.today()
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _iso(offset):
    return (TODAY + dt.timedelta(days=offset)).isoformat()


OPEN_LINES = [
    "(A) Call supplier +HearingCare @phone due:" + _iso(-2),
    "(B) Urgent fix +HearingCare @phone due:" + _iso(-1),
    "Pay rent +home @errands due:" + _iso(0),
    "Gym +routine @fitness due:" + _iso(0),
    "Buy milk +home @shop due:" + _iso(1),
    "Plan trip +travel due:" + _iso(3),
    "Far away +home due:" + _iso(30),
    "Read book @reading",
    "Linked carrier +home links:expense:xyz123",
    "Hidden until later +home due:" + _iso(0) + " t:" + _iso(5),
]


@pytest.fixture(autouse=True)
def _seed(tmp_path):
    os.makedirs(ptos.TODO_DIR, exist_ok=True)
    with open(ptos.TODO_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(OPEN_LINES) + "\n")
    done_line = "x 2026-01-02 2026-01-01 Done thing +home"
    with open(ptos.DONE_PATH, "w", encoding="utf-8") as f:
        f.write(done_line + "\n")
    ptos._CACHE.clear()
    ptos_todo._TODO_LOAD_CACHE.clear()
    yield
    ptos._CACHE.clear()
    ptos_todo._TODO_LOAD_CACHE.clear()


def _hide_routines(args):
    if "hide_routines" in args:
        return str(args["hide_routines"]).lower() not in ("0", "false", "no")
    return not args.get("project") and bool(
        ptos.get_config().get("todo", {}).get("hide_routines", False))


def _query(args=None):
    args = args or {}
    attrs = {key[5:]: value for key, value in args.items()
             if key.startswith("attr_") and value}
    return svc.query_todos(
        project=args.get("project") or None,
        context=args.get("context") or None,
        priority=args.get("priority") or None,
        due=args.get("due") or None,
        search=args.get("search") or None,
        linked_to=args.get("linked_to") or None,
        hide_routines=_hide_routines(args),
        include_done=True,
        groupby=args.get("groupby") or "timeline",
        sort=args.get("sort") or None,
        area=args.get("area") or None,
        attrs=attrs,
    )


def _todo_context(args=None):
    args = args or {}
    buckets = _query(args)
    return {
        "buckets": buckets,
        "grouped": buckets.get("grouped", []),
        "selected_project": args.get("project") or None,
        "groupby": args.get("groupby") or "timeline",
        "hide_routines": _hide_routines(args),
        "done_recent": buckets.get("done", []),
    }


def _descs(buckets, key):
    return [t.description for t in buckets[key]]


def _nonempty(buckets):
    return {k: _descs(buckets, k)
            for k in ("overdue", "today", "tomorrow", "upcoming", "someday")
            if buckets[k]}


class TestTodoPageGolden:
    def test_default_buckets(self):
        ctx = _todo_context()
        b = ctx["buckets"]
        assert _nonempty(b) == {
            "overdue": ["Call supplier", "Urgent fix"],
            "today": ["Gym", "Pay rent"],
            "tomorrow": ["Buy milk"],
            "upcoming": ["Plan trip"],
            "someday": ["Far away", "Linked carrier", "Read book"],
        }
        assert ctx["selected_project"] is None
        assert ctx["groupby"] == "timeline"

    def test_threshold_hidden_until_due(self):
        ctx = _todo_context()
        all_descs = []
        for key in ("overdue", "today", "tomorrow", "upcoming", "someday"):
            all_descs += _descs(ctx["buckets"], key)
        assert "Hidden until later" not in all_descs

    def test_done_todos_not_in_open_buckets(self):
        ctx = _todo_context()
        assert ctx["done_recent"][0].description == "Done thing"
        all_descs = []
        for key in ("overdue", "today", "tomorrow", "upcoming", "someday"):
            all_descs += _descs(ctx["buckets"], key)
        assert "Done thing" not in all_descs

    def test_project_include(self):
        ctx = _todo_context({"project": "home"})
        assert _nonempty(ctx["buckets"]) == {
            "today": ["Pay rent"],
            "tomorrow": ["Buy milk"],
            "someday": ["Far away", "Linked carrier"],
        }

    def test_project_exclude_routine(self):
        ctx = _todo_context({"project": "-routine"})
        assert _descs(ctx["buckets"], "today") == ["Pay rent"]

    def test_hide_routines_config_without_param(self):
        cfg_path = ptos.CONFIG_PATH
        with ptos.AtomicWrite(cfg_path, "config") as w:
            tomli_w.dump({"todo": {"hide_routines": True}}, w.stream)
        ptos._invalidate_all()
        try:
            ctx = _todo_context()
            assert _descs(ctx["buckets"], "today") == ["Pay rent"]
            assert ctx["hide_routines"] is True
        finally:
            with ptos.AtomicWrite(cfg_path, "config") as w:
                tomli_w.dump({}, w.stream)
            ptos._invalidate_all()


class TestTodoPageShell:
    def _shell_data(self, args=None):
        import json
        from ptos_web import app
        response = app.test_client().get("/todo", query_string=args or {})
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        match = __import__("re").search(
            r'<script type="application/json" id="page-data">(.*?)</script>',
            html, __import__("re").S)
        assert match, "todo shell did not inline widget data"
        spec_match = __import__("re").search(
            r'<script type="application/json" id="page-spec">(.*?)</script>',
            html, __import__("re").S)
        assert spec_match, "todo shell did not inline its widget spec"
        return html, json.loads(match.group(1)), json.loads(spec_match.group(1))

    def test_todo_shell_inlines_grouped_rows_and_recent_done(self):
        html, data, _spec = self._shell_data()
        assert 'id="page-widget-toolbar"' in html
        assert 'class="page-shell page-shell-todo"' in html
        assert 'todo_toolbar.js' in html
        assert 'id="todo-modal"' in html
        assert data["kind"] == "todo"
        grouped = {g["key"]: [t["description"] for t in g["todos"]]
                   for g in data["groups"]}
        assert grouped["overdue"] == ["Call supplier", "Urgent fix"]
        assert grouped["today"] == ["Gym", "Pay rent"]
        assert grouped["done"] == ["Done thing"]

    def test_todo_edit_modal_exposes_complete_delete_and_save_actions(self):
        html, _data, _spec = self._shell_data()
        assert 'id="todo-modal-complete"' in html
        assert 'id="todo-modal-delete"' in html
        assert 'id="todo-modal-save"' in html
        assert "function completeTodoFromModal()" in html
        assert "fetch('/todo/complete'" in html
        assert "function deleteTodoFromModal()" in html
        assert "function saveTodoModal()" in html
        assert '<div class="modal-primary">' in html
        assert html.index('id="modal-desc"') < html.index('class="modal-body"')
        assert html.index('class="modal-body"') < html.index('id="modal-project-chips"')
        assert "description.focus" not in html
        assert "if (modalBody) modalBody.scrollTop = 0" in html
        css_path = os.path.join(REPO, "web_static", "css", "components.css")
        with open(css_path, encoding="utf-8") as css_file:
            css = css_file.read()
        assert "height:100dvh; max-height:100dvh;" in css
        assert ".modal-primary { flex:0 0 auto; }" in css
        assert "-webkit-overflow-scrolling:touch; overscroll-behavior-y:contain;" in css
        assert "@media (max-width: 767px)" in html
        assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in html

    def test_todo_shell_preserves_filter_and_groupby_url(self):
        html, data, spec = self._shell_data({
            "project": "home", "context": "shop", "groupby": "priority",
            "search": "milk", "sort": "reverse"
        })
        assert "project=home" in html
        assert data["filters"] == {"project": "home", "context": "shop"}
        assert 'project = "home"' in spec["body"]
        assert 'search = "milk"' in spec["body"]
        assert 'groupby = "priority"' in spec["body"]
        assert 'sort = "reverse"' in spec["body"]
        assert len(data["groups"]) == 1
        assert data["groups"][0]["todos"][0]["description"] == "Buy milk"

    def test_todo_shell_filtered_rows_match_query_service(self):
        args = {"project": "home", "context": "shop", "search": "milk",
                "groupby": "priority"}
        _html, data, _spec = self._shell_data(args)
        expected = [todo.description for _key, _label, _color, todos
                    in _todo_context(args)["grouped"] for todo in todos]
        actual = [todo["description"] for group in data["groups"]
                  for todo in group["todos"]]
        assert actual == expected

    def test_todo_legacy_param_uses_shared_shell(self):
        from ptos_web import app
        response = app.test_client().get("/todo?legacy=1")
        assert response.status_code == 200
        assert b'id="page-widget-toolbar"' in response.data

    def test_todo_shell_node_suite(self):
        node = shutil.which("node")
        if node is None:
            message = "Node.js is required for Todo shell tests; run npm ci"
            if os.environ.get("CI"):
                pytest.fail(message)
            pytest.skip(message)
        probe = subprocess.run([node, "-e", "require.resolve('jsdom')"],
                               cwd=REPO, capture_output=True, text=True)
        if probe.returncode != 0:
            message = "jsdom is required for Todo shell tests; run npm ci"
            if os.environ.get("CI"):
                pytest.fail(message)
            pytest.skip(message)
        result = subprocess.run(
            [node, "--test", "tests/js/todo_shell.test.js"], cwd=REPO,
            capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr

    def test_context_filter(self):
        ctx = _todo_context({"context": "@phone"})
        assert _nonempty(ctx["buckets"]) == {
            "overdue": ["Call supplier", "Urgent fix"],
        }

    def test_priority_filter_case_insensitive(self):
        ctx = _todo_context({"priority": "b"})
        assert _nonempty(ctx["buckets"]) == {
            "overdue": ["Urgent fix"],
        }

    def test_search_glob(self):
        ctx = _todo_context({"search": "milk"})
        assert _nonempty(ctx["buckets"]) == {
            "tomorrow": ["Buy milk"],
        }

    def test_linked_to(self):
        ctx = _todo_context({"linked_to": "expense:xyz123"})
        assert _nonempty(ctx["buckets"]) == {
            "someday": ["Linked carrier"],
        }

    def test_due_range_today(self):
        ctx = _todo_context({"due": "today"})
        assert _nonempty(ctx["buckets"]) == {
            "today": ["Gym", "Pay rent"],
        }

    def test_due_range_none_keeps_someday_bucket(self):
        ctx = _todo_context({"due": "none"})
        assert _nonempty(ctx["buckets"]) == {
            "someday": ["Far away", "Linked carrier", "Read book"],
        }

    def test_overdue_sorted_most_overdue_first(self):
        ctx = _todo_context()
        assert _descs(ctx["buckets"], "overdue") == ["Call supplier",
                                                     "Urgent fix"]


class TestTodoRowMobileMarkup:
    def test_shared_css_owns_mobile_row_actions(self):
        with open(os.path.join(REPO, "web_static/css/components.css"),
                  encoding="utf-8") as f:
            css = f.read()
        assert "min-width:40px; min-height:40px" in css
        assert "min-width:30px; min-height:30px" not in css

    def test_done_row_keeps_actions_inside_row(self):
        with open(os.path.join(REPO, "web_static/js/widgets.js"),
                  encoding="utf-8") as f:
            js = f.read()
        render = js[js.index("function renderTodoRow("):]
        render = render[:render.index("function renderTodoGroup(")]
        assert 'data-todo-act="' in render
        assert '<div class="todo-actions">' in render
        assert render.index('<div class="todo-check') < render.index('<div class="todo-actions">')


class TestBottomNav:
    def test_bottom_nav_markup_and_stack(self):
        with open(os.path.join(REPO, "web_templates/base.html"),
                  encoding="utf-8") as f:
            base = f.read()
        with open(os.path.join(REPO, "web_static/css/base.css"),
                  encoding="utf-8") as f:
            css = f.read()
        assert '<nav class="bottom-nav">' in base
        # Destinations and labels are now generated from the master navigation
        # catalogue rather than duplicated as hardcoded links in this template.
        assert "{% for item in mobile_nav_items %}" in base
        assert 'href="{{ item.url }}"' in base
        assert "{{ item.label }}" in base
        assert "tab==item.tab_name" in base
        assert 'id="more-btn"' in base
        main_start = css.index("    .main {")
        main_block = css[main_start:css.index("    /* ── Bottom nav ── */", main_start)]
        assert "flex: 1;" in main_block
        assert "min-height: 0;" in main_block
        assert "overflow-y: auto;" in main_block
        nav_start = css.index("    .bottom-nav {")
        nav_block = css[nav_start:css.index("    .nav-item {", nav_start)]
        assert "position: sticky;" in nav_block
        assert "bottom: 0;" in nav_block
        assert "display: flex; z-index: 300" in nav_block
        assert "calc(var(--nav-h) + var(--safe-b) + 8px)" in css
        desktop = css[css.index("@media (min-width: 768px)"):]
        assert ".bottom-nav { display: none; }" in desktop

    def test_quick_edit_mode_is_cleared(self):
        with open(os.path.join(REPO, "web_static/js/record_table.js"),
                  encoding="utf-8") as f:
            js = f.read()
        assert 'document.body.classList.add("quick-edit-mode")' in js
        assert 'document.body.classList.remove("quick-edit-mode")' in js
        assert 'e.key === "Escape"' in js
        assert 'window.addEventListener("pagehide", _closeQuickEdit)' in js
        assert "e.persisted" in js


class TestTodoAttributeModal:
    @staticmethod
    def _read(rel):
        with open(os.path.join(REPO, rel), encoding="utf-8") as f:
            return f.read()

    def test_modal_has_single_select_attr_chips(self):
        modal = self._read("web_templates/_todo_modal.html")
        start = modal.index('id="modal-attr-{{ key }}-chips"')
        chips = modal[start:
                      modal.index('<div class="modal-field modal-field-bulk-hide">', start)]
        assert 'data-value=""' in chips
        assert "selectModalAttr(this)" in chips
        assert "toggleOtherInput(this, 'attr-{{ key }}')" in chips
        assert "for key, values in attrs.items()" in modal

    def test_modal_wires_attrs_into_save_paths(self):
        modal = self._read("web_templates/_todo_modal.html")
        assert "var _attrTouched = {};" in modal
        assert "function _selectedAttrs()" in modal
        assert "updates.attrs[key] = attrs[key] || null;" in modal
        assert "attrs: attrs" in modal
        assert "line += ' ' + key + ':' + attrs[key];" in modal

    def test_attrs_reach_modal_from_all_edit_paths(self):
        modal = self._read("web_templates/_todo_modal.html")
        assert ("function openTodoModal(mode, lineNo, desc, pri, due, dueTime, "
                "threshold, thresholdTime, projects, contexts, rec, id, links, "
                "raw, attrs)") in modal
        assert ("function openEdit(lineNo, desc, pri, due, dueTime, threshold, "
                "thresholdTime, projects, contexts, rec, id, links, attrs, el)") in modal
        assert ("function openEditDone(lineNo, desc, pri, due, dueTime, threshold, "
                "thresholdTime, projects, contexts, rec, id, links, attrs, el)") in modal
        host = self._read("web_static/js/widget_host.js")
        assert 'var attrs = attrsFromRow(row);' in host
        assert "links, attrs, row)" in host
        web = self._read("ptos_web.py")
        assert "attrs=svc.get_todo_attributes_with_fallback()" in web
        routines = self._read("web_templates/routines.html")
        assert "'1d', '', '', '', {});" in routines

    def test_attr_row_chip_shows_the_token_prefix(self):
        js = self._read("web_static/js/widgets.js")
        assert "key + ':' + value" in js


class TestTodoModalMobile:
    @staticmethod
    def _read(rel):
        with open(os.path.join(REPO, rel), encoding="utf-8") as f:
            return f.read()

    def test_only_the_body_scrolls_actions_stay_visible(self):
        css = self._read("web_static/css/components.css")
        modal = self._read("web_templates/_todo_modal.html")
        box = css[css.index(".modal-box {"):css.index(".modal-body {")]
        assert "overflow:hidden;" in box
        assert "display:flex; flex-direction:column;" in box
        body = css[css.index(".modal-body {"):css.index(".modal-box h3 {")]
        assert "flex:1;" in body
        assert "min-height:0;" in body
        assert "overflow-y:auto;" in body
        assert '<div class="modal-body">' in modal
        assert modal.index('<div class="modal-body">') < modal.index('<div class="modal-actions">')
        assert modal.index('</div>\n    <div class="modal-actions">') > 0

    def test_mobile_bottom_sheet_wraps_rows_without_overflow(self):
        css = self._read("web_static/css/components.css")
        start = css.index("@media (max-width:767px) {  .modal-overlay")
        block = css[start:css.index("/* ── Field popup", start)]
        assert ".modal-overlay { align-items:flex-end;" in block
        assert "width:100%; max-width:none; height:100vh; max-height:100vh; min-height:0;" in block
        assert "height:100dvh; max-height:100dvh;" in block
        assert "border-radius: var(--radius-lg) var(--radius-lg) 0 0;" in block
        assert "padding:18px 16px calc(12px + var(--safe-b));" in block
        assert ".modal-row {  flex-wrap:wrap; gap:10px;" in block
        assert "flex:1 1 120px; min-width:0;" in block
        assert "border-top:1px solid var(--border);" in block

    def test_advanced_fields_collapse_on_phones_only(self):
        modal = self._read("web_templates/_todo_modal.html")
        assert modal.count('<details class="modal-advanced" open>') == 2
        for label in ("Threshold &amp; recurrence", "Links &amp; id"):
            assert "<summary>" + label + "</summary>" in modal
        assert ("document.querySelectorAll('#todo-modal .modal-advanced').forEach(function(d) {\n"
                "    d.open = !(_mobileMQ && _mobileMQ.matches);") in modal
        assert "window.matchMedia('(max-width: 767px)')" in modal
        css = self._read("web_static/css/components.css")
        assert "@media (min-width:768px) {  .modal-advanced > summary { display:none;" in css
