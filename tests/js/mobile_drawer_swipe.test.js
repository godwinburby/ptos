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
  const dom = new JSDOM(
    "<!doctype html><body>" +
      "<div id='more-menu' style='display:none'>" +
        "<div class='more-menu-overlay'></div>" +
        "<div class='more-menu-content' id='drawer'><button id='drawer-button'>Link</button></div>" +
      "</div><main id='content'></main></body>",
    { url: "http://ptos.test", runScripts: "outside-only" }
  );
  const win = dom.window;
  Object.defineProperty(win, "innerWidth", { value: width, configurable: true });
  const menu = win.document.getElementById("more-menu");
  win.matchMedia = () => ({ matches: mobile });
  win.toggleMoreMenu = () => {
    menu.style.display = menu.style.display === "none" ? "flex" : "none";
  };
  win.eval(gestureScript);
  return {
    dom, win, menu,
    drawer: win.document.getElementById("drawer"),
    drawerButton: win.document.getElementById("drawer-button"),
    content: win.document.getElementById("content")
  };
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

test("ignores starts inside Android Back edge and outside the left half when opening", () => {
  const { dom, win, menu, content } = setup();
  swipe(win, content, 20, 140);
  assert.equal(menu.style.display, "none");
  swipe(win, content, 201, 293);
  assert.equal(menu.style.display, "none");
  dom.window.close();
});

test("closes drawer with a leftward swipe starting inside its panel", () => {
  const { dom, win, menu, drawer, drawerButton } = setup();
  menu.style.display = "flex";
  swipe(win, drawer, 180, 80);
  assert.equal(menu.style.display, "none");

  menu.style.display = "flex";
  swipe(win, drawerButton, 180, 80);
  assert.equal(menu.style.display, "none");
  dom.window.close();
});

test("does not close drawer for rightward, outside-panel or edge-origin swipes", () => {
  const { dom, win, menu, drawer, content } = setup();
  menu.style.display = "flex";
  swipe(win, drawer, 180, 280);
  assert.equal(menu.style.display, "flex");
  swipe(win, content, 180, 80);
  assert.equal(menu.style.display, "flex");
  swipe(win, drawer, 20, -80);
  assert.equal(menu.style.display, "flex");
  dom.window.close();
});

test("rejects short, vertical and wrong-direction movement", () => {
  const { dom, win, menu, content, drawer } = setup();
  swipe(win, content, 48, 110);
  assert.equal(menu.style.display, "none");
  swipe(win, content, 48, 150, 20, 100);
  assert.equal(menu.style.display, "none");

  menu.style.display = "flex";
  swipe(win, drawer, 180, 120);
  assert.equal(menu.style.display, "flex");
  swipe(win, drawer, 180, 80, 20, 100);
  assert.equal(menu.style.display, "flex");
  dom.window.close();
});

test("does not intercept horizontally scrollable content in either drawer state", () => {
  const { dom, win, menu, content, drawer } = setup();
  const scroller = win.document.createElement("div");
  scroller.style.overflowX = "auto";
  Object.defineProperty(scroller, "scrollWidth", { value: 500 });
  Object.defineProperty(scroller, "clientWidth", { value: 100 });
  const child = win.document.createElement("span");
  scroller.appendChild(child);
  content.appendChild(scroller);
  swipe(win, child, 48, 150);
  assert.equal(menu.style.display, "none");

  const drawerScroller = scroller.cloneNode(true);
  Object.defineProperty(drawerScroller, "scrollWidth", { value: 500 });
  Object.defineProperty(drawerScroller, "clientWidth", { value: 100 });
  drawer.appendChild(drawerScroller);
  menu.style.display = "flex";
  swipe(win, drawerScroller.firstChild, 180, 80);
  assert.equal(menu.style.display, "flex");
  dom.window.close();
});

test("allows swipes over drawer controls and remains mobile-only", () => {
  const { dom, win, menu, drawerButton } = setup();
  menu.style.display = "flex";
  swipe(win, drawerButton, 180, 80);
  assert.equal(menu.style.display, "none");
  dom.window.close();

  const desktop = setup({ mobile: false });
  swipe(desktop.win, desktop.content, 48, 150);
  assert.equal(desktop.menu.style.display, "none");
  desktop.menu.style.display = "flex";
  swipe(desktop.win, desktop.drawer, 180, 80);
  assert.equal(desktop.menu.style.display, "flex");
  desktop.dom.window.close();
});

test("resets cancelled gestures for opening and closing", () => {
  const { dom, win, menu, content, drawer } = setup();
  dispatchTouch(win, content, "touchstart", [{ clientX: 48, clientY: 40 }]);
  dispatchTouch(win, content, "touchcancel", []);
  dispatchTouch(win, content, "touchend", [{ clientX: 150, clientY: 40 }]);
  assert.equal(menu.style.display, "none");

  menu.style.display = "flex";
  dispatchTouch(win, drawer, "touchstart", [{ clientX: 180, clientY: 40 }]);
  dispatchTouch(win, drawer, "touchcancel", []);
  dispatchTouch(win, drawer, "touchend", [{ clientX: 80, clientY: 40 }]);
  assert.equal(menu.style.display, "flex");
  dom.window.close();
});
