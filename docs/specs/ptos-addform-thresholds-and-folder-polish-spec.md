# SPEC: Add form threshold bars, folder panel deviations, and restored section colours

Status: implemented in the worktree; optional T3 and manual visual checks remain.
Reviewed against commit 4a3a315 (2026-12-16, "Fix query folder management and layout").

Follow AGENTS.md hard rules: one task per change, a test per fix that fails
without it, a CHANGELOG entry per change, LF only, CSS tokens only, run
`python -m pytest tests/ -q` and `node --test tests/js/*.test.js` and report
counts, do not commit.

Baseline at 4a3a315: pytest 4316 passed, 11 skipped, 1 known failure
(`test_css_tokens::test_ratchet`, shadow 1 > baseline 0, also failing on
7115f83). Node 109/109 with jsdom installed. These must not get worse.

Order of work: T1, T2 (guard), F9 (quick, visual regression), F7, F8. T3 is optional.

---

## T1. Add form: threshold bars show no visual bar

Symptom: on `/add`, the Thresholds area shows the threshold name on the left and
the values and label on the right, with no bar between them.

Cause: not a logic bug. `_checkThresholds()` in `web_templates/add.html`
(around lines 711-768) gets correct data from `/api/thresholds/match` and
builds the row HTML in JS. The track is
`<div class="flex-1 min-w-120 h-14 bg-border rounded-7 overflow-hidden">` and
the fill is `<div class="h-full rounded-7" style="width:...%">`.
`.h-14` and `.h-full` have no CSS rule anywhere in `web_static/css`, so the
track and the fill are 0px tall. The track still takes `flex:1` width, which
pushes the values to the right edge. `fs-xs` on the same row and on the
"Thresholds" heading (`<div class="fs-xs text-muted mb-1">`) is also
undefined, and the wrapper uses undefined `mt-2`.

The Thresholds page, Home and `_threshold_bar.html` use the styled
`.thr-*` classes in `base.css` (`.thr-row`, `.thr-name`, `.thr-bar-wrap`,
`.thr-bar-bg`, `.thr-bar-fill.ok|warning|over|met`, `.thr-vals`,
`.thr-status.*`). `widgets.js` already builds bars with them. The add form
should do the same.

Fix:

1. Rebuild the row in `_checkThresholds()` with the existing classes:

   ```
   <div class="thr-row thr-compact">
     <span class="thr-name">NAME</span>
     <div class="thr-bar-wrap">
       <div class="thr-bar-bg">
         <div class="thr-bar-fill STATUS" style="width:PCT%"></div>
       </div>
     </div>
     <span class="thr-vals">RAW/TARGET UNIT</span>
     <span class="thr-status STATUS">LABEL</span>
   </div>
   ```
   - `STATUS` is the existing preview status: `ok`, `warning`, `over`, `met`.
     These already match the CSS, so drop the local `_thrColor` map and the
     inline `background` styles.
   - Only the dynamic `width` stays as an inline style (it already does in
     `widgets.js`).
   - Escape the name and unit before inserting them (use the same `esc()`
     helper as `widgets.js` or add a small one).
2. Add a compact modifier in `base.css` next to `.thr-*`: `.thr-compact`
   sets a smaller bar height (about 14px), `.thr-name` min-width around 100px
   and `.thr-bar-wrap` min-width around 120px, so the preview fits the narrow
   form. Use tokens. If the CSS token ratchet counts raw pixel values, use the
   nearest `--space-*` tokens instead of raw px, and do not raise the shadow
   count (the existing shadow failure must stay at exactly 1).
3. Replace the undefined classes in the Thresholds area of the template:
   `mt-2` and `fs-xs` on the wrapper and heading. Keep this scoped to the
   threshold preview with `.add-threshold-match-area` and
   `.add-threshold-match-heading`; do not introduce broad utilities as part
   of this fix.
4. Keep the existing preview behaviour: pending amount added for `count` and
   `sum_field`, WILL MEET / WILL BE OVER / WARN / OK labels, hide the area when
   there are no matches, debounce 300 ms.

Tests:
- Node (jsdom): with a mocked `fetch` returning two matches (one `max` that
  goes over, one `min` that will be met), the rendered DOM contains
  `.thr-bar-bg > .thr-bar-fill.over` with the computed width and a
  `.thr-status.over` label, and contains no `h-14` / `h-full`.
- Static pytest: every class token in the threshold block of `add.html` has a
  CSS rule (use the guard from T2 scoped to that block if T2 is not done yet).
- Existing threshold match tests keep passing.

Manual check (record in the notes): `/add` with a threshold-matching record on
a 360px viewport and on desktop; the bar track is visible, coloured by
status, and fills proportionally.

## T2. Guard: classes used in templates and JS must exist in CSS

Two undefined classes (`h-14`, `h-full`) hid a broken UI for weeks. A rough
scan of `web_templates/*.html` and `web_static/js/*.js` finds hundreds of
class tokens with no CSS rule (the test baseline records the exact set). That
count includes JS state classes, dynamically
built prefixes (`mt-`, `msg-`) and names that are only used as hooks, so treat
it as an upper bound, not a list of bugs. `add.html` alone references
`mt-1`, `mt-2`, `fs-xs`, `fw-400`, `ms-auto`, `p-0`, `rounded` and others with
no rules.

Add a ratchet test, in the style of `test_css_tokens.py`:

- Collect class tokens from `class="..."` attributes in templates and from
  string literals in `web_static/js/*.js` that build markup.
- Subtract tokens defined as selectors in `web_static/css/*.css`, a small
  allowlist of hook-only and state classes (with a comment each), and
  dynamic prefixes.
- Record the current count in a baseline file. The test fails if the count
  rises, or if a specific list of "must be defined" classes used by the
  threshold area (`thr-*`, plus whatever T1 uses) is not defined.
- Print the new offenders in the failure message.

This test must not require fixing the existing ~420 tokens in this change.
Optional follow-up: work the baseline down per page, starting with `add.html`.

## T3. Optional: share one threshold-bar renderer in JS

`widgets.js` (around line 333) and `add.html` each build bar markup. After T1
both use the same classes. Extract one `ThresholdBar.html(t, {compact})`
helper into a static JS file loaded by both, and add a node test for it. Skip
this if it risks widget regressions; T1 alone fixes the bug.

---

## F9. Restore the kind colours on the Queries page sections

Regression: the four collapsible sections on `/queries` (Queries, Metrics,
Dashboards, Thresholds) used to have a 3px coloured top border and a matching
section label colour. Both are gone since commit a23bbf7.

What existed (commit 7115f83, `web_templates/queries.html`), as inline styles:

| Section | Top border (3px solid) | Label colour |
|---|---|---|
| Queries | `var(--accent)` | `var(--accent)` |
| Metrics | `var(--success)` | `var(--success)` |
| Dashboards | `var(--warn)` | `var(--warn)` |
| Thresholds | `var(--hl-error)` | `var(--hl-error)` |

Cause: a23bbf7 removed the inline styles (to satisfy the inline-style ratchet)
but added no CSS to replace them. The sections now use plain `.chip-section`
(1px border all round, label inherits the default colour), so the four kinds
look identical. Nothing in `base.css` or `components.css` defines the colours.

Fix (CSS classes, no inline styles):

1. In `queries.html`, add a kind modifier class to each section:
   `chip-section chip-section-queries`, `chip-section-metrics`,
   `chip-section-dashboards`, `chip-section-thresholds`. Keep the existing
   `collapsed` class, `onclick` and ids unchanged.
2. In `base.css` next to the `.chip-section` rules, add:

   ```
   .chip-section-queries    { border-top:3px solid var(--accent); }
   .chip-section-metrics    { border-top:3px solid var(--success); }
   .chip-section-dashboards { border-top:3px solid var(--warn); }
   .chip-section-thresholds { border-top:3px solid var(--hl-error); }
   .chip-section-queries    .chip-section-label { color:var(--accent); }
   .chip-section-metrics    .chip-section-label { color:var(--success); }
   .chip-section-dashboards .chip-section-label { color:var(--warn); }
   .chip-section-thresholds .chip-section-label { color:var(--hl-error); }
   ```
   Use the same tokens as before so the look is restored exactly. (The Q/M/D/T
   kind badges in the folder tree use `--error` for thresholds, not
   `--hl-error`. Both are reds; leave it unless you want one token everywhere.)
3. The colours must still show when a section is collapsed (the border is on
   the section element, so it does) and in light and dark themes (tokens
   already cover both).
4. Do not reintroduce `style="border-top:..."` in the template, and do not
   raise the inline-style ratchet.

Tests:
- Static template test: the four sections in `queries.html` carry
  `chip-section-queries|metrics|dashboards|thresholds` (the metrics,
  dashboards and thresholds sections are conditional, so test with data for
  all four) and have no inline `border-top`.
- Static CSS test: each modifier has a `border-top:3px solid var(--...)` rule
  and a `.chip-section-label` colour rule with the token from the table above.
- Existing `test_schema_builder.py` tests on other pages' inline `border-top`
  stay unchanged; they are not part of this change.

Manual check: `/queries` with all four kinds present; each section shows its
coloured top bar and label, collapsed and expanded, in both themes.

## F7. Folder panel default state must come from CSS, not JS

Current behaviour (4a3a315): `.folder-tree:not(.open) .folder-tree-body
{ display:none; }` applies at every width, and `queries_controller.js` opens
the panel on desktop after load (`_setFolderTreeOpen(!_isMobile())`, around
line 194). So on desktop the panel is hidden until the script runs, then pops
open and shifts the layout. Without JS it stays hidden everywhere.

Required behaviour: server-rendered HTML has no state class. The right default
is chosen by CSS, so there is no flash on either size.

1. CSS:
   ```
   .folder-tree-body { display:block; }
   @media (max-width:767px) {
     .folder-tree:not(.open) .folder-tree-body { display:none; }
   }
   @media (min-width:768px) {
     .folder-tree.collapsed .folder-tree-body { display:none; }
   }
   ```
   Remove the global `.folder-tree:not(.open) ...` rule.
2. JS: `_setFolderTreeOpen(open)` toggles both `.open` (= open) and
   `.collapsed` (= !open) and sets `aria-expanded`. Do not set any class at
   load. At load only sync `aria-expanded` to the effective state
   (closed on mobile, open on desktop).
3. Add a `matchMedia("(max-width: 767px)")` change listener that re-syncs
   `aria-expanded` when the viewport crosses the breakpoint (rotation,
   desktop window resize). Do not change the visible state in the handler;
   the CSS already decides it.
4. Keep all F4 behaviour: toggle by Enter/Space and click, close after
   choosing a folder or entering select mode on mobile, summary line stays in
   sync.

Tests:
- Update `tests/test_query_folders.py` (line ~309 asserts the old global rule
  string) to assert the three CSS rules above, and that `queries.html` renders
  the tree with neither `open` nor `collapsed`.
- Node: no class change at load on mobile or desktop (only `aria-expanded`);
  toggling on desktop sets `.collapsed` and hides, toggling on mobile sets
  `.open` and shows; crossing the breakpoint re-syncs `aria-expanded`.
- Keep the existing desktop "starts open and can be collapsed" and mobile
  "closes after selecting" tests passing.

## F8. Keep Manage items inside the collapsible folder panel

The user explicitly asked for both Manage items and New folder to stay inside
the collapsible folder panel. Keep that placement; moving Manage items back to
the header would reverse the requested compact layout.

Required behaviour:

1. Keep exactly one Manage items control in `.folder-tree-body`, beside New
   folder and the folder actions. Do not add a header copy.
2. Entering select mode on mobile closes the panel, as it does today.
3. `?manage=1` still enters select mode on load.

Tests:
- Static template test: exactly one Manage items button, located in
  `.folder-tree-body`.

---

## Acceptance

1. `/add`: a matching threshold shows a visible, coloured bar between name and
   values, in light and dark themes, on mobile and desktop.
2. A new ratchet test fails if a template or JS file adds a class with no CSS
   rule, and the threshold area's classes are all defined.
3. Queries page: the four sections show their colours again (accent,
   success, warn, hl-error) as a top bar and label, with no inline styles.
4. Queries page: no layout jump on load on desktop or mobile; correct default
   state with JavaScript disabled for the HTML (mobile closed, desktop open).
5. Manage items and New folder stay inside the collapsible folder panel.
6. pytest: no new failures beyond the 1 baseline one. Node: all pass. Report
   the counts.

## Out of scope

Rewriting other pages' undefined classes (only the baseline ratchet), drag and
drop folders, empty-folder persistence, pinned/recent rows.
