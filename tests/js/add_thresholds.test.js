"use strict";

const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const ROOT = path.join(__dirname, "..", "..");
const source = fs.readFileSync(path.join(ROOT, "web_templates", "add.html"), "utf8");
const start = source.indexOf("var _thresholdTimer = null;");
const end = source.indexOf("// ── Save as Preset", start);
const thresholdScript = source.slice(start, end);

function setup() {
  const dom = new JSDOM(`<!doctype html><body>
    <form id="add-form"><input name="amount"></form>
    <div id="threshold-match-area" class="d-none"><div id="threshold-match-bars"></div></div>
  </body>`, {runScripts: "outside-only"});
  const win = dom.window;
  win.setTimeout = function (callback) { callback(); return 1; };
  win.clearTimeout = function () {};
  win._currentRecord = function () { return {amount: "20"}; };
  win.fetch = async () => ({json: async () => ({ok: true, matches: [
    {name: "unsafe_<img src=x>", raw: 90, target: 100, unit: "<svg>", direction: "max", agg: "sum", sum_field: "amount"},
    {name: "minimum", raw: 80, target: 100, unit: "items", direction: "min", agg: "sum", sum_field: "amount"},
    {name: "negative", raw: -150, target: 100, unit: "items", direction: "min", agg: "sum", sum_field: "amount"}
  ]})});
  win.eval(`function _thresholdEsc(s) { var node = document.createElement("div"); node.textContent = String(s == null ? "" : s); return node.innerHTML; }\n${thresholdScript}`);
  return {dom, win};
}

test("Add threshold preview renders escaped compact status bars", async () => {
  const {dom, win} = setup();
  win._checkThresholds();
  await new Promise(resolve => setTimeout(resolve, 0));
  const bars = win.document.querySelectorAll(".thr-bar-bg > .thr-bar-fill");
  assert.equal(bars.length, 3);
  assert.ok(bars[0].classList.contains("over"));
  assert.equal(bars[0].style.width, "100%");
  assert.ok(win.document.querySelector(".thr-status.over"));
  assert.match(win.document.querySelector(".thr-status.over").textContent, /WILL BE OVER/);
  assert.ok(bars[1].classList.contains("met"));
  assert.equal(bars[2].style.width, "0%");
  assert.equal(win.document.querySelectorAll("img, svg").length, 0);
  assert.match(win.document.querySelector(".thr-name").textContent, /<img src=x>/);
  assert.equal(win.document.querySelectorAll(".h-14, .h-full").length, 0);
  assert.equal(win.document.getElementById("threshold-match-area").classList.contains("d-none"), false);
  dom.window.close();
});
