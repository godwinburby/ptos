"""Folder management for the Queries page (explicit folder values only)."""
import pytest
import tomli_w
import re

import ptos
import ptos_service as svc
from ptos_web import app


def _write_queries(data):
    with open(ptos.QUERIES_PATH, "wb") as fh:
        tomli_w.dump(data, fh)
    ptos._invalidate_all()


def _seed():
    data = {
        "alpha_one": {"where": "type=x", "folder": "finance/expenses"},
        "alpha_two": {"where": "type=y", "folder": "finance/income"},
        "alpha_three": {"where": "type=z"},
        "plain_query": {"where": "type=q"},
        "metrics": {
            "alpha_metric": {"query": "alpha_one", "folder": "finance/expenses"},
            "other_metric": {"query": "alpha_two"},
        },
        "dashboards": {
            "alpha_dash": {"metrics": ["alpha_metric"], "folder": "health"},
        },
        "threshold.finance_cap": {"metric": "alpha_metric", "value": 10, "folder": "finance"},
        "project.demo": {"name": "demo"},
        "board.demo": {"columns": ["x"]},
    }
    _write_queries(data)
    return data


def _without_folder(value):
    if isinstance(value, dict):
        return {key: _without_folder(item) for key, item in value.items()
                if key != "folder"}
    if isinstance(value, list):
        return [_without_folder(item) for item in value]
    return value


@pytest.fixture(autouse=True)
def _seed_queries():
    _seed()


class TestListFolders:
    def test_nested_only_path_creates_all_ancestor_nodes(self):
        _write_queries({f"item_{i}": {"where": "type=x", "folder": "finance/expenses"}
                        for i in range(4)})
        folders = svc.list_folders()["folders"]
        assert len(folders) == 1
        assert folders[0]["path"] == "finance"
        assert folders[0]["count"] == 4
        assert folders[0]["children"][0]["path"] == "finance/expenses"
        assert folders[0]["children"][0]["count"] == 4

    def test_counts_accumulate_through_three_ancestor_levels(self):
        _write_queries({
            "one": {"where": "x", "folder": "a"},
            "two": {"where": "x", "folder": "a/b"},
            "three": {"where": "x", "folder": "a/b/c"},
        })
        a = svc.list_folders()["folders"][0]
        assert [a["count"], a["children"][0]["count"],
                a["children"][0]["children"][0]["count"]] == [3, 2, 1]

    def test_explicit_folders_are_nested_with_descendant_counts(self):
        result = svc.list_folders()
        paths = {node["path"]: node for node in result["folders"]}
        assert set(paths) == {"finance", "health"}
        assert paths["finance"]["count"] == 4
        assert paths["finance"]["children"]
        child = paths["finance"]["children"][0]
        assert child["path"] == "finance/expenses"
        assert child["count"] == 2

    def test_auto_prefix_is_a_suggestion_not_a_folder(self):
        data = svc.get_queries()
        for name in ("ideas_one", "ideas_two", "ideas_three"):
            data[name] = {"where": "type=x"}
        _write_queries(data)
        result = svc.list_folders()
        assert result["unfiled"] == 6
        assert result["suggested"] == [{"path": "ideas", "count": 3}]
        assert "ideas" not in [n["path"] for n in result["folders"]]
        assert "ideas" not in svc.get_queries_catalog()["folders"]

    def test_project_and_dotted_sections_are_not_queries_in_catalog(self):
        kinds = {(it["kind"], it["name"]) for it in svc.get_queries_catalog()["items"]}
        assert ("queries", "project.demo") not in kinds
        assert ("queries", "board.demo") not in kinds
        assert ("queries", "alpha_one") in kinds


class TestMoveItems:
    def test_one_write_moves_all_four_kinds_and_returns_undo(self, monkeypatch):
        before = _seed()
        writes = []
        real_write = svc._write_queries

        def record_write(data):
            writes.append(data)
            real_write(data)

        monkeypatch.setattr(svc, "_write_queries", record_write)
        items = [
            {"kind": "queries", "name": "alpha_one"},
            {"kind": "metrics", "name": "alpha_metric"},
            {"kind": "dashboards", "name": "alpha_dash"},
            {"kind": "thresholds", "name": "finance_cap"},
        ]
        result = svc.move_items_to_folder(items, "money")
        assert len(writes) == 1
        assert result["moved"] == 4
        assert result["undo"]["queries:alpha_one"] == "finance/expenses"
        assert result["undo"]["thresholds:finance_cap"] == "finance"
        q = svc.get_queries()
        assert _without_folder(q) == _without_folder(before)
        assert q["alpha_one"]["folder"] == "money"
        assert q["metrics"]["alpha_metric"]["folder"] == "money"
        assert q["dashboards"]["alpha_dash"]["folder"] == "money"
        assert q["threshold.finance_cap"]["folder"] == "money"
        assert "alpha_metric" not in q
        assert "alpha_dash" not in q

    def test_empty_folder_unfiles_without_deleting_items(self):
        result = svc.move_items_to_folder(
            [{"kind": "queries", "name": "alpha_one"}], "")
        assert result["moved"] == 1
        q = svc.get_queries()
        assert "folder" not in q["alpha_one"]
        assert q["alpha_one"]["where"] == "type=x"

    def test_invalid_folder_changes_nothing(self):
        with pytest.raises(svc.PTOSError):
            svc.move_items_to_folder(
                [{"kind": "queries", "name": "alpha_one"}], "a/b/c/d")
        assert svc.get_queries()["alpha_one"]["folder"] == "finance/expenses"

    def test_undo_payload_restores_the_previous_folder(self):
        result = svc.move_items_to_folder(
            [{"kind": "queries", "name": "alpha_one"}], "money")
        restored = svc.move_items_to_folder(
            [{"kind": "queries", "name": "alpha_one"}],
            result["undo"]["queries:alpha_one"])
        assert restored["moved"] == 1
        assert svc.get_queries()["alpha_one"]["folder"] == "finance/expenses"

    def test_bulk_alias_accepts_items_and_empty_folder(self):
        result = svc.bulk_move_queries(
            [{"kind": "queries", "name": "alpha_two"}], "")
        assert result["moved"] == 1
        assert result["undo"]["queries:alpha_two"] == "finance/income"
        assert "folder" not in svc.get_queries()["alpha_two"]


class TestRenameAndDelete:
    def test_rename_updates_descendants_only(self):
        before = svc.get_queries()
        result = svc.rename_folder("finance", "money")
        assert result["ok"] is True
        assert result["moved_count"] == 4
        q = svc.get_queries()
        assert _without_folder(q) == _without_folder(before)
        assert q["alpha_one"]["folder"] == "money/expenses"
        assert q["alpha_two"]["folder"] == "money/income"
        assert q["threshold.finance_cap"]["folder"] == "money"
        assert q["alpha_three"].get("folder", "") == ""

    def test_rename_to_existing_folder_needs_merge(self):
        result = svc.rename_folder("finance/expenses", "health")
        assert result["ok"] is False
        assert result["needs_merge"] is True
        assert svc.get_queries()["alpha_one"]["folder"] == "finance/expenses"

    def test_merge_renames_into_existing_folder(self):
        result = svc.rename_folder("finance/expenses", "health", merge=True)
        assert result["ok"] is True
        assert result["moved_count"] == 2
        q = svc.get_queries()
        assert q["alpha_one"]["folder"] == "health"
        assert q["metrics"]["alpha_metric"]["folder"] == "health"

    def test_rename_beyond_three_levels_is_rejected(self):
        before = svc.get_queries()
        result = svc.rename_folder("finance", "a/b/c")
        assert result["ok"] is False
        assert len(result["errors"]) == 1
        assert "a/b/c/expenses" in result["errors"][0]
        assert svc.get_queries() == before

    def test_delete_moves_descendants_to_unfiled(self):
        before = svc.get_queries()
        result = svc.delete_folder("finance")
        assert result["ok"] is True
        assert result["moved_count"] == 4
        q = svc.get_queries()
        assert _without_folder(q) == _without_folder(before)
        assert "folder" not in q["alpha_one"]
        assert "folder" not in q["alpha_two"]
        assert q["alpha_one"]["where"] == "type=x"
        assert [n["path"] for n in svc.list_folders()["folders"]] == ["health"]


class TestRoutes:
    def test_get_folders(self):
        resp = app.test_client().get("/api/queries/folders")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True
        assert any(n["path"] == "finance" for n in data["folders"])
        assert data["unfiled"] == 3
        assert 'data-folder="finance/expenses"' in data["html"]

    def test_move_rename_delete_routes(self):
        client = app.test_client()
        moved = client.post("/api/queries/folders/move", json={
            "items": [{"kind": "queries", "name": "alpha_one"}],
            "folder": "money",
        })
        assert moved.get_json()["moved"] == 1
        renamed = client.post("/api/queries/folders/rename", json={
            "from": "money", "to": "cash"})
        assert renamed.get_json()["ok"] is True
        deleted = client.post("/api/queries/folders/delete", json={"folder": "cash"})
        assert deleted.get_json()["moved"] == 1
        assert "folder" not in svc.get_queries()["alpha_one"]

    def test_move_route_moves_known_items_and_reports_unknown_items(self):
        response = app.test_client().post("/api/queries/folders/move", json={
            "items": [
                {"kind": "queries", "name": "missing"},
                {"kind": "queries", "name": "alpha_one"},
            ],
            "folder": "money",
        })
        data = response.get_json()
        assert response.status_code == 200
        assert data["ok"] is True
        assert data["moved"] == 1
        assert data["errors"]
        assert svc.get_queries()["alpha_one"]["folder"] == "money"

    def test_folder_move_emits_config_changed(self, monkeypatch):
        events = []
        monkeypatch.setattr(svc, "_emit_changed", lambda *scopes: events.append(scopes))
        response = app.test_client().post("/api/queries/folders/move", json={
            "items": [{"kind": "queries", "name": "alpha_one"}], "folder": "money"})
        assert response.status_code == 200
        assert ("config",) in events

    def test_legacy_bulk_move_accepts_empty_folder(self):
        resp = app.test_client().post("/api/queries/bulk-move", json={
            "items": [{"kind": "queries", "name": "alpha_two"}],
            "folder": "",
        })
        assert resp.status_code == 200
        assert resp.get_json()["moved"] == 1
        assert resp.get_json()["undo"]["queries:alpha_two"] == "finance/income"

    def test_folder_routes_return_400_for_invalid_paths(self):
        client = app.test_client()
        renamed = client.post("/api/queries/folders/rename", json={
            "from": "finance", "to": "Bad Name"})
        deleted = client.post("/api/queries/folders/delete", json={"folder": ""})
        assert renamed.status_code == 400
        assert deleted.status_code == 400

    def test_deep_folder_rename_returns_one_400_error_without_writing(self):
        before = svc.get_queries()
        response = app.test_client().post("/api/queries/folders/rename", json={
            "from": "finance", "to": "a/b/c"})
        assert response.status_code == 400
        assert "a/b/c/expenses" in response.get_json()["error"]
        assert svc.get_queries() == before

    def test_json_content_type_required(self):
        for path in ("/api/queries/folders/move", "/api/queries/folders/rename",
                     "/api/queries/folders/delete"):
            resp = app.test_client().post(
                path, data="{}", content_type="text/plain")
            assert resp.status_code == 400
            assert resp.get_json() == {
                "ok": False, "error": "JSON body required"}

    def test_queries_page_renders_saved_folders(self):
        html = app.test_client().get("/queries").get_data(as_text=True)
        assert 'data-folder="finance"' in html
        assert 'data-folder="finance/expenses"' in html
        assert "data-folder-action=\"rename\"" in html
        assert 'data-folder-action="move"' in html
        assert 'data-folder-action="subfolder"' in html
        assert 'class="queries-folder-column"' in html
        assert html.index('class="queries-folder-column"') < html.index('class="queries-main-column"')
        css = open("web_static/css/components.css", encoding="utf-8").read()
        base_css = open("web_static/css/base.css", encoding="utf-8").read()
        assert "grid-template-columns:minmax(0,1fr);" in css.split(".queries-layout", 1)[1].split("}", 1)[0]
        assert "bulkSelectEnter()" in html
        assert 'id="q-folder-tree-body"' in html
        assert 'aria-controls="q-folder-tree-body"' in html
        body = html.split('id="q-folder-tree-body"', 1)[1].split("</div>\n</div>", 1)[0]
        assert 'onclick="showNewFolderModal()"' in body
        assert 'class="btn btn-link folder-tree-manage"' in body
        assert 'class="folder-tree-body collapsed"' not in html
        assert ".folder-tree-body { display:block; }" in css
        assert "@media (max-width:767px)" in css
        assert ".folder-tree:not(.open) .folder-tree-body { display:none; }" in css
        assert ".folder-tree.collapsed .folder-tree-body { display:none; }" in css
        tree = re.search(r'<div class="folder-tree" id="q-folder-tree">', html)
        assert tree
        assert "open" not in tree.group(0) and "collapsed" not in tree.group(0)
        header = re.search(r'<div class="folder-tree-header"[^>]*data-folder-toggle[^>]*>', html)
        assert header
        assert "onclick=" not in header.group(0) and "onkeydown=" not in header.group(0)
        summary = re.search(r'<button type="button"[^>]*id="q-folder-tree-summary"[^>]*data-folder-all[^>]*>', html)
        assert summary
        assert 'title="Show all items"' in summary.group(0)
        summary_css = css.split(".folder-tree-summary", 1)[1].split("}", 1)[0]
        assert "cursor:pointer" in summary_css
        all_row = re.search(r'<div class="folder-tree-node"[^>]*data-folder=""[^>]*>', html)
        assert all_row
        assert 'data-folder-all onclick="onFolderSelect(\'\')"' in all_row.group(0)
        assert ".folder-tree-panel.collapsed" not in css
        for kind in ("queries", "metrics", "dashboards", "thresholds"):
            section = re.search(r'<div class="[^"]*chip-section-' + kind + r'[^"]*"[^>]*>', html)
            assert section
            assert "style=" not in section.group(0)
            label = html[section.end():html.find("</div>", section.end())]
            assert 'class="chip-section-label"' in label
        for kind, token in (("queries", "accent"), ("metrics", "success"),
                            ("dashboards", "warn"), ("thresholds", "hl-error")):
            assert f".chip-section-{kind} {{ border-top: 3px solid var(--{token}); }}" in base_css
            assert f".chip-section-{kind} .chip-section-label {{ color: var(--{token}); }}" in base_css
        assert "{{" not in html.split("window.QUERIES_DATA", 1)[1]
        for dead_id in ("q-folder-strip-mobile", "q-folder-strip-items-mobile",
                        "q-pinned-row", "q-pinned-chip-group",
                        "q-recent-row", "q-recent-chip-group"):
            assert f'id="{dead_id}"' not in html

    def test_doctor_reports_matching_metric_and_dashboard_duplicates(self):
        data = _seed()
        data["alpha_metric"] = dict(data["metrics"]["alpha_metric"])
        data["alpha_dash"] = dict(data["dashboards"]["alpha_dash"])
        _write_queries(data)
        warnings = ptos.doctor_check()[1]
        assert any("[metrics.alpha_metric]" in warning for warning in warnings)
        assert any("[dashboards.alpha_dash]" in warning for warning in warnings)

    def test_builder_has_a_folder_datalist_and_management_link(self):
        html = app.test_client().get("/query-builder").get_data(as_text=True)
        assert 'id="qb-folder-options"' in html
        assert 'value="finance/expenses"' in html
        assert "/queries?manage=1" in html
        assert 'list="qb-folder-options"' in html

    def test_move_route_rejects_malformed_items_before_mutation(self):
        response = app.test_client().post(
            "/api/queries/folders/move", json={"items": {}, "folder": "valid"})
        assert response.status_code == 400
        assert response.get_json()["error"] == "items must be a non-empty list"
        assert svc.get_queries()["alpha_one"]["folder"] == "finance/expenses"
