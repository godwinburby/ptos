"use strict";

const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const ROOT = path.join(__dirname, "..", "..");
const navScript = fs.readFileSync(
  path.join(ROOT, "web_static", "js", "nav_chords.js"), "utf8"
);
const gestureStart = navScript.indexOf("(function initMobileDrawerEdgeSwipe()");
const gestureEnd = navScript.indexOf("\n// ── Keyboard Shortcuts", gestureStart);
assert.notEqual(gestureStart, -1, "mobile drawer gesture implementation exists");
assert.notEqual(gestureEnd, -1, "gesture implementation has a bounded testable section");
const gestureScript = navScript.slice(gestureStart, gestureEnd);

function setup({ mobile = true, width = 400 } = {}) {
  const dom = new JSDOM("<!doctype html><body><div id='more-menu' style='display:none'></div><main id='content'></main></body>", {
    url: "http://ptos.test",
    runScripts: "outside-only"
  });
  const win = dom.window;
  Object.defineProperty(win, "innerWidth", { value: width, configurable: true });
  const menu = win.document.getElementById("more-menu");
  win.matchMedia = () => ({ matches: mobile });
  win.toggleMoreMenu = () => {
    menu.style.display = menu.style.display === "none" ? "flex" : "none";
  };
  win.eval(gestureScript);
  return { dom, win, menu, content: win.document.getElementById("content") };
}

function dispatchTouch(win, target, type, points) {
  const event = new win.Event(type, { bubbles: true, cancelable: true });
  const property = type === "touchend" ? "changedTouches" : "touches";
  Object.defineProperty(event, property, { value: points });
  target.dispatchEvent(event);
}

function swipe(win, target, startX, endX, startY = 40, endY = 40) {
  dispatchTouch(win, target, "touchstart", [{ clientX: startX, clientY: startY }]);
  dispatchTouch(win, target, "touchend", [{ clientX: endX, clientY: endY }]);
}

test("opens drawer from anywhere in the left half of the mobile viewport", () => {
  const { dom, win, menu, content } = setup();
  swipe(win, content, 48, 140);
  assert.equal(menu.style.display, "flex");
  menu.style.display = "none";
  swipe(win, content, 190, 282);
  assert.equal(menu.style.display, "flex");
  menu.style.display = "none";
  swipe(win, content, 200, 292);
  assert.equal(menu.style.display, "flex");
  dom.window.close();
});

test("ignores starts inside Android Back edge and outside the left half", () => {
  const { dom, win, menu, content } = setup();
  swipe(win, content, 20, 140);
  assert.equal(menu.style.display, "none");
  swipe(win, content, 201, 293);
  assert.equal(menu.style.display, "none");
  dom.window.close();
});

test("rejects short, vertical and leftward movement", () => {
  const { dom, win, menu, content } = setup();
  swipe(win, content, 48, 110);
  assert.equal(menu.style.display, "none");
  swipe(win, content, 48, 150, 20, 100);
  assert.equal(menu.style.display, "none");
  swipe(win, content, 48, 10);
  assert.equal(menu.style.display, "none");
  dom.window.close();
});

test("does not intercept horizontally scrollable content", () => {
  const { dom, win, menu, content } = setup();
  const scroller = win.document.createElement("div");
  scroller.style.overflowX = "auto";
  Object.defineProperty(scroller, "scrollWidth", { value: 500 });
  Object.defineProperty(scroller, "clientWidth", { value: 100 });
  const child = win.document.createElement("span");
  scroller.appendChild(child);
  content.appendChild(scroller);
  swipe(win, child, 48, 150);
  assert.equal(menu.style.display, "none");
  dom.window.close();
});

test("allows edge swipes over controls but remains mobile-only", () => {
  const { dom, win, menu, content } = setup();
  const input = win.document.createElement("input");
  const button = win.document.createElement("button");
  const link = win.document.createElement("a");
  content.append(input, button, link);

  swipe(win, button, 48, 150);
  assert.equal(menu.style.display, "flex");
  menu.style.display = "none";

  swipe(win, link, 48, 150);
  assert.equal(menu.style.display, "flex");
  menu.style.display = "none";

  swipe(win, input, 48, 150);
  assert.equal(menu.style.display, "flex");
  dom.window.close();

  const desktop = setup({ mobile: false });
  swipe(desktop.win, desktop.content, 48, 150);
  assert.equal(desktop.menu.style.display, "none");
  desktop.dom.window.close();
});

test("does not toggle an already-open drawer and resets cancelled gestures", () => {
  const { dom, win, menu, content } = setup();
  menu.style.display = "flex";
  swipe(win, content, 48, 150);
  assert.equal(menu.style.display, "flex");

  menu.style.display = "none";
  dispatchTouch(win, content, "touchstart", [{ clientX: 48, clientY: 40 }]);
  dispatchTouch(win, content, "touchcancel", []);
  dispatchTouch(win, content, "touchend", [{ clientX: 150, clientY: 40 }]);
  assert.equal(menu.style.display, "none");
  dom.window.close();
});
