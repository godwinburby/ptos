# PTOS — Plain Text Operating System

[![tests](https://github.com/godwinburby/ptos/actions/workflows/tests.yml/badge.svg)](https://github.com/godwinburby/ptos/actions/workflows/tests.yml)

> **New to PTOS?** See [README_START_HERE.md](README_START_HERE.md) for a plain-English overview.

> Log it. Query it. Own it.

Record and analyse life, work, and finance events using structured plain-text logs.
No database. No cloud. You own the data completely.

In the web interface, **Pages** are your Markdown notes; built-in screens keep
their names, such as Todos and Habits.

---

## Table of Contents

### Getting Started
- [What it is](#what-it-is)
- [Requirements](#requirements)
- [Installation & Setup Scripts](#installation--setup-scripts)
- [Folder structure after init](#folder-structure-after-init)
- [Anatomy of a record](#anatomy-of-a-record)

### Web Interface (Primary)
- [Web Interface](#web-interface)
- [Pages reference](#pages-reference)
- [Schema Builder](#schema-builder)
- [Record Types](#record-types)
- [Query Builder](#query-builder)
- [Settings](#settings)
- [Search](#search)
- [Backup & Restore](#backup--restore)

### Configuration
- [Configuration](#configuration)
- [Adding a new record type](#adding-a-new-record-type)
- [Per-type log files](#per-type-log-files-log_group)
- [Unit labels in schema](#unit-labels-in-schema)
- [Queries reference](#queries-reference)
- [Presets reference](#presets-reference)

### Data Safety
- [Atomic Operations](#atomic-operations)
- [Doctor Command](#doctor-command)
- [Sharing and sync](#sharing-and-sync)
  - [Sync (Syncthing)](#sync-syncthing)
  - [Git](#git)
  - [Conflict Resolution](#conflict-resolution)
- [Ignore patterns](#ignore-patterns)

### Advanced — CLI Reference
- [Quick start (CLI)](#quick-start-cli)
- [CLI reference](#cli-reference)
- [Time windows](#time-windows)
- [Filter expressions](#filter-expressions)
- [Table view](#table-view)
- [Derived fields](#derived-fields)
- [Trend analysis](#trend-analysis)
- [Due list](#due-list)
- [Exporting to CSV](#exporting-to-csv)
- [Summing a specific field](#summing-a-specific-field)
- [Reading from a specific file](#reading-from-a-specific-file)
- [Selecting output fields](#selecting-output-fields)
- [Analysis examples](#analysis-examples)
- [Validation](#validation)
- [Journal (CLI)](#journal-cli)

### Deployment
- [Server deployment (PythonAnywhere)](#server-deployment)

---

## What it is

Every event you record becomes one line in a plain-text `.log` file:

```
2026-03-10 type=expense domain=self category=food amount=120 tag=restaurant note="lunch with team"
2026-03-10 type=expense domain=self category=transport amount=90 tag=auto
2026-03-10 type=exercise activity=walk duration=30 tag=morning
```

Fields become dimensions for grouping and filtering. Numeric fields become measures for summing and averaging. All rules about what fields exist and what values they accept live in `schema.toml` — the engine has no domain logic of its own.

The web app is the primary interface. The CLI is the engine underneath — available for scripting, automation, and power use.

---

## Requirements

- Python 3.11+ (uses `tomllib` from the standard library)
- Works on Windows, Linux, macOS, Android (Termux)

### Web UI

```bash
python -m venv .venv
# activate it: .venv\Scripts\activate (Windows) — source .venv/bin/activate (Linux/macOS)
pip install -r requirements.txt
```

### CLI only

No install needed for reading, querying and adding records. `pip install tomli-w` enables the commands that write TOML (`--set-config`, `--set-name`, presets, schema edits).

---

## Installation & Setup Scripts

**One script per platform — download once, use for first-time setup AND daily launch.**

### Windows

```powershell
curl -O https://raw.githubusercontent.com/godwinburby/ptos/main/run_ptos.bat
run_ptos.bat
```

Or just download and double-click [`run_ptos.bat`](https://raw.githubusercontent.com/godwinburby/ptos/main/run_ptos.bat). The `.bat` refreshes `run_ptos.ps1` on every launch (falling back to the saved copy when offline), then hands off to it — PowerShell ships by default on Windows 7+.

### Linux / macOS

```bash
curl -O https://raw.githubusercontent.com/godwinburby/ptos/main/run_ptos_linux.sh
bash run_ptos_linux.sh
```

Auto-installs Python and Git if missing (detects apt, dnf, pacman, or zypper).

### Android / Termux

```bash
curl -O https://raw.githubusercontent.com/godwinburby/ptos/main/run_ptos_android.sh
bash run_ptos_android.sh
```

Auto-installs Python and Git via `pkg` if missing.

### First run

The script handles everything on first launch:

1. Checks Python (3.11+) — auto-installs via winget/apt/dnf/pacman/zypper/pkg
2. Installs Git if missing
3. Clones PTOS from GitHub
4. Installs Flask and tomli-w via pip
5. Runs `ptos --init` — creates config, records, journal, and starter files
6. Prompts for your name and writes it to `config.toml`
7. Starts the web server

Multi-device sync is **Syncthing**, which you install and run yourself on each
device — PTOS never installs or starts it (see
[Sharing and sync](#sharing-and-sync)).

On Android, code goes to `~/ptos` (Termux home), data to `~/storage/shared/ptos-data`.
On Windows/Linux, data lives in a sibling directory (`~/ptos-data`) — outside the repo and away from OneDrive.

### Daily use

Run the **same script** — it checks for updates and launches the server:

| Platform | Command |
|----------|---------|
| Windows | `run_ptos.bat` |
| Linux / macOS | `bash run_ptos_linux.sh` |
| Android/Termux | `bash run_ptos_android.sh` |

Safe to re-run anytime — setup steps are skipped once done. Every launch checks GitHub for new commits and pulls them automatically (bounded to a few seconds; when offline it prints a note and continues with your local version).

### Alternative — git clone directly

If you already have git and prefer to manage things yourself:

```bash
git clone https://github.com/godwinburby/ptos.git
cd ptos
python ptos.py --init     # create config/ and starter files
python ptos_web.py        # start the web server
```

`--init` is safe to re-run — it will never overwrite existing config files.

To move data out of the repo (recommended for sync), use:

```bash
python ptos.py --set-home ~/ptos-data
```

---

## Folder structure after init

```
~/                                    # (or C:\Users\you)
├── ptos/                            # Code (git repo)
│   ├── ptos.py                      # Core engine
│   ├── ptos_cli.py                  # CLI argument parser
│   ├── ptos_service.py              # Service layer (web UI + CLI)
│   ├── ptos_web.py                  # Web UI (Flask)
│   ├── ptos_todo.py                 # Todo module
│   ├── desktop_app.py               # Native desktop wrapper
│   ├── .ptos_home                   # Points to ../ptos-data
│   ├── starters/                    # Default configs shipped with project
│   ├── tests/                       # pytest test suite
│   ├── web_templates/               # Jinja2 HTML templates
│   └── web_static/                  # CSS, JS, icons, PWA manifest
│
└── ptos-data/                       # Data (synced via Syncthing, outside OneDrive)
    ├── config/                      # User config (created by --init)
    │   ├── config.toml
    │   ├── schema.toml
    │   ├── queries.toml
    │   └── presets.toml
    ├── records/                     # Log files (YYYY.log)
    ├── exports/                     # CSV exports (created on demand)
    ├── todo/                        # Todo files (todo.txt, done.txt, done.YYYY.txt)
    ├── journal/                     # Markdown journal entries
    ├── notes/                       # Markdown notes by category
    └── .stignore                    # Syncthing ignore rules (transient files)

ptos-backups/                        # ZIP backups (sibling to ptos-data, outside sync scope)
```

On Android, data lives in `~/storage/shared/ptos-data` instead.

---

## Anatomy of a record

Every record follows this exact structure:

```
2026-03-11  type=expense  domain=self category=food amount=120  tag=restaurant  note="lunch with team"
──────────  ────────────  ──────────────────────────────────────  ─────────────  ────────────────────────
date        type          fields                                  tag(s)         note
```

| Part | Required | Description |
|------|----------|-------------|
| date | yes | `YYYY-MM-DD` — always first |
| type | yes | what kind of event — always second |
| fields | yes | `key=value` pairs defined by schema for this type |
| tag | recommended | freeform labels for cross-cutting queries — `tag=auto tag=bus` |
| note | recommended | human context in the trailing `note="…"` that fields cannot capture |

Records may also carry two schema-free tokens: `id=<id>` (a unique link target) and
`links=type:id,type:id` (links to other entries) — see
[Cross-record Links](#cross-record-links-typeid).

A record missing a tag or note is valid but weak — Lint will warn you.
A record missing a date or type is broken — Lint will error.

**One rule matters more than the rest:** keys and the token values `type`/`tag`/`id`/`links`
are single tokens, so a `tag` cannot contain a space — write `tag=Big_Bazaar`, not
`tag=Big Bazaar`. Every schema field value *may* contain a space: it is wrapped in quotes,
e.g. `merchant="Big Bazaar"` or `category="Big Bazaar"`. The app shows every value exactly
as stored, so `ptos --migrate-format` decodes underscores back to spaces in every non-tag
schema value and in the schema's own option values (`source=money_received` becomes
`source="money received"`).

[FORMAT.md](FORMAT.md) is the complete specification of that line: the grammar, every
key, values and schema types, the note, the full table of what does *not* work, and how
to read and write the files with `grep`, `awk`, or your own parser — no PTOS required.
It also carries the format's stability promise.

---

## Web Interface

`ptos_web.py` is a mobile-first Flask web app — the primary interface for all
day-to-day use. It shares all data and logic with the CLI through `ptos_service.py`.

The web app uses a service layer (`ptos_service.py`) between the Flask
frontend (`ptos_web.py`) and the core engine (`ptos.py`). This layer handles
record CRUD, bulk operations, dashboard orchestration, and structured API
responses for the web UI.

### Starting the web app

```bash
python ptos_web.py
```

Then open `http://localhost:5000` in your browser. For mobile access, use your
device's local IP (e.g. `http://192.168.1.x:5000`). The Android/Termux start script
opens the browser automatically — on whatever port `[server] port` is set to
(default `5000`).

Responses are gzipped when the browser asks for it (text, JSON, JS, SVG — a
typical page drops from ~136 KB to ~28 KB); loopback requests skip compression
since it buys nothing on the phone's own connection. Static assets are served
with a one-year immutable cache, and the cache-busting version is a hash of
everything under `web_static/`, so editing or adding an asset gets a fresh URL
automatically — no manual bump. Templates are re-checked for changes on every
render only when you ask for it:

```bash
ptos --set-config server.templates_auto_reload true
```

Leave it off (the default) for day-to-day use — template auto-reload costs about
140 ms per page load. A restart is needed either way after editing Python.

### Sync and change detection

PTOS reads the data folder and never writes to it behind your back, but it does
notice when *something else* changes it. Every few seconds (and on each page
load) the server stats the files it caches — record logs and the config TOMLs —
and drops the caches a changed file feeds. A record edited on another device
and synced in therefore shows up in the UI without restarting the server.

```bash
ptos --set-config server.external_check_seconds 0   # disable the check
```

Backups use the same idea: each full backup records the size and modification
time of everything it captured, so the next run can tell exactly what changed
(including a synced edit that arrived with an old timestamp).

The Add/Edit form's history suggestions (tags, past values, cascade defaults)
work the same way: writing a record of that type refreshes them immediately,
and a synced or hand-edited file is picked up within
`[cache] suggestion_ttl_seconds` (default `300`, `0` keeps them until restart).
One pass over the recent history builds the tags, past field values, option
defaults and cascade co-occurrence together, and the lookback is bounded by
`[history] window_months` (default `24` months; `0` scans everything).

```bash
ptos --set-config cache.suggestion_ttl_seconds 60
ptos --set-config history.window_months 12
```

### Files

| File | Purpose |
|------|---------|
| `ptos_web.py` | Flask application |
| `ptos_service.py` | Service layer — shared data access for web and CLI |
| `web_templates/` | HTML templates |

---

## Pages reference

### Home

The home page is a **markdown note** (`notes/Home.md` by default) you can edit
like any other note: prose renders with the usual markdown pipeline (including
live `{{tokens}}` such as `{{greeting}}`), and each fenced ```` ```ptos ````
block is a live widget (dashboard, thresholds, due list, todos, capture,
quick-add presets, today's records). The first visit creates the note for you;
any note's editor has a **Make this my home** action, and **Settings → Home**
has **Reset home to default** (the old note is kept as a timestamped backup).
Set `page = "Home.md"` (or another note path) under `[home]` in `config.toml`;
clearing it falls back to the built-in widget view.

Dashboard stats (first 4 metrics from the configured dashboard), overdue due-list
summary (up to 5 rows), quick-add preset buttons, and today's records. A dropdown
lets you switch between dashboards. The default dashboard is set in `config.toml`
under `[dashboard] default`.

Features:
- Personalized greeting with user name (live `{{tokens}}` in the note body)
- **Quick Capture** — text input to instantly log a `type=capture` record (Enter or button). A **Convert** button next to it captures the text and immediately opens the convert form to pick a target type
- Dashboard selector dropdown
- A **Time window** widget (add it from Numbers and charts in the widget gallery) applies presets or a custom year/month/date/range to every time-aware widget in the Markdown preview, including dashboard items and thresholds. Affected widgets show the inherited window, and a page can have one picker. `time = "@home"` is also available for widgets that should follow the Home context.
- Quick-add preset chips and multi-record preset buttons
- Overdue items with heat indicators (hot / warm / cool)
- Today's records table with inline edit/delete
- **Table column sorting** — click headers to sort
- Editable note source — reorder, retitle, add prose or widgets from the note editor or Blocks mode

<img src="images/ptos_home.png" width="260" alt="PTOS Home dashboard with metrics, Quick Add presets, and multi-presets">

### + Add Record

Schema-driven add form. Select a record type and all required and optional fields
appear automatically. Features:

- Dropdowns for fields with defined options
- Conditional fields that appear/disappear based on other field values
- Numeric fields with unit labels (e.g. `₹`, `min`)
- Tag checkboxes plus a custom tags field
- Preset loading — pick a preset from a dropdown to pre-fill the form
- Save as Preset — fill the form, click Save as Preset, name it, done
- Frequent presets — most-used presets shown at the top with a "show all" toggle
- Multi-record presets — add a group of related records in one tap
- History-based defaults — most common values for option fields are pre-selected
- Cascade suggestions — picking a field value (e.g. `source=mgm`) suggests the
  most common co-occurring values for related fields. Purely history-driven — no
  config needed. PTOS scans past records of the same type that share the chosen
  value and pre-selects the most frequent value for every other option field.
- Log Editor inline validation — the editor highlights parse errors as you type
  without needing to save first

<img src="images/ptos_presets.png" width="260" alt="Add Record screen showing preset chips and record type tiles"> <img src="images/ptos_add_record.png" width="260" alt="Add Record form with domain, category, amount fields and tag chips">

### Browse

Filter, search, and group records. Features:
- Type selector and time window (presets + specific year/month/date/range)
- **Chip-based filter builder** with active filter display
- Free-text expression filter (full boolean syntax: `AND`, `OR`, `NOT`, parentheses)
- Free-text search with debounced auto-search (supports glob wildcards: `*` and `?`)
- Group by field
- Sort by field
- Specific log file selection
- **Bulk operations** — multi-select rows, bulk edit/delete
- **Table column sorting** — click headers to sort
- Inline edit and delete for each result row
- **Save as Query dialog** for naming queries
- Export current results to CSV

<img src="images/ptos_browse.png" width="260" alt="Browse screen with type chips, active filter chips, and query preview">

### Queries

Run any named query, metric, or dashboard from `queries.toml`. Choose a query from
the list, optionally override the time window, and run. Results render inline:
records as a table, groups as a summary, metrics as a value, dashboards as a card grid.
Group, trend and pivot results can render as inline SVG charts (bar, horizontal bar,
line, stacked) — a **Chart | Table** toggle appears whenever the saved query sets
`chart`, and markdown embeds honor a `chart = "…"` override.

<img src="images/ptos_queries.png" width="260" alt="Queries screen showing expense query results with totals and record table">

### Due

Overdue record list with heat indicators (hot / warm / cool) based on days since
last contact. Days threshold can be adjusted on the page.

### Journal

Daily markdown journal editor. Opens today's journal. Navigate to previous or future
dates; forward navigation is blocked past today. Creates a new entry from template
for dates with no file — the default daily template asks for an intention, a
three-item checklist of priorities, a Remember checklist, an optional project
progress note, and an optional evening reflection, so the entry records exactly
what you wrote that day.
Autosaves after 2.5 seconds of inactivity. Saves with a `.bak` backup
automatically.

### Search

Universal search across records, journal entries, todos, and notes. Type a query in the
topbar search field and press Enter or click the magnifying glass. Results are
grouped by category — click any result to jump directly to it. Supports glob
wildcards (`*` and `?`) for pattern matching. Searches record values, journal
file names, todo descriptions, and note content. Type `[[bracket]]` links anywhere
to create cross-references — search picks them up automatically.

### Notes

Markdown notes with a file-explorer interface. Notes live in `notes/` and can
be organized into folders of any depth — no forced naming conventions. Each
folder may contain a `template.md` that is applied to new files created in it.

Features:
- Arbitrary folder nesting — create any structure you need
- New Folder / New File / Rename / Delete with confirmation dialogs
- **Review pages** in the New Page dialog — Weekly, Monthly, Quarterly and Yearly
  reviews create `notes/Reviews/<period>.md` (`2026-W50`, `2026-12`, `2026-Q4`,
  `2026`) from `templates/<kind>_review.md` (falling back to the bundled starter),
  ready to edit like any other note. `ptos --notes review <kind>` creates the same
  page from the CLI.
- Note names display without the `.md` extension (links still use the real file)
- Rename accepts the name with or without `.md` — it never doubles the extension
- Renaming a note updates any favorites and project note links that pointed at it
- Template resolution — nearest ancestor `template.md` auto-applies to new files
- Live markdown preview with `[[bracket]]` cross-linking
- Search integration — notes appear in universal search results
- Backlinks panel — see which journal entries, todos, and records reference a note

**Concurrent editing.** Every note and journal save holds an exclusive `.lock`
sidecar and stages through a temp file + rename, and each load hands the
editor a version token (`rev`, a hash of the file's exact bytes). If the file
changes while you have it open — a second tab, an id added from another note,
a change synced in from your other device — your save is **rejected instead
of overwriting**: a banner offers **Reload**, **Save mine as a copy**, or
**Overwrite**. A save that hits HTTP 423 means another writer briefly holds
the lock; the editor retries once on its own, and the CLI prints the same
"… is busy; try again" message.

### Favorites (bookmarks)

Markdown files buried in folders are hard to reach. Favorites lets you
bookmark **any PTOS page** — a deep note, a filtered Browse view, a board,
a journal date — and jump back in one click.

- **★ star button** on every page (topbar on mobile, sidebar header on
  desktop) bookmarks the current URL — path plus query string — after a
  one-word name prompt. Click the filled star again to remove it.
- **Sidebar group** lists all favorites on every page, with the current
  page highlighted; the mobile **More menu** has the same list.
- **`/favorites` page** (shortcut `G F`) manages them: add by name + path,
  rename by clicking the name (inline edit — the path stays a read-only link),
  reorder with ▲▼, remove. Renaming a note behind a favorite repairs the
  bookmark's path automatically.
- Stored as a `[favorites]` section in `config.toml`, one entry per line:

  ```toml
  [favorites]
  items = [
    { name = "Northside clinic note", url = "/notes/edit/clients/northside/clinic.md" },
    { name = "This month expenses", url = "/browse?type=expense&time=tm" },
  ]
  ```

  Saving rewrites **only that block** — comments and formatting in the rest
  of `config.toml` stay byte-identical.

### Embeds (live reports)

Notes and journal entries can embed live widgets from `config/queries.toml`.
Write a fenced code block tagged `ptos` containing TOML:

````markdown
```ptos
name = "expenses_by_category"
title = "Spend by category"
```
````

The markdown preview mounts widgets interactively by default, including
sortable records tables, threshold links, and quick capture. Set `live = false`
when a block should stay read-only:

````markdown
```ptos
view = "records"
time = "td"
live = false
```
````

Omitting `live` has the same behavior as `live = true`. Recognized keys:

| Key | Meaning |
|-----|---------|
| `name` | The query / metric / dashboard / threshold / board / habit / calendar / due / project to show (required) |
| `view` | `records`, `group`, `pivot`, `trend`, `metric`, `dashboard`, `threshold`, `board`, `habit`, `calendar`, `due`, `project`, `capture`, `quick_add`, `quick_add_multi`, or `time_picker`. Omit to infer a saved item from `queries.toml` — its name must exist in exactly one section |
| `time` | Time window (`td`, `tm`, `ty`, `all`, a cycle name, …); for a calendar embed this also picks the month (unless `from_date` is set) |
| `from_date` / `to_date` | Explicit inclusive date range (overrides `time`) |
| `limit` | Truncate a records/group result to N rows, or a due list to N items |
| `title` | Card heading (defaults to `name`) |
| `chart` | Override the saved query's chart for this embed (`bar`, `hbar`, `line`, `stacked`); only valid when the underlying result is a group/trend/pivot |
| `live` | Interactive by default; set `false` to make this embed read-only |

Embeddable kinds and their links back to the full pages:

| `view` | Where the name lives | Card shows | Link |
|--------|----------------------|------------|------|
| `board` | `[board.NAME]` | Lane chips with counts + rollups | `/board?board=NAME` |
| `habit` | `[habit.NAME]` | Streak + mini month heat grid | `/habits` |
| `calendar` | `[calendar.NAME]` (or `__all__` for every record) | Mini month grid with `type · value1 · value2` labels inside each day cell (`display_fields` picks the values), plus a per-day detail list under the grid (date + each record's full label/note + a **Browse →** link for that day) | `/calendar` |
| `due` | `[due.NAME]` (`default` = the default due view) | Overdue strip with heat dots | `/due` |
| `project` | `[project.NAME]` | Drift / stall / todo / record stat card | `/projects` |
| `time_picker` | Markdown block | Page-wide time-window selector in Markdown preview | Home or the current note/journal preview |

A habit embed fills the month from `time`/`from_date` like the page; a calendar
embed renders the one month that `from_date`, then `time`, then today picks. A
due embed deliberately ignores `time` — its window is the config-driven
`[due.*] days`, so the widget always matches the `/due` page.

Embeds are read-only *data* widgets — use **Open →** to edit/delete/export the
underlying records on its own page. A fresh install's `Demo/welcome.md` note
includes a worked example.

**Tip:** instead of writing the block by hand, type `/` at the start of a line
in any note or journal editor — a Notion/Logseq-style menu lists every
query/metric/dashboard/threshold/board/habit/calendar/due/project; pick one and
the block is inserted at the caret — with `name` *and* the explicit `view`, so
what you clicked is what renders, no inference needed. For a kind that honours
`time` (query, metric, dashboard, threshold, board, habit, calendar), the menu
first asks for a **time window** — "Default (as configured)" or one of the
named windows (today, this/last month, this year, all time, your cycles) —
and adds `time = "..."` to the block; `due` and `project` skip that step
because they ignore `time`. Keep typing to filter, ↑/↓ to navigate,
Enter to confirm. The menu also carries a **Format** group on
top with markdown helpers — type `/h1` or `/heading` for a heading, `/todo` for
a checkbox task, `/table`, `/bold`, `/code`, `/link`, and so on (aliases like
`h2`, `ul`, `ol`, `quote`, `hr`, `b`, `i`, `s` work too).

The preview is a render of the finished page. Embeds are interactive by
default; `live = false` makes one read-only without changing the note source.
To reorder, edit or retarget an embed, switch to **Blocks mode**
(below), which owns every edit / move control and writes the change back into
the same source the Edit view uses.

The markdown **source editor has a colour view**: the 🎨 **Colour** toolbar
button (next to Edit/Preview) swaps the plain text area for a read-only
colour-coded view of the same source — headings, bold/italic, links,
`[[cross-links]]`, lists, quotes, tasks and ` ```ptos ` blocks (highlighted as
TOML inside the fence). Click it to return to editing. The text area itself
stays plain while you type, so `[[` autocomplete, `/` insert, embeds and
autosave all work exactly as before; the **⊞ Insert view** button opens the same
`/` menu without typing `/`.

**Blocks mode** turns the same source into a block editor. The **⬚ Blocks**
button (next to Preview) renders the note as a vertical list of *top-level
blocks* — each markdown element (heading, paragraph, list, quote, table,
divider, code fence) and each ```` ```ptos ```` widget — and every block carries
**＋ ✎ ⇄ ▲ ▼ ✕**: **＋** inserts a block after it (a persistent **＋ Add block**
row does the same at the end), **✎** edits just that block in place, **⇄**
re-opens the picker to change the block's *type or content*, **▲/▼**
and dragging reorder, **✕** deletes. Adding a widget opens the *same* picker
the `/` menu uses — every configured query, metric, dashboard, threshold,
board, habit, calendar, due section and project, then the time-window step —
so you choose a real name instead of hand-writing TOML, while **✎** still
gives you the raw box when you want to tune `limit` or `title`. **⇄** turns a
paragraph into a heading, a bullet, a quote, a code block or bold *without
losing the text* — it re-styles the block in place (turning `Hello` into
`# Hello` or `- Hello`), and swapping a widget just replaces it. Format
helpers create a block pre-wrapped (bold, quote, task list, …) with the caret
parked where you start typing. Every edit is written straight back into the
same text source the Edit view uses, so autosave, `[[` links and backlinks
behave exactly as before; the document reflows to one blank line between
blocks after the first change.

### Convert Records

Convert a record from one type to another. Click the `⇄` button on any record
row in Browse, Home, or Queries — or type something in the home Capture card
and click **Convert** to capture first then immediately open the convert form.

Features:
- **Type selector** with rule-based suggestions — the note text is scored against
  all schema types; top suggestions show with a confidence percentage
- **Field scraping** — currency amounts (`$`, `₹`, `rs`), option values, `@tags`,
  and date expressions (`last week`, `yesterday`, `+3d`) are extracted from the
  note and prefilled into the form
- **Note scrubbing** — scraped tokens (amount, option words, tags, dates) are
  removed from the carried note so the converted record stays clean
- **Tag extraction** — `@tag`, `+tag`, `#tag` tokens in the note become tags on
  the converted record
- **Shared fields carry over** — date, note, tag, and any fields shared between
  source and target types copy automatically. `id` and `links` never copy
- **Duplicate a record** — choosing the record's own type as the target converts
  in place and duplicates it: every field of that type copies, and the original
  is kept by default (the delete checkbox is unchecked). Unchecking-equivalent
  CLI: `--convert "..." SAME_TYPE --keep` keeps the original; omitting `--keep`
  deletes it
- **Keep or delete source** — checkbox controls whether the original record stays
  (kept captures are marked with `converted=<type>` to prevent double-conversion)
- **New type creation** — if no schema type matches the note, the system suggests
  a new type name and fields (action words → type name, amounts → int field,
  `@tags` → category field, durations → int field, persons → string field).
  Click "Create & Convert" to add the type to the schema and convert in one step
- **CLI**: `ptos --convert "WHERE..." TARGET [--set key=value ...] [--keep] [--keep-note] [--all]`
- **Web**: `/edit?convert=1&filepath=...&lineno=...&line=...`

### Pomodoro Timer

Built-in Pomodoro focus timer with configurable duration (default 25 minutes).
Click the ▶ button on any todo row to start a countdown. A floating pill persists
across all pages, showing the task name and MM:SS countdown.

Features:
- **Start/pause/resume/stop** controls on the floating pill
- **Active row indicators** — green border glow when running, yellow when paused;
  ▶ toggles to ⏸ and a ⏹ stop button appears on the active row
- **Completion** — browser notification + toast when the timer finishes
- **Session logging** — completed sessions can be logged as `type=pomodoro`
  records (`[pomodoro] log_sessions = true` in config.toml). The web pill
  auto-posts the session; CLI: `ptos --pomo-log TASK MINUTES`
- **Configurable duration** — `[pomodoro] duration_minutes` in config.toml (default 25)

### Habits

GitHub-style contribution grid for tracking recurring activities. Configured in
`queries.toml` under `["habit.NAME"]`. Features:
- A habit is just a record (`type=habit name=X`) or any record matching a filter
- Streak tracking — consecutive days with at least one matching record
- `/habits` page — one card per habit with streak badge, per-month calendar grid,
  and "X of Y days" summary
- Configurable weeks (default 12) and filters (`field=value` list)
- Time window picker (this month, per-habit weeks, custom ranges)
- Query Builder — Habits tab for creating/editing habit entries
- **CLI**: `ptos --habits [NAME]` — prints calendar grid in text

### Calendar

Month-grid view of all records. No configuration required for the global view;
named filtered calendars via `["calendar.NAME"]` in `queries.toml`. Features:
- `/calendar` — "All records" month grid (default)
- `/calendar/<name>` — named filtered view
- Click a day to expand its records inline with a "Open day in Browse" link
- Each record shows its type plus field values (`type · value1 · value2`) — configure
  which fields with `display_fields = ["name", "amount"]` on the calendar entry
  (order matters; empty falls back to the first two values)
- Switcher dropdown to toggle between global and named views
- Prev/next navigation across months
- **CLI**: `ptos --calendars [NAME]`

### Areas

Life areas group tasks and records without a new data store. `area` is a global
schema field (`[global_fields.area]`) whose `options` list the areas you use, and
a todo can carry an area with an `area:<slug>` token (slugs are `[a-z0-9_-]+`).
Features:
- `/areas` index — one card per area with clickable open/overdue/due-today
  counts, a this-month record count that opens the entity view, and a total
  done count
- Each card opens the area page at `notes/Areas/<area>/Home.md` when it exists;
  otherwise **Create area page** generates it from the shared starter body
  at `notes/Areas/template.md` (never overwriting an existing page). A folder's
  own `template.md` overrides `notes/Areas/template.md` for that area.
- Areas come from the schema options first, then any area already used by a todo
  or record — a schema option with no data still shows up
- Creating an area folder from **New Folder** seeds the shared
  `notes/Areas/template.md` once and writes `Areas/<area>/Home.md`; cards also
  link to **Notes**
- Quick capture accepts an `area` so a one-line record lands in the right area
- **Shortcut**: `G A` opens Areas (Projects is `G P`, Entity is `G J`)

### Bracket Cross-linking (`[[Target]]`)

Wiki-style `[[links]]` connect notes, journal entries, and todos. Type `[[`
in any text field (todo quick-add, journal editor, notes editor, record note
fields) and autocomplete suggests existing targets — project names, context
names, and anything you've previously linked. In journal and notes preview,
`[[Target]]` becomes a clickable link to search for that term.

Where bracket autocomplete works:
- Todo quick-add input
- Journal editor
- Notes editor
- Add/Edit record note fields
- Sidebar search
- Search page

### Cross-record Links (`type:id`)

Explicit one-to-one / one-to-many cross-references between records and todos. A record
or todo can carry an `id` (a unique link target) and `links` (a list of targets it points
to). Targets are strict `type:id` — e.g. an expense linked to the income that refunds it,
or a todo linked to an expense.

**How it looks in the files:**
```
# record line (.log)
2026-08-17 type=income amount=450 source=salary id=ins9x links=expense:k3f9a1 | refund

# todo line (todo.txt)
(A) Call supplier about refund id:t7c2b8 links:expense:k3f9a1
```

**How ids are created** (no auto-generation):
- Record/todo edit forms have an Id field with a **Generate** button
- `ptos --add type=expense ... --link expense:k3f9a1` — creates a record with a generated id + link
- `ptos --retro-id expense --where "amount=450"` / `ptos --retro-id todo --search "call"` — assigns an id to an existing entry
- Or hand-type `id=...` / `id:...` in the file

`--retro-id TYPE` finds exactly one matching entry and assigns a collision-checked id:
- Records: `--retro-id expense --where "amount=450 category=food"` (filters must match one record)
- Todos: `--retro-id todo --search "call supplier"` (matches one open todo by description)
- Notes: `--retro-id note --search "appointment"` (matches one note file by name)

Tool-generated ids are collision-checked against all existing ids before saving; an explicit `id=X` passed to `--add` or `--set` is rejected with `sys.exit` if the id is already in use. Hand-typed ids in `.log`/`todo.txt` files are never checked — that stays your responsibility (and `--lint` reports any duplicates it finds).

**How to link:**
- 🔗 button on any todo row (assigns an id if missing, then prompts for the target)
- Record/todo edit forms' Links field with autocomplete (`type` the target's `type:id`)
- `ptos --link expense:k3f9a1 income:ins9x` — adds a link to an existing entry
- `links:` prefix autocomplete in the todo quick-add bar

Creating or `--set`-ing a link to a target that doesn't resolve prints a warning but saves anyway (lint will flag it as dangling later).

**Finding linked things:**
- Todo rows show `id:` badges and clickable link badges — click a badge to filter the list (`/todo?linked_to=...`)
- The record edit page shows a **Linked from** panel (who links to me)
- `ptos --linked-to expense:k3f9a1` — query records by link target
- `ptos --lint` flags dangling links (target doesn't exist) and duplicate ids

Deleting a record or todo that other entries link to prints a warning ("N entries link to type:id — they will become dangling") before it commits — non-blocking, just visible at the moment of consequence.

Journal entries can't carry `links=` tokens — use `[[journal:YYYY-MM-DD]]` bracket links instead.

### Todo

Plain-text task manager using the [todo.txt](http://todotxt.org/) format. Tasks live
in `todo/todo.txt`, completed tasks move to `todo/done.txt`.

**Features:**
- Overdue / Today / Upcoming / Someday sections with collapsible Done section
- **Group by** toggle bar — switch between Timeline, Priority, Project, and Context grouping
- **Section sort** — click ↕ to cycle through sort modes: default, reverse name, most tasks, fewest tasks (remembers per groupby mode)
- Priority badges (A=red, B=orange, C=blue, D=gray) with configurable labels, due date badges, project/context chips
- Quick-add text input with todo.txt syntax (`(A) Task +Project @context due:tomorrow`)
- **Free-text NLP** — type natural language and PTOS extracts structured fields: `call supplier due tomorrow` → priority, `due`, `t`, recurrence (`daily`/`weekly`/`monthly`/etc.), `@tags`, `+projects`, dates (`next week`, `this friday`). Known project/context names from existing todos are recognized automatically
- **Autocomplete** — type `+s` to suggest `+service`, `@c` for `@clinic`, `due:t` for `due:today`, `t:t` for `t:today`, `(a` for `(A) Critical`. Arrow keys + Enter to select.
- **Cross-record links** — 🔗 button on each row to link to another entry (assigns an `id:` if missing); rows show `id:` and clickable `type:id` link badges that filter the list; `links:` prefix in quick-add and the edit modal
- **Quick pick chips** (collapsible) — click Due, Priority (with labels from config, e.g. "(A) Critical"), Projects, Contexts, or Threshold chips to insert into input. Due/Threshold include `this_week`, `next_week`, `this_month`, `next_month` shortcuts. On mobile, groups stack vertically instead of scrolling
- **Filter chips** (collapsible) — filter by Priority (A-D with labels), Due Range (overdue/today/upcoming/someday/none), and Context. Click a chip to toggle filter on/off. On mobile, groups stack vertically
- **Search** (always visible) — text input with glob wildcard `*`/`?` support; type a term and press Search or Enter to filter todos by description
- **Clickable todo chips** — click project, context, or priority chips on any todo row to filter the list; click again to remove filter
- **Form modal** (press `n` or click `+`) — Priority as dropdown (None/A/B/C/D with labels from config), Projects and Contexts as clickable toggle chips with "+ New" for adding new ones
- **Selection mode** (☐ Select in groupby bar) — toggle selection mode, click rows to multi-select, then bulk edit priority, due date, threshold, or recurrence across selected tasks
- Inline edit (pencil icon on hover) and delete for open and done tasks; done tasks also support undo (checkmark) to move back to todo.txt
- Project rail for filtering by `+Project` with toggle behavior
- Collapsible `? Help` reference card with priority labels
- **System notifications** — native OS desktop notifications (Linux: `notify-send`, macOS: Notification Center, Windows: toast, Android: `termux-notification`) alongside browser notifications; `+routine` todos are excluded from reminders by default (`[todo] notify_routines`, via Settings → Todo); `notify_interval = 0` disables reminders outright; `notify_once_on_startup` fires a single check at boot and starts no periodic thread
- Automatic archiving: done items older than 6 months move to `done.YYYY.txt` on startup

<img src="images/ptos_todo.png" width="260" alt="Todo screen showing task list with priority badges, due dates, and quick-add">

**Todo.txt format reference:**
```
(A) Call supplier +HearingCare @phone due:tomorrow 3pm
```
| Part | Description |
|------|-------------|
| `(A)` | Priority A-D. Or type `pri:a` |
| `+Project` | Project tag (e.g. `+Home`, `+HearingCare`) |
| `@context` | Context tag (e.g. `@phone`, `@errand`) |
| `due:date` | Due date — `today`, `tomorrow`, `fri`, `due:this_week`, `due:next_month`, `+3d`, `2026-07-12` |
| `t:date` | Threshold date (surfaces when it arrives) |
| `due:date time` | With time — `due:tomorrow 3pm`, `due:2026-07-12T14:30` |
| `id:text` | Link target id (unique per todo) |
| `links:type:id,type:id` | Comma-separated links to other entries |

**Keyboard shortcuts:**
- `G` `T` — navigate to Todo page
- `n` — open add form modal (when not in an input)
- `Enter` — submit (in input with autocomplete, or in modal)
- `Arrow Up`/`Down` — navigate autocomplete suggestions
- `Escape` — close modal or autocomplete dropdown

### Routines

Recurring tasks — any todo tagged `+routine` shows up here as a checkbox card
grouped by `@context` (e.g. morning, evening). Checking a routine completes it and
(recurring ones) auto-regenerate for their next due date: `rec:1d` daily, `rec:1w`
weekly, `rec:2w` biweekly, `rec:1m` monthly. Navigate with a single `R`.

**Cards view** (default):
- One card per `@context` (a `+routine` todo with no context lands in `other`), each
  with a count badge and a `+ Add` button for that context
- Check the circle to complete, click the text to edit, ✕ to delete
- Routines with a `due_time:HH:MM` show a time chip (e.g. `9:00 AM`); card text
  matches the day view's larger type
- **Project colors** — each row carries its routine's first **non-`+routine` project**
  color (e.g. `+gym`); routines without an extra project render neutral (`ctx-other`).
  Same palette as the day view, shared legend below both views
- Completed routines stay in place — checking a routine strikes it through with a
  ticked box; today's completions remain in their card (undo by clicking the tick),
  older completions drop off. The card badge counts **open** routines only

**Day view**:
- Timeline (like a calendar day) of routines with a `due_time:HH:MM` — blocks are
  sized and positioned by their time; the timeline is trimmed to the day's routine
  span rather than the full 24h
- Times render in 12-hour am/pm (block time, hour labels, and the Now line)
- Blocks enforce a readable minimum height — routines close together (e.g. 15
  minutes apart) are pushed down rather than allowed to overlap
- Block colors follow the same project rule as cards
- A red **Now** line marks the current time when it falls inside the timeline
- Completed routines stay in place — today's completions render struck through with a
  ticked box in their timeline slot (undo by clicking the tick); older completions drop off
- Anytime section lists routines without a due time

Add a routine as you would any todo: `(A) Check mail +routine @morning due:today due_time:09:00 rec:1d`
or a weekly one: `(B) Water plants +routine @wednesday due:wednesday due_time:09:00 rec:1w`.

### Log Editor

View and edit any `.log` file in `records/` directly in the browser. File selector
dropdown at the top. Saves with a `.bak` backup before every write. Use this only
to correct a record that can't be fixed through Browse → Edit.

### Schema Builder

Visual editor for `schema.toml`. Add, edit, and delete record types; define fields,
types, and conditions. Features:

- Per-type fields editor with drag-and-drop reordering
- **Tags, Derived fields, and Conditional fields** sections always open (not collapsed)
- **Derived field expression help** — expandable help card on each derived field row
  showing keywords (`today`, `date`, `timedelta`), common patterns, operators, and
  return types
- **Derived field validation** — real-time inline validation (red border + error text)
  and save-time validation (server-side + client-side). Invalid expressions are caught
  before saving
- **Global Derived Fields** — dedicated section in Schema-wide settings for derived
  fields that apply to every record type (e.g. `days_since`)
- Schema-wide settings (Global Fields, Shared Definitions, Global Derived Fields)
  remain collapsed by default
- Reuse option lists via **Shared Definitions** (`[shared.*]`) with `use = "shared.name"`
- **Option values are stored as typed** — spaces and case are preserved (e.g. `Big Bazaar`), not lowercased or underscored. Tags remain single tokens; field *names* are still normalized

See [Adding a new record type](#adding-a-new-record-type) and [Derived fields](#derived-fields).

### Record Types

Simple UI for creating, editing, and deleting record types (alternative to the
advanced Schema Builder). Features:

- Horizontal scrollable chip bar for type selection
- Inline field editor with drag-and-drop reordering
- Per-type fields (editable), global fields (read-only), derived fields (read-only with expression), and collapsible tag rules
- **Shared fields** — fields linked to shared definitions (`use = "shared.X"`) are shown as read-only rows with a link icon and the shared definition name. Options come from the shared definition and are not editable here
- **Conditional fields** — read-only section showing which fields become required under certain trigger values (e.g. "fit is required when outcome = prescribed"). Full editing via Schema Builder
- Delete with record count warning
- Link from the Add page ("Don't see your type? Create one")

### Backup

Create full or config-only backups, download existing backups, restore from a local
backup or uploaded ZIP file, delete old backups, and export a filtered schema bundle
for sharing. See [Backup & Restore](#backup--restore).

### Query Builder

Visual builder for creating and managing **queries, metrics, dashboards, aliases,
boards, habits, calendars, thresholds, due configs, and projects**. Features:
- **Per-entry 💾 Save** — each editor has its own Save/Delete button saving only its
  config key via `POST /api/query-builder/<kind>` (no bulk "Save All"; a rename is
  delete-old + save-new). Touching one section never clobbers others
- Type → field → value chip-based workflow
- Tags section with schema-defined and historical tags
- **WHERE expression builder with chips**
- **Live records preview** (auto-updates as you build)
- Advanced WHERE mode for raw expression editing
- Granular time window (specific year, month, date, or date range) with month picker popup
- **Dashboard editor** for managing dashboard metrics (drag-and-drop reorder items, group boxes)
- **Board editor** — drag-reorderable column chips, time window / max cards, card
  title field picker, rollup field/op, match field, per-board config
- **Habits / Calendars / Thresholds / Due / Projects editors** — name, filters
  (space-separated `field=value`), weeks / initial month / metric+target / due lookahead
- **Deep links** — Board, Thresholds, Habits, Calendar, Due pages have a **⚙ Configure**
  header link back to the matching Query Builder section (`/query-builder?section=...&edit=...`)

### Board (Kanban)

Kanban board view for tracking records across workflow stages. Configured in
`queries.toml` under `[board.NAME]`. Features:
- **Column-based workflow** — each column maps to a record type (e.g. `followup`,
  `assessment`, `prescription`, `fitting`)
- **Drag cards between columns** — creates a new record of the target type with
  shared field values copied over; redirects to edit for missing required fields
- **Configurable time window and card limit** per board
- **Card title fields** — choose which record fields appear as the card header
  via a chip picker with drag priority (stored in `queries.toml`)
- **Edit/delete from card** — buttons on each card link back to the board after
  save via `return_to` parameter
- **Column rollups** — per-lane `sum` / `avg` / `count` over an aggregatable
  field (e.g. `amount`). Config keys: `rollup_field` + `rollup_op` (default
  `count`). Rollups are computed over the full matched record set before the
  card limit truncates the display; columns whose type lacks the field show
  count only
- **Board editor in Query Builder** — drag-reorderable column chips, time
  window/max cards fields, card title field chip picker with drag priority,
  rollup field/op dropdowns
- **Match highlighting** (`match_field` config) — records across columns sharing
  the same `match_field` value get the same color (16-color palette). Values
  appearing in only one column stay uncolored. Useful for tracking a client or
  entity across workflow stages
- **Client grid view** (`?view=grid`) — toggle between Kanban and Grid in the
  board header (only shown when `match_field` is set). Rows align by
  `match_field` value so an entity's full journey is scannable left-to-right.
  Unmatched records go to a separate section below the grid. Drag-and-drop in
  grid view only allows drops within the same client row
- **Status boards** (`set_field` config) — instead of typed columns, each lane
  is a workflow stage as a filter (`{label, where, set?}` dict, e.g.
  `Lead / Applied / Interview / Hired`) over a `set_field` like `status`.
  Dragging a card between lanes rewrites its `set_field` in place — one record
  stays one card (pipeline stays intact; you don't get a new record per stage).
  Use `where = "type=jobsearch AND status=lead"` syntax (`AND` keyword
  required, not spaces). Lanes with an ambiguous `where` (multi-value `|`,
  `~` contains, comparisons) render but aren't drop targets. Configured in the
  Query Builder board editor (Status Field input + per-lane label/where/set
  rows), stored in `queries.toml` as `[board.NAME]` with `set_field`.
  A status board may also set `stamp_field` (e.g. `stamp_field = "status_changed"`):
  dragging a card then writes that field to today's date in the same atomic
  write as the status change, giving each card a "when did this last move"
  timestamp — used by Project Drift Review's board-stall signal so a lead
  parked in a stage stalls from its stage entry date, not its record date

### Entity

Cross-type lookup: view every record matching a single `field=value` pair across
all record types at once. Navigate with `G J`. Features:
- **Landing** — field chips (schema fields shared by 2+ types) with distinct-value
  counts; pick a field, pick a value, or type your own — values containing
  spaces (e.g. `name=cerena binu`) are matched in full
- **Summary card** — identity (`field=value`), auto-detected name, total records,
  distinct types, date range, aggregated numeric totals
- **Type badges** — one per record type with counts; click to filter the table
- **Table / Grid toggle** — RecordTable with full edit/delete/convert, or a
  board-style grid with one column per type
- **CLI** — `--entity FIELD=VALUE` prints the summary and all matches (honors `-t/--time`)

### Projects

Dedicated pages for managing named projects (distinct from the `project=` record
field and legacy `--todo-projects`). Routes under `/projects`:
- **List** (`/projects`) — all projects with a quick overview
- **New / Edit** (`/projects/new`, `/projects/<name>/edit`) — label, config key
  (auto-derived), todo project, record filters, board dropdown, notes path; saves
  a `["project.*"]` entry in `queries.toml`. The notes path is a **folder** (e.g.
  `Projects/Find a Job`); saving a project with a notes path auto-creates the
  folder and an `index.md` hub file from the nearest `template.md` (project-local
  then ancestor, falling back to the shipped default) — existing hub files are
  never overwritten. The `index.md` hub is the project's landing note.
- **Delete** (`/projects/<name>/delete`) — confirmation page; removes the config
  entry only, notes and todos are preserved
- Configure links on the home/projects page open the Query Builder Projects section

### Thresholds

Budget-style warnings that compare a computed metric against a target.
Configured in `queries.toml` under `[threshold.NAME]`. Features:
- **Metric resolution** — `metric` can reference a named metric or a plain query;
  `agg` (`sum`/`count`) controls how values are computed
- **Dynamic targets** — `value` can be a literal number or another metric/query
  name resolved at eval time (e.g. `value = "last_month_income"`)
- **Direction** — `max` (stay under budget: warning at 80%, over at 100%) or
  `min` (minimum target: warning below 50%, met at 100%)
- **Web page** (`/thresholds`) — progress bars with color-coded status
- **Click-through** — clicking a threshold (on the page or the home widget) opens
  the referenced query/metric on the Queries page, in the same time window, just
  like a dashboard stat card
- **Add-form integration** — shows match bars when a record would trigger a
  threshold
- **Home dashboard widget** — compact threshold card with live values
- **Query Builder** — Thresholds tab with full editor
- **CLI** — `--thresholds` flag prints a formatted table
- **Tests**: `tests/test_thresholds.py`

### Dashboard Highlights

Color-code specific metrics on the home page dashboard and CLI. Configured in
`config.toml` under `[dashboard.highlights.DASHBOARD]`:
- Colors: `accent` (blue), `warn` (orange), `success` (green), `error` (red), `purple`, `teal`, `rose`, `slate` (8 total)
- **Settings page** — drag a color swatch from the palette onto a metric chip to assign it (or click to cycle); drag "⊗ clear" to remove
- **Home page** — stat cards render with colored backgrounds
- **CLI** — `--add-dashboard NAME --highlight M1:accent M2:warn` saves highlights
- Each dashboard has independent highlights

### Dashboard Grouping

Organize a dashboard's metrics into labeled sections on the home page. Add an
optional `groups` dict to `[dashboards.NAME]` in `queries.toml`:
```toml
[dashboards.default]
metrics = ["income_this_month", "total_income", "assessment", "assessment_pct"]
groups = { "Revenue" = ["income_this_month", "total_income"],
           "Assessment" = ["assessment", "assessment_pct"] }
```
- Old dashboards with just `metrics` are untouched — groups are opt-in and `groups` falls back to `None`
- Ungrouped leftovers render first (headerless), then each group under its own small uppercase label
- Rename the ungrouped section via the editor's ✎ on the ungrouped box — sets `ungrouped_label = "..."` and shows it as that section's header on Home/CLI
- Highlights (colors) still work per metric
- Query Builder dashboard editor — drag chips between group boxes, `+ New group`, rename via ✎, remove via ×, drag a group's ⠿ grip to reorder sections
- CLI — `--add-dashboard NAME --dash-group Group:metric1,metric2 Group2:metric3`
- Share Schema preserves groups, filtering members to included queries/metrics

### Settings

Configure user profile and app preferences. Sections:

- **Profile**: user name
- **Display**: currency symbol, date format (with live examples), display size (100% / 115% / 130% / 150% — scales text, buttons and spacing together, **stored per device** in the browser; a sidebar `A− / A+` pair steps through the same sizes from any page)
- **Dashboard**: default dashboard selection
- **Custom Cycles**: CRUD for billing cycles (day 1-31)
- **Backup Folders**: core folders locked, custom folders editable
- **Backup Settings**: auto backup on startup/shutdown triggers
- **Todo**: reminder check interval (minutes) — how often PTOS checks for due todos (`0` disables); include-routines toggle; notify-once-on-startup toggle; takes effect after restart
- **Sync conflicts**: conflicts detected in synced folders can be reviewed and resolved (via the `/conflicts` page and `--resolve-conflicts`). See [Conflict Resolution](#conflict-resolution).
- **Server** (config only): `[server]` section in `config.toml` with `host` and `port` — default `127.0.0.1:5000`. Set `host = "0.0.0.0"` to expose on LAN or Tailscale. Always set `[auth]` before exposing publicly.

Settings are stored in `config.toml` and editable via the UI — except
**Display size**, which is kept in the browser's `localStorage` so your phone
and desktop can differ (config syncs between devices, a shared size would not).

### Keyboard Shortcuts

Press `?` from any page to view the full help overlay. Navigation is either a
**single key** (Quick Navigation) or a **G-chord** — press `G` then the second key
within 1.5 seconds (Extended Navigation). Keys are ignored while typing in any input.

**Quick Navigation (single keys):**
| Shortcut | Page |
|----------|------|
| `H` | Home |
| `A` | Add Record |
| `T` | Todo |
| `J` | Journal |
| `N` | Notes |
| `F` | Search |
| `R` | Routines |
| `Y` | Record Types |
| `B` | Browse |
| `Q` | Queries |
| `S` | Settings |

**G-chords:**
| Shortcut | Page |
|----------|------|
| `G` `D` | Due List |
| `G` `O` | Board |
| `G` `M` | Habits |
| `G` `Y` | Calendar |
| `G` `R` | Thresholds |
| `G` `V` | Entity |
| `G` `U` | Query Builder |
| `G` `C` | Schema Builder |
| `G` `E` | Log Editor |
| `G` `L` | Lint |
| `G` `K` | Backup |

**Actions:**
| Shortcut | Action |
|----------|--------|
| `?` | Show help overlay |
| `Esc` | Close overlay / cancel |
| `/` | Focus search |
| `E` | New expense (add page) |
| `I` | New income (add page) |

### Lint

Run validation on all records against the schema. Results show errors, warnings, and
quality notes grouped by severity. Each issue links to the Log Editor at the exact line.

---

## Schema Builder

Navigate to the **Schema Builder** tab in the web app to:

- Add, edit, and delete record types
- Define required and optional fields per type
- Set field types (text, int, options)
- Configure conditional fields, tags, and derived fields
- Drag-and-drop reorder field options, shared options, and chips
- Reuse option lists across fields: define a **Shared Definition** (`[shared.*]`) and create a type field that references it (`use = "shared.name"`) — when adding a field, the builder offers the shared definitions as an option

### Derived fields in Schema Builder

Each type has an always-open **Derived fields** section. Add a derived field with a name and expression:

- **Expression help** — click "▸ Expression help" to see keywords, common patterns, and operators
- **Validation** — expressions are validated in real-time (red border on invalid) and blocked from saving if invalid
- **Keywords**: `today` (current date), `date` (record's date), `timedelta` (date duration)
- **Common patterns**: `today - date` → days since record, `(today - date) > 30` → is overdue, `amount - advance` → net amount
- **Operators**: `+` `-` `*` `/` `()` `>` `<` `=` `>=` `<=`
- **Returns**: auto (inferred), int, bool (`true`/`false`), string

### Global Derived Fields

In Schema-wide settings, the **Global Derived Fields** section lets you define derived
fields that apply to every record type. These appear automatically in browse, table,
and filter output for all types.

### Schema-wide settings

The bottom of the Schema Builder page has collapsible sections for settings that
apply across all types: **Global Optional Fields**, **Shared Definitions**, and
**Global Derived Fields**.

No need to edit `schema.toml` directly for most changes.

### Manual schema editing

For advanced changes or bulk edits, edit `schema.toml` directly:

1. Add the type name to `[types] allowed`
2. Define `required`, `fields`, and optionally `tags` and `conditions`
3. Run Lint (web UI) or `ptos --lint` (CLI) to verify existing records still pass
4. Optionally add saved queries in `queries.toml` and presets in `presets.toml`

```toml
# schema.toml

[types]
allowed = [..., "mood"]

[type.mood]
required = ["rating", "context"]

[type.mood.fields.rating]
options = ["1", "2", "3", "4", "5"]

[type.mood.fields.context]
options = ["work", "home", "social", "health", "travel"]
```

---

## Backup & Restore

### Web UI (recommended)

Access the **Backup** tab:

- Create full or config-only backups
- Download any backup
- Restore from a local backup or uploaded ZIP file
- Delete old backups
- **Share Schema** — export a filtered bundle of schema, queries, presets, and config as a ZIP. Select which record types to include; queries, metrics, dashboards, and presets are filtered automatically. Downloaded as `ptos-schema-share-YYYYMMDD_HHMMSS.zip`

### CLI

```bash
ptos --backup-full    # Full backup: records/, templates/, config/, journal/
ptos --backup-config  # Config-only backup: schema, queries, presets, config
```

### Backup retention

- **Full backups:** Keeps the last **10 backups** automatically. Older ones are
  deleted after each new backup.
- **Config backups:** Keeps the last **10 backups** by default (configurable via
  `max_config_backups` in `config.toml`).

### Backup files

Stored in `ptos-backups/` (sibling to `ptos-data`, outside sync scope) with timestamped names:
- Full: `ptos-backup-full-YYYYMMDD_HHMMSS.zip`
- Config: `ptos-backup-config-YYYYMMDD_HHMMSS.zip`

---

## Configuration

All configuration lives in `config.toml`. Most settings can be edited via the **Settings** page in the web app.

> **Keeping comments in `config.toml`.** `--init` copies `starter_config.toml` verbatim, so all of its explanatory comments survive installation. Saving from the **Settings** page rewrites the whole file through a TOML writer, which drops comments — every *value* is kept, the commentary is not. To keep or add your own notes, edit `config/config.toml` directly; re-add them after a Settings save. The same applies to password changes (`--set-auth`).

### Starter configs (`starters/`)

When you run `--init` (or the setup script), PTOS copies default configs from
`starters/` into `config/`. These starter files ship with the project — edit
the copies in `config/`, not the originals. If you delete `config/` and re-init,
the starters are used again.

**Starter files:**

| File | Contents |
|------|----------|
| `starter_config.toml` | User, editor, display, cycles, dashboard, auth, backup, todo settings |
| `starter_schema.toml` | 11 record types: expense, income, investment, exercise, sleep, mood, learning, habit, capture, pomodoro, jobsearch — with parent-dependent fields, tags, global optional fields (context, project) |
| `starter_queries.toml` | 17 base queries + 6 metrics (balance, food_ratio, avg_spend, total_income, total_expenses, avg_mood) + 2 dashboards (default, health) + 1 status board (`demo_job`) |
| `starter_presets.toml` | 21 presets with short aliases — coffee, lunch, dinner, groceries, restaurant, auto, bus, metro, petrol, rapido, recharge, broadband, electricity, salary, sip, rd, walk, gym, run, read, course |
| `starter_demo.toml` | Sample demo data (records, todos, journal, notes) seeded by `--init` on a brand-new workspace so every page has content after install — dates are relative to install day via `{{today}}`/`{{-Nd}}`/`{{+Nd}}` tokens |

**Demo data.** `--init` asks whether to install a small starter story, so every
page has content right away:

```
Install demo data? Sample records, todos, journal entries and notes, so every
page has content.
Remove it anytime with `ptos --remove-demo-data` or Settings -> Data.
[Y/n]:
```

Press Enter (or `--init --no-demo-data`) to skip it. Seeding only happens on a
**fresh** workspace — an install that already has records, todos, journal entries
or notes is never touched. The story is: sample records in `records/demo/` (a
one-level-deep log group picked up by every record view), a few demo todos with
`+routine`/`+__demo__`, three journal entries, and a `Demo/Find a Job` note
folder. The demo board, project and pomodoro habit are all namespaced
(`demo_job`, `demo_pomodoro`) so they can never collide with your own config.

Every seeded line carries a marker — records get `tag=__demo__`, todos get the
`+__demo__` project — so demo content is recognisable in the UI *and* removable
even after you edit it. Remove it any time with either:

```
ptos --remove-demo-data
```

…or **Settings → Data → Remove demo data** in the web UI (the button only
appears while demo data is present).

Removal only ever takes demo content, matched **by marker only**. A record, todo
or journal entry you added yourself is kept, notes and config are never touched,
and `records/demo/` is only deleted once nothing but demo lines is left in it.
Journal entries have no marker field, so they are the one exception and are
removed only on an exact body match.

### Keeping demo data out of your numbers

Demo records stay browsable and editable — but they must not quietly inflate
your dashboard, metrics, boards, habits, projects, calendars or thresholds once
you start logging your own data. The `[demo]` section in `config.toml` controls
this:

```toml
[demo]
show = "auto"      # auto (default) | always | never
log_group = "demo" # actually lives in schema.toml — the record folder
```

| Value | Meaning |
|---|---|
| `auto` *(default)* | Demo rows count **only while you have no real records yet**. The moment you log your first non-demo record, they drop out of every aggregate — and come back if you clear your data again. |
| `always` | Demo rows always count. Use this while you are deliberately evaluating the sample data. |
| `never` | Demo rows never count in aggregates. |

Change it any time:

```
ptos --set-config demo.show never
ptos --get-config demo.show
```

Browse, Search and the record editor always show demo rows regardless of this
setting — you can always see and fix what you were given. Only the aggregate
views (dashboards, metrics, thresholds, boards, habits, projects, calendars, due
lists and the lint report) respect it. When a re-install would add demo records
that your existing queries, boards, habits, projects or thresholds also match, the
CLI prints a short heads-up naming them first.

### Re-installing the demo data

Want the sample story back — or want it fresh again after a few weeks, so the
dashboard, board and due pages have current-month data?

```
ptos --add-demo-data
```

…or **Settings → Data → Re-install demo data** in the web UI (that button shows
once demo data has been removed).

A re-install first clears the current demo story (so it can never duplicate
itself), then adds it back with **all dates relative to today**, and it
**merges** rather than overwrites — safe to run on a workspace you already use.
The new story is built and schema-validated in a temporary folder *before*
anything is removed, so a broken spec can never leave you with a half-emptied
workspace:

| Your data | What a re-install does |
|---|---|
| Records in `records/demo/` | kept; demo lines are merged in alongside them |
| `todo.txt` / `done.txt` | kept in place; demo lines are appended after them |
| Journal entry for today | **never overwritten** — the demo entry is only created if the file is missing |
| Notes you wrote or edited | **never overwritten** — only missing note files are created |
| Config | never touched |

Notes are deliberately *not* re-created: removal keeps them, so they are still
there and only a note you deleted is added back.

### config.toml

```toml
[user]
name = "Your Name"           # displayed on dashboard

[editor]
command = "nvim"            # falls back to $EDITOR, then notepad/nvim by OS

[display]
currency = "₹"              # prefix shown on all numeric output
date_format = "DD/MM/YYYY"   # displayed on home page with live example

[cycles]
billing_cycle = 26           # billing cycle day (1-31)
# Add more cycles: billing_cycle = [26, 15]

[dashboard]
default = "monthly"          # default dashboard shown on web UI home page

[backup]
auto_backup_on_startup  = true   # auto backup when web server starts
auto_backup_on_shutdown = true   # auto backup when web server stops
backup_if_files_changed = true   # skip backup if files unchanged since last backup
max_full_backups        = 10     # keep last N full backups
max_config_backups      = 10     # keep last N config-only backups
folders = ["records", "config", "templates", "journal", "notes"]

[todo]
notify_interval         = 5      # background due-todo check interval (minutes; 0 = disabled)
notify_routines         = false  # include +routine todos in due-today/due-soon reminders
notify_once_on_startup  = false  # notify once at boot, then no periodic reminders
hide_routines           = false  # hide +routine todos on the todo page / --todo-list by default
archive_months          = 6      # months before done items are archived
priority_labels         = { A = "Critical", B = "Important", C = "Moderate", D = "Low" }

# Optional — bind to a different host/port (e.g. for Tailscale or LAN access)
# Default is 127.0.0.1:5000 (localhost only). Set auth before exposing publicly.
# [server]
# host = "0.0.0.0"
# port = 5000

# Optional — HTTP Basic Auth for server deployments (e.g. PythonAnywhere)
# Without this anyone who knows the URL can access your data.
[auth]
username = "yourname"
password = "yourpassword"
```

### PTOS_HOME — separating code from data

By default PTOS keeps everything (code + data) in one folder. Use `PTOS_HOME` to
point code to data in a different location — useful when code is git-synced and
data lives in a cloud-synced folder.

**One-time setup:**

```bash
# Set the env var to your data directory
export PTOS_HOME=/data/ptos       # Linux / macOS / Termux
set PTOS_HOME=D:\Data\ptos-data   # Windows

# Run init to create directory structure and persist the path
python ptos.py --init
```

After `--init`, PTOS writes a `.ptos_home` file next to `ptos.py` containing the
resolved data path. The env var is no longer needed — PTOS reads `.ptos_home` on
every launch.

Priority: `PTOS_HOME` env var > `{script_dir}/.ptos_home` > data next to code.

The setup scripts handle this automatically: they create `ptos-data/` as a sibling
to the repo directory and write `.ptos_home` before running `--init`.

---

## Adding a new record type

Preferred: use the **Schema Builder** tab in the web app (visual, no file editing).

For manual editing, see the [Schema Builder](#schema-builder) section above.

Example full type definition with a saved query and preset:

```toml
# schema.toml
[types]
allowed = [..., "mood"]

[type.mood]
required = ["rating", "context"]

[type.mood.fields.rating]
options = ["1", "2", "3", "4", "5"]

[type.mood.fields.context]
options = ["work", "home", "social", "health", "travel"]
```

```toml
# queries.toml
[mood_today]
where = "type=mood"
time  = "today"
```

---

## Per-type log files (`log_group`)

By default all records of every type go into `records/YYYY.log`. The `log_group`
option routes records of a specific type into a separate subdirectory:
`records/<group>/<year>.log`.

```toml
# schema.toml
[type.followup]
log_group = "followup"
required = ["client", "intent"]
```

With this config, every `type=followup` record is appended to
`records/followup/2026.log` instead of `records/2026.log`.

**Why use it:** Keeps high-volume record types in their own files. The browse
page, file explorer, and `--file` flag all scan subdirectories automatically.

**Migration:** If you already have records of a type in the default log file,
move them to the new subdirectory:

```bash
ptos --migrate-log-group followup
```

This reads all lines from `records/2026.log` (and other year files), moves
matching `type=followup` lines to `records/followup/2026.log`, and removes them
from the original file. Requires `log_group` to be set in the schema first.

**CLI:** `--file` accepts subdirectory paths:
```bash
ptos --file followup/2026.log              # read from subdirectory
ptos -y followup --file followup/2026.log  # filter by type from subdirectory
```

---

## Unit labels in schema

To show a unit hint next to a numeric field in the web UI add forms:

```toml
[fields.amount]
type         = "int"
dimension    = false
aggregatable = true
unit         = "₹"

[fields.duration]
type         = "int"
dimension    = false
aggregatable = true
unit         = "min"
```

The `unit` key is read by the web UI only — `ptos.py` ignores it.

---

## Queries reference

### Base queries — reusable filters

```toml
[expenses]
where = "type=expense"

[food]
where = "type=expense category=food"
```

### Metrics — computed over base queries

```toml
[metrics.food_ratio]
ratio = ["food", "expenses"]     # food spend as % of total expenses

[metrics.avg_spend]
avg = "expenses"                 # average amount per record

[metrics.total_spend]
sum = "expenses"                 # total amount across matched records

[metrics.highest_spend]
max = "expenses"                 # highest single record

[metrics.lowest_spend]
min = "expenses"                 # lowest single record
```

`avg` also supports weighted averaging — useful when records represent different unit counts:

```toml
[metrics.avg_expense]
avg          = "expenses_this_month"
unit_field   = "category"
unit_weights = { food = 1, transport = 2 }
```

### Derived metrics — arithmetic over other metrics and base queries
```toml
[metrics.balance]
derived = "income_this_month - expenses_this_month"

[metrics.savings_rate]
derived = "balance / income_this_month * 100"
```

Tokens in the expression can be other metrics or base queries directly. Base queries
used in derived metrics yield their numeric total. The base query's own time window
applies when it has one defined.

### Special tokens for date/day arithmetic

In addition to other metrics and base queries, derived metrics support these
special tokens (automatically available in the expression context):

| Token | Description | Example |
|-------|-------------|---------|
| `cycle_day` | Days elapsed since cycle start (1-indexed) | Day 5 of a 26th-starting cycle |
| `cycle_days` | Total days in current cycle | 30 (varies by month) |
| `month_day` | Day of month (1-31) | 30 |
| `month_days` | Total days in current month | 30 |

These use the first cycle defined in `config.toml` `[cycles]` section, falling
back to month-based calculation if no cycle is defined.

Example:
```toml
[metrics.snacks_daily_quota]
derived = "(1200 - snacks_work) / (cycle_days - cycle_day)"
time = "clinic"
```

### Dashboards — named collections of metrics and queries

```toml
[dashboards.monthly]
metrics = ["expenses_this_month", "income_this_month", "balance", "savings_rate"]
```

### Saved queries — any combination of filters, time, and analysis

```toml
[monthly_expenses]
where = "type=expense"
time  = "this-month"
sum   = true

[income_by_source]
where = "type=income"
time  = "this-month"
group = "source"
chart = "bar"

[exp_cat]
where = "type=expense"
time  = "this-month"
group = "category"
group = ["category"]

[sales_trend]
where = "type=sale"
time  = "this-month"
trend = 6
chart = "line"
y     = "total"
```

### Charts — inline SVG over group, trend and pivot results

Set `chart` on a saved query and its results render as a chart (with a
**Chart | Table** toggle above the data):

| `chart`   | works on   | value plotted                          |
|-----------|------------|----------------------------------------|
| `bar`     | group, trend, pivot | group: total (or count); trend: the `y` series; pivot: column totals |
| `hbar`    | group      | same as bar, horizontal (auto-used for >8 categories) |
| `line`    | trend      | the `y` series                         |
| `stacked` | pivot      | rows as colored series over columns (top 12 + Other) |

- `y = "count" | "total" | "avg"` picks the trend series (default: total when the
  query sums, else count).
- Charts are pure inline SVG — no chart library, no build step. Colors come from
  the `--chart-1`…`--chart-8` CSS variables in `web_static/css/base.css`.
- Markdown embeds accept `chart = "hbar"` as an override:
  ```` ```ptos name = "expenses_by_category" view = "group" chart = "hbar" ````.
- Invalid combos (e.g. `chart = "stacked"` on a group query, or `chart` on a plain
  records query) are rejected when saved; a hand-edited invalid value at runtime
  quietly falls back to the table.

---

## Presets reference

Shortcuts for entries you add frequently. Any field can be omitted — PTOS will prompt
for it (CLI) or leave it blank (web form).

```toml
[presets.commute]
type     = "expense"
domain   = "self"
category = "transport"
amount   = 90
tag      = ["auto"]

[presets.snacks]
type     = "expense"
domain   = "work"
category = "staff_welfare"
tag      = ["snacks"]
# amount omitted — will be prompted each time
```

The home page and Add Record show the top 10 most-used presets as Quick Add buttons;
the rest collapse under "Show all". Configure the count with `[home] quick_presets`
in `config.toml`.

### Preset aliases

```toml
[presets.c]
alias = "commute"    # ptos -p c  runs the commute preset
```

### Preset notes & instant presets

A preset can carry a `note` that is applied to the record when the preset runs
(`note = "uber to station"` → line ends with `| uber to station`). Setting
`instant = true` marks a single preset as one-click: the web UI renders it as a
tap-to-add chip that appends the record immediately (its stored note included)
without opening the form.

```toml
[presets.work_broadband]
type     = "expense"
domain   = "work"
category = "telephone"
amount   = 1531
tag      = ["broadband"]
note     = "work broadband"
instant  = true
```

### Multi-record presets

A multi-record preset references other presets by name — each entry is added
as its own record.

```toml
[presets.exercise_walk]
type     = "exercise"
activity = "walk"
duration = "30"
tag      = ["morning"]

[presets.stoicism_podcast]
type   = "learning"
topic  = "stoicism"
source = "podcast"
domain = "self"

[presets.morning]
records = ["exercise_walk", "stoicism_podcast"]
```

---

## Atomic Operations

PTOS ensures data safety through atomic write operations at every level.

### File writes (sidecar lock + unique temp + atomic rename)

Every rewrite — records, todos, notes, journals, config, schema, queries —
follows this sequence:

1. Take the file's **sidecar lock** (`<file>.lock`, never the data file
   itself): an OS advisory lock (`flock` on Linux/macOS, `msvcrt` on
   Windows) with a pid+host lockfile fallback for filesystems where locking
   is unavailable or unproven. Locks are per machine only — they never cross
   devices. A lock older than 10 minutes is stale and may be broken; a
   Windows sharing violation on the rename is retried for ~2 seconds and
   then reported as "file is in use" (HTTP 423 in the web UI).
2. Copy the current file to `*.bak` (removed again on every exit path).
3. Write the new content to a **unique** same-directory temp
   (`<name>.<random>.tmp`), created with the target's permissions (or the
   process umask for a new file), so the atomic swap cannot silently drop a
   file's mode.
4. `fsync` the temp file, then atomically rename it over the live file.
5. On success: delete the `.bak`. On failure before the rename: delete the
   temp and leave the live file **untouched** — there is no copy-back
   restore step, because the rename is the only mutation.

| Platform | Sidecar backend | Notes |
|----------|----------------|-------|
| Linux / macOS | `flock` | Probed at first use; falls back if the filesystem lies |
| Windows | `msvcrt` (byte-range lock) | Sharing violations on rename retried ~2 s |
| Any | pid+host lockfile | Automatic fallback; a lock >10 min old is always stale |

On first lock use (and on every `ptos --doctor` run) PTOS **proves** the
backend actually excludes a second handle on the same file; a filesystem
that lets two handles lock at once is downgraded to the lockfile fallback
with a logged warning.

**Line endings.** PTOS writes notes and journal entries with LF line
endings on every platform; a pre-existing CRLF file is converted on its
first PTOS save.

### Appends (append-only, no rewrite)

Adding a record and adding a todo do **not** rewrite the file — they append one
line in a single OS append write (`ptos.append_line_fast`), so two writers can
never lose one another's lines. POSIX uses an `O_APPEND` descriptor; Windows
uses a `FILE_APPEND_DATA` handle (the C runtime's `O_APPEND` is a seek-then-write
pair and would race). Existing bytes are never touched, so no `.bak`/`.tmp` is
left behind. A tail missing its final newline (an interrupted write, or a hand
edit that stripped it) is isolated by writing a newline first rather than being
deleted, and `ptos --lint` flags such a file.

### Backup creation (`.tmp` + verify pattern)

1. Write backup to `*.tmp` file
2. Verify ZIP integrity with `testzip()`
3. Atomic rename `.tmp` → final `.zip`
4. Clean up old backups if limit exceeded

### Restore operations (pre-restore backup + `.bak` pattern)

1. Create a full backup before restore (safety net)
2. Extract new files to temp directory
3. Copy existing folders to `*.bak`
4. Copy new files from temp to destination
5. On success: delete all `*.bak` backups
6. On failure: restore from `*.bak` backups

### Crash safety

If PTOS crashes mid-write, the live file is intact: the rename in step 4 is
the only mutation, and a crash before it leaves the original in place. Any
leftover `*.tmp`/`*.bak` is harmless — they are uniquely named and never
synced (see `.stignore` below) — and can be deleted at will.

---

## Doctor Command

```bash
ptos --doctor           # Check for issues
ptos --doctor --fix     # Auto-fix issues where possible
```

Health checks after every AI-assisted session, before trusting the result:

1. **TOML syntax** — parses schema, queries, presets, config files
2. **Config shape** — warns if schema has no `type="int"` fields (metrics
   will silently show "no data")
3. **`.ptos_home` sanity** — catches temp-path or missing-path corruption
4. **Data sanity** — flags 0-byte log files (possible data loss) and empty
   config/todo directories
5. **Install completeness** — Python version, Flask, required folders/files
6. **Lock health** — active backend (`flock`/`msvcrt`/lockfile fallback) and
   the exclusion probe result (a FAIL means two handles could lock at once)
7. **`.stignore` completeness** — warns when `*.tmp`/`*.bak`/`*.lock` are
   missing; `--fix` appends them idempotently

---

## Sharing and sync

Records are plain text — one line per entry, one file per year. Multiple
devices can safely append to the same log file as long as writes don't overlap.

### Sync (Syncthing)

Your whole `ptos-data/` folder is synced between devices using
[Syncthing](https://syncthing.net) — peer-to-peer folder sync with no cloud
account, no server, and no per-file lock conflicts.

**Install & launch:** PTOS never installs or starts Syncthing — run it yourself
on each device (Linux package manager, Termux `pkg install syncthing
termux-services`, or the Windows tray app / "Run as a Windows service"). Pair the
devices from their own Syncthing web UI at `http://127.0.0.1:8384`, then check
the result with `ptos --sync-status`.

**Pairing (one-time, ~2 minutes):**
1. **Start Syncthing on both devices** (it runs on its own once installed). Open
   the web UI on each device — `http://127.0.0.1:8384`.
2. **Exchange device IDs (mutual).** On each device go to `Actions → Show ID`
   and copy that 56-character ID. Then on each device click `Add Remote
   Device` and paste the *other* device's ID. Pairing only works when **both
   devices have each other** — always do it in both directions.
3. **Share the folder.** On one device click `Add Folder` with Folder ID
   `ptos-data` (use the **same ID on both devices** — the ID is what syncs,
   not the label or path), set the Folder Path to that machine's ptos-data
   directory, and under *Sharing* add the paired device as **Send & Receive**.
4. **Accept on the other device.** Click `Add Folder → Accept these incoming
   folders`, and set that device's folder path to **its own** ptos-data
   directory (e.g. `~/storage/shared/ptos-data` on Android).

The shared folder must be the same folder `ptos.py` uses for data:
`ptos-data/` next to the repo on Linux/Windows, and
`~/storage/shared/ptos-data` on Android (visible to Syncthing directly).

**Verify:** `ptos --sync-status` (or the Syncthing card in Settings) shows this
device's own ID — copy it from there when pairing the other side — plus the
folder state and the connected **other** devices. Expect every other device
connected and the folder at 100%.

**Troubleshooting:**
- **"0 of N other devices connected"** — device IDs must be exchanged in *both*
  directions (step 2); make sure Syncthing is actually running on each device.
- **Never syncs off the same LAN** — keep Syncthing's default **Global
  Discovery** and **Relay** switched on in its Settings so devices can find
  each other over the internet.
- **Same folder shows up as two separate folders** — the two sides got
  different Folder IDs. Folder IDs must match exactly (`ptos-data`).
- **Changes only flow one way** — use **Send & Receive** on both sides, not a
  mix of Send-only / Receive-only.

**Ignore rules:** `--init` writes a `.stignore` file in the data folder
(patterns `*.tmp`, `*.bak` and `*.lock`) so transient files never sync. Sync
tools may also leave conflict files (see [Conflict Resolution](#conflict-resolution)).
If your `.stignore` predates the locking feature, `ptos --doctor` warns about
the missing patterns and `ptos --doctor --fix` appends them.

**Locking scope:** PTOS takes an exclusive sidecar lock (`<file>.lock`) around
every read-modify-write so two processes **on the same machine** cannot lose
each other's writes. Locks are per machine only — two devices editing the same
file through Syncthing are still handled by the conflict logic below, not by
the lock. Locks are released automatically if a process dies; a write that
finds the file busy fails with `` `<path> is busy; try again` `` (the web UI
answers HTTP 423). A lock older than 10 minutes is always treated as stale
(a recycled pid can no longer lock a file forever), and the first lock use
proves the backend really excludes a second handle — a filesystem that lies
is downgraded to the lockfile fallback.

**Status:** PTOS never syncs anything itself, so `--sync-status` (and the
Syncthing card in Settings) reads **Syncthing's own** REST API and log to report
whether the `ptos-data` folder is in sync, when the last sync succeeded, and
which *other* devices are connected (the machine PTOS runs on is shown
separately as **This device**, since its ID is what the other side needs during
pairing — it is left out of the peers table and the count). It auto-detects the
GUI address, API key and folder from Syncthing's `config.xml`; `last_sync` comes
from the API's `FolderCompletion` events (the Syncthing log file is used as a
fallback — and is also the only source that survives a Syncthing restart).

### Conflict Resolution

When two devices edit PTOS data offline before syncing, sync tools may create
conflict files (e.g. `2026.sync-conflict-20260911-113533-XXXXX.log`). PTOS
detects and helps resolve these for **records, todos, done.txt, journal, and
notes** — regardless of which sync tool created them.

**Detection:** PTOS recognises conflict markers in filenames rather than the
word `conflict` itself. Under `records/`, `todo/`, `journal/`, or `notes/` it
flags a file whose name carries a known marker — `.sync-conflict-YYYYMMDD-HHMMSS-ID`,
`(conflict YYYY-MM-DD-HH-MM-SS)`, `.conflictN`, or `.conflict` — and recovers
the original name by stripping that marker, so a note called
`conflict-resolution-ideas.md` is never treated as one. PTOS also pairs app-agnostic siblings: a file in
the same folder with the same extension whose name is another file's name plus
a conflict-looking decoration — e.g. `2026-DESKTOP-ABC123.log` beside
`2026.log`. A decoration qualifies when it mentions `conflict`/`copy`, contains
a date, or looks like a machine name (6+ characters with a digit or capital).
Intentional suffixes (`summary`, `archive`, `backup`, `bak`, `old`, `draft`, or
a bare `copy`) are never treated as conflicts, so `Home (backup 2026-11-03
2240).md` is left alone. A conflict file is only listed when its original
still exists. Files matching `.trashed-*` or inside `.stversions/` directories
are excluded.

**CLI** (`--resolve-conflicts`):
```bash
ptos --resolve-conflicts           # resolve all conflicts
ptos --resolve-conflicts --records # only record conflicts
ptos --resolve-conflicts --todo    # only todo/done conflicts
```
Lists detected conflict files, then handles each conflict-only line (duplicates
kept — two identical records on one day survive a sync as two records). Per-item
choices:
- **Records:** each conflict-only line is **Add** (append, the default), **Replace**
  (rewrite a chosen original line — offered with no default when the conflict line
  and an original share an `id=`), or **Skip**; two lines that merely share a
  date+type are only a hint, never auto-paired. "Add all" appends every conflict
  line and never removes an original.
- **Todos:** side-by-side comparison with Add (default) / Replace / Skip per item;
  done.txt supersedes todo.txt (done items auto-resolve)
- **Notes:** side-by-side content comparison with merge or keep options

A conflict file is removed only once every conflict-only line has been handled
(added, replaced or skipped), so resolving one line never discards the rest.

**Web UI** (`/conflicts`):
- Amber banner appears below the main content on every page when conflicts exist
- Resolution page with Add / Replace / Skip per conflict line, Add-all button,
  side-by-side todo comparison, note diff view, and save/delete actions

**Doctor warning:** `ptos --doctor` detects conflict files and suggests running
`--resolve-conflicts`.

---

## Ignore patterns

Add to `.gitignore` and Syncthing ignore patterns:

```
*.tmp
*.bak
ptos_error.log
```

---

---

# Advanced — CLI Reference

The CLI is `ptos.py` — the engine that powers the web app. Use it directly for
scripting, automation, bulk analysis, or terminal-only environments.

---

## Quick start (CLI)

```bash
# Initialise (first time only if not using setup script)
python ptos.py --init

# Optional: add an alias
alias ptos="python ~/ptos/ptos.py"

# Add a record
ptos --add type=expense domain=self category=food amount=120

# Add with a specific date
ptos --add type=expense domain=self category=food amount=120 --date yesterday
ptos --add type=expense domain=self category=food amount=120 --date 2026-03-08

# Use a preset
ptos --preset commute
ptos --preset commute --date yesterday

# Interactive add
ptos --add

# Run a saved query
ptos --query monthly_expenses
ptos --query monthly_expenses --time last-month

# Open today's journal
ptos --journal

# Edit config files
ptos --edit s        # schema.toml
ptos --edit q        # queries.toml
ptos --edit c        # config.toml
ptos --edit p        # presets.toml
ptos --edit r        # this year's records log
ptos --edit d        # today's journal
```

---

## CLI reference

### Add

| Flag | Short | Description |
|------|-------|-------------|
| `--add [field=value ...]` | `-a` | Add a record. No arguments = interactive mode |
| `--note "note text"` | `-n` | Attach a note to the record |
| `--date DATE` | `-d` | Date for the record. Accepts `YYYY-MM-DD`, `today`, `yesterday` (default: today) |
| `--preset [name] [field=value ...]` | `-p` | Quick-add from preset. Override fields inline |
| `--save-preset NAME` | | Save the record being added as a preset under this name |
| `--delete-preset NAME` | | Delete a preset by name from `presets.toml` |

### Paste

| Flag | Description |
|------|-------------|
| `--paste [TEXT]` | Paste clipboard text. Valid PTOS lines are validated & appended directly; free-form text writes a `type=capture` record with type suggestions. |
| `--dry-run` | Parse + classify only; don't write anything |

```bash
# Paste a valid record line — validates and appends
ptos --paste "2026-09-15 type=expense domain=self category=food amount=200 tag=tea | chai"

# Paste free-form text — writes capture, prints suggestions
ptos --paste "rs200 auto to clinic"

# Pipe from clipboard
pbpaste | ptos --paste            # macOS
Get-Clipboard | ptos --paste      # Windows
xclip -o | ptos --paste           # Linux

# Dry run — parse only, no write
ptos --paste --dry-run "type=expense amount=200 | chai"
```

**Vocabulary tips for free-form text** (improves type suggestion accuracy):
- Use your schema's option values naturally: `"rs150 auto to clinic"` (auto matches a tag)
- Prefix amounts with currency: `"rs200"`, `"$15"`, `"₹500"` (more reliable than bare numbers)
- Use `@tag` or `+project` for explicit tags: `"@tea for lunch"`
- Dates: `today`, `yesterday`, `last monday` are recognized; omitting defaults to today
- For zero-review deterministic results, paste a Kind A line (with `type=`) instead

### Query

| Flag | Short | Description |
|------|-------|-------------|
| `--query [name]` | `-q` | Run a saved query. No name = list all queries, metrics, dashboards |
| `--where expr ...` | `-w` | Filter expressions. Simple: `field=value`. Boolean: `"field=a AND field!=b"` |
| `--time TIME` | `-t` | Time window (see below). Accepts: `td/yd/tw/lw/tm/lm/tq/lq/ty/ly`, `YYYY`, `YYYY-MM`, `YYYY-MM-DD`. Default: `this-month` |
| `--from YYYY-MM-DD / YYYY-MM / YYYY` | `-f` | Start date (use with `--to` for custom ranges) |
| `--to YYYY-MM-DD / YYYY-MM / YYYY` | `-T` | End date |
| `--type TYPE` | `-y` | Filter by record type |
| `--tag TAG` | `-g` | Filter by tag (repeatable: `--tag auto --tag bus`) |
| `--search text` | `-S` | Full-text search |
| `--save NAME` | | Save current query filters and analysis to `queries.toml` under that name |

```bash
# Save a query for reuse
ptos --where type=expense --group category --time tm --save monthly_by_cat
ptos --query monthly_by_cat                    # run it any time after
ptos --query monthly_by_cat --time last-month  # override time at run time

# Custom date ranges (accepts YYYY-MM-DD, YYYY-MM, or YYYY)
ptos --where type=expense --from 2026-01-01 --to 2026-03-31
ptos --where type=expense --from 2026-01 --to 2026-03           # YYYY-MM expands to 1st/last of month
ptos --where type=expense --from 2026 --to 2026                  # full year
ptos --where type=expense --from 2026-01-01 --to 2026-03-31 --table
ptos --where type=expense --from 2026-01-01 --to 2026-03-31 --export q1_spend
```
| `--file FILENAME` | | Read from a specific file in `records/` (e.g. `2025.log`) |
| `--select field ...` | | Show only specified fields. Date, type always included; add `note` to include notes |

### Analyse

| Flag | Short | Description |
|------|-------|-------------|
| `--group field [field ...]` | `-G` | Group by one or more fields. Virtual fields: `day` (YYYY-MM-DD), `month` (YYYY-MM), `year` |
| `--group ?` | | Discover available group fields for current results |
| `--pivot ROW COL` | `-v` | Pivot table |
| `--pivot ?` | | Discover available pivot fields |
| `--count` | | Count records instead of summing numeric fields. Works with `--group` and `--pivot` |
| `--sort COL` | | Sort results or pivot rows by a column |
| `--sum-field FIELD` | | Sum a specific numeric field instead of auto-detecting |
| `--trend [N]` | | Show last N periods side by side (default: 6) |
| `--due [NAME\|DAYS]` | | Show overdue records. Optional: named due config or days override |
| `--thresholds [TIME]` | | Show all thresholds with values/targets/status (or just one time window) |
| `--habits [NAME]` | | Show habit heatmap grid. No name = all configured habits |
| `--calendars [NAME]` | | Show calendar month grid. No name = hint for the global view |
| `--board [NAME]` | | Show board kanban columns. No name = all configured boards |
| `--entity FIELD=VALUE` | | Show all records matching a field=value pair across types |
| `--table` | | Display results as a formatted table instead of raw lines |
| `--export [FILENAME]` | | Export to CSV in `exports/`. Auto-named if no filename given |
| `--fields` | | Field discovery report for current results |

### Edit / Delete

| Flag | Description |
|------|-------------|
| `--set key=value ...` | Edit matched records. Shows diff and asks for confirmation |
| `--set key+=value` | Append a value to a list field (e.g. add a tag) |
| `--set key-=value` | Remove a value from a list field |
| `--set key=` | Delete a field entirely (empty value) |
| `--set date=YYYY-MM-DD` | Change the date — moves record to the correct year file automatically |
| `--set-note "text"` | Replace the note on matched records |
| `--delete` | Delete matched records |
| `--all` | Apply `--set` or `--delete` to all matched records without interactive pick |

`--set` and `--delete` require at least one filter (`--where`, `--type`, or `--tag`).
When multiple records match and `--all` is not given, PTOS lists them and asks you to
pick by number.

```bash
# Fix a typo in a field
ptos -y expense -t td --set category=food

# Add a tag to a specific record
ptos -w "type=expense domain=self" -t td --set tag+=urgent

# Add a tag to all expenses
ptos -y expense -t tm --set tag+=tracked

# Change the date of a record (moves to correct year file if needed)
ptos -w "type=expense amount=120" --set date=2026-03-15

# Replace the note
ptos -y expense -t td --set-note "corrected note here"

# Delete all of today's test records
ptos -y test -t td --delete --all
```

### Utilities

| Flag | Short | Description |
|------|-------|-------------|
| `--lint` | `-l` | Lint all records against schema |
| `--lint --fix` | | Open each log file that has errors in the editor after linting |
| `--journal` | `-j` | Open today's journal (creates from template if new) |
| `--edit [TARGET]` | `-e` | Edit a workspace file (see targets below) |
| `--init` | | Initialise workspace (safe to re-run — will not overwrite existing files) |
| `--no-demo-data` | | With `--init`: skip the demo-data prompt and install no sample content |
| `--remove-demo-data` | | Remove seeded demo content (`tag=__demo__` records, `+__demo__` todos, verbatim demo journal) — also in Settings → Data |
| `--add-demo-data` | | Re-install the demo story with dates relative to today, merging into your existing data — also in Settings → Data |
| `--set-home PATH` | | Point PTOS at a data folder (writes `.ptos_home`, migrates existing data) |
| `--resolve-conflicts [--records] [--todo]` | | Review and merge sync conflict files interactively. Flags filter by type |
| `--sync-status` | | Show Syncthing status: folder state, last successful sync, and the connected other devices (reads Syncthing's own REST API + log — PTOS does not sync anything itself) |
| `--migrate-log-group TYPE` | | Move records of TYPE from `records/*.log` to `records/<group>/<year>.log` (requires `log_group` in schema) |
| `--migrate-format [--dry-run]` | | Rewrite legacy v1 record lines (`key=value` single tokens, `\| note` tail) into canonical v2 (`note="…"`, quoted free text); idempotent, atomic per file |
| `--backup-full` | | Create full backup (records/, config/, templates/, journal/) |
| `--backup-config` | | Create config-only backup (schema, queries, presets, config) |
| `--restore-full [PATH]` | | Restore from full backup. Shows interactive list if no path given |
| `--restore-config [PATH]` | | Restore from config-only backup. Shows interactive list if no path given |
| `--list-backups` | | List all available backups in `ptos-backups/` |
| `--delete-preset NAME` | | Delete a preset by name from `presets.toml` |
| `--set-name NAME` | | Set user name in `config.toml` |
| `--set-date-format FORMAT` | | Set date display format: `indian` `us` `eu` `readable` `iso` or custom strftime |
| `--todo-add [text]` | | Add a todo. Preprocesses pri:/due:/t: shortcuts |
| `--todo-list` | | List open todos with bucket grouping |
| `--todo-done N` | | Mark todo at line N complete |
| `--todo-edit N key=value` | | Edit a field on a todo (supports `+Project`, `-+Project`, `@Context`, `-@Context`) |
| `--todo-bulk-edit LINE_NOS key=value` | | Bulk edit multiple todos (comma/range: `1,3,5-7`) |
| `--todo-delete N` | | Delete a todo by line number |
| `--todo-undo N` | | Undo completion (done.txt → todo.txt) |
| `--todo-done-list` | | List completed todos from done.txt |
| `--todo-done-delete N` | | Permanently delete from done.txt |
| `--todo-done-edit N key=value` | | Edit a completed todo |
| `--todo-projects` | | List all projects with counts |
| `--todo-contexts` | | List all contexts with counts |
| `--todo-due [DAYS]` | | Show due/overdue todos (default: today+overdue, optional lookahead) |
| `--todo-archive` | | Archive old done items to done.YYYY.txt |
| `--project NAME` | | Filter `--todo-list` by +Project (repeatable; `-`-prefixed name excludes, e.g. `--project=-routine`) |
| `--hide-routines` | | Hide `+routine` todos (default fallback: `[todo] hide_routines` config) |
| `--context NAME` | | Filter `--todo-list` by @Context (repeatable) |
| `--priority P` | | Filter `--todo-list` by priority A-D (repeatable) |
| `--due-range RANGE` | | Filter `--todo-list` by due range: `overdue` `today` `tomorrow` `upcoming` `someday` `none` |
| `--todo-search TEXT` | | Glob search `--todo-list` by description |
| `--cap TEXT...` | | Quick capture — writes `type=capture` record with text as note (`--date`/`--tag`/`--link` apply) |
| `--paste [TEXT]` | `--dry-run` | Paste clipboard text — validates & appends valid PTOS lines; free-form text writes a capture with type suggestions. Pipe input via stdin. |
| `--pomo-log TASK MINUTES` | | Log a completed pomodoro session (`--date` applies) |
| `--link [SRC_TARGET] TARGET` | | Link entries: with `--add`, one TARGET links the new record (generates its id); standalone, link existing entries: `--link SRC_TARGET TARGET` |
| `--retro-id TYPE` | | Assign an `id=` to an existing record/todo/note that lacks one (match via `--where`/`--search`) |
| `--linked-to TYPE:ID` | | Filter query results to entries linked to the given target |
| `--convert "WHERE..." TARGET [--set k=v ...] [--keep] [--keep-note] [--all]` | | Convert matched records to another type. Omit TARGET for type suggestion mode; a TARGET equal to the source type duplicates the record (original kept only with `--keep`) |
| `--notes ACTION PATH [--name N] [--content C] [--force]` | | Notes management. Actions: `list`, `template`, `new`, `read`, `edit`, `delete`, `id`, `review`. `new` creates a `.md` file (template auto-applied); `delete` warns on backlinks unless `--force`; `id` prints/generates the note's `ptos-id`; `review weekly\|monthly\|quarterly\|yearly` creates `Reviews/<period>.md` from its template |
| `--backlinks SUBJECT` | | Show what links to a `type:id` target |
| `--find TEXT` | | Universal search across records, journal, todo, and notes (glob wildcards supported) |
| `--link-ids` | | List all `type:id` targets in the system |
| `--get-config KEY` / `--set-config KEY VALUE` | | Read/write config.toml values (dotted paths) |
| `--doctor` | | Check PTOS installation health |
| `--doctor --fix` | | Auto-fix issues found by --doctor |
| `--check-schema` | | Validate schema.toml structure (missing types, bad refs, unknown field types) |

### `--edit` targets

| Target | File opened |
|--------|-------------|
| `r` | This year's records log (`records/YYYY.log`) |
| `s` | `config/schema.toml` |
| `q` | `config/queries.toml` |
| `c` | `config/config.toml` |
| `p` | `config/presets.toml` |
| `d` or `j` | Today's journal |
| `x` | `ptos.py` itself (the engine script) |

```bash
ptos --edit s        # open schema.toml
ptos --edit q        # open queries.toml
ptos --edit c        # open config.toml
ptos --edit p        # open presets.toml
ptos --edit r        # open this year's records log
ptos --edit d        # open today's journal
```

### Config shortcuts

```bash
ptos --set-name "Godwin"                   # update name in config.toml
ptos --set-date-format indian              # DD-Mon-YYYY e.g. 02-Jun-2026
ptos --set-date-format us                  # MM/DD/YYYY
ptos --set-date-format iso                 # YYYY-MM-DD
ptos --set-date-format "%d %B %Y"         # custom strftime: 02 June 2026
```

### Backup and restore

```bash
ptos --backup-full                         # create full backup
ptos --backup-config                       # create config-only backup
ptos --list-backups                        # list all backups
ptos --restore-full                        # interactive list to pick from
ptos --restore-full ptos-backups/ptos-backup-full-20260602_100000.zip
ptos --restore-config                      # interactive list to pick from
```

### Query saving

```bash
# Run a query and save it for reuse
ptos --where type=expense --group category --time tm --save monthly_by_cat

# Custom date range (accepts YYYY-MM-DD or YYYY-MM)
ptos --where type=expense --from 2026-01-01 --to 2026-03-31
ptos --where type=expense --from 2026-01 --to 2026-03
ptos --where type=expense --from 2026-01-01 --to 2026-03-31 --table
```

---

## Time windows

| Keyword | Range |
|---------|-------|
| `today` | Today only |
| `yesterday` | Yesterday only |
| `this-week` | Monday to Sunday |
| `last-week` | Previous Monday to Sunday |
| `this-month` | 1st to last day of current month |
| `last-month` | Previous calendar month |
| `this-quarter` | Current calendar quarter |
| `last-quarter` | Previous calendar quarter |
| `this-year` | Jan 1 to Dec 31 |
| `last-year` | Previous year |
| `YYYY` | Specific year, e.g. `2026` |
| `YYYY-MM` | Specific month, e.g. `2026-03` |
| `YYYY-MM-DD` | Specific day, e.g. `2026-03-15` |
| `all` | No date filter |
| Custom cycles | Defined in `config.toml` — e.g. `billing_cycle`, `billing_cycle-1` |

Short aliases:

| Alias | Expands to |
|-------|------------|
| `td` | `today` |
| `yd` | `yesterday` |
| `tw` | `this-week` |
| `lw` | `last-week` |
| `tm` | `this-month` |
| `lm` | `last-month` |
| `tq` | `this-quarter` |
| `lq` | `last-quarter` |
| `ty` | `this-year` |
| `ly` | `last-year` |

Custom cycles let you define a billing or reporting period that starts on a fixed day
of the month rather than the 1st. `billing_cycle-1` means one cycle back, `billing_cycle-2` two
cycles back, and so on.

```toml
[cycles]
billing_cycle = 26    # billing cycle starting on the 26th of each month
```

---

## Filter expressions

Filters go with `-w` / `--where`, or inside `where =` in saved queries.

```bash
ptos --where type=expense                        # equality
ptos --where type=expense domain=self            # multiple conditions (AND)
ptos --where type=expense domain!=work           # not equal
ptos --where type=expense amount>=500            # numeric comparison
ptos --where type=expense tag=restaurant         # tag match
ptos --where "type=sale product~comfort"         # field contains (case-insensitive)
```

**Operators:**

| Operator | Meaning | Example |
|----------|---------|---------|
| `=` | equals | `type=expense` |
| `!=` | not equal | `domain!=work` |
| `>` | greater than | `amount>500` |
| `<` | less than | `amount<100` |
| `>=` | greater than or equal | `amount>=1000` |
| `<=` | less than or equal | `duration<=30` |
| `~` | contains (case-insensitive) | `product~comfort` |
| `!~` | does not contain | `note!~draft` |

**OR values** — use `|` to match any of several values on `=` and `!=`:

```bash
ptos --where domain=self|home                    # self OR home
ptos --where type=expense|income              # two types
ptos --where category!=entertainment          # exclude one
```

**Boolean expressions** — full `AND`, `OR`, `NOT`, and parentheses:

```bash
ptos --where "(category=home OR category=household) AND amount>100"
ptos --where "type=expense AND NOT domain=work"
ptos --where "(tag=auto OR tag=bus) AND domain=self"
```

Boolean expressions and simple `field=value` conditions can be mixed freely. Works
in saved queries too:

```toml
[home_spend]
where = "type=expense AND (domain=self OR domain=home)"
```

**Derived fields in filters** — virtual fields computed per record are fully filterable:

```bash
ptos -t last-month                         # filter by time
ptos --where "category=food"            # simple filter
ptos --where "amount>1000"           # numeric filter
```

---

## Table view

`--table` renders results as a formatted table instead of raw log lines.

```bash
ptos -y expense -t tm --table
ptos -q leads --table --sort name
ptos -w type=sale -t tq --table
```

Columns are auto-detected from the fields present in the result set. When results
contain multiple record types, each type gets its own sub-table.

```
[ expense ]
date        domain  category   amount  tag      note
-----------------------------------------------------
2026-03-10  work    food       32      snacks   coffee and biscuits
2026-03-11  home    grocery    190     fruits   weekly fruits
```

Width is adaptive — `note` column shrinks first when the terminal is narrow.

---

## Derived fields

Fields whose values are computed from other fields or date arithmetic. Defined in
`schema.toml`, available automatically in `--table` output and in filters.

**Global derived fields** — apply to any record type:

```toml
[fields.days_since]
derived = "(today - date).days"
type    = "int"
```

**Type-scoped derived fields** — apply only to a specific type:

```toml
[type.prescription.derived_fields.balance]
expr = "amount - advance"
type = "int"
```

Valid field types for derived fields: `int`, `string`, `datetime`, `bool`.

### Expression syntax

**Keywords:**

| Token | Meaning |
|-------|---------|
| `today` | Current date (e.g. `2026-09-16`) |
| `date` | The record's date field |
| `timedelta` | Date duration — use as `timedelta(days=N)` |

**Common patterns:**

| Expression | Returns | Description |
|-----------|---------|-------------|
| `today - date` | int | Days since record |
| `(today - date).days` | int | Explicit days integer |
| `(today - date) > 30` | bool | Is overdue? |
| `amount - advance` | int | Net amount |
| `amount / quantity` | float | Per-unit cost |
| `date + timedelta(days=30)` | date | Future date |

**Operators:** `+` `-` `*` `/` `()` `>` `<` `=` `>=` `<=`

Any alphabetic token in the expression is replaced with the matching field's numeric
value at compute time. Boolean results display as `true`/`false`.

### Validation

Derived field expressions are validated at three levels:
- **Client-side** — real-time inline validation (red border + error text on input)
- **Save-time** — blocks save if any expression is invalid
- **Server-side** — `_build_schema_dict()` validates before writing to schema.toml
- **Schema structure** — `validate_schema_structure()` checks all derived expressions

---

## Trend analysis

`--trend` runs your filters across the last N consecutive periods and shows them
side by side.

```bash
ptos --where type=expense --trend
ptos --where type=expense --trend 3 --time this-month
ptos --query monthly_expenses --trend
```

Output:

```
Trend: type=expense

period              count      total        avg
-----------------------------------------------
2025-10                12      ₹3,840       ₹320
2025-11                14      ₹4,210       ₹300
2025-12                10      ₹3,100       ₹310
2026-01                12      ₹3,964       ₹330
2026-02                14      ₹4,793       ₹342
2026-03                10      ₹2,153       ₹215
```

Supported time windows for `--trend`: custom cycles, `this-month`, `last-month`,
`this-week`, `this-quarter`, `YYYY-MM`.

---

## Due list

`--due` scans a configured record type, finds the most recent entry per unique key
(e.g. client), and surfaces those not updated within N days — sorted by priority.

Priority order is read from your schema field options. The first option listed is the
most urgent.

### Configure in queries.toml

```toml
# default — used by: ptos --due
[due]
type            = "expense"
key             = "category"
sort_by         = "amount"
days            = 7
exclude_results = ["personal", "other"]
```

The `sort_by` field's options in `schema.toml` define priority order.
```toml
[type.expense.fields.category]
options = ["food", "transport", "entertainment", "personal", "other"]
#           ↑ most urgent                   ↑ least urgent
```

### Usage

```bash
ptos --due                  # default [due] config
ptos --due 7                # show items due within 7 days
ptos --due 0                # show all items (no filter)
```

---

## Exporting to CSV

`--export` saves results to the `exports/` folder. Works in all output modes.

```bash
ptos -y expense -t tm --export                  # exports/expense_this-month.csv
ptos -y expense -t tm --export march_spend      # exports/march_spend.csv
ptos -y expense -t tm -G category --export      # exports/expense_this-month_grouped.csv
ptos -y sale -t tq -v source outcome --export   # exports/sale_this-quarter_pivot.csv
```

All filters, `--select`, `--sort`, and `--sum-field` apply before export — what you
see is what gets exported. Multi-value fields like `tag` are joined with a comma.

---

## Summing a specific field

By default PTOS auto-detects the first numeric field and sums it. Use `--sum-field`
when a record type has more than one numeric field.

```bash
ptos -y sale -t tm --sum-field advance
ptos -y sale -t tm --group category --sum-field advance
ptos -y sale -t tm --pivot source category --sum-field amount
```

---

## Reading from a specific file

```bash
ptos -y expense --file 2025.log              # all expenses from 2025.log
ptos -y expense --file 2025.log -t lq        # last quarter from that file
ptos --file archive.log -w type=sale         # query an archive
```

Full filename including extension is required. No spaces. The file must exist in `records/`.

---

## Selecting output fields

```bash
ptos -y expense -t tm --select category amount domain
ptos -y expense -t tm --select category amount domain --table
ptos -y expense -t tm --select category amount --sort amount
```

Date and type are always included. Add `note` to `--select` to include notes.

---

## Analysis examples

```bash
# Group expenses by category this month
ptos --type expense --group category

# Group by multiple fields
ptos --type expense --group domain category

# Group expenses by month over the year
ptos --type expense --time this-year --group month

# Group expenses by day for this month
ptos --type expense --time this-month --group day

# Group by year (multi-year data)
ptos --type expense --time all --group year

# Pivot: domain vs category
ptos --type expense --pivot domain category --count

# Pivot with amount sums
ptos --type sale -t tq -v source outcome

# Trend: expenses over last 6 months
ptos --where type=expense --trend

# Discover what fields are available
ptos --type expense --fields
ptos --type expense --group ?
ptos --type expense --pivot ?
```

---

## Validation

```bash
ptos --lint             # check all records against schema
ptos --lint --fix       # open files with errors in the editor
ptos --check-schema     # validate schema.toml structure
```

Lint catches: missing required fields, invalid field values, unknown fields,
conditional required violations (e.g. `fit` missing when `outcome=prescribed`).

`--check-schema` validates the schema file itself: every type in `[types].allowed`
must have a `[type.X]` section, field types must be `int`/`string`/`datetime`/`bool`,
required fields must have a definition, and `parent`/`use`/condition references
must point to existing fields. Run this after editing `schema.toml` by hand.

---

## Journal (CLI)

`--journal` opens today's journal in your editor. Creates the file from a template
if it doesn't exist.

```bash
ptos --journal        # open today's journal
ptos -j               # short form
ptos --edit j         # same via edit shortcut
```

The daily template ships as `starters/starter_journal.md` — `--init` copies it to
`templates/journal.md` (Intention / My 3 priorities / Remember / Project progress /
Evening reflection). My 3 priorities and Remember are static `- [ ]` checklists:
a journal is a historical record, so nothing in it re-resolves against today's
todos. Live todo widgets stay available in notes and Home through a
`view = "todo"` fence. Edit `templates/journal.md` to customise the journal format
(falls back to a built-in stub if the file is missing). `--init` also writes the
four review templates from `starters/starter_<kind>_review.md`, used by
**New Page → Weekly / Monthly / Quarterly / Yearly Review**, which create
`notes/Reviews/YYYY-Www.md`, `YYYY-MM.md`, `YYYY-Qn.md` and `YYYY.md`.
`ptos --notes review weekly|monthly|quarterly|yearly` creates the same page from
the CLI. Existing template files are never overwritten by `--init` or
`--doctor --fix`.

Journal files are stored at `journal/YYYY/YYYY-MM-DD.md`.

---

## Development

### Running tests

```bash
python -m pytest tests/ -v
```

Install the JavaScript test dependency with `npm ci` before running the suite.

The full suite takes ~2 minutes. All tests should pass.

CI runs the same command (`.github/workflows/tests.yml`) on Linux and Windows
across Python 3.11 and 3.13, so a green run here means a green run before any
commit lands.

Test dependencies: `flask`, `tomli-w`, `pytest`, `pyyaml`, Node.js, and `jsdom` (`npm ci`).

### Test isolation

`tests/conftest.py` has an autouse fixture (`_isolated_ptos_paths`) that patches
all 16 path constants in `ptos.py` to an isolated `tmp_path`. Tests never touch
real user data. The fixture also copies the starter config files into the temp
directory so tests that call `get_schema()`, `get_queries()`, etc. work correctly.

If your test needs a specific file layout, override individual paths after the
fixture runs — the autouse fixture just guarantees a safe baseline.

### Error handling convention

Web routes in `ptos_web.py` use a logger (`log = logging.getLogger("ptos_web")`)
and call `log.exception(...)` before any fallback — never bare `except:`. This
ensures upstream errors (schema parse failures, missing files, TOML syntax errors)
show up in the server console instead of silently rendering a blank page.

---

## Server deployment

PTOS web can be deployed to a server (e.g. PythonAnywhere) for access from any
browser — phone, work PC, or tablet — without running Termux.

### Password protection

PTOS has built-in HTTP Basic Auth. Add an `[auth]` block to `config.toml` —
no code changes needed:

```toml
[auth]
username = "yourname"
password = "yourpassword"
```

All routes are protected automatically. Without this block, the app is open to
anyone who knows the URL — always set it before deploying to a public server.

### PythonAnywhere (free tier)

1. Clone PTOS into your home directory via the Bash console:
   ```bash
   git clone git@github.com:godwinburby/ptos.git
   ```
2. Copy your `config/config.toml` and `records/` into the cloned folder
3. Create a **Manual configuration** web app (Python 3.11+)
4. Edit the WSGI file:

```python
import sys, os
project_home = '/home/yourusername'
if project_home not in sys.path:
    sys.path.insert(0, project_home)
os.environ['PTOS_HOME'] = '/home/yourusername/ptos'
os.chdir('/home/yourusername/ptos')
from ptos_web import app as application
```

5. Add static files mapping: URL `/static/` → `/home/yourusername/ptos/web_static/`
6. Install dependencies: `pip install -r requirements.txt --user`
7. Hit **Reload**

The `PTOS_HOME` environment variable tells PTOS where its data lives regardless
of where the WSGI process runs from. You can also skip the env var by running
`--init` once — it creates a `.ptos_home` bootstrap file next to `ptos.py`.
Free tier requires a manual renewal click every 3 months — PythonAnywhere sends
an email reminder.

---

## License

MIT — see [LICENSE](LICENSE).

You may use, modify, and redistribute PTOS, including commercially. The only
requirement is that the copyright notice and permission notice travel with
copies or substantial portions of the software. There is no warranty of any
kind, and the authors are not liable for damages arising from use.
