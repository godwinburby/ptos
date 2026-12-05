# SPEC: Generic sync conflict detection (any backup/sync app)

**Repo:** godwinburby/ptos  
**Primary file today:** `ptos.py` — `find_sync_conflicts`, `_strip_conflict_suffix`, `_parse_conflict_meta`, `_classify_conflict`  
**Consumers:** `ptos_cli.py` (`--resolve-conflicts`), web Conflicts UI (same dict shape)  
**Goal:** Detect conflict *siblings* from **any** sync/backup tool using one generic algorithm. No new per-app match list required for detection to work.

---

## 0. Current behaviour (baseline — do not break)

### `find_sync_conflicts()` (today)

```text
Scan: records/, todo/, journal/, notes/
Skip: .stversions dirs, .trashed-* files
Gate:  "conflict" in filename.lower()     ← THIS MISSES ONEDRIVE
Ext:   .log / .txt / .md  OR  .conflictN (rclone)
Pair:  original_path = strip markers from conflict name
Return: list of {
  original_path, conflict_path, file_type, device, detected_at
}
```

### `_strip_conflict_suffix(fname)` (today — pattern catalog)

| Pattern | Example |
|---------|---------|
| rclone ext | `2026.log.conflict1` → `2026.log` |
| Syncthing | `2026.sync-conflict-20261203-153045-ABCDEFG.log` → `2026.log` |
| Nextcloud | `2026 (conflict 2026-12-03-15-30-45).log` → `2026.log` |
| fallback | strip after `.conflict` on stem |

### What fails today

OneDrive (and similar) often produces:

```text
2026.log
2026-DESKTOP-ABC123.log          ← no substring "conflict"
```

These never enter `find_sync_conflicts` because of the `"conflict" in name` gate.

### What already works and must remain

- Syncthing / Nextcloud / rclone names that contain `conflict`
- `diff_records_conflict` / `diff_todos_conflict` / note file resolve
- CLI `_handle_resolve_conflicts` and finalize/import helpers
- Return dict keys: `original_path`, `conflict_path`, `file_type`, `device`, `detected_at`

---

## 1. Design: one generic algorithm (not per-app rules)

**Invariant used by almost every sync tool:**

> When two devices disagree, the tool keeps the original path **and** writes a **sibling file in the same folder** whose name is the original stem **plus decoration**, same extension (or rclone’s `.conflictN` extension form).

Detection must be:

1. **Generic sibling similarity** (primary for tools that omit the word `conflict`)
2. **Existing `"conflict" in name` path** (kept as fast path / metadata-rich path)

Do **not** add `if onedrive: … elif dropbox: …`. Optional pattern helpers may remain only to **strip** known stems or parse device/time when present.

---

## 2. Generic pairing algorithm

### 2.1 Inputs

For each scanned directory (same roots as today):

- List files (respect existing skips: `.stversions`, `.trashed-*`)
- Group by **parent directory** + **logical extension**

**Logical extension:**

- Normal: `.log`, `.txt`, `.md` (as today per tree)
- rclone: treat `name.log.conflict1` as belonging to the `.log` group (already partially handled)

### 2.2 Name parts

```text
fname → (stem, ext)
  ext  = final suffix including dot, lowercased
  stem = fname without that suffix
```

For rclone `2026.log.conflict1`: logical original stem/ext is recovered as today (`2026` + `.log`).

### 2.3 Canonical vs candidate

Within one directory and one logical extension:

**Canonical** = a file whose stem has **no decoration** (see 2.4), **or** an exact expected PTOS name when present:

- records: `{year}.log` (e.g. `2026.log`)
- todo: `todo.txt`, `done.txt`
- notes/journal: undecorated `.md` names

**Conflict candidate** = another file in the same dir such that:

```text
candidate.stem == canonical.stem + decoration
```

where `decoration` starts with a separator and is non-empty:

```text
separator ∈ { "-", "_", " ", ".", "(" }
```

Examples (canonical `2026` + `.log`):

| Candidate stem | Matched? |
|----------------|----------|
| `2026-DESKTOP-ABC123` | yes |
| `2026.sync-conflict-20261203-153045-XYZ` | yes |
| `2026 (conflicted copy)` | yes |
| `2026 (conflict 2026-12-03-15-30-45)` | yes |
| `2026.conflict1` (if not already handled as ext) | yes |
| `2026-summary` | **no** if `summary` is a safe suffix (§2.5) |
| `2025` | no (not prefix+decoration) |
| `2026` | no (identical — not a sibling conflict file) |

### 2.4 What counts as decoration (generic, not vendor list)

After removing `canonical.stem + separator`, the **remainder** `noise` must be non-empty and satisfy **at least one**:

| Signal | Examples |
|--------|----------|
| Contains `conflict` or `copy` (case-insensitive) | `conflicted copy`, `sync-conflict-…` |
| Device-like token | `DESKTOP-…`, `LAPTOP-…`, or a token len ≥ 6 of `[A-Za-z0-9-]` |
| Datetime-like | `YYYYMMDD`, `YYYY-MM-DD`, `HHMMSS`, `YYYYMMDD-HHMMSS` |
| Numeric conflict index | `conflict1`, trailing `(1)` only with other signals |

**Do not** maintain a map of app → regex as the *required* path. Signals above are structural.

### 2.5 Safe suffixes (false-positive guard)

If `noise` is a **single** token in the safe set (case-insensitive), **do not** pair:

```text
default safe_suffixes =
  summary, archive, backup, bak, old, draft, copy
```

Note: bare `copy` as *only* token is safe; `conflicted copy` / `(conflicted copy from X)` still matches via the `conflict` signal.

Optional config later; defaults must work with zero config.

### 2.6 Pair construction

For each (canonical, candidate) pair that passes §2.3–2.5:

```python
{
  "original_path": <rel path of canonical>,
  "conflict_path": <rel path of candidate>,
  "file_type": _classify_conflict(...),  # existing
  "device": ...,       # from _parse_conflict_meta if any, else None
  "detected_at": ...,  # from meta if any, else None
}
```

If several candidates share one canonical, emit **one result dict per candidate** (same as multiple Syncthing conflicts today).

### 2.7 Merge with existing fast path

Recommended implementation order inside `find_sync_conflicts`:

1. **Pass A (existing):** `"conflict" in fname.lower()` → strip via `_strip_conflict_suffix` → append results (unchanged behaviour).
2. **Pass B (new):** similarity algorithm §2 → append pairs **not already listed** (same `conflict_path` dedupe).

Pass A keeps rich Syncthing/Nextcloud metadata. Pass B catches OneDrive-style names.

---

## 3. Updates to helpers

### 3.1 `_strip_conflict_suffix`

Keep current patterns. **Optionally** add a generic fallback used when Pass B knows the canonical:

```text
if candidate starts with canonical_stem + separator:
    return canonical_stem + original_ext
```

Do not require this for pairing if Pass B already knows both paths.

### 3.2 `_parse_conflict_meta`

Keep Syncthing/Nextcloud parsing. For unknown decorations, return `(None, None)` — already fine.

### 3.3 Do **not** change

- `diff_records_conflict`, `diff_todos_conflict`, hint similarity (`_HINT_MIN_SIMILARITY`)
- `remove_conflict_lines`, `finalize_conflict_file`, `import_all_conflict`
- CLI resolve loop contract

---

## 4. Tests

### Regression (must still pass)

- Syncthing name with `sync-conflict-…` → pair, original recovered
- Nextcloud `(conflict YYYY-…)` → pair
- rclone `name.log.conflict1` → pair
- `"conflict" in name` gate still finds those files

### New (similarity)

- `2026.log` + `2026-DESKTOP-ABC123.log` → one pair, original `…/2026.log`
- `todo.txt` + `todo (conflicted copy).txt` → pair
- `2026.log` + `2026.sync-conflict-20261203-120000-ABCDEFG.log` → still one pair (either pass)

### Negatives

- `2026.log` + `2026-summary.log` → **no** pair
- `2026.log` + `2025.log` → no pair
- `2026.log` + `2026.toml` → no pair (wrong tree/ext)
- Only `2026-DESKTOP-X.log` present, no canonical → no pair

Use temp dirs under tests; no live OneDrive/Syncthing required.

---

## 5. Acceptance criteria

1. Existing Syncthing/Nextcloud/rclone conflicts still detected and resolvable.
2. OneDrive-style `stem-PCNAME.ext` next to `stem.ext` detected **without** the word `conflict` in the filename.
3. No per-app `if vendor` branch required for detection.
4. Safe suffixes do not create false pairs.
5. Result dict shape unchanged for CLI/web.
6. Tests in §4 pass.

---

## 6. Out of scope

- Embedding OneDrive/Syncthing clients
- Auto-merge without user action
- Changing record/todo formats
- Renaming OneDrive files to Syncthing style

---

## 7. Implementation order for the coding agent

1. Read `find_sync_conflicts`, `_strip_conflict_suffix`, `_parse_conflict_meta`, `_classify_conflict` in `ptos.py`.
2. Add pure helpers, e.g. `_name_parts`, `_is_safe_suffix`, `_decoration_noise`, `_pair_similar_siblings(dir, files, extensions)`.
3. Call Pass B from `find_sync_conflicts` after Pass A; dedupe by `conflict_path`.
4. Add unit tests §4 (mirror style of `tests/test_conflict_multiset.py` if present).
5. Manually drop a fake `2026-DESKTOP-TEST.log` beside `2026.log` and confirm CLI `--resolve-conflicts` / Conflicts page lists it.

---

## 8. One-sentence summary

**Keep the current `"conflict" in name` scanner, and add a generic same-folder / same-extension / stem+decoration sibling detector so OneDrive and any future backup app work without a new vendor-specific match rule.**
