# SPEC: Todo mobile visual bugs + area: duplication

**Status:** Ready for implementation  
**Repo:** godwinburby/ptos  
**Date:** 2026-11-16  
**Scope:** Four related Todo issues from mobile screenshots: bottom nav missing, `area:` duplication, broken checkboxes, and row-action overlap. Keep changes minimal and testable; do not redesign the whole Todo page.

---

## Goals

1. **Mobile bottom nav always visible** on phone layouts (unless intentionally in a mode that hides chrome).
2. **`area:` never duplicates** across parse → edit → `format_line` round-trips.
3. **Complete control (checkbox) is visible and usable** on mobile todo rows — solid control, not an empty oval.
4. **Row actions do not overlap** the next task row or the bottom nav.
5. Preserve existing behavior: last valid `area:` wins; invalid tokens stay in description as prose; structured fields still round-trip.

## Non-goals

- Full redesign of the filter stack, Timeline tabs, or header branding.
- Changing Syncthing or conflict resolution.
- Renaming `area` or moving it out of todo.txt.
- New action types; only layout/visibility of existing controls.

---

## Bug A — Bottom nav disappeared on mobile

### Observed

- Phone Todo view: system gesture bar / row actions occupy the bottom; **Home / Queries / Todo / Browse / More** bar is missing or invisible.
- Markup still exists in `web_templates/base.html` as `<nav class="bottom-nav">`.

### Current behavior (code)

- Mobile CSS (`web_static/css/base.css`): `.bottom-nav { position: fixed; bottom: 0; z-index: 200; ... }`.
- Desktop `@media (min-width: 768px)`: `.bottom-nav { display: none; }`.
- `body.quick-edit-mode .bottom-nav { display: none !important; }` (with topbar/sidebar).
- `.main` already pads with `calc(var(--nav-h) + var(--safe-b) + 8px)`.

### Root causes to fix (implement all that apply)

| Cause | Fix |
|--------|-----|
| Covered by higher stacking (todo actions, floating add, pomo, shell) | Ensure `.bottom-nav` stays above page chrome: e.g. `z-index: 300` (or one consistent layer above todo sticky/actions, below modals ~400). Document the stack in a one-line CSS comment. |
| `quick-edit-mode` left on after inline edit | Clear `body.quick-edit-mode` on edit cancel, success, Escape, and page hide/`pageshow`. Grep for where the class is added; every path that sets it must clear it. |
| Content painted over the bar | Keep main bottom padding; ensure fixed todo action strips use `bottom: calc(var(--nav-h) + var(--safe-b))` if they are viewport-fixed, **or** keep actions in-row without covering the nav. |
| Accidental desktop breakpoint | Do not change 768px unless product asks; verify real phones still match `max-width: 767px`. |

### Acceptance — Bug A

- [ ] On a viewport ≤767px wide, `/todo` shows the five-item bottom nav at the bottom edge (above home indicator / safe area).
- [ ] Nav remains visible while scrolling the todo list.
- [ ] After completing or cancelling an inline/quick edit, nav is visible again (no stuck `quick-edit-mode`).
- [ ] Desktop ≥768px: bottom nav still hidden; sidebar unchanged.
- [ ] More menu and modals still appear above the nav (`z-index` order preserved).
- [ ] No regression: `body.quick-edit-mode` still hides nav **during** an active quick edit.

### Tests — Bug A

- CSS/layout: pin that `.bottom-nav` rule exists for default (mobile-first) and is `display: none` inside the desktop media query only.
- If JS sets `quick-edit-mode`, unit/jsdom test: add class → remove on the documented exit paths.
- Optional: snapshot or simple template test that `base.html` still contains `<nav class="bottom-nav">` and the five links.

---

## Bug B — `area:` key values duplicated

### Observed

- Todo lines accumulate multiple `area:…` tokens after edits/saves (e.g. `… area:work area:work` or `area:work area:health area:health`).

### Root cause (confirmed)

In `ptos_todo.py`:

1. **Parse:** on `area:` token, code **always** appends the token to `desc_parts` **and** sets `todo.area` when the slug is valid (`last wins` for multiple).
2. **Format:** `format_line` **always** appends `area:{todo.area}` when `todo.area` is set.

Round-trip:

```text
Task area:work
  → description="Task area:work", area="work"
  → format_line → "Task area:work area:work"
```

### Required behavior

| Input line | `todo.area` | `description` (semantic) | `format_line` output |
|------------|-------------|----------------------------|----------------------|
| `Buy milk area:work` | `work` | `Buy milk` (no `area:` token) | `Buy milk area:work` (exactly one) |
| `Task area:work area:health` | `health` | `Task` | `Task area:health` |
| `Task area:Work` (invalid slug) | `None` | keeps invalid token as prose if product still wants that, **or** leave as today for invalid-only — see below | no extra `area:` appended from `todo.area` |
| No area | `None` | unchanged | no `area:` |

**Canonical rule (implement this):**

- Treat valid `area:` like `due:` / `id:` / `rec:`: **structured field only**.
- On parse: **do not** put valid `area:` tokens into `description`.
- On parse: invalid `area:` tokens (bad slug) remain in `description` as literal text; `todo.area` unchanged by them.
- Multiple valid `area:`: **last wins**; earlier valid tokens are **not** kept in description.
- `format_line`: append **at most one** `area:{slug}` from `todo.area`.

Update AF2 tests that currently expect `"area:work" in t.description` for multi-area lines — they should expect description **without** those tokens and `area ==` last valid slug.

### Implementation sketch

**Parse branch** (replace “always preserve in description”):

```text
elif token.lower().startswith("area:"):
    val = token[5:]
    if _is_valid_area_slug(val):
        area = val          # last wins; do not append to desc_parts
    else:
        desc_parts.append(token)   # invalid / empty stays prose
```

**format_line:** keep single:

```text
if todo.area:
    parts.append(f"area:{todo.area}")
```

**UI / updates:** any path that sets area via API should set `todo.area` (or updates dict) and go through `format_line`, not string-concatenate another `area:`.

**Optional one-time cleanup (not required for merge):** a small helper or docs note that existing doubled tokens collapse on next edit because parse last-wins and format writes once. Optional migrate script is out of scope unless requested.

### Acceptance — Bug B

- [ ] `format_line(parse_todo_line("Task area:work"))` == `Task area:work` (stable; no doubling).
- [ ] `parse_todo_line("Task area:work area:health").area == "health"` and description has **no** `area:` tokens.
- [ ] Second parse of formatted output does not grow token count.
- [ ] Invalid `area:Work` does not set `.area`; does not invent a valid area on format.
- [ ] Projects, contexts, due, id, links unchanged.
- [ ] Areas index / filters still see the same slug set from `.area`.

### Tests — Bug B

Update/extend `tests/test_todo.py`:

- `test_parse_area_tag` — description is `Task`, not `Task area:work`.
- `test_parse_multiple_area_last_wins` — description has no `area:`; area is last valid.
- `test_format_roundtrip_area_stable` — parse → format → parse → format; string equal after first format.
- `test_format_does_not_duplicate_area` — explicit.
- Keep invalid slug / empty `area:` cases.

Add a service/web test only if an edit endpoint was concatenating `area:` into the raw line bypassing `format_line` (grep `area:` in `ptos_web.py` / `ptos_service.py` and fix those call sites).

---

---

## Bug C — Checkbox looks like an empty oval / missing

### Observed

- On mobile Todo rows, the complete control left of the title is a faint hollow oval or missing hit target (screenshot: empty circle beside “Repair shoes” and the following task).
- Priority chip (`A`) sits next to the broken control; hierarchy is unclear.

### Likely causes (investigate in order)

| Cause | Fix |
|--------|-----|
| Checkbox/input styled with only border, no fill/contrast in dark theme | Use theme tokens: visible border + background on unchecked; filled/checked state uses `--accent` or existing success token. Minimum contrast on `--card` / dark bg. |
| `appearance` / `-webkit-appearance` or size 0 / opacity | Restore native or custom control with explicit `width`/`height` ≥ 18px (prefer 20–22px touch target; hit area can be 44px via padding on label). |
| Label/input structure broken after utility-class migration | Ensure `<input type="checkbox">` (or role-equivalent button) is present in the row template and not `display:none` / zero-size utility by mistake. |
| SVG/icon complete control with `stroke` only and wrong color | Stroke/fill must use `currentColor` or `--text` / `--accent`, not a light-only gray. |

### Required behavior

- Unchecked: clearly visible square or circle control (product may keep circle if intentional; must not look “empty/broken”).
- Checked / complete action: obvious state change; tap still toggles complete via existing API.
- Touch target at least ~44×44 CSS px preferred; visual control ≥18px.
- Does not overlap priority chip or title; layout: `[complete] [priority?] title …`.

### Acceptance — Bug C

- [ ] Unchecked todo shows a visible complete control in light and dark themes.
- [ ] Control is tappable and still calls the existing complete/uncomplete path.
- [ ] No hollow “missing” oval that blends into the background.
- [ ] Desktop row complete control unchanged or improved consistently.

### Tests — Bug C

- Template/DOM pin: todo row markup includes the complete control (checkbox or documented button class).
- Optional CSS ratchet: complete control selectors do not use `opacity:0` / `width:0` / `display:none` in default state.
- Existing complete API tests remain green.

---

## Bug D — Row action overlap (next task + bottom)

### Observed

- Per-row actions (play / stop / link / edit / delete, etc.) sit on a strip that **collides with the next todo row** and/or sits in the zone of the **bottom nav**.
- Screenshot: action icons over the following task line (“call t v george…”).

### Required layout

**Mobile (≤767px):**

1. **Preferred:** actions on a **second line inside the same row** (under title/meta), full width of the row, with clear gap before the next row (`margin-bottom` / padding on `.todo-row` or equivalent).
2. **Alternative:** collapse into a single **⋯** menu (already used elsewhere on Todo for quieter rows) so only one control shows until expanded.
3. Actions must **not** use `position: fixed` to the viewport bottom unless offset by `calc(var(--nav-h) + var(--safe-b))` and only for a single focused row — prefer in-document flow.

**Desktop:** keep current denser layout if it does not overlap; do not break hover/action patterns.

### Implementation notes

- Grep todo row structure in `web_templates/todo.html`, `page_shell` todo partials, and related CSS (`.todo-actions`, `.todo-row`, shell list classes).
- Ensure last row in a group still clears the bottom nav via list/main padding (Bug A), not by overlapping the nav with actions.
- If actions were `position: absolute` relative to a non-tall row, give the row `min-height` or padding-bottom enough for the action strip.

### Acceptance — Bug D

- [ ] No action icon overlaps the **title or meta of the next row**.
- [ ] No action strip covers the **bottom nav**.
- [ ] Tappable targets remain usable (≥40px where possible).
- [ ] Complete + priority + title remain readable on one primary line.
- [ ] Desktop: no major regression in row actions.

### Tests — Bug D

- Hard to unit-test pixel overlap; pin structure instead:
  - Row actions container is **inside** the row element (not a sibling that floats over the next row).
  - Mobile CSS does not set viewport-`fixed` on `.todo-actions` without bottom offset (grep/guardrail test optional).
- Manual: Chrome device mode 390×844, two consecutive todos, expand/show actions, confirm gap.

---

## Files likely touched

| File | Why |
|------|-----|
| `ptos_todo.py` | Parse + format area rules |
| `tests/test_todo.py` | AF2 + round-trip |
| `web_static/css/base.css` | bottom-nav z-index / stacking comment |
| Todo / quick-edit JS (grep `quick-edit-mode`) | Clear class on exit |
| `web_static/css/page_shell.css` / todo CSS | Row actions layout, checkbox styles |
| `web_templates/todo.html` (and any todo row partial) | Checkbox markup, actions placement |
| `web_templates/base.html` | Only if nav markup broken (should not need changes) |

---

## Out of scope (follow-ups, do not block)

- Header “OS” fragment / long “changed … ago” wrapping.
- Filter stack density on mobile (Quick pick / Saved views always expanded).
- Redesign of priority chip visual language beyond not colliding with checkbox.

---

## Implementation order

1. **Bug B** (pure Python + tests) — fast, no visual ambiguity.
2. **Bug C** — checkbox visibility/contrast + touch target.
3. **Bug D** — row actions in-flow under title (or ⋯ menu); clear separation between rows.
4. **Bug A** — z-index + `quick-edit-mode` lifecycle; re-check that actions no longer cover the nav.
5. Manual pass on phone or Chrome device mode: `/todo` scroll, complete task, show row actions on two consecutive items, open More menu, confirm nav stays.

---

## Done when

- Area round-trip is stable (one `area:` max from structured field).
- Mobile bottom nav visible on Todo under normal use.
- Complete control visible and tappable (light + dark).
- Row actions do not overlap the next task or the bottom nav.
- Existing area/todo tests updated and green; no new inline-style/color ratchet regressions.
