(function () {
  "use strict";

  function parse(id) {
    var node = document.getElementById(id);
    if (!node) return null;
    try { return JSON.parse(node.textContent || "null"); } catch (e) { return null; }
  }

  function params() { return new URLSearchParams(window.location.search); }
  function syncUrl(p, path) {
    var q = p.toString();
    var url = (path || window.location.pathname) + (q ? "?" + q : "");
    window.history.replaceState({}, "", url);
  }

  function setValue(body, key, value) {
    var lines = String(body || "").split(/\r?\n/).filter(function (line) {
      return !new RegExp("^\\s*" + key + "\\s*=").test(line);
    });
    if (value !== null && value !== undefined && value !== "") {
      lines.push(key + " = " + JSON.stringify(String(value)));
    }
    return lines.filter(Boolean).join("\n");
  }

  function boot() {
    var spec = parse("page-spec");
    var data = parse("page-data");
    var state = window.PTOS_PAGE || {};
    var host = document.getElementById("page-widget");
    var items = spec && Array.isArray(spec.items) ? spec.items : (spec ? [spec] : []);
    var values = Array.isArray(data) ? data : (data ? [data] : []);
    var handles = [];

    if (host && window.PtosWidgets) {
      if (!items.length && state.empty) {
        var empty = document.createElement("div");
        empty.className = "msg";
        empty.style.color = "var(--sub)";
        empty.textContent = state.empty;
        host.appendChild(empty);
      }
      items.forEach(function (item, index) {
        var mountEl = document.createElement("div");
        mountEl.className = "page-widget-item";
        host.appendChild(mountEl);
        handles.push(PtosWidgets.mount(mountEl, item.body, {
          data: values[index] || {},
          host: "page",
          interactive: item.interactive !== false,
          size: "full",
          context: state.context || null,
          error: state.error || null
        }));
      });
    }

    function mountTodoSections() {
      if (host && window.PtosTodoList &&
          typeof window.PtosTodoList.mount === "function") {
        window.PtosTodoList.mount(host);
      }
    }
    mountTodoSections();
    if (host && window.MutationObserver) {
      new window.MutationObserver(mountTodoSections).observe(
        host, { childList: true, subtree: true });
    }

    function refreshBodies(update, p, path) {
      items.forEach(function (item, index) {
        item.body = update(item.body, index);
        if (handles[index] && handles[index].setSpec) handles[index].setSpec(item.body);
      });
      syncUrl(p, path);
    }

    // Wire autocomplete after toolbar mount
    if (window.PtosTodoAutocomplete && typeof window.PtosTodoAutocomplete.wire === "function") {
      setTimeout(window.PtosTodoAutocomplete.wire, 50);
      if (state.todo) window.PtosTodoAutocomplete.rebuild(state.todo);
    }
    var todoToolbarEl = document.getElementById("page-widget-toolbar");
    if (todoToolbarEl && state.todo && window.PtosTodoToolbar) {
      window.PtosTodoToolbar.mount(todoToolbarEl, state.todo, function (changes) {
        var p = params();
        var savedViewActive = !!p.get("view") || !!changes.selected_view;
        Object.keys(changes).forEach(function (key) {
          var value = changes[key];
          if (key === "selected_view") {
            state.todo.selected_view = value || "";
            if (value) p.set("view", value); else p.delete("view");
            return;
          }
          if (key === "hide_routines") {
            state.todo.hide_routines = !!value;
            return;
          }
          if (key === "include_done") {
            state.todo.include_done = !!value;
            return;
          }
          if (key === "groupby") {
            if (!value || value === "timeline") {
              if (savedViewActive) p.set(key, "timeline"); else p.delete(key);
            } else p.set(key, value);
            state.todo.groupby = value || "timeline";
          } else if (key === "sort") {
            if (!value || value === "default") {
              if (savedViewActive) p.set(key, "default"); else p.delete(key);
            } else p.set(key, value);
            state.todo.sort = value || "default";
          } else if (key === "project" && !value) {
            if (savedViewActive || (changes.hide_routines === false && state.todo.hide_routines_config)) p.set(key, "");
            else p.delete(key);
            state.todo.filters.project = "";
          } else if (key === "attrs") {
            var attrsValue = value || {};
            Object.keys(state.todo.filters.attrs || {}).forEach(function (name) {
              if (!attrsValue[name]) p.delete("attr_" + name);
            });
            Object.keys(attrsValue).forEach(function (name) {
              if (attrsValue[name]) p.set("attr_" + name, attrsValue[name]);
            });
            state.todo.filters.attrs = attrsValue;
          } else {
            if (value) p.set(key, value);
            else if (savedViewActive) p.set(key, "");
            else p.delete(key);
            if (state.todo.filters && Object.prototype.hasOwnProperty.call(state.todo.filters, key)) {
              state.todo.filters[key] = value || "";
            }
          }
        });
        var bodyChanges = Object.assign({}, changes);
        if (Object.prototype.hasOwnProperty.call(bodyChanges, "selected_view")) {
          bodyChanges.name = bodyChanges.selected_view || null;
          delete bodyChanges.selected_view;
        }
        refreshBodies(function (body) {
          return window.PtosTodoController.updateBody(body, bodyChanges);
        }, p);
      });
    }

    var controls = document.querySelector("[data-page-controls]");
    if (!controls) return;
    var timeSelect = controls.querySelector("[data-page-time]");
    var custom = controls.querySelector("[data-page-custom-time]");
    var apply = controls.querySelector("[data-page-apply]");

    function setCustomMode() {
      if (custom && timeSelect) custom.dataset.mode = ["year", "month", "date", "range"].indexOf(timeSelect.value) >= 0 ? timeSelect.value : "";
    }

    function saveTime() {
      if (!timeSelect) return;
      var p = params();
      ["time", "custom_time", "from_date", "to_date"].forEach(function (key) { p.delete(key); });
      var value = timeSelect.value;
      var bodyTime = value;
      var from = "";
      var to = "";
      if (["year", "month", "date"].indexOf(value) >= 0) {
        var input = custom.querySelector(value === "year" ? "[data-page-year]" : value === "month" ? "[data-page-month-value]" : "[data-page-date]");
        if (!input || !input.value) { setCustomMode(); return; }
        bodyTime = input.value;
        p.set("time", value);
        p.set("custom_time", input.value);
      } else if (value === "range") {
        from = custom.querySelector("[data-page-from]").value;
        to = custom.querySelector("[data-page-to]").value;
        p.set("time", "range");
        if (from) p.set("from_date", from);
        if (to) p.set("to_date", to);
      } else if (value) {
        p.set("time", value);
      }
      refreshBodies(function (body) {
        body = setValue(body, "time", bodyTime);
        body = setValue(body, "from_date", from);
        return setValue(body, "to_date", to);
      }, p);
    }

    if (timeSelect) {
      setCustomMode();
      timeSelect.addEventListener("change", function () {
        setCustomMode();
        if (["year", "month", "date", "range"].indexOf(timeSelect.value) < 0) saveTime();
      });
    }
    if (apply) apply.addEventListener("click", saveTime);

    controls.querySelectorAll("[data-page-selector]").forEach(function (selector) {
      selector.addEventListener("change", function () {
        var p = params();
        var key = selector.getAttribute("data-page-selector") || "name";
        var pathPrefix = selector.getAttribute("data-page-path-prefix");
        if (pathPrefix) p.delete(key);
        else if (selector.value) p.set(key, selector.value); else p.delete(key);
        var value = selector.value === "__all__" ? "" : selector.value;
        var bodyKey = selector.getAttribute("data-page-body-key") || key;
        refreshBodies(function (body) { return setValue(body, bodyKey, value); }, p,
          pathPrefix ? pathPrefix + (value ? "/" + encodeURIComponent(value) : "") : null);
      });
    });

    controls.querySelectorAll("[data-page-month-shift]").forEach(function (button) {
      button.addEventListener("click", function () {
        var p = params();
        var ym = state.month || {};
        var date = new Date(Number(ym.year), Number(ym.month) - 1, 1);
        date.setMonth(date.getMonth() + Number(button.dataset.pageMonthShift));
        var month = String(date.getMonth() + 1).padStart(2, "0");
        var customMonth = date.getFullYear() + "-" + month;
        state.month = { year: date.getFullYear(), month: date.getMonth() + 1 };
        var monthLabel = controls.querySelector(".page-month-nav span");
        if (monthLabel) {
          monthLabel.textContent = date.toLocaleDateString(undefined, {
            month: "long",
            year: "numeric"
          });
        }
        if (state.monthParam === "custom_time") {
          p.set("time", "month");
          p.set("custom_time", customMonth);
          p.delete("from_date");
          p.delete("to_date");
          refreshBodies(function (body) {
            body = setValue(body, "time", customMonth);
            body = setValue(body, "from_date", "");
            return setValue(body, "to_date", "");
          }, p);
        } else {
          p.set("year", String(date.getFullYear()));
          p.set("month", String(date.getMonth() + 1));
          refreshBodies(function (body) { return setValue(body, "time", customMonth); }, p);
        }
      });
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();


// Calendar view and selected-date interactions are delegated from the page host
// because calendar payloads are refreshed/replaced by the widget host.
(function () {
  "use strict";
  function initCalendarControls() {
    var host = document.getElementById("page-widget");
    if (!host) return;
    var mobile = window.matchMedia && window.matchMedia("(max-width: 767px)").matches;
    var saved = "";
    try { saved = window.localStorage.getItem("ptos-calendar-view") || ""; } catch (e) {}
    var defaultView = mobile ? "schedule" : "month";
    function applyCalendarState(card, view) {
      card.setAttribute("data-calendar-view-active", view);
      card.querySelectorAll("[data-calendar-view]").forEach(function (button) {
        var active = button.getAttribute("data-calendar-view") === view;
        button.classList.toggle("active", active);
        button.setAttribute("aria-pressed", active ? "true" : "false");
      });
      card.querySelectorAll("[data-calendar-panel]").forEach(function (panel) {
        panel.hidden = panel.getAttribute("data-calendar-panel") !== view;
      });
      try { window.localStorage.setItem("ptos-calendar-view", view); } catch (e) {}
    }
    function initialise(root) {
      (root || host).querySelectorAll(".emb-calendar-card").forEach(function (card) {
        if (card.dataset.calendarReady) return;
        card.dataset.calendarReady = "1";
        applyCalendarState(card, saved || defaultView);
        var firstDate = card.querySelector(".emb-cal-month-day");
        if (firstDate) selectDate(card, firstDate.getAttribute("data-calendar-date"));
      });
    }
    function selectDate(card, iso) {
      if (!iso) return;
      var selected = card.querySelector("[data-calendar-selected]");
      if (!selected) return;
      var sections = selected.querySelectorAll("[data-calendar-date]");
      var found = false;
      sections.forEach(function (section) {
        var active = section.getAttribute("data-calendar-date") === iso;
        section.hidden = !active;
        if (active) found = true;
      });
      var empty = selected.querySelector(".emb-cal-selected-empty");
      if (empty) empty.hidden = found;
      card.querySelectorAll("[data-calendar-day]").forEach(function (cell) {
        var active = cell.getAttribute("data-calendar-date") === iso;
        cell.classList.toggle("expanded", active);
        if (active) cell.setAttribute("aria-current", "date");
        else cell.removeAttribute("aria-current");
      });
    }
    host.addEventListener("click", function (event) {
      var viewButton = event.target.closest("[data-calendar-view]");
      if (viewButton && host.contains(viewButton)) {
        var card = viewButton.closest(".emb-calendar-card");
        if (card) applyCalendarState(card, viewButton.getAttribute("data-calendar-view"));
        return;
      }
      var day = event.target.closest("[data-calendar-day]");
      if (day && host.contains(day)) {
        var dayCard = day.closest(".emb-calendar-card");
        if (dayCard) {
          selectDate(dayCard, day.getAttribute("data-calendar-date"));
          applyCalendarState(dayCard, "month");
        }
      }
    });
    host.addEventListener("keydown", function (event) {
      var day = event.target.closest && event.target.closest("[data-calendar-day]");
      if (day && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        var card = day.closest(".emb-calendar-card");
        if (card) {
          selectDate(card, day.getAttribute("data-calendar-date"));
          applyCalendarState(card, "month");
        }
      }
    });
    initialise(host);
    if (window.MutationObserver) {
      new MutationObserver(function () { initialise(host); }).observe(host, { childList: true, subtree: true });
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initCalendarControls);
  else initCalendarControls();
})();
