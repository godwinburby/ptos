## 2026-12-25

### Mobile drawer global swipe

- Rightward swipe anywhere on the mobile viewport opens the More drawer; leftward swipe anywhere closes it.
- Uses an 80px horizontal threshold and 1.5:1 horizontal-to-vertical ratio; ignores native text controls and horizontally scrollable regions.
- Keeps the existing drawer toggle and overlay behavior; desktop behavior is unchanged.

## Unreleased

### Queries folder reset

- **Reset to All** — clicking either the plain "All" row in the folder tree or the header summary ("All (N)" / active folder name) now clears the active folder filter, any selected folder query and its results, restores all query/metric/dashboard/threshold chips and removes the `folder` URL parameter; the "Folders" heading remains the expand/collapse control.

### Backup and restore
- Require a validated JSON manifest on backup archives, reject unsafe or invalid ZIP entries, and restore through a staged transaction with automatic rollback recovery. Preview uploaded full and config archives before confirmation, retain a pre-restore recovery archive, and remove `scripts/` from the starter backup folder list.
- **Backup preview handlers** — restore missing `showPreviewModal`/`showRestorePreview`/`showBackupPreview`/`exportConfig` handlers on the Backup page so history preview/restore and config export work again.
- **Restore hardening edge cases** — reject non-directory workspace roots before staging, propagate invalid history-preview errors to the UI, and cover case-insensitive duplicate paths, archive entry limits and compression-ratio limits.
- **Share Schema bundle manifest** — include and require `ptos-manifest.json` in schema-share ZIPs, rejecting unmanifested bundles; Import Config / Restore now reports that a Share Schema bundle needs Import Bundle instead of failing with "manifest file is missing".
- **Import Bundle workflow** — add a separate Import Bundle button on the Backup page that previews a Share Schema bundle and merges its schema, queries, presets and config into the workspace without deleting existing keys or changing local `[auth]`/`[server]` settings, after creating a config recovery backup.

### UI
- **To-do editor actions** — show Complete and Delete actions when editing an existing open To-do. Keep both hidden for new To-dos and hide Complete when editing an already completed To-do. Keep the four actions in a two-column mobile footer, pin Description, Priority, Due and Due Time above the independently scrollable secondary fields, and use a full-height mobile bottom sheet.

### Preset compatibility
- **Legacy preset files** — read root-level preset tables alongside the current [presets.NAME] format. Current-format entries take precedence when names collide, and usage counts continue to update in the file's existing layout.

### Reliability
- Recover abandoned empty lockfiles after a short creation grace period, avoiding prolonged startup/write failures when a process is interrupted before recording its owner metadata.

### Backup and restore
- Require a validated JSON manifest on backup archives, reject unsafe or invalid ZIP entries, and restore through a staged transaction with automatic rollback recovery. Preview uploaded full and config archives before confirmation, retain a pre-restore recovery archive, and remove `scripts/` from the starter backup folder list.
- **Backup preview handlers** — restore missing `showPreviewModal`/`showRestorePreview`/`showBackupPreview`/`exportConfig` handlers on the Backup page so history preview/restore and config export work again.
- **Restore hardening edge cases** — reject non-directory workspace roots before staging, propagate invalid history-preview errors to the UI, and cover case-insensitive duplicate paths, archive entry limits and compression-ratio limits.

### UI
- **Configurable mobile bottom navigation** — build the mobile shortcut bar from the shared navigation catalogue and allow three, four, or five destinations to be selected, reordered, or disabled in Settings. Default shortcuts are Home, Queries, To-do, Journal and Browse. All pages remain available through the hamburger menu.

### UI
- **Mobile Routines Day timeline** — retain the hour axis, grid lines and time-positioned routine blocks on narrow screens instead of converting Day view into a vertical card list. Cards view and desktop layout remain unchanged.
- **Mobile Routines Day typography** — increase routine titles, time labels, hour-axis labels and metadata to improve readability on phones, using Cards view as the visual reference; keep the change scoped to the mobile Day timeline.

### UI
- **Mobile drawer swipe-to-close** — close the More drawer with a deliberate leftward swipe starting inside its panel, while preserving the existing left-half right-swipe to open, Android Back-edge gesture, vertical scrolling and horizontal scrollers.
- **Shared controls** — align button and compact-button heights, icon-button surfaces, chip sizing, form-control focus states and card borders/radii across pages. Mobile controls retain comfortable touch targets; all colours and surfaces remain theme-token driven.
- **Consistent page headers** — introduce a shared page-header layout for key pages, aligning title hierarchy and spacing while preserving page-specific actions and desktop layouts.
- **Android-aligned mobile navigation** — match the Android app's mobile toolbar and full-height left navigation drawer, including theme and display-scale controls. Reuse the existing More menu and navigation destinations; retain the five primary bottom-navigation destinations and preserve desktop navigation.
- **Mobile drawer swipe** — open the existing More drawer with a deliberate rightward swipe starting anywhere in the left half of the mobile viewport. Preserve Android's 24px Back-gesture edge, the 72px movement threshold, vertical-scroll safeguards and native horizontal scrolling.

### UI
- **Mobile floating Add button** — increase the shared FAB from 48px to 55px and its plus icon from 22px to 25px. The To-do page FAB now opens the general Add Record page; the inline To-do quick-add control remains unchanged.


### UI
- **Dedicated Calendar desktop Month view** — hide truncated record snippets and overflow counts inside desktop date cells, keeping details in the selected-day panel. Scoped to the dedicated Calendar page; mobile, dashboard, legacy and Schedule views remain unchanged.


### UI
- **Compact dedicated Calendar controls** — keep month navigation and calendar selection in a single compact row on mobile, reduce view-switch height, and preserve the existing Schedule/Month behaviour and calendar content.

### Fixes
- **Dedicated Calendar month header** — update the displayed month and year when navigating between months, keeping the header in sync with the calendar content.

### UI
- **Responsive calendar views** — add a mobile-first schedule view with full record labels, retain the month grid as a switchable view, and show selected-day records directly beneath the grid. Preserve existing calendar data and Browse links.

### UI
- **Compact mobile bottom navigation** — set light and dark themes to an 80px content height with 24px icons; preserve the separate Android safe-area inset and existing navigation behaviour.

### Fixes
- **Mobile bottom navigation sizing** — increase the five-item mobile navigation to 90px content height with 28px icons, retaining label sizing and the separate Android safe-area inset.
- **Mobile bottom navigation balance** — refine the five-item mobile navigation with an 80px content height, 24px icons and slightly roomier item padding; preserve label sizing and the Android safe-area inset.
- **Mobile bottom navigation** — add Journal as a fifth shortcut and increase the mobile navigation height from 60px to 68px for more comfortable tapping; desktop sidebar remains unchanged.
- **Routines mobile overflow** — prevent routine cards and the day timeline from widening the page on narrow screens (wrapping headers/rows, shrinkable timeline columns/blocks) and restructure Day view entries into two rows (marker/check/wrapping title/delete, then time/recurrence/overdue/priority) while keeping tap-to-edit and delete actions intact.
- **Routines Cards mobile layout** — restructure Cards view into two rows per routine (checkbox + wrapping title + delete on main row; time, frequency, overdue, priority on metadata row) so long titles never collapse into narrow columns at 320/360/412px; desktop layout unchanged.
- **Home widget width** - constrain home page widget containers so wide record tables scroll inside the widget instead of widening the page (RecordTable internals unchanged).

- **Habits mobile calendar width** — apply full-width, seven-column sizing to the active page-shell habit calendar; scale day cells for mobile screens instead of changing only the legacy Habits template.
- **Regression test** — verify the page-shell calendar stylesheet used by the normal habits route.

# CHANGELOG

All notable changes to PTOS are recorded here.

## 2026-12-28

### Automatic IDs for timed To-dos

- Generate a unique `id:` when a To-do is created with an exact due time or when an exact due time is added to an existing To-do. Existing IDs remain unchanged when a timed To-do is edited or rescheduled.
- Untimed To-dos remain unchanged; existing timed To-dos receive an ID the next time they are saved with a due time.

## 2026-12-21

### Full-width mobile Habits calendar

- Expand each habit month calendar across the available mobile card width, with seven equal day columns and square day cells. Desktop layout remains unchanged.


### Compact mobile Pages toolbar

- Keep Edit and Preview visible on phones when editing Pages; move Colour, Blocks, Insert view, and other secondary editor actions into the More menu. Desktop layout remains unchanged.

### Mobile journal More menu fix

- Fix: display secondary toolbar actions when they are moved into the mobile More menu.
- Fix: close the mobile More menu when the user clicks or taps outside it.


### Compact mobile journal toolbar

- **Journal focus** — Keep Edit and Preview prominent on phones; move Colour, Blocks, and Insert view into a More menu to give the Markdown content more vertical room. Desktop and the shared Notes toolbar remain unchanged.

### Mobile Pomodoro dock

- **Compact mobile timer** — Keep the persistent Pomodoro timer as a slim, expandable dock on phones, with tighter spacing and the expanded controls sized to fit narrow screens.
- **Navigation clearance** — Position the dock above the mobile bottom navigation and safe-area inset so its full border remains visible.

## 2026-12-20

### File-locking and CSS baseline maintenance
- **Windows lockfile fallback** — Retry Windows permission-denied sharing conflicts while opening an existing lockfile, reporting a normal lock timeout instead of leaking a raw permission error.
- **CSS ratchet** — Update the recorded hexadecimal-colour baseline from 164 to 163 after the existing count decreased.

## 2026-12-20

### Todo Quick Pick mobile interaction
- **Quick Pick selection** — Keep the Quick Pick panel open during the Add Task input-to-tile focus transition so tapping a tile inserts its due date, priority, project, context, or other token into the task text as expected. The panel still closes when focus moves outside its controls.

## 2026-12-20

### Todo mobile task entry
- **Quick pick focus behavior** — Open Quick pick when the Add Task input receives focus, and close it when the input loses focus.

- **Add Task** — Keep the task input and Add button visible on mobile; remove the extra Add Task disclosure step.
- **Quick pick and Saved views** — Keep both helper sections independently collapsible and collapsed by default.
Format: `[version or date] — description`

---


## 2026-12-19

### Mobile query and browse filter fixes

- **Queries** — Correct the initial collapsed-state indicator so it shows `+` on mobile and `−` when expanded.
- **Browse** — Remove obsolete static Type-filter markup rendered after the scripts; FilterBuilder remains the single source of Type controls.

## 2026-12-19

### Todo mobile UI polish

- **Add Task panel** — On mobile, the Add Task controls are grouped in a collapsible panel that starts closed, closes after a successful submission or when focus leaves the panel, and supports Escape to close and return focus to its toggle. Search, Group by and Select remain visible outside the panel.
- **Toolbar and help** — Group by uses a compact expandable control, Select stays visible, and Todo format help is placed beside the page title. Clear filters appears only when a user-selected filter is active.
- **Routine filtering** — The Hide routines setting is treated as a preference rather than an active filter; an explicit `+routine` query can temporarily override it.
- **Tests** — Updated routine-toolbar assertions and CSS baselines for the revised interface; added UTF-8-safe Bash syntax checks for the launch scripts and changelog checker.




## 2026-12-19

### Add page reorder

- **Add page (no type selected)** ? presets show first, record type selection second, and the raw-paste tool is moved last into a collapsed ?Paste raw record (advanced)? details bar (closed by default, focuses the textarea when opened).

## 2026-12-19


### Mobile layout spec implementation

- **Responsive presentation** - 767px breakpoint, collapsible sections, compact toolbars, calendar management disclosure, and touch-friendly 44px min-height across mobile pages
### Web/PWA icon matches the Android launcher icon

- **App icon** — The web app icon is now the same four-tile artwork as the Android launcher icon (calendar, checklist, folder, chart on the blue gradient), rendered directly from the Android vector sources (`web_static/icon-source.svg`). Replaces the old "P in a circle" logo.
- **Icon set** — Added `icon-192.png`, `icon-512.png`, `icon-512-maskable.png` and `apple-touch-icon.png`. The manifest lists the 192px and 512px icons again (the 192px entry had been dropped) plus a maskable 512px icon, so installed Android PWAs fill the launcher shape. The favicon uses the 192px icon and the iOS home-screen icon uses `apple-touch-icon.png`.
- **Tests** — `tests/test_pwa_icons.py` checks the manifest, the files on disk and their sizes, that every icon link in `base.html` resolves to a real file, and the exact tile and background colours of the artwork.

### Desktop app uses the new PTOS icon

- **Desktop icon** — The Windows desktop app now uses `ptos-icon.ico` (the same four-tile artwork as the Android and web icons) for the window icon, the packaged exe icon and the system-tray icon. The tray icon is loaded from the `.ico` instead of being drawn in code, and `ptos.spec` no longer falls back to a missing icon silently.
- **Old artwork removed** — The old `icon.ico` and the unused `web_static/compass.svg` are deleted, so the previous "P in a circle" logo is no longer in the repo.
- **Tests** — `tests/test_desktop_icon.py` checks the `.ico` sizes and colours, that `desktop_app.py` and `ptos.spec` reference `ptos-icon.ico`, and that no file still refers to the old icon.

## 2026-12-18

### Datetime field input standardised

- **Record datetime fields** — Add/Edit record schema `datetime` fields now use a single native `datetime-local` picker (5-minute step), matching the record table's datetime editor. Optional values stay blank (no forced default), and stored `YYYY-MM-DDTHH:MM` values round-trip unchanged; other date/time/month controls are unchanged.

### Smaller display zoom options

- **Display size** — added 75%, 85% and 90% to the per-device display zoom (Settings → Display buttons and sidebar A−/A+ stepper), keeping 100%/115%/130%/150% and the 100% default. The pre-paint script applies the saved value before first paint so the chosen scale does not flash on load.

## 2026-12-16

### Queries folder management fixes

- **Folder moves preserve catalog sections** — moving metrics and dashboards no longer writes duplicate top-level query entries, and the doctor warns about matching duplicate sections left by earlier moves.
- **Nested folders stay visible** — folder trees include inferred ancestors and show descendant counts; rename depth errors return one HTTP 400 response before writing.
- **Folder controls** — the folder tree, suggestions, Manage items and New folder actions share an accessible collapsible panel with a current-folder summary. It starts open on desktop and closed on mobile, and the header toggles it at every width; selecting a folder closes it on mobile, and folder changes refresh the tree before the undo toast expires.
- **Queries layout** — folder controls now stack above query chips at all widths, and the section heading follows the Todo saved-view text-and-chevron toggle pattern.
- **Folder creation and cleanup** — New folder asks for a validated path, then lets the user select items to move into it. Empty Pinned/Recent rows and the unused mobile folder strip were removed.
- **Tests** — regression coverage was added for moves, nested trees, depth errors, doctor warnings, mobile panel behavior and folder creation.
- **Add threshold previews** — the Add form now uses the shared threshold bar styles with compact sizing and escaped labels/units; preview widths are clamped to 0–100%.
- **Queries section colours** — Queries, Metrics, Dashboards and Thresholds sections have their kind-specific top borders and label colours restored through CSS classes.
- **Folder defaults** — CSS now chooses the initial open state for desktop and mobile without a JavaScript layout flash; JavaScript synchronizes accessibility state at the breakpoint.
- **Mobile folder bar interaction** — the whole Folders header row, including its summary, now opens and closes the folder section.

---

## 2026-12-15

### Folder organization for queries/metrics/dashboards/thresholds

- **Folder field on all item editors** — Queries, metrics, dashboards and thresholds editors now have a **Folder (optional)** field; values like `finance` or `finance/expenses` (max 3 levels) are written to `queries.toml`. Clearing the field removes the folder (goes to Unfiled).
- **Queries page folder strip** — All / detected folders / Unfiled filter chip list with search. Folder selection reflected in URL (`?folder=...`). Explicit folders take priority over auto-prefix folders.
- **Query Builder** — Folder editor in query entry, metric, dashboard and threshold cards; `folder` carried through `buildCfgForSection()`/save payloads.
- **Bulk move** — `POST /api/queries/bulk-move` with `{"items":[{"kind":"queries|metrics|dashboards|thresholds","name":"..."}], "folder":"A/B"}` clears or re-assigns folders programmatically.
- **Names unchanged** — query/metric/dashboard/threshold names are never modified; only the `folder` value changes.
- **Folder management** — inferred name prefixes are suggestions with a Make folder action, and folders can be browsed as a nested tree. Bulk selection supports select-all-in-view, combined Q/M/D/T chips, existing-folder autocomplete, and Undo for moves, renames and clears.
- **Builder folder picker** — query, metric, dashboard and threshold editors share a folder input with existing-folder suggestions and a link to Queries folder management.


---



## 2026-12-10

### Templates editor — every `templates/*.md` file is editable from the web and CLI

- **New Templates page** — `/templates` lists every markdown file in the workspace `templates/` folder with its size and modified time; `/templates/<name>` opens one in the same shared markdown editor as notes (Edit/Preview/Colour/Blocks modes, autosave and Ctrl/Cmd+S), with a Delete button that asks for confirmation. A **+ New template** button prompts for a name, creates the file and opens it straight in the full editor — no bare-minimum textarea, and a template no longer needs `--init` or a text editor to change.
- **New Page popup lists the folder** — the Notes dialog's Template dropdown now offers every `templates/*.md` file in addition to Blank, Dashboard, Project, Area and the four reviews (journal and the review kinds keep their dedicated entries because they need period substitution). `{{title}}` and `{{date}}` in a chosen template are filled in when the page is created, and the dialog links straight to **Manage templates**.
- **One service layer for both surfaces** — `ptos_service.list_templates` / `get_template` / `save_template` / `create_template` / `delete_template` validate the name with the engine's note-name rule, confine the path to `templates/`, normalise writes to LF, and take the same sidecar lock + `.bak` + `.tmp` + atomic rename as every other data write. `create_template` refuses to overwrite an existing file.
- **CLI parity** — `ptos --templates list|show|edit|new|delete NAME [--content C]` drives the same helpers, and `G M` opens the page from the shell.
- **Tests** — `tests/test_templates.py` covers path/name validation, LF normalisation, create/overwrite/delete behaviour, the service→web routes, the dynamic New Page options (and the exclusion of the journal/review kinds), and every CLI action.

## 2026-12-09

### Conflict detection no longer trusts the word "conflict"

- **Known filename markers only** — `find_sync_conflicts()` Pass A used to flag any file whose name contained `conflict`, then fall back to pairing it with itself when no pattern matched. A note called `conflict-resolution-ideas.md` was listed as a conflict whose original was itself, and Keep original then deleted it. A filename now counts only when stripping a recognised marker (`.sync-conflict-YYYYMMDD-HHMMSS-ID`, `(conflict YYYY-MM-DD-HH-MM-SS)`, `.conflictN`/`.conflict`) yields a different original name; files with no marker are left to Pass B, which already requires a real canonical sibling.
- **Defence in depth** — after building the list, any entry whose `original_path` equals its `conflict_path` or whose original file no longer exists is dropped, so no code path can return a self-pair or steer a keep/delete at a missing original.
- **Generic wording** — conflict detection docstrings, the section comment in `ptos_web.py`, and the README describe the marker shapes rather than naming a sync vendor; the `.conflict` legacy suffix now only matches when it ends the stem, so a note such as `my.conflict-notes.md` is not mistaken for `my.md`.
- **Tests** — `tests/test_sync_conflicts.py` covers a lone conflict-named note, a conflict-named note beside a real conflict file, the no-self-pair/no-orphan invariant over a mixed folder, and Dropbox's `conflicted copy` decoration with and without a canonical.

### Sync is now a generic, tool-agnostic feature

- **Syncthing status tooling removed** — `ptos --sync-status` and `ptos --sync-check`, the `GET /api/syncthing/status` route, `ptos_service.get_syncthing_status()` and its config/log/event helpers, the Settings → Syncthing card with its two-device setup guide, and `settings_save`'s `syncthing_serve` payload key are all gone. PTOS no longer reads, starts, or reports on any sync vendor's API.
- **Launchers stop probing** — `run_ptos.ps1` no longer calls `ptos --sync-check` or prints Syncthing install guidance, and `run_ptos_android.sh` describes the shared data folder generically.
- **Conflict detection is unchanged** — `find_sync_conflicts`, `--resolve-conflicts`, the `/conflicts` page and the amber banner still recognise `*.sync-conflict-*`, `(conflict …)`, `.conflictN` and sibling decorations from any tool, and the multiset-safe line resolution behaviour is untouched.
- **Docs describe sync generically** — README, AGENTS and inline comments now say "folder sync" / "any folder-sync tool you run yourself" (a shared network folder, peer-to-peer, or cloud) instead of naming a vendor. `.stignore` stays as a generic ignore file that `--init` still seeds.
- **Tests** — `tests/test_syncthing_status.py` is deleted; `tests/test_sync_conflicts.py` renames the vendor-named cases and adds guards that the CLI exposes no `--sync*` flag, the web app registers no `/api/sync…` route, and Settings has no sync card.

## 2026-12-08

### Daily journal priorities are static again

- **The daily template no longer embeds live todo widgets** — `starters/starter_journal.md` (and the built-in `journal` stub) goes back to plain Markdown: `## My 3 priorities` and `## Remember` are three-item `- [ ]` checklists. A journal is a historical record, and a ` ```ptos ` todo widget re-resolves `due = "today"` against the current clock and changes as tasks are completed, renamed or deleted — so last week's entry silently showed today's list. The static checklists record exactly what was written that day.
- **Widget support is unchanged elsewhere** — note and Home embeds still accept `view = "todo"` (filters, add box, Undo), and the previous `due:today`/`due:tomorrow` add-box prefill plus the `due` echo in `_w_todo` stay, since they serve hand-authored widgets.
- **Existing data is untouched** — journals are never rewritten; an entry that already contains a fence keeps rendering until edited.
- **Tests** — `tests/test_planning_templates.py` replaces the two widget tests with static pins: no ` ```ptos ` fence in the starter, the exact three `- [ ]` lines in each of the priorities and Remember sections.

### Journal template file is now `templates/journal.md`

- **Renamed for consistency** — the journal template is `templates/journal.md` (matching `starter_journal.md`), and `get_note_template("journal", …)` resolves it. The `"daily"` category name still works, so callers and custom scripts are unaffected.
- **No legacy file fallback** — the old `templates/daily.md` name is no longer read; only `journal.md` (then `templates/note.md`) is used. `--init` and `--doctor --fix` seed `journal.md` whenever it is missing and never delete or modify an existing `daily.md`, so old file contents stay on disk but do not affect new journal entries.
- **Tests** — `tests/test_init.py` asserts `journal.md` is seeded, and `tests/test_planning_templates.py` pins that a stray `daily.md` is ignored.

### Weekly, monthly, quarterly and yearly review pages

- **Four review templates ship with PTOS** — `starters/starter_weekly_review.md` is replaced with the supplied version (adds `## 2. PROJECT CHECK` and renumbers the sections), and `starter_monthly_review.md`, `starter_quarterly_review.md` and `starter_yearly_review.md` are new. The daily starter becomes the supplied version verbatim: one Remember checkbox, a `## Project progress *(optional)*` section, and `-` reflection bullets. `_load_starter` registers all four review names, and `init_ptos()` / `doctor_check(fix=True)` seed `templates/<kind>_review.md` with `_write_if_missing` — existing customised templates and journal entries are never overwritten.
- **One resolver, two surfaces** — `ptos_service.get_review_templates()` resolves each kind independently (`templates/<kind>_review.md` wins, else the bundled starter), substitutes `{{week}}`/`{{month}}`/`{{quarter}}`/`{{year}}` (and `{{date}}`), and returns the default page name (`2026-W50`, `2026-12`, `2026-Q4`, `2026`). The New Page dialog offers all four and creates `notes/Reviews/<period>.md` through the ordinary `/notes/new-file` path; `ptos --notes review weekly|monthly|quarterly|yearly` creates the same file through the same resolver and refuses an existing one.
- **Existing installs keep their wording** — a customised `weekly_review.md` still wins while a missing `monthly_review.md` falls back to the starter; the resolver deliberately does not inherit `templates/note.md`, which `get_note_template` would use for a missing category.
- **Tests** — `tests/test_planning_templates.py` covers the new starter bodies, the built-in stubs, per-kind period names, custom-template override and the note-template trap; `tests/test_init.py` gains seeding/preserve/`--doctor --fix` coverage for all four reviews; `tests/test_notes_cli.py` covers create, refuse-existing, unknown kind and custom template.

### Todo add/edit modal fits a phone screen

- **Scrollable body, pinned actions** — the shared modal is now a flex column: the title stays at the top, the fields live in `.modal-body` (the only scroll container), and Cancel/Save stay in view at the bottom. Desktop keeps its 480px centred dialog and its field order; the change only moves the scrollbar from the whole box to the body.
- **Bottom sheet on mobile** — at `≤767px` the overlay aligns to the bottom and `.modal-box` spans the full width with rounded top corners, so the form uses the whole screen instead of a centred desktop card. `.modal-row` wraps and its fields get `flex:1 1 120px; min-width:0`, so the Priority/Due/Due Time row and the date/time inputs stop overflowing horizontally (native date/time widgets have a wide intrinsic minimum).
- **Advanced fields collapse** — Threshold & recurrence and Links & id are `<details class="modal-advanced">` blocks. They render open (the old layout) on desktop, where the summary row is hidden, and collapsed on mobile, set from `matchMedia('(max-width: 767px)')` each time the modal opens, so the common add path fits without scrolling. Values inside a collapsed section are still submitted unchanged.
- **Floating + on the Todo page** — the floating add button opens the todo add modal there (instead of navigating to the record form), and its offset now clears the bottom nav by the safe-area inset on phones with a home indicator. Other pages still open `/add`, and desktop still hides the button.
- **Tests** — `tests/test_todo_page_snapshot.py::TestTodoModalMobile` pins the CSS hooks (`.modal-body`, bottom-sheet rules, row wrap/min-width), the template/JS collapse wiring and the todo-aware floating button.

## 2026-12-07

### Windows launcher stops dirtying `run_ptos.ps1`

- **Clones no longer re-download the launcher** — `run_ptos.bat` jumps straight to launch when `.git` exists, because `run_ptos.ps1` pulls its own update on every run; the refresh overwrote a tracked file with the LF copy GitHub serves, while this repo checks `*.ps1` out as CRLF, so `git status` reported `run_ptos.ps1` modified after every launch even though `git diff` was empty.
- **Local launcher fixes survive** — that overwrite also silently replaced any edit to `run_ptos.ps1` being tested in a clone; the bootstrap now only writes the file where there is no clone to keep it current.
- **`.bat`-only installs still refresh on every launch** — no `.git` means no `git pull`, so the side-file download and the offline saved-copy fallback are unchanged. `if exist "%~dp0.git"` deliberately has no trailing slash, so a `git worktree` (whose `.git` is a file) is detected too.
- **Tests** — `tests/test_launch_scripts.py` pins the clone skip (the condition is present and appears before `curl.exe`) and keeps the non-clone refresh assertions.

### Daily and weekly planning templates

- **Daily journal is intention-first** — `starters/starter_journal.md` and the built-in `journal` stub are now plain Markdown with no frontmatter: `# Daily — {{date}}` followed by Intention, My 3 priorities, Remember, and an optional Evening reflection. New entries get it through the existing `templates/daily.md` path; existing journal entries are never rewritten.
- **Weekly Review page** — `starters/starter_weekly_review.md` (and a `weekly_review` `_load_starter` fallback) backs a new **Weekly Review** option in the Pages "New Page" dialog: `ptos_web._notes_page_templates()` reads `templates/weekly_review.md` else the starter, substitutes `{{week}}` (ISO week, e.g. `2026-W50`) and `{{date}}`, and the dialog prefills the name from `current_week` and the folder to `Reviews`, creating `notes/Reviews/YYYY-Www.md` through the ordinary `/notes/new-file` path.
- **Templates reach existing installs without overwriting** — `init_ptos()` and `doctor_check(fix=True)` write `templates/weekly_review.md` with `_write_if_missing`, mirroring the existing `templates/daily.md` step, so a customised template or an existing note is left untouched.
- **Tests** — `tests/test_planning_templates.py` covers both starter bodies, the `_load_starter` stubs, `{{date}}`/`{{week}}` substitution, weekly page creation/save/browse, and the custom-template override; `tests/test_init.py` gains init coverage for `templates/weekly_review.md` and the never-overwrite rule.

### Daily template priorities and remember as todo widgets

- **Priorities and Remember are live todo widgets** — the daily starter's `## My 3 priorities` and `## Remember` sections now hold ` ```ptos ` fences instead of a static list: priorities is `view = "todo"` + `due = "today"` + `add = true`, and Remember is `view = "todo"` + `project = "remember"` + `add = true` + `title = "Remember"`, so both render as interactive lists in the journal preview (complete with Undo, add task, project/context chips) instead of parked text.
- **Add box pre-fills a concrete due window** — `renderTodo` already pre-filled `project`, `context` and `priority` from the widget filters; it now also pre-fills `due:today`/`due:tomorrow` when the widget's `due` is one of those two buckets, so a task added from the priorities widget lands in the list it was added from. `overdue`/`upcoming`/`week`/`someday`/`none` have no single token and stay un-prefilled.
- **The resolved filters carry `due`** — `_w_todo` returns the `due` window in `result["filters"]` (it was already echoed on the "Open →" link), which is what the client prefill reads.
- **Tests** — `tests/test_planning_templates.py` asserts both fences parse and resolve to `kind == "todo"` with the expected filters, and `tests/test_todo_widget.py` pins the due prefill (today/tomorrow only) and the `due` filter echo.

## 2026-12-05

### Generic sync conflict detection

- **OneDrive-style siblings are detected** — `find_sync_conflicts()` gained a second pass (`_pair_similar_siblings`) that pairs a same-folder, same-extension file with the file whose name it extends with a conflict-looking decoration, so `2026-DESKTOP-ABC123.log` beside `2026.log` is caught without a vendor list. Pass A (`"conflict" in name`) still runs first and keeps its parsed device/timestamp metadata.
- **False positives guarded** — a decoration must contain `conflict`/`copy`, a date, or a machine-name token (6+ chars with a digit or uppercase); decorations beginning with an intentional-name word (`summary`, `archive`, `backup`, `bak`, `old`, `draft`, bare `copy`) never pair, so `Home (backup 2026-11-03 2240).md` stays a backup and `meeting-minutes.md` is not a conflict.
- **Real canonical required, no duplicates** — a sibling only counts when the original still exists; results dedupe by `conflict_path`, and a Pass A self-pair (e.g. `todo (conflicted copy).txt`) is replaced by the real canonical from Pass B. `.trashed-*` files and `.stversions/` directories remain excluded.
- **Tests** — `tests/test_sync_conflicts.py` covers the helpers, spec acceptance cases, and the backup/lowercase-suffix negatives.

### Launcher setup parity (Windows, Linux, Termux)

- **Windows dependency probe no longer kills the launcher** — `run_ptos.ps1` ran `import flask, tomli_w` with `2>$null` under `$ErrorActionPreference = "Stop"`; Windows PowerShell 5.1 turns redirected native stderr into a terminating `NativeCommandError`, so the expected `ModuleNotFoundError` on a fresh machine aborted the script before the pip install block ever ran (no flask, no tomli-w). A new `Invoke-Quiet` helper (scoped `Continue`, restored in `finally`) wraps every intentionally failing probe: both `Test-PythonLauncher` calls, `Test-PtosDeps`, `--sync-check`, and the winget/ensurepip runs.
- **Fresh installs install requirements unconditionally** — when `config/` is absent the launchers run pip without first interpreting a probe (daily launches keep the fast probe), and a pip missing for the chosen interpreter is bootstrapped with `ensurepip` on all three platforms.
- **Git is ensured before the clone on Linux and Termux** — Linux never installed git (README claimed it did) and Termux installed it after cloning, so a fresh device ended half-set-up on the first run; git is now detected/installed before `git clone`, and clone, `cd` and `--init` failures exit 1 with a clear message instead of continuing.
- **`--break-system-packages` only when pip supports it** — Linux pip < 23.0.1 (Ubuntu 22.04) rejected the flag as unknown, failing both install attempts where a plain install works; it is now detected from `pip install --help`.
- **The update check runs before dependencies and init on every platform** — a launcher that died before its own `git pull` could never receive a fix.
- **`run_ptos.bat` refreshes `run_ptos.ps1` on every launch** — the bootstrap only downloaded it when missing, so `.bat`-only users kept a stale launcher forever. It downloads to a side file and keeps the saved copy when offline.
- **Tests** — `tests/test_launch_scripts.py` executes the extracted `Invoke-Quiet`/`Test-PtosDeps` and `Test-PythonLauncher` under PowerShell to prove a failing probe cannot abort the launcher, and pins the redirection sites, git-before-clone ordering, unconditional first-run pip, `ensurepip`, the conditional `--break-system-packages`, and the `.bat` refresh.

## 2026-11-28

### Browse date-range groups

- **Range groups work again** — `get_group()` now scans records for explicit `from_date`/`to_date` windows as well as named time codes, so Browse grouped by month/day/year over a date range renders rows instead of an `UnboundLocalError`.
- **Regression test** — `/browse/run` pins a type-filtered `2026-04-01`–`2026-11-28` range grouped by month.

### Todo mobile navigation layout

- **Bottom nav stays pinned to the viewport** — the mobile bar is sticky instead of fixed, so a long Todo list no longer pushes it below the visible area.
- **Scroll container stays bounded** — `.main` gets `min-height: 0` so its flex item scrolls internally instead of stretching the page height.
- **Regression test** — static pins cover the sticky bar and bounded scroll area.

## 2026-11-20

### Todo mobile navigation

- **Bottom nav stays above page chrome** — the fixed bar now uses `z-index: 300`, between the floating add button and the more menu, with the stack documented next to the rule; desktop keeps the nav hidden and the main-area bottom padding unchanged.
- **Quick edit restores the shell** — opening a table quick-edit modal adds `quick-edit-mode` to `body`, and Cancel, Close, backdrop click, Escape (in the parent or iframe), successful save navigation, `pagehide` and bfcache `pageshow` all remove it.

### Todo area tokens

- **Structured field only** — valid `area:<slug>` tokens set the todo's `area` but no longer remain in the description, so `format_line` emits exactly one canonical token and repeated parse/edit/save cycles are stable.
- **Invalid tokens stay prose** — `area:Work` and `area:` remain description text without inventing an area; the last valid slug still wins.
- **Tests updated** — parse/format and widget/page assertions now expect descriptions without valid area tokens, plus a stable round-trip pin.

### Todo mobile rows

- **Round checkboxes** — removed the 44px `min-height` that stretched 22px `.todo-check` controls into ovals; the visual stays round with a transparent 44px tap area and token-based contrast.
- **Visible dark-theme checks** — unchecked controls use `var(--sub)` on `var(--bg)`, checked control colour uses `--text-on-accent`, and routine cards no longer fade the whole row for past/completed items.
- **Actions wrap below the row** — mobile `.todo-actions` move to a full-width second line with 40px targets, duplicate rules removed from `todo.html`, and the Done section's stray `</div>` no longer pushes priority/body/actions outside `.todo-row`.
- **Tests** — static pins cover the checkbox target/contrast, routine row fading, shared action CSS, Done-row structure, nav markup/stack, and quick-edit lifecycle.

### Generic Todo attributes

- **Any lowercase `key:value` token is structured** — Todo parsing stores arbitrary attributes on `Todo.attrs`, renders them once as `key:value` badges, and leaves invalid/reserved tokens in the description; `area:<slug>` remains a compatibility alias.
- **Generic filters and editing** — the shell and Todo widget discover attribute values from saved tasks plus the schema's area options, filter with `attr_<key>=<value>` URLs and `attrs` view specs, and edit attributes via single-select chips in the shared modal; saved views round-trip them through TOML.
- **Tests** — engine, service, widget, shell, modal, and JS pins cover attribute parsing, case-normalized filters, chip payloads, generic badges, and area back-compat.

### Todo attribute discovery

- **Schema fields stay out of the toolbar** — generic Todo attribute discovery now uses only `global_fields.area.options` plus attributes actually present in `todo.txt`, so record schema options no longer appear as filter selects or quick-pick chips.
- **Regression tests** — service and page tests pin that schema-only fields stay hidden while in-use attributes and the area fallback remain visible.

### Todo attribute filters

- **Catalog values stay inactive** — the attribute catalog now supplies dropdown and quick-pick options only; it no longer seeds active filters, so the group bar defaults to "All area" and no comma-joined `area:work,home,...` chip appears.
- **Active values render individually** — selected attributes produce one chip per value, and changing the area dropdown clears the legacy `area` filter with it; JS and page-state regressions pin the catalog/filter split.

### Legacy Todo page removed

- **One Todo surface** — `/todo` now always renders the shared page shell/widget Todo view; the old `web_templates/todo.html` page and its duplicate markup/scripts are gone.
- **Tests and baselines retargeted** — page, data-changed, routines, node, and inline-ratchet checks now read the shared shell/widget assets instead of the deleted template.

## 2026-11-14

### Areas shortcut is G A again

- **`G A` opens Areas** — the chord had been moved to `G V` (0f9bd3c) even though `G A` was free: the plain `A` key is Add Record, but a `G` chord never collides with a single-key shortcut. Entity stays on `G J`.
- **Docs corrected** — the Entity sections in `README.md` and `AGENTS.md` said `G V`; both now say `G J`. Tests follow the shortcut map (`tests/test_shortcuts.py`, `tests/test_chord_overlay.py`, `tests/test_area_pages.py`).

### Areas: clickable counts and generated area pages

- **Count tiles are links** — Open, Overdue, Due today and Records this month on `/areas` now navigate (`/todo?area=<slug>`, with `due=overdue`/`due=today`, and `/entity?field=area&value=<area>&time=tm`); Done stays a plain total. Record-only areas that are not valid slugs keep plain tiles so no link can 500 in `_area_slug`.
- **Area pages** — each area can have `notes/<area>/Home.md`, generated from `starters/starter_area.md` with `{{AREA}}`/`{{AREA_TITLE}}` filled. Cards link to the page when it exists and offer **Create area page** otherwise (`POST /api/areas/create-page`); creation is idempotent and never overwrites an existing `Home.md` or `template.md`.
- **New Folder seeds both files** — creating an area folder writes `template.md` and its `Home.md`, so the area page exists immediately.
- **Tests** — `tests/test_area_pages.py` (stat hrefs, non-slug areas, `page_path`/`has_page`, page creation, idempotency, invalid slugs, JSON-only route).

### Markdown pages open in preview

- **Preview is the default view** — the shared markdown editor (notes pages and journal) now opens in Preview instead of Edit, so a page reads first and editing is one click on **✎ Edit**. The old mobile-only Stacked default is gone; every viewport starts in Preview and the buttons switch modes as before.
- **Tests** — `tests/test_md_render.py::TestMdRenderWiring::test_editor_opens_in_preview_mode` pins the default mode and that it is actually applied at boot.

### Query Builder: non-query sections reveal again

- **Section strips hidden by class, not inline styles** — the Metrics/Dashboards/Aliases/Due/Boards/Habits/Calendars/Thresholds item strips carried `style="display:none;"` while `switchSection()` only removed `.d-none`, so clicking a tab never revealed them (only Queries ever showed). The strips now start with `.d-none` like every other toggled block.
- **Same fix on two dynamic blocks** — `#board-overlap-area` (shared-fields panel) and `#thr-value-num` (custom threshold target) were created with inline `display:none` but revealed with `classList.remove("d-none")`, so neither could appear.
- **Tests** — `tests/test_query_builder_sections.py` (rendered strip classes, tab/strip/section-list parity, classList-based switching, no inline `display:none` left in the template).

### Conflict hints pair only likely edits

- **Similarity-based hints** — a conflict-only record is suggested against an original only when both share a date and type **and** at least half of their `(key, value)` fields (the date counts as a field, `id` is ignored), scored as shared ÷ union. The most similar unclaimed original wins instead of the first, and each original is paired at most once, so a day with several unrelated expenses no longer offers a bogus Replace (the transport-60 vs staff-welfare-115 example scores ≈0.18 against the 0.5 threshold).
- **Quoted values compare correctly** — hints parse lines through `safe_parse_line`, so `category="staff welfare"` is one field rather than several tokens.
- **Duplicate originals** — claimed originals are tracked by index, so two identical originals on the conflict side pair independently.
- **Clearer label** — the hint row now reads "Most similar date+type record:" instead of "Same date+type as:".
- **Tests** — `tests/test_sync_conflicts.py` covers the unrelated same-day pair, best-match selection, one-pair-per-original, quoted values, duplicate originals, the 0.5 boundary, note-only edits, and the type gate.

### Areas pages move into notes/Areas/

- **One shared area template** — area pages live under `notes/Areas/<slug>/Home.md` and inherit `notes/Areas/template.md`; a per-area `template.md` still wins for its folder (the normal inheritance rule)
- **New Folder → Areas** — choosing an area in the New Folder dialog creates `Areas/<slug>/` with a filled `Home.md` (the typed folder name is ignored); plain folders are unchanged
- **One-time migration** — legacy `notes/<area>/` folders that contain `Home.md` move into `notes/Areas/<area>/` on startup and lazily on first area-page creation, taking every file inside them; favorites, `[home] page` and `project.*.notes_path` are retargeted automatically, and nothing is rolled back if a hook write fails
- **Placeholder fill** — notes created under `Areas/<slug>/…` (except `template.md`) have `{{AREA}}/{{AREA_TITLE}}` filled in from the area slug
- **Tests** — `tests/test_area_pages.py` (new layout, shared template, inheritance override, placeholder fill, migration, home/favorite retargeting, legacy fallback, `G A` shortcut)

## 2026-11-13

### Area follow-up (AF1–AF7)

- **Areas index (`/areas`)** — every area gets a card with open/done/overdue/due-today todo counts and this month's record count; the title links to `/todo?area=<slug>`, and the card shows **View notes** when `notes/<area>/` exists (otherwise a muted "No page yet"). The card is a `div` with the title as the only anchor, so no link is nested inside another.
- **Schema-aware area list** — `get_todo_areas_with_fallback()` merges the schema's `global_fields.area.options` (order preserved) with todo areas already in use but not configured, deduped with the extras sorted. `/todo`, the todo widget and the areas index all use it, so a configured option with no tasks still appears; the old duplicate `return []` is gone.
- **Area notes pages** — creating a notes folder from **New Folder** with an `area` writes the area template as its `template.md`, and new notes in that folder inherit it through the normal template resolution.
- **Keyboard chords** — Areas is `G V`, Projects is `G P`, Entity is `G J`; the generated help overlay and the shortcut/chord tests follow.
- **Starter area page** — `starters/starter_area.md` documents Now, Plan (quarter/year/someday), Log, Reflections, Reviews (weekly/monthly/quarterly), Tasks and Records as live `ptos` widget blocks, with no unresolved placeholder tokens.
- **Todo area tokens** — a line with duplicate `area:` tokens keeps both tokens in the description and the last one wins as the parsed area.
- **Capture** — `POST /api/capture` accepts an `area`, so a quick record lands in the right area.
- **Tests** — `tests/test_area_pages.py` (index counts, schema/record/in-use areas, page link branches, no inline style or hex colours, no link-wrapped cards, one area queryable across two record types), `tests/test_starter_area.py` (the starter parses and every widget validates), `tests/js/md_tokens.test.js` (`{{AREA}}`/`{{AREA_TITLE}}` stay literal).

### Add page: presets card and broken toggle fixes

- **Paste Add / Dry run feedback restored** — the C7b utility-class migration swapped `style="display:none"` for `.d-none` (which is `display:none !important`) but left `box.style.display` in the handler, so `#paste-result` could never be revealed and the buttons looked dead. Toggles now use `classList` add/remove.
- **Same root cause fixed on** `#threshold-match-area` (threshold preview never appeared), `#preset-dialog` (Save as Preset never opened), `#preset-msg` (errors invisible) and `#multi-msg-add` (multi-preset messages invisible). `#preset-dialog` carries `d-flex` so showing is just removing `d-none`.
- **Presets moved into their own card** — QUICK PRESETS and MULTI PRESETS now sit in a `#presets-card` above **Select Record Type**, which holds only the type grid. The card renders only when presets exist, and `#multi-msg-add` is emitted once.
- **Instant-only presets** — the preset script is gated on `frequent_presets or multi_presets` instead of `multi_presets`, so an instant quick preset without any multi preset no longer calls an undefined `addMultiPreset()`.
- **Tests** — `tests/test_add_page_toggles.py` (no `style.display`, class-based toggles, presets card is a sibling above the type card, no empty card, instant-only script).

### Home Quick Add: per-chip preset controls restored

- **Instant/delete on every home preset chip** — `_quickAddHtml` renders both the frequent and the remaining presets with the same chip builder as `/add`, so each chip carries the ⚡ instant toggle and × delete (and ✎ edit for instant) instead of hiding them.
- **Dead Manage UI removed** — the D4-11 "Manage presets" tidying left `openManagePresets()` undefined (`Uncaught ReferenceError` on click), an unwired ⋯ dropdown, a dead Edit `<button>`, and `.preset-manage-*`/`.simple` CSS behind it. That button, the ⋯ panel, the two one-off chip renderers and their CSS are gone.
- **Tests** — `tests/test_home_widgets.py` pins both groups to `_presetChip`, its two controls, and the absence of the dead names/CSS; `tests/js/home_quick_add.test.js` mounts the widget and asserts ⚡ posts `/api/preset_instant` and × posts `/api/preset_delete`.

## 2026-11-11

### Area pages: todo `area:` filter and widgets

- **`area:` on todos** — `Todo.area` parses the first `area:<slug>` token (invalid/empty values stay in the description), round-trips through `format_line`, and is handled by `edit_todo`, `batch_edit_todos` and `filter_todos`. Slugs are `[a-z0-9_-]+`.
- **Saved views and embeds** — `area` joins the saved todo view filter keys (`TODO_VIEW_FILTERS`/`TODO_VIEW_KEYS`) and the engine lint key list, so `["todo.NAME"]` with `area = "work"` loads; `_w_todo` passes it to `query_todos`, echoes it in `result.filters`, and adds `area=` to the widget's `/todo` link.
- **Task summary widget** — `todo_summary` gains an optional `area` key (counts only that area's tasks, links to `/todo?area=…`).
- **Gallery options** — new `get_todo_areas()` service helper and `todo.areas` option source; the todo widget's Area chips now list real areas instead of projects. The starter's commented todo view documents `area`.

- **Todos page area filter** — shell toolbar renders an area <select> when tasks have areas; selecting it filters the list and persists in saved views; quick-add appends the active area token; quick-pick Areas chips write area tokens; autocomplete lists known areas.
- **Area chip on tasks** — .todo-area badge in each task row (class only, no inline style); active filter state adds .todo-area.active for visual feedback via CSS.
- **Widget spec and page state** — shell widget spec includes area when provided; page_state.todo.filters.area and page_state.todo.areas list exposed for client-side hydration.
- **Service round-trip** — save_todo_view now extracts and validates the area slug; todo widget embed resolves area from inline spec or saved view.
- **Invalid slug handling** — non-slug area values raise a friendly error instead of silently dropping the filter.
## 2026-11-07

### C8: Widget tone + icon (frontend)

- **Backend tones** — Added `tone` to all 16 widget registrations in ptos_service.py
  (dashboard: chart-1, metric: chart-2, threshold: success, board: chart-5,
  habit: chart-3, calendar: chart-4, due: warn, project: chart-6, todo: chart-7,
  query: chart-8, records: chart-1, todo_summary: chart-8, journal: chart-2,
  capture: chart-3, quick_add: chart-4, quick_add_multi: chart-5,
  time_picker: chart-6)

- **Widget renderers** — widgets.js: added `_WIDGET_ICONS` SVG map + `_iconHtml()`;
  updated 15 render functions to apply tone `border-left` and prepend icon to card titles

- **Widget picker** — widget_picker.js: `_card()` now accepts `tone` for left-border
  coloring on all gallery cards (starters, kinds, recent, categories)

- **Test baselines** — Updated inline_style_baseline.json (widgets.js: 95,
  widget_picker.js: 2) and inline_color_baseline.json (widgets.js: 1)

- **Fix** — test_default_off now mocks svc.get_config to test default from
  starter config, not user's overridden config

### D3a: Inter variable font

- **Downloaded** InterVariable.woff2 (352 KB) to web_static/fonts/
- **Added** @font-face in base.css after light theme :root block
- **Updated** body font-family to use Inter with system fallbacks

### C7b: Utility class migration (query_builder.html)

- **Migrated** all inline styles in query_builder.html to utility classes
  (d-flex, gap-*, mb-*, text-*, d-none/d-block, classList.toggle)
- **Replaced** inline `style="..."` with utility classes across HTML + JS
- **Converted** `style.display` toggles to `classList.add/remove/toggle("d-none")`
- **Reduced** inline style count from 237 to 224 (13 fewer)
- **Updated** inline_style_baseline.json
- **All tests pass** (3963 Python + 81 Node)

### C7b: Utility class migration (schema_builder.html)

- **Migrated** inline styles in schema_builder.html to utility classes
  (d-flex, gap-*, mb-*, d-none, classList.toggle, alert classes)
- **Converted** `style.display` toggles to `classList.add/remove/toggle("d-none")`
- **Reduced** inline style count from 182 to 171 (11 fewer)
- **Updated** inline_style_baseline.json
- **All tests pass** (3963 Python + 81 Node)

### C7b: Utility class migration (settings.html)

- **Migrated** inline styles in settings.html to utility classes
  (d-flex, gap-*, mb-*, d-none, classList.toggle, alert classes)
- **Converted** `style.display` toggles to `classList.add/remove/toggle("d-none")`
- **Reduced** inline style count from 167 to 39 (128 fewer)
- **Updated** inline_style_baseline.json
- **Fixed** test_settings_reuses_view_toggle_style to match actual HTML class format
- **All tests pass** (3963 Python + 81 Node)

## 2026-12-14

### Explicit folder organization for queries/metrics/dashboards/thresholds

- **Folder field on all item editors** — Queries, metrics, dashboards and thresholds editors now have a **Folder (optional)** field; values like `finance` or `finance/expenses` (max 3 levels) are written to `queries.toml`. Clearing the field removes the folder (goes to Unfiled).
- **Queries page folder strip** — All / detected folders / Unfiled filter chip list with search. Folder selection reflected in URL (`?folder=...`). Explicit folders take priority over auto-prefix folders.
- **Query Builder** — Folder editor in query entry, metric, dashboard and threshold cards; `folder` carried through `buildCfgForSection()`/save payloads.
- **Bulk move** — `POST /api/queries/bulk-move` with `{"items":[{"kind":"queries|metrics|dashboards|thresholds","name":"..."}], "folder":"A/B"}` clears or re-assigns folders programmatically.
- **Names unchanged** — query/metric/dashboard/threshold names are never modified; only the `folder` value changes.


---



---

## 2026-11-05

### Dark-mode token system & inline colour migration (A1–A5)

- **Tint tokens** — Added `--tint-1..16`, `--tint-success`, `--tint-error`, `--tint-warn` (14% colour-mix on `--card` in light, `--chart-*` in dark); contrast test `test_tint_tokens_contrast` pins ≥4.5:1 in both themes.
- **Inline colour migration** — 150+ hardcoded hex colours replaced with semantic tokens:
  - `board.html` (47 → 0): dashboard highlight swatches now use `--hl-*`/`--tint-*`
  - `routines.html` (27 → 0): context colours now reference dashboard tokens (`--hl-*` borders, `--tint-*`/`--*-lt` backgrounds); green now matches dashboard `--hl-success`
  - `settings.html` (58 → 0): Syncthing status, theme picker, dashboard highlights, Syncthing JS all use `--error`/`--warn`/`--success`/`--sub`/`--hl-*`
  - `editor.html` (18 → 0): error box, dark editor, warning box, go-to-line flash use `--error-lt`/`--surface-2`/`--warn-lt`/`--accent-lt`; syntax highlighting kept via `allow-color` comments
- **Context token standardization** — Routine context colours now use `--hl-*` borders and `--tint-*`/`--*-lt` backgrounds, matching dashboard/board cards exactly; dark theme uses `--*-lt` tokens for visible backgrounds
- **Inline colour ratchet** — New `tests/test_inline_color_ratchet.py` + `tests/inline_color_baseline.json`; counts only go down, allow-color comments for syntax highlighting
- **Utility classes** — Added `.u-text-on-accent`, `.u-bg-*`, `.u-text-*`, `.u-border-*`, overlay classes for inline style migration

### CI/Enforcement improvements

- **P1** — Removed `--no-verify` advice from pre-commit hook (both test failure and changelog gate)
- **P2** — Added `scripts/check_changelog.sh` + CI `changelog` job with `fetch-depth: 0`
- **P3** — Added `node --test "tests/js/*.test.js"` step to pytest job (covers `page_shell.test.js`)
- **P8** — Added B1 widget renderer tests (`tests/js/widgets_summary.test.js` + `TestB1WidgetRenderers`) and B3 entity chip test (`test_entity_chips_have_no_redundant_tooltip`)
- **P4/P5/P6** — AGENTS.md HARD RULES block, `.kilo/kilo.jsonc` with deny rules, `.mailmap` + fixed author email

### Infrastructure

- **C1** — Dropped Inter `@font-face` (missing `inter.woff2`); added `tests/test_css_urls.py` to assert CSS `url()` targets exist
- **A1** — Inline colour ratchet test + baseline (`tests/test_inline_color_ratchet.py` + `tests/inline_color_baseline.json`)
- **Utility colour classes** — `.u-text-on-accent`, `.u-bg-error-lt`/`.u-bg-warn-lt`/`.u-bg-success-lt`/`.u-bg-surface-2`, `.u-bg-*`, `.u-text-*`, `.u-border-*`, overlay classes for inline style migration
- **`--text-rgb` token** — For rgba overlay utilities (light/dark)
- **`--text-on-accent` token** — White in light, dark in dark, for text on accent backgrounds

### Tests

- **3,962 pytest** + **79 Node.js** tests pass
- New: `TestB1WidgetRenderers`, `test_emb_stat_uses_flex_and_gap`, `test_entity_chips_have_no_redundant_tooltip`, `TestPreCommitHook`, `TestWorkflowShape::test_changelog_job_exists`, `test_tint_tokens_contrast`, `test_inline_colour_ratchet`, `test_css_urls`, `TestB1WidgetRenderers::test_node_suite`

## 2026-11-05 (original)

### Dark mode — focused form fields stay readable

- **Focus background** — `input:focus`/`select:focus`/`textarea:focus` set a literal `background: white` while the text colour stayed `var(--text)`, which is light in dark mode, so focused textboxes rendered grey-on-white and were unreadable. They now use `var(--card)`; a static test pins the focus rule to theme tokens (no literal white or hex).

### Routines — a single "Now" marker in the right card

- **One marker** — the card view inserted "Now: …" into every context card (Morning, Afternoon, Evening) because the JS looked for the first item after the current time in each card. The marker is now rendered server-side only in the card matching the current time of day (morning <12, afternoon <17, evening <21, else night), positioned before the first item still ahead; the JS now only dims past items.
- **Tests** — `tests/test_routines.py::TestRoutinesNowMarker` pins the period mapping, exactly one marker in the matching card, its position between past and future items, and no marker when no card matches.

### Habits — completed days before the window are visible

- **Leading cells are real dates** — the summary counted Monday-floored padding days (`days_done`/`total_days` use `grid_start`), but the first month block started at the window's first day, so attendance logged just before the window (e.g. Oct 28–30 in a November view) was counted but never drawn. The first block now renders those real leading dates, so completed cells appear; later blocks keep blank leading cells.
- **Theme tokens** — the legacy `.habit-cell.on` uses `var(--success)`/`var(--bg)` instead of `#2ECC71`/`white`, and the page-shell habit cell's success text uses `var(--bg)`, keeping contrast in both themes.

## 2026-11-04

### Todo cache freshness and read-failure fallback

- **Synced todo edits are picked up** — `load_todos` cached a file on `(mtime_ns, size)`, but Syncthing preserves the sender's mtime, so a same-size delivery looked unchanged and kept serving the old parse. The cache key now includes `st_ctime_ns` and `st_ino`, which change when a file is replaced.
- **No more phantom empty list** — after 8 unstable read brackets `load_todos` returned `[]`, so a busy writer could render the todo page empty. It now falls back to the last good snapshot (or the best-effort parse if there is none).
- **Read errors don't poison the cache** — an `OSError` (e.g. a Windows sharing violation) used to fall through and publish an empty snapshot under the new stat. It now returns the last good snapshot and leaves the cache untouched.

### Home dashboard — per-query time windows are honoured by default

- **B4 fixed** — the dashboard widget forced its own default window (`tm`) onto every card, so a query configured for `time = "td"` ("Expense today") showed the month's total and the "This month" caption. With no explicit time selection the dashboard now lets each query/metric use its own configured window; picking a window still overrides all cards, and the caption follows each card's own window.

### Design system — migrate the last hardcoded radii, shadows and font sizes

- **Tokens, not literals** — every `border-radius`, `box-shadow` and `font-size` outside `:root` now uses the scale (`--radius-xs/sm/md/lg`, `--shadow-1/2/3/up`, `--fs-*`); the ratchet baseline is 0 for all four counts (hex was already 0).
- **Three gaps filled** — added `--fs-2xl` (28px stat values), `--shadow-up` (the pinned markdown toolbar casts upward) and `--radius-xs` (2px swatches/checkboxes). All three are defined in the light and dark token blocks.
- **Focus ring** — `.todo-pri.active` drew a 2px fake border with `box-shadow`; it is now a real `outline` at the same offset, so it can use `currentColor` without inventing a shadow token.
- **Ratchet fix** — `is_allowed_radius` accepts multi-part values built from `0` plus radius tokens (e.g. `0 var(--radius-md) var(--radius-md) 0`), which the old exact-match check rejected.

## 2026-11-03

### Settings — remove obsolete home/default-dashboard controls

- **Settings cleanup** — removed the obsolete "Home Page Thresholds" filter and the "Default Dashboard" selector (home note embeds its own dashboard widget); dashboard highlights remain.

### Todo shell — legacy group-by bar, saved-view disclosure, priority fixes

- **Group-by bar matches legacy** — the shell rendered the tabs and ☐ Select as unstyled native buttons; `page_shell.css` now carries the legacy bar (full-width card, `10px 14px` / `14px` tabs, stretched Sort select and Select with separator borders, accent `.active` state) and scrolls horizontally on phones. The legacy `todo.html` sizing was enlarged to match.
- **Real tablist keyboard support** — the four group tabs are `role="tab"` inside the `role="tablist"` bar with roving `tabindex`; ArrowLeft/ArrowRight wrap focus and Home/End jump, while activation stays on click so arrowing fires no refresh. `syncChrome()` now updates `.active`, `aria-selected`, and `tabindex` after a saved view loads.
- **Saved views collapse** — the saved-view row is a `<details>` ("Saved views · <active view>") that defaults closed and remembers its open state per device in `localStorage["ptos.todo.savedOpen"]`.
- **Active filters sit under the search box** — the chip row ("Project: +home", "Routines hidden", …) and its Clear filters button moved from below the group-by bar to directly under the search field, with the Hide routines checkbox alongside them; the empty row collapses itself so there is no blank gap when no filter is active.
- **One quick-pick owner** — `todo_popups.js` still bound focus/blur on the same add input and could close the chips behind the toolbar; that wiring is removed. The toolbar now owns open-on-focus, close-on-blur (unless focus stays in the form/chips/toggle), the `aria-expanded` toggle button, and clears `.selected` chips after a successful add.
- **Explicit priority wins** — `(X)`/`pri:X` is hoisted to the front from anywhere in the line, the first occurrence wins over duplicates, and it suppresses the word rules so `high`/`low` stay in the description instead of being silently consumed; `pri:` accepts any letter A–Z.

## 2026-11-02

### Windows launcher — update check no longer aborts

- **Pull can't kill the launcher** — `run_ptos.ps1` ran `git pull` under `$ErrorActionPreference = "Stop"`; PowerShell 5.1 turns a native command's stderr into a terminating `NativeCommandError`, and git prints routine progress ("From github.com:…") there even on success, so the launcher died mid-update and left the window on "Press any key to continue". The git fetch/pull block now relaxes the preference to `Continue` inside a `try/finally` (restoring it afterwards), so a failed update still falls through to the "continuing with local version" message instead of aborting.
- **Regression pin** — `tests/test_launch_scripts.py` asserts the pull line keeps its stderr redirected (`pull --ff-only origin main 2>$null`).

### Wave 3 todo shell — interaction parity gaps

- **Threshold popup survives outside clicks** — the outside-click whitelist still named the retired `.todo-thr-badge`; it now matches the rendered `.todo-context[data-field="threshold"]`, so picking a date no longer closes the popup on the first click.
- **Help card renders on the shell** — the shell's help markup had a duplicated/stray `<div class="todo-help-toggle"` and an inline `display:none` that beat `.todo-help-card.open`; both are fixed, and the help-card CSS (plus `.sel-bar`) now lives in `page_shell.css` instead of only the legacy template.
- **Collapsed sections persist after a refresh** — `page_shell.js` mounts `PtosTodoList` against the widget host and re-mounts on mutation (idempotent per node), so section open/closed state survives the widget's `ctx.refresh()` repaint.
- **Toolbar chrome re-syncs after chip edits** — `syncChrome()` now writes filter values back into the project/context/priority/due/group/sort selects and the search box, so removing a chip or clearing filters can't leave a stale select behind.
- **Search filter clears when the box empties** — submitting an empty search now emits `search = ""` instead of keeping the previous query in `filters.search`.
- **Link autocomplete shares the id list** — the shell's `/api/link-ids` fetch now fills `window._linkIdItems` and the `#link-id-list` datalist (as the legacy page did), so the task modal's Id/Links fields autocomplete.
- **Priority labels come from config** — `[todo] priority_labels` is injected into the `window.PTOS` shim and read by `renderTodoRow`, so row tooltips honour custom labels on the shell.
- **Select mode survives a widget refresh** — `renderTodo` renders the selection bar and `sel-mode`/`selected` row classes from the live `_selMode`/`_selLines` state, so a refresh no longer silently exits bulk-select.
- **`n` focuses the shell add box** — the shortcut now targets `[data-todo-add-input], .todo-add-input`, not the legacy-only `.todo-add-input` selector.
- **Dead code removed** — the duplicate threshold-badge builder in `widgets.js`, the unreachable second link handler in `widget_host.js`, and the unreachable `__PICKER__` branch in `todo_autocomplete.js`.

## 2026-10-30

### Wave 3 todo shell — delete path and test stabilisation

- **Row delete works on the shell** — `widget_host.js` posted to a non-existent `/api/todo/delete`; it now posts to `/todo/delete` (open) or `/todo/delete-done` (completed) with the row's `expect` guard and surfaces a failure toast instead of an unhandled promise rejection.
- **Modal delete stays off the todo page** — `todo_page`'s shell branch passes `show_delete=False` (routines keeps it), so row ✕ is the single delete affordance and the modal invariant holds again.
- **Hide-routines parity tests re-pointed** — the four `TestTodoPageHideRoutines` tests now assert the inlined `window.PTOS_PAGE` hide-routines flag, the `#page-data` row set, and the toolbar JS chip strings, instead of legacy template markup that no longer renders on the shell.

## 2026-10-29

### Wave 2 Browse and Queries page migration (Phase 1 + Phase 2)

- **Browse migrated** — inline JS (431 → 117 template lines) moved into `web_static/js/browse_controller.js` (348 lines); `?legacy=1` keeps the original template at `web_templates/browse_legacy.html`
- **Queries migrated** — inline JS (276 → 82 template lines) moved into `web_static/js/queries_controller.js` (221 lines); `?legacy=1` keeps the original template at `web_templates/queries_legacy.html`
- **G0 characterization** — `tests/test_browse_page.py` locks `/browse` GET output and `/browse/run` POST behavior (16 tests)
- **G6 code gate (measured)** — Browse: 314 template lines deleted vs 358 added (348 controller + 10 route legacy branch) — added > deleted by ~44. Queries: 194 deleted vs 238 added (221 controller + 17 route legacy branch) — added > deleted by ~44. Strict G6 (deleted > added) is **not** met for either page; legacy templates are preserved and `?legacy=1` remains available, so per spec fallback (keep page, share components) applies pending reassessment. Legacy template copies (431 + 276 lines) are preservation, not new logic, and are excluded from the "added" count
- **G7** — old templates stay reachable via `?legacy=1` for one week of phone use before any deletion

### Wave 3 Todo page parity

- **Edit button wired** — `data-todo-act="edit"` handler added to `widget_host.js`; reads fields from row data attributes and calls `openEdit`/`openEditDone`
- **Link button fixed** — prompt now appears first; retro-id only generated when user enters a target (prevents stray id generation on cancel)
- **Pomodoro button fixed** — inline onclick quoting corrected (double→single quotes) so the handler fires
- **Missing row elements restored** — delete button (✕), pomo stop button (⏹), threshold badge, priority label in title

---


### Wave 3 Todo page T1

- Todo now renders in the shared page shell at full content width with server-inlined task data, quick add and form add controls, filter/search/group/sort controls, active filter chips, routine visibility, and collapsible task sections. The previous page remains available with `?legacy=1` during migration.
- The Markdown slash menu can add the default Todo task list directly; saved Todo views remain available through the widget gallery.
- Todo filters can be saved, selected, updated, and deleted as `todo.NAME` entries from the Todo page. Saved views can be inserted into custom pages from the widget gallery.
- Added shell and filtered-row parity coverage against the legacy page, plus client tests for toolbar state, widget updates, and section persistence.

### Wave 3 Todo page T2 (in progress)

- Done tasks now render a delete button in the widget body; clicking it calls /todo/delete-done with the row's expect guard and shows a toast on success or failure.
- Complete, undo, and delete-done failures caused by a stale expect (task changed on disk) now surface as "Task changed on disk" and trigger a refresh instead of a generic error message.
- CSS for the done-task delete button added to components.css.

### Wave 3 Todo page T2 (continued)

- Add-input text is now preserved across widget refreshes (snapshotted before re-render and restored after), so a data-changed or action-triggered refresh no longer wipes typed text.
- Widget validation no longer rejects an empty priority (All priorities) in the gallery form.

### Wave 3 Todo page T3 (in progress)

- Date/threshold popup extracted into shared 	odo_popups.js module; clicking a due badge opens the date picker with quick options (Today, Tomorrow, This week, etc.) and custom date/time picker.
- Priority popup extracted into same module; clicking a priority badge opens the priority picker with all A-D options plus None.
- Popups use ctx.refresh() instead of page reload, preserving scroll position and state.
- Popups wired into widget mount via event delegation on .todo-due-badge and .todo-pri elements (full mode only).

- Recurrence popup extracted into 	odo_popups.js (popupEditRec, pickFieldRec); recurrence badge rendered in widget row and wired to popup on click.

- Threshold badge rendered in widget row (	odo-thr-badge) and wired to date popup with field="threshold".

- CSS for recurrence and threshold badges added to components.css.
- T3 popups (date, priority, recurrence, threshold) are complete; custom date/time picker uses the global openDTPicker from date_picker.js.

- Quick-pick chips (Due, Priority, Projects, Contexts, Threshold, Repeat) added to page shell for todo pages, with toggle/select/pick-date logic in 	odo_popups.js.

- Quick-pick chips now auto-open on add-input focus and auto-close on blur, matching legacy behavior.

- Quick-pick chip styles (.add-chip, .chip-group-card, .chip-toggle-bar, etc.) added to components.css so they render consistently with the rest of the project.

- Quick-pick chips moved into the toolbar (below the add input) with event delegation for toggle/select/pick-date; no longer a separate section below the toolbar.

- Quick-pick chip selection is now mutually exclusive within each group (Due, Priority, Threshold, Repeat): clicking a chip clears siblings and only the clicked chip is highlighted; clicking again deselects.

- Field popup now closes when clicking outside (matching legacy behavior).

- Add-input autocomplete module (	odo_autocomplete.js) with prefix-aware suggestions for +, @, due:, 	:, 
ec:, pri:, (, and links:; keyboard navigation (arrows, Enter, Escape); positioned dropdown; click-to-select.

- Bracket autocomplete wired to add and search inputs via shared ttachBracketAutocomplete.

### Wave 1 page shells

- Thresholds, Due, Calendar, Projects, and Habits now render through the shared full-size widget shell with server-inlined first paint. Time and selector changes update widget data in place and keep the URL in sync; calendar and habit month arrows are included. Legacy pages remain available with `?legacy=1` during the phone review window.
- Restored Calendar cell borders and the green GitHub-style completed-day grid on Habits. Toggleable habit days now have click and keyboard affordances, and successful toggles update their cell and counts in place. Project note links keep their `.md` target while showing the extension-free title.
- Added page characterization/data parity coverage and client tests for custom time, month navigation, habit toggling, and project note titles. The focused Python checks passed (196 tests); the page-shell Node tests passed (4 tests).
- **G6 preliminary source count:** 661 lines added and 43 removed outside tests. The old templates remain for G7 rollback, so the code gate has not passed; do not start Wave 2 until the phone review and cleanup measurement are complete. Phone behavior and first-paint performance also still need manual checks.

## 2026-10-26

### Pages and Home actions

- The Notes interface is labeled Pages. Page creation now selects a destination folder and Blank, Dashboard, Project, or folder templates. Page menus offer Pin to menu and Make this my home; Favorites now appears as Pinned pages.
- Home has an edit mode for configuring, duplicating, reordering, and removing widget cards, with phone and desktop previews and an undo action. Changes save through the existing revision-checked page save route.
- The Habits controls now include previous and next month navigation. Due rows continue to open their records, with an explicit Open action; threshold rows remain links in the shared preview renderer.
- Browse tables now offer an optional edit-in-dialog action that reuses the existing record edit form.
- The Browse edit dialog hides the embedded page navigation, and history tags in Add/Edit forms are collapsed until opened.

### Page migration Part A fixes

- Board widget results now serialize set-like values as JSON arrays, and widget resolution isolates serialization failures to one item with a generic client error. HTTP coverage checks every registered widget kind and failure isolation.
- Markdown rendering preserves escaped `{{tokens}}` outside code spans and fences.
- The widget picker skips the redundant default-only saved-item step; tests cover zero and multiple saved choices.
- Moved the add-flow/gallery spec into `docs/specs/`. JavaScript test wrappers skip locally with `npm ci` guidance when Node or jsdom is missing, and fail in CI. README setup now documents `npm ci`.
- Invalid `[home] page` paths now use the built-in fallback and emit one warning per process.
- **Tests:** added HTTP resolver, Markdown escape, picker flow, and home-path fallback coverage.

### Windows launcher reliability

- **One resolved interpreter** — `run_ptos.ps1` now probes `py -3.13`, `py -3.12`, `py -3`, `py`, then `python` (first ≥3.11 wins), normalizes the choice via `sys.executable`, and uses that exact path for pip, `--init`, `--set-name`, `--sync-check` and `ptos_web.py`.
- **Post-winget re-detect** — after installing Python, the launcher re-runs the full probe and falls back to `%LocalAppData%\Programs\Python\Python313|312|311\python.exe` (and `%ProgramFiles%`); if it still cannot find one it exits 1 with the close/re-run and manual `winget` instructions.
- **Full dependency gate** — the Flask-only check is gone: launch requires `import flask, tomli_w`, runs `"$pythonExe" -m pip install -r requirements.txt` when needed (or with `PTOS_FORCE_PIP=1`), retries verbose, re-checks imports, and **exits 1 without starting the server** on install/import failure. The import check is repeated just before launch.
- **Linux/Android parity** — both shell launchers use the same flask+tomli_w gate, honor `PTOS_FORCE_PIP=1`, retry pip verbosely, and hard-fail (exit 1) instead of launching with missing deps.
- **Tests:** extended `tests/test_launch_scripts.py` (probe order, `sys.executable` normalization, known-location fallback, fatal dependency paths, force-pip, pre-launch gate ordering, shell parity).

---

## 2026-10-24

### Markdown widget add flow

- The Blocks `+` controls now open the widget gallery directly. The gallery starts with a compact strip of six quick starts, category tiles with counts, and recent widgets. Saved items include a short description and type tag, with searchable lists.
- Widget picks open the existing live preview form before insertion. Capture, quick-add, journal, and todo summary widgets skip the form; Back or closing the gallery leaves the page untouched. The widget form exposes Add widget and Back labels for this flow.
- The catalog now marks quick-add kinds, limits are hidden for widgets that do not use row counts, new Journal and Task summary starters are available, and duplicate starter labels are prevented by tests. Saved-item options retain `values` and can return described items with `detail=1`.
- Widget validation now applies shared field metadata in both the form validator and embed resolver, including minimum row limits and single-letter todo priorities.
- The `/` menu filters matching categories, widget kinds, and text blocks as you type; arrow-key navigation scrolls the active choice into view. Gallery search remains available from the menu.
- Markdown sanitization removes inline styles and drops inputs other than disabled checkboxes. Task-list rendering keeps one checkbox per item in Blocks view; remote images remain allowed.
- The editor's separate Colour view now applies heading colors to the token classes it actually renders; normal text entry stays in the textarea.
- Blocks view mounts live widgets through the shared widget host, including the interactive time picker, and refreshes them when its page time window changes. `live = false` retains static rendering.
- Moved the two committed home/widget design specs under `docs/specs/`.
- **Tests:** Added catalog, descriptions, and resolver parity coverage; extended markdown renderer sanitization tests.

### Interactive widgets in markdown previews

- Widgets in note and journal previews now mount through the interactive widget host by default. Records tables get their interactive table controls, thresholds retain their Browse links, and capture/quick-add widgets use their interactive actions. Set `live = false` for a read-only block; preview actions do not edit or autosave the markdown note.
- The widget form exposes this as the advanced **Interactive in note preview** option, defaulting to on.
- A Markdown `time_picker` applies its selected range to every time-aware widget in that page's preview, including dashboard items and thresholds. With no selection, dashboards use their configured window. This works in Home and in note/journal editor previews; changing the picker refreshes the preview in place.
- The picker is a `view = "time_picker"` widget with a gallery starter. New Home notes include it; existing Markdown Home pages show a picker only when their source contains a time-picker block. The legacy picker remains on the built-in non-Markdown Home view. The shared Markdown embed resolver passes the selected page window to each time-aware widget. The dashboard widget no longer exposes or accepts `per_query`.
- The widget gallery hides the time-picker option once a page already has one; if duplicate fences are pasted into the source, only the first mounts and later ones show an error. Time-aware widgets label the inherited window while a page selection is active.

### Phase 3 (home-note spec): the home page is now a note

- **Home is a real markdown note** — the first `/` visit creates `notes/Home.md` from a default template (a `{{greeting}}, {{name}}` heading plus one fenced ```` ```ptos ```` widget per section: dashboard/threshold when configured, due/todo/journal, capture/quick-add when presets exist, and Today's records) and records `page = "Home.md"` under `[home]`. The note *is* the page: body text renders through the shared `renderMarkdown` pipeline (Part F `{{tokens}}` greet you live), and every fence mounts as a widget through one batched `POST /api/widgets/resolve`. A first-visit banner announces the note was created; a missing note shows a restore banner; a *cleared* setting silently shows the built-in fallback and never auto-recreates.
- **`time = "@home"`** — a widget fence can say "follow the home time picker": the batch resolver substitutes the home page's `{time, from_date, to_date}` context (default `tm`; a `range` window with no dates falls back to `tm`), while the same fence in an ordinary note preview resolves the plain default. `GET /api/widgets/options?source=time` lists `@home` first, so the widget form offers it.
- **`span` / `hide_on` spec keys** — `span = 1|2` (double-width on desktop) and `hide_on = ["phone","desktop"]` are new validated widget keys (`COMMON_KEYS` + `validate_widget_spec` range/membership checks); `home_note.js` applies them as `home-span-2` / `ph-hide-on-*` classes.
- **`?dashboard=` / `?due=` still switch** — the server sends validated `{from, to}` name swaps in the source blob and the client rewrites only the *generated* widget's name (a hand-written fence is never touched).
- **Reset, pick, follow renames** — "Reset home to default" (Settings → Home card, or `POST /api/home/reset`) keeps a timestamped `Home (backup YYYY-MM-DD HHMM).md` sibling (collision suffixes) inside the file lock, then rewrites from the template; any note's editor gains "Make this my home" (`POST /api/home/set`, path-escape checked); renaming the note or its containing folder retargets `[home] page`, and deleting either clears the setting so `/` falls back cleanly (hook failures are warnings on the rename response, never a rollback).
- **Long notes stay fast** — once a page carries more than eight widgets, `home_note.js` defers below-the-fold mounts behind an `IntersectionObserver` (`widget_host.js` `mountBatch` lazy mode), and the blob's `context` rides along so deferred mounts resolve with the same time window.
- **Tests:** `tests/test_home_note.py` (template gating, fallback banners, first-visit create, reset backup/re-point, set/reset routes, rename/delete hooks, `@home` substitution incl. range fallback, span/hide_on validation, notes/settings wiring, static pins, node-suite runner) + `tests/js/home_note.test.js` (14 cases: `split`, `homeContext`, `applyParamNames`, `widgetAttrs`). Existing home/dashboards/configure-links/presets tests that exercise the old per-request spec baking now force the fallback page (`set_home_page("")`).

## 2026-10-23

### Phase 2b (home-note spec): inline `{{tokens}}` in markdown

- **Notes and previews substitute `{{tokens}}` at render time** — `renderMarkdown` now runs a post-sanitize `TreeWalker` pass that replaces `{{greeting}}`, `{{period}}`, `{{name}}`, `{{date}}`, `{{date:long}}`, `{{date:iso}}`, `{{weekday}}` and `{{time}}` in text nodes only (inline/fenced code, `pre` and link URLs/attributes stay untouched). Values are inserted as text nodes inside an `md-token` span built with DOM methods, so a name containing markup or markdown can never become HTML. Unknown tokens render exactly as typed, `\{{name}}` shows the literal token text, spaces inside the braces are allowed, and an empty name renders as nothing.
- **The clock is the device's, not the server's** — greeting, period, date and time come from the browser's `Date`/`Intl` (period boundaries unchanged: before 12:00 morning, before 17:00 afternoon, otherwise evening), fixing the old server-clock greeting mismatch; the name comes from the new `window.PTOS.userName` shim key (`[user] name`, JSON-escaped in `base.html`, supplied by the `_inject_globals` context processor).
- **Live refresh without re-render** — one timer fires at the next period boundary (12:00, 17:00, midnight) and `visibilitychange` re-substitutes every rendered token span in place (textContent only), so focus, selection and open embeds survive a greeting change.
- **Tests:** `tests/js/md_tokens.test.js` (12 cases under `node --test`: every token with an injected clock/locale, period boundaries at 11:59/12:00/16:59/17:00, escapes, spaces in braces, unknown/adjacent/empty-name, CRLF, local-vs-UTC ISO date, `nextBoundary` math) plus new static pins in `tests/test_md_render.py` (render is the sole token-pass caller; spans built with DOM methods only; code/pre skip-guard; shim key JSON-escaped; context processor supplies `user_name`; the toolbar preview inherits tokens for free) and `tests/test_web_perf.py`'s shim-key list gains `userName`.

### Editor polish: complete token menu, preview out of the full editor

- **The toolbar's token helper now covers every spec token** — the **Token** button (formerly a cryptic `{}`) inserts `{{greeting}}`, `{{period}}`, `{{name}}`, `{{date}}`, `{{date:long}}`, `{{date:iso}}`, `{{weekday}}` and `{{time}}` at the caret. The three menu-only variants (period, long date, ISO date) are new `text_blocks.js` entries with `gallery: false`, so the gallery's Text category keeps its spec'd set while the `/` slash Format group gains them as searchable rows (`/period`, `/iso`) for free — one catalog feeds all three surfaces, no second token list.
- **The under-textarea live preview no longer appears in the full notes/journal editor** — the boot call now attaches the toolbar with `preview: false`, so the editor's own **Edit / Preview / Colour** modes remain its only preview (and a per-keystroke `renderMarkdown` of the whole note is gone from typing). Blocks-mode ✎ text cards keep the live preview, where there is no Preview pane to fall back on.
- **Tests:** `tests/test_text_blocks_toolbar.py` (all eight tokens present, menu-only entries stay `gallery: false`, menu driven from `window.PtosTextBlocks`, `Token` label pin, boot passes `{ preview: false }` while Blocks keeps the default) and a `tests/js/md_toolbar.test.js` case asserting the token filter yields exactly the eight spec tokens.

## 2026-10-22

### Phase 2b (home-note spec): gallery Text category, text-block toolbar

- The gallery and slash menu now share `text_blocks.js` as the source for headings, paragraphs, lists, quotes, callouts, code blocks, tables, dividers and token blocks. Text picks open in Blocks edit mode at their declared caret position and stay out of widget Recent.
- The note and Blocks editors share the `md_toolbar.js` controls. It supports bold, italic, links, H1/H2/H3, bulleted and numbered lists, checklists, quotes, inline code, token insertion, list continuation and indentation, plus a safe rendered preview. On phones, the toolbar follows the visual viewport above the keyboard. Pure helpers are exposed as `PtosToolbar` and covered by `tests/js/md_toolbar.test.js`.

### Phase 2 (home-note spec): widget gallery form, picker, client TOML core

- **Hand-edited widget bodies keep their keys and order** — new `web_static/js/widget_toml.js` exposes `window.PtosToml` (parse + serialize): a small purpose-built parser for the flat TOML subset ```ptos fences use (strings with escapes, literal 'strings', ints/floats, bools, arrays incl. line-wrapped ones; comments dropped; nested tables rejected with a clear error). The gallery form parses the current body, edits only the keys it knows, and serializes back — unknown keys and the user's key order survive. This is the **single** client TOML implementation (no npm, no second parser); `tests/js/widget_toml.test.js` runs it under `node --test` (15 cases: round-trips, escapes, wrapped arrays, CRLF, error shapes).
- **The widget form** (`widget_form.js`, `PtosWidgetForm.mount`) — Blocks-mode ✎ on a widget block now opens a metadata-driven form instead of the raw textarea: one control per key straight from the catalog's field metadata (selects, chips with lazily-fetched options, saved-item dropdowns, labelled time windows from `/api/embed/candidates`, the `where` expression box with a schema-field datalist, bools, numbers). A debounced 400 ms tick both **validates** the spec (`POST /api/widgets/validate` — inline per-field errors; Save stays disabled while any error shows) and refreshes a **live preview** through the same `embedFetch`/`embedRenderBody` path the note preview uses, so expression and resolve errors are visible while editing. "Edit as text" swaps in the generated TOML; switching back re-parses. A body with no usable `view` gets a kind selector first (with client-side inference from `/api/embed/candidates` when a unique owner exists), so a hand-written `name`-only embed is still editable. The raw-textarea path remains as the fallback when the module is absent.
- **The widget gallery** (`widget_picker.js`, `PtosWidgetPicker.open`) — a bottom sheet on phones (~85 vh, 44 px targets) and a popover on desktop, opened from the slash menu's new leading **"All widgets…"** entry (Format group and the named-item quick lists are unchanged, so the fast path stays fast). The gallery leads with **Starters**, then the six **Categories**, then **Recent** picks (localStorage, try/catch, capped at 8); search filters labels/descriptions/aliases live. Named kinds open a second step listing their saved items (`options?source=saved.<kind>`); threshold/todo also offer their nameless default. `mode:"change"` merges the pick into the current spec — keys the target kind doesn't allow are dropped, everything else carries over, and the picked body wins on conflicts — and Blocks-mode ⇄ on a widget block opens the gallery in that mode (with a "Markdown & text…" escape back to the Format picker, so widget→text conversion is never a dead end). Slash-menu widget picks that replace an existing widget block also run through `merge`, so title/limit-style fields survive.
- **Server**: `get_widget_options` gains `schema.fields` (union of field names across all allowed types) for the `where` datalist.
- **Tests** — `tests/test_widget_form.py` (19: script order pins, single-TOML-parser pins, form/picker wiring, gallery entry in both slash paths, CSS hooks, `schema.fields` source) + the node suite above. Full suite 3673 green.

## 2026-10-21

### Add/Edit forms: Id & links collapsed by default

- **Id + Links now live behind an "Id & links" collapsible** on the Add Record and Edit Record forms, using the same toggle pattern as the "Additional info" section (clickable header, `▼/▲` arrow, `· filled` badge). They're rarely used, so the section is collapsed by default and auto-opens only when the record already has an `id` or `links` value (pre-filled forms — edit, presets, convert — show their values immediately). The toggle renders even on forms with no global fields (where Additional info doesn't exist). The edit form's "Linked from" backlinks panel stays outside the collapsible, so incoming links still auto-appear without expanding anything. Inputs are only `display:none` (never disabled), so hidden values still submit.

### Inline calculator on numeric record fields

- **ƒx button on int fields** — the Add Record and Edit Record forms now render a small `ƒx` button next to every `type = "int"` schema field (e.g. `amount`, `duration`, `minutes`). Clicking it opens a fixed-position calculator panel (expression input + keypad with digits, `+ − × ÷`, parentheses, `%`, `C`, `⌫`) seeded with the field's current value, so you can type or tap out arithmetic like `120+45*2` or a discount like `500-10%` and see the live result.
- **Percentage/discount semantics** — `%` after a number in a `+`/`−` chain means "percent of the running total" (`500-10%` → 450, `500+10%` → 550, `100-10%-10%` → 81, the standard phone-calculator behavior); after `×`/`÷` or standalone it is just `/100` (`500×10%` → 50, `50/25%` → 200). The keypad's former `±` key made room for `%` — negative values are still typeable with `-`.
- **Apply writes back safely** — the result is rounded to an integer (all PTOS numeric fields are `int`) and written into the field, then `input`/`change` events are dispatched so the forms' threshold live-preview fires. The expression evaluator is a small recursive-descent parser in `web_static/js/calculator.js` — **no `eval()`** (test-pinned); invalid input or division by zero shows `—` and disables Apply. Esc / outside-click closes.
- **Client-only** — no engine/service/schema/config changes; loaded via `av()` on the two form templates only. Pins in `tests/test_calc.py` (no-eval, exports, event dispatch, template branch markup, CSS classes).

### Phase 0 (home-note spec): note-save events, todo filter validation, offline sanitized markdown

- **Note saves now announce `data-changed`** (spec `ptos-home-note-and-widget-editor-spec.md` Phase 0 A1): `svc_save_file`/`svc_ensure_note_id` emit the `notes` scope directly instead of routing notes-relative paths through `scope_for_data_path` — a notes folder named `config`/`todo` used to resolve to the wrong scope (or `None`) and the live widget refresh was silently dropped. `restore_config` emits `config` after its cache invalidation (its two routes no longer emit a second event — exactly one now), so restoring config refreshes live widgets; a stale-revision save still returns 409 and emits nothing.
- **The todo widget's filters validate instead of silently dropping** (A2): `query_todos` raises `PTOSError` for an unknown `due` value (valid: `overdue`, `today`, `tomorrow`, `upcoming`, `someday`, `none`, `week` — matched case-insensitively) or a non-letter/multi-letter `priority`; the `/todo` page shows its error banner instead of a silently-empty list, and the widget batch endpoint returns a per-item error without poisoning siblings. Bare `project`/`context` names now match their prefixed forms case-insensitively (`project="work"` ≡ `"+Work"`, `context="office"` ≡ `"@Office"`), with `-`-prefix exclusion and `hide_routines` unchanged.
- **Markdown preview renders offline and is sanitized** (A3): marked 9.1.6 and DOMPurify 3.4.17 are vendored in `web_static/vendor/` (license texts + `VERSIONS.md` manifest; loaded via `av()`, no CDN — PTOS must render offline from a LAN/Tailscale phone server), and new `web_static/js/md_render.js` is the single renderer: `window.renderMarkdown` parses with marked, sanitizes with DOMPurify (standard markdown output plus `details`/`summary`/`br`; no `script`/`style`/`iframe`, event handlers or `javascript:` URLs) and **fail-closes to escaped text** when either library is missing. `_markdown_editor.html` drops the cdnjs `<script>` and the inline `marked.setOptions`/task-list setup; `renderPreview` routes through the helper, so notes, journal and Blocks all share one sanitized path.
- **Tests** — `tests/test_data_changed.py` (note-save/stale-rev/restore emission, restore-route exactly-once), `tests/test_todo_widget.py` (filter validation/normalization, page error banner, batch per-item error), `tests/test_md_render.py` (no-CDN template/asset scans, vendor version and license pins, renderer wiring, `node --test` wrapper) and `tests/js/md_render.test.js` (marked parse, fail-closed, task-list hack, DOMPurify cases behind jsdom). Full suite 3506 green.

### Phase 1 (home-note spec): widget catalog, option sources, form validation

- **Every widget kind now carries gallery metadata** (spec Phase 1 B1–B2): `ptos_widgets.register()` accepts `label`, `description`, `icon`, `category`, `named`, `fields` (form schema: text/number/bool/select/multiselect/chips/time_window/saved_item/record_type/field_filter, with help/default/required/advanced/show_if/options/options_from), `starters` and `interactive_default`. All 16 built-in kinds declare full metadata across the six spec categories (tasks, tables, numbers, goals, capture, projects); the field list and the kind's allowed-key whitelist must match exactly or registration raises, so the form and the resolver can never drift. `interactive_default` is true for the kinds with interactive home mounts (todo, records, habit).
- **Catalog endpoints for the gallery** (B3): `GET /api/widgets/catalog` returns categories, per-kind metadata and the visible starters (a starter whose body names a saved item the workspace lacks is hidden — the nameless threshold starter stays); `GET /api/widgets/options?source=...` resolves option lists lazily (`todo.projects`/`todo.contexts`/`todo.priorities`, `time`, `schema.types`, `schema.fields:<type>`, `saved.<kind>` — calendars prepend the global `__all__` view; unknown sources are a 400, never a silent empty list); `POST /api/widgets/validate` mirrors the resolver's input rules (kind detection, unknown keys, name-required, limit cap) plus the registry's field metadata and returns inline `{field, message}` errors without running any data query. The todo form options are derived from the same runtime constants the resolver validates (`TODO_DUE_VALUES` hoisted out of `query_todos`, `_TODO_GROUPBYS`, `_TODO_SORTS`), pinned by agreement tests.
- **Starter widgets** (B4): five task starters (today/overdue/week/top-priority/by-project), two records starters (today, this month), a thresholds starter, the default due view, and the home trio (quick capture, quick add, quick add multi) plus journal — each a ready-to-insert TOML body resolved and verified against the starter data by the test suite.
- **Tests** — `tests/test_widget_catalog.py` (148: registry metadata completeness, whitelist↔fields agreement at registration and per kind, todo metadata↔runtime agreement, field_errors, option sources, catalog shape/hiding/starter resolution, validate spec matrix, the three endpoints). Full suite 3654 green.

## 2026-10-20

### Bug fix: home quick-add chips no longer opened the Add Record screen

- **Non-instant quick-add preset chips on the home page navigate to `/add?preset=NAME` again.** Stage 5's widget rewrite rendered each chip as an anchor carrying `onclick="return false;"`, which suppressed the href navigation, while the widget's click handler only bumped the preset's use count (`/api/preset_use`) and never navigated — so clicking a chip reloaded nothing and never reached the prefilled Add Record form (the pre-widget home page navigated after a fire-and-forget `trackPreset` post). The inline `onclick` is gone; the click handler still fires the use-count post and the anchor's default navigation proceeds, matching the old behavior. Instant chips (direct add), multi-record presets, and the ✎ edit pencil were unaffected.
- **Regression pins** — `tests/test_home_widgets.py` now asserts the chip markup keeps the `/add?preset=` href with no inline `onclick`, and that the `preset-chip` click branch neither calls `preventDefault` nor returns false.

### Live widgets — Stage 5: home rebuilt as a live-widget page

- **The home page is now entirely widget-driven** (live-widgets spec §3.1 Phase 3). `home()` no longer server-renders dashboard cards, thresholds, todos, capture or quick-add markup; it emits a JSON blob of widget specs (`[{section, kind, body TOML}]` in a `<script type="application/json" id="home-widget-specs">` tag) and `web_static/js/home_widgets.js` (new) boots them in one round trip via `PtosWidgets.mountBatch`. The four page sections — Overview, Needs your attention, Quick add, Today — are static `data-home-section` shells that the mount fills; the time picker and due selector stay page chrome (URL round-trip, not widget config). Widget chrome (title, `Open →`, ⟳) replaces the bespoke card headers; bodies paint one RTT after HTML.
- **Six widget kinds added**, bringing the registry to sixteen. `todo_summary` (overdue/due-today counts linking `/todo` — the home "todos" widget is deliberately a counts summary, not an interactive list), `journal` (today's entry first line linking `/journal`), `capture` (input + Capture/Convert buttons, POST `/api/capture`, Convert redirects `/edit?convert=1&…`), `quick_add` (frequent single presets as chips with Show all toggle; each chip runs `/api/preset_instant` via ⚡, edits via ✎ `/add?preset=`, deletes via × `/api/preset_delete`; mutations call `ctx.refresh()` instead of reloading), and `quick_add_multi` (multi-record presets from `get_multi_presets()`, posting `/api/preset_use`). All five are registered `needs_name=False` (except multi, which needs no name either); time keys are rejected on todo_summary/journal/capture/quick_add/quick_add_multi (they are always live).
- **`widget_host.js` gained `mountBatch(items, opts)`** — the shared one-POST fan-out the home boot uses. It dedups identical bodies, posts them to `POST /api/widgets/resolve`, populates the shared cache, and mounts every handle with `opts.data`/`opts.error` (a pre-resolved payload skips the fetch; an error paints the error card with the body's name in the title). `mount()` now honors the same two options, so the batch path and the lazy single-mount path share one paint function.
- **`widgets.js` renderers gained a bare-opts mode** so home cards (no widget-host chrome) reuse the same paint code: `renderDashboard(d, opts)` with `opts.bare` renders group labels + stat grids directly (per-item `query_url` from the `_decorate_dashboard_items` decoration); `renderThresholdResult` and `renderDue` likewise honor bare; `renderTodoSummary` and `renderJournal` are new card-less renderers. `renderResult` dispatches all sixteen kinds. `renderDue` now uses `d.title || "Due"` and `full_count` (the pre-truncation count `_w_due` attaches) for the "N more" line.
- **Home gating mirrors the old page's conditions**, driven by `[home]` config and the live schema: dashboard iff the selected name (`?dashboard=` → `[dashboard].default` → first key) exists, with `per_query=true` when no time window is picked (today's exact dashboard behavior) or explicit time keys when one is; thresholds iff `[threshold.*]` sections exist (nameless, filtered by `[home].thresholds`); due iff `["due.*"]` config exists (selector shown when 2+); records, todo_summary, journal and capture always; quick_add iff frequent presets exist; quick_add_multi iff multi-record presets exist. The records widget title is `Today's Records` when the window is today (no pick) else `Records · <period label>`.
- **Tests:** `tests/test_home_widgets.py` (new) — spec-blob gating and sections, records title/time/where/limit, dashboard per_query vs windowed, threshold home-filter, quick_add/multi gating, template markup (No-data placeholder, Default time option, versioned script tags, due selector), batch resolve of the new kinds, and static pins on `home_widgets.js`/`widget_host.js`. Home-content tests in `tests/test_dashboards.py`, `tests/test_configure_links.py` and `tests/test_presets.py` updated to resolve through `/api/widgets/resolve` (the pages no longer server-render those bodies); `tests/test_record_table_instance.py` drops `home.html` from the `new RecordTable(` template pin (the records widget mount instantiates it) and pins `widget_host.js` instead. Full suite 3409 green.

### Live widgets — Stage 3: data-changed SSE + scoped live refresh

- **Every service write path now announces itself with one `data-changed` SSE event carrying a scope** (`records` | `todo` | `notes` | `config`) — live-widgets spec §3.4. The service stays SSE-agnostic: `ptos_service.set_data_changed_hook(fn)` installs a listener and `_emit_changed(*scopes)` invokes it once per scope, never raising (a broken listener can't fail a write). Emission is wired into record writes (`append_record`, `edit/delete/bulk_delete/bulk_set`, `capture`, `pomodoro_log`, `advance/move/convert`, `paste_to_record`, `retro_id_record`), all eight todo write paths + `retro_id_todo` + `link_entries` (kind-mapped), config writes (`save_config`, the `@_locked_queries` wrapper covering every `queries.toml` writer, `save_schema`, type/field/tag option writers, `create_type_from_form`), and notes (`svc_create_folder/file/rename/delete`, `svc_save_file` resolving the scope from the file's path). Failed writes emit nothing. `journal/` deliberately maps to no scope (no journal widget until Phase 4); presets/favorites emit nothing (no widget reads them). Route-level emits cover the paths that bypass the service's own writers: conflict resolution (optimistic), backup/config restores, `types_delete`, and `/editor` saves.
- **Foreign todo/notes edits are picked up by a sweep** — the engine's existing `check_external_changes()` already covers records/config and re-baselines around PTOS's own writes, but `journal/`, `todo/`, `notes/` are deliberately unwatched there. `ptos_web._sweep_data_changed()` (run by the external-watch thread) diffs `_todo_notes_signature()` (stat-walk of `todo/` + `notes/`), emits `todo`/`notes` scopes for foreign changes, and re-baselines silently when `_DATA_WATCH["dirty"]` is set by PTOS's own todo/notes write — so your own actions never double-announce. First sweep only baselines (nothing before startup is detectable); no polling anywhere.
- **`sse.js` relays the event to the page** as a `ptos:data-changed` `CustomEvent` (`detail.scope`), reusing the single shared `EventSource`.
- **`widget_host.js` refreshes mounted widgets, scoped and debounced** (spec §3.5). Paint records each handle's scopes from its resolved kind (`todo` → `["todo"]`, everything else → `["records"]`); a `ptos:data-changed` event schedules a refresh of only the affected handles (a `config` scope or a scope-less payload refreshes all — config feeds queries/queries-driven views), debounced 500 ms so a fan-out of emits collapses into one pass. The widget cache is cleared on every trigger so a remount can't serve stale data; `visibilitychange` (tab visible) and `pageshow` (`persisted`, back-forward cache) also refresh all — no `setInterval` polling. Live handles are tracked in a registry (`_live`, push on mount / splice on destroy) so destroyed widgets are never touched.
- **`todo.html` live-reloads on `todo`/`config` events, guarded against typing** — the list is server-rendered, so a matching event schedules `location.reload()` after 500 ms, but re-arms while focus is in an input/textarea/contenteditable (quick-add, search) and carries a one-timer-per-burst guard, so a fan-out reloads exactly once and never yanks the caret out of a half-typed task. The page's own action handlers already reload; both paths converge on the same fresh page.
- **Bug fix: nested `queries.toml` writers announced a save twice.** `_locked_queries` is reentrant, so `save_query_entry` → `_write_queries_toml_key` fired the `config` emit at both levels. A thread-local depth counter now emits only at the outermost successful write (failures still emit nothing).
- **Bug fix: todo tests could write the REAL `ptos-data/todo` files.** `ptos_todo` binds `TODO_PATH`/`DONE_PATH` by value at import (`from ptos import TODO_PATH, ...`), so conftest's `ptos.*` patches never reached `complete_todo`/`undo_todo`'s defaults: a test reading the tmp `todo.txt` then wrote the completion to the user's live `done.txt` (and `rec:` spawned a new line in the live `todo.txt`). Three layers now prevent it: `tests/conftest.py` mirrors every path patch onto `ptos_todo`/`ptos_cli` (which has the same by-value `TODO_PATH`/`BACKUP_DIR`/`EXPORTS_DIR` bindings), and the four callers that *read* from `ptos.TODO_PATH` (`svc` + CLI `complete`/`undo`) now pass `todo_path=`/`done_path=` explicitly so read and write can never target different files. Two related test-infra leaks fixed: `test_date_stability` set `QUERIES_PATH`/`TODO_PATH`/`DONE_PATH` on three modules via bare assignment (session leak that `test_links::test_retro_id_todo` silently depended on — it failed in isolation) and now uses `monkeypatch.setattr(..., raising=False)`; `test_retro_id_todo`'s dead `svc.TODO_PATH` patches are gone (`retro_id_todo` reads `ptos.TODO_PATH`/`ptos_todo`, never an svc attr).
- **Tests:** `tests/test_data_changed.py` (41) — service emission per write path + failed-write silence + broken-listener safety, `scope_for_data_path` table, web-route broadcasts (capture/add/complete/note-create, payload shape, stale-expect silence), sweep behavior (first-sweep baseline, foreign todo/notes/records/config, dedup, own-write rebaseline, journal/unknown-scope silence), and client static pins (`sse.js` relay, `widget_host.js` debounce/scopes/registry/no-polling, `todo.html` listener).

## 2026-10-19

### Live widgets — Stage 1: shared widget layer

- **`ptos_widgets.py` (new) — table-driven widget kinds.** The `resolve_embed` if/elif chain is now a dispatcher over a registry: each kind registers its view aliases, allowed spec keys, name-ownership predicate (inference) and resolver. `ptos_service` keeps the per-kind resolvers (`_w_*`) and registers the nine built-in kinds at import time, so the import direction stays service → registry (the new module imports nothing from the product, pinned by a test). Inference order (dashboard → metric → threshold → board → habit → calendar → due → project → query), the limit handling and every user-visible error message are unchanged — `tests/test_embed.py` (68) passes untouched.
- **Unknown embed keys are now an error, not silently ignored** (live-widgets spec §3.1): each kind whitelists its own keys on top of the common set (`view`, `name`, `time`, `from_date`, `to_date`, `title`, `limit`); the query kind additionally accepts `chart`. The error names the offending keys and lists the allowed set for that view.
- **`POST /api/widgets/resolve` — batch resolve for the home page** (spec §3.2). Body `{"items": [{"id", "body"}]}` → `{"ok": true, "results": [{"id", "ok", "data"|"error"}]}`, one round trip resolving many embeds; a bad TOML/name in one item never poisons its siblings. Row caps apply here only: list kinds get `limit = 100` when the spec omits it, `limit` above 500 is a per-item error, and a batch is capped at 200 items (`WIDGET_BATCH_MAX_ITEMS`, plain 400 above it). The legacy `POST /api/embed/resolve` is untouched — no default truncation for note embeds.
- **Tests:** `tests/test_widgets.py` (30) — registry mechanics, alias routing, key whitelists, inference order/ambiguity, built-in registration, `resolve_embed` enforcement, an AST import-direction guard keeping the registry free of product imports, and the batch endpoint (per-item isolation, caps, 400s, content-type guard).
- **`svc.query_todos()` — the /todo page's query extracted for reuse.** The page's inline bucket filtering (project include/`-` exclude, context, case-insensitive priority, glob search, `linked_to`, hide-routines config default, due-range bucket cut) moves into one service function; `todo_page` now delegates instead of carrying its own copy, and the todo widget (next stage) will call the same function so page and widget can never drift.
- **Golden snapshot pins the page first:** `tests/test_todo_page_snapshot.py` (13) seeds a representative todo file and asserts which todos land in which bucket for every filter, via the rendered template context — written against the pre-extraction code and kept green through it.
- **Bug fix: `ptos_service` copied `TODO_PATH`/`DONE_PATH` at import time** (`TODO_PATH = ptos.TODO_PATH` at module scope), so the constants baked in whatever `ptos.TODO_PATH` was when the module was first imported — in the test suite that is the *real* user path (conftest only patches `ptos.*`), meaning every later test that reached a todo service function read (and could have written) the real `todo.txt`; the golden snapshot exposed it by rendering the user's actual 58-line file. Both constants are gone; every use resolves `ptos.TODO_PATH`/`ptos.DONE_PATH` at call time, and the three `svc.TODO_PATH`/`svc.DONE_PATH` references in `ptos_web.py` follow.
- **Fallout: `test_multi_month_labels_columns_increasing` was date-sensitive** (failed on its own on clean HEAD) and now passes every day. Habit `month_labels` use absolute week-columns; when the Monday-floored grid starts in a month's last days (today's 30-week window floors to Mon 2026-03-30), the next month's 1st lands in the same column 0 — the strict `b > a` assert only held on most dates. The true invariant is non-decreasing, which the sibling test already asserts via `sorted`.
- **`RecordTable` is now instance-scoped — several tables can live on one page.** The single-instance design was the blocker for interactive tables beside the main results (spec Stage 1d): generated HTML called `RecordTable._sort(...)`/`._export()`/`._del()` etc. through inline handlers, the four consumer pages each assigned all 16 statics to their own instance after construction (last one wins), modals and table ids were fixed (`rt-del-dialog`, `rt-tbody`, …) so a second instance's modals collided with the first's, and row/checkbox queries were document-wide. The rewrite gives each instance a uid counter (`RecordTable._seq`, all generated ids derived from it — modal overlays, table, tbody, pagination, select-all), per-instance modal markup injected under a per-instance wrap, and **one delegated event surface** per instance: a click/change listener on the instance's own container (sort via `th[data-col]`, row ✕ via `[data-rt="opendel"][data-row]`, export/prev/next via `[data-rt]`) plus a listener on its modal wrap for the delete/bulk buttons — no inline handlers, no page-side wiring. Row- and header-scoped queries now run through `container.querySelectorAll(...)`, never `document`. The four templates' dead `RecordTable._x = function(){ _rt._x(); }` blocks are removed, and `entity.html` — which never assigned the statics, so its old inline sort/export/delete handlers were dead on arrival — now works through the same delegation. Pinned by new `tests/test_record_table_instance.py` (40 static-scan asserts: no inline event attributes, uid-derived ids, no fixed `rt-*` literals, container-scoped queries, delegation attributes, templates free of `RecordTable._`).

### Live widgets — Stage 2: stale-line guard, todo views, widget host

- **Todo writes now carry a stale-line expect guard** (spec §4.4). Every todo write path — `complete`/`undo`/`delete`/`edit` on open todos, `delete`/`edit` on done todos, and `bulk_edit_todos` — takes an optional `expect` (per line, `expects` for bulk): the raw line the client was looking at, verified by `svc._verify_todo_expect` against `line_no` *before* acting. A mismatch (line numbers shifted by another view, the page, or a Syncthing-delivered update) raises `PTOSError(_TODO_STALE_MSG)` instead of hitting the wrong task; no `expect` means no check, so the CLI and older callers are untouched. The seven endpoints pass the payload key through; rows render the raw line in `data-raw` (`todo.html`, `_todo_modal.html`, `routines.html`, and the new widget rows). The modal's field-popup/bulk paths go through `closest('[data-raw]')`, which also fixes a bug where **Undo in the routines `.rv-block` preview called undo on the wrong line**. `/todo/complete` additionally returns `done_line_no`/`done_raw` — scanned from `done.txt` by content rather than assumed to be the last line — so an Undo toast can act on the line that was just moved. Tests: `tests/test_todo_expect.py` (21).
- **Saved todo views — `["todo.NAME"]` in `queries.toml`, and the todo widget** (spec §4). New resolver `_w_todo`: keys are the /todo filter bar's (`project`, `context`, `priority`, `due`, `search`, `linked_to`, `include_done`, `hide_routines`, `groupby`, `sort`, `add`) plus `title`/`limit`; **time keys are rejected** (a todo view is always the live list). Saved keys form the base, inline embed keys override, `hide_routines` falls back to `[todo] hide_routines` when no project filter is set, `limit` defaults to 20, and the payload is `{kind, groups, counts, total_open, add, filters, title}` with the Done bucket appended after truncation (recent-first, cap 50). An omitted `name` with an explicit `view = "todo"` renders the default open list — the only kind allowed to be nameless (`needs_name=False`; every other view still raises `Embed is missing 'name'` without one, as before). Data comes from `svc.query_todos` (extended with `due=week`, `include_done`, `groupby`/`sort`/`limit`, `priority_labels`) and `svc.group_todos` (the page's grouping extracted) — `todo_page` now calls the same pair, so page and widget can never drift. Config round-trip: `save_queries_full` always re-preserves existing `todo.*` keys, the Query Builder boot skips them (its coverage banner lists `todo.*` — editing is via config), `get_embed_candidates` gains a `todos` group and the `/` slash menu a matching `v: "todo"` group, and `starters/starter_queries.toml` documents every key in a commented `["todo.NAME"]` block. Lint: `ptos.lint_todo_views()` lives in `ptos.py` (engine must not import the service — local `TODO_VIEW_LINT_*` tuples) and is wired into `ptos --lint` and `ptos --doctor`; it warns on non-dict sections, empty names, and unknown keys/groupbys/sorts. `title` everywhere now falls back `spec.title → result.title → name → kind.capitalize()`.
- **The batch endpoint gained two deliberate exemptions.** A todo spec (explicit `view = "todo"`, or a name-only spec inferred as a todo view via `svc.get_todo_view_names()`) never gets the `limit = 100` row cap injected — its own view `limit` (default 20) governs — and `threshold` results are run through `_decorate_thresholds`, so widget threshold rows carry `query_url` click-through to `/queries?run=…`. The legacy single-item `POST /api/embed/resolve` is untouched on both counts (pinned: it still returns bare thresholds), so note embeds behave exactly as before.
- **`web_static/js/widget_host.js` (new) — the interactive widget client layer** (spec §3.3). `window.PtosWidgets` exposes `register(kind, {render, mount})`, `mount(el, body, {host, interactive, notifyChange, time})` and `mountAll(root, opts)`; a mount returns `{refresh, destroy}` and receives `ctx = {host, interactive, time, refresh(), notifyChange(), toast()}`. Chrome per widget: title, `Open →` link, ⟳ refresh, loading/error states, and a toast slot placed **outside** the repainted body so a refresh can't kill the "Done — Undo" toast. Fetches go through the batch endpoint (`POST /api/widgets/resolve`, one item) — deliberate, because threshold `query_url` decoration only exists there; note previews keep the `embeds.js` path. The file is instance-scoped throughout: no `getElementById`, no element ids at all (one `data-ph-style` `<style>` injected once), pinned by a static scan. Mounted kinds: **todo** (complete/undo posting `expect` from the row's `data-raw`, Undo toast re-posting `done_line_no`/`done_raw`, quick-add posting `/todo/add` with prefills rebuilt from `result.filters`, chips as plain `/todo?…` anchors), **habit** (cell click → `POST /api/habit/toggle`, updating `data-present`/`cnt` and `[data-stat=streak|days]` in place; `toggleable = false` views stay inert), and **records** (`new RecordTable({container: el, returnTo: data.link, onRefresh: ctx.refresh})` — RecordTable gains a `container` element option alongside `containerId`, plus a `destroy()` that clears and removes the instance's modals; the mount wraps each instance in its own div so repainting drops the delegated listeners). **threshold** and **due** have no mount — their interactivity is navigation: `renderThresholdResult` wraps rows in the existing `thr-link` anchor when `query_url` is present, and `renderDue` rows are `/edit?filepath=…&lineno=…&line=…&return_to=` anchors. Unregistered kinds fall back to `window.embedRenderBody`/`renderResult`, so the dashboard/metric/group/pivot/trend/calendar/project/board views render statically today. `renderTodo`/`renderTodoRow` were added to `widgets.js` sharing the `.todo-row` markup and CSS from components.css (`data-line`/`data-raw`, `data-todo-act` check, priority class, overdue/today/future due badge, project/context/link chips capped at 2), so note previews paint the same rows without any host.
- **`GET /dev/widgets` — dev-only widget harness** (spec §3.3). Gated on `PTOS_DEV=1` (the same `_ASSET_DEV` flag that makes `av()` recompute), 404 otherwise, and never linked from the shell (pinned). `dev_widgets.html` renders static and interactive copies of all five Phase-1 kinds side by side in 360px cells (`data-ptos-widget` / `data-interactive="1"` / `data-body` TOML) and boots `PtosWidgets.mountAll(document, {host: "dev"})` after loading `widgets.js`, `record_table.js`, `embeds.js` and `widget_host.js` through `av()`.
- **Tests:** `tests/test_todo_widget.py` (57 — resolver behaviour, `query_todos` extensions, payload shape, lint, candidates/slash/starter pins, `save_queries_full` todo preservation, batch exemptions, threshold decoration + legacy no-`query_url`, client static scans) and `TestDevWidgetsPage` in `tests/test_widgets.py` (gating, 10 mounted cells, versioned script tags, no shell link); `tests/test_todo_expect.py` (21) and `tests/test_todo_page_snapshot.py` (13) from earlier Stage 2 steps stay green.

## 2026-10-17

### Pre-modularization Part A — shipped bugs fixed, static gates added

- **`desktop_app.py` parses again.** A mis-indented `import` (commit `c28c24d`, 2026-07-27) made the whole file fail with `IndentationError`, so the Windows desktop wrapper could not start and nothing in the suite ever compiled it. The stray unused `port =` line in `close_app` is gone, plus the three pyflakes findings the syntax error had been hiding (`shutil` unused, availability-probe `webview` import, a dead `global _window`). New `tests/test_desktop_app.py` compiles, imports and smoke-runs `close_app`.
- **Four CLI paths no longer crash with `NameError`.** `-e` on a record and `-e config` referenced `tempfile` that was never imported at module scope; `-e` on a todo referenced `format_line`/`parse_todo_line` the same way; `--retro-id note` used bare `NOTES_DIR`/`ensure_note_id` instead of the `ptos.`-qualified forms every other site uses. Fixed (module-level `import tempfile`, local `ptos_todo` import, `ptos.` qualifications); new `tests/test_cli_editors.py` drives each path with a no-op/append editor script and a full `--retro-id note` CLI run.
- **Static-analysis gates run as part of the suite** (`tests/test_static_analysis.py`, pyflakes added to `requirements-dev.txt`): every root module + `scripts/*.py` must compile (`compileall`), be clean of undefined names / redefinitions / unused imports (pyflakes `UndefinedName`/`RedefinedWhileUnused`/`UnusedImport`), and hold their per-file baseline of lower-severity findings (`UnusedVariable`, `FStringMissingPlaceholders` — a ratchet that may fall, never rise). Starting green required cleaning ~35 unused/duplicate imports across `ptos.py`, `ptos_service.py`, `ptos_web.py`, `ptos_cli.py`, `ptos_todo.py`, including the duplicate `json`/`csv`/`render_group`/`render_pivot` in the CLI, the duplicate `request`/`Response` and dead module-level `tempfile`/`urllib.request`/`functools.wraps` in the web layer, and the availability-probe imports rewritten pyflakes-clean without changing behaviour. This is the cheapest safety net for any future code move.
- **SSE no longer leaks one blocked thread (and queue) per page view.** `/api/events` blocked forever on `q.get()` with no timeout and only noticed a closed client on the next broadcast, so a phone that browsed often accumulated dead streams until a todo/reminder event happened to fire. The stream now heartbeats (`q.get(timeout=_SSE_HEARTBEAT_SECONDS)`, default 15 s, module constant) emitting `: ping` comment lines whose write fails on a dead socket and triggers the existing cleanup, sends `retry: 3000` at start, sets `Cache-Control: no-cache` + `X-Accel-Buffering: no`, and caps concurrent streams (`_SSE_MAX_CLIENTS`, default 32 — the oldest is ended with a `None` sentinel when the cap is exceeded). `sse.js` keeps the `EventSource` in a variable, closes it on `pagehide` and recreates it on `pageshow` when restoring from the back/forward cache. Tests (`tests/test_sse.py`) cover headers, retry/connected prologue, close-releases-client, broadcast delivery, the cap, a real-server dead-socket reaping run (10 raw sockets, reaped within ~2× the lowered heartbeat), and a static pin of the `pagehide`/`close()` hook.
- **The lock exclusion probe now tests the data folder's filesystem.** `_run_lock_probe` created its probe file via `tempfile.mkstemp` with no `dir=`, so it exercised the system temp filesystem — on Termux shared storage a different mount, where `flock` can exclude while the data folder's does not. It now creates the probe inside `BASE_DIR` (a read-only data folder skips the probe quietly via the existing `except OSError`), `--doctor` included. Test: `tests/test_locking.py::TestLockExclusionProbe::test_probe_runs_in_the_data_folder` (spy on `mkstemp`, assert `dir=` is the data root).

### Start scripts — update check on every launch, all platforms

- **Linux and Android no longer throttle the update check to once every 6 hours — every launch checks and pulls whenever there is a new commit.** The stamp-file machinery (`UPDATE_STAMP`/`.ptos_last_update`, `UPDATE_INTERVAL=21600`, stamp-before-fetch, the "checked recently" skip) and the `--update` force flag are removed; the bounded check itself is unchanged (8 s fetch with low-speed limits → `HEAD` vs `origin/main` → `timeout 30 git pull --ff-only` only when behind; offline prints "Update check failed (offline?) — continuing with local version."). This deliberately reverses the earlier throttle (which existed so a stalled mobile link couldn't cost up to 15 s per launch) — the bounds remain, so the worst case is ~8 s and the typical case is under a second. The Android widget wrapper no longer passes `--update` (stale on-device copies that still do are harmless unknown args); `.ptos_last_update` stays gitignored but nothing reads it anymore.
- **Windows (`run_ptos.ps1`) aligned to the same pipeline.** It already pulled on every launch, but blindly (unbounded `git pull`, output swallowed, "Updated from GitHub." even when nothing changed); it now does a bounded `fetch` → compare → conditional `pull --ff-only` with the same three messages as the shell launchers (`http.lowSpeedLimit`/`lowSpeedTime` stand in for GNU `timeout`, which Windows doesn't have).
- **Tests:** `tests/test_launch_scripts.py` — throttle pins inverted into `test_update_check_runs_every_launch` (no `UPDATE_INTERVAL`/`UPDATE_STAMP`/`FORCE_UPDATE`/`.ptos_last_update`/`--update`/"checked recently" in either shell script), widget wrapper pin drops `--update`, and a new `TestWindowsLauncher` class pins the bounded/conditional logic, message parity, and that the blind `git pull 2>&1` is gone — plus a `run_ptos.ps1` syntax check via the PowerShell parser (skipped where `powershell` isn't available).

### Path containment — `\\?\` realpath race fixed

- **`_path_within()` no longer spuriously rejects a legitimate path under concurrency.** On Windows, `os.path.realpath()` can nondeterministically return the `\\?\`-extended form for one argument and the plain form for the other while a file is being replaced concurrently (two writers racing on one journal entry); `os.path.commonpath()` then reports "Paths don't have the same drive", the `ValueError` is caught, and containment returns `False` — so a valid save failed with `Invalid journal date: '2026-10-17'`. This was the real cause of the flaky `test_thread_race_has_exactly_one_winner` (reproduced at ~1% of two-thread race iterations; the test is deterministic since the fix). The comparison now runs both sides through the new `_realpath_key()` — strips `\\?\` (and maps `\\?\UNC\…` → `\\…`) and applies `normcase` — so every `_path_within` caller is covered (journal save/delete/copy, the record-editor routes, conflict resolve).
- **Tests:** `tests/test_journal_save.py` `TestPathWithinHelper` +3 — extended-prefix stripping, mixed-form containment still passes, prefixed escape still rejected (both via a monkeypatched `realpath`, so they run on Linux CI too); the two-thread race verified at 600 iterations green.

### Display size — per-device UI scaling (Android-friendly)

- **A "Display size" setting scales the whole UI — 100% / 115% / 130% / 150% — and it's remembered per device.** Settings → Display gets a four-way segmented control with a live sample line; the sidebar footer gets an **`A−` / `A+`** pair (with a current-`%` label) so the size can be stepped from any page without opening Settings. The value applies as a CSS `zoom` on `<html>` — text, buttons, spacing and images scale together, like Android's own "Display size" — and a tiny script in `<head>` applies it **before the first stylesheet loads**, so a reload never flashes at the old size.
- **Stored in `localStorage` (`ptos.uiScale`), deliberately not `config.toml`.** Config is synced by Syncthing across devices, so a shared scale would wrongly resize every device from whichever one changed it; `localStorage` also means changing size costs no config rewrite and no cache invalidation. The value is a fixed allowlist (`1`, `1.15`, `1.3`, `1.5`) and the default `1` sets nothing — today's layout is byte-for-byte untouched. Media queries keep matching the real device width, so the phone keeps its mobile layout at any size, and the viewport never gains `user-scalable`/`maximum-scale` (pinch zoom stays available; a guard test now enforces that permanently).
- **The feature stands down where it isn't supported.** `ui_scale.js` feature-detects `CSS.supports('zoom', …)`; without it the stored value is ignored and both controls (Settings row, sidebar stepper) hide themselves. Storage writes are inside `try/catch`, so private-mode browsers just don't persist. `setUiScale` validates against the allowlist, applies immediately, re-highlights the active button, updates the sidebar label and dispatches a `ptos:uiscale` event for future consumers.
- **Tests:** new `tests/test_ui_scale.py` (25) — head script present before the first stylesheet and under the 1000-char inline cap, allowlist parity between the head script and `ui_scale.js`, no template viewport ever carries `user-scalable`/`maximum-scale`, `ui_scale.js` external/av()-loaded/stand-down wiring, sidebar stepper placement, `/settings` renders the control and its block stays client-side only (no `/settings/save`); `tests/test_web_perf.py`'s pinned script order gains `ui_scale.js`. Phase 2 of the spec (`px` → `rem` conversion) is deliberately **not** started — it waits on this landing on a real device first.

---

## 2026-10-16

### Note display names, .md-aware rename, and rename-safe favorites

- **Note names are now shown without the `.md` extension everywhere a human reads them.** `list_dir` returns a `display_name` per entry (files: one trailing `.md` stripped via the new `ptos.note_title()`; folders unchanged), and the notes explorer rows, the rename-dialog prefill, the edit-page breadcrumb (which also fixes the backlinks subject to the real note name), search-result titles, the projects page's notes list, the bracket-link candidate fallback and the favorites star's default name all use it. The CLI's `--notes list` prints display names too. Hrefs, `data-path` and the editor's `path` variable keep the real filename — only the visible label changed. `template.md` remains shown as a file (its name has no trailing `_`-separated token to strip — `note_title("template.md")` = `template` is correct).
- **Rename is now `.md`-aware and never doubles the extension.** `rename_note` trims the typed name, strips **every** trailing `.md` (`other.md.md` → `other.md`, per the spec rule that `name.md.md` is never produced), validates what remains, and re-appends the extension for files; folders are used as typed (a folder named `x.md` stays a folder). `_validate_name` now also rejects control characters, Windows-illegal `< > : " | ? *`, trailing dots/spaces and all-dots names (`.`, `..`, `...` — already impossible as paths, now impossible as names). A same-name rename is a no-op (mtime untouched); a case-only rename (Windows-insensitive samefile) goes through a two-step temp under the lock; a missing source raises `Not found`. The route now returns the new `rel_path` so the client navigates to the renamed note instead of 404-ing, and the dialog shows the favorites-updated confirmation (or its warning) before the reload.
- **Renaming a note now repairs everything that pointed at its old path.** `svc_rename` retargets matching favorites (`/notes/edit/…` files and `/notes/browse/…` folders, whole-path or folder-prefix segment-aware — `Projects/Job` never touches `Projects/Job2`; spaces/unicode round-trip through `unquote`/`quote`, query and fragment preserved) and, for folder renames, rewrites every `project.*.notes_path` that pointed inside the folder (nested paths included). When nothing matches there is **no config write at all** (mtime and bytes untouched); duplicates that collapse onto one URL keep the first entry's position and name; a hook failure is logged and reported as a warning — the rename itself is never undone. Non-notes favorites pass through byte-identical.
- **The favorites page edits names inline; the path stays a plain link.** Clicking a favorite's name swaps in a text field (Enter/blur saves, Esc cancels) instead of a `prompt()`; the URL is never editable from the page, and the rename API ignores any `new_url`/`path` a caller might send — names are the only mutable field. The path column was already a read-only monospace link and stays one.
- **Tests:** `tests/test_notes.py` (+20 — validator matrix, folder trailing-dot, trim, rename return/new-rel/no-double-extension/folder/case-only/nested/missing, `note_title`), `tests/test_favorites.py` (+21 — URL retargeting matrix, no-write-when-unmatched, folder/nested/segment-isolation, dedupe-keeps-first, hook-failure-warning, project `notes_path` rewrite, route shape, rename-API-ignores-new_url, page markup pins), `tests/test_notes_save.py` (new `TestNoteDisplayNames` — rendered list/breadcrumb/search/projects show the stripped name while hrefs keep the real path); full suite green.

### File locking — closed lost-update windows across every rewrite

- **Every read-modify-write now holds an exclusive sidecar lock, so two writers on one machine can no longer silently drop each other's changes.** Every rewrite used to read a file, change it in memory, and swap it in with no lock — an append or a second editor landing between the read and the rename was simply lost (the measured races lost 400 of 4000 appends). New `file_lock(path)` in `ptos.py` locks a sidecar `path + ".lock"` (never the data file itself — its inode is replaced by `os.replace`) for the whole read-compute-write span: `fcntl`/`msvcrt` non-blocking retry on a 25 ms loop with a 10 s timeout, thread-local **reentrancy** so nested helpers in one thread no-op instead of deadlocking, and a pid+host `O_EXCL` **fallback** for filesystems where OS locks are unsupported (forced with `PTOS_LOCK_MODE=lockfile`; stale only after 60 s when the owner is verifiably dead on this host — never `os.kill(pid, 0)`, which is unsafe on Windows). A busy file raises `FileBusyError` (a `PTOSError`): the web error handler answers **HTTP 423** `{ok:false, error:"… is busy; try again"}`, the CLI prints the message. Locks are released by the kernel if a process dies; they are deliberately **per machine only** — cross-device writes still go through the existing sync-conflict path.
- **`AtomicWrite` takes the lock in `__enter__` (before the `.bak` copy) and releases it after `os.replace` and cache invalidation**, and gained `read_text()`/`read_bytes()` (raw, `newline=""`) so callers read *inside* the block: `save_query`, `save_as_preset`, `delete_preset`, `set_preset_instant`, `set_user_name`, `set_date_format`, `set_currency`, `add_cycle`, `set_auth`, `upgrade_auth_password`, `_set_config` (CLI), `increment_preset_use`, `_ensure_project_notes_hub`, `_migrate_toml_refs`, `migrate_record_format`, the todo `_atomic_write_text`/`archive_done_todos`, the CLI migrate-to-group loop and all 22 queries.toml writers in `ptos_service` (a new reentrant `@_locked_queries` decorator) were audited and converted; `save_favorites` keeps its raw CRLF read but under an outer `file_lock`. A static AST test pins the rule — no `open(same path)` before a `with AtomicWrite(same path)` unless both sit inside one `file_lock`.
- **Temps are unique and crash-safe.** Writes now stage through `tempfile.mkstemp` in the same directory (`_make_temp_file`, `<name>.<rand>.tmp` — never a fixed `.tmp` name, which raced writers against each other and against cleanup), `fsync` the temp before `os.replace` (plus directory fsync on POSIX, so a power loss on the phone cannot leave an empty file), and **no longer roll back with `shutil.copy2(bak, live)`** — the live file is only touched by the final rename, so a failure before that point just deletes the temp. The `.bak` recovery copy is still taken under the lock and is removed on **every** exit path (success, body exception, replace failure), so no stale `.bak` is left behind; a static test fails any `copy2(backup, live)` that reappears.
- **`append_line_fast` takes the same lock for its single write**, so an append can never land between an editor's read and rename (the O_APPEND write alone never lost appends to other appends — the races were append-vs-rewrite). One exclusive mode on both sides because `msvcrt` has no shared byte-range lock. Readers stay lock-free: atomic rename plus the existing partial-tail handling cover them.
- **Sync and tooling.** `*.lock` added to `.gitignore` and to the `.stignore` template `--init` writes (existing installs: add the line by hand — README documents this, the locking scope limitation, and the busy message). `--doctor` now reports the active backend: `File locking: flock|msvcrt|lockfile fallback (sidecar .lock files)`. Never hold a lock across an interactive `prompt()`/`input()` — conflict-resolution prompts stay outside, with `rewrite_line_in_file`'s line verification catching stale plans. Tests: `tests/test_locking.py` grows to 32 (mutual exclusion across processes/threads, timeout + release-on-exception, reentrancy, SIGKILL release, the fallback suite including stale-lock cleanup, the three measured race regressions as **threads and subprocesses** — editor+appender 400 appends, two editors ×150, `save_favorites` vs `set_currency` — with no `.tmp`/`.bak` stragglers, the three static checks, an overhead guard on locked appends, and the 423 mapping); full suite 2899 green.

---


### Note saves — locked, atomic, conflict-aware

- **Note saves can no longer silently overwrite each other.** `svc_save_file` now takes the Part B sidecar lock, stages through `AtomicWrite`, and supports optimistic concurrency: `svc_read_file` returns `{content, rev}` (rev = 16 hex of a SHA-256 over the file's **exact bytes** — bytes, not mtime, so a line-ending-only change from a synced device is still a conflict, the safe choice) and a save carrying a stale `base_rev` raises `NoteConflictError` instead of writing. The route maps it to **409** `{ok:false, conflict:true, rev, error}`, plus **400** for a non-JSON body and **423** when the lock is held; `force=True` (the editor's Overwrite) bypasses the check, an *identical-bytes* save with a stale rev succeeds without rewriting, and a missing `base_rev` (CLI, older clients) keeps the legacy write — still locked and atomic. The parent-folder-deleted case keeps its existing error message instead of resurrecting the folder.
- **A note's `ptos-id` first line survives any save.** Under the lock, `svc_save_file` re-prepends the file's existing id comment whenever the incoming content dropped it, and `ensure_note_id` does its read-check-write atomically (an existing id is returned without touching the file — mtime and bytes unchanged), so adding a link id while the note is open in an editor can lose neither side.
- **The editor shows a conflict banner instead of a silent overwrite.** `_markdown_editor.html` gained `#md-conflict-banner` (Reload / Save mine as a copy / Overwrite) and a `#md-save-status` line, and the save contract is promise-based: `window._mdSaveFn(silent, opts)` resolves `{ok, rev}` or rejects `{status, rev?, error}`. `notes_edit.html` sends `base_rev`, advances `_baseRev` on success, and saves a copy as `<name> (my edits …).md` with `base_rev:"absent"` (a collision there is still a 409). A 423 retries once, then keeps the message and the **dirty flag** — the old flow cleared dirty *before* the save finished, so a failed save could silently drop keystrokes. The journal's `_mdSaveFn` is promise-ified the same way (its save path was already locked+atomic).
- **Every remaining note writer is locked and byte-exact.** `create_file`, `rename_note`, `delete_note_entry` (which also remove the old sidecar so no orphan `.lock` lingers), the CLI `_resolve_notes_conflict` and the web `keep_conflict`/`save_merged_note` branches all write through `file_lock` + `AtomicWrite` — via the **byte stream**, because text mode turned incoming `\r\n` into `\r\r\n` on Windows; `rename`/`delete` of a missing path keep their original errors. Both config restores (engine + service) now copy each file under its sidecar lock, so a restore racing a Settings save serializes instead of interleaving; backup restore sweeps crashed-writer `.bak`/`.tmp` leftovers, and enumeration already gates notes on `.md` (tree, search, backlinks, backup zips, demo seeding/fresh detection, `latest_data_mtime`).
- **Tests:** `tests/test_notes_save.py` (34) — two threads **and** two subprocesses ×200 saves each (final bytes always exactly one complete content, no `.tmp`/`.bak` stragglers), crash-during-`os.replace` safety, the full rev matrix (stale/fresh/legacy/force/identical), id-vs-save races, route shapes 409/423/400 with a genuinely held lock, byte-exact round trips (UTF-8, LF, CRLF, lone CR), enumeration exclusion (tree/search/backlinks/backup zip), orphan-sidecar cleanup after rename/delete, and static pins on the editor contract and writer implementations; full suite green. Manual checks: two tabs on one note, id-added-while-open, sync-delivered change while open.

### Journal — validated dates, locked, conflict-aware

- **Journal dates can no longer escape the `journal/` folder.** `parse_journal_date()` accepts exactly `YYYY-MM-DD` (rejecting path separators, `..`, whitespace and Python's relaxed ISO forms); `/journal/save` and `/journal/delete` return **400** for anything else. `journal_path`, `get_journal_path` and `delete_journal` validate via the new parser and re-check containment (`realpath` + `commonpath`) — the save path could write to an arbitrary location and the **delete path could remove an existing file outside `journal/`** (both confirmed).
- **Journal saves carry the same optimistic concurrency as note saves.** The page loads the file's `rev`, every save sends `base_rev`, and a stale save returns **409** with a Reload / keep-a-copy / Overwrite banner instead of silently overwriting; the lock timeout is **423** with retry. `POST /journal/copy` writes a server-named `YYYY-MM-DD (my edits HHMM).md` beside the entry; delete accepts an optional `base_rev` (409 when stale).
- **Line endings no longer look like conflicts.** The identical-content rescue in note and journal saves compares text modulo CRLF/CR, so a CRLF file loaded into the editor (which normalizes to LF) saves without a false 409; PTOS still writes LF.
- **Same audit, same class of bug elsewhere — fixed.** `/api/conflict/resolve` (BASE_DIR joins from JSON), `/backup/restore` (JSON `name`), and the Log Editor routes (`editor_get` had **no validation at all** — `?file=../config/secret.toml` was an arbitrary read) now validate every request-derived path; five weak `startswith` containment checks in record edit/delete/bulk routes use `commonpath` via `ptos._path_within`. A static AST test guards any future `os.path.join` of request-derived values in `ptos_web.py`.
- **Tests:** `tests/test_journal_save.py` (71) — validator matrix, traversal write/delete, route 400/409/423, thread race (exactly one winner), copy, rev-aware delete, line-ending rescue, the AST guard, and the sibling-route fixes.

### Platform hardening — Windows retries, stale-lock cap, permissions, exclusion probe

- **Windows sharing violations are retried instead of failing the write.** Every `os.replace`/`os.rename` in the write paths goes through `replace_with_retry`/`rename_with_retry` (PermissionError winerror 5/32/33 retried ~2 s on a 20 ms loop, then `FileBusyError`/HTTP 423) — a file briefly opened by an indexer or antivirus no longer kills the save.
- **A stale sidecar lock is broken after 10 minutes regardless of owner liveness.** `_pid_lock_is_stale` gained a hard age cap (`_LOCK_MAX_AGE_SECONDS`): a recycled pid that now belongs to an unrelated live process can no longer lock a file forever (the previous logic required the owner to be verifiably dead *and* waited 60 s only when the pid was absent on this host).
- **Temp files keep the target's permissions.** `_make_temp_file` creates with `0666`+umask and `copymode`s from the target, so the atomic swap cannot silently drop a file's group-readable mode (mkstemp's fixed `0600` did exactly that); new files get normal umask permissions instead of `0600`.
- **Lock exclusion probe.** First lock use (and every `--doctor` run) proves the active backend actually excludes a second handle on the same file; a filesystem that lets two handles lock at once is downgraded to the pid+host lockfile fallback with a logged warning, and `--doctor` reports `exclusion probe passed|FAILED`. A lockfile-mode probe that fails is logged but has nowhere lower to go.
- **Doctor `.stignore` check.** `--doctor` warns when the data folder's `.stignore` is missing `*.tmp`/`*.bak`/`*.lock` (the live workspace was missing `*.lock` — the pre-existing-install gap) and `--doctor --fix` appends them idempotently.
- **README rewritten** to match: the Atomic Operations "File writes" section now documents the sidecar lock, unique temp, no copy-back restore, the platform backend table, the exclusion probe, and the LF line-ending note; the "Crash safety" claim of restore-from-`.bak` was corrected (the rename is the only mutation).
- **Tests:** `tests/test_locking.py` grows by 20 (stale-cap, temp-permission preservation on POSIX, sharing-violation retry + real ctypes `CreateFileW` integration, exclusion probe pass/downgrade/once-per-process, doctor probe line, `.stignore` warn/fix/idempotent, and a static AST pin that no bare `os.replace`/`os.rename` survives outside the retry helpers).

### Charts — inline SVG over group, trend and pivot results

- **Saved queries can render as charts.** A new `chart` key (`bar`, `hbar`, `line`, `stacked`) on any group, trend or pivot query in `queries.toml` makes the Queries page — and the same query embedded in a note or journal — render an **inline SVG chart above the data, with a Chart | Table toggle**. No chart library, no build step, no canvas: pure SVG string builders in the shared `widgets.js`, so the Queries page, dashboards' underlying queries and markdown embeds can never drift apart. Group charts plot the total (or count when the query doesn't sum), trend charts honor a new `y = count|total|avg` series key, and stacked pivot charts turn rows into colored series over the columns (top 12 by grand total + an "Other" bucket; vertical bars auto-switch to horizontal past 8 categories or long labels). Every label is escaped, each bar/point carries a `<title>` tooltip, and each chart is `role="img"` with an aria-label summary. Colors come from new `--chart-1`…`--chart-8` palette variables in `base.css`.
- **Validation is save-time and strict** (`_validate_chart`/`_validate_y` in `ptos_service.py`): group → bar/hbar, trend → bar/line, pivot → stacked/bar, and `chart` on a records/metric/dashboard query is rejected with a clear error. A *hand-edited* invalid value at runtime falls back to the table instead of erroring, while an explicit embed override (` ```ptos name="x" view="group" chart="hbar" `` `) is validated strictly like any other embed input — `resolve_embed` whitelists the new key and `run_query` gained optional `chart`/`y` override parameters. Clearing Trend/Pivot/Chart in the Query Builder now actually deletes the key: the scoped writers treat form-supplied keys as *owned*, fixing the preserve-unknown merge that used to resurrect them.
- **Query Builder carries the full analysis state.** The Queries tab editor gained Trend (periods), Pivot (row, col) and Chart fields plus a Y selector for trend queries; the Chart dropdown's options recompute from the active view kind (mirroring the server matrix client-side, so an invalid combo can't be saved), and the TOML preview shows the new keys. The three starter group queries (`expenses_by_category`, `expenses_by_domain`, `income_by_source`) now ship a `chart` so a fresh install demos charts immediately. CLI text bars (spec §5), drill-down and dashboard-tile charts are deliberately deferred; tests: `tests/test_charts.py` (51 tests — save matrix, ownership/clearing, run-query payload + overrides, embed overrides, `/queries/run`, the ad-hoc preview, widgets/CSS/QB static scans, starter validity).
- **The Query Builder previews charts before saving.** When the editor's query is a group, trend or pivot — with or without a chart selected — the Live records box now runs the *unsaved* spec through the real query pipeline via a new `run_adhoc_query` service function and `POST /api/query-builder/run`, rendering with the same `renderResult` as the Queries page (Chart | Table toggle included). The saved-query `run_query` and the ad-hoc path share one dispatch (`_run_query_spec`), so they can never drift. Plain records queries keep the existing `/browse/run` + interactive record table. The template now loads `widgets.js` (its former local `summaryBar` removed to avoid shadowing the shared one).
- **Horizontal bar charts draw left-to-right with correctly placed axis ticks.** `chartHBar` used the vertical `_chartY` mapping, so the axis ran backwards (zero on the right), and an operator-precedence slip (`Math.round(ml + offset * 100) / 100` — `*` bound to the offset alone) scattered the tick labels near the left margin: a 404.8k bar looked like it barely reached the misprinted 200k tick. Bars now use a dedicated `_chartX` (zero at the left, values growing right) and the ticks are parenthesized onto the same mapping, so bar tips and axis labels always agree.

### Favorites — bookmark any page

- **New Favorites feature: star any PTOS page and get back to it in one click.** Markdown buried in folders was the motivation — a favourite can be a deep note (`/notes/edit/clients/northside/clinic.md`), a filtered Browse view, a board, a journal date, any internal path plus query. A **★ button** is visible on every page (mobile topbar, desktop sidebar section header): click it to bookmark the current URL after a name prompt prefilled from the page title, click the filled star to remove. `window.PTOS.favUrls` tells the client whether the current page is already starred.
- **A Favorites group sits in the sidebar on every page**, right under the search box — one row per favourite with the current page highlighted — and the mobile **More menu** carries the same list. Rows update **in place** after a star (no reload), following the habit-toggle precedent. `web_static/js/favorites.js` owns `toggleFav()`.
- **`/favorites` page** (shortcut **G F**) manages the list: add by name + path, rename, reorder with ▲▼, remove. The route, the `POST /api/favorites/add|remove|rename|move` endpoints, the sidebar markup, the `g f` chord and a star icon all ship together; the starter config gains a commented `[favorites]` block.
- **Favourites are stored as one `[favorites]` section in `config.toml`** — an ordered `items` list of `{name, url}` inline tables, one per line so the file stays hand-editable. Saving goes through a new **surgical block writer** (`ptos.save_favorites`): it rewrites only the lines from the `[favorites]` header to the next table header (walking back over the next section's leading blank/comment run), leaving every other byte of `config.toml` untouched — comments and hand formatting elsewhere survive a star. A full `tomli_w` rewrite was rejected because it drops all comments and favourites save often. URLs are validated like `return_to` (`/` required, `//` rejected), names must be non-empty, max 100 entries, and `get_favorites()` skips hand-edited garbage so a synced-in bad line can't break the sidebar.
- **A collapsed sidebar Favorites group used to hide your saved favourites — including forever, across reloads.** The section header is one click away from the ★, and that collapse is remembered in `localStorage`, so rows landed in a `max-height: 0` container and vanished. `favorites.js` now **expands the group on every page load when it is collapsed and at least one favourite exists** (an intentionally collapsed *empty* group stays collapsed), clicking the section header so `sidebar_collapse.js`'s in-memory state and `localStorage` stay in sync — writing localStorage directly would be clobbered by that script's stale copy on its next toggle. A successful star expands it too (after the row is inserted). Failures are no longer silent either: `favorites.js` and the `/favorites` page now surface non-JSON responses and rejected fetches (`alert` / `favMsg`) instead of swallowing them in a promise with no `.catch()`.
- **The sidebar Favorites group rendered empty even with favourites saved — rows present in the DOM but clipped to zero height.** `#fav-group` is the only `overflow: hidden` direct child of the fixed-height `.sidebar` flex column: `nav.sidebar-nav` carries `flex: 1` (basis 0%) but `min-height: auto` resolves to its min-content (≈1095px), which exceeds a normal viewport, so the flex algorithm freezes the nav at min-content and redistributes the remaining deficit to its siblings — the group's automatic minimum is 0 (because of `overflow: hidden`), so it absorbed the whole deficit and collapsed to `height: 0` with its rows laid out but invisibly clipped ("Favorites heading only, open but empty", while the star still highlighted correctly). `.sidebar-nav-group` now sets **`flex-shrink: 0`** (base.css), pinning it at its content height and letting the sidebar's `overflow-y: auto` scroll the excess instead; pinned by `TestFavoritesSidebarCss`.
- **Starring a page saved it but threw a scary "Couldn't update favorites: … not a child of this node" alert.** `favorites.js`'s `patchList` inserted More-menu rows with `#more-menu.insertBefore(a, manageM)`, but the manage link lives one level deeper (`#more-menu > .more-menu-content > .fav-more-manage`) and `insertBefore` only accepts a **direct child** as its reference node — so the sidebar rows were added first, then the very first More-menu insert threw, which also skipped the trailing `setStars()`/`markActive()`/`expandFavGroup()` calls (stale star glyph, no auto-expand, until reload). Rows now insert into `.more-menu-content` itself; pinned by `TestFavoritesJsStatic`.
- **CLI intentionally omitted** — favourites bookmark web pages, so this is a documented inherently-UI feature; the engine writer and service CRUD are still covered by tests (`tests/test_favorites.py`, 54 tests: writer byte-identity/CRLF/quoted-header/round-trip, service CRUD + validation, cache visibility, web routes, shell markup, sidebar CSS + JS pins, chord, starter parity, script-breakout escaping).

### Favorites hardening

- **Saving favourites could silently corrupt `config.toml` and take the whole app's config down.** `save_favorites`' header regex only matched the bare `[favorites]` form, so a legal commented header (`[favorites]  # my links`), inner spaces (`[ favorites ]`) or a quoted spaced form (`[ "favorites" ]`) went unmatched — the writer then *appended a second* `[favorites]` table, leaving an unparseable file and every config read failing until it was fixed by hand. The regex now matches all header variants, and a **parse-before-write safety net** sits on top: the rewritten text must parse with `tomllib` and round-trip the exact list being saved, otherwise `save_favorites` raises `PTOSError` ("favorites unchanged") with the file byte-untouched — catching any header form the regex still misses.
- **Cross-site form posts could reach write endpoints with the browser's cached Basic auth.** `get_json(force=True)` accepts `text/plain`, which needs no CORS preflight, so a malicious page could POST `text/plain` body to `/api/favorites/*` and `/api/conflict/resolve`. All five state-changing JSON endpoints now parse with `silent=True` and answer `400` with a clear "JSON body required" error; every front-end caller already sends `Content-Type: application/json`, so nothing legitimate breaks. A global `_reject_cross_origin_writes` guard adds defence-in-depth: any `POST`/`PUT`/`PATCH`/`DELETE` whose `Origin` header doesn't case-insensitively match the host (or is `null`) is rejected `403` — no-`Origin` clients (curl, CLI) and all `GET`s pass untouched.
- **Internal-URL validation was duplicated and weaker than it looked.** `_safe_return_to` and the favourites validator were two inline copies that only checked "starts with `/`, not `//`" — a backslash form (`/\evil.com`, `/<TAB>/evil.com`) passes that check but browsers normalize `\` to `/`, resolving off-site. Both now share one `_valid_fav_url` (string, ≤2048, `/`-prefixed, no `//`, **no backslash, no control characters**, empty `scheme`/`netloc` after `urlsplit`), so the two can never drift; hostile synced-in favourites are dropped on load. Tests: `tests/test_favorites.py` gains `TestInternalUrlValidator`, `TestSaveFavoritesGuard`, `TestJsonContentType`, `TestOriginGuard` plus every-header-variant writer cases (231 tests across favorites/after-save/security/conflicts suites).

### Dependency files

- **One source of truth for dependencies: `requirements.txt` + `requirements-dev.txt`.** The project had no dependency file at all — CI installed an inline package list, the README said `pip install flask tomli-w`, the PythonAnywhere guide said only `pip install flask --user`, and the three launch scripts each pip-installed their own pair. All four now install from the same files: runtime (`flask`, `werkzeug` — imported directly, so declared even though Flask pulls it in — and `tomli-w`), with `requirements-dev.txt` adding `pytest`/`pyyaml` for the suite and CI. `tomli` is deliberately absent (only reached by the `except ImportError` fallback on Python < 3.11, and the floor is 3.11), and `pystray`/`PIL` stay absent because the desktop tray degrades gracefully without them. Upper bounds (`<4`, `<2`) block a surprise major release breaking fresh installs.
- **Missing `tomli-w` can no longer print a raw traceback.** The ten engine sites raised a bare `RuntimeError`, which `ptos_cli` never caught — `--set-name` died with a stack trace. They now `sys.exit("tomli-w not installed: pip install tomli-w")` (the engine's convention), which the CLI turns into a clean one-line error and the web layer already converts to `PTOSError` via its per-request `sys.exit` patch; pinned by subprocess tests that block `tomli_w` through `sys.meta_path` and assert on message + exit code + absence of `Traceback`.
- **A drift guard keeps the files honest.** `tests/test_ci_workflow.py` AST-parses every `*.py` in the repo root, `scripts/` and `tests/` and asserts: product imports are declared in `requirements.txt`, suite imports in either file, no unused pins in either file, CI installs from `requirements-dev.txt`, the README install section uses `-r requirements.txt` and states Python 3.11+, and every `import tomli` remains an `except ImportError` fallback. Adding a third-party import without declaring it now fails here instead of as an ImportError mid-job.

## 2026-10-14

### Blocks mode — a block editor for notes and journals

- **Notes and journals gained a Blocks mode: an editable twin of Preview.** The **⬚ Blocks** toolbar button (next to Preview) swaps the note for a vertical list of *top-level blocks* — each markdown element (heading, paragraph, list, quote, table, divider, code fence) and each ```` ```ptos ```` widget — and every block carries **＋ ✎ ⇄ ▲ ▼ ✕**: **＋** adds a block after it (a persistent **＋ Add block** row does the same at the end), **✎** edits just that block in place, **⇄** changes the block's type or content, **▲/▼** and dragging reorder, **✕** deletes. This is the "blank page where I add markdown and widgets with add/edit/move buttons" you asked for; raw edit, Preview, Colour and the `/` menu all stay exactly where they were.
- **Adding a widget is a picker, not a blank TOML box.** **＋** opens the same grouped menu `/` uses — Format helpers plus every configured query, metric, dashboard, threshold, board, habit, calendar, due section and project, followed by the time-window step for the kinds that honour it — so you pick a real name rather than hand-writing TOML; **✎** still gives the raw box afterwards for `limit`/`title` tweaks. The menu is now exposed as `window.openSlashPicker(anchorEl, onPick)` and shares one builder core with the keystroke path; `window.openSlashMenu` and the **⊞ Insert view** button are untouched. Format items carry a `seed` alongside `run` so the same list can create a block with no caret, and the block's editor opens with the caret parked in the right spot.
- **⇄ retypes a block without losing its text.** It re-opens the same picker and, instead of adding, applies the choice *to this block*. A Format pick re-styles the block in place: `Hello` becomes `# Hello`, `- Hello` or `> Hello` (headings touch the first line; lists and quotes touch every non-empty line, and an existing leading `#`/`>`/`-`/`1.` marker is stripped first so nothing stacks up), and bold/italic/strike/code wrap the text rather than replacing it with a placeholder. Table and Divider — which have nowhere to carry text — fall back to their skeleton, and an empty block does the same and opens the inline editor. Picking a widget just replaces the block. Each Format item declares how it applies via a new `xform` field next to its `run` and `seed`, so the `/` keystroke path and ⇄ can't drift. Changing happens by object identity, not a captured index, so a menu that was open while the document shifted can't restyle the wrong block.
- **The text area stays the single source of truth.** Every block action rebuilds the document (blocks joined by a blank line — canonical reflow after the first edit) and writes it back through the normal `input` event, so the 2.5s autosave, dirty tracking, `[[` autocomplete and backlinks are the code path they always were — no second save route, no drift between modes. Splitting uses `marked.lexer` with a partition guard: if the lexer's pieces ever stop summing back to the original chunk, the whole chunk is kept as one block, so content can never be dropped. Widget bodies render through new `window.embedFetch` / `window.embedRenderBody` helpers lifted out of `embeds.js`, so Blocks and Preview show identical widgets.

### The preview is now a pure render

- **Preview embed cards lost their buttons; the preview is just the finished page.** The ✎ (edit the embed's TOML), ▲/▼ (move) and ⟳ (refresh) controls, plus drag-to-reorder, are gone from the preview — a preview now shows only the widget's title, its **Open →** link and the rendered result. This was duplication waiting to happen: Blocks mode owns the text source and provides every edit / move / add control, so a second copy in the preview only kept two code paths for one job alive. `mountEmbeds` now takes the pane alone and writes nothing back.
- **The code that went with them is gone.** `_wireReorder`, `_swapWith`, `_moveBy`, `_editWidget`, `_applyEdit`, `_cancelEdit`, `_fenceLines` and the pure `swapRegions` / `replaceRegion` helpers were deleted from `embeds.js` along with the preview-only CSS. The preview keeps just the card chrome. `embedRegions` stays — Blocks mode cuts fences with it. A failed embed still paints its name so you can tell which fence broke, and the fix is Blocks mode's ✎.

### Calendar embed shows the day's records below the grid

- **Calendar embeds list each day's records in a static detail list under the month grid.** The in-cell chips stay (up to 3 per day + a `+N more` line), but the embed now also prints a per-day list below the grid — every day that has records gets a header with its ISO date and a **Browse →** link that opens exactly that day in `/browse?time=range&from_date=…&to_date=…`, followed by one row per record showing its full `type · value1 · value2` label and note when present. An empty month shows a quiet "No records this month." line instead. This is the embed's answer to the `/calendar` page's expand-a-day list, and it is read-only like every other embed — the Browse link is the escape hatch.
- **Habit embeds are untouched.** The habit heat grid keeps the shared `.emb-cal-cell` classes, so only the new `.emb-cal-day*` / `.emb-cal-rec*` styles were added to `_markdown_editor.html`.

### Pick a time window when inserting an embed

- **The `/` slash menu and ⊞ Insert view now ask which time window you want.** Choosing a query, metric, dashboard, threshold, board, habit or calendar from the menu opens a second short list — "Time window — NAME" — offering **Default (as configured)** plus every window the server advertises (today, this/last week, this/last month, this/last quarter, this/last year, all time, and your configured cycles). Picking one adds `time = "…"` to the inserted ```` ```ptos ```` block alongside `name` and the explicit `view`, so an embed can render `time = "last-month"` without hand-editing TOML. Esc cancels without inserting; choosing **Default** omits the `time` line entirely so the embed keeps its configured window.
- **`due` and `project` deliberately skip the step** — a due embed ignores `time` (its window comes from the `[due.*]` config) and a project embed always scans all time, so offering a window there would be a lie.
- **The window list comes from the candidates endpoint.** `GET /api/embed/candidates` now returns `time_options` — `_get_time_options()` minus the `year`/`month`/`date`/`range` picker codes, which need extra form fields a one-line embed can't carry. The menu falls back to a small built-in set if the fetch fails, and the step reuses the same rows and ↑/↓/Enter/Esc keybindings as the main list.

## 2026-10-13

### Calendar records show field values

- **Day cells now label each record with its field values.** Calendar day records were titled with the first of `name`/`client`/`intent`/`title`/`subject`, falling back to `(type)`. Each record is now shown as its type plus the next 2 field values in line order (`type · value1 · value2`, e.g. `expense · 500 · food`, no field names), in both the collapsed day chips and the expanded per-day list. Empty fields and the reserved `tag`/`id`/`links`/`note` tokens are skipped.
- **Calendar embed labels records inside the day cells.** The ` ```ptos ` calendar embed kept its month grid but showed only day counts; each day cell now shows the day number plus up to 3 records as `type · value1 · value2` (a `+N more` line when there are more), mirroring the page.

### Calendar display fields

- **Per-calendar `display_fields`.** A `["calendar.NAME"]` entry in `queries.toml` now takes an optional ordered `display_fields = ["name", "amount"]` list — the field **values** shown as each record's label (order preserved, missing/empty values skipped, `note` allowed). Without it the label falls back to the first two field values, exactly as before. Applies to both the `/calendar` page and the calendar embed, since both read `get_calendar_data`.
- **Query Builder input.** The Calendars tab's editor gained a "Display Fields" text box (comma/space separated) alongside filters and initial month; it round-trips through `save_calendar`/`save_queries_full` and is preserved on saves that omit it. Hand-edits to `queries.toml` work too.
- **Config changes take effect immediately.** The `get_calendar_data` cache key now folds in a fingerprint of the calendar's `filters` + `display_fields` (`calendar:{name}:{year}:{month}:{fp}`), so editing a calendar config — via the Query Builder, a hand-edit, or a Syncthing delivery — is no longer served stale from the previous render.
- **Starter** ships a commented `display_fields` example under `["calendar.personal"]`.

### Fix record saving on Android and Linux

- **Appending any record raised `AttributeError` on POSIX.** `ptos.append_line_fast`'s POSIX open path combined the append flags with `os.O_BINARY`, which exists only on Windows — so on Android/Linux every `--add`, quick capture, habit toggle and web record save failed with "module 'os' has no attribute 'O_BINARY'" before writing a byte. The flag is now `getattr(os, "O_BINARY", 0)` (POSIX has no text-mode translation), restoring record/todo appends on every platform. The append-race tests used the same Windows-only flag on their raw `os.open` calls and now share a `_o_append()` helper so they run on Linux CI too.

### Drag to reorder embedded widgets in the preview

- **Embed cards can be reordered and the order is written back to the source.** In the note/journal preview, drag widget card A onto widget card B to **swap** the two fenced ```` ```ptos ```` regions in the markdown — a "swap pair" move: A's and B's fences exchange place, anything between them stays put. Cards also get ▲/▼ buttons in their header (touch-friendly; the buttons make the same swap Move in place of mouse drag). The move rewrites the textarea's value through a pure `swapRegions` helper and dispatches an `input` event, so the preview re-renders and the 2.5 s debounced autosave saves the new order exactly like typing; cards are matched back to their fence regions by rank after re-scanning the live text so a mid-edit drift can't address the wrong region. `_markdown_editor.html` passes the textarea to `mountEmbeds(pane, src, srcEl)`; without it cards render read-only with no reorder controls (reordering is UI-inherent — the engine/service side is untouched).
- **Swap helpers are pure, newline-preserving and exposed for tests** — `window.swapEmbedRegions(text, a, b)` and `window.embedRegions(src)` in `embeds.js` keep LF vs CRLF, handle uneven region lengths and either drag direction, and a single-embed note is untouched. Verified with a `node` vm harness (13 cases).
- **Tests** — `tests/test_embed.py` markup pins: the editor passes `document.getElementById(_eid)` to `mountEmbeds`, embeds.js ships `embedRegions`/`swapRegions`/`_wireReorder`/the `drag-over`+`dragging` classes and the `input` dispatch, and the partial styles `.dragging`/`.drag-over`/`.md-embed-move`.

### Static syntax colour view in the markdown editor

- **The markdown editor shows colour on demand, not while typing.** Notes and journals now have a 🎨 **Colour** toolbar button that swaps the plain `<textarea>` for a read-only coloured view of the same source — headings, bold/italic/strikethrough, inline code, `[links]`, `[[cross-links]]`, list markers, blockquotes, rules, task boxes, and TOML inside fenced ```` ```ptos ```` blocks. Clicking the coloured view returns to editing and focuses the textarea. This replaces the earlier always-on colour overlay, which rebuilt a highlight mirror on every keystroke — a measured ~1.3 ms at 50 lines and ~44 ms at 2000 lines of `innerHTML` re-parse and layout for no benefit the on-demand view lacks.
- **The editor stays a plain `<textarea>`.** Editing is unchanged: bracket `[[` autocomplete, the `/` slash-embed menu, live embeds and the 2.5 s debounced autosave all read and write the same textarea. `web_static/js/md_highlight.js` now exports only the pure tokenizers (`mdHighlight.markdown` / `mdHighlight.toml`); the overlay mirror, its metric-copying/scroll-sync plumbing, the trailing-newline shim and the `.md-hl*` CSS are all gone, and the textarea keeps its simple `line-height:1.85` style.
- **Tests** — `tests/test_md_highlight.py` rewritten: tokenizer purity and span classes are pinned, and the partial is pinned to the static view (a `<pre id="md-syntax" class="md-syntax">`, the 🎨 toggle, `setMode("syntax")` rendering via `mdHighlight.markdown`) with the overlay CSS/`attachMdHighlight` asserted absent.

### Insert a view or embed from the editor toolbar

- **⊞ Insert view.** A new toolbar button in the note/journal markdown editor calls the existing `/` slash menu, so the whole picker — the Format helpers plus every embeddable query/metric/dashboard/threshold/board/habit/calendar/due/project — is reachable without typing `/`. `window.openSlashMenu(el)` in `web_static/js/slash_embed.js` focuses the textarea, inserts a `/` at the caret (prepending a newline when the caret isn't at line start/after whitespace, so the menu's token matches), dispatches an `input` event, and lets the attached menu take over; no second picker is defined. Clicking the button blurred the textarea, and the editor's `blur` handler was closing the menu 150 ms later — the pending close is now cancelled whenever the menu opens (and skipped if focus returned to the textarea), and the button switches back to Edit first when clicked from Preview/Colour mode. UI-inherent — the engine/service side is the read-only candidates helper it reuses.
- **Tests** — `tests/test_embed.py` pins the toolbar wiring and the `openSlashMenu` helper.

### Android widget always checks for updates

- **A widget tap no longer waits out the 6-hour throttle.** `run_ptos_android.sh` wrote a plain copy of itself to `~/.shortcuts/run_ptos.sh`, and a widget launch passed no arguments — so it hit the "already checked recently" branch and pulled nothing until the window elapsed. The shortcut is now a tiny wrapper that `exec`s the real launcher with `--update`, so every home-screen tap fetches (still bounded to `timeout 8`); running `bash run_ptos_android.sh` directly stays throttled.
- **Failed fetches are reported honestly.** Both launchers compared `HEAD` against the *local* `origin/main` after a fetch whose exit status was discarded (and whose errors were sent to `/dev/null`), so a dead or slow network printed "Already on latest version." even when the remote had moved. The fetch's status is now checked: genuine failures print "Update check failed (offline?) — continuing with local version.", and the skip branch hints "run with `--update` to check now".
- **The run copies track the latest launcher.** `~/run_ptos_android.sh` and `~/.shortcuts/run_ptos.sh` were written *before* the git pull, so they always lagged one launch; they are now written after it.
- **Tests** — `tests/test_launch_scripts.py` pins the fetch-failure message on both scripts and the widget wrapper's `exec … --update`; README notes the `--update` escape hatch.


---

## 2026-10-12

### Live embeds in notes and journals

- **Markdown pages can embed live reports.** A fenced ```` ```ptos ```` block containing TOML renders in the note/journal preview as a read-only widget instead of a code block. `ptos_service.resolve_embed(spec)` validates the spec, infers the kind from `queries.toml` (dashboard → metric → threshold → base query) when `view` is omitted, calls the matching service function, and attaches a `title` and an **Open →** link to the full page. Supported `view` values: `records`/`group`/`pivot`/`trend`, `metric`, `dashboard`, `threshold`. Optional `time`/`from_date`/`to_date` choose the window and `limit` truncates a records result.
- **Server route.** `POST /api/embed/resolve` parses the block body with `tomllib` and returns `{ok, data}` / `{ok: False, error}`; bad or empty TOML maps to a user-facing message. The client injects only server-derived strings and the server escapes them.
- **Shared renderers extracted.** The query/dashboard/threshold render helpers moved out of `queries.html` into `web_static/js/widgets.js` (which `queries.html` now loads) plus a new `web_static/js/embeds.js` mounter; `_markdown_editor.html` loads both via `av()` and calls `mountEmbeds(pane)` after `marked.parse`. Records embeds use a new `renderRecordsStatic` (a flat read-only table — no `RecordTable`, CSV, sort, or inline edit/delete). `Demo/welcome.md` in the starter gained a worked example.
- **`/` slash command to insert an embed.** Typing `/` at the start of a line (or after whitespace) in the note/journal editor opens a Notion/Logseq-style menu listing every embeddable query, metric, dashboard and threshold (`web_static/js/slash_embed.js`); it filters live as you type, navigates with ↑/↓+Enter/Tab, and inserts a `name = "…"` block at the caret, then re-renders the preview. Candidates come from `GET /api/embed/candidates` → `svc.get_embed_candidates()`, which reuses the exact filtering the `/queries` page applies (`queries_get` now reads the same helper, so the page and the menu can't drift). CLI-parity note: this is a UI-inherent autocomplete; the engine/service side is the read-only candidates helper, and it lands with tests.
- **`/` slot also inserts markdown formatting helpers.** The same menu opens with a client-side **Format** group on top of the embed candidates: headings (`/h1`–`/h3`), bulleted/numbered/task lists (`/ul`/`/ol`/`/todo`), quote, code block, divider, table, and inline styling (bold/italic/strikethrough/inline-code/link). Each helper inserts its markdown at the line start (or wraps the caret) and positions the caret where typing continues; the embeddable groups sit below. Purely client-side — no engine change.
- **Tests** — `tests/test_embed.py`.

### Embeds grow the board, habit, calendar, due and project widgets

- **Five new embeddable kinds** mirror the pages they came from: `board` (`["board.NAME"]` → lane chips with counts + rollups + matched-clients count), `habit` (`["habit.NAME"]` → streak + mini month heat grid), `calendar` (`["calendar.NAME"]` or the reserved global `__all__` → one mini month with per-day record counts), `due` (`["due.NAME"]`, `default` → the default for the `[due.*]` sections → an overdue strip with heat dots) and `project` (`["project.NAME"]` → a drift/stall/todo/record stat card). Each links back to its real page ("Open →"); all are read-only compact versions of the existing pages, rendered by new `renderBoard`/`renderHabit`/`renderCalendar`/`renderDue`/`renderProject` helpers in `web_static/js/widgets.js` on top of a small `.emb-*` CSS block in the markdown-editor partial.
- **Kind inference extends to dotted sections.** When `view` is omitted, `resolve_embed` now checks dashboards → metrics → thresholds → `board.` → `habit.` → `calendar.`/`__all__` → `due.`/`default` → `project.` → base query. The `[calendar.*]` sections and `__all__`'s link use `urlencode`d names; unknown dotted prefixes and an unknown project name raise `PTOSError`. The calendar month is resolved from `from_date`, else the start of the `time` window, else the current month; `due` deliberately ignores `time`/`from_date`/`to_date` (its window is the config-driven `[due.*] days`), and `limit` truncates a due `rows` list while updating `count`.
- **The `/` menu gains the new groups.** `get_embed_candidates` now returns nine groups — queries, metrics, dashboards, thresholds, boards, habits, calendars, due (`default` first) and projects (dotted prefixes stripped) — and `GET /api/embed/candidates` emits them under kinds `q`/`m`/`d`/`t`/`b`/`h`/`c`/`u`/`p`, so a `/board`… `/project` pick works like the first four. Picking any item now inserts **`name` plus the group's explicit `view`** (`view = "query"`, `view = "calendar"`, …), so a menu-authored embed carries its own type and never needs inference.
- **Bare-`name` embeds infer only when unambiguous.** Inference still checks dashboards → metrics → thresholds → `board.` → `habit.` → `calendar.`/`__all__` → `due.`/`default` → `project.` → base query, but a name owned by **more than one** section (e.g. a base query `prescription` and a `["calendar.prescription"]`) now raises `PTOSError` naming the candidates with the fix (`add view = "…"`) instead of silently rendering the earlier section — so adding a dotted section later can never quietly change an existing embed's meaning.
- **Tests** — new inference/dispatch/route serialization tests for the five kinds in `tests/test_embed.py` (including the calendar month mappings, due-ignores-time and due `limit`), collision tests for bare-`name` ambiguity (raises; explicit `view` resolves to either side), an extended candidates + markup scan (the `/` menu ships the nine kind→view mappings), plus the explicit-view insertion pin; `node --check` clean.

### `get_trend` could not run (missing `_prior_periods`)

- **Trend queries raised `AttributeError`.** `ptos_service.get_trend` called `ptos._prior_periods`, which only existed in `ptos_cli.py`, so any trend result (the Queries page and the new trend embeds) failed with `module 'ptos' has no attribute '_prior_periods'`. `_prior_periods` now lives in `ptos.py` (single source) and `ptos_cli.py` imports it, so the CLI and web share one implementation.

### Record and todo appends become a true append-only write

- **Adding a record no longer rewrites its file.** `ptos.append_line_fast(filepath, line)` opens the file for atomic append and writes the whole line in a single append write, so two processes adding at once can never lose each other's lines. The old path read the file, rewrote it end to end, and renamed — a race between two writers silently dropped one another's records (measured 400/4000 lost). Existing bytes are never touched, so an append leaves no `.bak`/`.tmp` behind. `append_record` and `ptos_todo.add_todo` both use it; every other write (edit/delete/advance/convert, `save_todos`, config) still uses `.bak`+`.tmp`+rename.
- **Windows needed a different append primitive.** The C runtime's `O_APPEND` is a *seek to EOF, then write* pair, so two processes can seek to the same end and the second write **overwrites** the first's line (no duplicate, an arbitrary line lost, exit code 0). POSIX `O_APPEND` is atomic; on Windows PTOS now opens a `FILE_APPEND_DATA` `CreateFileW` handle and writes via `WriteFile`, where the kernel positions each write at the true end of file. A stress of 4 writers × 200 lines × 40 trials (32,000 appends) now loses zero lines, zero duplicates.
- **A torn or interrupted tail is isolated, never deleted.** If a file's last byte is not a newline (an interrupted write, or a hand edit that stripped it), the new line is written after a leading newline so the two can never glue together; nothing is truncated. A failed/partial write is rolled back only when the fragment is provably our own (`_rollback_after_failed_write`), so another writer's data is never cut.
- **The readers refuse a half-written line.** `ptos._parsed_file` and `ptos_todo.load_todos` already re-read when a file's `(mtime_ns, size)` changes; they now also drop a final line that lacks its terminating newline. A write that starts before the read and finishes after it leaves both bracket stats equal, so the tail check is what stops a parseable-but-wrong row from being served or cached during a concurrent append.
- **`ptos --lint` (and `lint_all_records`) flags an unterminated tail** as a warning ("file does not end with a newline — leftover append fragment, isolated") via `find_unterminated_tail_files()`.
- **`append_record(..., return_position=True)` returns the physical line index** (via `_physical_lineno`, a chunked newline count) for the appended line. Tests: `tests/test_tail_append.py` (two-process and four-process races, reader-during-append, rollback of short/failed/foreign-adjacent writes, CRLF and mixed endings, parity with the old writer, physical lineno semantics, no `.bak`/`.tmp`, H1 cache behavior, lint warning).

---

## 2026-10-10

### Universal search stops re-reading the corpus

- **One engine search path, one parse.** `ptos.search_records(query)` glob-matches a query against every `records/*.log` through the shared `_parsed_file` corpus and returns `(fname, 1-based lineno, line)` hits. The web `/search` records section and the CLI `--find` records section both previously re-opened and re-parsed every log per request (115 opens on the real corpus); both now delegate to the helper, so a search pays zero extra reads on top of whatever else the request already parsed. Journal/todo/notes branches are untouched, and demo rows still appear in results exactly as before.
- **Tests** — `tests/test_search_records.py` (substring/glob matches, physical line numbers counting blank/comment rows, comments never matching, demo-group files reachable, two searches sharing a single corpus open, a foreign hand-append picked up with no invalidation, and the `/search` page rendering `file:line` hits).

### Todo list gets a stat-validated read cache

- **`load_todos` no longer re-reads the file per call.** A module-level `_TODO_LOAD_CACHE` (keyed by path) serves cached parses until the file's `(mtime_ns, size)` changes — the same footprint trick as `_parsed_file` — so repeated loads in one process (web page render, due checks, the 5-minute notification thread) are free, while a hand-edit, folder-sync delivery, or a PTOS write is re-read on the next access with no invalidation hook anywhere. The returned lists are fresh copies each call and the shared `Todo` objects are read-only to callers: every mutating op (`add`/`complete`/`undo`/`edit`/`batch`/`rewrite`) rewrites its file before returning, which flips the cached stat and forces a re-parse of the next load.
- **Tests** — `tests/test_todo.py::TestLoadTodosCache` (parse count of one while the file is unchanged, external hand-edit picked up, `save_todos` rewrites refreshing `line_no`, returned lists isolated from the cache, a missing file self-healing on first append, and `complete_todo` behaving correctly after prior cached reads).

### `.stignore` also ignores `.bak`

- **Every atomic write briefly leaves a `.bak` next to its target.** The `*.tmp` rule already kept the temp copies out of sync, but the backup copies were not ignored. `--init` now writes `*.tmp` and `*.bak` into `.stignore` so neither transient stage ever syncs. Existing installs keep any `.stignore` already present (`--init` never overwrites); users whose data folder has none (or an older one) can re-run `--init` or add the line by hand.

---

## 2026-10-09

### Read-side caching: one parse for the whole request

- **Shared per-file parse cache.** A dashboard with N queries used to re-read and re-parse the same log files once per query (`get_dashboard('clinic')` parsed ≈26,000 lines). `scan_records` — and the board/habit/calendar `find_records_with_location`, whose own loop re-read and re-parsed per board column — now go through `_parsed_file`, one parse per `records/*.log` per generation, shared by every query/metric/threshold/board/habit scan. The entry is validated against the file's `(mtime_ns, size)` on every call, so a plain-text edit, a folder-sync delivery, or a rewritten file is picked up even when no invalidation path runs — a generation stamp alone would have missed a same-process write that bypasses the write paths.
- **`get_records` builds each row once.** The `recs:` cache now holds a shallow result and hands out per-row copies (previously a full `deepcopy` per call — ≈230 ms on the full corpus); row bodies are memoized by raw line content (`row:` keys, cleared on every invalidation path, content-keyed so an edited record can never reuse a stale row); the `datetime_fields()` lookup is hoisted out of the per-row loop; and `date_format()` resolves its config once (`date_fmt` cache, cleared with `_invalidate("config")`) instead of on every row.
- **Metrics stop re-parsing.** Weighted-average and max/min metrics re-parsed every matching line via `safe_parse_line`; `_run_base_query_lines` now accepts `return_parsed=True` and both `run_metric` and `get_metric` consume the parse the scan already did (`_metric_kvs` falls back to re-parsing if a caller's scan didn't produce parsed rows).
- **Measured on the real workspace** (8,832 records; cold = caches cleared): `get_dashboard('clinic')` 363 → 16 ms cold (126 → 5 ms warm); `get_records([], 'all')` 267 → 188 ms cold, 42 → 1 ms warm; `get_records([], 'tm')` 42 → 11 ms cold; `get_all_threshold_status()` 62 → 14 ms; `GET /` (home) 752 → 107 ms cold; `POST /browse/run` full-history 719 → 189 ms cold; a type=expense browse followed by type=income drops 174 → 15 ms, and re-browsing the same corpus with a different sort drops ─190 → 22 ms because every row body is already built. Parse-corpus memory ≈ 8 MB for 8.8k records.
- **Tests** — new `tests/test_parsed_corpus.py`: cache identity until the file changes, same-process writes picked up without invalidation, blank/comment skipping, service writes clear `pf:`/`row:`, derived fields computed once per corpus, returned rows isolated from the cache, schema/config changes clear the row memo, `date_format()` resolved once per config, and a whole-corpus scan contact count of one file open across three different queries.

### Record parsing gets its speed back

- **`parse_line` tries a fast path before the strict v2 tokenizer.** The strict reader (`_parse_v2`/`_tokenize_v2_fields`) is a character-by-character Python loop and was tried first on every line, so an already-migrated v2 line paid the loop cost and a legacy v1 line paid it *plus* the v1 parse — roughly 3 to 5 times the previous release's parse time. The new `_parse_v2_fast` handles the two common shapes directly (plain single-token lines via one `split()` + `partition("=")`; quoted lines via one compiled regex per field) and delegates anything unusual to the strict `_parse_v2`, which stays the single source of truth; a line it can prove is not v2 falls through to `_parse_v1` exactly as before. Measured on 3,000 lines: v2 about 16.3 ms → 9.0 ms, v1 about 17.6 ms → 4.4 ms.
- **Tests** — `tests/test_parse_fast.py`: a fuzz equivalence test (5,000 generated lines + a fixed exotic list — NBSP, vertical tab, control characters, stray/bad quotes, empty values, wrong `type` position, `a=b=c`) asserting `parse_line` matches the strict reader on result **or** exception type; a machine-independent speed guard (the fast path is never slower than the pre-change strict-first parse on the same corpus); and an end-to-end `scan_records` check on a mixed corpus.

### Two write-path gaps closed

- **An empty tag can no longer produce `tag=`.** `_render_record_value` normalises a tag (`Big Bazaar` → `Big_Bazaar`), and a whitespace-only or empty tag normalised to the empty string, so the builder emitted a bare `tag=` that the strict v2 reader rejects (the line then only read through the v1 fallback). An empty normalised tag now raises `PTOSError`, the same as any other empty value — omit the tag instead.
- **A line break inside a field value is collapsed to one space.** Only the note flattened its line breaks; a value like `{"title": "a\nb"}` produced a two-line "record" that `append_record` then refused. Every value now collapses `\r\n`/`\r`/`\n` runs to a single space before quoting, so a built line is always one physical line. `FORMAT.md` says so.
- **Tests** — `tests/test_parse.py::TestBuildRecordLine` (empty/whitespace tags refused; `\n`, `\r\n`, `\r`, `\n\n` collapse to one space and round-trip; `append_record` accepts the built line).

### Conflict resolution is line-scoped and duplicate-safe

- **The diff is a multiset, not a set.** `diff_records_conflict` (and `diff_todos_conflict`) now compares the two files with `Counter`, keeping duplicates and file order, so two identical records on one day are two conflict lines, not one — and adding them can't silently drop one. Previously a set difference collapsed identical lines, and the helpers that removed a "handled" line removed **every** copy of it.
- **Add is the default and never replaces.** `import_all_conflict` / `import_conflict_lines` append conflict-only lines verbatim (a line identical to one already present is appended again); "take all" therefore can no longer overwrite an original. `remove_conflict_lines` is count-aware, so handling one of two identical conflict lines leaves the other in place.
- **Replace is explicit and line-scoped.** New `replace_conflict_line()` rewrites exactly one chosen original line (targeting the first occurrence by index) and `skip_conflict_line()` drops a conflict line without importing it. A conflict line that shares an `id=` with an original is an **edit candidate with no default** — the CLI offers Add / Replace / Skip (`_resolve_record_conflict`, `_resolve_todo_conflict`), the web page shows the original alongside it, and `POST /api/conflict/resolve` gains `replace_record` + `skip_record`. Two lines that merely share a date+type are only a hint, never auto-paired.
- **A conflict file is deleted only when nothing actionable remains** — every conflict-only line is now one actionable item (`conflict_actionable_count` counts them all), so resolving a single line keeps the file and the rest of its lines.
- **Tests** — new `tests/test_conflict_multiset.py` (duplicate survival, file order, Add/Rename/Skip semantics, count-aware removal, deletion only when empty, todo multiset, and a randomized multiset-union property test); the stale set-based expectations in `tests/test_sync_conflicts.py` were rewritten.

### Last-change indicator, and the Syncthing guide moves to its own card

- **The two-device setup guide no longer renders inside the Dashboard card.** In `settings.html` the `<details id="sync-setup-guide">` block sat between the Dashboard field group and the Dashboard card's closing tag, so it appeared under Dashboard. It now lives in the Syncthing card, *after* `#syncthing-status-body` (so `refreshSyncthing()`'s innerHTML rebuild can't wipe it); that rebuild also re-evaluates the guide's `open`/visibility from the fresh device count.
- **A persistent "last change" indicator shows in the shell.** New `ptos.latest_data_mtime()` returns the newest mtime across `records/`, `todo/`, `journal/`, `notes/` and the config files (skipping `.bak`/`.tmp`), cached for a few seconds and reset by every write/external-change path so it stays fresh. `ptos_service.get_last_change()` turns it into a short label ("just now", "N min ago", "N hr ago", else the configured absolute date) plus an exact tooltip. The web context processor injects it; `base.html` renders it in the mobile topbar and at the top of the desktop sidebar (under the brand, not the footer — the sidebar scrolls, so the footer was easy to miss). Because Syncthing preserves the sender's mtime, it also reflects a change made on another device without any Syncthing API call.
- **Tests** — `tests/test_last_change.py` (newest-mtime selection, `.bak`/`.tmp` skipping, cache reset, `None` on an empty folder, relative/absolute labels); `tests/test_syncthing_status.py` pins the guide inside `#sec-syncthing` and the `.last-change` marker.

### The last-change label ticks live, plus small mobile-UI fixes

- **The "last change" label no longer freezes at its render value.** It was computed once, server-side, per request (`ptos_service._relative_time`), so an open page (or a bfcache restore) showed a stale "N min ago"/"N hr ago" until a full reload. Each `.last-change` element now carries `data-epoch` + `data-prefix`; a new `web_static/js/last_change.js` recomputes the relative label from the absolute epoch every 30s and on `visibilitychange`/`pageshow`, while leaving the server's absolute date in place once the change is over a day old. The server-rendered text stays as the no-JS/first-paint value. No engine change.
- **The hour band now shows minutes.** `_relative_time` printed a flat "N hr ago" for the entire 1:00–1:59 window, so the label looked frozen even though it was recomputing. The hour band is now "N hr M min ago" (dropping the minute when it is 0), mirrored in `last_change.js`, so the label visibly advances each minute.
- **The mobile topbar no longer carries a search box.** The `/search` form was removed from the mobile-only topbar (brand + last-change stat remain); Search is still one tap away in the More menu and via the `F` shortcut, and the desktop sidebar search is untouched.
- **Queries page: a query/metric click scrolls to the results on mobile.** `queries.html` gains `_scrollToResults()`, called from `_selectChip` and `_selectThreshold`, which brings `#result-area` into view when the viewport is ≤767px so the table is reached without manual scrolling.
- **Tests** — `tests/test_last_change.py` gains `TestLastChangeMarkup` (data-epoch/data-prefix, the `av()` include, the ticker's 30s/visibility/pageshow hooks, no Jinja, hour+minute phrasing) and `TestQueriesScrollsToResults`, plus an hour-band label case; `tests/test_web_perf.py`'s external-script list/order includes `last_change.js`.

### The Syncthing setup guide is always available

- **The two-device setup guide no longer disappears when Syncthing isn't detected.** In `settings.html` the `<details id="sync-setup-guide">` block was gated behind `syncthing_status.ok and syncthing_status.folder` (and `refreshSyncthing()` set its `display` to `none` in the same case), so on a device that runs PTOS but not Syncthing — e.g. the phone's own instance — the help was never rendered. The guide now always renders, folded by default, and opens automatically only when Syncthing is detected with nothing connected yet.
- **The steps are self-contained.** The wording no longer assumes Syncthing is already running on this device; it walks through installing and starting it on each device, and falls back to a generic Folder ID (`ptos-data`) when no folder is configured.
- **Tests** — `tests/test_syncthing_status.py::TestWeb` asserts the guide is present and folded on the no-config and unmatched-folder pages, and that `refreshSyncthing()` no longer toggles `guide.style.display`.

---

## 2026-10-08

### Schema option values keep their spaces

- **An `options` field is free text too.** `is_token_field` now returns true only for `type`/`tag`/`id`/`links`, so a schema field value is stored verbatim by quoting whenever it contains a space — even when the schema defines an `options` dropdown. A schema option `money received` is written `source="money received"` instead of `source=money_received`.
- **`--migrate-format` decodes the schema and the config alongside the records.** The migrator now also rewrites underscores to spaces in the schema's option values (`[shared.*]`, `[global_fields.*]`, each `[type.*.fields.*]`, and the **keys** of `[type.*.tags.*.options]` — tag value-lists stay underscored) and in the references inside `queries.toml`/`presets.toml`/`config.toml` (an exact value, or a whole-token reference inside a `where`/`filters` expression, quoted when it follows an operator). The summary reports `schema_changed` and `config_changed`.
- **Tags are unchanged.** `tag=water_metro` stays underscored; the decode is intentionally lossy for a literal underscore in a non-tag value.
- **Starters realigned** — `starter_schema.toml` (`mutual fund`, `audio book`, `no response`, and the quoted `"mutual fund"` tag-group key), `starter_demo.toml`, `starter_presets.toml` and `starter_queries.toml` carry the spaced forms.
- **Docs** — `FORMAT.md` (token vs free-text), `README.md`, and the record-format invariants in `AGENTS.md` describe the new rule; `tests/test_migrate_format.py` pins record, schema and config decoding plus the dry-run guarantee.
- **The option editors store the raw value.** Adding an option in the Schema Builder (per-type, parent-dependent, shared and **global**), the Record Types page, or the record-form "new option" prompt no longer lowercases and underscores it — the value is trimmed and stored exactly as typed, e.g. `Big Bazaar`. Tag words are still normalised (`tag` values stay single tokens). `add_field_option`/`add_global_field_option` keep the raw value server-side. Option values containing spaces/quotes are safely encoded in the editor's element ids and inline handlers; this also repairs the parent-dependent chip **remove** button (it had been passing the chip index where the parent value was expected).

### Sync Conflicts page no longer 500s on an edit conflict

- **Removed Django-only template syntax.** `web_templates/conflicts.html` used `{{ loop.parent.loop.index }}` to pass a card index into `resolveEditConflict`, but Jinja2's `loop` has no `.parent`, so the page raised `UndefinedError` and returned 500 as soon as a **records** conflict contained an edit conflict (same date+type, different content). The argument was dead — the handler derives the paths from the button's `data-` attributes — so it and the unused `conflictIdx` parameter were dropped.
- **Test** — `tests/test_sync_conflicts.py::TestConflictsPageRenders` renders `/conflicts` for a records edit conflict and a todo edit conflict and asserts 200 (and that `loop.parent` is gone).

### Conflict resolution is line-scoped (no silent data loss)

- **A conflict file is only removed once every item is decided.** Resolving one edit conflict — or importing a subset of the conflict-only lines — used to delete the whole conflict file, silently discarding any conflict-only records and other edit conflicts that were never imported. The web handler and the CLI now drop only the handled line from the conflict file and delete it only when nothing actionable remains (`only_in_conflict` + `edit_conflicts` for todos, `lines_only_in_conflict` + `edit_conflicts` for records). New engine helpers (`ptos.import_conflict_lines`, `ptos.import_all_conflict`, `ptos.resolve_edit_conflict`, `ptos.resolve_todo_edit_conflict`, `ptos.finalize_conflict_file`, `ptos.remove_conflict_lines`) back both callers.
- **"Keep conflict" replaces, it no longer duplicates.** Adopting the conflict version of an edit conflict now rewrites the original's matching line instead of appending a second copy; "Import all" likewise adopts edit conflicts by replacement while still appending the genuinely unique lines.
- **The page updates in place.** `POST /api/conflict/resolve` now returns `resolved`, and `conflicts.html` removes just the handled row (and the now-empty unique section) while keeping the card until the file is fully resolved; whole-file actions still fade the card out. The card carries `data-filetype` so the shared `import_records` action knows whether it is merging records or todos.
- **CLI** — `_resolve_record_conflict` replaces (not appends) on "keep conflict"/"edit", and `_handle_resolve_conflicts` keeps a conflict file whenever anything was skipped. Incidentally fixes "All remaining" appending one blank-line-joined blob.
- **Tests** — `tests/test_sync_conflicts.py` gains `TestLineScopedResolution` (engine) and `TestConflictApiLineScoped` (web endpoint), plus a CLI replacement test.

### Entity lookup finds values that contain spaces

- **`/entity?field=name&value=cerena binu` returned zero records.** `get_entity_data` built the filter as `f"{field}={value}"`, and `_tok_where` splits on whitespace — so `name=cerena binu` became `name=cerena` (which doesn't match the stored value) plus a bare `binu` token that `_eval_cond` silently skips as unparseable. Every record was compared against `cerena` and none matched, so a spaced value always looked like a missing entity. The filter is now built with the new engine helper `ptos.quote_filter_value(value)`, which wraps a value containing whitespace or parens in quotes (`"` — or `'` when the value already holds a `"`). The parser already honoured quotes, so no tokenizer change was needed, and a value that needs no quoting is passed through untouched, keeping existing filter strings and the `frwl:`/`recs:` cache keys byte-identical.
- **URL encoding followed the same hole.** `/api/entity/run` built its redirect with an f-string (a value containing `&` or `#` truncated the params) and the type badges, RecordTable `returnTo` and `exportName` in `entity.html` interpolated `field`/`value` raw. They now use `url_for` and `| urlencode`.
- **CLI** — `--entity "name=cerena binu"` is fixed by the same service change, and `run_entity` strips a matching pair of surrounding quotes so `--entity 'name="cerena binu"'` works too.
- **Tests** — `tests/test_entity.py` gains `TestQuoteFilterValue` (helper units + a round-trip through `apply_where`), spaced-value lookups at the service, web and CLI levels, an exact-match guard (`name=cerena` still only matches `cerena`), the encoded API redirect, and a markup pin for the encoded badge links.

### Thresholds and dashboard cards link through to their query

- **Clicking a threshold runs its metric.** Every row on `/thresholds` and the home threshold widget is now a link that opens `/queries?run=<metric>&kind=<q|m>` — the same interaction the dashboard stat cards have — with `&time=` set to the window the number was computed over (the page time-picker override if one is active, otherwise the threshold's own `time`). `get_threshold_status()` now reports `metric`, `metric_kind` (`m` for a `metrics.*` entry, else `q`) and the effective `time`; `ptos_web._threshold_query_url()` builds the link and normalizes long time keywords to picker codes (`this-month`→`tm`, `2026-10`→`time=month&custom_time=2026-10`). Error rows (unresolvable metric) render as plain, unlinked bars.
- **Metric dashboard cards actually run now.** Home stat cards built `/queries?run=<name>` from the display name and without a kind, so a metric card (e.g. `total_income` → `total income`) silently no-op'd on the Queries page. `get_dashboard()` now attaches `raw_name` to metric items (the query branch already did) and the URL is suffixed `&kind=m` for metrics.
- **Tests** — `tests/test_thresholds.py` (new status keys, query-vs-metric kind, caller-time override, error-row `metric` key), `tests/test_configure_links.py::TestThresholdRunLinks` (both pages, long-keyword normalization, literal month, error row unlinked), `tests/test_dashboards.py::TestDashboardCardLinks` (metric `raw_name` + `&kind=m` on the home card).

---

## 2026-10-07

### Record format v2: quoted values, `type` second, `note=`

- **A record line is now `YYYY-MM-DD type=<token> key=value … tag=<token> … note="…"`.** `type` is the second token on every line, a free-text value is quoted when it contains a space, `"` or `\`, and the free-text tail is the reserved `note=` field instead of a `|` separator. This removes the v1 trap where `merchant=Big Bazaar` was silently read as `merchant=Big` and the `Bazaar` dropped: a space now means "quote me", and an unquoted value with a space is rejected by the parser rather than truncated.
- **`note` is reserved.** It can no longer be a schema field name; `RESERVED_FIELD_NAMES`/`reserved_field_error` enforce it across `add_type`, `add_type_field`, `replace_type_fields`, the Schema Builder and `validate_schema_structure`.
- **Only token fields are normalised.** `is_token_field` distinguishes a single-token field (an `options` dropdown, `tag`, `type`/`id`/`links`) from free text. Keys, `type`, `tag` and option values still collapse spaces to `_`; free-text values keep their spaces (quoted). Values render **exactly as stored** — the record table, board/entity cards, group/pivot rows, filter chips, Add/Edit option and tag labels and CLI table cells no longer convert `_` to a space; `ptos._disp`/`ptos_service._disp`/the `|disp` filter now serve **identifiers only** (field-name column headers, metric/query/dashboard names, cycle names).
- **Filter chips quote spaced values.** `web_static/js/filter_builder.js` emits `name="a b"` (a value containing whitespace, `"` or `\` is wrapped in double quotes) so the engine's `apply_where` matches it, and shows the raw stored value on the chip.
- **Dual-read, v2-write.** `parse_line` strict-parses v2 first, then falls back to the v1 grammar, so existing `.log` files keep working with no migration required to read. Writers only emit v2.
- **`ptos --migrate-format`** rewrites files in place (idempotent — a canonical line is left byte-identical; blank lines and `#` comments preserved; atomic per file), honouring the global `--dry-run`. It also **decodes v1 free-text underscores back to spaces**: a schema field with no `options` gets `_`→space and is re-quoted (`merchant=Big_Bazaar` → `merchant="Big Bazaar"`), while token values (`type`/`tag`/`id`/`links`, option fields) and unknown fields are left untouched. The decode is lossy for a literal underscore in free text (e.g. an email), by design. `ptos --lint` now flags any line that only reads via the v1 fallback as a legacy line to migrate.
- **Docs and starters updated.** `FORMAT.md` is rewritten for v2 (`note="…"`, quoting/escaping, the reserved key, the migrator), the AGENTS record-format invariants match, and `starters/starter_demo.toml` is migrated to canonical v2. `tests/test_migrate_format.py` is new; `tests/test_record_format.py` asserts the starter demo strict-parses and re-emits byte-identical.

## 2026-10-06

### Underscores display as spaces in forms, tables and filter chips

- **Stored `_` tokens now render with spaces in the places a user reads them.** The format keeps `Big_Bazaar` (and every other value) with underscores on disk — that is deliberate, so a single field/value is grep-able and never split by whitespace — but a new `ptos._disp` helper (exposed to templates as the `disp` Jinja filter) turns `_` back into a space for display. Applied to the Add/Edit forms (option labels, free-text string inputs, tag chips, autocomplete suggestions), record tables, and the shared Browse/Query Builder filter chips.
- **Display-only — the raw token is never touched.** `<option value>`, checkbox `value`, hidden inputs, `data-*` attributes, JS chip state (`c.value`) and the `where` expression all keep the underscore form, and a value typed with spaces into a free-text field is still stored normalized to `_` by `normalize_field_value`. Round-trips are unchanged.
- **Free-text string inputs display spacing without breaking comparisons.** A string field with a stored `Corner_Market` renders as `Corner Market` in the input; posting it back re-normalizes to `Corner_Market`.
- **`id` and `links` show their exact stored form**, matching the rule that link targets are strict `type:id` values rather than display names.
- **The Record Types and Schema Builder option editors stay raw** — they edit the schema where the exact token is the point — and the new-option flows normalize freshly typed input to lowercase `_` before saving.
- **Docs** — `FORMAT.md` now describes the display behaviour and its boundary.
- **Tests** — `tests/test_disp.py` pins the `disp` filter, option labels spaced with raw `value=`, spaced free-text inputs, raw `id`/`links`, rounded-trip storage, and a static scan that `filter_builder.js` only display-converts and keeps its raw chip values.

### The record writer cleans and validates every line it stores

- **A newline in a note used to corrupt the log.** `build_record_line` appended the note verbatim and `append_record` wrote it without a check, so a note containing a line break produced a second physical line that no longer parsed — and the extra line was invisible to queries but present in the file. The note is now flattened to one line by a new `clean_note()` (inner spaces, `|`, `=` and punctuation are kept — only line breaks become a space), and `append_record` refuses outright any line containing `\n` or `\r`.
- **`build_record_line` now validates the date and every key, and raises `PTOSError` instead of writing a line that cannot be read back.** The date must be strict `YYYY-MM-DD` (a bare `20260313`, which `fromisoformat` accepts on 3.11+, is rejected), and a key may not be empty or contain whitespace, `=`, or `|`. Previously a bad date or a spaced key was written and then silently vanished on the next read.
- **`append_record` is the last line of defence.** A line that `safe_parse_line` cannot read back is rejected with `PTOSError` and the file is left untouched, so no caller can smuggle an unparseable row into the data.
- **The write paths now clean values before validating, not only before storing.** `validate_record` compares against normalized schema options, so a value such as `Big Bazaar` must be normalized first or validation and storage disagree. The web add/edit/convert forms, the interactive CLI prompts, the `--set` argument parser (`+=`/`-=` now compare against the cleaned value, so `tag+=big shop` no longer duplicates `big_shop` and `tag-=big shop` no longer silently no-ops), and the habit toggle (`ptos_service`) all now route values through `normalize_field_value` / `build_record_line` instead of ad-hoc `.replace(" ", "_")` concatenation.
- **Tests** — `tests/test_value_normalisation.py` covers `clean_note`, the new validation, the `append_record` refusals (file byte-unchanged), the `+=`/`-=` normalization, and a static scan asserting no non-engine module hand-builds a record line. `tests/test_record_format.py` and `tests/test_parse.py` are updated to the new note contract (inner text preserved, surrounding whitespace trimmed, line breaks collapsed).
- **Docs** — `FORMAT.md` (note rule + the writer's new refusals) and the record-format invariants in `AGENTS.md` describe the cleaner, the validation, and the `append_record` guard.

### A fresh `--init` keeps every comment in the starter config

- **The 46 explanatory comment lines in `starters/starter_config.toml` now survive installation.** They were being written into `config/config.toml` and then immediately stripped, because the session-secret write re-dumped the whole file through `tomli_w` — which does not preserve comments. A new user lost all the guidance in the very file the docs tell them to edit by hand. With the session-secret write gone (the next entry), `--init` no longer touches an existing `config.toml` at all and is byte-idempotent on a second run.
- **Tests** — `tests/test_init.py::TestInitKeepsConfigComments` compares the comment lines of a freshly-inited config against the starter's as sets (so a lost *or unexpectedly added* comment fails too), pins the comment count, and asserts a second `--init` leaves the file byte-for-byte unchanged.
- **The remaining comment-stripping is documented, not hidden.** Settings save, password changes and the structured config writers still go through `tomli_w`, which drops comments — that is a deliberate, out-of-scope-for-now limitation, so `test_settings_style_rewrite_is_the_documented_limitation` pins the current behaviour and the README now tells users how to keep their comments (hand-edit `config/config.toml`). If a comment-preserving writer is ever adopted, that test is the one to change.

### The session secret is no longer written into the synced config

- **`config.toml` stops carrying `[server] secret_key`.** `ensure_session_secret()` used to generate the Flask session key and persist it into `config.toml` — a file that Syncthing copies to every device and that lands inside every backup zip. A persisted key therefore ended up **shared across installs**, contradicting its "per-install" intent, and two devices starting before their first sync would each generate their own and then race to a conflict on the file. PTOS keeps no session state today, so the key protected nothing.
- **`app.secret_key` is now resolved in memory at startup** by a new `ptos.session_secret()`: `PTOS_SECRET_KEY` env var if set (pins a stable value for tooling), otherwise a fresh `generate_secret_key(32)`. Two process starts produce two different keys, which is exactly what "per-install" meant — it just never needed to be on disk.
- **An old `secret_key` in an existing config is ignored, not honoured.** Nothing reads it back, so no reader remains to be re-added, and a config that still holds a stale key neither errors on startup nor gets silently rewritten.
- **`--init` no longer writes a secret, and therefore no longer rewrites `config.toml` at all.** This was why a fresh install lost all 46 comment lines from the starter config: `ensure_session_secret` dumped the whole file through `tomli_w`, which drops comments. Init is now byte-idempotent on an existing config.
- **The danger was the sync, not just the bloat.** Anyone who ever received your `config.toml` now holds a key that could forge session cookies for your install; keeping it out of the file stops that recurring on every future backup and every device you add.
- **Tests** — `tests/test_init.py::TestSessionSecret` re-covers the new behaviour: entropy and per-start uniqueness, the `PTOS_SECRET_KEY` override (including that an empty string falls back to a random key), a stale config key being ignored without being repaired, init writing no secret with or without starters, init byte-identically preserving a config that already holds one, and the web app's live secret never coming from config. The old persistence assertions are gone, since persistence is now the bug.

### A missing page is a 404 again, not a 500

- **`@app.errorhandler(Exception)` was also matching every `HTTPException`.** Flask routes that broad handler through for 404s, 405s, oversized uploads and missing static files alike, so an ordinary "no such page" was reported as HTTP 500 and — worse — logged a full `exc_info` traceback in `ptos_web`. Real faults became impossible to spot in a log full of 404 noise, and a client (or a crawler) checking the status got a misleading 500. `handle_unexpected_error` now starts with `if isinstance(e, HTTPException): return e`, handing the exception back so Flask renders its normal status and only genuine exceptions reach the 500 path.
- **Nothing about the fault path weakened.** `PTOSError` keeps its own more specific handler (which Flask prefers), a real unhandled exception still returns 500 and is still logged with a traceback, and the JSON-vs-HTML split for genuine errors is unchanged.
- **Tests** — `tests/test_web_security.py::TestHttpExceptionsKeepTheirStatus` pins a 404 for unknown pages, unknown `/api/` endpoints and missing static files, a 405 for the wrong method, that an `HTTPException` is returned untouched and is not logged at ERROR, and that a genuine `RuntimeError` is still a 500.
- **`werkzeug` is now a declared dependency** of the CI job, since `HTTPException` is imported from `werkzeug.exceptions` (`flask` does not re-export it) rather than reached indirectly through Flask.

### With auth on, the password is hashed once per credential, not once per request

- **Every page and API call was paying the full PBKDF2 cost.** HTTP Basic auth re-sends the password on every request, and `_check_auth` ran `verify_password` each time — 200k iterations, measured at ~120 ms per request on a desktop and several times that on a phone. Turning auth on made the whole app slow, the phone most of all.
- **Verified credentials are now cached in memory.** `ptos_web` keeps an `OrderedDict` of at most 32 entries guarded by a lock, and a request whose credentials were already verified against the same stored value skips the KDF entirely. An unauthenticated request is a single page load fast again; the model is unchanged, only the repeated work is gone.
- **The cache can hold no password, and cannot hold a failure.** Each key is an HMAC-SHA256 digest of `username\0password` under a per-process key from `os.urandom` — never written down, never the password itself — and the value is the stored hash string that verified it, never the submitted password. A wrong password is never stored, so every bad attempt still pays the full KDF and still gets a 401.
- **A changed password takes effect immediately.** Because the stored value is part of the match, replacing the password makes every cached entry stop matching on its own; the Settings save also clears the cache eagerly. The legacy plaintext→hash upgrade is unaffected and still happens exactly once: only the post-upgrade hash is cached, so a still-plaintext value can never be remembered as verified.
- **Tests** — `tests/test_web_auth.py::TestAuthCache` counts that a second authenticated request does not call `verify_password`, that a wrong password re-runs the KDF every time and is never cached, that `set_auth` and the Settings save both invalidate, that the cache never exceeds its cap and contains no plaintext, that a wrong username returns before any digest or KDF work, that concurrent requests neither raise nor corrupt the cache, and that the plaintext upgrade runs exactly once.

## 2026-10-05

### Keys obey the same single-token rule as values

- **`build_record_line` now normalises every value it writes** via a new `normalize_field_value()`. A value containing a space was being written to disk exactly as typed and then silently truncated on the very next read: `merchant=Big Bazaar` comes back as `merchant=Big` plus a discarded `Bazaar`, with no error and no warning. Collapsing whitespace runs to `_` and turning `|` into `/` means a value written with a space is stored readable instead. The function is idempotent, so the rebuild paths (`edit_record`, `advance_record`, `convert_record`) that pass parsed kv back through the writer do not rewrite files that are already conforming.
- **`normalize_field_value` never touches the note.** Free text lives after the `|` and may contain anything; only the field part is constrained. A record about a `Big Bazaar | shop` lunch still round-trips verbatim.
- **Keys are now checked wherever a name is minted**, because the key half of `key=value` obeys the same rule as the value half — `unit price=50` parses as `unit=price` with `50` dropped, a name you can write but never read back. A single `is_valid_name()` / `invalid_name_error()` pair replaces the three private regexes that had drifted apart, and `validate_schema_structure()` now checks type, field, global-field and shared names so `ptos --check-schema` flags a hand-edited schema that a record could never match.
- **The Schema Builder validates the field names it posts.** It checked type names but wrote field names through verbatim, so a field named `unit price` could be saved into `schema.toml` and would then match nothing, ever. Both `/schema-builder/save` and `/schema-builder/preview-lint` now reject a bad name and list every offender.
- **`save_queries_full` extended to habits, projects and due views.** Queries, metrics, dashboards, aliases, boards, calendars and thresholds already validated their names; those three sections did not, so `["habit.my habit"]` could be written and then be unreachable through the URL or CLI that selects it.
- **`save_as_preset` validates its name** — the web form already checked, but `ptos --add-preset "My Preset"` wrote the name through verbatim. It now exits with the offending name in the message, matching `--add-type`.
- **Two ends of the UI differ on purpose.** The beginner-facing pages (Record Types, Query Builder) *coerce* `my name` → `my_name` as you type, because the name is being typed fresh and nothing references it yet. The Schema Builder and the CLI *reject*, because those paths edit or script a schema where a surprise rename is harder to spot.
- **Starter demo data corrected** — 8 pomodoro `task=` values, 8 jobsearch `position=` values, and the `how_i_log` teaching note all modelled the exact truncation the spec warns against. `tests/test_record_format.py` checks every seeded line for dropped words, spaces inside values, interior `|` and leading key names, so it cannot regress.
- **`tests/test_record_format.py`** pins the writer, the validator, the name rules, and the starter data. The validator tests also cover the inverse case that motivated the change: a schema option *hand-edited* to `Big Bazaar` now still validates a stored `Big_Bazaar`, so an existing spaced option does not start failing after the writer normalizes.

### PTOS is MIT licensed

- **`LICENSE` added** — the full MIT text, `Copyright (c) 2026 godwinburby`. PTOS is a tool people are invited to self-host, fork, and change, and shipping the licence terms is part of inviting them: without a `LICENSE` file the default is "all rights reserved", which reads as *don't* rather than *please do*.
- **`tests/test_license.py` guards it.** A licence that gets truncated is a legal problem, not a build failure, so the test asserts the file exists, starts with the MIT header, notices the holder, and keeps all four operative clauses — grant, attribution, no warranty, no liability. Two cases target the failure mode where a copy-paste slip makes a permissive licence restrictive without obviously doing so: `without restriction` and `distribute, sublicense, and/or sell` must both survive.
- **README** gains a License section stating the grant plainly — use, modify, redistribute, including commercially — and what the only requirement is.

### The record format has a written specification

- **`FORMAT.md` added and linked from the README's _Anatomy of a record_.** It is the complete specification of a record line — grammar, keys, values and schema types, the note, a table of everything that does *not* work, and `grep`/`awk` recipes plus a reference parser and writer in plain Python. The point is that a PTOS user is never dependent on PTOS to read their own data: everything needed to parse `records/*.log` is on one page, and it was already written and simply unlinked.
- **The one hard rule is now stated as a rule, not an observation.** _Values carry no spaces_ replaces the old _Spaces in values_, which described what PTOS happened to do and so quietly invited `merchant=Big Bazaar`. That line is read as `merchant=Big` plus a stray `Bazaar` that is **silently discarded** — no error, no warning, and the value on screen just reads "Big". The section now leads with the rule, shows both spellings side by side, spells out the truncation, and notes that a `|` in a value is worse, because it starts the note and throws away the rest of the field part.
- **`|` joins whitespace as a forbidden character in a value**, in both the grammar and the failure table, with quotes called out as a way of making the same mistake twice.
- **Writing from your own script** now marks value normalisation as the step that is not optional, and says plainly that PTOS applies it to every value it writes — so a writer that skips it is the only kind that can break.

### The test suite now runs on every push, on both platforms

- **New `.github/workflows/tests.yml`** — the `tests` job runs `python -m pytest tests/ -q`, the exact command the local pre-commit hook runs, across a `ubuntu-latest`/`windows-latest` × Python 3.11/3.13 matrix. Linux and Windows both ship a launcher script and the suite asserts on both, so a Windows-only regression can no longer reach `main` unseen. `fail-fast: false` keeps one broken cell from hiding the other three; permissions are `contents: read`.
- **`tests/test_ci_workflow.py` keeps the workflow honest.** It reads the hook to assert the two commands match, that both platforms and Python 3.11+ are covered, that action refs are version-pinned, that no linter step creeps in unannounced, and that `BACKUP_DIR` resolves outside the repo.
- **The dependency list is derived, not hand-kept.** Two tests scan every non-stdlib import in the suite, map import names to distributions (`tomli_w` → `tomli-w`, `yaml` → `pyyaml`), and assert the workflow installs all four **and nothing extra**. Adding a library without adding it to CI now fails here, with a readable message, instead of as an `ImportError` halfway through a job.
- **README** gains a CI badge and a corrected test section (the old "~7s" claim was off by nearly 20×; the suite is ~2 minutes).
- Full suite: `2276 passed`.

### Test the security posture that was already correct

- **PTOS reads Syncthing's API key and never leaks it.** `tests/test_syncthing_status.py` gains `TestApiKeyHandling`, which pins that the key travels only as an `X-API-Key` header on every REST call (never in a URL, where Syncthing's request log would keep it), that it appears nowhere in the status dict the CLI and Settings page render, not in the unreachable-daemon error, and not on stdout. A seventh case confirms config.xml is the only source, so rotating the key in Syncthing takes effect without touching PTOS.
- **DEBUG is pinned off, and now has a test.** `app.config["DEBUG"] = False` was a single unguarded line. `tests/test_web_security.py` asserts it stays off, that it is still the *only* `DEBUG` reference in `ptos_web.py`, that no `app.run(...)` in `ptos_web.py`/`desktop_app.py` passes `debug=` or re-enables the reloader, and that no template can read `config.DEBUG`.
- **The exposed-without-auth warning became testable.** Binding beyond loopback with `[auth]` disabled is the one genuinely dangerous misconfiguration, but the check sat inline in `__main__` where no test could reach it. It is now `_warn_if_exposed(host, auth_cfg)` — same output, same conditions — with four cases covering a public bind, an absent `[auth]` section, and silence on loopback or with auth enabled.
- **Loopback defaults asserted.** The starter binds `127.0.0.1`, and `desktop_app.py` never binds `0.0.0.0`.
- Full suite: `2264 passed`.

### The web password is stored as a hash, never in the page

- **`--set-auth` no longer writes your password in cleartext.** `config.toml` kept `[auth] password` verbatim — readable by anything that can reach the file, including the Syncthing sync and every backup ZIP. Passwords are now salted PBKDF2-SHA256 hashes (`pbkdf2_sha256$<iterations>$<salt>$<hash>`, 200 000 iterations). The iteration count lives inside the stored string, so raising the cost later is just a re-save and existing hashes keep verifying.
- **Existing installs upgrade themselves.** `verify_password` still accepts a legacy plaintext value, so an old config keeps working, and the first *successful* login rewrites it as a hash (`upgrade_auth_password`). A failed login never triggers it, and a persistence failure is swallowed rather than locking anyone out of their own data.
- **Login checks the username first.** `_check_auth` compares the username with `hmac.compare_digest` before running the KDF, so an unauthenticated flood costs one cheap comparison instead of a 200k-iteration hash per request. Password comparison is constant-time in both the hashed and legacy paths.
- **Settings no longer round-trips the password through HTML.** The page used to render `value="{{ auth_password }}"` — with hashing that would have put the hash in the page source and in every screenshot of it. The field is now blank with a "Leave blank to keep current" placeholder and a note; a blank field on save keeps the existing password, and a non-blank one is hashed.
- **Tests** — `tests/test_config.py` gains `TestPasswordHashing` (round-trip, salting, format, hashes made with a different iteration count, legacy plaintext acceptance, garbage rejection, and both upgrade paths) and `TestSetAuth` now asserts the plaintext never reaches the file. A new `tests/test_web_auth.py` (11 tests) covers 401 for a wrong username or password, static files staying unauthenticated, the plaintext → hash upgrade firing only on a correct password, `/settings` never rendering the password or `pbkdf2`, blank-keeps-current, new-password hashing, and both rejection cases. Full suite: `2247 passed`.

### Every install gets its own session secret

- **The hardcoded signing key is gone.** `ptos_web.py` set `app.secret_key = "ptos-local-only"`, a constant published in the source — anyone who had read PTOS could forge a signed session cookie. Each install now generates its own 48-hex-character key and stores it under `[server] secret_key` in `config.toml`, created by `ptos --init` and by the web app's first start, and repaired if it goes missing or blank.
- **The starter deliberately ships no secret.** `starters/starter_config.toml` documents the key as a commented-out `# secret_key = "<generated>"`, because a value in the starter file would be copied to every install and become shared the moment anyone pasted it.
- **A read-only config directory cannot stop the server.** If the key cannot be persisted, PTOS falls back to an ephemeral in-memory key and warns on stderr that sessions will reset on restart — harmless today, since PTOS keeps no session state.
- **Settings saves never drop it.** `settings_save` mutates the loaded config in place rather than rebuilding it, so the key survives a save. No template ever renders it.
- **Tests** — `tests/test_init.py` gains `TestSessionSecret` (generation, stability across calls, blank-value repair, per-install uniqueness, preservation of neighbouring `[server]` keys, the unwritable-config fallback, the starter shipping no secret, and the web app never using the old literal) plus three `--init` cases asserting the key is written, stable across re-init, and present even when the starter directory is missing. Full suite: `2226 passed`.

### base.html ends up with no inline CSS or bulk JS

- **~4 KB of widget CSS joins the static assets.** The date-picker overlay and bracket-autocomplete dropdown were the last two `<style>` blocks in `base.html`'s body; they are now `web_static/css/base-widgets.css`. `base.html` therefore has no inline `<style>` at all and no large inline `<script>` — only three sub-1 KB inline blocks remain (the `window.PTOS` shim, the one-line `floatingAddAction()`, and the retired-service-worker unregister stub). Home's HTML is down to ~84 KB from ~155 KB before this work started.
- **Cascade order is preserved exactly** — the sheet is `<link>`ed last, after `components.css` and `base.css`, which is the position its rules had relative to them. Page-level inline `<style>` blocks in child templates still come later in the document than any head `<link>`, so they still win ties, exactly as before. The kb-help overlay's `<style>` deliberately stays inside the `HELP_HTML` template string in `nav_chords.js`: it is injected via `innerHTML` at runtime, not a stylesheet.
- **Tests** — `TestBaseTemplateUsesExternalStylesheet` gains four cases pinning that `base-widgets.css` is linked third of three, that it carries the extracted selectors with balanced braces and no Jinja, and that `base.html` has no inline `<style>` left. `/`, `/todo`, `/browse`, `/notes`, `/journal`, `/add` and `/types` all render 200 with all three sheets resolving and caching immutably. Full suite: `2215 passed`.

### base.html's shared JS becomes cached static files

- **~43 KB of JavaScript no longer ships inside every page.** The seven shared inline `<script>` blocks in `base.html` (sidebar search autocomplete, sidebar collapse, date picker, keyboard shortcuts + nav chords, SSE listener, bracket autocomplete, Pomodoro pill) are now `web_static/js/sidebar_search.js`, `sidebar_collapse.js`, `date_picker.js`, `nav_chords.js`, `sse.js`, `bracket_links.js` and `pomodoro.js`, each loaded via `av()` at exactly the position its inline block occupied. The Home page's HTML drops from ~130 KB to ~88 KB, and the scripts are cached (`immutable`) across navigations instead of re-parsed per page.
- **Execution order is deliberately unchanged** — the tags are plain `<script src>` with no `defer`/`async`, so they still block and run in document order, which the inline blocks depended on. `sidebar_collapse.js` queries `.sidebar-nav-group` as soon as it runs, so it still loads after the sidebar markup; it must not be merged into another file or hoisted into `<head>`. The `frozen`/`desktop_mode` guard around `stopServer` and around the whole `sse.js` tag stayed in Jinja rather than becoming a JS `if`.
- **No Jinja inside a static asset** — the four `{{ }}`/`{% if %}` expressions the inline JS needed now come from a one-line `window.PTOS = {frozen, desktop, pomoMinutes, pomoLog}` shim at the top of `<body>`, all four supplied by the existing context processor. Adding new config-driven values belongs in that shim, not in a `.js` file.
- **Tests** — a new `TestBaseTemplateUsesExternalScripts` pins that every file is loaded through `av()`, that no extracted file contains Jinja, that the remaining inline blocks are all under 1 KB, that the shim declares every key and precedes the scripts that read it, and that the load order still matches the original inline order. Every one of the seven files passes `node --check`.

### The page-wide stylesheet leaves base.html

- **~24 KB of CSS per page is now a cached file.** `base.html` carried the reset, `:root` variables and the layout/sidebar/topbar rules in a 540-line inline `<style>` block, so every page re-shipped it. It is now `web_static/css/base.css`, `<link>`ed via `av()` immediately after `components.css` — the cascade order is identical, the CSS is byte-for-byte the same, and because it is a versioned static asset the browser caches it across navigations instead of re-parsing it with the HTML.
- **No behaviour change.** No Jinja was involved, no script moved, and the block was already last in `<head>`, so selector precedence is untouched.
- **Tests** — `tests/test_web_perf.py::TestTemplatesUseVersionedAssets` covers the new `<link>` automatically (it fails on any un-versioned `/static/` reference), and a new `TestBaseTemplateUsesExternalStylesheet` pins the link, its position after `components.css`, the absence of an inline `<style>` in `<head>`, and that the file is non-empty Jinja-free CSS. Full suite: `2212 passed`.

## 2026-10-03

### The startup backup no longer delays the server

- **The zip runs off the critical path.** The startup backup was a synchronous block in the first `__main__` block, so on a slow phone the Flask bind waited for a full data zip (spec item L4). It now runs in a daemon thread (`ptos-startup-backup`, target `_startup_backup`) started by `_start_background_threads()` just before `app.run()`. Output and error handling are unchanged ("created/skipped/disabled", errors contained), so the server still binds if the backup raises.
- **Two things deliberately stay synchronous.** Backup-dir migration runs first because the backup depends on it, and todo archiving stays inline because it rewrites `done*.txt` and would otherwise race requests.
- **Tests** — `tests/test_backup.py` gains `TestStartupBackupThread` (the thread is a daemon named `ptos-startup-backup` targeting `_startup_backup`; the created/skipped/disabled messages; a raising `backup_if_needed` is contained). Full suite: `2198 passed`.

### Due-todo notifications start again on the web server

- **A call moved above its definition.** Commit `4f4c7968` extracted the due-todo notification setup into `_start_housekeeping_thread()`, but left the call inside the first `if __name__ == "__main__":` block — which runs *before* the function is defined at module level. It raised `NameError`, swallowed by the surrounding `try/except`, so due-todo notifications silently never started on the Termux/Linux server since 2026-09-25. The background threads now all start through `_start_background_threads()`, defined after every `_start_*` helper and called once in the second `__main__` block just before `app.run()`.
- **Tests** — `tests/test_reminder.py` gains `TestBackgroundThreadStartup` (all three builders invoked in order; the housekeeping call is asserted to sit after its own definition).

### Update checks are prompt-proof and the pull is bounded

- **Non-interactive fetches.** Both launchers run the update check with `GIT_TERMINAL_PROMPT=0` and `-c http.lowSpeedLimit=1000 -c http.lowSpeedTime=5`, so a credential prompt or a stalled transfer can't hang a widget launch, and the fetch timeout is `timeout 8` (the Phase 3 target).
- **The pull is bounded too.** After a successful fetch, `git pull --ff-only origin main` is wrapped in `timeout 30` instead of running unbounded (spec item L5). `.ptos_server.log` joins the ignore list.
- **Tests** — `tests/test_launch_scripts.py` asserts the prompt-suppressed 8 s fetch and the bounded pull on both launchers. Full suite: `2191 passed`.

### Launchers stop hammering the network, and Linux catches up

- **The update check is throttled.** Both `run_ptos_android.sh` and `run_ptos_linux.sh` ran a `git fetch` on every launch, so a stalled link cost up to 15 s each time it was opened. They now check at most once per 6 h (`UPDATE_STAMP="$PTOS_DIR/.ptos_last_update"`, `UPDATE_INTERVAL=21600`), stamping the file **before** the fetch so an offline launch still waits out the interval, and `bash run_ptos_*.sh --update` forces an immediate check. The stamp is gitignored.
- **No unbounded fallback.** When `timeout` is missing the old Android script ran `git fetch` with no limit; both scripts now skip the check in that case instead.
- **Linux reaches parity with Android (`b98fe76`).** `run_ptos_linux.sh` no longer hardcodes port 5000 — it asks `ptos.py` for `[server] port` (guarding garbage to the default) and uses `$PTOS_URL` for the port probe and `xdg-open`; the readiness loop polls every `0.25 s` (4× faster) and gives up early when Flask dies; and the unconditional `sleep 1` after killing the old process was dropped.
- **Tests** — `tests/test_launch_scripts.py` gains a `TestLinuxLauncher` mirroring the Android checks plus throttle and missing-`timeout` cases on both. Full suite: `2191 passed`.

### Asset versioning is automatic, and gzip skips loopback

- **No more manual bump.** `ASSET_VERSION` was a hand-maintained constant (`5`), so any change to `web_static/` that forgot the bump served stale JS/CSS under the old `?v=` URL. It is now computed at import as a short SHA-256 over the names and contents under `web_static/` (`_compute_asset_version()`); templates and `av()` are unchanged, but a changed or added asset gets a fresh URL by itself. With `PTOS_DEV=1`, `av()` recomputes it (throttled to a one-second mtime check) so edits show without a restart.
- **Loopback skips compression.** `_gzip_response` now returns early for `127.0.0.1`/`::1`/`localhost`/`::ffff:127.0.0.1` clients — gzip buys nothing on the phone's own connection and only costs CPU. Remote (Tailscale/LAN) clients still get compressed responses.
- **Tests** — `tests/test_web_perf.py` gains `TestAssetVersionAuto` (version is short hex; editing or adding a static file changes it; dev mode recomputes on change) and a loopback-not-compressed case; the compression assertions now use a non-loopback `REMOTE_ADDR` since the Werkzeug test client defaults to loopback. Full suite: `2179 passed`.

### Browse re-scans no more, and each record is parsed once

- **Results are cached, not re-scanned.** `svc.get_records` ran a fresh `ptos.scan_records` on every browse/search/query request, so reloading the same filtered view re-read every matching log file. Results are now cached in `ptos._CACHE` under a `recs:` key (filters, time, search, sort, from/to, file, sum/select), reusing the existing invalidation plumbing — every record-affecting write calls `_invalidate_history_cache()` (which now clears `recs:` alongside `frwl:`), and external record/schema changes drop it via `_EXT_RECORD_PREFIXES`.
- **One parse per line, not two.** `scan_records` parsed every line to filter it, then `get_records` re-parsed the survivors via `_parse_record` to build UI rows. `scan_records` now takes `return_parsed=True` and hands back the `(date, kv, note)` it already computed, aligned with the results/locations; `_parse_record` was split so the row builder (`_build_row_from_parsed`) can be fed those triples directly. The `sort` path reuses the same parsed map instead of parsing a third time. Default callers still get the original 2-/3-tuple.
- **Copies, so callers can keep mutating.** Several callers decorate the returned dict (`result["kind"]`, `result["query_name"]`, …), so cache reads hand back a `copy.deepcopy`; the stored entry is never touched.
- **Tests** — `tests/test_history_cache.py` gains `TestGetRecordsCache` (no rescan on an identical second call, distinct params get distinct entries, returned copies are isolated, a write clears `recs:`, external-change prefixes include it) and `TestGetRecordsSingleParse` (the scan path never calls `_parse_record`, the parsed-row builder matches `_parse_record`, and `return_parsed` output is aligned). Full suite: `2148 passed`.

### The browse cache grows up: day-stable keys, a cap, a stale-store guard, and config invalidation

- **A daily key, so "today" can't mean yesterday.** The `recs:` key used the raw time alias, so `get_records([...], "td")` resolved to the current day only on a cache miss — a server left running across midnight kept serving yesterday's rows until something else invalidated the cache. The key now carries `ptos.today()`, so a day (or month/quarter/year) rollover lands on a fresh key and re-resolves the window.
- **A bounded cache.** A session can generate unbounded filter permutations, and the previous entry was never evicted. `recs:` entries are now capped (`_RECS_MAX = 40`) and evicted least-recently-used — a cache read refreshes recency via `_recs_get`, and `_recs_put` drops the oldest overflow.
- **A generation guard against the stale-store race.** A write landing *during* a scan would finish first, then the scan stored its now-pre-write result as if it were current. `ptos` now exposes a monotonic `records_gen()` / `bump_records_gen()` token, bumped by every invalidation path (`_invalidate`, `_invalidate_all`, `_invalidate_from_changes`, service `invalidate_all` / `_invalidate_history_cache`). `get_records` captures the token before scanning and only caches the result if it is unchanged.
- **Config/schema changes clear `recs:` too.** `date_format` changes how rows render and queries changes how time cycles resolve, but the config write path only dropped `config`/`queries` keys — a settings save could leave the browse table formatted the old way. `_invalidate()` now drops `recs:` on any resource, and `_invalidate_from_changes` drops it for external `config.toml`/`queries.toml` edits.
- **Tests** — `tests/test_history_cache.py` gains `TestRecsDayRollover` (a `"td"` view re-resolves after midnight), `TestRecsStaleStoreGuard` (a bump mid-scan suppresses the store; an unchanged token stores), `TestRecsCacheBounded` (cap enforced, a hit refreshes recency), and `TestConfigChangeClearsRecs` (save_config and external config/schema changes clear `recs:`). Full suite: `2156 passed`.

### A local write no longer swallows a synced change

- **The bug** — after a PTOS write, `reset_external_watch()` cleared the recorded signature so the next sweep re-baselined. A foreign change that landed moments *before* the write (a Syncthing delivery) was therefore folded into the new baseline and never reported, and the post-write invalidation only cleared the written type's caches — so a new log file or another type's history stayed invisible indefinitely.
- **Re-baseline instead of forget (B1)** — local writes now call `rebaseline_external_watch()`, which captures the **post-write** signature: PTOS's own write is still not reported as foreign, but anything landing after that point differs from the baseline and is caught by the next sweep. `reset_external_watch()` remains for `--init` and tests.
- **A write clears every record-derived cache (B1)** — `_invalidate_history_cache` no longer scopes to the written type: it drops `history:`/`condsug:` for all types plus `habit:`/`calendar:`/`frwl:`/`recs:`, `log_files`, and `demo_has_real`. A local write and an external change are indistinguishable on disk, so scoping left absorbed changes stale until the suggestion TTL expired. External record changes now drop `demo_has_real` too.
- **Habit and calendar keys carry the resolved window (B3)** — `habit:` keys had no day token and `calendar:` keys were built from the unresolved `year`/`month` (`calendar:{name}:None:None`) before resolution, so a long-running server kept serving the previous day/month after a rollover. Both now key on concrete resolved values.
- **The external-change throttle is monotonic (B7)** — it used `time.time()`, so a backward system-clock jump made `now - last_check` negative and stalled the sweep until the wall clock caught up. It now uses `time.monotonic()`.
- **Backups snapshot before they archive (B8)** — `write_backup_state()` rescanned *after* the zip was built, so a file synced in during the write was recorded as already backed up and skipped by the next `should_backup()`. `backup_data()` now takes the snapshot before the walk and records that.
- **Tests** — `tests/test_external_changes.py` gains `TestLocalWriteDoesNotAbsorbExternal` (a foreign tag on another type and a foreign new log file both stay visible after a local write re-baselines), a monotonic-throttle test, and a "file synced during backup" test; `tests/test_habits.py`/`tests/test_calendar.py` assert the day/month-stamped keys. Full suite: `2163 passed`.

### Past suggestions build in one bounded pass

- **One pass, one parse.** `_build_history_suggestions` scanned the record files and re-parsed every line with `safe_parse_line`; it now calls `ptos.scan_records(..., return_parsed=True)` once and consumes the already-parsed `(date, kv, note)` triples — the same "parse each line once" contract the browse cache uses.
- **Bounded lookback (`[history] window_months`).** The scan was unbounded (`date.min`→`date.max`), re-reading the entire history on every rebuild. It now starts at the first of the month `window_months` ago (starter default `24`; `0` = all time; missing/garbage/negative fall back to `24`). The aggregate's cache key is day-stamped (`history:{rtype}:{today}`) so a month rollover re-resolves the window instead of serving the previous one.
- **Cascade pre-fill without a second scan.** `get_conditional_suggestions` ran its own full scan per `(field, value)` pair (cached under `condsug:*`), so every cascade pick paid the whole cost. The single pass now also builds `{field: {value: {other_field: Counter}}}`, making a cascade lookup a dictionary read from the same cached aggregate; the `condsug:*` keys are gone. Measured on the real log (~8.8k records): cold cascade ≈27 ms (the shared aggregate build), warm lookup ≈0.007 ms, versus a separate full scan per pair before.
- **Equivalence verified** — against a re-implementation of the old logic on the real 8.8k-record dataset: all 20 types matched on tags / free-text values / option defaults / per-field tags, and 74 sampled cascade pairs matched, 0 mismatches.
- **Starter config** — `starters/starter_config.toml` gains `[history] window_months = 24`; the README documents it.
- **Tests** — `tests/test_history_cache.py` adds `TestHistoryWindow` (default, config override, garbage/negative fallback, `0` = all time, old records excluded, `0` includes them) and `TestCascadePrecomputed` (one scan builds both, most-common other field, unknown value empty, source field excluded); `test_write_invalidates_condsug` becomes `test_write_invalidates_cascade_aggregate`. Full suite: `2174 passed`.

## 2026-10-01

### The service worker is retired

- **It bought nothing and cost something.** The worker was registered at `/static/sw.js` (scope `/static/`) and served every non-`/api/` GET cache-first, but it never called `cache.put` — so nothing was ever stored, and each asset request paid a service-worker revalidation on top of the HTTP cache. The first commit's `?v=` immutable caching is what actually makes assets cheap.
- **A self-destructing stub, not a hole.** `sw.js` is now a small worker that installs immediately (`skipWaiting`), and on activate deletes every cache it can see, unregisters itself, and reloads the windows it controlled. A browser with the old worker registered fetches the stub on its next update check and cleans itself up. It stays at `/static/sw.js`, pinned `no-cache`, for a release or two so those clients can pick it up; after that the file can be deleted.
- **The page cleans up too, not just the worker.** `base.html` no longer registers anything. It now calls `getRegistrations()` + `unregister()` and clears `caches` on every load, so a returning visitor is freed of the old worker on their next page view instead of waiting on the browser's update schedule. The PWA `manifest.json` is untouched — "add to home screen" still works.
- **Tests** — `tests/test_web_perf.py` gains `TestServiceWorkerRetired`: `sw.js` has no `fetch` handler, no `addAll`, no `cache.put`, and does unregister/delete; `base.html` no longer registers a worker and does unregister/clear caches. The existing never-cache check for `/static/sw.js` still guards the transition.

### Suggestion caches self-heal, and a type change clears both types

- **The bug** — the Add/Edit form's suggestions (tags, past field values, cascade defaults) are cached per record type and dropped only by PTOS's own write paths. A write that bypassed the service — the `/editor` free-text rewrite, a hand-edited `.log`, a script appending records directly — left the dropdowns serving pre-write suggestions until the process restarted. Nothing was wrong with the data; the form just kept offering yesterday's tags.
- **A TTL backstop** — history and conditional-suggestion entries now carry a monotonic timestamp and are rebuilt once they are older than `[cache] suggestion_ttl_seconds` (starter default `300`, `0` disables). Own-type writes still invalidate immediately, so the TTL is a safety net for the paths that cannot say what they touched, not the primary mechanism. Because a key can be popped from `ptos._CACHE` by the engine's external-change detection without going through the service, freshness requires the key to still be present — a surviving timestamp can never resurrect a dropped entry.
- **A type change now clears both types.** `edit_record`, `bulk_set`, and `move_record` invalidated only the **old** line's type, so editing `type=invoice` to `type=expense` left the *expense* suggestion cache holding pre-edit aggregates (and the Add form offering stale values) — the exact type whose history had just changed. `_invalidate_history_cache` now takes a set of types (`rtypes`), and these paths pass both lines' types via `_touched_types`; `bulk_delete` collects the deleted lines' types. A bulk write that cannot identify its types still falls back to clearing everything.
- **Config** — `[cache] suggestion_ttl_seconds` added to `starter_config.toml` (visible default `300`) and documented in the README; set it with `ptos --set-config cache.suggestion_ttl_seconds N`.
- **Tests** — `tests/test_history_cache.py` gains a `TestSuggestionTtl` class (default/configured/garbage TTL, expiry at the boundary, `0` disabling it, expiry for conditional suggestions, stamp cleanup, engine-side pop leaving no stale stamp) and a `TestInvalidationBothTypes` class (edit and bulk-set type changes clear both, unrelated types stay cached). Full suite: `2136 passed`.

### A faster, more honest launcher (and a cross-platform notes fix)

- **The Android launcher no longer hardcodes port 5000.** It resolved the port in a script and told the server nothing, so a user who set `[server] port` got a server on their port and a browser and a health check pointed at a dead 5000 — the app looked broken on first launch. It now asks `ptos.py` itself (which is already the authority on how `PTOS_HOME` and the config resolve) and threads the result through every `curl` and `am start` as `$PTOS_URL`. The answer is guarded by a `case` that falls back to 5000 when python is missing, prints nothing, or prints garbage.
- **Launch is up to ~15s faster** — the readiness loop polled once a second, so a server that came up in 200 ms still cost a full second, and the unconditional `sleep 1` after `pkill` added another. Polling is now every 0.25s and the sleep is gone.
- **A dead server is reported, not waited out** — each poll iteration checks `kill -0 "$FLASK_PID"`, so a Flask that exited (a `PTOS_HOME` typo, a port already taken) prints "Server process exited — see the errors above" instead of blocking for the full timeout and then opening a browser onto nothing.
- **A dead network can't stall the update check** — `git fetch` runs under `timeout 15` when `timeout` exists (Termux has it; the guard keeps other shells working), instead of blocking on DNS indefinitely before the web server ever starts.
- **`init_version()` refreshes a stale SHA** — in a git checkout it now rewrites `.version` whenever HEAD moved. Previously the file was written once, on first run, so a device that pulled new code could never report an available update again. Without `.git` the running SHA is not derivable locally, so it still only calls the GitHub API when nothing is recorded — no new network wait at launch.
- **`_safe_path()` rejects Windows-shaped paths on every platform** — `C:\x`, `C:/x`, `\\server\share`, and a leading `\` are not absolute on POSIX, so they passed the escape check and resolved *inside* `notes/` under a bogus name instead of raising. A folder whose name merely starts like a drive (`c_and_d/`) is unaffected. Found on code review, not from a report.
- **Tests** — `tests/test_launch_scripts.py` pins the launcher rules (port is not hardcoded, update check is bounded, fast polling, process-liveness checks, every URL uses `$PTOS_URL`) and runs `bash -n` over both `.sh` launchers; `tests/test_config.py` covers the `init_version` refresh and the no-network non-git path; `tests/test_notes.py` covers the rejected path shapes.

### Synced changes are now visible without a restart

- **The bug** — every cache in PTOS is invalidated by PTOS's own writes, so a record file that arrived through Syncthing (or was hand-edited on another machine) stayed invisible to a running server: the UI kept serving the pre-sync parse until something unrelated happened to invalidate it.
- **`ptos.check_external_changes()`** — stats the files the caches actually read (`records/**/*.log` plus the four config TOMLs) into a `(relpath, mtime_ns, size)` signature and drops only the keys a changed file feeds. `records/**` clears the record/suggestion/habit/calendar caches and the log-file list; `schema.toml` additionally clears the schema-derived keys **and** the three filter memos, which ask the schema whether a field is derived and so go stale with it. `queries.toml`/`config.toml`/`presets.toml` clear only their own resource key.
- **Cheap enough to run on every render** — at most one stat sweep per second, behind a non-blocking lock: a sweep already in flight is skipped rather than queued, so no request ever waits on another thread. The web app calls it from `_inject_globals()` and from a new daemon thread every `[server] external_check_seconds` (default `5`, `0` disables). The CLI needs no watcher — it is not a long-lived process.
- **PTOS's own writes are not reported as foreign** — `reset_external_watch()` re-baselines the signature from `_invalidate_all()` and `_invalidate_history_cache()`. A write already invalidates the caches, and the next read re-reads from disk (picking up any external change too), so the watcher's log stays meaningful.
- **Not watched on purpose** — `todo/`, `journal/`, `notes/`, and `templates/` hold no in-memory caches (verified: `ptos_todo.py` has no module-level caches and no `lru_cache`), so they are already re-read per request.
- **Backups notice synced edits** — `should_backup()` only compared each file's mtime against the newest backup's timestamp, and folder sync preserves the *sender's* timestamp, so an edit that arrived with an old mtime was missed entirely. Each full backup now records the size and mtime of everything it captured into `BACKUP_DIR/.backup_state.json` and the next run compares against that. With no snapshot yet it falls back to the old comparison and then writes a baseline; a lost snapshot only costs one extra backup.
- **Docs** — the suggestion-caching section of `AGENTS.md` claimed all types were invalidated on any write; that was already untrue (`_invalidate_history_cache(rtype=...)` has had a per-type fast path for a while) and is now documented accurately, along with the three stale docstrings that repeated it. Tests: `tests/test_external_changes.py` (29 cases: signature diffing, selective invalidation, non-blocking skip, own-write suppression, snapshot backups).

### Cheaper page loads: gzip, one asset version, no template auto-reload

- **Responses are gzipped** — a new `_gzip_response` `after_request` hook compresses text/JSON/JS/SVG responses of 500 bytes or more when the client sends `Accept-Encoding: gzip`, using stdlib `gzip` so the no-dependency property of the CLI is untouched. A typical page drops from ~136 KB to ~28 KB, which is the difference between a snappy and a sluggish page over Tailscale or mobile data. It bails on an existing `Content-Encoding`, on non-200 responses, on binary types, and on any streamed or `direct_passthrough` response — the SSE endpoint must never be buffered.
- **Static assets use one version constant, not per-file numbers.** Templates reference `web_static/` files through the new `av()` Jinja global, which appends `?v=<ASSET_VERSION>`; the constant lives at the top of `ptos_web.py` and bumping it revalidates every asset at once. This retires 24 hand-written `?v=` references that had already drifted apart (`record_table.js` was on `?v=4` in four templates and `?v=5` in `entity.html`, `filter_builder.js` on `?v=2`).
- **Versioned assets are immutable, unversioned ones revalidate.** `_static_cache_control` serves `?v=` requests as `public, max-age=31536000, immutable` and everything else as `no-cache`, so forgetting the bump degrades to a cheap 304 instead of pinning stale JS in a browser cache forever. `manifest.json` and `sw.js` are pinned to `no-cache` so a new one is always picked up. Both hooks advertise `Vary: Accept-Encoding`.
- **Template auto-reload is now a config key.** `[server] templates_auto_reload` (default `false`) replaces the hardcoded `TEMPLATES_AUTO_RELOAD = True`; re-stat'ing every template on every render cost about 140 ms per page load, and turning it off is ~20x faster per render. Set it `true` while editing templates (`ptos --set-config server.templates_auto_reload true`).
- **Tests** — `tests/test_web_perf.py` covers the gzip rules (including that SSE is never buffered), the cache-header rules, `av()`, the config coercion, and a repo-wide scan that fails if any template reintroduces a hand-written `?v=`.

### PTOS never installs or starts Syncthing

- **The `[syncthing] serve` config key is gone.** It only existed to let the Linux/Termux run scripts start the daemon on launch — Windows never started it — so it made the data model look like PTOS manages sync when it never has.
- **Removed from the run scripts** — the Linux first-time `apt`/`dnf`/`pacman`/`zypper` install of `syncthing`, the Termux `pkg install syncthing termux-services`, and both every-run start blocks (`systemctl --user enable --now` / `sv-enable` + `sv start` / `nohup syncthing serve --no-browser`) with their pairing walkthroughs. `run_ptos.ps1` was already install-free and is unchanged: it still probes with `ptos --sync-check` and prints install guidance when Syncthing is unreachable.
- **Removed from Settings → Syncthing** — the "Start the Syncthing daemon when PTOS launches" checkbox, along with the `syncthing_serve` payload key. The card is now a pure read-only observation of Syncthing's own API + log, on every platform.
- **Stale config self-heals** — `settings_save` now does `cfg.pop("syncthing", None)`, so an existing `[syncthing] serve = …` left in a synced `config.toml` is cleaned up the next time any device saves Settings. The section is also gone from `starter_config.toml`, so fresh installs never have it.
- **PTOS is still the observer, never the sync engine** — `--sync-status`, `--sync-check`, `GET /api/syncthing/status`, `.stignore`, the Settings card and the two-device pairing guide all remain; users just install and run Syncthing themselves.

### The current machine is no longer listed as a synced peer

- **The device table now holds other devices only.** Syncthing's `/rest/config/devices` always includes the machine it runs on, so `get_syncthing_status()` skips any entry whose `deviceID == my_id`, and `devices_connected` counts what's left.
- **This device is still shown, just once and in its own place** — the status card's "This device" row with the Copy-ID button (the ID you paste into the *other* machine), so the peers table and the count stay about actual sync partners.
- **Wording follows** — the card, its JS refresh, `--sync-status`, and the pairing/troubleshooting hints now read "N of M **other** device(s) connected".
- **Filtering is skipped when `my_id` can't be read** (a daemon that doesn't answer `/rest/system/status`); the self row then simply stays visible rather than the table silently dropping a machine it couldn't recognise.

### Filtered scans ~20x faster (Add/Edit page load)

- **Root cause was not I/O.** Profiling an 8,765-record workspace showed `apply_where` costing 16 µs per record against `parse_line` at 1.37 µs — an 11x gap that made a filtered all-time scan ~8x slower than the same scan with no filter. Two pieces of per-record work did not depend on the record at all.
- **Filter tokenization is now memoized** (`_tok_where_cached`) instead of re-tokenizing the identical filter string once per record. `_is_expression` and the derived-field check got the same treatment (`_is_expression_cached`, `_filter_derived_cached`); all three caches are cleared by `_invalidate_all()`.
- **Derived fields are only computed when the filter references one.** `compute_derived()` used to evaluate every derived field for every record, including an `eval()` per field, even for a plain `type=capture` filter. It was 50% of total scan time on a typical workspace.
- **Measured on an 8,765-record workspace** (13 log files, 2015-2026): filtered all-time scan 153 ms -> 23 ms, and the Add page's history + cascade pair 316 ms -> 79 ms. `parse_line` is now the dominant per-record cost, which is the correct place for it.
- **Results are unchanged.** Every starter `queries.toml` filter is covered by a before/after equivalence sweep in `tests/test_filter_perf.py`, including expression mode, the legacy AND-chain, and derived-field selection.
- **No new cache layer.** The parsed-line cache proposed in `SPEC-add-edit-performance.md` was dropped: it addressed a cost that was not the bottleneck, and the three small memos deliver more for far less risk.

### Android data folder back in shared storage

- **Reverted the internal-storage launcher change** (f9613ba) — `run_ptos_android.sh` again creates the data folder in shared storage (`~/storage/shared/ptos-data`), prompts `termux-setup-storage` when needed, and rewrites `.ptos_home` to match on every run.
- **Why** — the internal-storage default gave no measurable speedup. Page latency is dominated by Python-side record parsing, not FUSE I/O, so trading away Syncthing and file-manager visibility bought nothing.
- **Moving back on an existing install** — `python ptos.py --set-home ~/storage/shared/ptos-data` migrates the data and rewrites `.ptos_home`; the launcher picks it up on the next run. Delete the stale target first (`set_home` skips non-empty destination folders).
- **Docs** — README, AGENTS and the Settings pairing-guide example point at `~/storage/shared/ptos-data` again.

## 2026-09-30

### Termux Syncthing startup

- **Restart the enabled service correctly** — the Android launcher now uses `sv up syncthing`, the runit command for bringing the service online when `syncthing.serve=true`.

### rclone sync feature removed — Syncthing is the sync story

- **The whole rclone feature is gone.** Engine `run_sync()` and its helpers (corruption pre-flight, smart-skip `.ptos_sync_state`, PID lock liveness, bisync stale-lock clearing), the `[sync]` config section, the `--bisync`/`--sync`/`--confirm-delete`/`--resync` CLI flags, the Settings → Sync card, the sidebar sync dot, `sync-start`/`sync-done`/`sync-log` SSE events, and the periodic sync thread were all removed. Do not reintroduce them.
- **Syncthing (peer-to-peer) is now how PTOS syncs.** The Linux and Termux run scripts install `syncthing` (`termux-services` on Termux) on first launch and keep the daemon alive on every run unless `[syncthing] serve` is `false` — `systemctl --user enable --now syncthing` where available, else a `pgrep` guard plus `nohup syncthing serve --no-browser &`. Windows brings its own Syncthing running on startup; `run_ptos.ps1` only prints a pairing note.
- **New `[syncthing] serve` config key** (not a Settings UI control — set with `ptos --set-config syncthing.serve false`). `--get-config` reports a missing key as "not set" (exit 0), so the scripts treat anything-but-`false` as serve, which also defaults existing installs to serving.
- **`--init` writes `.stignore`** (`*.tmp`) into the data folder so transient files never sync.
- **Conflict resolution is untouched and sync-tool-agnostic** — `find_sync_conflicts`/`--resolve-conflicts`/the `/conflicts` page detect `*.sync-conflict-*` (Syncthing) and `.conflictN` (rclone, kept for back-compat). The web route moved from `/sync/conflicts` to the cleaner `/conflicts`.

### `--sync-status` reads Syncthing's own API and log

- **`ptos --sync-status`** reports whether the `ptos-data` folder is in sync, when the last sync succeeded, and which devices are connected — read from Syncthing itself (it is autonomous, and PTOS no longer syncs anything). Auto-detects the GUI address, API key and folders from Syncthing's `config.xml` on each platform; matches the folder against the PTOS data dir (realpath, case-insensitive on Windows). Exits 0 when the daemon is unreachable — it is a diagnostic, not an error.
- **Last sync from two sources.** The REST `FolderCompletion` event (`completion >= 0.99`, filtered to the matched folder) gives the live answer; the events long-poll is called with `timeout=0` so it never blocks. When the in-memory event buffer is empty (right after a daemon restart) or the daemon is down, `syncthing.log` is tail-scanned for the newest "synced in" line. `fully_in_sync_as_of` (`stateChanged` when idle + 100% + 0 needed) covers the healthy-but-unrecorded case. All reads use stdlib `urllib` with a 2s timeout and `X-API-Key`; **the API key is never logged or printed**.
- **Web parity** — `GET /api/syncthing/status` returns the same dict, and Settings gains a read-only **Syncthing** card (nav link + Refresh button, excluded from Save Settings) showing folder state, last sync, completion and the device list.
- **Human-readable times** — every exposed timestamp (`last_sync`, `fully_in_sync_as_of`, per-device `last_seen`) also ships as a local `*_fmt` twin (`2026-09-30 16:30`-style), so the CLI and the Settings card never show raw `2026-09-30T11:00:00Z` / `+05:30` strings.
- **Tests** — `tests/test_syncthing_status.py` (40 tests): fake `urlopen`/config fixtures covering every config.xml shape, folder match (incl. Windows case-insensitivity), completion event vs log fallback, daemon-down, time formatting, this-device ID, CLI output + setup guide, and the web route + template branches.

### Guided two-device sync setup

- **This device's own ID is now surfaced** — `get_syncthing_status()` reads `/rest/system/status` `myID`/`myName` into `my_id`/`my_name`. `ptos --sync-status` prints it as a `This dev:` line (full 56-character ID), and the Settings → Syncthing card shows a "This device" row with a **Copy** button, so a new user can paste it into the other device without opening the raw Syncthing GUI.
- **Pairing walkthrough when nothing is connected** — with 0 connected devices `--sync-status` prints a numbered one-time two-device setup guide (exchange IDs **mutually**, share the folder **Send & Receive** with a Folder ID that must match on both devices, accept the incoming folder on the other side), and the Settings card shows a collapsible "Set up sync between two devices" guide (auto-`open` while unpaired) using the live folder ID and data-dir path. Guidance only — still read-only, no Sync write path.
- **Run scripts point at the concrete steps** — the Linux/Termux first-run notes and the Windows `.ps1` note now walk through the same exchange/ID-match/accept sequence instead of a two-line hint, and refer to `ptos --sync-status` for verification.
- **README** — the "Sync (Syncthing)" pairings section is expanded into a full two-side walkthrough plus troubleshooting (0/N connected, same folder appearing twice = Folder ID mismatch, Global Discovery/Relay, Send & Receive required).
- **Tests** — `my_id` population (and tolerant drop when `/rest/system/status` is unavailable), CLI guide printing only while unpaired, and web card + guide branch assertions.

### Syncthing `serve` is now opt-in, with a Settings toggle

- **Default flipped to off.** `[syncthing] serve` now defaults to `false` (starter config ships `serve = false`, and a missing key means off) — the Linux/Termux run scripts start the daemon only on an explicit `serve = true`. Existing installs that relied on the old missing-key-means-serve default stop auto-serving until they opt back in.
- **Settings → Syncthing gains a real control** — a **"Start the Syncthing daemon when PTOS launches"** checkbox (off by default) writes `syncthing.serve` through Save Settings. It is **hidden on Windows**, where PTOS never starts the daemon (Windows runs Syncthing from its own system tray); a `serve = true` set on a shared `config.toml` still applies to the Linux/Termux devices that sync that config, never to Windows.
- **`ptos --sync-check`** — thin CLI probe (exit 0 when the Syncthing API is reachable, 1 otherwise; prints "Syncthing reachable."/"Syncthing not detected."). `run_ptos.ps1` calls it at launch and, when the daemon is unreachable, prints install guidance (download from syncthing.net and enable "Run as a Windows service" during setup).

---

## 2026-09-29

### Demo data can no longer silently pollute your real numbers

- **`[demo] show` (`auto`/`always`/`never`, default `auto`)** in `config.toml` is the new single switch for whether demo records count in **aggregates**. `auto` counts them only while the workspace has no real records — detected as *no nonblank log lines outside the demo group*, so the empty yearly placeholders `--init` creates don't count as real data. The moment you log your first own record they drop out of every dashboard, metric, threshold, board, habit, project, calendar and due list, and they come back if you clear your data again. Set it with `ptos --set-config demo.show never`; there is deliberately no Settings UI control for it.
- **Browse, Search and the record editor still show demo rows unconditionally** — you can always see and fix what you were given. `scan_records()` and `find_records_with_location()` take a trailing `include_demo=None`; `None` resolves from config (aggregates), `True` forces inclusion (browse/search/edit). Destructive confirmations (`get_type_record_count`) pass `False` so a demo row can never inflate "N records will be deleted". CLI `--trend` was flipped to honour the setting, since it is an aggregate comparison table rather than a record listing.
- **Lint no longer reports demo lines as errors.** Both `ptos.lint_records()`/`lint_all_records()` and `svc.run_lint()` pass `include_demo=True` and then skip marked lines, reporting `demo_skipped`. Without this, a fresh workspace with a trimmed schema showed every demo line as invalid.
- **Collision heads-up before seeding into a used workspace** — `_warn_demo_collisions()` names every live query, habit, threshold, calendar, board and project that the demo rows would also match, so demo data quietly landing in your existing config is never invisible. Advisory only; it never blocks the install. Thresholds are followed through their `metric` reference (down through derived metrics to base queries) since they carry a `metric`, not a `where`.
- **Markers renamed and made the only removal signal** — records carry `tag=__demo__`, todos the `+__demo__` project. The legacy whole-line spec-text fallback is gone, so removal depends solely on markers that survive user edits. Journal entries have no marker field and remain the documented exact-body-match exception; that content check also fixes a stuck *Remove demo data* button when the workspace held no valid demo lines.

### Re-installing demo data is now atomic

- **`reinstall_demo_data()` validates before it destroys.** `_seed_temp_demo()` builds the entire new story in a temporary folder and validates it against `starters/starter_schema.toml` via `_starter_schema()` — deliberately *not* the live schema, because users legitimately delete types and trim option lists that the starter demo still exercises. Only after validation passes does it remove the old story and re-add. A bad spec returns `{"error": ...}` with `removed`/`installed` unset and records, todos and journal left byte-identical.
- **Schema Builder no longer silently drops `[demo]`** — `_build_schema_dict()` previously rebuilt the file from a fixed set of top-level sections, so saving from `/schema-builder` deleted the `log_group` key and broke demo seeding. Unknown top-level sections are now carried over.

### Starter config is namespaced so demo items can't collide with yours

- **Board, project and pomodoro habit renamed** to `demo_job` / `["project.demo_job"]` / `["habit.demo_pomodoro"]`, demo todos now use the `+demo_job` project instead of `+jobsearch`, record rows use `project=demo_job`, and demo notes moved from `Projects/Find a Job` to `Demo/Find a Job`. The job-search board's lanes gained a `type=jobsearch AND status=… AND tag=__demo__` guard so they can't pick up a real `jobsearch` record you create later.
- **`get_projects_overview()` now returns `board_name`** and `projects.html` links to it, so the demo project card's board button resolves to the namespaced board instead of a dead link.

### Fixes

- **`--trend` no longer crashes on a numeric trend.** `fmt` was missing from `ptos_cli`'s import list, so the totals/avg columns raised `NameError` whenever a trend matched records with amounts.

### Sync lock liveness now works on headless Windows

- **`_pid_is_running()` uses `OpenProcess` on Windows** instead of `os.kill(pid, 0)`. Signal 0 raises `OSError(22)` on win32 for processes without an attached console, so the PID-based `.sync.lock` guard decided the owner was dead and let a second sync start alongside the first — a real concurrent-rclone hazard for web/CLI/cron on headless Windows, not just a test failure.

### Test suite is date-relative and green end-to-end

- **Tests no longer hardcode dates against a frozen past.** Derived-date records (`record_date = today - timedelta(42)`), the convert "last week" scrape (capture dated today, scraped Monday always precedes it), the habit streak/`days_done` assertion (present days counted, not filled grid cells), and the once-on-startup reminder test (no-op `_system_notify`, stopping subprocess reader threads being counted as fake threads) all derive from the real clock.
- **`test_sync.py` stubs `run_sync`'s `Popen` with a `_FakePopen` (`wait()`/`kill()`)** so the mocked-process checks exercise the real `proc.wait()`/`returncode` path; the whole suite including `test_sync.py` passes (`1976 passed`), so `--ignore=tests/test_sync.py` is gone from the normal run and the pre-commit hook runs the full suite un-ignored.

---

## 2026-09-28

### Entity: value panel can no longer silently look empty when a lookup fails

- **Fixes chips that re-select but never show values** — the value panel was opened *only* from inside the fetch callback, so a failed, hung or non-JSON response left it closed with no feedback whatsoever, and every later chip behaved the same way. The panel now opens the instant a chip is clicked, showing a `Loading…` state while the request is in flight.
- **Failures are surfaced instead of disguised** — a failed request (or an `error` in the response) now shows a clickable `Couldn’t load values — Retry` line that re-runs the lookup, instead of an empty chip list that is indistinguishable from a field that genuinely has no values. Requests are also aborted after 8s so a hung endpoint cannot leave the panel waiting forever.
- **Stale responses can no longer hijack the panel** — each request carries a sequence number and a response for a field that is no longer selected is discarded, so a slow lookup for chip A cannot render into chip B's panel. Deselecting a chip also invalidates any in-flight request so a late response cannot re-open the closed panel.
- **Deselecting no longer leaks state** — the value chips, datalist, "Show all" button, total and the `VALUES FOR <field>` label are all cleared on toggle-off, so a re-selection starts clean.
- **`/api/entity/field-values/<field>` reports failures** — it still answers `200` with the same shape, but now logs via `log.exception()` (the other 23 web routes already did) and returns an additive `error` key, so a swallowed exception is no longer reported to the UI as "no values".

### Due: fall back to the first config when `due.default` is missing

- **Fixes an error card on bare `/due`** — the route only set `no_config` when *zero* due configs existed, so an install with e.g. `["due.followup"]` but no `["due.default"]` called `get_due(config_name=None)`, which demanded `due.default` and raised. `/due` then showed `No ["due.default"] section in queries.toml` instead of a list, even though a working config was present. `get_due()` now falls back to the first `["due.*"]` section (alphabetical) when `due.default` is absent; the "no due config at all" case still raises.
- **The page reflects the config actually used** — `get_due()` returns a new `config` key, and the `/due` route uses it for `selected_due`, so the tab is highlighted and the ⚙ Configure link points at the right item instead of a non-existent `edit=default`.
- **Tests** — five new cases in `TestDueRead` (`tests/test_scoped_writes.py`) covering the single-config fallback, alphabetical pick when several exist, explicit `config_name` still winning, the route auto-selecting the fallback, and the no-config error message.

### Web: ⚙ Configure lands on the right Query Builder section from every page

- **Root cause was a single gate** — `query_builder.html` only honoured the deep-link when **both** `?section=` and `?edit=` were present, otherwise it fell through to the Queries tab. Board worked because it passes `&edit=<board>` (a board is always auto-selected); **Habits, Thresholds and Calendar on "All records"** send `?section=` only, so Configure silently dumped you on Queries, as did the unconfigured-Due empty-state link. The gate now honours `section` on its own and uses `edit` only to preselect an item.
- **Stale `?edit=` no longer throws** — the gate checks `_st[section][name]` before selecting, so a link whose item was deleted since it was rendered no longer calls `select()` with a phantom name and blows up inside that section's editor.
- **Entity gains a Configure button** (landing + results) pointing at **Record Types (`/types`)** — entity is a read-only `field=value` lookup, so the types and fields it resolves against are the thing to configure.
- **Projects deliberately has no page-level Configure** — `["project.*"]` entries are edited via `/projects/<name>/edit`, and the Query Builder has no projects section (its coverage-gap banner already lists them as managed elsewhere), so a Configure button there could only ever mislead. Per-card Edit/Delete are unchanged.
- **Empty-state cards now carry their section** — the "no habits / no thresholds / no calendars / no boards" hints linked to a bare `/query-builder`, i.e. straight to Queries; all four now deep-link to their own tab.
- **`edit=` values are URL-encoded** on the board, calendar and due links, so a config name containing `&` or `#` no longer truncates the link.
- **Tests** — new `tests/test_configure_links.py` (18 tests): per-page link targets (including the auto-selected board, the named vs. "All records" calendar, and configured vs. unconfigured due), entity → `/types`, projects → no button, all four empty-state links, and the boot-gate structure that makes `?section=` work alone.

## 2026-09-26

### Due: dotted-only config convention + record links

- **Dotted-only due config** — due views now read `["due.NAME"]` sections exclusively (plus the default `["due.default"]` for the bare `/due` page); the old bare `[due]` form is no longer written or read. All readers (web page, CLI `--due`, Query Builder preview, home widget) share the same `get_due()` path.
- **Due rows link to the exact record** — each due row now has an Edit link that opens `/edit?...&return_to=/due` pointing at the underlying record line, so re-stamping "done" surfaces on the same page.
- **Tests** — `TestDueRead` covers row rendering, sorting, exclusions, and the return_to link wiring end-to-end.

### Starter: generic job-search type + status board

- **`jobsearch` record type and `job_search` board** added to the starter so a fresh install demonstrates the Board + Due workflows with real data. Required `position`/`status`; optional `company` and `result` (offer/accepted/rejected/withdrew/no_response) — the `result` options feed `["due.default"]`'s `exclude_results` (engine matches the hardcoded `result` key).
- **`["due.default"]` in the starter** tracks job applications untouched for 7+ days (`type=jobsearch key=position sort_by=status days=7 exclude_results=[accepted,rejected,no_response]`) so the bare `/due` page works immediately after install.
- **`calendar.personal`** named calendar (income/expense/exercise) and the **`jobsearch` project** (board + `+jobsearch` todo + notes path) complete the cross-page walk-through.
- **Neutralized audiology-specific content** in the Query Builder seed: the due-section seed (`ptos_web.py`) and the new-due JS defaults in `query_builder.html` are now generic (first schema type, `key=name`, days 7, no exclusions), and the `${AUDIOLOGY}` `patient_journey` board was dropped from the starter.

### Demo data on fresh installs (+ `--remove-demo-data`)

- **`starters/starter_demo.toml`** — a demo-story spec seeded by `--init` on a **fresh** workspace only (root year file empty, no `records/demo/`, empty todo/journal/notes); skipped silently when the spec file is absent (keeps `test_init.py` green). Date tokens `{{today}}`/`{{yesterday}}`/`{{next_week}}`/`{{last_week}}`/`{{±Nd}}` resolve to ISO dates so the story always lands near the current month.
- **Seeded content** — `records/demo/{year}.log` (a one-level-deep log group every record view already scans) with ~88 validated sample records across all 11 starter types; 8 open + 3 done todos (`+routine`, `+jobsearch`, due/threshold dates); 3 journal entries; and a `Demo/` + `Projects/Find a Job` note tree with a `template.md`. End state: dashboard numbers, a single hot due row (BDR, applied, untouched 9d), all five `job_search` board lanes, meditation/walk/pomodoro heatmaps, calendar days, a drift-aware project, and a capture inbox all populated.
- **`ptos --remove-demo-data`** — removes only demo content: `records/demo/` (deleted only while every line still matches the spec), demo todo/done lines are subtracted line-by-line (user lines survive), demo journal files are deleted only on verbatim match, notes stay untouched. Any user addition keeps the file alive.
- **Tests** — `tests/test_demo.py` (37 tests): seeding + fresh-guard, schema validation of every demo record, due/board/habits/calendar/projects/dashboard read paths, token resolution units, `--remove-demo-data` CLI + protective keep-edits cases, and a 15-route web smoke test (home/browse/board/due/habits/calendar(entity/projects/todo/journal/notes/thresholds/query-builder/types). The calendar empty-state CLI/web tests now strip `calendar.*` keys to keep covering the hint while the starter ships `calendar.personal`.

### Web: add/edit/convert lands on home instead of browse

- **Browse is no longer a landing spot after a save** — `add_post`/`edit_post` now redirect through a new `_after_save_target()` helper, where `/browse` resolves to home. Previously every record add and edit dropped you on the results grid, from either of two causes: it was the hardcoded fallback in both handlers, *and* the Referer for edits started from a record table there (those links pass `return_to` explicitly, so changing only the fallback would not have fixed it). Every other origin is honoured — home, board, entity, due and the convert page still return to themselves, so editing a card on a board takes you back to that board.
- **Convert included** — a successful convert and create-type-and-convert follow the same rule, as does abandoning an edit with no changes and a dead-end edit with an unparseable line (that path previously redirected to a hardcoded `/browse`). A convert blocked on missing required fields still re-renders the convert form with its raw `return_to`, so the form is never lost.
- **`↩ Back` / `✕ Cancel` unchanged** — the form's own `return_to` still points where you came from, and instant presets keep their `return_to`-driven client-side nav (a truthy value triggers a 1.2s redirect, so repointing it at `/` would bounce you off the add page after every instant preset).
- **Open-redirect fix** — `//host` previously passed the existing `startswith("/")` validation, so `?return_to=//evil.com` could point the Back link or a post-save redirect off-site. A new `_safe_return_to()` rejects it, applied both on the POST path and on the `add_get`/`edit_get` Back links.
- **Tests** — new `tests/test_after_save.py` (38 tests): a parametrised matrix over add and edit POSTs covering `/browse`, `/browse?time=ty…`, `/browse/`, an absent `return_to`, and `//evil.com` / `https://…` / `not-a-path` all landing on `/`, while `/`, `/board?…`, `/entity?…` and the convert page are preserved; the no-changes, unparseable-line and outside-`RECORDS_DIR` abandon paths; convert success and convert-blocked; and the Back-link validation on both GET pages.

### Demo data: re-install with `--add-demo-data` / Settings

- **Re-installable** — `ptos --add-demo-data` (and **Settings → Data → Re-install demo data**, which appears once demo data has been removed) adds the sample story back with every date relative to today, so the dashboard, board, due and calendar pages get current-month data again after a few weeks. Previously a removal was final: the seed was gated on a pristine workspace, and the leftover `notes/Demo/` folder meant `_demo_fresh()` was false forever, so even a re-run of `--init` could not restore it.
- **Merges, never overwrites** — a re-install clears the current story first (marker-based, so it cannot duplicate itself) and installs the new one in merge mode via a new `_install_demo_merged()`. Record and todo lines are merged into existing files (user lines keep their place, demo lines are appended, exact matches deduped); journal and note files are **created only when missing**. The journal rule matters: the seeded dates are today/−1d/−3d, exactly where a real journal entry is most likely to sit, so an overwrite there would destroy real content. Config and `.ptos_home` are never touched and `init_ptos` is not involved.
- **New plumbing** — `_seed_demo_data(demo=None, force=False)` (`force` bypasses the fresh-workspace check and the prompt, and returns the added counts; the `--init` path is unchanged), `reinstall_demo_data()` and `demo_data_available()` in the engine, service wrappers of the same names (stdout captured into `message`, history cache invalidated), `POST /api/demo-data/install`, and `demo_available` alongside `demo_present` in the Settings context. `reinstall_demo_data()` returns `{removed, installed}`, where `installed` counts only what it actually added — so `notes` is `0` when your notes are still in place, not a miscount of your own files.
- **Tests** — `tests/test_demo.py` grows to 89: full-story restore after a removal, user record/todo survival and ordering, no duplication across repeated re-installs, an edited journal entry for today and an edited note both left untouched, a deleted note recreated, fresh-workspace install, no prompt, `force=False` still respecting freshness, CLI flag wiring, the `/api/demo-data/install` route, and the Settings card rendering Remove vs Re-install correctly.

### Demo data: opt-in at init, marker-based removal, Settings button

- **`--init` now asks** — `Install demo data? … [Y/n]` before seeding, so a fresh install is an explicit choice instead of a surprise. Enter (or any `y…`) installs; `n…` skips; EOF/closed stdin (piped, cron, service) keeps the old default of installing. `--init --no-demo-data` skips the question entirely. The prompt only appears when seeding is actually possible — a missing spec or a non-fresh workspace never asks.
- **Markers on every seeded line** — all 88 demo records carry `tag=demo` and all 11 demo todos the `+demo` project, so demo content is visible in the UI *and* still removable after you edit it (previously a single edit made a line unmatchable). `remove_demo_data()` now drops `tag=demo` record lines and `+demo` todo lines, keeping a whole-line spec match as a fallback so workspaces seeded before the markers existed still clean up. Notes and config are still never touched, journal entries are still removed on verbatim match only, and `records/demo/` is deleted only once nothing but demo lines is left. `remove_demo_data()` returns `{records, todos, done, journal, kept_dir}`.
- **Web parity** — new `demo_data_present()` / `remove_demo_data()` service wrappers (engine stdout captured into a `message` field, history cache invalidated), `POST /api/demo-data/remove`, and a **Settings → Data → Remove demo data** button that only renders while demo data is present, behind a native `confirm()` and a page reload.
- **Tests** — `tests/test_demo.py` grows to 72 tests: marker coverage on every seeded line, edited-demo-line removal, user lines surviving in the demo dir, count returns, `demo_data_present()` transitions, the full init-prompt matrix (y/n/empty/EOF/closed-stdin/non-fresh/no-spec, parametrised), `--no-demo-data` parser wiring, service wrapper shape + stdout capture, history-cache invalidation, and the settings button / API route (including idempotency and notes+config survival).

### Starter fixes: balance metric + realistic demo expenses

- **`balance` is now a derived metric** — the starter's `[balance]` base query (which rendered as a record count on the dashboard) was replaced with `[metrics.balance]` `derived = "income_this_month - expenses_this_month"`, so the home card shows the real income-minus-expenses delta. Starter counts drop from 18 to 17 base queries (6 metrics unchanged in number). README/AGENTS count lines corrected.
- **Realistic demo expense split** — the demo expense records were rebalanced off the all-`self`/food-heavy set onto the multi-domain spread (self/home/work: transport, food, grocery, utilities, household, meals, entertainment, personal, child) matching typical real usage, and `transport` was added to the starter's home category options so every demo record still validates. Explicit regression guard: no demo expense record may have `category == domain` (the artifact seen in real data as `domain=child category=child`), asserted in `tests/test_demo.py`.

### Docs

- **Starter-parity rule** — codified in `AGENTS.md`: any change that alters a fresh install must keep `starters/` in sync, keep the seeded-demo story readable, validate demo records against the starter schema, and preserve `--remove-demo-data` semantics.
- **README** — starter file table + a "Demo data" section documenting the seed and removal command.

## 2026-09-25

### Board: status-change stamp field (`stamp_field`)

- **`stamp_field` board config key** — new optional key on any `["board.NAME"]` status board (e.g. `["board.jobsearch"]` gains `stamp_field = "status_changed"`). When set, every card drag between lanes writes the field to today's date **in the same atomic write** as the `set_field` change — one `apply_set()` call and one `_update_record_in_file()` write, so a crash can never leave the status moved but the timestamp stale (or vice versa). Boards without `stamp_field` behave exactly as before (single-field write).
- **Engine** — `move_record()` accepts new optional `stamp_field`/`stamp_value` kwargs and appends the stamp assignment to the same `apply_set()` call; `board_move_record()` reads `stamp_field` from board config and resolves `stamp_value` via `ptos.resolve_date(None)`. No field name is hardcoded — the engine stays schema-agnostic like `set_field`. `get_board_data()` returns `stamp_field`; `save_board()`/`save_queries_full()` persist it.
- **Project Drift Review board-stall fix** — the stall calculation in `get_projects_overview()` was silently dead code: it called `.items()` on the board `columns` *list* (AttributeError swallowed by `try/except pass`), so no board-stall signal ever fired. Now it iterates lanes correctly, and when the board defines `stamp_field` it ages cards from that field's value, falling back to the record's own date otherwise (still never reading the display-formatted date, which can't be re-parsed).
- **Live config** — `status_changed` (datetime), `source`, `offer_amount`, and `rejection_reason` (conditionally required only when `status=rejected` via `[type.jobsearch.conditions.rejection_reason.when]`) added to `[type.jobsearch]` in `schema.toml`; `stamp_field = "status_changed"` added to `["board.jobsearch"]` and `board = "jobsearch"` wired onto `["project.jobsearch"]` in `queries.toml` so the drift review's stall signal is active for the job hunt.
- **Tests** — `TestBoardMoveStampField` (atomic dual-field write, no-stamp single write, `move_record()` default and explicit stamp kwargs, same-status re-stamps, `save_board` persistence) and three `TestProjectsOverview` board-stall tests (stamp drives the signal, record-date fallback, today card with stale stamp ignored on a non-stamp board).
- **Deliberate deviation from spec** — `source` stays **optional** (spec had it required) because exactly one jobsearch record already exists without it; making it required would fail validation on that record's next edit. Reconsider once leads are entered with `source=`.

### Convert: duplicate a record via same-type conversion

- **Same-type convert target = duplicate** — `convert_draft()` no longer rejects a target equal to the source type. Converting a record to its own type duplicates it: date, note, tag, and every field of that type copy through the normal grammar (`id`/`links` still never copy). Unknown types remain errors; CLI `--convert "WHERE..." SAME_TYPE` uses the usual `--keep` rule (`--keep` keeps the original line, omitting it deletes the source).
- **Web convert form** — the target dropdown now shows the source type as "· duplicate"; selecting it renders a "DUPLICATING X" banner instead of "CONVERTING X → Y"; the `remove_original` checkbox (Delete the original) **defaults unchecked** for a same-type target so the original survives — the true-duplicate case. Different-type conversions still default to checked (move semantics), unchanged.
- **CLI help** — `--convert` argparse text notes that a TARGET equal to the source type duplicates the record and suggests `--keep` to retain the original.
- **Tests** — `test_same_type_raises`/`test_same_type_blocked` replaced with same-type draft tests (field copy, id/links stripping, note scrub), `convert_record` keep/delete tests, CLI `--keep`/plain duplicate tests, and web tests covering the duplicate dropdown marker, DUPLICATING banner, unchecked-by-default checkbox, and POST with/without `remove_original`.

## 2026-09-24

### Routines: recurrence badge per row

- **Recurrence shown on every routine** — each routine row now carries a small recurrence badge (`daily`, `weekly`, `biweekly`, `monthly`, `bimonthly`, `quarterly`, `yearly`, or generic `every N days/weeks/months`, with a `strict` prefix for `+rec`) with a "Repeats …" tooltip. Rendered in the cards view, the day-view timeline blocks, and the Anytime section; rows without a `rec:` show nothing.
- **`fmt_rec()` helper** — new `ptos_web._fmt_rec(rec)` maps a `rec:` interval to its human label (known intervals named, others phrased as `every N <unit>`), passed to `routines.html` as `fmt_rec`. No engine changes.
- **Tests** — `test_recurrence_badge_shown_per_routine` asserts the daily/weekly labels render and non-recurring rows stay bare.

### Routines: any recurrence interval

- **Copy no longer daily-only** — the routines help card, empty state, and README now describe routines as recurring on any interval. `rec:` examples cover `1d` daily, `1w` weekly, `2w` biweekly, and `1m` monthly; the example block and README gained a weekly routine (`@wednesday … rec:1w`).
- **Recurrence already engine-supported** — no engine change: routines are todos, so `complete_todo()` recalculates the next occurrence for any `rec:` interval (daily → tomorrow, weekly → next week, monthly → next month). The `+ Add` quick-add keeps its sane `rec:1d @morning` default; Weekly/Monthly is set via the modal's Recurrence drop-down.

### Board: status boards (filter lanes with `set_field`)

- **Two board modes, one grammar** — board `columns` items are either a bare type string (type mode — the existing behavior: drag creates a new record via `advance_record`) or a dict `{label, where, set?}` (status mode, activated by a new optional `set_field` config key). In status mode every lane is a workflow stage filter (e.g. `Lead / Applied / Interview / Hired` over `set_field = "status"`) and dragging a card between lanes rewrites the record's `set_field` in place — one record stays one card, so the pipeline history is preserved instead of spawning a new record per stage.
- **Lane grammar** — `label` (unique lane key + display name), `where` (a single condition or an explicit `AND`/`OR`/`NOT`/paren expression; space-separated conditions without `AND` do NOT parse), optional `set` (explicit drag value; otherwise derived from the lane's single plain `set_field=value`). Modes are mutually exclusive per board: a dict lane without `set_field` or a string lane with `set_field` both raise `PTOSError`. Lanes whose set value can't be resolved (multi-value `|`, `~` contains, comparisons) render but are not drop targets.
- **`POST /board/move`** — new status-mode drag endpoint. The server resolves `set_field` and the target lane's `set_value` from queries.toml (never trusts the client) and rewrites the record in place via `svc.board_move_record()` (which uses `ptos.apply_set`); rejects non-status boards, unknown lanes, unresolvable lane set values, and paths escaping `RECORDS_DIR`. Returns `{ok, new_line}` and reloads.
- **Query Builder board editor** — status mode replaces the column chips with a Status Field input plus per-lane label/where/set rows with ▲▼/✕ controls; type mode keeps the existing drag-reorderable chips. `set_field` round-trips through the Query Builder payload and `save_queries_full()`/`save_board()` (which validate lane structure and lock modes at save time). Rollup validation runs against the union of types named in lane `where`s.
- **Board page & CLI** — lane headers and funnel labels use the lane `label`; the grid-view toggle is hidden for status boards; `+ Add` on a status lane prefills the add form with the lane's type + `set_field=set_value`. `--board` prints lane labels and shows `set_field` in the header.
- **Live config** — `jobsearch` record type (`company`, `status`, `role`, `url`; required `company`+`status`) and a `board.jobsearch` status board (six stages across the pipeline) added to `schema.toml`/`queries.toml`.
- **Tests** — `tests/test_board.py` gains `TestStatusBoardLanes`, `TestBoardMoveRecord`, `TestSaveStatusBoard`, and `TestBoardMoveRoute` (117 board tests total).

### Todo reminders: routine exclusion + notification schedule control

- **Routines no longer remind by default** — `_housekeeping_loop` (due-today) and `_reminder_loop` (due-soon) now skip `+routine` todos unless the new `[todo] notify_routines` config key is `true` (`settings` → Todo → "Include routines in reminders"). The exclusion is applied to both the OS notification and the browser SSE toast.
- **`notify_interval = 0` is now off** — the Settings clamp (`settings_save`) changed from `max(1, …)` to `max(0, …)` and the Settings input min is `0`, so `0` disables due-todo polling entirely (the separate due-soon reminder still runs when `remind_before_minutes > 0`).
- **Notify once on startup** — new `[todo] notify_once_on_startup` boolean (Settings → Todo → "Notify once on startup only"). When enabled, one due-today check runs at server boot and no periodic thread is started, regardless of `notify_interval`. `_start_reminder_thread`/thread-start now goes through testable `_start_housekeeping_thread()`, which returns the started thread or `None`.
- **Refactor** — the per-iteration body of `_housekeeping_loop` moved into `_housekeeping_check(notified, notify_routines)` (returns `(current_keys, tasks, body)`), sharing `_notify_due_tasks()` for the boot-once and loop paths; due-soon routine filtering lives in `_due_soon_filtered()`.
- **Tests** — `tests/test_reminder.py` gains `TestHousekeepingCheck` (routine exclusion default/on, dedupe), `TestDueSoonFiltered`, `TestStartHousekeepingThread` (interval 0, enabled, once-on-startup, missing config), and `TestSettingsSaveNotifier` (interval 0 saved, clamps, new flags round-trip through `/settings/save`).

### Todo page: hide routines by default

- **`[todo] hide_routines` config default** — new boolean (default `false`, Settings → Todo → "Hide routines on the todo page") that applies to the `/todo` page and `--todo-list`/`--todo-done-list`, so `+routine` todos drop out unless you opt in per visit.
- **`-`-prefixed project filter** — `filter_todos` now treats `project=["-routine"]` as an exclusion (`+Home`-style values still include), so `?project=-routine` hides routines and `?project=+routine` drills into them. An explicit `project=` param overrides the config default, and an explicit `--project`/`--hide-routines` flag overrides the config on the CLI.
- **Per-visit toggle** — the todo page Filters section gains a "Hide routines / Show routines" chip that round-trips `?project=`/`?project=-routine` with the other filters preserved (no persistence); an active "Routines hidden" chip appears in the filter summary bar. CLI gets a `--hide-routines` convenience flag.
- **Tests** — `filter_todos` exclusion (dash-exclude, include+exclude mix, routines), CLI `--hide-routines`/`--project=-routine`/config-default parity, and web `/todo` client tests for the chip, negative param, config default, empty-param override, and `+routine` drill-in.

### Routines: completed routines stay in place

- **Done section removed from cards view** — checking a routine no longer moves it into a collapsible "Done (N)" list. Today's completions stay in their `@context` card, rendered struck through with a ticked box (click the tick to undo). Older completions drop off entirely.
- **Same behavior in day view** — completed routines render struck through with a ticked checkbox in their timeline slot (and in the Anytime list); the timed/untimed grouping, project coloring, and trimming logic are unchanged.
- **Badge counts open only** — the per-card count badge uses `todos | rejectattr('done')`, so completing every routine in a card shows `0` rather than inflating the count.
- **Done rows keep project color** — completed rows retain their `ctx-*` project accent (previously faded to neutral); only the card/day CSS strikes them through.
- **Tests** — reworked `test_done_rows_neutral` into `test_done_rows_stay_in_card` plus new coverage: done rows keep project color, yesterday's completions hidden, badge counts open only, day-view done block, Anytime done row.

### Routines: 12-hour am/pm times

- **Cards view time chips** — a routine's `due_time:HH:MM` now renders as 12-hour local time (`9:00 AM`, `2:30 PM`) instead of 24-hour. The raw `data-time` attributes and edit-modal values stay 24-hour so JS ordering and the time input are unaffected.
- **Day view timeline** — block times, hour labels, and the Now line all render in am/pm (`6:00 AM`, `9:00 PM`). A shared `_fmt_ampm()` helper (Python, passed to the template) formats card + timeline; a matching `fmtAmpm()` JS helper formats the card-view Now lines.
- **Tests** — am/pm covered in cards and day view (`6:00 AM`/`2:00 PM`/`12:05 AM`, block `8:15 PM`/`12:00 PM`), hour-label trimming converted to 12-hour assertions, and a regression fix so `routines_page` reads today's done routines from `ptos.DONE_PATH` (the conftest-isolated path) rather than `svc.DONE_PATH`.

### Routines: readable day view with no overlapping blocks

- **Bigger day-view type** — block descriptions bumped 13px→15px, block times 11px→13px, checkboxes 12→14px, and hour labels 10→11px (mobile scales to match). Block padding increased to 4px vertical.
- **Roomier timeline** — `hour_px` raised 80→120 so each routine's block has more vertical space (a 15-minute gap now gets 30px instead of 20px).
- **Overlap elimination** — blocks enforce a 30px minimum height and a collision pass pushes each block down past the previous one's bottom (2px gap), so routines minutes apart no longer overlap on the timeline. `total_height` grows to cover pushed-down blocks.
- **Tests** — new coverage: close-gap (15-min) blocks never overlap in render, and 4-minute-apart blocks both keep the 30px minimum height.

### Routines: day-view labels no longer cropped, card text matches

- **Hour labels fit** — the day-view hour gutter widened 44px→62px (32px→52px on mobile) so labels like `11:00 PM` render in full instead of being clipped to `:00 PM` (the old right-aligned flex behavior clipped the left part of any label wider than the gutter).
- **Card text matches day view** — routine descriptions bumped 14px→15px and the card time chips 11px→13px to align with the larger day-view type.

### Project notes hub (folder + `index.md`)

- **`notes_path` is now a folder, not a file** — the project landing note is always `{notes_path}/index.md`. `save_project()` creates the folder and the `index.md` hub file whenever `notes_path` is set and `index.md` is missing (idempotent — an existing hub is never overwritten). Content comes from the project's nearest `template.md` (project-local, then ancestor, then the shipped default), with `{{ project name }}`/`{{ date }}` placeholders substituted.
- **Shipped default template** — new `starters/starter_project_note.md` serves as the fallback hub content; new-project web form and the project form JS now default `notes_path` to a folder (`Projects/Label`) instead of appending `.md`, and the new-project redirect lands on `/notes/edit/{notes_path}/index.md`.
- **Link target fix** — project cards now link to `/notes/edit/{notes_path}/index.md` whenever `notes_path` is set, taking priority over bracket-reference scanning (spec-labelled `get_projects_overview` reorder).
- **Path safety** — `notes_path` is validated against traversal before any filesystem work.
- **Tests** — new `TestProjectNotesHub` class: hub creation with/without ancestor template, local-template precedence, no-overwrite, resave keeps hub, second notes-path creates second hub, link_target uses notes_path over bracket refs, traversal rejection, web POST creates hub + redirects, form default renders folder-style.

---

## 2026-09-23

### Scoped config writes (Phase 3) — Query Builder per-entry save

- **Save All removed** — the Query Builder no longer rewrites the whole `queries.toml`. The bulk "💾 Save All" button and the legacy `POST /query-builder/save` route are gone. Every editor (query, metric, dashboard, alias, board, habit, calendar, threshold, due) now has a per-entry **💾 Save** button in its header backed by the scoped `POST /api/query-builder/<kind>` route. A rename is a delete-old + save-new sequence (`_origName` tracked at select time).
- **Legacy delete route removed** — `POST /query-builder/delete` deleted; `confirmDelete()` now dispatches every section (queries/metrics/dashboards/aliases/boards/habits/calendars/thresholds/due) to the scoped per-kind endpoint.
- **Due editor restored** — `showDueEditor()` was referenced but never defined (latent bug); it now renders a full editor (name, type chips, due field, sort-by, days notice, exclude chips) with Save/Delete.
- **Deep-links** — Board, Thresholds, Habits, Calendar, and Due pages gain a **⚙ Configure** header link to the Query Builder section (`/query-builder?section=...&edit=...`), which already supports deep-linking via URL params. Named boards/calendars and the active due config deep-link to their specific entry; habits/thresholds use section-level links. The Queries page's threshold chip now also deep-links to the `thresholds` section instead of the generic landing page.
- **CLI `--add-dashboard` migrated** — drops the `save_queries_full(...)` full-dict rebuild and calls `svc.save_dashboard(name, db_entry)` directly. Dead helpers `_metric_to_internal` and the per-handler board/habit/calendar/threshold extraction were removed.
- **`save_queries_full` retired** — no production callers remain (web routes removed, CLI migrated); kept and re-flagged `# RETIRED` for test back-compat and direct tooling use.
- **Duplicate template removed** — a stale root-level `query_builder.html` (old version referencing the deleted routes) was deleted; the app always uses `web_templates/query_builder.html`.
- **19 new dispatch-route tests** — save/delete via route for metric, dashboard, alias, habit, calendar, threshold, due, project, plus empty-filters/empty-metric rejection paths. `tests/test_scoped_writes.py` now has 81 tests total. Full suite: 1652 passed, 4 pre-existing date failures.

### Routines page improvements (day-view timeline + delete)

- **Overdue routines no longer look done** — the false strike-through (`text-decoration:line-through`) was removed from `.routine-item.past` (card view) and `.rv-block.past` (day view). Past routines keep only the faded `opacity`, so an overdue-but-open routine reads as "past", never "completed". Completed routines still strike through via the `.completed` styles.
- **Timeline trimmed to the routine span** — the day view no longer renders the full 00:00–23:00 grid. `first_hour`/`last_hour` are now computed from the earliest and latest routines (latest block end rounded up to the next hour, e.g. a 06:45 + 20:15 span renders 6:00→21:00). Block positioning, `total_height`, and `now_top` all follow the new bounds.
- **Now-line guard** — the red "Now" indicator renders only when the current time falls inside the trimmed timeline (`show_now`); it is hidden when it would land outside the visible range (e.g. mid-afternoon with only a morning routine).
- **Delete buttons on the routines page** — a ✕ button on each card-view row, day-view block, and Anytime row calls `deleteTodo(line_no)` (confirm → `POST /todo/delete` → reload). The shared edit modal also gains a red **Delete** button when included via `show_delete=True` (routines page only); it routes through `#modal-target` to `/todo/delete` or `/todo/delete-done`, and only shows in edit mode. The Todos page modal is unchanged.
- **Clock extraction for tests** — `routines_page` now reads the time via module-level `_now_time_str()`, so day-view tests can pin the clock without patching `datetime.datetime.now` (immutable on Python 3.13).
- **`R` keyboard shortcut** — the `R` key navigates to the Routines page (added to the single-key navigation set in `base.html` and the help overlay's Quick Navigation table). The sidebar nav hint for Routines is now `R` (it previously advertised a non-functional `G Z`).
- **Types shortcut changed to `Y`** — Record Types moved from the `G X` chord to the single-key `Y` nav set: the sidebar hint is now `Y`, a bare `Y` keypress navigates to `/types`, and the help overlay's Quick Navigation table lists `Y → Record Types` (removed from Extended Navigation). The `G Y` chord for Calendar is unaffected.
- **Project-based day-view colors** — day-view timeline blocks are now color-graded by each routine's first **non-`+routine` project** (e.g. `+gym`) instead of its `@context`, so routines sharing a project share a block color. A routine with no extra project renders as neutral gray (`ctx-other`); the palette is assigned in first-seen order across the day's routines. A compact **legend** below the timeline maps each project (and `other`) to its color. Card grouping is unchanged — cards still group by `@context`. Help text updated to match.
- **Project-based card-view colors** — card-view and Anytime rows now also carry their routine's project color (`row_colors`, keyed by `line_no`, from the same first-seen palette as the day view). A 3px colored left accent bar + the matching `ctx-*` tint identifies the row's project; rows keep a neutral row separator. Done rows stay neutral (fade-only). The legend moved out of the day-view block to a spot above both views, so it renders in cards and day views alike (shown only when at least one routine exists). Help text broadened to "colors follow the project in both cards and the day view".

---

## 2026-09-22

### Scoped config writes (Phase 1-2)

- **Core guarantee** — touching one config section (query, metric, dashboard, board, habit, calendar, threshold, due, alias, project) no longer risks clobbering unrelated sections. New scoped save/delete functions write only their target key, leaving the rest of `queries.toml` untouched.
- **New primitives** — `_load_queries_toml()` (flattens dotted-key sections like `board.X` to flat keys for consistent access), `_write_queries()` (atomic `.bak`+`.tmp`+rename), `_write_queries_toml_key()` (targeted write of a single key), `_validate_name()` (lowercase + no spaces), `_is_reserved_key()` (`metrics`, `dashboards`, `queries`), `_preserve_unknown()` (carries forward unrecognized fields on save), `_lookup_entry()`/`_has_entry()`/`_remove_entry()` (section-level read/delete).
- **19 save/delete functions** — `save_query_entry`/`delete_query_entry`, `save_metric`/`delete_metric`, `save_dashboard`/`delete_dashboard`, `save_alias`/`delete_alias`, `save_board`/`delete_board`, `save_habit`/`delete_habit`, `save_calendar`/`delete_calendar`, `save_threshold`/`delete_threshold`, `save_due`/`delete_due`, `save_project`/`delete_project`. Each validates input, preserves unknown fields, and raises `PTOSError` on bad names or missing entries.
- **TOML flat vs nested fix** — `tomli_w` writes `["board.kanban"]` (quoted flat key) which `tomllib` reads as flat, but hand-written `[board.kanban]` parses as nested `{"board": {"kanban": {...}}}`. `_load_queries_toml()` now flattens dotted-key prefixes (`board.X`, `habit.X`, `calendar.X`, `threshold.X`, `due.X`, `project.X`) to a consistent flat format while keeping `metrics` and `dashboards` nested (as `save_queries_full` and `get_metric` expect).
- **Dispatch route** — `POST /api/query-builder/<kind>` accepts `{name, cfg, action}` and dispatches through type-specific save/delete maps. Supports all 10 section types. The existing `/query-builder/save` and `/query-builder/delete` routes remain unchanged.
- **`save_queries_full` marked `# LEGACY`** — will be removed in Phase 3 after all web routes are migrated.
- **62 new tests** — `tests/test_scoped_writes.py`: 10 isolation (save), 10 isolation (delete), 14 validation, 14 round-trip, 1 new-file, 3 preserve-unknown, 7 dispatch-route, 3 edge cases. Full suite: 1633 passed, 4 pre-existing date failures.

### Project CRUD

- **Create** — `GET/POST /projects/new` form with label, config key (auto-derived), todo project, record filters, board dropdown, notes path. Creates `["project.*"]` config entry and project note file with starter template (Goal/Steps/Notes). Redirects to the notes editor.
- **Edit** — `GET/POST /projects/<name>/edit` form pre-filled with existing config. Config key is immutable (identity). Updates the `["project.*"]` entry.
- **Delete** — `GET/POST /projects/<name>/delete` confirmation page. Removes config entry only — notes and todos are preserved.
- **Service** — `save_project(name, cfg)` and `delete_project(name)` in `ptos_service.py`. Atomic TOML write with merge-based preservation of non-project sections. `_name_to_key(label)` converts labels to config keys (`Find a Job` → `find_a_job`).
- **save_queries_full** — added `raw_projects` parameter (None = preserve existing, dict = rebuild). Fixes gap where project sections could be accidentally lost during Query Builder saves.
- **Projects page** — "+ New Project" button in header, ✎ Edit and ✕ Delete buttons per project card.
- **Templates** — `project_form.html` (shared create/edit with live key derivation), `project_delete.html` (confirmation).
- **30 new tests** — `TestProjectNameDerivation` (5), `TestProjectCRUD` (8), `TestProjectWebCRUD` (12). Total: 48 project tests.

### Routines time-ordered day view

- **Time-first sort** — routine todos within each context section now sort by `due_time` first (earliest → latest, no-time last), then due date, then priority, then description. Previously sorted by due date first.
- **Due time displayed** — each routine row shows a `routine-time` badge with the `HH:MM` due time. Todos without a `due_time` show no badge.
- **Now-line divider** — a styled "Now: HH:MM" divider appears between past and future todos in each context section, marking the current time position.
- **Past item styling** — todos whose `due_time` has passed today get class `routine-past` (opacity 0.45, line-through description). Applied by JS `_insertNowLines()` on page load.
- **`data-time` attribute** — each routine row carries `data-time="HH:MM"` for JS now-line insertion.
- **7 new tests** — `TestRoutinesTimeView`: now_time passthrough, due_time badge, no-badge for untimed, time-first sort, no-time-after-timed, data-time attribute, now-line JS presence. Total: 17 routine tests.

### Routines day view (Google Calendar-style)

- **View toggle** — Cards/Day toggle bar in the page header. Persists preference in `localStorage`. Card view is the default (existing behavior preserved).
- **Day view timeline** — vertical CSS Grid timeline with hour labels (left column) and positioned time blocks (right area). Blocks are colored by context using a 6-color palette (morning=blue, afternoon=orange, evening=green, etc.). Full day 12 AM to 12 PM (0–23), `hour_px=80` for readable text.
- **Gap-based duration** — block height = gap to next routine's start time, capped at 60min, minimum 18px, default 30min for the last item.
- **Now-line** — red horizontal line with dot and "Now HH:MM" label, positioned by current time. Auto-scrolls to the now-line on load.
- **Past blocks** — blocks whose `due_time` has passed get class `past` (opacity 0.4, line-through desc).
- **Compact block layout** — time and description on one line, 2px 8px padding, 12px checkbox. Removes priority badge from day view for more room.
- **Untimed section** — routines without `due_time` appear in an "Anytime" section below the timeline.
- **Done section** — moved inside card view only (redundant in day view).
- **Card view contexts** — only shows `morning`/`afternoon`/`evening`/`night` cards. Unknown contexts go to `other`. No-context defaults to `other`.
- **Mobile responsive** — narrower hour labels (32px) and compact blocks on screens < 768px. Full scrollable timeline on all devices.
- **Route computation** — `routines_page()` now computes `timed`/`untimed` lists, `block_data` (top/height/color per block), `context_colors`, `first_hour`/`last_hour`, `total_height`, `now_top`.
- **11 new tests** — `TestRoutinesDayView`: view toggle presence, toggle buttons, timed blocks in timeline, untimed in anytime, context colors, block heights, now-line, past marking, hour labels, empty message, total height. Total: 28 routine tests.

### Project Drift Review — inline data

- **Collapsible detail sections** — each project card now shows the actual items inline: Todos (with priority badge, due date, project/context chips), Done todos (strikethrough), Records (date, type, fields, note), Notes (link + bracket snippet), and Journal entries (link + snippet). All sections collapsed by default for scan-down triage.
- **Service layer** — `get_projects_overview()` now returns `open_items` (Todo objects), `done_items`, and `record_items` (parsed dicts) alongside existing counts. `_iter_tag_filter_records()` now yields the note field.

## 2026-09-18

### Project Drift Review

- **New `/projects` page** — dedicated drift review page showing all configured `["project.*"]` entries with staleness, todo stall, and board stall signals. Sorts by staleness (coolest first) by default. Nav entry in Track group (`G J`).
- **Engine config** — `["project.NAME"]` sections in `queries.toml` (quoted dotted key, same pattern as boards/habits/thresholds). Each project declares `label` (required) plus any combination of `todo_project`, `tag_filters`, `board`, and `notes_path`. `get_projects()` in `ptos.py` reads the registry.
- **Service layer** — `get_projects_overview()` in `ptos_service.py` computes per-project signals: staleness (last-touched date across records/todos/notes/journal), todo stall (added vs completed this month), board stall (oldest card age per column), record count, note/journal references via `[[label]]` bracket scan, and drift status (`ok`/`stale`/`stalled`).
- **Heat tiers** — `hot` (>30d stale), `warm` (7-30d), `cool` (<7d) following the same convention as the Due page.
- **Drift logic** — `stalled`: >60d stale AND open todos exist; `stale`: overdue >0 OR >30d stale; `ok`: active and on-track.
- **Link-out design** — each project row links to the most relevant existing page (board, filtered todo, notes, or browse) rather than rebuilding detail views. Purely diagnostic.
- **Starter config** — commented-out example project entry in `starters/starter_queries.toml`.
- **18 tests** — `tests/test_projects.py`: config parsing, todo signals, record staleness, notes/journal bracket scan, heat tiers, drift logic, sort order, page rendering, nav entry.

## 2026-09-17

### Editable routines

- **Shared todo modal** — extracted `#todo-modal` markup and JS into `_todo_modal.html` partial; both `todo.html` and `routines.html` `{% include %}` it. No modal duplication between pages. New `_presetChip(containerId, value)` helper selects a chip by value or falls back to the "other" input.
- **Edit routine items** — clicking a routine item's description opens the shared modal pre-filled with that item's values via `openEdit()`. Saving uses the existing `/todo/edit` route and reloads Routines (not Todo).
- **Add routine per card** — each named card has a "+ Add" button that opens the modal pre-filled with `+routine` project, the card's `@context`, `due:today`, and `rec:1d`. The "Other" card (no context) has no button; empty state links to Todo page for first creation.
- **Scope limited** — `/routines` now shows only overdue + today items (removed tomorrow + upcoming).
- **Stale reference cleanup** — modal-related JS event listeners and functions consolidated in the shared partial instead of duplicated inline.
- **Bugfix: modal onclick + defaults** — routine item description onclick now uses `'{{ t.description|e }}'` (single-quoted, HTML-escaped) matching todo.html's pattern; fixed `openAddRoutine` to pass `'+routine'` and `'@' + context` (todo projects include `+` prefix, contexts include `@`), so chips now pre-select correctly. Due date pre-selection uses computed ISO date instead of literal `'today'` string.
- **Sort by due_time** — routine items within each card now sort by due_time after due date, so 09:00 items appear before 20:00 items on the same day.
- **Empty state add button** — empty routines page now shows a "+ New Routine" button that opens the modal pre-filled with `+routine @morning due:today rec:1d`, so users can create their first routine without leaving the page.
- **Section ordering** — routine cards sort in a fixed order: morning → afternoon → evening → night → other contexts alphabetically → "other" last.
- **Done section** — completed routines shown in a separate collapsible "Done" section at the bottom (up to 20 recent), not mixed into context cards. Progress bar removed (no longer applicable); cards show item count instead. Undo works from the Done section.

---

## 2026-09-16

### Routines view

- **`/routines` page** — checkbox cards over existing `+routine` todos, grouped by `@context` (e.g. `@morning` → "Morning" card). No new data model, config, or state file — uses the same todo completion/recurrence engine. Completing a routine item calls the existing `/todo/complete` endpoint, triggering `rec:1d` regeneration automatically.
- **Empty state** — when no `+routine` todos exist, shows guidance with link to filtered Todo page.
- **Progress bar** — per-card "N of M done" badge and progress bar, computed at render time.
- **Overdue support** — overdue `+routine` todos appear in cards with red "overdue" label, same as the main Todo page.
- **No `@context`** — todos tagged `+routine` but without a context tag go to an "Other" card.
- **Nav entry** — "Routines" in the Log section of both desktop sidebar and mobile More menu (keyboard shortcut `G Z`).

### Single-source nav sections

- **Unified navigation data** — all page links and their sections (Log, Find, Track, Setup) defined once in `ptos_web.py` context processor as `nav_sections`. Desktop sidebar and mobile More menu both render from this data. Adding a new page = one Python tuple.
- **Desktop sidebar from data** — sidebar nav HTML replaced with Jinja2 loop over `nav_sections`, preserving all existing behavior: section headers, collapse/expand with localStorage persistence, active-state highlighting, keyboard shortcuts, sync-dot on Settings.
- **Mobile More menu with section headers** — the flat item list replaced with a sectioned mirror of the sidebar. Four collapsible-section-style headers (Log, Find, Track, Setup) group 22 items, matching the desktop sidebar layout. Bottom nav items (Home, Queries, Todo, Browse) also appear in the More menu.
- **New `.more-menu-section` CSS** — uppercase small-text section headers in the More menu, matching the desktop sidebar section style.

### Schema field restoration and derived fields fix

- **Restored per-type field declarations** — added `[type.X.fields.amount]` for expense, income, investment, prescription, fitting; `[type.X.fields.advance]` for prescription; `[type.X.fields.duration]` for exercise and conversation. Fields were lost from per-type sections by the Schema Builder's `ensureFieldMeta()` bug.
- **Fixed Schema Builder `ensureFieldMeta()` bug** — per-type field metadata controls (Type dropdown, Agg/Dim checkboxes, Unit input) no longer create entries in `_state.field_meta`. Metadata is now stored on per-type field entries directly, preventing per-type fields from being promoted to global `[fields]` on save.
- **New global derived field `days_since`** — `[fields.days_since]` with `derived = "(today - date).days"`, computed for every record. Replaces the per-type `is_overdue` boolean with a numeric field usable across all types (e.g. `days_since > 180` for overdue assessments).
- **Fixed `derived_fields()` to read `[type.X.derived_fields]`** — the computation engine now reads from both `[type.X.fields.Y].derived` and `[type.X.derived_fields.Z].expr`, making the Schema Builder's derived_fields section actually work.
- **Fixed `compute_derived()` regex** — the `today - date` normalizer no longer double-appends `.days` when the expression already includes it.
- **Removed dead `is_overdue` field** from assessment and followup types (unused, inconsistent types across schemas).
- **Removed duplicate `balance`** from `[type.prescription.fields]` (kept only in `derived_fields`).

### Types page redesign

- **Shows all field categories** — per-type fields (editable), global fields (read-only), derived fields (read-only with expression), and collapsible tag rules.
- **Derived fields section** — read-only rows with ƒ icon, monospace expression display, and "computed" label. Global derived fields (like `days_since`) appear for every type.
- **Global fields section** — read-only rows with 🌐 icon, rendered below type fields.
- **Collapsible tag rules** — shows trigger field → value → tag chips. Collapsed by default with count summary.
- **`types_page()` backend** — builds `fields_json` with `derived` and `global` flags; passes `tag_rules_json` for tag rule display.
- **Collapsible conditions display** — read-only section showing conditional field requirements (e.g. "fit is required when outcome = prescribed"). Collapsed by default with count summary. Types without conditions show no section.

### Schema Builder improvements

- **Derived field expression help** — expandable help card on each derived field row showing keywords (`today`, `date`, `timedelta`), common patterns (6 copyable examples), operators, and return types. Replaces the minimal one-line hint.
- **Derived field validation** — three layers: real-time inline validation (red border + error text on input), client-side block on save (error list in save bar), and server-side validation in `_build_schema_dict()` and `validate_schema_structure()`. Empty/invalid/syntax-error expressions are caught before saving.
- **Tags/Derived/Conditions sections always open** — these three per-type sections are now expanded by default (not collapsed). Schema-wide settings (Global Fields, Shared Definitions) remain collapsed.
- **Fixed missing derived fields** — Schema Builder boot code now loads from both `[type.X.fields.Y].derived` and `[type.X.derived_fields.Z]` sections, so `balance` (prescription) and other `derived_fields` entries appear correctly.
- **Global derived fields shown per-type** — global derived fields (like `days_since`) appear in every type's Derived fields section as read-only rows with a "global" label, so users can see what computed fields are available.

### Global Derived Fields section

- **Dedicated section in Schema-wide settings** — global derived fields now have their own collapsible "Global Derived Fields" section in the Schema Builder's Schema-wide settings area, with full add/edit/delete support. Previously shown as read-only rows appended to each type's derived section.

### Types page shared field preservation

- **Shared fields displayed correctly** — fields using `use = "shared.X"` now show as read-only rows with a dashed border, a link icon, and the shared definition name (e.g. `shared.source`). Shared options are shown as read-only chips.
- **Shared fields preserved on save** — editing a type via the Types page no longer silently destroys `use = "shared.X"` references. `replace_type_fields()` now preserves existing shared fields that weren't included in the POST. `add_type_field()` accepts an optional `use` parameter.

## 2026-09-15

### Paste to Record (clipboard-first capture)

- **New `--paste` CLI command** — pastes clipboard text and classifies it: valid PTOS lines (Kind A) are validated and appended directly; free-form text (Kind B) writes a `type=capture` anchor and prints type suggestions + scraped fields. Supports `--dry-run` for parse-only mode. Pipe input via stdin (`pbpaste | ptos --paste`).
- **New `POST /api/paste` API** — JSON or text/plain input, returns `{kind, ok, ...}` with `review_url` for Kind B. Designed for iOS Shortcuts / Android Tasker / AHK scripts.
- **Clipboard-first `/add` page** — "Paste to Record" card at top of Add page with textarea, Add/Dry-run buttons, and "From clipboard" button (`navigator.clipboard.readText()`). Kind A appends with inline feedback; Kind B shows a "Review & convert" link to the existing convert screen.
- **`capture()` now validates** — retrofitted `validate_record` call into existing `capture()` function, so both `/api/capture` and the new paste path enforce schema validation.
- **Shared pipeline** — `classify_paste()` + `validate_and_append_line()` in `ptos.py` (stdlib-only, CLI-safe); `paste_to_record()` in `ptos_service.py` adds the Kind B branch using existing `capture()`, `suggest_convert_type()`, `scrape_convert_fields()`.

### Entity View page (`/entity` field=value cross-type lookup)

- **New `/entity` page** — enter a `field=value` (e.g. `client_code=vka7`) and see all matching records across all types, with summary card, type filter badges, and two view modes: Table (RecordTable with full edit/delete/convert) and Grid (board-style columns, one per type, with edit/delete per card). Auto-detects the entity's name from the first matching record's `name` field.
- **Entity landing form with field suggestions** — clicking Entity in the sidebar shows a form with clickable chips for cross-type fields (fields appearing on 2+ types in the schema). Each chip shows the field name, type count, and distinct value count for this year. Tooltip lists the types. Clicking a chip opens a **value panel** below: top 8 values shown as clickable chips (expandable to 20 via "Show all" link), plus a text input with datalist autocomplete for custom values. Clicking a value chip navigates directly to the entity. Schema-driven field discovery, data-driven value display.
- **Summary card** — shows entity identity, name, record count, type count, date range, and total amount (sum of all numeric `amount` fields).
- **Type filter badges** — clickable badges above the table filter by type without page reload (e.g. click "expense" to see only expense records).
- **Grid view** — board-style card layout with one column per type; each card has edit/delete buttons. Columns auto-ordered by earliest record date per type (domain-agnostic, no config needed).
- **CLI `--entity FIELD=VALUE`** — prints summary + all matching records. Honors `-t/--time`. Interactive prompt if no arg (prints field suggestions first).
- **Sidebar nav** — "Entity" link in Find group (after Browse), SVG icon, keyboard shortcut `G V`.
- **Mobile nav** — "Entity" added to More menu.
- **`POST /api/entity/run`** — AJAX endpoint for form submission.
- **Service `get_entity_data()`** — new function in `ptos_service.py` wraps `get_records()` and computes entity summary stats (types, amounts, name detection). No new engine code in `ptos.py`.
- **Service `get_entity_suggestions()`** — scans schema for cross-type fields, scans records for distinct value counts. Returns `{field, types, count}` sorted by type count desc.
- **Service `get_entity_field_values()`** — returns all distinct values for a field (uncapped) with total count, used by the value panel autocomplete.
- **Stable entity table columns** — `get_entity_data()` always fetches all records first for a stable column union, then filters by type for display. Table headers stay permanent regardless of which type badge is clicked.
- **Service worker excludes `/api/` paths** — all API endpoints bypass the SW cache, preventing stale data. Cache bumped to `ptos-v4`.
- **Value panel race condition fix** — fetch uses `{cache: 'no-store'}` and clears chips immediately on field switch to prevent stale data from lingering.

### Pipeline funnel strip on Board page

- **Funnel strip** — when a board has >1 column, a visual funnel strip appears above the Kanban/Grid view showing the count per column type with arrow separators and a total badge. Columns are ordered as defined in the board config. Rollup values shown per stage when `rollup_field` is configured.
- **CLI board funnel** — `--board` output now prints a box-drawn funnel summary above the per-column record listing.
- **Shared card/grid CSS** — card styles (`.board-card`, `.card-*`, `.card-actions`) and grid layout (`.bg-grid`, `.bg-table`, `.bg-row`, `.bg-cell`) moved from `board.html`'s `<style>` to `web_static/css/components.css` for reuse by both Board and Entity pages.

## 2026-09-14

### Performance optimizations — browse, forms, caching, pagination

- **Eliminated double file scan in `get_records()`** — `scan_records()` gained a `return_locations` param that collects `(filepath, lineno, line)` in the same pass. `get_records()` uses the combined scan instead of calling both `scan_records()` and `find_records_with_location()` on the same data. Cuts browse I/O in half for large datasets.
- **Scoped cache invalidation** — `_invalidate_history_cache()` gained an optional `rtype` param. Record writes (append/edit/delete/capture/pomodoro_log/advance) now pass the record type, invalidating only `history:{type}` and `condsug:{type}:*` caches instead of all types. Habit/calendar caches are always cleared (cheap to rebuild).
- **Cached `get_log_files()`** — `os.listdir()` result stored in `_CACHE["log_files"]`, invalidated when a new year file is created via `append_record()`.
- **Cached `find_records_with_location()`** — results stored under `frwl:` cache key, invalidated by `_invalidate_history_cache()`. Board pages with 4 columns now do 1 scan instead of 4.
- **Visual-only pagination in RecordTable** — table renders 100 rows at a time with Prev/Next controls. All records stay in the JS `_records` array; pagination is display-only slicing. CSV export unchanged (exports all). Select-all operates on the current page. Cache buster bumped to `v=4`.
- **Removed `location.reload()` from `addNewOption()`** — adding a new field option via the inline modal now appends the `<option>` to the DOM without a full page reload.
- **AJAX parent field change** — new `/api/field-options/<rtype>/<parent>/<value>` endpoint returns child field options for parent-dependent selects. `onParentChange()` in add/edit forms fetches updated options via AJAX instead of serializing the form into URL params and reloading the page. Falls back to full reload for tag/condition triggers.
- **Redundant CSV export removed** — deleted the `/browse/export` server-side route and the duplicate `↓ CSV` button from browse.html; client-side `RecordTable._export()` is the single export path.
- **record_table.js cache buster** — bumped from `v=3` to `v=4` on browse, home, query_builder, and queries pages.

## 2026-09-12

### Home page restructured into 4 sections

- **Overview** — dashboard metrics + thresholds moved to top section
- **Needs your attention** — Overdue Records (renamed from "Overdue" for clarity), Todos (new card with overdue/today count), Journal (new card with first-line preview)
- **Quick add** — Capture card + single/multi preset chips
- **Today** — today's records table
- **Removed** — Record Types card from home page (sidebar covers it); "Today's digest" link from Capture card

### Daily Digest fully removed

- **Deleted** `daily.html`, `icons/daily.html`, `tests/test_digest.py`, `daily_digest()` + `_digest_sample()` + `_digest_todo_dict()` from `ptos_service.py`, `/daily` route + `more_menu_items` entry from `ptos_web.py`, `--daily` arg + `run_daily` handler from `ptos_cli.py`, sidebar link + `g w` shortcut + help overlay entry + tab map from `base.html`
- **New service functions** — `get_todo_summary_counts()` returns `(overdue_count, due_today_count)` without loading full todo dicts; `get_journal_preview()` returns first line of today's journal entry (or None)

### Security: eval whitelist and Zip Slip protection

- **Derived-field eval whitelist** (`ptos.py` `compute_derived()`): the date-aware `eval()` branch now validates the fully-substituted expression against a whitelist regex before evaluation. Only digits, arithmetic/comparison operators, and the identifiers `today`, `date`, `timedelta`, `.days` are allowed. Malicious expressions like `__class__`, `__import__()`, or attribute chains are rejected (field silently resolves to `None`). Also substitutes record field values into the expression before checking, matching the behavior of the non-date branch.
- **Zip Slip protection** (`ptos.py` `restore_data()` and `restore_config()`): both functions now validate every ZIP member path before extraction, confirming it resolves inside the temp directory. ZIPs containing `../` traversal or absolute paths are rejected outright with no files extracted.

### Grouped desktop sidebar with keyboard shortcuts

- **4 labeled section groups** — desktop sidebar now organized into **Log** (Home, Add Record, Todo, Journal, Notes, Types), **Find** (Search, Due List, Browse), **Track** (Queries, Board, Habits, Calendar, Thresholds), **Setup** (Query Builder, Schema Builder, Log Editor, Lint, Backup, Settings). Sections collapsible with chevron indicator, state persisted to localStorage.
- **Keyboard shortcut badges** — every sidebar link displays its shortcut key (`H`, `A`, `T`, `G O`, etc.) in a subtle monospace badge. Single-key shortcuts for core pages, `G X` chords for secondary pages.
- **New shortcuts** — `F` → Search (single-key), `G O` → Board, `G M` → Habits, `G Y` → Calendar, `G R` → Thresholds, `G X` → Record Types (all `G` chords).
- **Bug fix** — 5 dead uppercase NAV entries (`g T/B/H/C/D`) were unreachable because the handler lowercases all keys; replaced with working lowercase versions (`g o/m/y/r`).

## 2026-09-11

### Per-type log files (`log_group` in schema)

- **New `log_group` config key** (`schema.toml`): types can now set `log_group = "name"` in their `[type.X]` section to route records to a separate file: `records/<name>/<year>.log` instead of the default `records/<year>.log`. Types without `log_group` behave exactly as before — zero migration, zero risk to existing data. Multiple types can share a log group (e.g. two CRM types both using `log_group = "crm"`).
- **`_resolve_record_path()` helper** (`ptos.py`): new function that parses `type=` from a record line and looks up `log_group` in schema. Called from `append_record()`, `run_set()` year-cross, and `lint_records()` error file tracking.
- **`append_record()` routes by type** (`ptos.py`): records of a type with `log_group` set are written to `records/<group>/<year>.log`; all others go to `records/<year>.log` as before.
- **`get_log_files()` walks subdirectories** (`ptos.py`): discovers `.log` files one level deep — both flat files in `records/` and files in immediate subdirectories. Returns relative paths from `RECORDS_DIR` (e.g. `2026.log`, `followup/2026.log`).
- **Year-skip optimization preserved** (`ptos.py`): `scan_records()` and `find_records_with_location()` now use `os.path.basename(fname)[:4]` for year detection, so the early-skip optimization works correctly with both flat files and `group/2026.log` subdirectory paths.
- **Year-cross moves** (`ptos.py`, `ptos_service.py`): `run_set()` and `edit_record()` now route moved records to the correct type-specific file when a date change crosses a year boundary.
- **`--file` flag accepts subdirectory paths** (`ptos.py`): the CLI `--file` validation now allows relative paths with `/` separators (e.g. `--file followup/2026.log`), rejecting only absolute paths and `..` traversal.
- **Schema Builder preserves `log_group`** (`ptos_web.py`): `_build_schema_dict()` now preserves unknown top-level keys in `[type.X]` sections, including `log_group`, so it survives a Schema Builder save cycle.
- **`--migrate-log-group TYPE` CLI command** (`ptos_cli.py`): explicit one-time migration command that finds every `type=TYPE` line across `records/*.log`, removes it from the source file, and appends to `records/<group>/<year>.log`. Uses `append_record()` (the same proven write path as `--add`) for reliable atomic writes to subdirectories. Requires `log_group` to be set in schema. Does not run automatically.
- **Browse page JS fix** (`browse.html`): the file year-extraction logic now uses the last path component, so `followup/2026.log` correctly resolves to year `2026`.
- **Tests** (`test_log_group.py`): 24 new tests covering `_resolve_record_path`, `append_record` routing, `get_log_files` subdirectory discovery, year-skip with nested paths, year-cross moves, `--file` with subdirectory paths, `lint_records` error file tracking, `edit_record` year-cross in service layer, and `--migrate-log-group` migration.

---

## 2026-09-10

### Schema Builder: fix field type metadata loss on save + unknown-key preservation

- **JS boot code** (`schema_builder.html`): the Schema Builder now loads `is_datetime` and `is_bool` flags from the existing `type` string (e.g. `type = "datetime"`) when loading field definitions. Previously only `is_int` was loaded, so string/datetime/bool fields lost their type metadata on the first save.
- **Python `_build_schema_dict`** (`ptos_web.py`): the field serializer now handles `is_datetime` and `is_bool` flags, and always writes `fd["type"]` (defaulting to `"string"`) so no field type is ever silently erased. Previously a string field without options produced an empty `{}` dict on save.
- **Unknown-key preservation** (`schema_builder.html`, `ptos_web.py`): both the JS boot code and the Python serializer now preserve any unknown keys in `[fields.X]`, `[type.X.fields.Y]`, `[shared.X]`, and `[global_fields.X]` sections. This ensures properties like `derived`, `multi`, `labels`, and any future additions survive a Schema Builder save cycle.

### queries.toml data-loss fixes (merge-based writes)

- **Merge-based `save_queries_full()`** (`ptos_service.py`): the Query Builder's save-all function now reads the existing `queries.toml` first and merges incoming data on top. When a section parameter is `None` (not passed), existing entries for that section are preserved — fixing the critical bug where deleting a single query/metric/dashboard via the QB UI would wipe all boards, habits, calendars, and due configs. Unknown fields within each entry (e.g. `toggleable` on habits, `match_field` on boards) are preserved from the existing TOML even when the QB UI doesn't send them.
- **`match_field` round-trips through QB** (`ptos_web.py`): `query_builder_get` now passes `match_field` in the boards dict to the template, so boards with cross-column match highlighting survive a QB save-all.
- **Habit `toggleable` preserved** (`query_builder.html`): the QB JS boot code now loads `toggleable` from the server-side habit config, so habits with `toggleable = false` don't silently revert to the default.
- **Coverage gap banner** (`query_builder.html`): a yellow info banner appears at the top of the Query Builder when `queries.toml` contains sections that the QB doesn't manage (e.g. `pivot`, `count`, `trend` added via CLI or direct edit). The banner lists the unknown sections and notes they're preserved but not editable in the QB.
- **Tests** (`test_dashboards.py`): 6 new `TestMergeBehavior` tests covering board/habit/calendar preservation with `None` params, `match_field` round-trip, unknown field preservation, and the delete-doesn't-wipe-boards scenario.

### Schema Builder UX improvements

- **Inline field metadata** (`schema_builder.html`): the standalone "Field Metadata" section has been removed. Each field row now shows its metadata inline — Type dropdown (string/int/datetime), Unit input, Aggregatable checkbox, Dimension checkbox — below the options area. Metadata is global by field name, so the same field (e.g. `amount`) across multiple types shares the same metadata. When editing metadata in one type, all other types using that field see the updated values.
- **Unified Type dropdown** (`schema_builder.html`): the "Number field" checkbox has been replaced with a Type dropdown (string/int/datetime) that sets both the per-type `is_int` flag and the global `field_meta[fname].type` simultaneously.
- **Cross-type badge** (`schema_builder.html`): field names that appear in other types show an "Also in: income, transfer" badge next to the field name, making it clear that metadata changes are shared.
- **Auto-populated metadata** (`schema_builder.html`): when creating a field with a name that already has metadata defined (e.g., `amount` in expense type, then adding `amount` to income), the metadata controls show pre-filled values from the shared global dict — no manual setup needed.
- **Tooltips on advanced checkboxes** (`schema_builder.html`): Number field, Linkable, Aggregatable, and Dimension checkboxes now have `title` attributes explaining what each option does.
- **Required fields merged into field rows** (`schema_builder.html`): the separate "Required fields" chip section has been removed. Each field row now has a "Req" checkbox in its header — toggling it adds/removes the field from `ts.required`.
- **Better empty states** (`schema_builder.html`): collapsed sections now show helpful explanatory text when empty — Tags, Derived Fields, Global Fields, Shared Definitions.
- **Save message improved** (`schema_builder.html`): the "✔ Saved — restart Flask to reload schema in all sessions" message is now a green "✔ Schema saved" banner that auto-hides after 3 seconds.
- **Live record line preview** (`schema_builder.html`): a monospace preview box below the type name shows what a record of the current type would look like, updating live as fields are added/removed.
- **Add Type: inline input replaces prompt()** (`schema_builder.html`): clicking "+ Add Type" now shows an inline text input in the type chip bar instead of a browser `prompt()` dialog.
- **Add Field: inline row replaces prompt() chain** (`schema_builder.html`): clicking "+ Add Field" now inserts a temporary editing row with a focused name input, type dropdown, and Req checkbox. Parent dependency and shared definition conversion are available as buttons on existing field rows.
- **`convertToParentField` / `convertToSharedField`** (`schema_builder.html`): new functions that convert a plain field to a parent-dependent or shared-definition field.
- **Tests** (`test_schema_builder.py`): updated `TestSchemaBuilderCollapsible` (6 sections after removing Required and Field Metadata), renamed `test_add_field_offers_shared_prompt` to `test_add_field_offers_shared_conversion`.

---

## 2026-09-09

### Record Types management page

- **`/types` page** (`web_templates/types.html`, `ptos_web.py`): new dedicated page for creating, editing, and deleting record types. Horizontal scrollable chip bar for type selection, inline field editor with drag-and-drop reordering via shared `drag.js`, option chips with drag-and-drop, live record line preview, inline name validation. Edit mode pre-fills fields from existing type definition. Delete shows record count with warning and confirmation prompt.
- **`rename_type()` / `replace_type_fields()`** (`ptos.py`): engine functions for type renaming and field replacement, used by the types page.
- **`create_type_from_form()` / `get_type_record_count()`** (`ptos_service.py`): service functions that handle form-based type creation (with optional rename) and record count queries.
- **"Create new type…" on convert page** (`edit.html`): the target type `<select>` on the convert page now has a "+ Create new type…" option at the bottom. Selecting it redirects to `/types/new` with the source note and a `return_to` back to the convert page. After type creation, the redirect injects `target_type=<name>` so the new type is pre-selected on return.
- **`types_post` return_to injection** (`ptos_web.py`): when `return_to` is a convert page URL and a new type was created, `target_type=<name>` is appended so the convert page pre-selects the new type.
- **Inline new-type-card removed from `edit.html`**: the "Create & Convert" card on the convert page has been replaced by the dedicated `/types` page. The `doCreateAndConvert` JS function and card HTML are removed; `_convert_render_kwargs` no longer calls `suggest_new_type`.
- **Nav links**: "Types" in sidebar (`base.html`), "Record Types" card with "+ New type" link on home page (`home.html`), "Don't see your type? Create one" link on add page (`add.html`), orange types icon (`icons/types.html`).

### Fix create-and-convert dead end when type already exists

- **`create_and_convert`** (`ptos_service.py`): if the target type already exists (e.g. from a prior failed attempt where the type was created but conversion failed), creation is now skipped and conversion proceeds directly — the user is no longer stuck with "Type already exists". Also accepts `kv_overrides` and forwards them to `convert_record` so form field values reach the conversion step.
- **`edit_post`** (`ptos_web.py`): passes `kv_overrides=ov` to `create_and_convert` so user-entered field values are available during conversion.
- **`edit_post`** (`ptos_web.py`): when `create_and_convert` fails with "Convert blocked" (missing required fields), redirects to the conversion page (`/edit?convert=1&target_type=NAME`) instead of showing an error — the type was already created, so the conversion page can render its fields and let the user fill them in manually.

### Fix create-and-convert failing on pre-existing schema issues

- **`add_type` / `add_type_field`** (`ptos.py`): validation via `validate_schema_structure` previously checked the **entire** schema — a pre-existing issue in any type (e.g. missing field definitions) would block adding a new type or field. Now only validates issues mentioning the new type name, so pre-existing problems don't gate new type creation.
- **`doCreateAndConvert` JS** (`edit.html`): on server error, the handler did `window.location.reload()` which discarded the error message. Now parses the response HTML for the `.msg` element and shows it in an alert so users see why the operation failed.
- **Schema data fix** (`schema.toml` in user data): added missing `[type.mgm.fields.coupon_code]` and `[type.mgm.fields.issued_to]` definitions that caused `validate_schema_structure` to fail.

### Fix create-and-convert silently losing fields

- **`create_type_from_suggestion`** (`ptos_service.py`): the `except (SystemExit, Exception): pass` around `add_type_field` was silently swallowing errors — if any field failed to add, the type was left partially created with no indication to the user. Now re-raises as `PTOSError` so the entire create-and-convert operation fails atomically with a clear error message.
- **Error display** (`ptos_web.py`): the `edit_post` catch block for `create_and_convert` was passing `error=str(e)` but `_render_edit` expects `msg=`/`msg_type=` — the error went into `**extra` and was discarded. Fixed to `msg=str(e), msg_type="error"` so users actually see why the operation failed.

## 2026-09-08

### Bare word tag scraping in convert note scrubber

- **Field scraper** (`ptos_service.py`, `scrape_convert_fields`): after the existing `@tag`/`+tag`/`#tag` detection, bare words matching known tag option values are now also scraped as tags — but only when the word is the **last token** of the note **and** preceded by a connector/preposition (`for`, `with`, `on`, `in`, `at`, `to`, `of`, etc.). This catches the natural pattern "spent 200 on **snacks**" without false positives in the middle of a note. Bare-word-scraped tags are **prefill only** — they are NOT added to `strip_spans`, so the note keeps the word (the user may have meant it as prose, not an explicit tag). Only explicit `@tag`/`+tag`/`#tag` tokens get stripped. The connector check uses `_CONNECTOR_WORDS`. Words already matched by the option-value scraper are excluded. Early-return gate also loosened: the scraper now runs when the schema has tags defined even if no field/required/conditions are defined. 2 new tests: `test_bare_word_tag_after_connector` and `test_bare_word_tag_no_connector_no_match`.

### New-type suggestion fixes (cross-check, editable form, safe non-interactive)

- **Cross-check** (`ptos_service.py`): `suggest_new_type()` now calls `suggest_convert_type(note, use_history=True, schema=schema)` before offering a new type. If the convert guesser scores ≥50%, the new-type suggestion is suppressed — the existing type is a plausible match. The `schema` parameter was added to `suggest_convert_type()` so it can use the caller's schema (test-isolated) instead of always reading from `ptos.get_schema()`. Threshold is tunable (spec says 30% starting point, raised to 50% to match the convert gate).
- **Editable form** (`edit.html`): the static "Suggested: purchase — amount (int)" card is now an editable form: text input for type name, rows per field with name/type dropdown/required checkbox/remove button, "+ Add field" button. JS handler collects edited values and sends `new_type_name` + `new_type_fields` JSON to the server. Server-side `edit_post` reads the submitted form data instead of re-running `suggest_new_type()`.
- **CLI prompts** (`ptos_cli.py`): after showing the suggestion, prompts `Type name [suggested]:` (accept empty to keep), then per-field `Keep field 'name' (type)? [Y/n]`, then the existing `Create type and convert? [y/N]`. Non-interactive still skips with a message (Issue 3 from spec).
- **Tests**: 117 convert tests pass. All 1377 tests pass.

### Habits: click-to-toggle day on calendar heatmap

- **Service** (`ptos_service.py`): new `toggle_habit_day(habit_name, date_str)` — if no record exists for the given date+habit, appends one (built from the habit's configured filters); if a record exists, deletes it. Returns `{action, date, present, streak, days_done}`. Rejects future dates. Record line is constructed from the habit's filter `key=value` pairs (not the config key), so `["habit.med"]` with `filters = ["type=habit", "name=meditation"]` correctly writes `name=meditation`.
- **Toggleable config** — optional `toggleable` boolean key in `[habit.*]` (default `true`). Non-toggleable habits (e.g. auto-logged `type=pomodoro`) show date numbers but are not clickable. `toggle_habit_day()` raises `PTOSError` for non-toggleable habits. `get_habit_data()` returns `toggleable` in the result dict. `save_queries_full()` preserves the key on round-trip. Starter config: `["habit.pomodoro"]` has `toggleable = false`.
- **Route** (`ptos_web.py`): `POST /api/habit/toggle` accepts `{habit_name, date}`, returns `{ok, action, date, present, streak, days_done}`. Query Builder load/save round-trips `toggleable`.
- **Template** (`habits.html`): calendar cells now show **visible date numbers** (28×28px cells with day number text) instead of tiny 13×13px blank squares. Each cell gets `data-date`, `data-habit`, `data-present` attributes and a conditional `clickable` class (only when `h.toggleable`). CSS hover effect (scale 1.15x). JS click handler POSTs to `/api/habit/toggle`, toggles `.on` class, and updates the streak badge and stats text in-place (no page reload). Future dates are not clickable. `today_date` ISO string passed from route for client-side date comparison.
- **Tests** (`tests/test_habits.py`): 14 new tests in `TestHabitToggle` — add, remove, unconfigured error, future date error, invalid date error, streak update, double-toggle idempotency, web route (add + missing fields + unconfigured), toggleable default true, toggleable false in data, non-toggleable rejection (service + web). All 1377 tests pass.

### Daily digest page: interactive records, todos, and captures

- **Records** (`daily.html`): the records section now uses the same `RecordTable` component as Home/Browse — sortable columns, inline edit (✎), convert (⇄), delete (✕), and bulk operations (checkbox + bulk delete/set). `daily_digest` in `ptos_service.py` now returns full parsed record dicts (`_filepath`, `_lineno`, `_line`) and a `columns` list alongside the existing `records_by_type` summary.
- **Todos**: overdue/due todos render with the same row markup as the Todo page — priority badge (click to change), due badge (click to change), project/context chips, edit (✎) and delete (✕) buttons. Clicking the check circle completes the todo inline. The full edit modal (description, priority, due/threshold dates, recurrence, projects, contexts, id, links) is included.
- **Captures**: each capture row has edit (✎) and delete (✕) buttons linking to the record editor.
- **Shared todo CSS** extracted to `web_static/css/components.css` — todo row styles (`.todo-row`, `.todo-check`, `.todo-pri`, `.todo-body`, `.todo-desc`, `.todo-meta`, `.todo-due-badge`, `.todo-project`, `.todo-context`, `.todo-actions`, `.pomo-row-stop`, `.todo-row.pomo-*`), modal overlay/box/chips CSS, and field-popup CSS. Included via `<link>` in `base.html`, used by `todo.html` and `daily.html`. Reduces `base.html` by ~137 lines.
- **Route** (`ptos_web.py` `daily_view`): now passes `field_types`, `projects`, `contexts`, and `priority_labels` to the template.
- **Tests**: all 1363 tests pass (20 digest tests unchanged — the new return keys are additive).

## 2026-09-07

### Converted field now added on any kept capture (not just new-type path)

- **Bug fix**: `_mark_converted()` was only called inside `create_and_convert()` (the "Create & Convert" new-type suggestion flow). Converting a capture to an **existing** type with `keep=True` (e.g. via the web UI "remove original" unchecked, or CLI `--keep`) left the source capture untouched — no `converted=<type>` field was added, so the same capture could be converted again. Moved the marking logic into `convert_record()` itself: when `keep=True` and the source is a capture, `_mark_converted()` is called after the new record is appended. `create_and_convert()` no longer has its own redundant call.
- **Tests** (`tests/test_convert.py`): 3 new tests in `TestMarkConverted` — `convert_record` with `keep=True` marks captures / non-capture not marked / `keep=False` record deleted (no mark). 4 new tests in `TestConvertDraftStrip` — scraped tags (`@tag`/`+tag`/`#tag`) from the note merge into carried tags of the converted record, stripped from the note, deduplicated, and merged with existing source tags. All 1363 tests pass.

### Web convert "keep source" checkbox fix

- **Bug fix** (`ptos_web.py:3102`): `request.form.get("remove_original", "1")` defaulted to `"1"` when the checkbox was absent (unchecked). HTML checkboxes are absent from form data when unchecked, so the default `"1"` made `keep = "1" != "1"` = `False` — the source was always deleted. Changed to `request.form.get("remove_original") != "1"` so absent (unchecked) yields `keep = True` (source kept).

### Capture card: rename + direct convert button

- **Placeholder rename** (`home.html`): `"Quick note… (Enter to capture)"` → `"Quick record… (Enter to capture)"` — "note" was ambiguous with the `| note` field on records.
- **New "Convert" button** (`home.html`): a ghost-styled button next to "Capture" — when clicked, captures the text via `POST /api/capture`, then immediately redirects to `/edit?convert=1&...` with the new capture pre-loaded. The convert form opens with the type selector and scraped fields (amount, tags, dates) prefilled from the note. User picks the target type, adjusts fields, and clicks "Convert Record".

### Date expression recognition in capture conversion

- **Field scraper** (`scrape_convert_fields` in `ptos_service.py`): now detects date expressions in the capture note — `last week`, `this week`, `last month`, `yesterday`, `today`, `+Nd` (plus N days), and full/abbreviated weekday names — resolves them to ISO dates, adds the result to `fields["date"]`, and includes the matched text in `strip_spans` so the note scrubber removes it. Helper functions `_date_last_week()`, `_date_this_week()`, `_date_last_month()`, `_date_past_weekday(name)`, `_date_next_weekday(name)` implement the date math; `convert_draft` reads `fields["date"]` from the scrape and uses it to override the source record's date (unless `date` is explicitly in `kv_overrides`). Note scrubbing removes the date expression token (e.g. "petrol for scooter rs 200 last week" → note "petrol for scooter", date set to last Monday).
- **Tests** (`tests/test_convert.py`): 9 new tests in `TestScrapeConvertFields` (`test_date_last_week`, `test_date_yesterday`, `test_date_today`, `test_date_today_strips_from_note`, `test_date_plus_days`, `test_date_last_month`, `test_no_date_when_no_expression`) + 2 new tests in `TestConvertDraftStrip` (`test_date_scraped_from_note`, `test_scraped_date_overridden_by_kv`). All 1355 tests pass.

### Auto-suggest new record type from free text

- **Engine/service** (`ptos_service.py`, new section after note scrubbing): `suggest_new_type(note, schema=None)` analyses free text for action words (→ type name: bought→purchase, walked→activity, called→call, cooked→meal, etc.), currency amounts (→ `amount` int field), `@tags` (→ `category` string field with options), duration patterns (→ `duration` int field), and person references via prepositions (→ `person` string field). Returns `{name, fields}` or `None` when the text has no signals or the suggested name already exists in the schema.
- `create_type_from_suggestion(spec)` creates a new record type by calling `ptos.add_type()` then `add_type_field()` for each non-required field; raises `PTOSError` on failure. `create_and_convert(note, filepath, old_line, lineno, target_name, spec, keep, strip_note)` chains type creation + `convert_record(keep=True)` in one step; capture marking with `converted=<target_type>` is handled by `convert_record` itself.
- **CLI** (`ptos_cli.py`): `run_convert()` suggestion fallback — when `suggest_convert_type()` returns empty, calls `suggest_new_type()`. If a suggestion is found, prints it with fields and prompts `Create type and convert? [y/N]` (auto-confirms in non-TTY). On confirm, creates the type then converts all matched records. Prints `Source record kept (marked as converted to <type>).` after each conversion.
- **Web** (`ptos_web.py` + `web_templates/edit.html`): `_convert_render_kwargs()` calls `suggest_new_type()` when convert suggestions are empty or all below 50%, passes `convert_new_type_sug` and `convert_already_converted` (from source kv) to the template. A new amber "Create & Convert" card appears below the CONVERTING card when a suggestion exists, with a button that POSTs `create_and_convert=1`. `edit_post` handles the flag, creates the type via `create_and_convert()`, and redirects on success or re-renders with error. `POST /api/suggest-type` route returns a suggestion for AJAX use. A yellow warning banner appears on the convert page when the source record already has `converted=<type>`.
- **Schema** (`starters/starter_schema.toml`): `[type.capture.fields.converted]` (`string`, optional) added to the capture type so converted captures are trackable.
- **Orphan connector scrubbing** — `strip_scraped_note` now drops single orphan connectors at the boundaries of the remaining text (leading/trailing), not just adjacent pairs. E.g. `"bought coffee for $5"` strip `$5` → `"bought coffee"` (trailing `for` dropped); `"for coffee"` strip `coffee` → `None`.
- **Tests** (`tests/test_convert.py`): 32 new tests in `TestSuggestNewType` — action word inference (12 types), amount extraction (currency/dollar/bare/none), tag extraction, duration extraction, person extraction (for/with/lowercase rejection), edge cases (empty/None/existing type/minimal), multiple signals in one note, `create_type_from_suggestion` (type added + field + options persisted via monkeypatched `CONFIG_DIR`/`SCHEMA_PATH`). 5 new tests in `TestMarkConverted` — `_mark_converted` inserts before `|` / appends without `|` / idempotent / `create_and_convert` keeps source + marks converted / non-capture not marked. Updated `TestStripScrapedNote` — trailing connector now dropped (was kept), +4 orphan edge cases. All 1358 tests pass.

## 2026-09-05

### Todo free-text scraping

- **Engine** (`ptos_todo.py`): new `scrape_todo_text(text, projects, contexts)` function — token-based NLP-like scraper that detects priority words (`high`/`medium`/`low`/`very low` + optional `priority` → A/B/C/D), `due`/`due to` + date with optional time, `scheduled`/`t` + date, bare recurrence words (`daily`/`weekly`/`biweekly`/`monthly`/`bimonthly`/`quarterly`/`yearly` → rec: shorthand), multi-token dates (`next week`/`this friday`), known project/context names (exact match from existing todos, with/without `+`/`@` prefix), and implicit trailing `today`/`tomorrow`/weekday dates (blocked when preceded by a preposition). `due to` only consumes if the date resolves successfully. Connector sweep drops adjacent connector words left behind after extraction. `preprocess_todo_text(text, projects, contexts)` calls the scraper first when lists are provided, then reassembles into todo.txt format and passes through existing `pri:`/`due:`/`t:`/`rec:` resolution.
- **Service** (`ptos_service.py`): `add_todo_line(text)` fetches project/context lists via `get_todo_projects()`/`get_todo_contexts()` and passes them to `preprocess_todo_text` for scraping before adding.
- **CLI** (`ptos_cli.py`): `_handle_todo_add` loads todos/done, extracts project/context lists, passes to `preprocess_todo_text`. Interactive prompt updated to show free-text examples.
- **Web UI** (`web_templates/todo.html`): quick pick chips expanded — Repeat group gains `biweekly` (rec:2w), `bimonthly` (rec:2m), and `quarterly` (rec:3m) buttons; rec autocomplete gains the same three options; help card updated with full recurrence range.
- **Tests** (`tests/test_todo.py`): 47 new tests in `TestScrapeTodoText` — priority (high/medium/low/very low, with/without "priority" word, mid-sentence, absent), due dates (explicit `due`/`due to` with time, this_week, next_month, +Nd, ISO, failed resolve falls back), thresholds (`scheduled`/`t` with 2-token dates and time), recurrence (daily/weekly/monthly/yearly/biweekly/bimonthly/quarterly), multi-token dates (next friday, this week, next month), known project/context (bare and with prefix, unknown stays desc), implicit trailing dates (tomorrow/monday, blocked by prep), connector cleanup, full-sentence integration, and existing prefix syntax preserved. All 1305 tests pass.

### Convert records (another type, with a rule-based type guesser)

- **Engine/service** (`ptos_service.py`, new section after `advance_record`): `convert_draft(old_line, lineno, target_type, kv_overrides, tag_add, tag_del, strip_note=True)` builds a conversion draft — date + note carry, `tag` always carries, **shared schema fields copy, `id`/`links` NEVER copy** (no cross-link rewiring), blank-string overrides remove a field, missing required target fields reported as `missing_required`; `convert_record(...)` appends the new line then deletes the source (`keep=True` keeps it), refuses while required fields are unfilled, validates the filepath, and invalidates the history cache. Same-type and unknown-type targets raise `PTOSError`.
- **Rule-based offline type suggestion** (`suggest_convert_type(text)`): scores every schema type by vocabulary word hits (type name + per-type option values incl. nested parent dicts + `[type.*.tags]` option words; stopwords filtered; +0.35 per match from the type's cached history vocabulary for scored candidates); returns `[{type, score, pct}]` sorted, `pct` = share of the top score, empty when nothing matches. Deterministic and **advisory only** — the caller always chooses/confirms.
- **Field scraper** (`scrape_convert_fields(note, rtype)`): currency/prefixed number (`rs`/`inr`/`$`/`€`/`£`/`₹`) or bare number → the target's `amount` field; tokens exactly equal to a schema option value (unambiguous only; flattens nested parent dicts like `domain→category`) → that field; `@tag`/`+tag`/`#tag` → tag list; plus conservative `history_defaults` (most common past option value, only when it's a still-valid option and the text didn't fill the field). Returns `strip_spans` (sorted character spans of every lifted token) for note scrubbing. Purely prefill suggestions, never auto-committed.
- **Note scrubbing** (`strip_scraped_note(note, scrape)`): removes every `strip_spans` span from the note, collapses whitespace, then applies a connector rule — when a removal leaves two adjacent connector words (`for`/`with`/`at`/`on`/`in`/`to`/`of`/`and`/`or`/`the`/`a`/`an`), both are dropped. Returns the reduced note or `None` when empty. Span-based removal is safe for duplicate numbers. `convert_draft` applies scrub by default (`strip_note=True`); explicit note edits and `--keep-note` opt out.
- **CLI** (`ptos_cli.py`): `--convert "WHERE..." TARGET [--set key=value ...] [--keep] [--keep-note] [--all]` — matches records via the same sugar filters as `--set`, converts them (source deleted unless `--keep`), supports `--set` overlays (`key=value`, `key=` clears, `tag+=`/`tag-=`; `id`/`links` rejected), **`--keep-note`** keeps the source note verbatim (default: strip scraped tokens), prints the plan with `missing_required` blockers before the `y/N` confirm, and warns about dangling `type:id` links when deleting a source that has incoming links. **Omit TARGET** to run the guesser: prints the top 5 suggested types, auto-picks the top one when non-TTY. Reuses the `run_set` pick-by-number prompt (`--all` supported). Missing target required fields block with `--set KEY=VALUE` guidance, so nothing is half-written.
- **Web** (`ptos_web.py` + `web_templates/edit.html`): `?convert=1` on the edit view renders a convert screen — target type `<select>` with `· pct%` suggestion markers, amber "CONVERTING X → Y" card, `remove_original` checkbox (checked by default), scrape-prefilled fields with a "Prefilled from the note" line, and a `Convert Record` submit; `edit_post` processes the convert form (fields filled from the form or carried draft) and re-renders with the error message on failure. The textarea shows the scrubbed note (what you see is what you save); clearing the textarea clears the note entirely. Rendering was factored into the shared `_render_edit()` helper (both normal and convert modes). The `⇄` button in `record_table.js` (warn-colored, "Convert to another type") opens it from every record table page (browse/home/query builder/queries); `record_table.js` include bumped to `?v=3`.
- **Tests**: `tests/test_convert.py` (59 tests) — draft rules (missing-required list, overrides fill, same/unknown type rejections, tag carry/add/del, id/links never copy, shared-field copy, blank-removal), convert writes/keeps/deletes + cache invalidation + bad filepath rejection, guesser scoring/determinism/empty, scraper fills + history defaults + strip_spans + currency-preferred amount + nested option flattening, note scrubbing (basic strip, connector rule both-sides drop / single-side keep, empty-returns-None, idempotency, option-field stripped, real-world example), `--keep-note` opt-out, explicit note override wins, blank override clears, and web GET/POST convert incl. prefill-amount-from-source + empty-note-clears.

### Quick capture inbox, pomodoro session logging, and daily digest

- New **`type=capture`** record type for a catch-all quick inbox: `starters/starter_schema.toml` adds it to `[types].allowed` with zero required fields; global `[fields.minutes]` (`int`, non-dimension, aggregatable) added for pomodoro; `starters/starter_queries.toml` ships an `[inbox]` query (`where = "type=capture"`, `time = "all"`) and a `["habit.pomodoro"]` habit (`filters = ["type=pomodoro"]`)
- **Quick capture**: `svc.capture(text, date=, tag=, links=)` writes a `YYYY-MM-DD type=capture | note` record; CLI `--cap TEXT...` (`--date`/`--tag`/`--link` apply); web `POST /api/capture`; the home page gets a **Capture** card above the Quick Add section (Enter or button; success/error message underneath). `capture` type missing → friendly error hinting `ptos --add-type capture`
- **Pomodoro session logging**: `svc.pomodoro_log(task, minutes, date=)` writes `type=pomodoro task=X minutes=N` records, gated by new `[pomodoro] log_sessions` config (default `true`; missing type or disabled → silent no-op `{ok: False, skipped}`); CLI `--pomo-log TASK MINUTES` (`--date` applies); web `POST /api/pomo-log`; the web pomo pill's completion now posts the completed session (nominal `minutes` stored in the pill's localStorage state) when logging is on
- **Daily digest**: `svc.daily_digest(date=)` — pure read of existing data, defaulting to **yesterday** — returns grouped record counts with compact samples, due/overdue todos (threshold-hidden, capped at 60), recent captures, the date's journal preview, and today-presence/streak for configured habits; CLI `--daily [DATE]` (`yesterday` default, `today` or `YYYY-MM-DD` accepted); web `/daily` + `/daily/<date>` with prev/next day nav; sidebar footer link + mobile menu item + `g D` keyboard shortcut (`g d` lowercase stays the Due List)

### AGENTS.md: capture / pomodoro-log / digest coverage
- Documented the capture/pomodoro-log/digest trio (schema, config, service, CLI, web, tests) and the home-page Capture card

---

## 2026-09-04

### Ratio metric: sum-metric operands (Query Builder + fix revenue_percent)

- **Bug fix**: a `ratio` metric whose operands are **sum metrics** (e.g. `ratio = ["total_revenue", "target_revenue"]`) now correctly uses the summed values. Previously the UI could only pick base queries for ratio operands (each resolved as a **record count**), so a "revenue ÷ revenue-target" ratio silently became `count(fitting) ÷ count(target)` — e.g. `revenue_percent` showed **500% (5/1)** instead of the intended **98.2% (₹3,18,200/₹3,24,000)** for July 2026. The engine/service already resolved sum-metric operands to their total (ptos.py `_resolve_ratio_operand`, ptos_service.py `get_metric` `_resolve`); only the editor prevented setting them
- **Query Builder metric editor**: the two ratio operand dropdowns now offer **base queries *and* resolvable (non-derived) metrics**, each labeled with its kind (e.g. `total_revenue (sum)`), so sum-vs-sum ratios like revenue ÷ target are expressible from the UI; the "Metric type" ratio description and operand help text now note that plain queries count records while sum metrics use their summed value
- The workspace `revenue_percent` config was updated to `ratio = ["total_revenue", "target_revenue"]`, verified as `98.2% (318200/324000)` on both web (`get_metric`) and CLI (`run_metric`)
- Tests: `test_metrics.py::TestRunMetric::test_ratio_sum_metrics` locks in sum-metric ratio resolution (318200/324000 → 98.2%)

### Board page uses the shared time-window picker (URL-driven)

- The board page's flat inline `<select>` (which previously wrote `time_window` straight into `queries.toml` via `POST /api/board/time-window`) is replaced with the **shared `_time_picker.html` component** (prefix `brd-`), matching Habits/Thresholds: fixed named windows plus Year/Month/Date/Range picker sub-widgets
- The board's window is now a **URL round-trip view override** (`time`/`custom_time`/`from_date`/`to_date` params, e.g. `/board?board=NAME&time=range&from_date=...`), preserved alongside the existing `?board=` selection; when no params are present it falls back to the board's config `time_window` (set in the Query Builder board editor), which is no longer mutated by the page dropdown
- Removed the legacy `_board_time_options()` (web), the `POST /api/board/time-window` route (web), and `update_board_time_window()` (service, now orphaned); `get_board_data()` gains optional `time`/`from_date`/`to_date` params with precedence `from_date → time → config time_window` and returns the effective window label
- **Bug fix**: the board page's `<select>` id is `brd-time-select` (not `board-time-window`) so it matches the `brd-` prefix that `_time_picker.html`/`time_picker.js` expect — otherwise `getTime()`/`setTime()` return null and the picker silently resets to "Default (per board)" after choosing a month/date
- Tests: `TestGetBoardData` gains `time`-param and `from_date`/`to_date`-range cases plus precedence checks; new `TestBoardRouteTimeWindow` exercises `/board` rendering range/year/month params via the Flask client (including the `brd-time-select` id to lock the prefix convention); the removed `TestUpdateBoardTimeWindow` is deleted

### Board: cross-column match highlight (generic / schema-agnostic)

- New optional `match_field` board config key (e.g. `match_field = "client_code"` on `["board.client_sale_journey"]`) enables **cross-column color highlighting**: records across the board's columns that share the same `match_field` value get the **same color**, provided that value appears in **≥2 distinct columns** (a lone record with no sibling in another column stays uncolored — so a prescription with no fitting shows uncolored)
- **Fully generic**: the engine/service contain zero field/type/schema assumptions — the only field name is whatever a board's `match_field` config supplies; no `match_field` (or a blank one) → feature inactive (`match_field=None`, no colors)
- Implementation: `get_board_data()` computes a `value → color` map over the FULL per-column record set (before `limit` truncation, same as rollups) into the **16-color board palette** (`accent`/`purple`/`teal`/`rose`/`slate`/`warn`/`success`/`error`/`indigo`/`cyan`/`lime`/`amber`/`pink`/`brown`/`navy`/`olive`); each matching record gets `_link_color` + `_link_group` (the matched value); `match_field` returned in board data. **No color overlap** for up to 16 distinct matched codes in one view: colors are assigned by **sorted order over the visible matched set** (`index % 16`), so different codes never share a color (previously the palette widened to 16 but used `hash(value) % 16`, which still collided — e.g. 2 codes `test`/`sb.i56` both mapped to `pink` in the current-month view); colors are deterministic for the same code set; past 16 distinct codes reuse is fundamental
- `board.html`: `hl-{color}` classes (colored left border + light background tint) applied to cards, plus a colored dot + matched-value badge on the card so the grouping reason is visible
- `save_queries_full()` persists `match_field` (like `rollup_field`); Query Builder board editor gains a free-form **Match Field** text input
- CLI parity (`run_board`): prints `match_field: <field>` header and a colored token per matched record so matching is exercised headlessly
- Tests: `TestBoardMatchHighlight` (same-color across columns, lone value uncolored, empty/absent skipped, stable color, matching over full set before limit, distinct groups differ), `match_field` persistence round-trip in `TestSaveQueriesFullBoard`, and CLI output tests in `TestCliBoard`

### Board drag-and-drop: date follows the browsed window

- Dragging a card to another column now stamps the new record with a date that follows the board's **effective display window** instead of always using today: if the effective window (URL `time`/`custom_time`/`from_date`/`to_date` params overriding the board's config `time_window`, same resolution as `get_board_data`) **is the current calendar month** — or no window context is passed (direct callers/tests) — the card is dated **today**; otherwise it keeps the **source record's original `YYYY-MM-DD`**, so an advanced card stays in the period being browsed (e.g. dragging within a `last-quarter` view stamps the source date, not today)
- `advance_record()` gains `board_name`/`win_time`/`win_from`/`win_to` params resolved by a new `_advance_target_date()` helper (URL param precedence, `last-3-months` config special case, default `this-month`); `ptos_web.py::board_advance` passes them from the drag payload; `web_templates/board.html::onDrop` sends the board name + current URL window via a new `_currentWindowParams()` helper — the auto-append path only, the `missing_required` redirect-to-add path is unchanged
- Default behavior unchanged (no window context → today), so existing direct calls keep working
- Tests: `TestAdvanceRecord` gains date-aware cases (no-context→today, current-month→today, past `win_time`/range/config-window→source date)

### Board: Client grid view (row-per-matched-value alignment)

- `/board` gains a **view toggle** (`Kanban` / `Client grid`), shown only when the board sets `match_field`; `?view=kanban` (default) renders the classic drag-and-drop kanban unchanged, `?view=grid` renders a **row-per-client grid** where records sharing a `match_field` value align horizontally across columns so the whole client journey reads left-to-right
- The grid reuses the existing card markup + `hl-{color}` highlight (each row label is the matched value with its color dot, and only matched records are colored the same); one cell per board column holds that client's stacked cards (dashed placeholder when the client has no record there)
- `get_board_data()` returns three **additive** keys that leave the kanban shape untouched: `grid_rows` (ordered `[{value, color, cells:{col_type:[records]}}]` built from the displayed records, sorted by value matching the color order), `unmatched` (`{col_type:[records]}` — lone/missing-value records, rendered as per-column groups below the grid), and `has_matching` (bool)
- `ptos_web.py` `/board` reads/validates `view`; `board.html` `switchView()`/`updateUrl()` preserve `view` alongside `board` + time params; new CSS classes `.bg-grid`/`.bg-table`/`.bg-row`/`.bg-label`/`.bg-cell`/`.bg-placeholder`/`.bg-unmatched*`
- Tests: `TestBoardGrid` (cells stacked preserving per-column order, blank cell when a matched value has no record in a column, lone/missing values into unmatched, no-match_field disables the grid, row sort order), `TestBoardGridView` route checks (`?view=grid` renders grid markup, `?view=kanban` renders kanban, toggle shown only when `match_field` set, view/board params preserved)

### Board: drag-and-drop in the Client grid (same-client-row rule)

- The grid now supports **drag-and-drop** (previously read/edit-only) by reusing the kanban handlers, generalized to also work on the grid's `.bg-cell` (matched) and `.bg-unmatched-lane` (unmatched) drop targets via `_sourceType`/`_dropType`/`_dropEl` helpers
- **Matched cards** (inside a `.bg-row`) can only be dropped into another stage cell **on the same client row** — including the row's empty placeholder cells — so a client's journey advances within itself; dropping on a different client's row is rejected (rows are keyed uniquely by the `match_field` value, so "same row" == "any row with the same matching field"). `_dragData.srcRow` enforces this in `onDragOver`/`onDrop`
- **Unmatched cards** (single-record clients, no row) can be dropped into **any** board column (kanban-style), filling the gap so a lone record can gain a sibling and become a matched client
- Grid cards render `draggable="true"` with the standard drag handlers; `.bg-cell`s and `.bg-unmatched-lane`s render `ondrop`/`ondragover`/`ondragleave` + a `data-col-type`; new `.bg-cell.drag-over`/`.bg-unmatched-lane.drag-over` drop highlights
- Tests: `TestBoardGridView` asserts grid cards are draggable with the standard handlers, cells/lanes are drop targets with `data-col-type`, rows carry the client identity (`data-row`), and the same-row guard JS is present

### Board: advance always keeps the source record's date

- `advance_record()` now **always stamps the new record with the source record's original `YYYY-MM-DD`** — the single simple rule that an advanced card always stays in the period it was dragged from. The window-aware `_advance_target_date()` helper and the `board_name`/`win_time`/`win_from`/`win_to` params were removed from `advance_record`, `board_advance` (web) no longer passes them, and `board.html::onDrop` no longer sends them (along with the now-unused `_currentWindowParams()`)
- This replaces the previous behavior where the new card was dated **today** when the effective display window was the current calendar month (or no window was given) and kept the source date otherwise — a more nuanced but heavier rule
- Tests: `TestAdvanceRecord` collapses the five date-aware cases into one `test_advance_keeps_source_date`; everything else unchanged

## 2026-09-02

### CLI parity: search, links, config, calendar, board (`--backlinks`/`--find`/`--link-ids`/`--config`/`--calendars`/`--board`)

- `--backlinks SUBJECT` — prints every reference to a subject (note base name, `[[bracket]]` target, or `type:id`) grouped by notes/journal/todo/records, via `svc.get_backlinks()`; `--link-ids` lists all `type:id` targets from records/todos/notes; `--find TEXT` mirrors the web universal search (records, journal, todos incl. `done.*.txt`, notes, `template.md` excluded, glob `*`/`?` wildcards + ~160-char snippets)
- `--get-config KEY` / `--set-config KEY VALUE` — dotted config paths (e.g. `todo.priority_labels.A`, `sync.remote_name`, `home.quick_presets`); `true`/`false` read as bool, pure numbers as int/float, missing sections auto-created; reads/writes `ptos.CONFIG_PATH` at call time so the tests' monkeypatching works, and `_invalidate_all()` runs after writes
- `--calendars [NAME]` — ASCII month grid (`.` empty, `1-9` count, `#` 10+) for the global All-records view or a named `[calendar.*]`; `--board [NAME]` prints per-column counts + date/card-title/note lines (capped at 15 per lane) honoring the board's time window and limit
- `--habits` now honors `-t/--time` (incl. `--time weeks` → per-habit weeks)
- 25 new CLI tests (`tests/test_search_cli.py`, `tests/test_config_cli.py`, `tests/test_views_cli.py`); all thin wrappers in `ptos_cli.py`, zero `ptos.py` changes

### Notes CLI (`--notes`) for 1:1 CLI/web parity

- New `--notes ACTION...` entry point in `ptos_cli.py` (`_handle_notes`), a thin wrapper over existing engine/service functions (no new logic in `ptos.py`): `list [PATH]` (browse folders + `.md` files), `template PATH` (resolved new-note template), `new PATH --name N [--content C]` (templates applied, parent template prompts, non-TTY blanks), `read PATH` (content + backlinks summary), `edit PATH` (opens in configured editor, covers `template.md`), `delete PATH [--force]` (warns + confirms when the note has backlinks, refuses on non-TTY without `--force`), `id PATH` (print/generate `ptos-id`)
- Backlink subject is the **file base name** (same key the web backlinks panel uses via breadcrumb label), stable across `--notes id` prepending a ptos-id comment
- Folder create/rename/delete are deliberately **not** CLI actions (`mkdir`/`mv`/`rm` suffice); the path argument must follow the action directly
- 24 new tests in `tests/test_notes_cli.py`; AGENTS.md Notes section documents the CLI and corrects the stale "template.md excluded from listings" claim (`list_dir`/web/CLI all show it — it's only skipped by bracket-scan)

### Habits: default window follows the app-wide "this month"

- The default view is now the **app-wide `this-month` window** (same as every other page), so `/habits` no longer surprises by defaulting to ~12 weeks back; the streak badge is **decoupled from the display window** and always counts over the habit's configured `weeks` (default 12) ending today, so a long streak shows fully even under a one-month view
- Dropdown: "This month (default)" (empty value) + new **"Per-habit weeks"** option (`?time=weeks`) that restores the old per-habit `weeks` window; cache key for the default is now `habit:{name}:tm:` (shared with explicit `tm`), `weeks` config repurposed as streak-history span
- 3 new tests (`test_default_window_is_this_month`, `test_streak_independent_of_display_window`, `test_weeks_code_uses_per_habit_window`); weeks-window assertions moved to explicit `time="weeks"` calls

### Habits: calendar-style month blocks + time-window dropdown

- Heatmap is now rendered as **per-month calendar blocks** — each month is its own bordered block with a "July 2026" name header, an M–T–W–T–F–S–S weekday row, and weeks as rows; leading blanks align the 1st under its weekday, trailing blanks pad each month to full weeks, today is outlined (`.habit-cell.today`), and a `range_label` caption ("Aug 11 – Sep 2, 2026") replaces the generic "last N weeks" text; legend gains a Today swatch
- Grid presence per day is boolean; future days past today are never rendered; giant windows (e.g. "All time") are capped at 260 columns by trimming whole weeks from the front
- **Time-window dropdown** (`_habit_time_options()`): This/Last month, quarter, year, All time, custom `[cycles]`, and Month/Date-range pickers — reused from the shared `_time_picker.html` component (prefix `hab-`), round-tripping `time`/`custom_time`/`from_date`/`to_date` URL params like `/thresholds`; tiny windows (today/yesterday/this,last week) excluded since they don't fit a week grid
- `get_habit_data()` accepts `time`/`from_date`/`to_date` (resolved via `_resolve_time`/`parse_from_to`; `time="weeks"` for the per-habit window), returns per-month `months` blocks, and its cache key is per habit + window (`habit:{name}:{time}:{from}:{to}`), still invalidated on any record write
- **`--habits [NAME]` CLI command** — `run_habits()` in `ptos_cli.py` prints the same per-month calendar blocks in text (`#` present, `.` miss, `^` today) with a streak/days-done/range header per habit; `--habits NAME` filters to one habit, unknown names exit with a friendly message, no habits configured prints the config hint
- 12 new tests (`TestHabitWindow`, `TestHabitMonths`, `TestHabitCli`); habit test dates made year-robust (`_write_records` no longer hardcodes 2026)

## 2026-09-01

### Browse: group-by / sort-by dimension fields

- Group by / Sort by dropdowns on `/browse` are populated with **dimension fields only** (fields flagged `dimension = false` and int fields excluded; `date`/`day`/`month`/`year` always included), the same rule `api_type_fields` uses
- Cross-type (no type selected) view uses a server-side global dimension union; selecting a single type immediately narrows the dropdowns to that type's dimensions so fields from other types never appear
- Cache-busted `filter_builder.js?v=2` + service worker cache bump to `ptos-v3` so stale cached JS can't silently revert the behavior

### Record dates & Todo Overdue

- Record forms (add/edit) accept past, present, and future dates — the HTML `max` cap that blocked future dates was removed (the backend never restricted dates)
- Todo Overdue section in the timeline grouping is **collapsed by default** (still toggleable via the section header)

### Filter expressions: spaced operators + missing-field semantics

- `_tok_where` now collapses spaced `field op value` token triples, so `tag != snacks` parses identically to `tag!=snacks` and `NOT (tag=snacks)` (previously the spaced form was silently dropped)
- `!=` / `!~` now match records **missing the field entirely** (NaN-like, equal to `NOT (field=x)`); `=` and ordered comparisons remain `False` for missing fields
- 14 regression tests added (`TestSpacedOperators`, `TestNotEqualsMissingKey` in `tests/test_filters.py`); AGENTS.md documents the filter expression syntax

## 2026-08-31

### Kernel boundary: promote internal helpers to public (Phase 1)

- Promoted `_filters_to_expr` → `filters_to_expr`, `_journal_path` → `journal_path`, `_note_id_of` → `note_id_of` in `ptos.py`; old underscore names kept as thin internal aliases for one release
- Updated external call sites: `ptos_cli.py` (filters/note-id), `ptos_web.py` (journal path — the one direct web→ptos call), `ptos_service.py` (filters/note-id wrappers)
- This is step one of the kernel-boundary containment (see `ptos-kernel-boundary-audit.md`): pure, side-effect-free helpers may be called directly; side-effecting operations will route through `ptos_service.py` in later phases
- No behavior change — full suite green retained

## 2026-08-28

### Dashboard grouping UX + rename/order

- Rename the **ungrouped** section: dashboard editor gets a ✎ on the ungrouped box → sets `ungrouped_label = "..."` in `[dashboards.NAME]`; Home and CLI render it as that section's header. Works on flat (no named groups) and grouped dashboards
- **Reorder groups** by dragging a group's ⠿ grip onto another group box; the saved TOML order drives Home and CLI section order
- Quick-add preset count is configurable: `[home] quick_presets` in `config.toml` (default **10**) controls how many most-used presets show on Home and Add Record (rest under "Show all")

### Dashboard metric grouping

- Dashboards can now organize metrics into labeled groups on Home via an optional `groups = { "Name" = ["metric1", "metric2"] }` key in `[dashboards.NAME]` (`queries.toml`); `metrics` stays the flat union, so old dashboards are untouched
- `get_dashboard()` returns an ordered `groups` list — ungrouped leftovers first (headerless), then each group in definition order; falls back to `None` when no groups configured (exact old behavior)
- Home page renders each group under a small uppercase `.stat-group-label` header with its own stat-card grid; highlights (`c-{color}`) still apply per metric
- Query Builder dashboard editor: drag chips **between** group boxes (`General (ungrouped)` + one box per group), with `+ New group`, per-group rename (✎) and remove (×)
- CLI: `--add-dashboard NAME --dash-group GROUP:M1,M2 GROUP:M2,M3` seeds groups (members auto-merged into `metrics`); `run_dashboard()` prints bold group headers
- Highlight picker falls back to flattening `groups` when `metrics` is empty; Share Schema preserves `groups` (filtering members to included queries/metrics)
- Tests: 13 in `tests/test_dashboards.py` + 2 in `test_export.py` + 3 CLI group tests

### Drag-and-drop highlight colors

- Settings page Highlights card now has a **color palette row** — 8 labeled swatches filled with their actual color + a dashed "⊗ clear" swatch
- **Drag a swatch onto a metric chip** to assign its color (chips show a dashed outline on drag-over); drag "⊗ clear" to remove
- Click-to-cycle kept as a mobile/touch fallback (native HTML5 DnD doesn't work on touch)
- `saveSettings()` unchanged — still reads `data-color` per chip

### Dashboard highlight colors expanded

- **8 colors** — added `purple`, `teal`, `rose`, `slate` to the existing `accent`/`warn`/`success`/`error`
- Settings page chip picker and home page stat cards support all 8
- CLI `--highlight` flag validates the full 8-color set; ANSI mappings updated
- Threshold colors unchanged (they remain semantic: ok/warning/over/met)

### Settings save button at top

- Save Settings button moved to the top of the page below the title (no more scrolling)

### Notes as link targets

- Notes can now be link targets via `<!-- ptos-id: XXXXX -->` on line 1 (opt-in, never auto-generated)
- `ensure_note_id(rel_path)` — generates and persists an id when a note is deliberately made a link target
- `resolve_link("note:X")` — walks `NOTES_DIR`, matches first-line `ptos-id` comment, returns note location
- `list_link_ids()` — third loop over notes, collects `note:XXXXX` targets for autocomplete/dedup
- `check_dangling_links()` — duplicate id detection for notes alongside records/todos
- `delete_note_entry()` — service layer checks for backlinks before deleting; returns `needs_confirm` with warning details
- Web: **"Link to this note"** button on edit view — calls `ensure_note_id()`, copies `note:X` to clipboard
- Web: **delete confirmation flow** — two-step: check backlinks → confirm → force delete
- CLI: `--retro-id note` — assigns an id to an existing note via `--search TEXT`
- 15 new tests covering all engine functions

### Notes File Explorer

- **Replaced fixed two-level notes** (`category/slug.md`) with arbitrary filesystem browsing — folders can nest to any depth, files are user-named
- **File explorer UI** (`/notes`) — folder/file listing with breadcrumbs, New Folder/New File buttons, inline rename, delete with confirmation; `template.md` shown in folder listings (editable)
- **Template resolution** — each folder may contain a `template.md`; new files inherit the nearest ancestor's template via `find_parent_template()` / `resolve_new_file_template()`
- **Concept tags** (`[[Target]]`) — existing bracket-linking infrastructure (`_iter_link_matches`, `get_link_candidates`, `get_backlinks`, `attachBracketAutocomplete`) now scans notes via `os.walk` (no separate concept-tag API needed)
- **Engine** — 9 new functions: `_safe_path`, `_validate_name`, `list_dir`, `create_folder`, `create_file`, `rename_note`, `delete_note_entry`, `find_parent_template`, `resolve_new_file_template`
- **PTOSError** moved from `ptos_service.py` to `ptos.py` (engine defines its own exceptions)
- **Old CRUD functions removed** — `list_note_categories`, `list_notes`, `read_note`, `create_note`, `save_note`, `delete_note`, `get_note_path` removed from engine and service layer
- **Search** — universal search scans notes via `os.walk` + `_glob_match`; results link to edit view with `rel_path`
- **Old templates deleted** — `notes_list.html`, `notes_category.html` replaced by `notes.html` (browse) + `notes_edit.html` (editor)
- **Backlinks panel** — `_blItemHref`/`_blItemText` updated to handle `rel_path` (with `category`/`slug` fallback)
- **42 new tests** for engine functions (safe path, validate name, list dir, create folder/file, rename, delete, template resolution)

---

## 2026-08-27

### Dashboard highlights

- **Color-coded dashboard entries** — highlight specific metrics on the home page dashboard and CLI dashboard with colored stat cards
- **Config** — `[dashboard.highlights.DASHBOARD]` in `config.toml`, maps metric names to colors (`accent`=blue, `warn`=orange, `success`=green, `error`=red); stored in config (UI concern), not queries.toml
- **Settings page** — compact clickable chips per dashboard; click to cycle colors (none → blue → orange → green → red → none); each metric independently colored
- **Home page** — stat cards render with colored background and white text via `.c-accent`/`.c-warn`/`.c-success`/`.c-error` CSS classes
- **CLI** — `run_dashboard()` reads highlights from config, applies bold ANSI colors; `run_metric()` accepts `color`/`reset` params
- **CLI flag** — `--add-dashboard NAME --metrics M1 M2 --highlight M1:accent M2:warn` saves highlights to config.toml
- **CSS** — added `.c-success` (green) and `.c-error` (red) modifier classes alongside existing `.c-accent`/`.c-warn`

### Stock tracking (schema change)

- **Replaced `stock` type** with `stock_unit` (serialized hearing aids: category, model, serial, status, date_sold) and `stock_txn` (movements: category, model, qty, serial)
- **Battery thresholds** — queries/metrics/thresholds for battery sizes 10, 13, 312, 675 (min direction, all-time, reorder point 5 units)

---

## 2026-08-15

### Thresholds — budget warnings

- **New `/thresholds` page** — progress bars comparing a computed metric against a target, with color-coded status (ok / warning / over / met)
- **Config** — `[threshold.NAME]` in `queries.toml`: `metric` (query or metric name), `agg` (`sum`/`count`), `sum_field`, `value` (literal or another metric/query name for dynamic targets), `direction` (`min`/`max`), `time`
- **Status logic** — `max`: warning ≥80%, over ≥100%; `min`: warning <50%, met ≥100%
- **Engine** — `get_thresholds()` reads config; `_resolve_value()` resolves metric/query refs; `get_threshold_status()` evaluates one threshold; `get_all_threshold_status()` evaluates all; `get_matching_thresholds(record)` checks a record against thresholds
- **CLI** — `--thresholds` flag prints a formatted table with values, targets, and status
- **Add-form integration** — debounced POST to `/api/thresholds/match` shows live threshold match bars above the form
- **Post-save preview** — add-form threshold bars show what the bar will look like after saving (client-side computation using `agg`/`sum_field` from the API response)
- **Home dashboard widget** — compact threshold card on home page; uses the dashboard's selected time window for threshold evaluation
- **Thresholds page time picker** — full time window dropdown (today, this week, this month, specific year/month/date, date range) using the shared `_time_picker.html` partial
- **Query Builder** — Thresholds tab with full editor (metric, agg, sum_field, value, direction, time); round-trips through `save_queries_full(raw_thresholds=...)`
- **Home threshold selection** — `[home] thresholds` list in `config.toml` to pick which thresholds show on the home page; Settings page checkbox list to configure; empty = show all
- **Edit-form threshold preview** — ported from Add form to Edit form; uses replacement math (`previewRaw = m.raw - oldAmount + newAmount`) for sum-type thresholds; count-type shows conservative `m.raw` (known limitation: no before/after match comparison)
- **Query Builder bugfix** — "Custom number…" input now shows on first paint for new thresholds
- **Nav** — links in desktop sidebar and mobile more menu, keyboard shortcut `G T`, icon in `web_templates/icons/thresholds.html`
- **Tests** — `tests/test_thresholds.py`: config load, metric/query resolution, status logic for all direction/pct combos, matching, save round-trip, preserves queries/metrics

### Bug fixes

- **Query Builder delete** — fixed `NameError: _normalise_query_for_write` on query/metric/dashboard delete
- **Query Builder threshold filtering** — threshold entries no longer appear in the queries list
- **Search autocomplete** — `+project` and `@context` tokens now correctly filter to project/context (not text search)
- **Project rail scroll** — added fade gradient hint on horizontal project list when content overflows

---

## 2026-08-10

### Links hardening

- **`generate_unique_id()`** — collision-safe ID generator (checks `list_link_ids()`, retries up to 5 attempts, `sys.exit` on failure). Every tool-chosen ID now goes through this (append_record_id, append_todo_id, `--retro-id`, `--add --link`)
- **`--add id=X` duplicate check** — hand-typed IDs validated against `list_link_ids()` before save; `sys.exit` on collision
- **`apply_set` validation** — `--set id=X` routes through uniqueness check; `--set links=X` routes through resolve+dangling-warning
- **`backlink_refs()` warnings** — record delete, `--todo-done`, `--todo-delete`, `--todo-done-delete` all print "N entries link to type:id — they will become dangling" when the target has incoming links
- **`--add ... --link TARGET`** — creates record with generated `id=` + `links=TARGET`; warns (saves anyway) if target doesn't resolve
- **`remove_type()` awareness** — prints a message when removing a type that existing records use ("N existing records use type 'X'; they are not modified but will fail schema validation")
- **Tests** — `tests/test_links.py` expanded: generate_unique_id collision/retry, `--add id=` duplicate rejection, `apply_set` id/links validation, `run_set` delete warning, todo done/delete/done-delete warnings, remove_type awareness message

### Bug fixes

- **Preset note** — `_strip_and_validate_record` returns `(record, note, err)` tuple; `_resolve_multi_preset`/`_resolve_preset_records` pass note through; `api_preset_add` applies per-record notes from presets with `multi` flag
- **Schema Builder shared fields** — `addField()` prompts "Add to shared definitions?" when adding a field to a type; creates `{use:"shared.NAME"}` for shared fields; preserves existing shared fields when editing type fields that reference them

---

## 2026-08-10

### Habit tracker (`/habits` heatmap + streak)

- **New `type=habit`** — added to `[types].allowed` + `[type.habit]` in starter schema (and live user schema), `required = ["name"]` with `name` options. A habit is just a record: `2026-08-10 type=habit name=meditation` — no new write path, logging reuses `append_record`/presets
- **`/habits` page** — one card per configured habit: current streak badge, GitHub-style contribution grid (weeks as columns, 7 day-rows, filled = present), and "X of Y days" summary. Grid presence is boolean — logging twice in a day still counts as one present cell. Empty state shows the config snippet. Nav link in sidebar next to Board (`icons/habits.html`)
- **Config** — `["habit.NAME"]` tables in `queries.toml` (quoted dotted key form, same as boards — the bare `[habit.NAME]` nested-table form does NOT load): `filters` (any valid `field=value` list, same syntax `find_records_with_location` takes), `weeks` (default 12). Existing types work too: `filters = ["type=exercise"]` tracks "did I exercise today"
- **Streak rule** — walks back from today, or yesterday if today isn't logged yet ("today isn't over yet" — a missed morning doesn't zero your streak until the day actually passes)
- **Caching** — `get_habit_data` cached per habit under `habit:{name}`; `_invalidate_history_cache()` now also pops `habit:` keys, so all 7 existing record-write invalidation paths cover habits with zero new call sites
- **Query Builder** — new "Habits" tab (name, space-separated `field=value` filters, weeks), round-tripping through `save_queries_full(raw_habits=...)` which validates a non-empty filters list
- **Tests** — `test_habits.py`: consecutive/gap/today-missing streak rules, double-log single present, days-done totals, cache invalidation on `append_record`, no-rescan on repeat call, unconfigured name raises `PTOSError`

---

## 2026-08-07

### Cache history/conditional suggestions

- **`get_history_suggestions(rtype, context_record)`** now splits into a cached scan-and-aggregate step (`_build_history_suggestions`, key `history:{rtype}`) and a cheap per-call context filter (`_apply_context_filter`). The full-file `scan_records(date.min, date.max)` no longer runs on every add/edit page load or cascade parent-field change — only on the first call after any invalidation. `context_record` is deliberately excluded from the cache key so `filtered_tags` still varies per request
- **`get_conditional_suggestions(rtype, field, value)`** (behind `/api/field_suggest/<rtype>/<field>/<value>`) is now fully cached per `(rtype, field, value)` under key `condsug:{rtype}:{field}:{value}` — the live AJAX cascade fill no longer does a fresh full scan per selection
- **Invalidation** — new `_invalidate_history_cache()` pops every `history:`/`condsug:` key after any record write: `append_record`, `edit_record`, `delete_record`, `advance_record`, `bulk_delete`, `bulk_set`, and `save_schema`. Correctness over precision: all types invalidated on any write, avoiding the "missed one condsug key" stale-suggestion bug class
- **Zero behavior change** — no scan-window lookback bound (scan stays unbounded); suggestions returned are identical, this is purely a performance fix
- **Tests** — `test_history_cache.py`: no-rescan on repeat call (scan call-counter), per-mutator invalidation for all seven write paths, condsug cache-hit identical dict, context-filter variance across context records, bulk invalidate-all

---

## 2026-08-07

### Time-proximity reminders for `due_time`

- **Independent `_reminder_loop`** — a new background thread fires a "Todo due soon" notification once when a todo's `due_time` is within `remind_before_minutes` of arriving. Runs on its own timer, decoupled from the due-today `notify_interval`, so a tight window can't slip past between two slow polls
- **Config** — `[todo] remind_before_minutes` (0 = disabled, the default; no thread started) and `[todo] reminder_check_interval` (default 2 min, clamped server-side to ≤ `remind_before_minutes`). Both editable in Settings → Todo; restart required, same as `notify_interval`
- **Scans all open todos with a `due_time`**, not just today's — a task due tomorrow at 00:10 is caught once inside the window. Already-past `due_time` and done tasks are skipped; fires once per `(line_no, due, due_time)` (in-memory dedup, same caveat as the due-today set), so editing `due_time` re-arms it
- **Web notification via SSE** — `_reminder_loop` now also broadcasts a `todo-reminder` SSE event (task dict `{line_no, description, priority, due, due_time, mins_until}`) so the browser shows a toast + "Todo due soon" Notification, alongside the OS toast and a `[reminder]` console trace. Live-only, deliberately not added to the `_pending_notifications` replay cache (avoids the hardcoded `todo-due` replay type and the housekeeping `clear()` race)
- **Startup note** — `_start_reminder_thread()` prints a note when `remind_before_minutes < notify_interval`, flagging the missed-window scenario that the independent loop is designed to fix
- **`_housekeeping_loop` untouched** — due-today behavior is exactly as before
- **Tests** — `test_reminder.py`: window firing, too-early/past/done/no-time skipped, tomorrow-caught, dedup-key on edited time, config clamping, thread-start gating, SSE `todo-reminder` payload shape

---

## 2026-08-05

### Schema-driven linkable fields + backlinks panel

- **`linkable` schema flag** — field metadata now supports `linkable = true` (same shape as `aggregatable`), marking a field as backlink-searchable. Scanned across `[fields.*]`, `[global_fields.*]`, and per-type `[type.*.fields.*]` via `ptos.get_linkable_fields()`. Starter + live schema ship `project` and `context` as linkable, preserving the previous behavior exactly
- **Hardcoded regex removed** — `/api/link-candidates` no longer hardcodes `project|context`; it derives the field list from `get_linkable_fields()` at request time. Marking any field `linkable = true` makes it link-candidate + backlink-searchable with zero code changes
- **Backlinks panel** — new read-only "Linked mentions" panel showing every reference to a subject (case-insensitive exact match) across notes, journal, todo, and records, each with a short snippet and click-through link:
  - Notes view (`notes.html`) — keyed on the note title
  - Journal view (`journal.html`) — one expandable section per `[[link]]` found inside the journal entry
- **Shared scan helper** — `ptos_service._iter_link_matches()` walks notes/journal/todo/records once; `get_link_candidates(q)` (unique candidates) and `get_backlinks(subject)` (locations) both build on it, so they can't drift out of sync
- **Schema Builder** — `linkable` checkbox added next to `aggregatable` in Field Metadata, Global Fields, and per-type field rows; persisted by `_build_schema_dict()`
- **Tests** — `test_backlinks.py` (case-insensitive match, linkable vs non-linkable field regression, starter upgrade-safety, todo `+project`/`@context`, no-references, snippet at file boundaries) and `test_link_candidates.py` (custom linkable field picked up, non-linkable excluded). Conftest now clears the engine cache after copying starter configs so tests never read stale schema

---

## 2026-07-31

### Board column rollups

- **Per-lane rollups** — board columns can now show `sum` / `avg` / `count` over an aggregatable field (e.g. `amount`). Config keys `rollup_field` + `rollup_op` (default `count`) in `[board.NAME]`; rollups computed over the full matched record set before the card limit truncates the display, skipping non-numeric values. Columns whose type lacks the field show count only
- **Rollup validation on save** — `save_queries_full()` persists `rollup_field`/`rollup_op` and rejects a field that isn't `aggregatable = true` in schema or applies to none of the board's column types
- **Mixed-type boards** — `/api/board/field-overlap` returns `aggregatable_all` (aggregatable fields on any column type), so the Query Builder Rollup Field dropdown works for boards mixing types with different fields
- **Query Builder round-trip** — `/query-builder` boards payload now includes `rollup_field`/`rollup_op`, so saved rollup settings survive page reloads and Save All
- **Template formatting** — board lane headers render `rollup_fmt(v)` / `avg {{ rollup_avg_fmt(v) }}` / `count N`; `/board` route passes formatters from `ptos.fmt`/`fmt_avg`
- **README** — documented rollup config and behavior in the Board (Kanban) section

---

## 2026-07-13

### Android — git migration, code/data split

- **`setup_ptos_android.sh`** — rewritten: code installs to `$HOME/ptos` (Termux native home) via `git clone`; data lives in `$HOME/storage/shared/ptos-data` (shared storage, Syncthing-visible). Auto-installs git via `pkg` if missing. Removed zip download and `.version` SHA tracking.
- **`start_ptos_android.sh`** — update block replaced: zip download + `PRESERVED` blocklist replaced with `git fetch; git pull --ff-only`. No data-clobber risk — code and data are now cleanly separated.
- **`.ptos_home` bootstrap** — Android setup writes `.ptos_home` to point code at data dir, reusing the existing mechanism already supported by `ptos.py`.
- **Sync scoping** — `ptos_sync.py`'s `run_sync()` now correctly syncs only data dir by construction (no code files in `BASE_DIR`), without any `ptos_sync.py` changes.

### Sync — rclone bisync for OneDrive

- **`ptos_sync.py`** — new module: `SyncResult` dataclass, platform detection (windows/linux/termux), rclone bisync command builder, concurrency guard with `threading.Lock`, first-run `--resync` safety (`resynced` config flag), conflict parsing from rclone output, mtime-based change detection via `.sync_state`
- **Sync auto-disable** — `get_sync_config()` returns `enabled: false` when rclone is not found (Linux) or platform is Windows (no-op, native OneDrive app)
- **Web UI** — new Sync card in Settings: enabled toggle, remote name/path, folder checkboxes, status dot (idle/running/ok/conflict/error), Sync Now and Force Resync buttons, conflict list
- **Sidebar sync badge** — colored dot with pulse animation during sync, updated via SSE `sync-status` events
- **`_housekeeping_loop`** — renamed from `_todo_notify_loop`; piggybacks sync every ~6th tick
- **Startup and manual sync** — one-shot async sync on launch; `POST /sync/run` and `GET /sync/status` endpoints
- **`starter_config.toml`** — added `[sync]` section (default off)
- **`.gitignore`** — added `.sync_state`, `.sync.log`
- **Auto-disable without rclone** — sync enabled in config is overridden to off when `_which("rclone")` returns None (non-Windows)
- **Back of house** — renamed `_todo_notify_loop` → `_housekeeping_loop` in `ptos_web.py`; added sync wrappers to `ptos_service.py`

### Path separation — `.ptos_home` bootstrap

- **`.ptos_home` bootstrap file** — new mechanism to persist `PTOS_HOME` without an env var. PTOS reads `{script_dir}/.ptos_home` on every launch; written automatically by `--init`. Priority: env var > `.ptos_home` > data next to code.
- **`SCRIPT_DIR` constant** — `ptos.py` now tracks the script directory separately from `BASE_DIR`. Starters, `.version`, and `.git` are resolved relative to `SCRIPT_DIR`; data directories (`records/`, `config/`, `journal/`, `todo/`) relative to `BASE_DIR`. This enables clean code/data separation.
- **`ptos_todo.py`** — no longer duplicates path resolution; imports `BASE_DIR`, `TODO_DIR`, `TODO_PATH`, `DONE_PATH` from `ptos.py`.
- **Backup defaults** — `BACKUP_FOLDERS` now includes `journal` and `todo`.
- **`.gitignore`** — cleaned up for code-only repo (removed data directory entries).
- **Deleted** `scripts/` and `tasks/` directories (unused).

## 2026-03-28

### Robustness — crash fixes

- **Safe parse in analysis** — added `safe_parse_line()` helper; all analysis functions (`group_results`, `pivot_results`, `show_fields`, `render_summary`, `_render_single_table`, `render_table`, `export_csv`) now skip malformed lines instead of crashing
- **`--add` bad argument** — `ptos --add typeexpense` (missing `=`) now shows a friendly error instead of a raw `ValueError`
- **TOML parse errors** — syntax errors in any config file now show a clear message with the file path instead of a raw Python traceback
- **Editor not found** — `--edit` and `--lint --fix` now catch `FileNotFoundError` and tell you how to fix it
- **Schema structure errors** — missing `[types] allowed` in schema.toml now exits with a clear message; invalid type now lists the valid types
- **Query field errors** — `where` not a string, or `trend` not an integer in queries.toml, both exit with a clear message naming the query and the problem

### Usability improvements

- **Save prompt** — `--add` interactive save changed from `(Y/n)` (Enter = save) to `(y/N)` (Enter = cancel) to prevent accidental saves
- **Empty preset list** — `ptos -p` with no presets defined now shows a helpful hint instead of a blank list
- **Invalid `--time` keyword** — error now prints the full valid keyword table inline instead of saying "run --help"
- **`--lint` summary** — output now starts with `Checked N record(s) across M type(s) [type:count ...]`
- **`--where` typo warning** — empty results now warn if a filter field name doesn't exist in any record
- **`--lint --fix`** — new flag: after linting, opens each log file containing errors in the configured editor
- **`--due` name display** — column header now reflects whether `name` or the key field is being shown
- **`--export` for grouped output** — `--group` + `--export` now exports a proper grouped CSV with count and total columns
- **`--export` for pivot output** — `--pivot` + `--export` now exports a proper pivot CSV with all columns and row totals
- **`--trend` with custom date range** — `--from`/`--to` + `--trend N` now divides the custom range into N equal slices

### Documentation

- **README** — added Short flag column to all CLI reference tables
- **README** — added `exports/` to folder structure diagram
- **README** — added `--sum-field` section with examples
- **README** — added Automatic backups section
- **README** — added preset aliases section
- **README** — added multi-record presets section
- **README** — updated `--export` section to cover grouped and pivot export
- **README** — updated `--trend` entry to mention `--from`/`--to` support
- **README** — added `--lint --fix` to Utilities table
- **CHANGELOG.md** — this file, created

---

## Earlier (pre-session baseline)

### Core engine
- Single-file Python CLI (`ptos.py`) with no dependencies beyond stdlib
- Append-only plain-text log format: `YYYY-MM-DD key=value ... | note`
- `--add` interactive and inline modes with schema-driven validation
- `--preset` quick-add with field overrides, alias, and multi-record support
- `--query` named queries, metrics (ratio/avg/sum/max/min), dashboards
- `--group`, `--pivot`, `--trend`, `--due`, `--table`, `--sort`, `--select`
- `--export` CSV to `exports/` with auto-naming
- `--sum-field` to target a specific numeric field
- `--lint` two-pass validation (anatomy + schema)
- `--fields` discovery report with suggested group/pivot commands
- `--journal` daily journal from template
- `--edit` shortcut to open any workspace file
- `--init` idempotent workspace setup
- `_backup_file()` before every write operation
- Indian number formatting for ₹ currency
- `PTOS_HOME` environment variable support
- Full short-flag aliases for all major flags
- Custom billing cycles in config.toml
- `--from`/`--to` for arbitrary date ranges
- `--save` to persist any CLI filter as a named query
- `--save-preset` to persist any add as a preset
- Fix: restore 69 CSS rules dropped by the duplicate-rule cleanup (d-flex, gap-*, due badges, hover/active states, calculator panel, popup chips); lower CSS token and inline-style baselines.
