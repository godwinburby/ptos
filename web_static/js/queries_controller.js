// Queries controller — owns chip groups, folder management, TimePicker,
// RecordTable, runQuery and clearOut.
window.QueriesController = (function () {
  var _qNames = [];
  var _mNames = [];
  var _dNames = [];
  var _tNames = [];
  var _fieldTypes = {};
  var _yearMin = 2000;
  var _yearMax = 2100;
  var _catalog = [];
  var _folderData = {folders: [], unfiled: 0, suggested: []};
  var _folder = "";
  var _search = "";
  var _selected = [];
  var _renameMergeArmed = false;
  var _newFolderTarget = false;

  var _qKind = null;
  var _qName = null;
  var tp = null;
  var _rt = null;

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function jsArg(s) {
    return esc(s).replace(/'/g, "\\'");
  }

  function _folderFor(kind, name) {
    for (var i = 0; i < _catalog.length; i++) {
      var it = _catalog[i];
      if (it.kind === kind && it.name === name) {
        return it.folder_source === "explicit" ? (it.folder || "") : "";
      }
    }
    return "";
  }

  function _itemsFor(kind, names) {
    var out = [];
    for (var i = 0; i < names.length; i++) {
      var name = names[i];
      var folder = _folderFor(kind, name);
      if (!_newFolderTarget) {
        if (_folder === "unfiled") {
          if (folder) continue;
        } else if (_folder) {
          if (folder !== _folder && folder.indexOf(_folder + "/") !== 0) continue;
        }
      }
      if (_search && name.toLowerCase().indexOf(_search) === -1) continue;
      out.push(name);
    }
    return out;
  }

  function _flattenFolders(nodes, out) {
    out = out || [];
    (nodes || []).forEach(function (node) {
      out.push(node);
      _flattenFolders(node.children, out);
    });
    return out;
  }

  function _renderFolderStrip() {
    var suggestions = document.getElementById("q-folder-suggestions");
    if (suggestions) {
      suggestions.innerHTML = (_folderData.suggested || []).map(function (node) {
        return '<div class="folder-suggestion">Suggested: <strong>' + esc(node.path) +
          ' (' + node.count + ')</strong> <button type="button" class="btn btn-link" data-make-folder="' +
          esc(node.path) + '">Make folder</button></div>';
      }).join("");
    }
    _syncFolderTreeActive();
    _updateFolderSummary();
  }

  function _updateFolderSummary() {
    var label = _folder === "unfiled" ? "Unfiled" : (_folder || "All");
    var count = 0;
    [["queries", _qNames], ["metrics", _mNames], ["dashboards", _dNames],
     ["thresholds", _tNames]].forEach(function (pair) {
      count += _itemsFor(pair[0], pair[1]).length;
    });
    var summary = document.getElementById("q-folder-tree-summary");
    if (summary) { summary.textContent = label + " (" + count + ")"; summary.title = "Show all items"; }
    var actionable = !!_folder && _folder !== "unfiled" &&
      !(_folderData.suggested || []).some(function (item) { return item.path === _folder; });
    ["folder-rename-action", "folder-move-action", "folder-clear-action"].forEach(function (id) {
      var button = document.getElementById(id);
      if (button) { button.disabled = !actionable; button.title = actionable ? "" : "Select a saved folder first"; }
    });
  }

  function _replaceActiveFolder(from, to) {
    if (_folder === from || _folder.indexOf(from + "/") === 0) {
      onFolderSelect(to + _folder.slice(from.length));
    }
  }

  function _isMobile() {
    return !!(window.matchMedia && window.matchMedia("(max-width: 767px)").matches);
  }

  function _syncFolderTreeActive() {
    var tree = document.getElementById("q-folder-tree");
    if (!tree) return;
    tree.querySelectorAll("[data-folder]").forEach(function (el) {
      el.classList.toggle("folder-tree-active", el.getAttribute("data-folder") === _folder);
    });
  }

  function _showMessage(text) {
    var el = document.getElementById("q-folder-message");
    if (el) el.textContent = text || "";
  }

  function _request(url, body, done) {
    fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body)
    }).then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.errors && d.errors.length) _showMessage(d.errors.join("; "));
        if (d.ok === false && !d.needs_merge) {
          _showMessage(d.error || "Folder operation failed");
          return;
        }
        done(d);
      })
      .catch(function (e) { _showMessage(String(e)); });
  }

  function init(cfg) {
    cfg = cfg || {};
    _qNames = cfg.queries || [];
    _mNames = cfg.metrics || [];
    _dNames = cfg.dashboards || [];
    _tNames = cfg.thresholds || [];
    _fieldTypes = cfg.fieldTypes || {};
    _catalog = (cfg.catalog && cfg.catalog.items) ? cfg.catalog.items : [];
    _folderData = cfg.folders && Array.isArray(cfg.folders.folders) ? cfg.folders :
      {folders: [], unfiled: cfg.unfiled_count || 0, suggested: []};
    _yearMin = (cfg.yearRange && cfg.yearRange[0]) || 2000;
    _yearMax = (cfg.yearRange && cfg.yearRange[cfg.yearRange.length - 1]) || 2100;

    _rt = new RecordTable({
      containerId: "result-area",
      enableBulk: true,
      fieldTypes: _fieldTypes,
      exportName: "query_results",
      onRefresh: function () { runQuery(); }
    });

    tp = new TimePicker({
      prefix: "q-",
      yearMin: _yearMin,
      yearMax: _yearMax,
      onChange: function (code) { if (_qName) runQuery(); }
    });

    (function () {
      var params = new URLSearchParams(window.location.search);
      var time = params.get("time");
      if (time === "range") {
        tp.setTime("range", null, params.get("from_date"), params.get("to_date"));
      } else if (time) {
        tp.setTime(time, params.get("custom_time"));
      }
      var folder = params.get("folder");
      if (folder) _folder = folder;
    })();

    document.addEventListener("click", _onDocumentClick);
    var groupToggle = document.getElementById("q-group-by-kind");
    if (groupToggle) {
      groupToggle.checked = !_folder;
      groupToggle.addEventListener("change", _renderAllChips);
    }
    var folderSearch = document.getElementById("folder-picker-search");
    if (folderSearch) folderSearch.addEventListener("input", _renderFolderPicker);
    var moveTarget = document.getElementById("bulk-move-target");
    if (moveTarget) moveTarget.addEventListener("input", _validateFolderInput);
    var newFolderInput = document.getElementById("new-folder-name");
    if (newFolderInput) newFolderInput.addEventListener("input", _updateNewFolderPreview);
    var folderToggle = document.querySelector("[data-folder-toggle]");
    if (folderToggle) {
      folderToggle.addEventListener("click", toggleFolderTree);
      folderToggle.addEventListener("keydown", toggleFolderTreeKey);
    }
    var folderAll = document.getElementById("q-folder-tree-summary");
    if (folderAll) {
      folderAll.addEventListener("click", function (ev) {
        ev.stopPropagation();
        onFolderSelect("");
      });
    }
    _syncFolderTreeAria();
    _watchFolderTreeBreakpoint();
    if (new URLSearchParams(window.location.search).get("manage") === "1") bulkSelectEnter();
    _renderFolderStrip();
    _syncFolderTreeActive();
    _renderAllChips();

    (function () {
      var params = new URLSearchParams(window.location.search);
      var run = params.get("run");
      var kind = params.get("kind") || "q";
      var time = params.get("time") || "";
      if (!run) return;
      var names;
      if (kind === "m") names = _mNames;
      else if (kind === "d") names = _dNames;
      else names = _qNames;
      if (names.indexOf(run) === -1) return;
      _qKind = kind;
      _qName = run;
      if (time) tp.setTime(time, params.get("custom_time"));
      _renderAllChips();
      runQuery();
      setTimeout(function () {
        var area = document.getElementById("result-area");
        if (area) area.scrollIntoView({behavior: "smooth", block: "start"});
      }, 600);
    })();
  }

  function _onDocumentClick(ev) {
    var allNode = ev.target.closest("[data-folder-all]");
    if (allNode) {
      onFolderSelect("");
      return;
    }
    var makeFolder = ev.target.closest("[data-make-folder]");
    if (makeFolder) {
      _makeSuggestedFolder(makeFolder.getAttribute("data-make-folder"));
      return;
    }
    if (ev.target.closest("[data-select-all-view]")) {
      _selectAllInView();
      return;
    }
    var folderChoice = ev.target.closest("[data-folder-choice]");
    if (folderChoice) {
      var targetInput = document.getElementById("bulk-move-target");
      if (targetInput) targetInput.value = folderChoice.getAttribute("data-folder-choice");
      return;
    }
    if (ev.target.closest("[data-new-folder]")) {
      var newTarget = document.getElementById("bulk-move-target");
      if (newTarget) { newTarget.value = ""; newTarget.focus(); }
      return;
    }
    var action = ev.target.closest("button[data-folder-action]");
    if (action) {
      var kind = action.getAttribute("data-folder-action");
      var folderNode = action.closest("[data-folder]");
      var folder = folderNode ? folderNode.getAttribute("data-folder") : _folder;
      if (kind === "rename") showFolderRenameModal(folder);
      else if (kind === "delete") showFolderClearModal(folder);
      else if (kind === "move") showFolderMoveModal(folder);
      else if (kind === "subfolder") bulkSelectEnter(folder + "/");
      else if (kind === "select") onFolderSelect(folder);
      return;
    }
    var selectable = ev.target.closest("#q-folder-tree [data-folder]");
    if (selectable) onFolderSelect(selectable.getAttribute("data-folder"));
    var chip = ev.target.closest("#q-bulk-select-chips [data-bulk-kind]");
    if (chip) {
      var key = chip.getAttribute("data-bulk-kind") + ":" + chip.getAttribute("data-bulk-name");
      var at = _selected.indexOf(key);
      if (at === -1) _selected.push(key);
      else _selected.splice(at, 1);
      chip.classList.toggle("folder-chip-selected", at === -1);
      var label = document.querySelector(".bulk-select-count");
      if (label) label.textContent = _selected.length + " selected";
      return;
    }
    var combined = ev.target.closest("#q-combined-folder-chips [data-kind]");
    if (combined) {
      var combinedKind = combined.getAttribute("data-kind");
      var combinedName = combined.getAttribute("data-name");
      if (combinedKind === "thresholds") _selectThreshold(combinedName);
      else _selectChip({queries: "q", metrics: "m", dashboards: "d"}[combinedKind], combinedName);
    }
  }

  function _makeSuggestedFolder(path) {
    var items = _catalog.filter(function (it) {
      return it.folder_source === "auto" && it.folder === path;
    }).map(function (it) { return {kind: it.kind, name: it.name}; });
    _request("/api/queries/folders/move", {items: items, folder: path}, function (d) {
      if (d.ok) _finishFolderChange("Moved " + d.moved + " items to " + path, d.undo);
    });
  }

  function _renderFolderPicker() {
    var host = document.getElementById("folder-picker-options");
    if (!host) return;
    var search = (document.getElementById("folder-picker-search") || {}).value || "";
    search = search.trim().toLowerCase();
    var folders = _flattenFolders(_folderData.folders).filter(function (node) {
      return !search || node.path.toLowerCase().indexOf(search) !== -1;
    });
    host.innerHTML = folders.map(function (node) {
      return '<button type="button" class="folder-picker-choice" data-folder-choice="' +
        esc(node.path) + '">' + esc(node.path) + ' (' + node.count + ')</button>';
    }).join("") || '<span class="chip-none">No matching folders</span>';
  }

  function _validateFolderInput() {
    var input = document.getElementById("bulk-move-target");
    var hint = document.getElementById("folder-path-validation");
    if (!input || !hint) return true;
    var raw = input.value.trim().replace(/\\/g, "/");
    var parts = raw.split("/").filter(Boolean);
    var valid = !raw || (raw.indexOf("//") === -1 && raw.charAt(0) !== "/" &&
      raw.charAt(raw.length - 1) !== "/" && parts.length > 0 && parts.length <= 3 && parts.every(function (part) {
      return /^[a-z0-9_]+$/.test(part);
    }));
    hint.textContent = valid ? "" : "Use lowercase letters, digits and underscores, up to 3 levels.";
    hint.classList.toggle("folder-invalid", !valid);
    return valid;
  }

  function _selectAllInView() {
    var items = [];
    [["queries", _qNames], ["metrics", _mNames], ["dashboards", _dNames],
     ["thresholds", _tNames]].forEach(function (pair) {
      _itemsFor(pair[0], pair[1]).forEach(function (name) {
        var key = pair[0] + ":" + name;
        if (_selected.indexOf(key) === -1) _selected.push(key);
        items.push({kind: pair[0], name: name});
      });
    });
    _renderBulkChips();
    var count = document.querySelector(".bulk-select-count");
    if (count) count.textContent = _selected.length + " selected";
  }

  function _finishFolderChange(message, undo) {
    _showMessage(message);
    _refreshFolderTree();
    var toast = document.getElementById("folder-undo-toast");
    var label = document.getElementById("folder-undo-label");
    if (!toast) { window.location.reload(); return; }
    if (label) label.textContent = message;
    toast.classList.add("open");
    var button = toast.querySelector("[data-folder-undo]");
    if (button) button.onclick = function () {
      var groups = {};
      Object.keys(undo || {}).forEach(function (key) {
        var split = key.indexOf(":");
        var kind = key.slice(0, split);
        var name = key.slice(split + 1);
        var folder = undo[key] || "";
        (groups[folder] = groups[folder] || []).push({kind: kind, name: name});
      });
      var targets = Object.keys(groups);
      var index = 0;
      function next() {
        if (index >= targets.length) {
          _refreshFolderTree(function () { window.location.reload(); });
          return;
        }
        var target = targets[index++];
        _request("/api/queries/folders/move", {items: groups[target], folder: target}, next);
      }
      next();
    };
    setTimeout(function () { toast.classList.remove("open"); window.location.reload(); }, 7000);
  }

  function toggleFolderTree() {
    var tree = document.getElementById("q-folder-tree");
    if (tree) _setFolderTreeOpen(!_folderTreeIsOpen());
  }

  function toggleFolderTreeKey(ev) {
    if (ev.key === "Enter" || ev.key === " ") {
      ev.preventDefault();
      toggleFolderTree();
    }
  }

  function _setFolderTreeOpen(open) {
    var tree = document.getElementById("q-folder-tree");
    var button = tree && tree.querySelector("[data-folder-toggle]");
    if (!tree) return;
    tree.classList.toggle("open", !!open);
    tree.classList.toggle("collapsed", !open);
    if (button) button.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function _folderTreeIsOpen() {
    var tree = document.getElementById("q-folder-tree");
    if (!tree) return !_isMobile();
    if (tree.classList.contains("open")) return true;
    if (tree.classList.contains("collapsed")) return false;
    return !_isMobile();
  }

  function _syncFolderTreeAria() {
    var tree = document.getElementById("q-folder-tree");
    var heading = tree && tree.querySelector("[data-folder-toggle]");
    if (heading) heading.setAttribute("aria-expanded", _folderTreeIsOpen() ? "true" : "false");
  }

  function _watchFolderTreeBreakpoint() {
    if (!window.matchMedia) return;
    var media = window.matchMedia("(max-width: 767px)");
    if (media.addEventListener) media.addEventListener("change", _syncFolderTreeAria);
    else if (media.addListener) media.addListener(_syncFolderTreeAria);
  }

  function _refreshFolderTree(done) {
    fetch("/api/queries/folders").then(function (r) { return r.json(); })
      .then(function (data) { renderFolderTree(data); if (done) done(); })
      .catch(function () { if (done) done(); });
  }

  function renderFolderTree(data) {
    var panel = document.getElementById("q-folder-tree-panel");
    if (panel && data && data.html) panel.innerHTML = data.html;
    if (data) _folderData = data;
    if (data && data.catalog && data.catalog.items) _catalog = data.catalog.items;
    var suggestions = document.getElementById("q-folder-suggestions");
    if (suggestions) suggestions.innerHTML = (_folderData.suggested || []).map(function (node) {
      return '<div class="folder-suggestion">Suggested: <strong>' + esc(node.path) +
        ' (' + node.count + ')</strong> <button type="button" class="btn btn-link" data-make-folder="' +
        esc(node.path) + '">Make folder</button></div>';
    }).join("");
    _syncFolderTreeActive();
    _updateFolderSummary();
  }

  function toggleSection(el) {
    var section = el.parentElement;
    section.classList.toggle("collapsed");
    var collapsed = section.classList.contains("collapsed");
    el.setAttribute("aria-expanded", collapsed ? "false" : "true");
    var t = el.querySelector(".chip-toggle");
    if (t) t.textContent = collapsed ? "+" : "\u2212";
  }

  function _selectChip(kind, name) {
    _qKind = kind;
    _qName = name;
    _renderAllChips();
    runQuery();
    _scrollToResults();
  }

  function _scrollToResults() {
    if (!window.matchMedia || !window.matchMedia("(max-width: 767px)").matches) return;
    var area = document.getElementById("result-area");
    if (area) area.scrollIntoView({behavior: "smooth", block: "start"});
  }

  function _selectThreshold(name) {
    _qKind = "t";
    _qName = name;
    _renderAllChips();
    var area = document.getElementById("result-area");
    fetch("/api/thresholds/status")
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok) {
          if (area) area.innerHTML = errorCard(d.error || "Failed to load thresholds");
          return;
        }
        var match = (d.thresholds || []).filter(function (t) { return t.name === name; });
        if (area) area.innerHTML = renderThresholdResult(match);
      })
      .catch(function (e) { if (area) area.innerHTML = errorCard(String(e)); });
    var builderLink = document.getElementById("builder-link");
    if (builderLink) builderLink.href = "/query-builder?section=thresholds";
    _scrollToResults();
  }

  function _renderAllChips() {
    var grouped = document.getElementById("q-group-by-kind");
    var combined = document.getElementById("q-combined-folder-chips");
    var sections = document.querySelectorAll(".card > .chip-section");
    var showCombined = !!(_folder && grouped && !grouped.checked);
    sections.forEach(function (section) { section.classList.toggle("d-none", showCombined); });
    if (combined) {
      combined.classList.toggle("visible", showCombined);
      if (!showCombined) combined.innerHTML = "";
      if (showCombined) {
        var items = [];
        [["queries", _qNames], ["metrics", _mNames], ["dashboards", _dNames],
         ["thresholds", _tNames]].forEach(function (pair) {
          _itemsFor(pair[0], pair[1]).forEach(function (name) {
            var badge = {queries: "Q", metrics: "M", dashboards: "D", thresholds: "T"}[pair[0]];
            items.push('<button type="button" class="folder-chip" data-kind="' + pair[0] +
              '" data-name="' + esc(name) + '"><span class="folder-kind-badge folder-kind-' + badge.toLowerCase() + '">' + badge +
              '</span> ' + esc(name) + '</button>');
          });
        });
        combined.innerHTML = items.length ? items.join("") : '<span class="chip-none">No items in this folder</span>';
      }
    }
    var selected = (_qKind === "q") ? _qName : null;
    var el = document.getElementById("q-chip-group");
    if (el) renderChipGroup(el, _itemsFor("queries", _qNames), selected, function (n) { _selectChip("q", n); });
    selected = (_qKind === "m") ? _qName : null;
    el = document.getElementById("m-chip-group");
    if (el) renderChipGroup(el, _itemsFor("metrics", _mNames), selected, function (n) { _selectChip("m", n); });
    selected = (_qKind === "d") ? _qName : null;
    el = document.getElementById("d-chip-group");
    if (el) renderChipGroup(el, _itemsFor("dashboards", _dNames), selected, function (n) { _selectChip("d", n); });
    el = document.getElementById("t-chip-group");
    if (el) renderChipGroup(el, _itemsFor("thresholds", _tNames), (_qKind === "t") ? _qName : null, function (n) { _selectThreshold(n); });
  }

  function onQSearch(value) {
    _search = String(value || "").trim().toLowerCase();
    _renderAllChips();
  }

  function onFolderSelect(folder) {
    _folder = folder || "";
    _qKind = null;
    _qName = null;
    var area = document.getElementById("result-area");
    if (area) area.innerHTML = "";
    var grouped = document.getElementById("q-group-by-kind");
    if (grouped) grouped.checked = !_folder;
    _renderFolderStrip();
    _renderAllChips();
    if (_isMobile()) _setFolderTreeOpen(false);
    try {
      var url = new URL(window.location.href);
      if (_folder) url.searchParams.set("folder", _folder);
      else url.searchParams.delete("folder");
      history.replaceState(null, "", url.toString());
    } catch (e) {}
  }

  function onQTimeChange(val) { if (tp) tp.onSelectChange(val); }
  window._qGetTime = function () { return tp ? tp.getTime() : null; };

  function _currentFolder(arg) {
    var folder = arg || _folder;
    if (!folder || folder === "unfiled") {
      _showMessage("Select a saved folder first");
      return "";
    }
    return folder;
  }

  function _openFolderModal(id) {
    var overlay = document.getElementById("q-folder-modals");
    if (!overlay) return;
    overlay.classList.add("open");
    overlay.querySelectorAll(".folder-modal").forEach(function (el) {
      el.classList.toggle("d-none", el.id !== id);
    });
    _showMessage("");
  }

  function _closeFolderModals() {
    var overlay = document.getElementById("q-folder-modals");
    if (!overlay) return;
    overlay.classList.remove("open");
    _renameMergeArmed = false;
  }

  function showFolderRenameModal(arg) {
    var folder = _currentFolder(arg);
    if (!folder) return;
    var path = document.getElementById("rename-folder-path");
    var name = document.getElementById("rename-new-name");
    var warning = document.getElementById("rename-merge-warning");
    var button = document.getElementById("rename-folder-confirm");
    if (path) path.value = folder;
    if (name) name.value = folder;
    if (warning) warning.classList.add("d-none");
    if (button) button.textContent = "Rename";
    _renameMergeArmed = false;
    _openFolderModal("rename-folder-modal");
    if (name) name.focus();
  }

  function showFolderMoveModal(arg) {
    var folder = _currentFolder(arg);
    if (!folder) return;
    var target = document.getElementById("move-folder-target");
    var source = document.getElementById("move-folder-path");
    if (target) target.value = folder;
    if (source) source.value = folder;
    var warning = document.getElementById("move-folder-merge-warning");
    var button = document.getElementById("move-folder-confirm");
    if (warning) warning.classList.add("d-none");
    if (button) button.textContent = "Move";
    _renameMergeArmed = false;
    _openFolderModal("move-folder-modal");
  }

  function showFolderClearModal(arg) {
    var folder = _currentFolder(arg);
    if (!folder) return;
    var node = document.querySelector('#q-folder-tree [data-folder="' + cssEscape(folder) + '"]');
    var count = node ? node.getAttribute("data-count") : "";
    var label = document.getElementById("delete-folder-confirm-count");
    if (label) label.textContent = count ? count + " item(s) will move to Unfiled." :
      "All items in this folder will move to Unfiled.";
    var confirm = document.getElementById("delete-folder-path");
    if (confirm) confirm.value = folder;
    _openFolderModal("delete-folder-modal");
  }

  function cssEscape(value) {
    return String(value || "").replace(/"/g, '\\"');
  }

  function renameFolderCancel() { _closeFolderModals(); }
  function moveFolderCancel() { _closeFolderModals(); }
  function deleteFolderCancel() { _closeFolderModals(); }

  function renameFolderConfirm() {
    var from = (document.getElementById("rename-folder-path") || {}).value || "";
    var to = (document.getElementById("rename-new-name") || {}).value || "";
    if (!from.trim() || !to.trim()) {
      _showMessage("Both the current folder and a new name are required");
      return;
    }
    _request("/api/queries/folders/rename",
      {from: from.trim(), to: to.trim(), merge: _renameMergeArmed},
      function (d) {
        if (d.needs_merge && !_renameMergeArmed) {
          var warning = document.getElementById("rename-merge-warning");
          var button = document.getElementById("rename-folder-confirm");
          if (warning) warning.classList.remove("d-none");
          if (button) button.textContent = "Merge";
          _renameMergeArmed = true;
          return;
        }
        if (d.ok) {
          _replaceActiveFolder(from.trim(), to.trim());
          _finishFolderChange("Renamed folder to " + to.trim(), d.undo);
        }
      });
  }

  function moveFolderConfirm() {
    var from = (document.getElementById("move-folder-path") || {}).value || _currentFolder();
    var to = (document.getElementById("move-folder-target") || {}).value || "";
    if (!from || !to.trim()) {
      _showMessage("A target folder is required");
      return;
    }
    _request("/api/queries/folders/rename", {from: from, to: to.trim(), merge: _renameMergeArmed},
      function (d) {
        if (d.needs_merge && !_renameMergeArmed) {
          var warning = document.getElementById("move-folder-merge-warning");
          var button = document.getElementById("move-folder-confirm");
          if (warning) warning.classList.remove("d-none");
          if (button) button.textContent = "Merge";
          _renameMergeArmed = true;
          return;
        }
        if (d.ok) {
          _replaceActiveFolder(from, to.trim());
          _finishFolderChange("Moved folder to " + to.trim(), d.undo);
        }
      });
  }

  function deleteFolderConfirm() {
    var folder = (document.getElementById("delete-folder-path") || {}).value || _folder;
    if (!folder || folder === "unfiled") {
      _showMessage("Select a saved folder first");
      return;
    }
    _request("/api/queries/folders/delete", {folder: folder},
      function (d) {
        if (d.ok) {
          if (_folder === folder || _folder.indexOf(folder + "/") === 0) onFolderSelect("");
          _finishFolderChange("Moved " + d.moved + " items to Unfiled", d.undo);
        }
      });
  }

  function _renderBulkChips() {
    var host = document.getElementById("q-bulk-select-chips");
    if (!host) return;
    var items = [];
    [["queries", _qNames], ["metrics", _mNames],
     ["dashboards", _dNames], ["thresholds", _tNames]].forEach(function (pair) {
      _itemsFor(pair[0], pair[1]).forEach(function (name) {
        items.push({kind: pair[0], name: name});
      });
    });
    if (!items.length) {
      host.innerHTML = '<span class="chip-none">No items in this folder</span>';
    } else {
      host.innerHTML = items.map(function (it) {
        var key = it.kind + ":" + it.name;
        var on = _selected.indexOf(key) !== -1;
        var badge = {queries: "Q", metrics: "M", dashboards: "D", thresholds: "T"}[it.kind];
        return '<button type="button" class="folder-chip' + (on ? " folder-chip-selected" : "") +
          '" data-bulk-kind="' + esc(it.kind) + '" data-bulk-name="' + esc(it.name) + '">' +
          '<span class="folder-kind-badge folder-kind-' + badge.toLowerCase() + '">' + badge + '</span> ' + esc(it.name) + '</button>';
      }).join("");
    }
    var label = document.querySelector(".bulk-select-count");
    if (label) label.textContent = _selected.length + " selected";
  }

  function bulkSelectEnter(targetPath, newFolderTarget) {
    var overlay = document.getElementById("q-bulk-select-overlay");
    var target = document.getElementById("bulk-move-target");
    if (!overlay) return;
    _selected = [];
    _newFolderTarget = !!newFolderTarget;
    if (target) target.value = targetPath || "";
    var banner = document.getElementById("bulk-select-target-banner");
    var moveButton = document.getElementById("bulk-select-move-button");
    if (banner) {
      banner.hidden = !_newFolderTarget;
      banner.textContent = _newFolderTarget ? "Select items for " + targetPath : "";
    }
    if (moveButton) moveButton.textContent = _newFolderTarget ? "Move here" : "Move to folder";
    if (_isMobile()) _setFolderTreeOpen(false);
    _renderFolderPicker();
    overlay.classList.add("open");
    _renderBulkChips();
  }

  function bulkSelectCancel() {
    var overlay = document.getElementById("q-bulk-select-overlay");
    if (overlay) overlay.classList.remove("open");
    _selected = [];
    _newFolderTarget = false;
  }

  function _selectedItems() {
    return _selected.map(function (key) {
      var split = key.indexOf(":");
      return {kind: key.slice(0, split), name: key.slice(split + 1)};
    });
  }

  function bulkSelectMove() {
    var folder = (document.getElementById("bulk-move-target") || {}).value || "";
    if (!_validateFolderInput()) return;
    if (!folder.trim()) {
      _showMessage("Enter a target folder first");
      return;
    }
    if (!_selected.length) {
      _showMessage("Select at least one item to move");
      return;
    }
    _request("/api/queries/folders/move",
      {items: _selectedItems(), folder: folder.trim()},
      function (d) { if (d.ok) _finishFolderChange("Moved " + d.moved + " items to " + folder.trim(), d.undo); });
  }

  function showNewFolderModal() {
    var modal = document.getElementById("new-folder-modal");
    var input = document.getElementById("new-folder-name");
    if (input) input.value = "";
    _updateNewFolderPreview();
    if (modal) modal.classList.add("open");
    if (input) input.focus();
  }

  function _updateNewFolderPreview() {
    var input = document.getElementById("new-folder-name");
    var preview = document.getElementById("new-folder-path-preview");
    if (!input || !preview) return;
    var path = input.value.trim().replace(/\\/g, "/");
    var parts = path.split("/");
    var valid = path && parts.length <= 3 && parts.every(function (part) {
      return /^[A-Za-z0-9_]+$/.test(part);
    });
    var exists = _flattenFolders(_folderData.folders).some(function (node) { return node.path === path; });
    preview.textContent = !path ? "" : (!valid ? "Use letters, digits and underscores, up to 3 levels." :
      (exists ? "This folder exists. It will be selected." : "New folder path: " + path));
    preview.classList.toggle("folder-invalid", !!path && !valid);
  }

  function newFolderCancel() {
    var modal = document.getElementById("new-folder-modal");
    if (modal) modal.classList.remove("open");
  }

  function newFolderConfirm() {
    var input = document.getElementById("new-folder-name");
    var path = input ? input.value.trim().replace(/\\/g, "/") : "";
    _updateNewFolderPreview();
    var parts = path.split("/");
    if (!path || parts.length > 3 || !parts.every(function (part) { return /^[A-Za-z0-9_]+$/.test(part); })) return;
    var existing = _flattenFolders(_folderData.folders).some(function (node) { return node.path === path; });
    newFolderCancel();
    if (existing) {
      onFolderSelect(path);
      _showMessage("Folder already exists; selected " + path);
      return;
    }
    bulkSelectEnter(path, true);
  }

  function bulkSelectRemove() {
    _request("/api/queries/folders/move", {items: _selectedItems(), folder: ""},
      function (d) { if (d.ok) _finishFolderChange("Moved " + d.moved + " items to Unfiled", d.undo); });
  }

  function runQuery() {
    var time = window._qGetTime();
    var timeVal = document.getElementById("q-time-select") ? document.getElementById("q-time-select").value : "";
    if (timeVal === "custom" && !time) return;
    var from_date = null, to_date = null;
    if (time === "range" && tp) {
      var r = tp.getRange();
      if (r) { from_date = r.from; to_date = r.to; }
    }
    var area = document.getElementById("result-area");
    var kind = _qKind, name = _qName;
    if (!kind || !name) return;
    var builderLink = document.getElementById("builder-link");
    if (builderLink) {
      if (kind === "q") builderLink.href = "/query-builder?edit=" + encodeURIComponent(name) + "&section=queries";
      else if (kind === "m") builderLink.href = "/query-builder?edit=" + encodeURIComponent(name) + "&section=metrics";
      else if (kind === "d") builderLink.href = "/query-builder?edit=" + encodeURIComponent(name) + "&section=dashboards";
      else builderLink.href = "/query-builder";
    }
    _showMessage("");
    fetch("/queries/run", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({kind: kind, name: name, time: time, from_date: from_date, to_date: to_date})
    })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok) { if (area) area.innerHTML = errorCard(d.error); return; }
        var data = d.data;
        if (!data) { if (area) area.innerHTML = errorCard("No data"); return; }
        if (data.kind === "records") { renderRecords(data); }
        else { if (area) area.innerHTML = renderResult(data); }
      })
      .catch(function (e) { if (area) area.innerHTML = errorCard(String(e)); });
  }

  function clearOut() {
    _qKind = null; _qName = null;
    var ts = document.getElementById("q-time-select");
    if (ts) ts.value = "";
    if (tp) tp.reset();
    var area = document.getElementById("result-area");
    if (area) area.innerHTML = "";
    _renderAllChips();
  }

  function renderRecords(d) {
    var area = document.getElementById("result-area");
    if (area) area.innerHTML = "";
    if (_rt) _rt.render(d);
    var badge = exprBadge(d);
    if (badge && badge.trim() && area && area.firstChild) {
      var wrap = document.createElement("div");
      wrap.innerHTML = badge;
      area.insertBefore(wrap, area.firstChild);
    }
    return "";
  }

  return {
    init: init, run: runQuery, clear: clearOut,
    toggleSection: toggleSection, onQTimeChange: onQTimeChange,
    onQSearch: onQSearch, onFolderSelect: onFolderSelect,
    toggleFolderTree: toggleFolderTree, toggleFolderTreeKey: toggleFolderTreeKey,
    renderFolderTree: renderFolderTree,
    showFolderRenameModal: showFolderRenameModal,
    showFolderMoveModal: showFolderMoveModal,
    showFolderClearModal: showFolderClearModal,
    renameFolderCancel: renameFolderCancel,
    renameFolderConfirm: renameFolderConfirm,
    moveFolderCancel: moveFolderCancel,
    moveFolderConfirm: moveFolderConfirm,
    deleteFolderCancel: deleteFolderCancel,
    deleteFolderConfirm: deleteFolderConfirm,
    bulkSelectEnter: bulkSelectEnter,
    bulkSelectMove: bulkSelectMove,
    bulkSelectRemove: bulkSelectRemove,
    bulkSelectCancel: bulkSelectCancel,
    showNewFolderModal: showNewFolderModal,
    newFolderCancel: newFolderCancel,
    newFolderConfirm: newFolderConfirm,
    _qKind: function () { return _qKind; }, _qName: function () { return _qName; }
  };
})();

function runQuery() { window.QueriesController.run(); }
function clearOut() { window.QueriesController.clear(); }
function onQTimeChange(val) { window.QueriesController.onQTimeChange(val); }
function onQSearch(val) { window.QueriesController.onQSearch(val); }
function onFolderSelect(folder) { window.QueriesController.onFolderSelect(folder); }
function toggleSection(el) { window.QueriesController.toggleSection(el); }
function toggleFolderTree() { window.QueriesController.toggleFolderTree(); }
function toggleFolderTreeKey(ev) { window.QueriesController.toggleFolderTreeKey(ev); }
function showFolderRenameModal(folder) { window.QueriesController.showFolderRenameModal(folder); }
function showFolderMoveModal(folder) { window.QueriesController.showFolderMoveModal(folder); }
function showFolderClearModal(folder) { window.QueriesController.showFolderClearModal(folder); }
function renameFolderCancel() { window.QueriesController.renameFolderCancel(); }
function renameFolderConfirm() { window.QueriesController.renameFolderConfirm(); }
function moveFolderCancel() { window.QueriesController.moveFolderCancel(); }
function moveFolderConfirm() { window.QueriesController.moveFolderConfirm(); }
function deleteFolderCancel() { window.QueriesController.deleteFolderCancel(); }
function deleteFolderConfirm() { window.QueriesController.deleteFolderConfirm(); }
function bulkSelectEnter() { window.QueriesController.bulkSelectEnter(); }
function bulkSelectCancel() { window.QueriesController.bulkSelectCancel(); }
function bulkSelectMove() { window.QueriesController.bulkSelectMove(); }
function bulkSelectRemove() { window.QueriesController.bulkSelectRemove(); }
function showNewFolderModal() { window.QueriesController.showNewFolderModal(); }
function newFolderCancel() { window.QueriesController.newFolderCancel(); }
function newFolderConfirm() { window.QueriesController.newFolderConfirm(); }
