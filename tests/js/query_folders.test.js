"use strict";

const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const ROOT = path.join(__dirname, "..", "..");
const script = fs.readFileSync(path.join(ROOT, "web_static", "js", "queries_controller.js"), "utf8");

function setup(mobile = true) {
  const dom = new JSDOM(`<!doctype html><body>
    <div id="q-folder-tree"><div class="folder-tree-header" data-folder-toggle role="button" tabindex="0" aria-expanded="false"><div class="folder-tree-heading"></div><span id="q-folder-tree-summary"></span></div>
    <button id="folder-rename-action"></button><button id="folder-move-action"></button><button id="folder-clear-action"></button>
    <div id="q-folder-tree-body"><div id="q-folder-tree-panel"></div><div id="q-folder-suggestions"></div></div></div>
    <input id="folder-picker-search"><div id="folder-picker-options"></div>
    <div id="q-folder-message"></div><div id="folder-undo-toast"><span id="folder-undo-label"></span><button data-folder-undo></button></div>
    <div id="q-folder-modals"><div class="folder-modal" id="rename-folder-modal"></div>
    <div class="folder-modal" id="move-folder-modal"></div><div class="folder-modal" id="delete-folder-modal"></div></div>
    <input id="rename-folder-path"><input id="rename-new-name"><input id="move-folder-path"><input id="move-folder-target"><input id="delete-folder-path">
    <p id="rename-merge-warning"></p><button id="rename-folder-confirm"></button>
    <p id="move-folder-merge-warning"></p><button id="move-folder-confirm"></button><p id="delete-folder-confirm-count"></p>
    <div id="new-folder-modal" class="modal-overlay"><input id="new-folder-name"><p id="new-folder-path-preview"></p></div>
    <div id="q-bulk-select-overlay"></div><p id="bulk-select-target-banner"></p><button id="bulk-select-move-button"></button><button data-select-all-view>Select all in view</button>
    <div id="q-bulk-select-chips"></div><span class="bulk-select-count"></span>
    <input id="bulk-move-target"><small id="folder-path-validation"></small><div class="card"><label><input id="q-group-by-kind" type="checkbox"></label>
    <div id="q-combined-folder-chips"></div><div class="chip-section"><div id="q-chip-group"></div>
    <div id="m-chip-group"></div><div id="d-chip-group"></div><div id="t-chip-group"></div></div></div>
    <div id="result-area"></div><select id="q-time-select"></select>
  </body>`, { url: "http://ptos.test/queries", runScripts: "outside-only" });
  const win = dom.window;
  let mobileWidth = mobile;
  let mediaListener = null;
  win.setTimeout = function () { return 0; };
  win.HTMLElement.prototype.scrollIntoView = function () {};
  win.RecordTable = function () {};
  win.TimePicker = function () { this.setTime = function () {}; this.reset = function () {}; };
  win.TimePicker.prototype.onSelectChange = function () {};
  win.TimePicker.prototype.getTime = function () { return ""; };
  win.TimePicker.prototype.getRange = function () { return null; };
  win.matchMedia = () => ({
    get matches() { return mobileWidth; },
    addEventListener: function (name, callback) { if (name === "change") mediaListener = callback; }
  });
  win.eval(fs.readFileSync(path.join(ROOT, "web_static", "js", "chips.js"), "utf8"));
  win.fetch = async (url, options) => {
    if (!options) return {json: async () => ({folders: [], unfiled: 0, suggested: [], html: "", catalog: {items: []}})};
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
  return { dom, win, setMobile: function (value) { mobileWidth = value; if (mediaListener) mediaListener(); } };
}

test("suggested prefixes render as Make folder actions, not folder filters", async () => {
  const { dom, win } = setup();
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

test("folder header toggles accessibly and closes after selecting a folder on mobile", () => {
  const { dom, win } = setup();
  win.document.querySelector("[data-folder-toggle] .folder-tree-heading").click();
  assert.equal(win.document.getElementById("q-folder-tree").classList.contains("open"), true);
  assert.equal(win.document.querySelector("[data-folder-toggle]").getAttribute("aria-expanded"), "true");
  win.QueriesController.onFolderSelect("finance/expenses");
  assert.equal(win.document.getElementById("q-folder-tree").classList.contains("open"), false);
  assert.match(win.document.getElementById("q-folder-tree-summary").textContent, /finance\/expenses \(1\)/);
  dom.window.close();
});

test("clicking the folder summary resets the active folder filter to All", () => {
  const { dom, win } = setup();
  const summary = win.document.getElementById("q-folder-tree-summary");
  const combined = win.document.getElementById("q-combined-folder-chips");
  const chips = win.document.getElementById("q-chip-group");
  assert.equal(summary.textContent, "All (3)");
  win.document.getElementById("q-folder-tree-panel").innerHTML =
    '<div class="folder-tree-node" data-folder="" data-folder-all onclick="onFolderSelect(\'\')"><span class="folder-tree-name">All</span></div>' +
    '<div class="folder-tree-node" data-folder="finance/expenses"><span class="folder-tree-name">finance/expenses</span></div>';
  win.document.querySelector("[data-folder='finance/expenses'] .folder-tree-name").click();
  assert.equal(combined.classList.contains("visible"), true);
  assert.match(combined.textContent, /finance_q/);
  assert.equal(chips.textContent, "finance_q");
  assert.equal(win.document.querySelector(".chip-section").classList.contains("d-none"), true);
  assert.match(summary.textContent, /finance\/expenses \(1\)/);
  assert.equal(win.location.search, "?folder=finance%2Fexpenses");
  summary.click();
  assert.equal(combined.classList.contains("visible"), false);
  assert.equal(win.document.querySelector(".chip-section").classList.contains("d-none"), false);
  assert.match(chips.textContent, /alpha_one/);
  assert.match(chips.textContent, /finance_q/);
  assert.equal(summary.textContent, "All (3)");
  assert.equal(summary.title, "Show all items");
  assert.equal(win.location.search, "");
  dom.window.close();
});

test("clicking the All row clears the selected folder query and result area", () => {
  const { dom, win } = setup();
  win.fetch = () => new Promise(() => {});
  win.document.getElementById("q-folder-tree-panel").innerHTML =
    '<div class="folder-tree-node" data-folder="" data-folder-all onclick="onFolderSelect(\'\')"><span class="folder-tree-name">All</span></div>' +
    '<div class="folder-tree-node" data-folder="finance/expenses"><span class="folder-tree-name">finance/expenses</span></div>';
  win.document.querySelector("[data-folder='finance/expenses'] .folder-tree-name").click();
  win.document.querySelector("#q-combined-folder-chips [data-name='finance_q']").click();
  assert.equal(win.QueriesController._qName(), "finance_q");
  win.document.getElementById("result-area").textContent = "old folder query result";
  win.document.querySelector("[data-folder=''] .folder-tree-name").click();
  assert.equal(win.QueriesController._qName(), null);
  assert.equal(win.document.getElementById("result-area").textContent, "");
  assert.equal(win.document.getElementById("q-combined-folder-chips").innerHTML, "");
  assert.match(win.document.getElementById("q-chip-group").textContent, /alpha_one/);
  assert.equal(win.location.search, "");
  dom.window.close();
});

test("folder panel starts open on desktop and can be collapsed", () => {
  const { dom, win } = setup(false);
  const tree = win.document.getElementById("q-folder-tree");
  assert.equal(tree.classList.contains("open"), false);
  assert.equal(tree.classList.contains("collapsed"), false);
  assert.equal(win.document.querySelector("[data-folder-toggle]").getAttribute("aria-expanded"), "true");
  win.QueriesController.toggleFolderTree();
  assert.equal(tree.classList.contains("open"), false);
  assert.equal(tree.classList.contains("collapsed"), true);
  assert.equal(win.document.querySelector("[data-folder-toggle]").getAttribute("aria-expanded"), "false");
  dom.window.close();
});

test("folder panel defaults come from CSS and breakpoint changes only sync aria state", () => {
  const { dom, win, setMobile } = setup(true);
  const tree = win.document.getElementById("q-folder-tree");
  const heading = win.document.querySelector("[data-folder-toggle]");
  assert.equal(tree.classList.contains("open"), false);
  assert.equal(tree.classList.contains("collapsed"), false);
  assert.equal(heading.getAttribute("aria-expanded"), "false");
  setMobile(false);
  assert.equal(heading.getAttribute("aria-expanded"), "true");
  assert.equal(tree.classList.contains("open"), false);
  assert.equal(tree.classList.contains("collapsed"), false);
  setMobile(true);
  assert.equal(heading.getAttribute("aria-expanded"), "false");
  dom.window.close();
});

test("folder heading toggles on Enter and Space", () => {
  const { dom, win } = setup();
  const heading = win.document.querySelector("[data-folder-toggle]");
  const enter = new win.KeyboardEvent("keydown", {key: "Enter", bubbles: true, cancelable: true});
  heading.dispatchEvent(enter);
  assert.equal(heading.getAttribute("aria-expanded"), "true");
  const space = new win.KeyboardEvent("keydown", {key: " ", bubbles: true, cancelable: true});
  heading.dispatchEvent(space);
  assert.equal(heading.getAttribute("aria-expanded"), "false");
  assert.equal(space.defaultPrevented, true);
  dom.window.close();
});

test("entering item selection closes the folder panel on mobile", () => {
  const { dom, win } = setup();
  win.QueriesController.toggleFolderTree();
  win.QueriesController.bulkSelectEnter();
  assert.equal(win.document.getElementById("q-folder-tree").classList.contains("open"), false);
  dom.window.close();
});

test("new folder flow validates a name, enters targeted selection, and posts one move", async () => {
  const { dom, win } = setup();
  win.QueriesController.showNewFolderModal();
  win.document.getElementById("new-folder-name").value = "finance/new";
  win.QueriesController.newFolderConfirm();
  assert.equal(win.document.getElementById("bulk-move-target").value, "finance/new");
  assert.equal(win.document.getElementById("bulk-select-target-banner").textContent, "Select items for finance/new");
  assert.equal(win.document.getElementById("bulk-select-move-button").textContent, "Move here");
  win.document.querySelector("[data-bulk-kind='queries']").click();
  win.QueriesController.bulkSelectMove();
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(win.requestCount, 1);
  assert.equal(win.lastRequest.url, "/api/queries/folders/move");
  assert.equal(win.lastRequest.body.folder, "finance/new");
  dom.window.close();
});

test("cancelling new folder makes no request and selecting an existing folder reuses it", () => {
  const { dom, win } = setup();
  win.QueriesController.showNewFolderModal();
  win.document.getElementById("new-folder-name").value = "finance/expenses";
  win.QueriesController.newFolderConfirm();
  assert.equal(win.lastRequest, undefined);
  assert.equal(win.document.getElementById("q-folder-tree-summary").textContent, "finance/expenses (1)");
  win.QueriesController.showNewFolderModal();
  win.QueriesController.newFolderCancel();
  assert.equal(win.lastRequest, undefined);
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
