# SPEC: Desktop app uses ptos-icon.ico (and the old desktop icon art is removed)

Status: ready to implement. Audience: the implementing agent.
Follow AGENTS.md: one task, a test per change, CHANGELOG entry, LF only, run
pytest and the node tests and report counts, never commit.

## Goal

The Windows desktop app (`desktop_app.py`, packaged with `ptos.spec`) shows the
same four-tile PTOS icon as the Android launcher and the web/PWA icon:
calendar, checklist, folder, chart on a navy rounded square.

## Source of truth

`ptos-icon.ico` in the repo root (supplied, do not edit, regenerate, resize or
recolour it). Facts about it:

- Frames: 16, 24, 32, 48, 64, 128 and 256 px, all 32-bit with alpha,
  PNG-compressed.
- Navy rounded square with transparent corners; tile colours are exactly
  `#DDF3FF` (calendar), `#FFD65B` (checklist), `#DCCBFF` (folder) and
  `#8CF0C2` (chart), matching the Android adaptive icon.

## Where the old desktop icon lives today (all must go)

1. `icon.ico` in the repo root: the old "P in a circle" logo. Used by
   `desktop_app.py::_icon_path()` (pywebview window icon) and by `ptos.spec`
   (bundled as data and used as the exe icon, with a silent
   `if os.path.exists(...) else None` fallback).
2. The system-tray icon is **not a file**. `desktop_app.py::_run_tray()` draws
   the old compass + "PT" monogram in code with `ImageDraw` (`_make_image()`,
   about 50 lines). It must load `ptos-icon.ico` instead.
3. `web_static/compass.svg`: the old logo artwork. Nothing references it. Delete
   it so it cannot be reused again.

## Required changes

1. Rename/replace: `ptos-icon.ico` (supplied file, name in lowercase exactly)
   goes in the repo root; delete `icon.ico` (`git rm`).
2. `desktop_app.py`
   - `_icon_path()` returns `ptos-icon.ico` (same `sys._MEIPASS` / script-dir
     logic as now).
   - In `_run_tray()`, drop `ImageDraw` from the import and replace the whole
     body of `_make_image()` with a loader for the 64px frame of
     `_icon_path()`. Reference implementation:

     ```python
     def _make_image():
         # Tray icon: the 64px frame of ptos-icon.ico (same artwork as the app icon)
         img = Image.open(_icon_path())
         try:
             img.size = (64, 64)   # select the 64x64 frame of the .ico
             img.load()
         except (ValueError, KeyError):
             pass                   # fall back to the default (largest) frame
         return img.convert("RGBA")
     ```
   - Keep everything else in the tray code (menu, `_open`, `_stop`) unchanged.
3. `ptos.spec`
   - `datas`: replace `("icon.ico", ".")` with `("ptos-icon.ico", ".")`.
   - `EXE(..., icon=...)`: use `icon="ptos-icon.ico"` with no
     `os.path.exists` fallback (a missing icon must fail the build, not ship
     an exe without an icon).
4. Delete `web_static/compass.svg`.
5. Nothing else references the old name (verified with `git grep`). The web
   notification icons (`web_static/js/pomodoro.js`, `sse.js`) use
   `/static/icon-192.png` and need no change.

## Tests

Add `tests/test_desktop_icon.py` (supplied; copy as is). It checks: the ICO
frames and 32-bit alpha, the tile colours at 256px and transparent corners,
`icon.ico` and `compass.svg` are gone, `desktop_app.py` and `ptos.spec` use
`ptos-icon.ico` (no `ImageDraw`, no fallback), and no other file still refers
to the old icon name. Each test must fail on current main.

## Verification

1. `python -m pytest tests/test_desktop_icon.py -q` -> 6 passed.
2. Full pytest and node suites: the only accepted failure is
   `tests/test_css_tokens.py::test_ratchet` (already failing on main).
3. On Windows (manual, after merge): run `build.bat`; the built `PTOS.exe`
   shows the new icon in Explorer and on the taskbar, and the tray icon and
   window icon match. Windows caches icons: if Explorer still shows the old
   one, rename the exe or restart Explorer / sign out.
4. Optional smoke test on Windows without building:
   `python -c "from PIL import Image; im=Image.open('ptos-icon.ico'); im.size=(64,64); im.load(); print(im.size)"`
   prints `(64, 64)`.
