# PTOS Mobile Layout Specification

**Status:** Ready for implementation  
**Scope:** Responsive presentation and mobile interaction only  
**Primary reference:** User-provided PTOS Android screenshots (19 December 2026)  
**Target repository:** `godwinburby/ptos`

## 1. Objective

Improve PTOS on narrow screens, especially Android WebView, so that useful content occupies more of the visible screen. The current mobile interface often spends too much vertical space on filters, toolbars, controls, card padding and headings before the user reaches the records, journal text or calendar content.

The goal is **higher information density without making the interface cramped**. Keep controls readable and comfortably tappable. Prefer collapsing secondary controls, reducing redundant spacing and using responsive layouts over indiscriminately shrinking every element.

This is a presentation task. Do not change the record model, file formats, query semantics, data flow, business rules, server routes or application architecture.

## 2. Mandatory project rules

Before editing, read the current `AGENTS.md` and follow it. In particular:

- Read neighbouring templates, CSS and JavaScript before changing them.
- Use existing CSS design tokens; do not introduce hardcoded colours, radii, shadows or font sizes.
- Every product behaviour change must have a regression test in `tests/`.
- Product-file changes require a `CHANGELOG.md` entry in the same implementation change.
- Keep LF line endings and make targeted edits.
- Do not introduce a framework, build step, dependency or duplicated mobile-only application.
- Do not commit unless the user explicitly asks. Leave implementation changes available for review.
- Run both required suites before reporting completion:
  - `python -m pytest tests/ -q`
  - `node --test tests/js/*.test.js`
  Report actual test counts and failures; do not claim tests passed if they were not run.

This file is a specification, not permission to expand scope.

## 3. Design principles

1. **Content first:** records, journal text, previews and calendar entries receive the most screen area.
2. **Progressive disclosure:** secondary filters and management controls can be collapsed on mobile.
3. **Desktop preservation:** desktop layout and default behaviour should remain unchanged unless a shared fix is demonstrably safe.
4. **No lost state:** collapsing a section must never clear a selected filter, query, date, input, editor content or other state.
5. **Touch-friendly:** compact does not mean tiny. Keep interactive targets comfortably tappable; aim for approximately 40–44 CSS px where practical.
6. **No horizontal page scrolling:** constrain the page itself to the viewport. Wide data tables may scroll within their own container.
7. **Consistent but contextual:** establish shared mobile spacing/layout rules, then add small page-specific rules where the page genuinely needs them.
8. **Accessible controls:** collapsible sections must be keyboard operable and expose their expanded state through appropriate semantics such as `aria-expanded`.

## 4. Responsive foundation — all pages

Create or refine a coherent mobile breakpoint layer using the project's existing breakpoint conventions (currently many components use 767px). Inspect the global shell and existing CSS before deciding where rules belong. Avoid scattering conflicting media queries across unrelated files.

On narrow screens:

- Reduce excessive page-level horizontal padding and large gaps between sections.
- Reduce oversized card padding and unnecessary vertical margins while retaining clear visual grouping.
- Make page headings and secondary labels proportionate to the available width. Do not globally shrink body text.
- Let action rows wrap cleanly, with sensible spacing and no clipped buttons.
- Ensure form fields and selects fit the available width; stack fields when columns become too narrow.
- Keep card contents from forcing the page wider than the viewport (`min-width: 0`, wrapping and local overflow where appropriate).
- Make wide tables horizontally scroll inside their table wrapper rather than widening the whole page. Keep key columns usable and avoid breaking existing table actions.
- Check fixed/floating elements, including bottom navigation, floating Add and the Pomodoro pill, for overlap with content and each other.
- Respect Android safe-area insets and the bottom navigation's occupied space. The last row/content must remain reachable and not be hidden behind fixed UI.
- Do not reduce touch targets simply to save vertical space.

Do not add a global rule that blindly changes every `.card`, `.btn`, heading or input. Audit the existing component styles and apply targeted, token-based overrides.

## 5. Queries page

### Current behaviour

In `web_templates/queries.html`, the `.chip-section-queries` section is expanded by default. Metrics, dashboards and thresholds are already initially collapsed. The page also has the Group by kind control, folders, time override and query actions.

### Required mobile behaviour

- On mobile only, the **Queries chip section starts collapsed** so it does not occupy the top of the screen by default.
- Keep the desktop default unchanged: Queries remains expanded on desktop.
- Keep the Queries section header visible and easy to tap. It should clearly communicate whether it is expanded or collapsed.
- Expanding it must reveal the existing query chips without changing query data or behaviour.
- Preserve folder selection, search text, group-by-kind state, time override and any selected query.
- Do not collapse the entire Queries page, hide the search box or remove access to query chips.
- Do not change the initial state of Metrics, Dashboards or Thresholds unless required for a consistent existing pattern.

### State and resize behaviour

Determine the initial state from the viewport at page initialisation. Do not repeatedly force the section closed on every resize/orientation event: that would override an intentional user action. If the user expands or collapses it, respect that choice for the current page session. When returning to desktop sizing, restore the desktop presentation without destroying the user's state.

Inspect the existing `toggleSection(this)` implementation and its CSS before modifying it. Prefer reusing the established collapse mechanism.

## 6. Browse page

### Current behaviour

`web_templates/browse.html` hosts the FilterBuilder in `#browse-filter`. `web_static/js/filter_builder.js` currently renders the TYPE label and the full row of type chips (including “all types”) immediately.

### Required mobile behaviour

- On mobile only, place the TYPE label and its chips inside a **collapsible Type filter section**.
- The Type filter section starts collapsed on mobile and remains expanded/visible as it is today on desktop.
- Its collapsed header should show a useful summary of the current selection (for example, “All types” or the selected type) so the user can understand the active scope without opening it.
- Opening the section reveals the existing type chips, including “all types”.
- Selecting a type must retain the existing FilterBuilder behaviour, active-chip rendering, expression synchronisation, field/tag loading and automatic browse execution.
- Collapsing/expanding the section must not clear the selected type, active filters, WHERE expression, search, time, grouping or sorting.
- The existing clear action must continue to work exactly as before.
- The control must remain usable when there are many record types and the chip list wraps across multiple rows.

### Implementation guidance

Prefer a small, explicit presentation hook in FilterBuilder (or a wrapper around its rendered TYPE block) over brittle DOM selectors that depend on generated markup order. Keep the filter logic and state inside FilterBuilder. Do not duplicate the type list in the template or introduce a second filtering implementation.

If the user has already selected a type, the collapsed summary must reflect that selected type. Do not silently auto-clear or change filters when the section is collapsed.

## 7. Journal and shared Markdown editor

### Current behaviour

The Journal page (`web_templates/journal.html`) includes the shared `_markdown_editor.html` partial. The same partial is also used by other Markdown editing surfaces, so changes to it may affect Notes. The partial currently has a wrapping toolbar with Edit, Colour, Preview, Blocks, Insert view and Split controls, followed by the editor/preview panes.

### Required mobile behaviour

**Journal page controls**

- Make date navigation more compact: previous/next controls, date and TODAY indicator should use less vertical space while remaining clear and tappable.
- Avoid oversized gaps between the date controls, editor toolbar and editor content.
- Keep date selection and previous/next navigation fully functional.

**Markdown toolbar**

- Reduce the toolbar's vertical footprint on mobile.
- Keep all existing actions available: Edit, Colour, Preview, Blocks, Insert view and Split where supported.
- Prefer compact button sizing and a single compact row that can horizontally scroll when needed, or another space-efficient arrangement that does not wrap into multiple tall rows.
- Do not remove labels if doing so makes controls ambiguous. If icon-only controls are used, provide accessible names and tooltips/title text.
- Keep the active mode visually clear and ensure every control remains reachable by touch and keyboard.
- Conflict actions and save-status messages must remain readable and must not be clipped.

**Editor and preview**

- Give the text editor or active preview the maximum practical available width.
- Reduce excessive internal padding only modestly; keep text comfortable to read and edit.
- Preserve the current responsive stacked behaviour for panes on mobile. Do not introduce a side-by-side split layout on narrow screens.
- Ensure the editor's usable height is appropriate on a phone. Avoid a fixed height that clips content or causes nested scrolling problems; retain the ability to scroll and resize where currently supported.
- Preview content, code blocks, tables, embeds and task-list controls must remain usable on narrow screens. Wide content may scroll inside its own region.
- Preserve autosave, manual save, conflict handling, undo/redo, toolbar insertion, slash menu, block editing, preview rendering and task checkbox behaviour.

Because the partial is shared, inspect every caller and test Journal and Notes. Do not unintentionally change desktop editor layout or mode behaviour.

## 8. Calendar page

### Current behaviour

`web_templates/calendar.html` renders a seven-column monthly grid, month navigation, calendar selector, record count and expandable day details. The calendar-management UI is included through the existing calendar management component elsewhere in the page shell.

### Required mobile behaviour

- Compact the calendar header and controls so they do not consume unnecessary vertical space.
- Arrange month navigation, month label, calendar selector and record count cleanly on narrow widths. Avoid awkward wrapping and overflow.
- Reduce excessive cell padding/gaps while keeping dates readable and day cells easy to tap.
- Preserve the seven-day monthly overview and all existing date navigation and day-expansion behaviour.
- Make event chips legible within narrow cells. Avoid relying on long text that is inevitably clipped; show a sensible short label/count and let the expanded day detail reveal full information.
- Ensure expanded day details and the “Open day in Browse” action remain usable and do not get clipped by the fixed bottom navigation.
- Make the “Manage calendars” section initially collapsed on mobile if it is currently expanded by default; keep desktop behaviour unchanged. Use its existing disclosure pattern if available.

### Optional agenda/list presentation

A mobile agenda/list view may be added only if it can be built cleanly from the existing calendar data already supplied to the template, without new server routes, duplicated query logic or a second source of truth. It must not replace the monthly grid. If implementing it would expand scope or create a maintenance burden, defer it and focus on making the existing monthly grid and expanded-day details usable.

## 9. Other Markdown and content pages

The shared Markdown editor changes should be checked on Notes as well as Journal. Other content-heavy pages should benefit from the shared responsive foundation: cards, forms, page headers, action groups and data tables should fit the viewport and use space efficiently.

Do not redesign unrelated pages individually in this task. If a page-specific defect is discovered, fix it only when it is a direct consequence of the shared mobile rules and can be covered by a focused regression test.

## 10. Desktop and Android compatibility

- Desktop layout at widths of 768px and above must retain its current information architecture and default expanded/collapsed states.
- Validate the mobile experience in a real Android WebView or the closest available browser environment.
- Avoid relying on hover for essential controls.
- Test portrait orientation and a narrow landscape viewport.
- Do not add Android-native code or change the PTOS Android wrapper. The Android app displays the PTOS web UI; the responsive work belongs in this PTOS repository.

## 11. Testing requirements

Add focused automated regression tests for the new responsive behaviour and any changed interaction logic. Tests should fail if the mobile-only defaults or collapse-state preservation regress.

At minimum, cover:

1. Queries: mobile initial collapsed state; desktop initial expanded state; toggling still reveals chips; existing query actions remain intact.
2. Browse: mobile Type section initial collapsed state; desktop visible state; active type summary updates; toggling does not clear the selected type or other filter state.
3. Markdown editor: toolbar controls remain present and operable; mobile layout rules apply; desktop mode/layout remains intact; shared Notes editor is not broken.
4. Calendar: responsive classes/rules exist for narrow viewports; calendar data, date navigation and day expansion remain unchanged; mobile Manage calendars disclosure works if its default is changed.
5. Shared layout: no page-level horizontal overflow at narrow widths; bottom navigation/floating controls do not obscure the last content.

Use the project's existing testing patterns. For JavaScript behaviour, add/update tests under `tests/js/` where appropriate. For template/CSS behaviour, use existing Python test conventions and add browser-level tests only if the repository already has a suitable harness. Do not add a large browser-testing dependency just for this task.

### Manual visual QA

Capture before/after screenshots at representative CSS viewport widths:

- 320px (small phone)
- 360px
- 390px
- 412px
- 768px (breakpoint/desktop transition)
- 1024px or wider

Review at least:

- Queries page with its Queries section initially collapsed on mobile.
- Browse page with Type filters initially collapsed and with the filter section expanded.
- Journal in Edit and Preview modes.
- Notes editor, because it shares the Markdown editor partial.
- Calendar month view and an expanded day with multiple records.
- A page with a wide records table.
- Bottom navigation and floating Add/Pomodoro controls.

Compare with the supplied screenshots. The success criterion is that the user reaches meaningful content sooner, not merely that all elements are smaller.

## 12. Acceptance criteria

The work is ready for review only when all of the following are true:

- [ ] Queries section is collapsed by default on mobile and expanded by default on desktop.
- [ ] Browse Type filters are collapsible and initially closed on mobile, visible on desktop.
- [ ] Collapsing either section never clears filters, selections or query state.
- [ ] Shared mobile CSS makes pages more space-efficient without shrinking body text indiscriminately.
- [ ] Journal date controls and Markdown toolbar occupy less vertical space on mobile.
- [ ] Markdown editor and preview receive more usable screen area; all existing modes and actions still work.
- [ ] Calendar controls and grid are usable on mobile; day details remain accessible.
- [ ] Notes editor remains correct after shared editor changes.
- [ ] No page-level horizontal overflow or fixed-navigation overlap at tested phone widths.
- [ ] Desktop screenshots/layout remain materially unchanged.
- [ ] Focused regression tests are added and pass.
- [ ] Full Python and JavaScript test suites pass, with actual counts reported.
- [ ] `CHANGELOG.md` includes an entry for the product-file changes.
- [ ] Only files relevant to this responsive-layout task are changed.

## 13. Suggested implementation sequence

1. Audit current shell, CSS tokens, responsive breakpoints, and existing collapse/disclosure patterns.
2. Implement and verify the shared responsive foundation.
3. Implement Queries and Browse mobile-only disclosure behaviour, including state-preservation tests.
4. Compact the shared Markdown toolbar/editor and verify both Journal and Notes.
5. Improve Calendar mobile layout and its management disclosure.
6. Add/finish regression tests, update `CHANGELOG.md`, run both full test suites.
7. Capture the requested before/after screenshots and report any deferred optional work (especially agenda view).

Keep the changes focused. Do not refactor unrelated code while touching these areas.
