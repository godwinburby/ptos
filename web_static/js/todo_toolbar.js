(function () {
  "use strict";

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function option(value, label, selected) {
    return '<option value="' + esc(value) + '"' +
      (String(value) === String(selected) ? " selected" : "") + ">" +
      esc(label) + "</option>";
  }

  function attrValues(value) {
    if (value == null || value === "") return [];
    return (Array.isArray(value) ? value : [value]).filter(function (item) {
      return item != null && item !== "";
    });
  }

  function normalizeAttrs(attrs) {
    var result = {};
    Object.keys(attrs || {}).forEach(function (key) {
      var values = attrValues(attrs[key]);
      if (values.length) result[key] = values;
    });
    return result;
  }

  var GROUP_TABS = [
    ["timeline", "Timeline"], ["priority", "Priority"],
    ["project", "Project"], ["context", "Context"]
  ];

  function defaultPriorityLabels() {
    return { A: "Critical", B: "Important", C: "Moderate", D: "Low" };
  }

  function hasActiveFilters(filters, hideRoutines) {
    return Object.keys(filters || {}).some(function (key) {
      if (key === "attrs") return false;
      // "-routine" is the internal representation of the Hide routines
      // preference, not a user-selected filter.
      if (key === "project" && hideRoutines &&
          String(filters.project || "").toLowerCase() === "-routine") return false;
      return !!filters[key];
    }) || Object.keys((filters && filters.attrs) || {}).some(function (key) {
      return attrValues(filters.attrs[key]).length > 0;
    });
  }

  function currentChips(filters, hideRoutines) {
    var labels = {
      project: "Project", context: "Context", priority: "Priority",
      due: "Due", search: "Search", linked_to: "Linked", area: "Area"
    };
    var chips = Object.keys(labels).filter(function (key) {
      if (key === "project" && hideRoutines && String(filters.project).charAt(0) === "-") return false;
      return filters[key];
    }).map(function (key) {
      return '<button type="button" class="todo-shell-chip" data-todo-remove="' +
        key + '"><span>' + labels[key] + ': ' + esc(filters[key]) +
        '</span><b aria-hidden="true">×</b><span class="sr-only">Clear ' +
        labels[key] + ' filter</span></button>';
    }).join("");
    Object.keys(filters.attrs || {}).forEach(function (key) {
      if (key === "area" && filters.area) return;
      attrValues(filters.attrs[key]).forEach(function (value) {
        chips += '<button type="button" class="todo-shell-chip" ' +
          'data-todo-remove-attr="' + esc(key) + '"><span>' + esc(key) + ': ' +
          esc(value) + '</span><b aria-hidden="true">×</b>' +
          '<span class="sr-only">Clear ' + esc(key) + ' filter</span></button>';
      });
    });
    return chips;
  }

  function mount(root, state, onChange) {
    state = state || {};
    var filters = Object.assign({
      project: "", context: "", priority: "", due: "", search: "", linked_to: "", area: ""
    }, state.filters || {});
    // Remember the user's broad Hide routines preference while an explicit +routine
    // project filter temporarily overrides it.
    var restoreHideRoutinesAfterProjectClear = false;
    var attrOptions = normalizeAttrs(state.attrs);
    filters.attrs = normalizeAttrs((state.filters && state.filters.attrs) || {});
    if (filters.area && !filters.attrs.area) {
      filters.attrs.area = [filters.area];
    }
    var projects = state.projects || [];
    var contexts = state.contexts || [];
    var activeAttrKeys = Object.keys(filters.attrs);
    var attrKeys = Object.keys(attrOptions).concat(activeAttrKeys.filter(function (key) {
      return !(key in attrOptions);
    })).sort();
    function optionValues(key) {
      var values = (attrOptions[key] || []).slice();
      attrValues(filters.attrs[key]).concat(key === "area" ? attrValues(filters.area) : [])
        .forEach(function (value) {
          if (values.indexOf(value) < 0) values.push(value);
        });
      return values;
    }
    function selectedAttr(key) {
      if (key === "area" && filters.area) return filters.area;
      return attrValues(filters.attrs[key])[0] || "";
    }
    var views = state.views || {};
    var priLabels = Object.assign(defaultPriorityLabels(), state.priority_labels || {});
    var sortChoices = [
      ["default", "Default order"], ["reverse", "Reverse order"],
      ["most", "Most tasks first"], ["fewest", "Fewest tasks first"]
    ];
    var savedViewChoices = [['', 'Current filters']].concat(Object.keys(views).sort().map(function (name) {
      return [name, views[name].title || name.replace(/_/g, " ")];
    }));
    var activeViewLabel = state.selected_view
      ? ((views[state.selected_view] && views[state.selected_view].title) ||
        state.selected_view.replace(/_/g, " "))
      : "";

    root.innerHTML = '<div class="todo-shell-toolbar">' +
      '<button type="button" class="todo-mobile-add-toggle" data-todo-add-toggle aria-expanded="false" aria-controls="todo-mobile-add-panel">＋ Add a task</button>' +
      '<div class="todo-mobile-add-panel" id="todo-mobile-add-panel">' +
      '<form class="todo-shell-add" data-todo-add-form>' +
      '<label class="sr-only" for="todo-shell-add-input">Add a task</label>' +
      '<input id="todo-shell-add-input" type="text" data-todo-add-input ' +
      'placeholder="Add a task... (pri:a +Project @context due:tomorrow)">' +
      '<button type="submit" class="btn btn-primary">Add</button>' +
      '<button type="button" class="btn btn-ghost todo-shell-add-form" data-todo-form-add ' +
      'title="Form add (n)" aria-label="Open task form">+</button></form>' +
      '<div class="todo-shell-add-error" data-todo-add-error role="alert" hidden></div>' +
      '<div class="todo-shell-section-toggles">' +
      '<div class="chip-toggle-bar" data-qp-toggle role="button" tabindex="0" aria-expanded="false" style="cursor:pointer;font-size:12px;color:var(--sub);user-select:none;margin-top:6px;">' +
      '<span class="chip-toggle-arrow" style="display:inline-block;transition:transform .15s;">&#9654;</span> Quick pick</div>' +
      '<div class="add-chips" id="add-chips" data-qp-chips style="display:none;gap:6px;margin-top:6px;">' +
      '<div class="chip-group-card"><div class="chip-group-label">Due</div><div class="chip-row">' +
      '<button class="add-chip" data-token="due:today " data-qp-group="due">today</button>' +
      '<button class="add-chip" data-token="due:tomorrow " data-qp-group="due">tomorrow</button>' +
      '<button class="add-chip" data-token="due:this_week " data-qp-group="due">this week</button>' +
      '<button class="add-chip" data-token="due:next_week " data-qp-group="due">next week</button>' +
      '<button class="add-chip" data-token="due:this_month " data-qp-group="due">this month</button>' +
      '<button class="add-chip" data-token="due:next_month " data-qp-group="due">next month</button>' +
      '<button class="add-chip" data-token="__PICKER__:due:" data-qp-group="due" data-qp-picker="due">pick date...</button>' +
      '</div></div>' +
      '<div class="chip-group-card"><div class="chip-group-label">Priority</div><div class="chip-row">' +
      ["A", "B", "C", "D"].map(function (letter) {
        return '<button class="add-chip pri-chip pri-' + letter + '" data-token="(' + letter +
          ') " data-qp-group="pri">(' + letter + ') ' + esc(priLabels[letter] || letter) + '</button>';
      }).join("") +
      '</div></div>' +
      (state.projects && state.projects.length ? '<div class="chip-group-card full-width"><div class="chip-group-label">Projects</div><div class="chip-row">' +
      state.projects.map(function (p) {
        return '<button class="add-chip" data-token="' + p.replace(/"/g, '&quot;') + ' " data-qp-group="proj">' + p + '</button>';
      }).join("") + '</div></div>' : '') +
      (state.contexts && state.contexts.length ? '<div class="chip-group-card full-width"><div class="chip-group-label">Contexts</div><div class="chip-row">' +
      state.contexts.map(function (c) {
        return '<button class="add-chip" data-token="' + c.replace(/"/g, '&quot;') + ' " data-qp-group="ctx">' + c + '</button>';
      }).join("") + '</div></div>' : '') +
      attrKeys.map(function (key) {
        var values = optionValues(key);
        if (!values.length) return "";
        return '<div class="chip-group-card full-width"><div class="chip-group-label">' + esc(key) + '</div><div class="chip-row">' +
          values.map(function (value) {
            return '<button class="add-chip" data-token="' + esc(key + ':' + value + ' ') +
              '" data-qp-group="attr:' + esc(key) + '">' + esc(key + ':' + value) + '</button>';
          }).join("") + '</div></div>';
      }).join("") +
      '<div class="chip-group-card"><div class="chip-group-label">Threshold</div><div class="chip-row">' +
      '<button class="add-chip" data-token="t:today " data-qp-group="threshold">today</button>' +
      '<button class="add-chip" data-token="t:tomorrow " data-qp-group="threshold">tomorrow</button>' +
      '<button class="add-chip" data-token="t:this_week " data-qp-group="threshold">this week</button>' +
      '<button class="add-chip" data-token="t:this_month " data-qp-group="threshold">this month</button>' +
      '<button class="add-chip" data-token="__PICKER__:t:" data-qp-group="threshold" data-qp-picker="t">pick date...</button>' +
      '</div></div>' +
      '<div class="chip-group-card"><div class="chip-group-label">Repeat</div><div class="chip-row">' +
      '<button class="add-chip" data-token="rec:1d " data-qp-group="rec">daily</button>' +
      '<button class="add-chip" data-token="rec:1w " data-qp-group="rec">weekly</button>' +
      '<button class="add-chip" data-token="rec:1m " data-qp-group="rec">monthly</button>' +
      '<button class="add-chip" data-token="rec:1y " data-qp-group="rec">yearly</button>' +
      '</div></div>' +
      '</div>' +
      '<div class="chip-toggle-bar" data-saved-toggle role="button" tabindex="0" aria-expanded="false" style="cursor:pointer;font-size:12px;color:var(--sub);user-select:none;margin-top:6px;">' +
       '<span class="chip-toggle-arrow" style="display:inline-block;transition:transform .15s;">&#9654;</span> Saved views' +
       '<span data-todo-saved-name>' + (activeViewLabel ? ' &middot; ' + esc(activeViewLabel) : "") + '</span></div>' +
       '<div class="todo-shell-saved-panel" data-saved-panel style="display:none;gap:6px;margin-top:6px;">' +
       '<label class="todo-shell-field">Saved view<select data-todo-saved-view aria-label="Saved Todo view">' +
       savedViewChoices.map(function (entry) {
         return option(entry[0], entry[1], state.selected_view || "");
       }).join("") + '</select></label>' +
       '<button type="button" class="btn btn-ghost btn-sm" data-todo-save-view>Save view</button>' +
       '<button type="button" class="btn btn-ghost btn-sm" data-todo-update-view>Update view</button>' +
       '<button type="button" class="btn btn-ghost btn-sm" data-todo-delete-view>Delete view</button>' +
       '<span class="todo-shell-view-message" data-todo-view-message role="status" aria-live="polite"></span></div>' +
      '</div>' +
      '</div>' +
      '<div class="todo-shell-search-section">' +
      '<form class="todo-shell-search" data-todo-search-form role="search">' +
      '<label class="sr-only" for="todo-shell-search-input">Search tasks</label>' +
      '<input id="todo-shell-search-input" type="search" data-todo-search value="' +
      esc(filters.search) + '" placeholder="Search tasks; use +Project @context pri:A due:today * for wildcard">' +
      '<button type="submit" class="btn btn-primary btn-sm" data-search-submit aria-label="Search tasks" title="Search tasks"><span aria-hidden="true">⌕</span></button></form>' +
      '</div>' +
        '<div class="todo-shell-filter-row">' +
        '<div class="todo-shell-active" data-todo-active style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">' +
         currentChips(filters, state.hide_routines) +
        (hasActiveFilters(filters, state.hide_routines)
          ? '<button type="button" class="todo-shell-clear" data-todo-clear>Clear filters</button>' : "") +
        '</div>' +
         '</div>' +
      '<div class="groupby-bar todo-shell-groupby">' +
      '<div class="groupby-mobile-topline">' +
      '<button type="button" class="groupby-mobile-toggle" data-groupby-toggle aria-expanded="false" aria-controls="todo-groupby-options">' +
      '<span class="groupby-mobile-label">GROUP BY</span><strong data-groupby-current>' +
      (GROUP_TABS.filter(function (entry) { return entry[0] === (state.groupby || "timeline"); })[0] || GROUP_TABS[0])[1] +
      '</strong><span class="groupby-mobile-chevron" aria-hidden="true">▾</span></button>' +
      '<button type="button" class="groupby-sel" onclick="toggleSelectMode()" title="Select multiple tasks">☐ Select</button>' +
      '</div>' +
      '<div class="groupby-options-panel" id="todo-groupby-options">' +
      '<div class="groupby-tabs-panel" role="tablist" aria-label="Group tasks">' +
      GROUP_TABS.map(function (entry) {
        var active = (state.groupby || "timeline") === entry[0];
        return '<button type="button" class="groupby-btn' + (active ? " active" : "") +
          '" role="tab" aria-controls="page-widget" aria-selected="' +
          (active ? "true" : "false") + '" tabindex="' + (active ? "0" : "-1") +
          '" data-todo-groupby="' + entry[0] + '">' + entry[1] + '</button>';
      }).join("") + '</div>' +
      '<label class="groupby-sort-wrap"><span class="sr-only">Sort sections</span>' +
      '<select class="groupby-sort" data-todo-filter="sort" aria-label="Sort sections">' +
      sortChoices.map(function (entry) {
        return option(entry[0], entry[1], state.sort || "default");
      }).join("") + '</select></label>' +
      attrKeys.map(function (key) {
        var selected = selectedAttr(key);
        return '<label class="groupby-sort-wrap"><span class="sr-only">' + esc(key) + '</span>' +
          '<select class="groupby-sort" data-todo-attr-filter="' + esc(key) +
          '" aria-label="Filter by ' + esc(key) + '">' +
          option("", "All " + key, selected) +
          optionValues(key).map(function (value) {
            return option(value, value, selected);
          }).join("") + '</select></label>';
      }).join("") +
      '</div>' +
      '</div>';

    var listeners = [];
    function on(node, event, fn) {
      node.addEventListener(event, fn);
      listeners.push([node, event, fn]);
    }
    root.querySelectorAll("[data-todo-filter]").forEach(function (node) {
      on(node, "change", function () {
        var key = node.getAttribute("data-todo-filter");
        var changes = {};
        changes[key] = node.value;
        if (key === "sort") state.sort = node.value;
        else filters[key] = node.value;
        syncChrome();
        onChange(changes);
      });
    });
    root.querySelectorAll("[data-todo-attr-filter]").forEach(function (node) {
      on(node, "change", function () {
        var key = node.getAttribute("data-todo-attr-filter");
        var changes = { attrs: normalizeAttrs(Object.assign({}, filters.attrs)) };
        changes.attrs[key] = node.value ? [node.value] : [];
        changes.attrs = normalizeAttrs(changes.attrs);
        filters.attrs = changes.attrs;
        if (key === "area") {
          filters.area = node.value || "";
          changes.area = filters.area;
        }
        syncChrome();
        onChange(changes);
      });
    });
    var groupbyToggle = root.querySelector("[data-groupby-toggle]");
    var groupbyBar = root.querySelector(".todo-shell-groupby");
    var groupbyOptions = root.querySelector("#todo-groupby-options");
    function setGroupbyOpen(open) {
      if (!groupbyToggle || !groupbyBar) return;
      groupbyBar.classList.toggle("groupby-open", !!open);
      groupbyToggle.setAttribute("aria-expanded", open ? "true" : "false");
    }
    if (groupbyToggle) on(groupbyToggle, "click", function () {
      setGroupbyOpen(groupbyToggle.getAttribute("aria-expanded") !== "true");
    });
    root.querySelectorAll("[data-todo-groupby]").forEach(function (node) {
      on(node, "click", function () {
        state.groupby = node.getAttribute("data-todo-groupby");
        setGroupbyOpen(false);
        syncChrome();
        onChange({ groupby: state.groupby });
      });
    });
    if (groupbyOptions) {
      on(groupbyBar, "keydown", function (event) {
        var tabs = Array.prototype.slice.call(
          groupbyBar.querySelectorAll("[data-todo-groupby]"));
        var index = tabs.indexOf(document.activeElement);
        if (index < 0) return;
        var next = null;
        if (event.key === "ArrowRight") next = tabs[(index + 1) % tabs.length];
        else if (event.key === "ArrowLeft") next = tabs[(index - 1 + tabs.length) % tabs.length];
        else if (event.key === "Home") next = tabs[0];
        else if (event.key === "End") next = tabs[tabs.length - 1];
        if (!next) return;
        event.preventDefault();
        next.focus();
      });
    }
     var savedToggle = root.querySelector("[data-saved-toggle]");
     var savedPanel = root.querySelector("[data-saved-panel]");
     function setSavedOpen(open) {
       if (!savedToggle || !savedPanel) return;
       savedPanel.style.display = open ? "flex" : "none";
       savedToggle.setAttribute("aria-expanded", open ? "true" : "false");
       savedToggle.classList.toggle("open", open);
       var arrow = savedToggle.querySelector(".chip-toggle-arrow");
       if (arrow) arrow.style.transform = open ? "rotate(90deg)" : "";
     }
     function savedIsOpen() {
       return !!savedToggle && savedToggle.getAttribute("aria-expanded") === "true";
     }
     if (savedToggle) {
       try {
         if (window.localStorage.getItem("ptos.todo.savedOpen") === "1") setSavedOpen(true);
       } catch (e) {}
       on(savedToggle, "click", function () { setSavedOpen(!savedIsOpen()); });
       on(savedToggle, "keydown", function (event) {
         if (event.key === "Enter" || event.key === " ") {
           event.preventDefault();
           setSavedOpen(!savedIsOpen());
         }
       });
       on(savedPanel, "toggle", function () {});
     }
     if (savedPanel) {
       // persist on display change via MutationObserver-free: hook toggle via click already;
       // also persist when panel visibility changes
       var _orig = setSavedOpen;
     }
     // persist open state
     if (savedToggle) {
       savedToggle.addEventListener("click", function () {
         try { window.localStorage.setItem("ptos.todo.savedOpen", savedIsOpen() ? "1" : "0"); } catch (e) {}
       });
     }
    var searchInput = root.querySelector("[data-todo-search]");
    on(root.querySelector("[data-todo-search-form]"), "submit", function (event) {
      event.preventDefault();
      var raw = root.querySelector("[data-todo-search]").value.trim();
      var params = { attrs: {} };
      var reserved = { due: 1, t: 1, rec: 1, id: 1, links: 1, pri: 1, area: 1 };
      var search = raw.replace(/\+(\S+)/g, function (_, v) { params.project = v; return ''; })
                    .replace(/@(\S+)/g, function (_, v) { params.context = v; return ''; })
                    .replace(/\bdue:(\S+)/gi, function (_, v) { params.due = v; return ''; })
                    .replace(/\bpri:([A-Za-z])/gi, function (_, v) { params.priority = v.toUpperCase(); return ''; })
                    .replace(/\barea:(\S+)/gi, function (_, v) { params.area = v; return ''; })
                    .replace(/\b([a-z][a-z0-9_-]*):(\S+)/gi, function (match, key, value) {
                      if (reserved[String(key).toLowerCase()]) return match;
                      params.attrs[String(key).toLowerCase()] = value;
                      return '';
                    })
                    .trim();
      params.search = search;
      // Clear filter tokens from the search input — only the search term remains
      root.querySelector("[data-todo-search]").value = search;
      if (params.project !== undefined) {
        filters.project = params.project;
        // An explicit +routine inclusion overrides the broad Hide routines exclusion.
        if (state.hide_routines && String(params.project).toLowerCase() === "routine") {
          restoreHideRoutinesAfterProjectClear = true;
          state.hide_routines = false;
          params.hide_routines = false;
        }
      }
      if (params.context !== undefined) filters.context = params.context;
      if (params.priority !== undefined) filters.priority = params.priority;
      if (params.due !== undefined) filters.due = params.due;
      if (params.area !== undefined) {
        filters.area = params.area;
        filters.attrs.area = [params.area];
      }
      Object.keys(params.attrs).forEach(function (key) {
        filters.attrs[key] = [params.attrs[key]];
      });
      filters.search = search;
      syncChrome();
      onChange(params);
    });
    var toolbar = root.querySelector(".todo-shell-toolbar");
    var addToggle = root.querySelector("[data-todo-add-toggle]");
    var addInput = root.querySelector("[data-todo-add-input]");
    function setAddOpen(open, focusInput) {
      if (!toolbar || !addToggle) return;
      toolbar.classList.toggle("todo-add-open", !!open);
      addToggle.setAttribute("aria-expanded", open ? "true" : "false");
      if (focusInput && open && addInput) addInput.focus();
    }
    var addPanel = root.querySelector("#todo-mobile-add-panel");
    if (addToggle) on(addToggle, "click", function () {
      setAddOpen(!toolbar.classList.contains("todo-add-open"), true);
    });
    if (addPanel) {
      // Close only when focus leaves the entire Add Task panel, not when it
      // moves between the input, Quick pick, Saved views, or their controls.
      on(addPanel, "focusout", function (event) {
        if (!toolbar.classList.contains("todo-add-open")) return;
        if (event.relatedTarget && addPanel.contains(event.relatedTarget)) return;
        setAddOpen(false, false);
      });
      on(addPanel, "keydown", function (event) {
        if (event.key === "Escape" && toolbar.classList.contains("todo-add-open")) {
          event.preventDefault();
          setAddOpen(false, false);
          if (addToggle) addToggle.focus();
        }
      });
    }
    on(root.querySelector("[data-todo-add-form]"), "submit", function (event) {
      event.preventDefault();
      var input = root.querySelector("[data-todo-add-input]");
      var message = root.querySelector("[data-todo-add-error]");
      var text = input.value.trim();
      if (!text) { input.focus(); return; }
      Object.keys(filters.attrs).forEach(function (key) {
        var value = (filters.attrs[key] || [])[0];
        if (!value) return;
        var re = new RegExp("\\b" + key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ":\\S+", "i");
        if (!re.test(text)) text = text + " " + key + ":" + value;
      });
      var button = root.querySelector('[data-todo-add-form] [type="submit"]');
      button.disabled = true;
      message.hidden = true;
      fetch("/todo/add", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text })
      }).then(function (response) { return response.json(); }).then(function (result) {
        if (!result || !result.ok) {
          message.textContent = (result && result.error) || "Could not add task";
          message.hidden = false;
          setAddOpen(true, false);
          return;
        }
        input.value = "";
        setAddOpen(false, false);
        root.querySelectorAll("[data-qp-chips] .add-chip.selected").forEach(function (chip) {
          chip.classList.remove("selected");
        });
        onChange({});
      }).catch(function () {
        message.textContent = "Could not add task. Check your connection and try again.";
        message.hidden = false;
        setAddOpen(true, false);
      }).then(function () { button.disabled = false; });
    });
    on(root.querySelector("[data-todo-form-add]"), "click", function () {
      if (typeof window.openAdd === "function") window.openAdd();
    });
    var viewSelect = root.querySelector("[data-todo-saved-view]");
    function refreshViewButtons() {
      root.querySelector("[data-todo-update-view]").disabled = !state.selected_view;
      root.querySelector("[data-todo-delete-view]").disabled = !state.selected_view;
      var label = root.querySelector("[data-todo-saved-name]");
      if (label) {
        var name = state.selected_view;
        label.textContent = name
          ? " · " + ((views[name] && views[name].title) || name.replace(/_/g, " "))
          : "";
      }
    }
    function viewConfig() {
      var cfg = {};
      ["project", "context", "priority", "due", "search", "linked_to", "area"].forEach(function (key) {
        if (filters[key]) cfg[key] = filters[key];
      });
      var attrCfg = {};
      Object.keys(filters.attrs).forEach(function (key) {
        if (filters.attrs[key] && filters.attrs[key].length) {
          attrCfg[key] = filters.attrs[key];
        }
      });
      if (Object.keys(attrCfg).length) cfg.attrs = attrCfg;
      cfg.groupby = state.groupby || "timeline";
      cfg.sort = state.sort || "default";
      cfg.hide_routines = !!state.hide_routines;
      cfg.include_done = state.include_done !== false;
      return cfg;
    }
    function showViewMessage(text, isError) {
      var node = root.querySelector("[data-todo-view-message]");
      node.textContent = text;
      node.classList.toggle("error", !!isError);
    }
    function addViewOption(name) {
      var optionEl = Array.prototype.find.call(viewSelect.options, function (entry) {
        return entry.value === name;
      });
      if (!optionEl) {
        optionEl = document.createElement("option");
        optionEl.value = name;
        viewSelect.appendChild(optionEl);
      }
      optionEl.textContent = (views[name] && views[name].title) || name.replace(/_/g, " ");
      viewSelect.value = name;
    }
    function saveView(name) {
      var cfg = viewConfig();
      if (views[name]) {
        ["title", "limit", "add"].forEach(function (key) {
          if (Object.prototype.hasOwnProperty.call(views[name], key)) cfg[key] = views[name][key];
        });
      }
      fetch("/api/query-builder/todo", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name, cfg: cfg })
      }).then(function (response) { return response.json(); }).then(function (result) {
        if (!result || !result.ok) {
          showViewMessage((result && result.error) || "Could not save view", true);
          return;
        }
        views[name] = cfg;
        state.selected_view = name;
        addViewOption(name);
        refreshViewButtons();
        showViewMessage("Saved", false);
        onChange({ selected_view: name });
      }).catch(function () { showViewMessage("Could not save view", true); });
    }
    on(viewSelect, "change", function () {
      var name = viewSelect.value;
      state.selected_view = name;
      state.include_done = name && views[name] && views[name].include_done === false ? false : true;
      var cfg = views[name] || {};
      ["project", "context", "priority", "due", "search", "linked_to", "area"].forEach(function (key) {
        filters[key] = cfg[key] || "";
      });
      filters.attrs = normalizeAttrs(cfg.attrs || {});
      if (filters.area && !filters.attrs.area) filters.attrs.area = [filters.area];
      state.groupby = cfg.groupby || "timeline";
      state.sort = cfg.sort || "default";
      state.hide_routines = !!cfg.hide_routines;
      refreshViewButtons();
      syncChrome();
      var changes = { selected_view: name };
      ["project", "context", "priority", "due", "search", "linked_to", "area"].forEach(function (key) {
        changes[key] = filters[key];
      });
      changes.attrs = filters.attrs;
      changes.groupby = state.groupby;
      changes.sort = state.sort;
      changes.hide_routines = state.hide_routines;
      changes.include_done = state.include_done;
      onChange(changes);
    });
    on(root.querySelector("[data-todo-save-view]"), "click", function () {
      var suggested = state.selected_view || "";
      var name = window.prompt("Name this Todo view (lowercase letters, numbers, underscores):", suggested);
      if (name == null) return;
      name = name.trim().toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/^_+|_+$/g, "");
      if (!name) { showViewMessage("Enter a valid view name", true); return; }
      saveView(name);
    });
    on(root.querySelector("[data-todo-update-view]"), "click", function () {
      if (state.selected_view) saveView(state.selected_view);
    });
    on(root.querySelector("[data-todo-delete-view]"), "click", function () {
      var name = state.selected_view;
      if (!name || !window.confirm("Delete saved Todo view '" + name + "'?")) return;
      fetch("/api/query-builder/todo", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name, action: "delete" })
      }).then(function (response) { return response.json(); }).then(function (result) {
        if (!result || !result.ok) {
          showViewMessage((result && result.error) || "Could not delete view", true);
          return;
        }
        delete views[name];
        Array.prototype.forEach.call(viewSelect.options, function (entry) {
          if (entry.value === name) entry.remove();
        });
        viewSelect.value = "";
        state.selected_view = "";
        refreshViewButtons();
        showViewMessage("Deleted", false);
        onChange({ selected_view: "" });
      }).catch(function () { showViewMessage("Could not delete view", true); });
    });
    refreshViewButtons();
    // Quick-pick chips: open on add-input focus, toggle bar, close on blur
    var qpToggle = root.querySelector("[data-qp-toggle]");
    var qpChips = root.querySelector("[data-qp-chips]");
    var addInput = root.querySelector("[data-todo-add-input]");
    var addForm = root.querySelector("[data-todo-add-form]");
    function setQpOpen(open) {
      if (!qpToggle || !qpChips) return;
      qpChips.style.display = open ? "grid" : "none";
      qpToggle.setAttribute("aria-expanded", open ? "true" : "false");
      qpToggle.classList.toggle("open", open);
      var arrow = qpToggle.querySelector(".chip-toggle-arrow");
      if (arrow) arrow.style.transform = open ? "rotate(90deg)" : "";
    }
    function qpIsOpen() {
      return !!qpToggle && qpToggle.getAttribute("aria-expanded") === "true";
    }
    function focusStaysInQuickPick(node) {
      if (!node) return false;
      if (addForm && (addForm === node || addForm.contains(node))) return true;
      if (qpToggle && qpToggle.contains(node)) return true;
      return !!(qpChips && qpChips.contains(node));
    }
    if (qpToggle) {
      on(qpToggle, "click", function () { setQpOpen(!qpIsOpen()); });
      on(qpToggle, "keydown", function (event) {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          setQpOpen(!qpIsOpen());
        }
      });
    }
    var qpBlurTimer = null;
    if (addInput) {
      on(addInput, "focus", function () {
        if (qpBlurTimer) { clearTimeout(qpBlurTimer); qpBlurTimer = null; }
        setQpOpen(true);
      });
      on(addInput, "blur", function () {
        qpBlurTimer = setTimeout(function () {
          qpBlurTimer = null;
          if (focusStaysInQuickPick(document.activeElement)) return;
          setQpOpen(false);
        }, 200);
      });
    }
    if (qpChips) {
      on(qpChips, "click", function (e) {
        var chip = e.target && e.target.closest && e.target.closest(".add-chip");
        if (!chip || !qpChips.contains(chip)) return;
        var picker = chip.getAttribute("data-qp-picker");
        if (picker) {
          if (window.PtosTodoPopups && window.PtosTodoPopups.pickAddDate) {
            window.PtosTodoPopups.pickAddDate(picker);
          }
          return;
        }
        var group = chip.getAttribute("data-qp-group");
        var token = chip.getAttribute("data-token") || "";
        var input = root.querySelector("[data-todo-add-input]");
        if (!input) return;
        var text = input.value;
        var bare = token.trim();
        var wasSelected = chip.classList.contains("selected");
        if (group === "pri") {
          qpChips.querySelectorAll(".pri-chip").forEach(function (c) {
            var t = (c.getAttribute("data-token") || "").trim();
            if (!t) return;
            text = text.replace(new RegExp(t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\s*", "g"), "");
          });
          if (!wasSelected) text = token + text.replace(/^\s+/, "");
        } else if (group === "due" || group === "threshold") {
          var prefix = group === "threshold" ? "t:" : "due:";
          text = text.replace(new RegExp(prefix.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\S*\\s*", "gi"), "");
          text = text.trimEnd() + " " + token;
        } else if (group === "rec") {
          text = text.replace(/rec:\\S+\\s*/gi, "");
          text = text.trimEnd() + " " + token;
        } else if (group.indexOf("attr:") === 0) {
          var attrKey = group.substring(5);
          text = text.replace(new RegExp("\\b" + attrKey.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ":\\S+\\s*", "gi"), "");
          text = text.trimEnd() + " " + token;
        } else if (text.indexOf(bare) !== -1) {
          text = text.replace(new RegExp(bare.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\s*"), "");
        } else {
          text = text.trimEnd() + " " + token;
        }
        input.value = text.replace(/^\s+/, "");
        // Mutual exclusivity: clear selected from siblings in same group
        if (group === "pri" || group === "due" || group === "threshold" || group === "rec" || group.indexOf("attr:") === 0) {
          qpChips.querySelectorAll(".add-chip[data-qp-group='" + group + "']").forEach(function (c) {
            c.classList.remove("selected");
          });
          if (!wasSelected) {
            chip.classList.add("selected");
          }
        } else {
          chip.classList.toggle("selected");
        }
        input.focus();
      });
    }

     on(root.querySelector("[data-todo-active]"), "click", function (event) {
      var remove = event.target.closest && event.target.closest("[data-todo-remove]");
      if (remove) {
        var key = remove.getAttribute("data-todo-remove");
        var wasExclusion = String(filters[key] || "").charAt(0) === "-";
        var wasExplicitRoutine = key === "project" && String(filters.project || "").toLowerCase() === "routine";
        var changes = {}; changes[key] = ""; filters[key] = "";
        if (key === "area") {
          var areaAttrs = Object.assign({}, filters.attrs);
          delete areaAttrs.area;
          filters.attrs = areaAttrs;
          changes.attrs = areaAttrs;
        }
        if (key === "project" && wasExclusion) {
          restoreHideRoutinesAfterProjectClear = false;
        } else if (wasExplicitRoutine && restoreHideRoutinesAfterProjectClear) {
          state.hide_routines = true;
          filters.project = "-routine";
          changes.project = "-routine";
           restoreHideRoutinesAfterProjectClear = false;
        }
        syncChrome();
        onChange(changes);
        return;
      }
      var removeAttr = event.target.closest && event.target.closest("[data-todo-remove-attr]");
      if (removeAttr) {
        var attrKey = removeAttr.getAttribute("data-todo-remove-attr");
        var attrChanges = { attrs: normalizeAttrs(Object.assign({}, filters.attrs)) };
        delete attrChanges.attrs[attrKey];
        filters.attrs = attrChanges.attrs;
        if (attrKey === "area" && filters.area) {
          filters.area = "";
          attrChanges.area = "";
        }
        syncChrome();
        onChange(attrChanges);
        return;
      }
      if (event.target.closest && event.target.closest("[data-todo-show-routines]")) {
        state.hide_routines = false;
        filters.project = "";
        syncChrome();
        onChange({ project: "", hide_routines: false });
        return;
      }
      if (event.target.closest && event.target.closest("[data-todo-clear]")) {
        Object.keys(filters).forEach(function (key) {
          if (key !== "attrs") filters[key] = "";
        });
        filters.attrs = {};
        if (restoreHideRoutinesAfterProjectClear) state.hide_routines = true;
        restoreHideRoutinesAfterProjectClear = false;
        filters.project = state.hide_routines ? "-routine" : "";
        syncChrome();
        onChange({ project: filters.project, context: "", priority: "", due: "", search: "",
          linked_to: "", area: "", attrs: {}, hide_routines: state.hide_routines });
      }
    });

    function syncChrome() {
      var active = root.querySelector("[data-todo-active]");
      active.innerHTML = currentChips(filters, state.hide_routines) +
        (hasActiveFilters(filters, state.hide_routines)
          ? '<button type="button" class="todo-shell-clear" data-todo-clear>Clear filters</button>' : "");
      var groupLabel = root.querySelector("[data-groupby-current]");
      if (groupLabel) {
        var selectedGroup = GROUP_TABS.filter(function (entry) { return entry[0] === (state.groupby || "timeline"); })[0];
        groupLabel.textContent = selectedGroup ? selectedGroup[1] : "Timeline";
      }
      root.querySelectorAll("[data-todo-filter]").forEach(function (node) {
        var key = node.getAttribute("data-todo-filter");
        var value = key === "sort" ? (state.sort || "default") : (filters[key] || "");
        if (node.value !== value) node.value = value;
      });
      root.querySelectorAll("[data-todo-attr-filter]").forEach(function (node) {
        var key = node.getAttribute("data-todo-attr-filter");
        var value = selectedAttr(key);
        if (node.value !== value) node.value = value;
      });
      var activeGroup = state.groupby || "timeline";
      root.querySelectorAll("[data-todo-groupby]").forEach(function (node) {
        var selected = node.getAttribute("data-todo-groupby") === activeGroup;
        node.classList.toggle("active", selected);
        node.setAttribute("aria-selected", selected ? "true" : "false");
        node.tabIndex = selected ? 0 : -1;
      });
      var searchInput = root.querySelector("[data-todo-search]");
      if (searchInput && searchInput !== document.activeElement) {
        searchInput.value = filters.search || "";
      }
     }
    return { destroy: function () {
      listeners.forEach(function (entry) {
        entry[0].removeEventListener(entry[1], entry[2]);
      });
    }};
  }

  window.PtosTodoToolbar = { mount: mount };
})();
