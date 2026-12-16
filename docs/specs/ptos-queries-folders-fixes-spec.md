# SPEC: Queries folders - fixes and collapsible mobile panel

Status: proposed. Audience: the implementing agent. Follows
`ptos-queries-folders-spec.md`; this document only covers what is wrong or
missing in commit a23bbf7 ("Add query folder management").

Follow AGENTS.md hard rules: one task per change, a test per fix that fails
without it, a CHANGELOG entry per change, LF only, CSS tokens only, run
`python -m pytest tests/ -q` and `node --test tests/js/*.test.js` and report
counts, do not commit.

Baseline at a23bbf7: pytest 4309 passed, 2 known failures
(`test_css_tokens::test_ratchet` shadow 1>0, `test_embed::test_node_suite`
without jsdom). Node 103/103 with jsdom installed. These must not get worse.

Order of work: F1, F2, F3, F4 (collapsible), F5, F6. F1 first because it
corrupts data.

---

## F1. Moving a metric or dashboard duplicates it as a top-level query (data corruption)

Repro (queries.toml has `[fin_a]`, `[metrics.fin_total]`, `[dashboards.main]`):

- `move_items_to_folder([{"kind":"metrics","name":"fin_total"}], "x")` adds a
  stray `[fin_total]` section next to `[metrics.fin_total]`.
- Same for dashboards: a stray `[main]` appears.
- Moving a query is fine.

Cause: in `move_items_to_folder`, the line `existing[key] = entry` runs for
every kind. For metrics and dashboards `key` is just the name, so it writes a
copy at the top level. The entry is already changed in place, so the line is
not needed for any kind.

Fix:
- Delete `existing[key] = entry` (the in-place `_set_entry_folder` is enough).
- Audit `rename_folder`, `_clear_folder_entries` and `delete_folder` for the
  same pattern (they walk `_iter_catalog_entries`, which is correct, but verify
  none of them assigns back by bare name).

Tests (service, with a seeded queries.toml containing a query, a metric, a
dashboard and a threshold):
- After moving each kind, the parsed file has no new top-level keys. Compare
  the set of top-level keys and the `metrics`/`dashboards` sub-keys before and
  after; only `folder` values may differ. Compare the parsed TOML structures,
  not raw file text: `_write_queries()` serializes the whole file, so comments
  and formatting are not guaranteed to survive byte-for-byte.
- Same assertion after rename (with descendants), clear and delete.
- For each operation, recursively compare the parsed structure after removing
  `folder` keys; the remaining structure must match the original.

Data repair for anyone who already used the feature on metrics or dashboards:
- Add a check to the existing config doctor that reports top-level sections
  whose name equals a key under `[metrics]` or `[dashboards]` and whose
  content matches that entry. Report only, do not delete automatically.
- Godwin: search your own `queries.toml` for `[name]` that also exists as
  `[metrics.name]` or `[dashboards.name]` and delete the top-level copy.

## F2. Nested folders vanish from the folder tree

Repro: move 4 items to `finance/expenses`. `list_folders()` returns
`folders: []` because top-level nodes are built only from paths without "/",
and the parent `finance` is never created when no item has folder exactly
`finance`.

Fix: build the tree from all ancestors. For every explicit folder path, add
each prefix (`finance`, `finance/expenses`) as a node. A node's `count` is the
number of items in it plus its descendants. `_render_query_folder_tree` (which
produces `folder_tree_html`) must use the same tree.

Tests:
- Items only in `finance/expenses` -> tree has `finance` > `expenses`, counts
  4 and 4.
- Items in `a`, `a/b`, `a/b/c` -> counts 3, 2, 1.
- Rename/move/delete still work on an ancestor with no direct items.
- Rendered HTML contains both nodes.

## F3. Rename past the depth limit returns 200 with repeated errors

`rename_folder` that would create a path deeper than 3 levels returns HTTP 200,
`ok: false`, and the same error once per item.

Fix: validate once before touching items. Return 400 with a single message,
for example "Renaming to 'a/b/c' would make 'a/b/c/d' deeper than 3 levels".
Nothing is written.

Test: one error string, status 400, file unchanged.

## F4. Collapsible folder panel on mobile (the main UI fix)

Current behaviour (a23bbf7):
- `toggleFolderTree()` only toggles `.collapsed` on `#q-folder-tree-panel`.
  The suggestions and the action row (Rename, Move, Clear, Manage items) sit
  outside it and always show.
- Nothing is collapsed on load, so on a phone the tree (up to 14rem), the
  suggestions and four action links push the chips off the first screen.
- The collapsed state shows no summary, so you cannot tell which folder is
  active. There is no `aria-expanded`.
- `.folder-strip-mobile` is `display:none` at every width and is never visible.

Required behaviour:

1. **One collapsible body.** Wrap the tree panel, suggestions and action row
   in a single `.folder-tree-body`. The header is the only thing outside it.
2. **Compact header, always visible** (whole row tappable):

   ```
   Folders  >   finance/expenses (9)            [Manage items]
   ```
   - First part follows the Todo saved-view toggle pattern: compact text and
     chevron, `role="button"`, `tabindex="0"`, `aria-expanded` and
     `aria-controls="q-folder-tree-body"`. Enter and Space toggle it. Avoid
     button styling and padding so the heading stays compact.
   - Middle shows the active folder path, or `All` / `Unfiled`, with the item
     count in the current view. Truncate long paths with an ellipsis.
   - Keep Manage items and New folder inside the collapsible body with the
     other folder actions.
3. **Default state:** closed on mobile, open on desktop; the header toggles at
   every width.
   - `.folder-tree:not(.open) .folder-tree-body { display:none; }` controls
     visibility at every width. Initialize with `matchMedia` to open on
     desktop and leave closed on mobile.
   - Keep the chevron visible at all widths. Remove the old
     `.folder-tree-panel.collapsed` rule and the hard-coded `collapsed` usage.
4. **Auto-close after choosing a folder** (mobile only): selecting a node
   removes `.open` and scrolls nothing. The summary updates to the new folder.
5. **Summary stays correct** after folder select and every tree refresh. After
   move, rename, delete or merge, refresh the tree and summary immediately so
   they reflect the server response while the undo toast is visible. If the
   user chooses Undo, refresh them again after the undo requests finish. The
   existing delayed page reload may remain as a fallback, but must not be the
   only mechanism keeping the summary current.
6. **Select mode:** entering select mode closes the panel on mobile. The bottom
   action bar (already present) is the only extra UI.
7. **No persistence.** Always start closed on mobile. (This replaces the
   "remember state per device" line in the first spec; fewer states to
   debug.)
8. **Keyboard and a11y:** header is focusable, Enter/Space toggles,
   visible focus ring from the existing token, summary text readable by screen
   readers (`aria-live` not needed).
9. **Actions need a target folder.** Rename, Move and Clear folder apply to the
   active folder. Disable them (and say why in `title`) when the active
   selection is All, Unfiled or a suggested (auto) folder.
10. **Tokens only:** spacing, `--fs-*`, `--radius-*`, `--border`, `--card`.
    No inline styles. The inline-style and CSS token ratchets must not rise.

Tests:
- Node (jsdom, mock `matchMedia` for mobile): toggling the header sets
  `.open` and `aria-expanded`; choosing a folder closes it; summary text
  matches the active folder after select, rename, delete and undo; select mode
  closes it.
- Static pytest on `components.css`: the rule hiding
  `.folder-tree:not(.open) .folder-tree-body` exists. Static pytest on the template: the body is not
  server-rendered with `collapsed` or `open`.
- Existing folder tests keep passing.

Manual check (record in the PR notes): on a 360x640 viewport the first query
chip is visible without scrolling, with the panel closed. Check on the
Android Chrome / Termux build as well.

## F5. Remove dead and empty UI

- Delete the empty Pinned and Recent rows from `queries.html`
  (`q-pinned-row`, `q-recent-row` and their chip groups). No JS fills them and
  they have no CSS. Reintroduce them only in a separate change that
  implements them.
- Delete `.folder-strip-mobile`, `#q-folder-strip-mobile`,
  `#q-folder-strip-items-mobile`, their CSS rules and any JS that renders into
  them. The F4 header summary replaces them.
- Test: template contains none of those ids.

## F6. "+ New folder" button does not create a folder

The header button labelled "+ New folder" calls `bulkSelectEnter()`, which only
starts select mode.

Fix (folders still come from items, no empty folders):
- Button opens the existing folder-name modal, validated live (letters,
  digits, underscores, up to 3 levels, shows the full resulting path).
- On confirm, enter select mode with a banner "Select items for
  finance/new" and a primary action **Move here**. Cancel creates nothing.
- If the name already exists, say so and select the existing folder instead.

Tests (node): confirm with a valid name enters select mode with the target
set; Move here posts one request to `/api/queries/folders/move`; cancel makes
no request.

## Acceptance

1. Moving a query, metric, dashboard and threshold into a folder changes only
   `folder` lines in `queries.toml`. No new top-level sections.
2. A folder that exists only as `finance/expenses` shows `finance` and
   `expenses` in the tree with correct counts, and can be renamed or deleted.
3. The panel starts open on desktop and closed on phone-width screens; its
   compact heading toggles it at either width, shows the active folder, and
   closes after a folder is chosen on mobile.
4. No empty Pinned/Recent rows and no hidden mobile strip remain.
5. "+ New folder" leads to creating a folder through select mode.
6. pytest: no new failures beyond the 2 baseline ones. Node: all pass. Report
   the counts.

## Out of scope

Drag-and-drop onto folders, empty-folder persistence, folders for boards,
habits, calendar or todo views, and pinned/recent rows.
