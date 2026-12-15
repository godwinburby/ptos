"use strict";

const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const ROOT = path.join(__dirname, "..", "..");
const script = fs.readFileSync(path.join(ROOT, "web_static", "js", "queries_controller.js"), "utf8");

function setup() {
  const dom = new JSDOM(`<!doctype html><body>
    <div id="q-folder-tree"><div id="q-folder-tree-panel"></div><div id="q-folder-suggestions"></div></div>
    <div id="q-folder-strip-mobile"><div id="q-folder-strip-items-mobile"></div></div>
    <input id="folder-picker-search"><div id="folder-picker-options"></div>
    <div id="q-folder-message"></div><div id="folder-undo-toast"><span id="folder-undo-label"></span><button data-folder-undo></button></div>
    <div id="q-folder-modals"><div class="folder-modal" id="rename-folder-modal"></div>
    <div class="folder-modal" id="move-folder-modal"></div><div class="folder-modal" id="delete-folder-modal"></div></div>
    <input id="rename-folder-path"><input id="rename-new-name"><input id="move-folder-path"><input id="move-folder-target"><input id="delete-folder-path">
    <p id="rename-merge-warning"></p><button id="rename-folder-confirm"></button>
    <p id="move-folder-merge-warning"></p><button id="move-folder-confirm"></button><p id="delete-folder-confirm-count"></p>
    <div id="q-bulk-select-overlay"></div><button data-select-all-view>Select all in view</button>
    <div id="q-bulk-select-chips"></div><span class="bulk-select-count"></span>
    <input id="bulk-move-target"><small id="folder-path-validation"></small><div class="card"><label><input id="q-group-by-kind" type="checkbox"></label>
    <div id="q-combined-folder-chips"></div><div class="chip-section"><div id="q-chip-group"></div>
    <div id="m-chip-group"></div><div id="d-chip-group"></div><div id="t-chip-group"></div></div></div>
    <div id="q-pinned-chip-group"></div><div id="q-recent-chip-group"></div>
    <div id="result-area"></div><select id="q-time-select"></select>
  </body>`, { url: "http://ptos.test/queries", runScripts: "outside-only" });
  const win = dom.window;
  win.setTimeout = function () { return 0; };
  win.RecordTable = function () {};
  win.TimePicker = function () { this.setTime = function () {}; this.reset = function () {}; };
  win.TimePicker.prototype.onSelectChange = function () {};
  win.TimePicker.prototype.getTime = function () { return ""; };
  win.TimePicker.prototype.getRange = function () { return null; };
  win.renderChipGroup = function () {};
  win.fetch = async (url, options) => {
    win.lastRequest = {url, body: JSON.parse(options.body)};
    win.requestCount = (win.requestCount || 0) + 1;
    if (win.lastRequest.body.folder === "finance/expenses") return new Promise(() => {});
    return { json: async () => ({ ok: true, moved: 2, undo: {"queries:alpha_one": "finance/expenses"} }) };
  };
  win.QUERIES_DATA = {};
  win.eval(script);
  win.QueriesController.init({
    queries: ["alpha_one", "alpha_two", "finance_q"], metrics: [], dashboards: [], thresholds: [],
    catalog: {items: [
      {kind: "queries", name: "alpha_one", folder: "alpha", folder_source: "auto"},
      {kind: "queries", name: "alpha_two", folder: "alpha", folder_source: "auto"},
      {kind: "queries", name: "finance_q", folder: "finance/expenses", folder_source: "explicit"}
    ]}, folders: {folders: [{path: "finance", count: 2, children: [
      {path: "finance/expenses", count: 2, children: []}
    ]}], unfiled: 2, suggested: [{path: "alpha", count: 2}]},
    yearRange: [2020, 2030]
  });
  return { dom, win };
}

test("suggested prefixes render as Make folder actions, not folder filters", async () => {
  const { dom, win } = setup();
  assert.equal(win.document.querySelector("#q-folder-strip-items-mobile [data-folder='alpha']"), null);
  const action = win.document.querySelector("[data-make-folder='alpha']");
  assert.ok(action);
  action.click();
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(win.lastRequest.url, "/api/queries/folders/move");
  assert.equal(win.lastRequest.body.folder, "alpha");
  assert.equal(win.lastRequest.body.items.length, 2);
  win.document.querySelector("[data-folder-undo]").click();
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(win.lastRequest.body.folder, "finance/expenses");
  dom.window.close();
});

test("select all in view selects the visible items", () => {
  const { dom, win } = setup();
  win.QueriesController.bulkSelectEnter();
  win.document.querySelector("[data-select-all-view]").click();
  assert.equal(win.document.querySelector(".bulk-select-count").textContent, "3 selected");
  dom.window.close();
});

test("folder picker supports nested folders and search", () => {
  const { dom, win } = setup();
  win.QueriesController.bulkSelectEnter();
  const search = win.document.getElementById("folder-picker-search");
  search.value = "expenses";
  search.dispatchEvent(new win.Event("input", { bubbles: true }));
  const choice = win.document.querySelector("[data-folder-choice='finance/expenses']");
  assert.ok(choice);
  choice.click();
  assert.equal(win.document.getElementById("bulk-move-target").value, "finance/expenses");
  dom.window.close();
});

test("new subfolder paths must be complete and valid before moving", () => {
  const { dom, win } = setup();
  win.QueriesController.bulkSelectEnter("finance/");
  win.QueriesController.bulkSelectMove();
  assert.equal(win.lastRequest, undefined);
  assert.ok(win.document.getElementById("folder-path-validation").classList.contains("folder-invalid"));
  dom.window.close();
});

test("bulk move sends all selected items in one request", async () => {
  const { dom, win } = setup();
  win.QueriesController.bulkSelectEnter();
  win.document.querySelector("[data-bulk-kind='queries']").click();
  win.document.getElementById("bulk-move-target").value = "finance/expenses";
  win.QueriesController.bulkSelectMove();
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(win.requestCount, 1);
  assert.equal(win.lastRequest.url, "/api/queries/folders/move");
  assert.equal(win.lastRequest.body.items.length, 1);
  assert.equal(win.lastRequest.body.folder, "finance/expenses");
  dom.window.close();
});

test("rename and delete controls call their folder endpoints", async () => {
  const { dom, win } = setup();
  win.QueriesController.showFolderRenameModal("finance");
  win.document.getElementById("rename-new-name").value = "money";
  win.QueriesController.renameFolderConfirm();
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(win.lastRequest.url, "/api/queries/folders/rename");
  assert.deepEqual(win.lastRequest.body, {from: "finance", to: "money", merge: false});
  win.QueriesController.showFolderMoveModal("finance");
  win.document.getElementById("move-folder-target").value = "archive/2026";
  win.QueriesController.moveFolderConfirm();
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.deepEqual(win.lastRequest.body, {from: "finance", to: "archive/2026", merge: false});
  win.QueriesController.showFolderClearModal("finance");
  win.QueriesController.deleteFolderConfirm();
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(win.lastRequest.url, "/api/queries/folders/delete");
  assert.deepEqual(win.lastRequest.body, {folder: "finance"});
  dom.window.close();
});

test("folder view starts combined and supports grouping by kind", () => {
  const { dom, win } = setup();
  win.QueriesController.onFolderSelect("finance");
  const combined = win.document.getElementById("q-combined-folder-chips");
  assert.ok(combined.classList.contains("visible"));
  assert.match(combined.textContent, /finance_q/);
  const toggle = win.document.getElementById("q-group-by-kind");
  assert.equal(toggle.checked, false);
  toggle.checked = true;
  toggle.dispatchEvent(new win.Event("change", {bubbles: true}));
  assert.equal(combined.classList.contains("visible"), false);
  dom.window.close();
});
