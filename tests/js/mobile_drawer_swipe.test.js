"use strict";

const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const ROOT = path.join(__dirname, "..", "..");
const navScript = fs.readFileSync(path.join(ROOT, "web_static", "js", "nav_chords.js"), "utf8");
const gestureStart = navScript.indexOf("(function initMobileDrawerGlobalSwipe()");
const gestureEnd = navScript.indexOf("\n// ── Keyboard Shortcuts", gestureStart);
assert.notEqual(gestureStart, -1);
assert.notEqual(gestureEnd, -1);
const gestureScript = navScript.slice(gestureStart, gestureEnd);

function setup({ mobile = true } = {}) {
  const dom = new JSDOM("<!doctype html><body><div id=\"more-menu\" style=\"display:none\"><div class=\"more-menu-content\" id=\"drawer\"><button id=\"drawer-button\">Link</button></div></div><main id=\"content\"></main></body>", { url: "http://ptos.test", runScripts: "outside-only" });
  const win = dom.window;
  const menu = win.document.getElementById("more-menu");
  win.matchMedia = () => ({ matches: mobile });
  win.toggleMoreMenu = () => { menu.style.display = menu.style.display === "none" ? "flex" : "none"; };
  win.eval(gestureScript);
  return { dom, win, menu, drawer: win.document.getElementById("drawer"), content: win.document.getElementById("content") };
}

function dispatchTouch(win, target, type, points) {
  const event = new win.Event(type, { bubbles: true, cancelable: true });
  Object.defineProperty(event, type === "touchend" ? "changedTouches" : "touches", { value: points });
  target.dispatchEvent(event);
}
function swipe(win, target, startX, endX, startY = 40, endY = 40) {
  dispatchTouch(win, target, "touchstart", [{ clientX: startX, clientY: startY }]);
  dispatchTouch(win, target, "touchend", [{ clientX: endX, clientY: endY }]);
}

test("opens from anywhere across the viewport, including screen edges", () => {
  const { dom, win, menu, content } = setup();
  for (const start of [2, 190, 298]) {
    swipe(win, content, start, start + 100);
    assert.equal(menu.style.display, "flex");
    menu.style.display = "none";
  }
  dom.window.close();
});

test("closes from anywhere across the viewport, including outside the drawer", () => {
  const { dom, win, menu, content } = setup();
  for (const start of [102, 200, 398]) {
    menu.style.display = "flex";
    swipe(win, content, start, start - 100);
    assert.equal(menu.style.display, "none");
  }
  dom.window.close();
});

test("ignores wrong directions, short and predominantly vertical gestures", () => {
  const { dom, win, menu, content } = setup();
  swipe(win, content, 150, 50);
  assert.equal(menu.style.display, "none");
  swipe(win, content, 150, 229);
  assert.equal(menu.style.display, "none");
  swipe(win, content, 150, 250);
  assert.equal(menu.style.display, "flex");
  menu.style.display = "none";
  swipe(win, content, 100, 170);
  assert.equal(menu.style.display, "none");
  swipe(win, content, 100, 220, 10, 100);
  assert.equal(menu.style.display, "none");
  dom.window.close();
});

test("preserves horizontal scrollers and native interactive controls", () => {
  const { dom, win, menu, content } = setup();
  const scroller = win.document.createElement("div");
  scroller.style.overflowX = "auto";
  Object.defineProperty(scroller, "scrollWidth", { value: 500 });
  Object.defineProperty(scroller, "clientWidth", { value: 100 });
  const child = win.document.createElement("span");
  scroller.appendChild(child); content.appendChild(scroller);
  swipe(win, child, 40, 150);
  assert.equal(menu.style.display, "none");
  for (const tag of ["input", "textarea", "select"]) {
    const control = win.document.createElement(tag);
    content.appendChild(control);
    swipe(win, control, 40, 150);
    assert.equal(menu.style.display, "none");
  }
  dom.window.close();
});

test("remains mobile-only and resets cancelled gestures", () => {
  const desktop = setup({ mobile: false });
  swipe(desktop.win, desktop.content, 40, 150);
  assert.equal(desktop.menu.style.display, "none");
  desktop.dom.window.close();
  const { dom, win, menu, content } = setup();
  dispatchTouch(win, content, "touchstart", [{ clientX: 40, clientY: 40 }]);
  dispatchTouch(win, content, "touchcancel", []);
  dispatchTouch(win, content, "touchend", [{ clientX: 150, clientY: 40 }]);
  assert.equal(menu.style.display, "none");
  dom.window.close();
});
