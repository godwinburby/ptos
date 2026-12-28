import contextlib
import errno
import os
import socket
import sys
import datetime as dt
import time
import tomllib
import re
import shutil
import subprocess
import uuid
import zipfile
import tempfile
import fnmatch
import json
import threading
import copy

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")

# --------------------------------------------------
# Paths
# --------------------------------------------------

_home = os.environ.get("PTOS_HOME")
if _home:
    _home = os.path.expanduser(_home)
DESKTOP_MODE = os.environ.get("DESKTOP_MODE") == "1"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

if not _home:
    bootstrap = os.path.join(SCRIPT_DIR, ".ptos_home")
    if os.path.isfile(bootstrap):
        with open(bootstrap, encoding="utf-8") as f:
            path = f.readline().strip()
        if path:
            path = os.path.expanduser(path)
            if os.path.isdir(path):
                _home = path

if _home:
    BASE_DIR = _home
elif DESKTOP_MODE:
    BASE_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'ptos')
else:
    BASE_DIR = SCRIPT_DIR

if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
    STARTER_DIR = os.path.join(sys._MEIPASS, 'starters')
else:
    STARTER_DIR = os.path.join(SCRIPT_DIR, 'starters')

CONFIG_DIR   = os.path.join(BASE_DIR, "config")
RECORDS_DIR  = os.path.join(BASE_DIR, "records")
JOURNAL_DIR  = os.path.join(BASE_DIR, "journal")
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
EXPORTS_DIR  = os.path.join(BASE_DIR, "exports")
_default_backup_dir = os.path.join(
    os.path.dirname(os.path.normpath(BASE_DIR)), "ptos-backups")
BACKUP_DIR   = os.environ.get("PTOS_BACKUP_DIR", _default_backup_dir)
TODO_DIR     = os.path.join(BASE_DIR, "todo")
TODO_PATH    = os.path.join(TODO_DIR, "todo.txt")
DONE_PATH    = os.path.join(TODO_DIR, "done.txt")
NOTES_DIR    = os.path.join(BASE_DIR, "notes")
BACKUP_FOLDERS = ["records", "config", "templates", "journal", "todo", "notes"]
MAX_BACKUPS = 10  # Keep last 10 backups
BACKUP_MANIFEST = "ptos-manifest.json"
BACKUP_FORMAT = "ptos-backup"
BACKUP_FORMAT_VERSION = 1
BACKUP_MAX_ENTRIES = 20000
BACKUP_MAX_UNCOMPRESSED = 8 * 1024 * 1024 * 1024
BACKUP_MAX_RATIO = 1000

VERSION_FILE = os.path.join(SCRIPT_DIR, ".version")
GITHUB_REPO = "godwinburby/ptos"
GITHUB_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/commits/main"


def _glob_match(pattern, text):
    if '*' not in pattern and '?' not in pattern:
        return pattern.lower() in text.lower()
    regex = fnmatch.translate(pattern.lower())
    regex = regex.replace(r'\Z', '')
    return re.search(regex, text.lower())


def _is_writer_leftover(name):
    """True for file-writer leftovers a walk must ignore: .bak recovery
    copies, unique .tmp temps, and sidecar .lock files (locks of a note,
    todo or config file being rewritten right now)."""
    return (name.endswith(".bak") or name.endswith(".tmp")
            or name.endswith(".lock"))


def _sweep_writer_leftovers(root):
    """Delete writer leftovers anywhere under *root* — backups made before
    the walks skipped .lock could carry sidecar files, and restoring them
    would drop stale locks next to live data."""
    for walk_root, _dirs, files in os.walk(root):
        for f in files:
            if _is_writer_leftover(f):
                try:
                    os.remove(os.path.join(walk_root, f))
                except OSError:
                    pass


class PTOSError(Exception):
    """Raised instead of sys.exit() so callers can handle gracefully."""
    pass


class FileBusyError(PTOSError):
    """file_lock could not be acquired within its timeout (web: HTTP 423)."""
    pass


def get_log_files():
    """Get list of log files from records/, excluding conflict files.
    Returns relative paths from RECORDS_DIR — flat files like '2026.log'
    and one-level-deep type-grouped files like 'followup/2026.log'."""
    cached = _CACHE.get("log_files")
    if cached is not None:
        return cached
    if not os.path.isdir(RECORDS_DIR):
        _CACHE["log_files"] = []
        return []
    files = []
    for entry in os.listdir(RECORDS_DIR):
        full = os.path.join(RECORDS_DIR, entry)
        if os.path.isfile(full) and entry.endswith(".log") and "conflict" not in entry.lower():
            files.append(entry)
        elif os.path.isdir(full):
            for sub in os.listdir(full):
                sub_full = os.path.join(full, sub)
                if os.path.isfile(sub_full) and sub.endswith(".log") and "conflict" not in sub.lower():
                    files.append(os.path.join(entry, sub))
    result = sorted(files)
    _CACHE["log_files"] = result
    return result


def find_sync_conflicts():
    """Scan records/, todo/, journal/, notes/ for sync conflict siblings.

    Pass A flags a file only when its name carries a recognised conflict
    marker that strips down to a different original name (see
    `_strip_conflict_suffix`), so a note merely called
    `conflict-resolution-ideas.md` is not one. Pass B adds generic
    same-folder/same-extension pairs whose name is another file's name plus
    decoration (device name, timestamp, 'conflicted copy', ...), so
    `2026-DESKTOP-ABC123.log` is caught without a vendor list.
    .trashed-* prefix files and .stversions/ directories are skipped.
    Returns list of dicts with keys: original_path, conflict_path,
    file_type (records|todo|done|notes|journal), device, detected_at."""
    results = []
    seen = {}
    dirs_to_scan = [
        (RECORDS_DIR, "records", {".log"}),
        (TODO_DIR, "todo", {".txt"}),
        (JOURNAL_DIR, "journal", {".md"}),
        (NOTES_DIR, "notes", {".md"}),
    ]
    for scan_dir, file_type, extensions in dirs_to_scan:
        if not os.path.isdir(scan_dir):
            continue
        for root, dirs, files in os.walk(scan_dir):
            dirs[:] = [d for d in dirs if d != ".stversions"]

            for fname in files:
                if fname.startswith(".trashed-"):
                    continue
                ext = os.path.splitext(fname)[1].lower()
                # back-compat: .conflict and .conflictN suffixes, e.g. .conflict1
                is_conflict_ext = (
                    ext == ".conflict"
                    or (ext.startswith(".conflict") and ext[9:].isdigit()))
                if ext not in extensions and not is_conflict_ext:
                    continue
                # derive the original filename by stripping the conflict pattern;
                # no recognised marker means no conflict (Pass B may still pair it)
                original_name = _strip_conflict_suffix(fname)
                if original_name == fname:
                    continue
                entry = _conflict_entry(root, file_type, original_name, fname)
                if entry["conflict_path"] in seen:
                    continue
                seen[entry["conflict_path"]] = len(results)
                results.append(entry)

            for orig_name, conf_name in _pair_similar_siblings(files, extensions):
                entry = _conflict_entry(root, file_type, orig_name, conf_name)
                idx = seen.get(entry["conflict_path"])
                if idx is not None:
                    if results[idx]["original_path"] == entry["conflict_path"]:
                        results[idx] = entry
                    continue
                seen[entry["conflict_path"]] = len(results)
                results.append(entry)
    known = []
    for entry in results:
        if entry["original_path"] == entry["conflict_path"]:
            continue
        if not os.path.exists(
                os.path.join(BASE_DIR, entry["original_path"])):
            continue
        known.append(entry)
    return known


def _strip_conflict_suffix(fname):
    """Recover the original name from a recognised conflict filename.

    Handles: <name>.sync-conflict-YYYYMMDD-HHMMSS-<device>.<ext>,
    <name> (conflict YYYY-MM-DD-HH-MM-SS).<ext>, <name>.<ext>.conflictN.
    Returns `fname` unchanged when the name carries no recognised marker."""
    # .conflict / .conflictN suffix: name.log.conflict1 - the suffix is the
    # extension itself; os.path.splitext("2026.log.conflict1") gives
    # ("2026.log", ".conflict1")
    base, ext = os.path.splitext(fname)
    low_ext = ext.lower()
    if low_ext == ".conflict" or (
            low_ext.startswith(".conflict") and low_ext[9:].isdigit()):
        # The base still has the original extension (e.g. "2026.log")
        return base
    # <name>.sync-conflict-YYYYMMDD-HHMMSS-<device>.<ext>
    m = re.match(r'^(.+?)\.sync-conflict-\d{8}-\d{6}-\w+$', base)
    if m:
        return m.group(1) + ext
    # <name> (conflict YYYY-MM-DD-HH-MM-SS).<ext>
    m = re.match(r'^(.+?) \(conflict \d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}\)$', base)
    if m:
        return m.group(1) + ext
    # <name>.conflict or <name>.conflictN
    m = re.match(r'^(.+?)\.conflict\d*$', base)
    if m:
        return m.group(1) + ext
    return fname


def _parse_conflict_meta(fname):
    """Best-effort parse of device ID and detection timestamp from conflict filename.
    Returns (device, detected_at) tuple, either may be None."""
    base = os.path.splitext(fname)[0]
    # <name>.sync-conflict-YYYYMMDD-HHMMSS-<device>
    m = re.search(r'sync-conflict-(\d{8})-(\d{6})-(\w+)$', base)
    if m:
        date_str, time_str, device = m.groups()
        try:
            detected = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]} " \
                       f"{time_str[:2]}:{time_str[2:4]}:{time_str[4:]}"
        except Exception:
            detected = None
        return device, detected
    # <name> (conflict YYYY-MM-DD-HH-MM-SS)
    m = re.search(r'\(conflict (\d{4})-(\d{2})-(\d{2})-(\d{2})-(\d{2})-(\d{2})\)', base)
    if m:
        y, mo, d, h, mi, s = m.groups()
        return None, f"{y}-{mo}-{d} {h}:{mi}:{s}"
    # <name>.conflictN - no metadata
    return None, None


def _classify_conflict(file_type, fname):
    """Refine file_type for todo directory: done.sync-conflict-* → 'done'."""
    if file_type == "todo" and fname.startswith("done"):
        return "done"
    return file_type


def _conflict_entry(root, file_type, original_name, conflict_name):
    """Build the public conflict dict for one original/conflict pair."""
    def rel(name):
        return os.path.relpath(
            os.path.join(root, name), BASE_DIR
        ).replace("\\", "/")
    device, detected = _parse_conflict_meta(conflict_name)
    return {
        "original_path": rel(original_name),
        "conflict_path": rel(conflict_name),
        "file_type": _classify_conflict(file_type, conflict_name),
        "device": device,
        "detected_at": detected,
    }


_CONFLICT_SEPARATORS = frozenset("-_. (")
_SAFE_CONFLICT_SUFFIXES = frozenset({
    "summary", "archive", "backup", "bak", "old", "draft", "copy",
})


def _name_parts(fname):
    """Logical (stem, extension) used for same-directory conflict grouping.

    rclone's `2026.log.conflict1` reports the original stem and `.log`
    extension so it groups with `2026.log`."""
    base, ext = os.path.splitext(fname)
    low_ext = ext.lower()
    if low_ext == ".conflict" or (
            low_ext.startswith(".conflict") and low_ext[9:].isdigit()):
        base, ext = os.path.splitext(base)
    return base, ext.lower()


def _decoration_noise(canonical_stem, candidate_stem):
    """The decoration `candidate_stem` adds to `canonical_stem`, or None.

    `2026-DESKTOP-X` against `2026` → `-DESKTOP-X`. Requires a separator
    and a non-empty remainder."""
    if candidate_stem == canonical_stem:
        return None
    if not candidate_stem.startswith(canonical_stem):
        return None
    noise = candidate_stem[len(canonical_stem):]
    if not noise or noise[0] not in _CONFLICT_SEPARATORS:
        return None
    return noise


def _is_safe_suffix(noise):
    """True when decoration starts with an intentional-name word.

    `Home (backup 2026-11-03 2240)` is a backup, not a conflict, even
    though a date follows. `conflicted copy` is not safe."""
    head = noise.lstrip("-_ .(")
    word = re.split(r"[\s()_.\-]+", head, maxsplit=1)[0].lower()
    return word in _SAFE_CONFLICT_SUFFIXES


def _has_conflict_signal(noise):
    """Structural decoration check — no vendor names.

    True when the decoration says conflict/copy, carries a date/time, or
    looks like a machine name (6+ chars with a digit or uppercase letter,
    e.g. `DESKTOP-ABC123`)."""
    low = noise.lower()
    if "conflict" in low or "copy" in low:
        return True
    if re.search(r"\d{4}-\d{2}-\d{2}|\d{8}", noise):
        return True
    for token in re.split(r"[\s()]+", noise):
        token = token.strip("-_ .")
        if len(token) < 6 or not re.fullmatch(r"[A-Za-z0-9-]+", token):
            continue
        if any(ch.isdigit() for ch in token) or any(ch.isupper() for ch in token):
            return True
    return False


def _pair_similar_siblings(files, extensions):
    """(original_name, conflict_name) sibling pairs in one directory.

    For each file, walk its separators from the longest prefix to the
    shortest and pair with the first real file that its name extends with
    a conflict-looking decoration. Same directory and logical extension
    only; `.trashed-*` files are skipped."""
    entries = []
    for fname in files:
        if fname.startswith(".trashed-"):
            continue
        stem, ext = _name_parts(fname)
        if ext in extensions:
            entries.append((stem, fname))
    names_by_stem = {}
    for stem, fname in entries:
        # Prefer the shortest name when two files share a logical stem
        # (e.g. `2026.log` over `2026.log.conflict1`).
        existing = names_by_stem.get(stem)
        if existing is None or len(fname) < len(existing):
            names_by_stem[stem] = fname
    pairs = []
    for stem, fname in entries:
        for i in range(len(stem) - 1, 0, -1):
            if stem[i] not in _CONFLICT_SEPARATORS:
                continue
            prefix = stem[:i]
            if prefix not in names_by_stem:
                continue
            noise = _decoration_noise(prefix, stem)
            if not noise or _is_safe_suffix(noise):
                continue
            if _has_conflict_signal(noise):
                pairs.append((names_by_stem[prefix], fname))
                break
    return pairs


def _record_id_of(line):
    """The `id=` value of a record line, or None. Used to pair a conflict-only
    line with the original it supersedes."""
    for tok in line.split():
        if tok.startswith("id=") and len(tok) > 3:
            return tok[3:]
    return None


_HINT_MIN_SIMILARITY = 0.5


def _record_hint_parts(line):
    """(gate, fields) for a record line, or None when it cannot be parsed.

    `gate` is (date, type) and must match for two lines to be hint candidates.
    `fields` is the set of (key, value) pairs used to score similarity: the
    date counts as a field and `id` is ignored, while multi-valued fields
    (`tag`, `links`) contribute one pair per value.
    """
    parsed = safe_parse_line(line)
    if not parsed:
        return None
    date, kv, note = parsed
    rtype = kv.get("type")
    if not rtype or isinstance(rtype, list):
        return None
    iso = date.isoformat()
    pairs = {("date", iso), ("type", rtype)}
    for key, val in kv.items():
        if key in ("id", "type"):
            continue
        if isinstance(val, list):
            pairs.update((key, v) for v in val)
        else:
            pairs.add((key, val))
    if note:
        pairs.add(("note", note))
    return (iso, rtype), pairs


def _record_similarity(a, b):
    """Fraction of (key, value) fields two records share (`>= 0.0`, `<= 1.0`)."""
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def _multiset_only_in(a, b):
    """Items (in list order, with multiplicity) present in `a` but not `b`.
    Unlike a set difference this keeps duplicates, so two identical records on
    one day survive a sync as two records."""
    from collections import Counter
    remaining = Counter(a) - Counter(b)
    out = []
    for item in a:
        if remaining[item] > 0:
            out.append(item)
            remaining[item] -= 1
    return out


def diff_records_conflict(original_path, conflict_path):
    """Diff two record log files for conflict resolution.
    Returns dict with:
      lines_only_in_conflict: conflict-only lines, in file order, WITH
                              duplicates (a multiset — every line here needs a
                              decision: Add, Replace or Skip)
      lines_only_in_original: original-only lines, likewise
      edit_conflicts: (original_line, conflict_line) pairs that share an
                      `id=` — an explicit Replace candidate with NO default
      hints: (original_line, conflict_line) pairs that share a date and type
             and at least half of their fields (the date counts as a field,
             `id` is ignored). The most similar unclaimed original line wins
             and each original is paired at most once. Display only, never an
             automatic pairing.
    Paths are relative to BASE_DIR."""
    orig_full = os.path.join(BASE_DIR, original_path)
    conf_full = os.path.join(BASE_DIR, conflict_path)
    try:
        with open(orig_full, encoding="utf-8") as f:
            orig_lines = f.read().splitlines()
        with open(conf_full, encoding="utf-8") as f:
            conf_lines = f.read().splitlines()
    except Exception:
        return {"lines_only_in_conflict": [], "lines_only_in_original": [],
                "edit_conflicts": [], "hints": []}
    only_conf = _multiset_only_in(conf_lines, orig_lines)
    only_orig = _multiset_only_in(orig_lines, conf_lines)
    orig_by_id = {}
    for idx, line in enumerate(only_orig):
        rid = _record_id_of(line)
        if rid and rid not in orig_by_id:
            orig_by_id[rid] = idx
    conf_parts = [_record_hint_parts(line) for line in only_conf]
    orig_parts = [_record_hint_parts(line) for line in only_orig]
    edit_conflicts = []
    hints = []
    claimed = set()
    for line, parts in zip(only_conf, conf_parts):
        rid = _record_id_of(line)
        if rid and rid in orig_by_id and orig_by_id[rid] not in claimed:
            idx = orig_by_id[rid]
            edit_conflicts.append((only_orig[idx], line))
            claimed.add(idx)
            continue
        if not parts:
            continue
        gate, fields = parts
        best_idx = None
        best_score = 0.0
        for idx, other in enumerate(orig_parts):
            if idx in claimed or not other or other[0] != gate:
                continue
            score = _record_similarity(fields, other[1])
            if score > best_score:
                best_idx, best_score = idx, score
        if best_idx is not None and best_score >= _HINT_MIN_SIMILARITY:
            hints.append((only_orig[best_idx], line))
            claimed.add(best_idx)
    return {
        "lines_only_in_conflict": only_conf,
        "lines_only_in_original": only_orig,
        "edit_conflicts": edit_conflicts,
        "hints": hints,
    }


def diff_todos_conflict(original_path, conflict_path):
    """Diff two todo.txt files for conflict resolution.
    Returns dict with:
      identical: list of Todo objects present in both (exact match)
      edit_conflicts: list of (original_todo, conflict_todo) pairs (same id=,
                      or same description — still no default action)
      only_in_conflict: list of Todo objects unique to conflict (multiset)
      only_in_original: list of Todo objects unique to original
    Paths are relative to BASE_DIR."""
    from collections import Counter
    from ptos_todo import parse_todo_line
    orig_full = os.path.join(BASE_DIR, original_path)
    conf_full = os.path.join(BASE_DIR, conflict_path)
    orig_todos = []
    conf_todos = []
    try:
        with open(orig_full, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line.strip():
                    orig_todos.append(parse_todo_line(line))
        with open(conf_full, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line.strip():
                    conf_todos.append(parse_todo_line(line))
    except Exception:
        return {"identical": [], "edit_conflicts": [], "only_in_conflict": [],
                "only_in_original": [], "hints": []}
    orig_raw = [t.raw_line for t in orig_todos]
    conf_raw = [t.raw_line for t in conf_todos]
    only_conf_raw = _multiset_only_in(conf_raw, orig_raw)
    only_orig_raw = _multiset_only_in(orig_raw, conf_raw)
    only_conf_left = Counter(only_conf_raw)
    only_in_conflict = []
    for t in conf_todos:
        if only_conf_left[t.raw_line] > 0:
            only_in_conflict.append(t)
            only_conf_left[t.raw_line] -= 1
    only_orig_left = Counter(only_orig_raw)
    only_in_original = []
    for t in orig_todos:
        if only_orig_left[t.raw_line] > 0:
            only_in_original.append(t)
            only_orig_left[t.raw_line] -= 1
    identical_left = Counter(conf_raw) - Counter(only_conf_raw)
    identical = []
    for t in orig_todos:
        if identical_left[t.raw_line] > 0:
            identical.append(t)
            identical_left[t.raw_line] -= 1

    def _desc(t):
        return (t.description or "").strip().lower()

    orig_by_id = {}
    for t in only_in_original:
        if t.id and t.id not in orig_by_id:
            orig_by_id[t.id] = t
    edit_conflicts = []
    claimed = set()
    for t in only_in_conflict:
        partner = None
        if t.id and t.id in orig_by_id and id(orig_by_id[t.id]) not in claimed:
            partner = orig_by_id[t.id]
        else:
            for o in only_in_original:
                if id(o) not in claimed and _desc(o) and _desc(o) == _desc(t):
                    partner = o
                    break
        if partner is not None:
            edit_conflicts.append((partner, t))
            claimed.add(id(partner))
    return {
        "identical": identical,
        "edit_conflicts": edit_conflicts,
        "only_in_conflict": only_in_conflict,
        "only_in_original": only_in_original,
        "hints": [],
    }


def _read_conflict_lines(conflict_path):
    conf_full = os.path.join(BASE_DIR, conflict_path)
    if not os.path.exists(conf_full):
        return None
    with open(conf_full, encoding="utf-8") as f:
        return f.read().splitlines()


def _append_line_if_absent(original_path, line):
    orig_full = os.path.join(BASE_DIR, original_path)
    with file_lock(orig_full):
        existing = set()
        if os.path.exists(orig_full):
            with open(orig_full, encoding="utf-8") as f:
                existing = {ln.rstrip("\n") for ln in f}
        if line not in existing:
            atomic_append(orig_full, line)
            return True
        return False


def _replace_original_line(original_path, old_line, new_line):
    """Replace the first occurrence of old_line with new_line in the original,
    appending when the exact line can't be located. Targets by index so a
    duplicated original line is not an error."""
    orig_full = os.path.join(BASE_DIR, original_path)
    with file_lock(orig_full):
        try:
            with open(orig_full, encoding="utf-8") as f:
                lines = f.readlines()
        except Exception:
            atomic_append(orig_full, new_line)
            return
        for i, line in enumerate(lines):
            if line.strip() == old_line:
                rewrite_line_in_file(orig_full, old_line, new_line, lineno=i)
                return
        atomic_append(orig_full, new_line)


def conflict_actionable_count(original_path, conflict_path, file_type):
    """Number of conflict-only items that still need a decision. Every
    conflict-only line is one item (edit candidates are a subset), so a file
    counts down to zero exactly when all of them are handled."""
    if _read_conflict_lines(conflict_path) is None:
        return 0
    if file_type in ("todo", "done"):
        d = diff_todos_conflict(original_path, conflict_path)
        return len(d["only_in_conflict"])
    d = diff_records_conflict(original_path, conflict_path)
    return len(d["lines_only_in_conflict"])


def remove_conflict_lines(conflict_path, lines):
    """Drop lines from the conflict file, one occurrence per listed line
    (delete the file if it empties). Count-aware, so two identical conflict
    lines are not both removed when only one was handled."""
    from collections import Counter
    conf_full = os.path.join(BASE_DIR, conflict_path)
    with file_lock(conf_full):
        if not os.path.exists(conf_full):
            return
        remove = Counter(lines)
        with open(conf_full, encoding="utf-8") as f:
            kept = []
            for ln in f.read().splitlines():
                if remove[ln] > 0:
                    remove[ln] -= 1
                else:
                    kept.append(ln)
        if kept:
            atomic_write(conf_full, "".join(ln + "\n" for ln in kept))
        else:
            os.remove(conf_full)


def finalize_conflict_file(original_path, conflict_path, file_type):
    """Remove the conflict file once every item is resolved.
    Returns True when the file is gone (fully resolved)."""
    conf_full = os.path.join(BASE_DIR, conflict_path)
    with file_lock(conf_full):
        if not os.path.exists(conf_full):
            return True
        if conflict_actionable_count(original_path, conflict_path, file_type) == 0:
            os.remove(conf_full)
            return True
        return False


def import_conflict_lines(original_path, conflict_path, lines, file_type):
    """Add the selected conflict lines to the original — appended verbatim, so
    an identical line that already exists is duplicated rather than suppressed
    — and drop exactly those occurrences from the conflict file. Returns True
    when the conflict file is fully resolved."""
    orig_full = os.path.join(BASE_DIR, original_path)
    for line in lines:
        if line.strip():
            atomic_append(orig_full, line)
    remove_conflict_lines(conflict_path, lines)
    return finalize_conflict_file(original_path, conflict_path, file_type)


def import_all_conflict(original_path, conflict_path, file_type):
    """Take every conflict-only item as an Add — appended, never replacing an
    original line — then remove the conflict file. Returns True."""
    orig_full = os.path.join(BASE_DIR, original_path)
    if file_type in ("todo", "done"):
        d = diff_todos_conflict(original_path, conflict_path)
        for t in d["only_in_conflict"]:
            atomic_append(orig_full, t.raw_line)
    else:
        d = diff_records_conflict(original_path, conflict_path)
        for line in d["lines_only_in_conflict"]:
            if line.strip():
                atomic_append(orig_full, line)
    conf_full = os.path.join(BASE_DIR, conflict_path)
    if os.path.exists(conf_full):
        os.remove(conf_full)
    return True


def replace_conflict_line(original_path, conflict_path, conflict_line,
                          replace_line, file_type="records"):
    """Replace `replace_line` in the original with `conflict_line`, then drop
    the conflict's copy. Used for an explicit Replace decision. Returns True
    when the conflict file is fully resolved."""
    _replace_original_line(original_path, replace_line, conflict_line)
    remove_conflict_lines(conflict_path, [conflict_line])
    return finalize_conflict_file(original_path, conflict_path, file_type)


def skip_conflict_line(original_path, conflict_path, conflict_line,
                       file_type="records"):
    """Drop one conflict-only line without importing it. Returns True when the
    conflict file is fully resolved."""
    remove_conflict_lines(conflict_path, [conflict_line])
    return finalize_conflict_file(original_path, conflict_path, file_type)


def resolve_edit_conflict(original_path, conflict_path, key, replacement,
                          file_type="records"):
    """Resolve one edit candidate, line-scoped.

    key: records — the conflict line; todo/done — the shared description.
    replacement: the line to write into the original, or None to keep the
    original version. The conflict's copy is dropped either way.
    Returns True when the conflict file is fully resolved."""
    if file_type in ("todo", "done"):
        d = diff_todos_conflict(original_path, conflict_path)
        orig_raw = None
        conf_raw = None
        k = key.strip().lower()
        for o, c in d["edit_conflicts"]:
            if o.description.strip().lower() == k:
                orig_raw = o.raw_line
                conf_raw = c.raw_line
                break
    else:
        d = diff_records_conflict(original_path, conflict_path)
        orig_raw = None
        conf_raw = None
        for o, c in d["edit_conflicts"]:
            if c == key:
                orig_raw = o
                conf_raw = c
                break
    if replacement is not None and orig_raw is not None:
        _replace_original_line(original_path, orig_raw, replacement)
    remove_conflict_lines(conflict_path,
                          [conf_raw if conf_raw is not None else key])
    return finalize_conflict_file(original_path, conflict_path, file_type)


def resolve_todo_edit_conflict(original_path, conflict_path, description, choice,
                               file_type="todo"):
    """Resolve one todo edit conflict. choice 'original'/'skip' keeps the
    original; 'conflict' adopts the conflict version. The conflict's copy is
    dropped either way. Returns True when the conflict file is fully resolved."""
    from ptos_todo import format_line
    replacement = None
    if choice == "conflict":
        d = diff_todos_conflict(original_path, conflict_path)
        k = description.strip().lower()
        for o, c in d["edit_conflicts"]:
            if o.description.strip().lower() == k:
                replacement = format_line(c)
                break
    return resolve_edit_conflict(original_path, conflict_path, description,
                                 replacement, file_type)


def get_backup_config():
    """Load backup configuration from config.toml."""
    try:
        with open(CONFIG_PATH, "rb") as f:
            config = tomllib.load(f)
        return config.get("backup", {})
    except Exception:
        return {}


def get_backup_folders():
    """Get list of folders to backup from config, fallback to default."""
    config = get_backup_config()
    folders = config.get("folders", BACKUP_FOLDERS)
    # Filter to only existing folders
    return [f for f in folders if os.path.exists(os.path.join(BASE_DIR, f))]


def get_backup_max_backups():
    """Get maximum full backups to keep from config."""
    config = get_backup_config()
    return config.get("max_full_backups", MAX_BACKUPS)


def get_backup_max_config_backups():
    """Get maximum config-only backups to keep from config."""
    config = get_backup_config()
    return config.get("max_config_backups", 10)

def _backup_state_path():
    return os.path.join(BACKUP_DIR, ".backup_state.json")


def _scan_backup_files():
    """{relpath: [mtime_ns, size]} for every file a full backup would include.

    Mirrors backup_data()'s walk exactly, so a comparison against a stored
    snapshot only differs when a backed-up file actually did.
    """
    state = {}
    for folder in get_backup_folders():
        folder_path = os.path.join(BASE_DIR, folder)
        for root, _dirs, files in os.walk(folder_path):
            for name in files:
                if _is_writer_leftover(name):
                    continue
                path = os.path.join(root, name)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                rel = os.path.relpath(path, BASE_DIR).replace(os.sep, "/")
                state[rel] = [st.st_mtime_ns, st.st_size]
    return state


def write_backup_state(snapshot=None):
    """Record the state of the data just backed up.

    Pass *snapshot* (from ``_scan_backup_files()`` taken before the zip was
    built) so a file that arrives while the archive is being written is not
    recorded as backed up — it stays different from the snapshot and the next
    ``should_backup()`` catches it. Recomputes the snapshot when omitted.

    Lives in BACKUP_DIR (outside the synced data folder) and is written
    atomically. Failures are logged and ignored — losing it only costs one
    extra backup.
    """
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        path = _backup_state_path()
        fd, tmp = _make_temp_file(path)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(_scan_backup_files() if snapshot is None else snapshot, f)
            f.flush()
            os.fsync(f.fileno())
        replace_with_retry(tmp, path)
    except Exception as e:
        _log_error(f"Could not record backup state: {e}")


def _read_backup_state():
    try:
        with open(_backup_state_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def should_backup():
    """Check if backup is needed.

    Compares the current (mtime, size) of every backed-up file against the
    snapshot taken by the last successful backup. A snapshot comparison is
    used rather than "modified after the last backup time" because folder
    sync can deliver a file whose mtime predates that time — an edit made on
    another machine keeps the sender's timestamp, so the mtime-only test
    misses it entirely.

    Falls back to the mtime comparison when no snapshot exists yet (first run
    after upgrading), and writes one so the next call is exact.
    """
    # Check config setting first
    config = get_backup_config()
    if not config.get("backup_if_files_changed", True):
        return True  # Always backup when this setting is false

    previous = _read_backup_state()
    if previous:
        return _scan_backup_files() != previous

    backup_folders = get_backup_folders()

    # Find most recent full backup
    last_backup_time = None
    if os.path.exists(BACKUP_DIR):
        backup_files = []
        for f in os.listdir(BACKUP_DIR):
            if f.startswith("ptos-backup-full-") and f.endswith(".zip"):
                # Extract timestamp from filename: ptos-backup-full-YYYYMMDD_HHMMSS.zip
                try:
                    ts_str = f.replace("ptos-backup-full-", "").replace(".zip", "")
                    backup_time = dt.datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                    backup_files.append((backup_time, os.path.join(BACKUP_DIR, f)))
                except:
                    continue

        if backup_files:
            # Get most recent backup
            backup_files.sort(key=lambda x: x[0], reverse=True)
            last_backup_time = backup_files[0][0]

    # No previous backup found, need to backup
    if not last_backup_time:
        return True

    # Check if any file in backup folders has been modified since last backup
    last_backup_timestamp = last_backup_time.timestamp()

    for folder in backup_folders:
        folder_path = os.path.join(BASE_DIR, folder)
        if os.path.exists(folder_path):
            for root, dirs, files in os.walk(folder_path):
                for file in files:
                    # Skip .bak, .tmp and .lock files
                    if _is_writer_leftover(file):
                        continue
                    file_path = os.path.join(root, file)
                    try:
                        # Check if file modified after last backup
                        if os.path.getmtime(file_path) > last_backup_timestamp:
                            return True
                    except:
                        continue

    # Nothing newer than the last backup — start tracking exactly from here.
    write_backup_state()
    return False


def get_backup_preview():
    """Get preview of what will be backed up.
    Returns dict with folder summary and file details.
    """
    backup_folders = get_backup_folders()
    preview = {
        "folders": [],
        "total_files": 0,
        "total_size": 0,
        "last_backup": None
    }
    
    # Find most recent full backup timestamp
    if os.path.exists(BACKUP_DIR):
        backup_files = []
        for f in os.listdir(BACKUP_DIR):
            if f.startswith("ptos-backup-full-") and f.endswith(".zip"):
                # Extract timestamp from filename: ptos-backup-full-YYYYMMDD_HHMMSS.zip
                try:
                    ts_str = f.replace("ptos-backup-full-", "").replace(".zip", "")
                    backup_time = dt.datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                    backup_files.append((backup_time, f))
                except:
                    continue
        
        if backup_files:
            backup_files.sort(key=lambda x: x[0], reverse=True)
            last_backup_time, last_backup_file = backup_files[0]
            preview["last_backup"] = {
                "timestamp": last_backup_time.isoformat(),
                "filename": last_backup_file
            }
    
    for folder in backup_folders:
        folder_path = os.path.join(BASE_DIR, folder)
        if not os.path.exists(folder_path):
            continue
            
        folder_info = {
            "name": folder,
            "path": folder_path,
            "file_count": 0,
            "size": 0,
            "files": []
        }
        
        # Count files and size in this folder
        for root, dirs, files in os.walk(folder_path):
            for file in files:
                # Skip .bak, .tmp and .lock files (same as backup logic)
                if _is_writer_leftover(file):
                    continue
                    
                file_path = os.path.join(root, file)
                try:
                    size = os.path.getsize(file_path)
                    folder_info["file_count"] += 1
                    folder_info["size"] += size
                    preview["total_files"] += 1
                    preview["total_size"] += size
                    
                    # Add file details (limit to first 20 files per folder for performance)
                    if len(folder_info["files"]) < 20:
                        folder_info["files"].append({
                            "name": file,
                            "path": os.path.relpath(file_path, BASE_DIR),
                            "size": size,
                            "modified": os.path.getmtime(file_path)
                        })
                except Exception:
                    continue
        
        preview["folders"].append(folder_info)
    
    # Format sizes for display
    preview["total_size_formatted"] = _format_size(preview["total_size"])
    for folder in preview["folders"]:
        folder["size_formatted"] = _format_size(folder["size"])
    
    return preview


def _format_size(bytes_size):
    """Format bytes to human readable size."""
    if bytes_size < 1024:
        return f"{bytes_size} bytes"
    elif bytes_size < 1024 * 1024:
        return f"{bytes_size / 1024:.1f} KB"
    elif bytes_size < 1024 * 1024 * 1024:
        return f"{bytes_size / (1024 * 1024):.1f} MB"
    else:
        return f"{bytes_size / (1024 * 1024 * 1024):.1f} GB"


def get_restore_preview(backup_path, backup_type=None):
    """Get preview of what will be restored from a backup file.
    Returns dict with backup contents summary.
    """
    import zipfile
    import json
    
    preview = {
        "filename": os.path.basename(backup_path),
        "type": (backup_type or ("config" if "config" in os.path.basename(backup_path).lower()
                                  else "full")),
        "total_files": 0,
        "total_size": 0,
        "folders": {},
        "contents": [],
        "backup_date": None
    }
    
    try:
        if not os.path.exists(backup_path):
            return {"error": f"Backup file not found: {backup_path}"}
        manifest = _validate_backup_archive(backup_path, preview["type"])
        preview["format_version"] = manifest["format_version"]
        preview["created_at"] = manifest["created_at"]
        preview["backup_date"] = manifest["created_at"]
        preview["included_folders"] = sorted({
            path.rstrip("/").split("/", 1)[0]
            for path in manifest["included_paths"]
        })
        preview["file_count"] = manifest["file_count"]
        
        # Try to extract backup date from filename
        import re
        match = re.search(r"(\d{8}_\d{6})", os.path.basename(backup_path))
        if match:
            try:
                dt_str = match.group(1)
                dt_obj = dt.datetime.strptime(dt_str, "%Y%m%d_%H%M%S")
                preview["backup_date"] = dt_obj.isoformat()
            except:
                pass
        
        # Read backup contents
        with zipfile.ZipFile(backup_path, 'r') as zipf:
            # Get all file info
            for file_info in zipf.infolist():
                if file_info.filename.endswith('/') or file_info.filename == BACKUP_MANIFEST:
                    continue  # Skip directories
                    
                preview["total_files"] += 1
                preview["total_size"] += file_info.file_size
                
                # Extract folder structure
                parts = file_info.filename.split('/')
                if len(parts) > 1:
                    folder = parts[0]
                    if folder not in preview["folders"]:
                        preview["folders"][folder] = {"file_count": 0, "size": 0}
                    preview["folders"][folder]["file_count"] += 1
                    preview["folders"][folder]["size"] += file_info.file_size
                
                # Add to contents list (limit to first 30 files)
                if len(preview["contents"]) < 30:
                    preview["contents"].append({
                        "path": file_info.filename,
                        "size": file_info.file_size,
                        "compressed_size": file_info.compress_size,
                        "modified": dt.datetime(*file_info.date_time).isoformat() if file_info.date_time else None
                    })
            
            # Try to read metadata if it exists
            try:
                if '.last_backup_info' in zipf.namelist():
                    with zipf.open('.last_backup_info') as f:
                        metadata = json.loads(f.read().decode('utf-8'))
                        preview["metadata"] = metadata
            except:
                pass
        
        # Format sizes
        preview["total_size_formatted"] = _format_size(preview["total_size"])
        preview["folders_formatted"] = {}
        for folder, info in preview["folders"].items():
            preview["folders_formatted"][folder] = {
                "file_count": info["file_count"],
                "size": _format_size(info["size"])
            }
        
        for item in preview["contents"]:
            item["size_formatted"] = _format_size(item["size"])
            if item.get("compressed_size"):
                item["compressed_size_formatted"] = _format_size(item["compressed_size"])
        
    except Exception as e:
        preview["error"] = str(e)
    
    return preview


def get_current_version():
    """Get the stored current version SHA from .version file."""
    if os.path.exists(VERSION_FILE):
        with open(VERSION_FILE, "r") as f:
            return f.read().strip()
    return None

def save_current_version(sha):
    """Save the current version SHA to .version file."""
    with open(VERSION_FILE, "w") as f:
        f.write(sha)

def init_version():
    """Record the SHA of the code that is currently running.

    In a git checkout local HEAD is authoritative, so an existing version file
    is refreshed whenever the code has moved on — otherwise a device that
    updated its code once would never again report a new version (only a fresh
    install ever wrote a SHA). Without git the running SHA cannot be derived
    locally, so the GitHub API is consulted, but only when nothing is recorded
    yet: every later launch would otherwise pay a network call at startup.
    """
    existing = None
    if os.path.exists(VERSION_FILE):
        try:
            with open(VERSION_FILE, "r", encoding="utf-8") as f:
                existing = f.read().strip()
        except Exception:
            existing = None

    # Try git first
    if os.path.exists(os.path.join(SCRIPT_DIR, ".git")):
        sha = None
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=SCRIPT_DIR,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                sha = result.stdout.strip()
        except Exception:
            pass
        if sha and sha != existing:
            save_current_version(sha)
        return

    if existing:
        return  # Already initialized, and not derivable locally.

    # For non-git (Termux), fetch from GitHub API
    sha = None
    try:
        import urllib.request
        req = urllib.request.Request(
            GITHUB_API_URL,
            headers={"User-Agent": "PTOS/1.0"}
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            import json
            data = json.loads(response.read().decode())
            sha = data.get("sha", "")
    except Exception:
        pass
    
    # Save if we got something
    if sha:
        save_current_version(sha)

# --------------------------------------------------
# File locking (sidecar .lock files)
# --------------------------------------------------
# Every read-modify-write helper holds an exclusive lock on a sidecar
# ``<path>.lock`` for its whole read-compute-write span, so a concurrent
# editor or append cannot be silently lost. Locks never touch the data file
# itself (its inode is replaced by os.replace). The OS backend (fcntl /
# msvcrt) is released by the kernel if a process dies, so no stale locks in
# the primary mode; a pid-based O_EXCL fallback covers filesystems where the
# OS lock is unsupported (``PTOS_LOCK_MODE=lockfile`` also forces it, e.g.
# for tests or a misbehaving mount). Reentrancy: a thread that already holds
# a path acquires it again as a no-op (separate fds in one process would
# otherwise block each other).

_LOCK_RETRY_SECONDS = 0.025
_LOCK_TIMEOUT = 10.0
_LOCK_STALE_SECONDS = 60.0
_LOCK_INCOMPLETE_SECONDS = 5.0
_LOCK_MAX_AGE_SECONDS = 600.0
_LOCK_MODE = {}
_LOCK_FALLBACK_LOGGED = False
_lock_state = threading.local()


def _lock_held_paths():
    held = getattr(_lock_state, "held", None)
    if held is None:
        held = _lock_state.held = set()
    return held


def file_lock_mode():
    """Active backend: 'fcntl', 'msvcrt' or 'lockfile' (for --doctor)."""
    if "mode" not in _LOCK_MODE:
        forced = os.environ.get("PTOS_LOCK_MODE", "").strip().lower()
        if forced in ("lockfile", "fcntl", "msvcrt"):
            _LOCK_MODE["mode"] = forced
        else:
            try:
                if os.name == "nt":
                    import msvcrt
                    _LOCK_MODE["mode"] = "msvcrt" if msvcrt else "lockfile"
                else:
                    import fcntl
                    _LOCK_MODE["mode"] = "fcntl" if fcntl else "lockfile"
            except ImportError:
                _LOCK_MODE["mode"] = "lockfile"
    _ensure_lock_probe()
    return _LOCK_MODE["mode"]


def _log_lock_fallback(reason):
    global _LOCK_FALLBACK_LOGGED
    if not _LOCK_FALLBACK_LOGGED:
        _LOCK_FALLBACK_LOGGED = True
        _log_error(
            f"File locking using the lockfile fallback ({reason}); "
            "set PTOS_LOCK_MODE to choose a backend explicitly")


def _lock_busy(err):
    return err.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK,
                         getattr(errno, "EWOULDBLOCK", -1))


def _lock_unsupported(err):
    return err.errno in (getattr(errno, "ENOLCK", -1), errno.EBADF,
                         getattr(errno, "EOPNOTSUPP", -1),
                         getattr(errno, "ENOTSUP", -1), errno.ENOSYS)


def _os_lock(fd, backend):
    if backend == "msvcrt":
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _ensure_lock_probe():
    """Once per process: prove the active sidecar backend actually excludes
    a second handle on the same file.

    Filesystems that lie about locking (some FUSE mounts, network shares)
    would otherwise give every writer a green light and no mutual exclusion
    at all. A failed probe downgrades to the lockfile (pid+host O_EXCL)
    backend, which only needs O_EXCL to be honest; a lockfile-mode probe
    that fails is logged but has nowhere lower to go. --doctor surfaces
    the result; a probe that cannot even run (read-only temp dir) is
    skipped rather than breaking locking."""
    if "probe_done" in _LOCK_MODE:
        return
    _LOCK_MODE["probe_done"] = True
    try:
        _run_lock_probe(_LOCK_MODE.get("mode", "lockfile"))
    except OSError:
        pass


def _run_lock_probe(mode):
    import tempfile
    fd1, probe_path = tempfile.mkstemp(
        prefix="ptos-lockprobe-", suffix=".lock", dir=BASE_DIR)
    fd2 = -1
    try:
        if mode == "lockfile":
            os.close(fd1)
            fd1 = -1
            try:
                os.remove(probe_path)
            except OSError:
                pass
            fd2 = os.open(probe_path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
            try:
                try:
                    fd_extra = os.open(
                        probe_path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
                except FileExistsError:
                    _LOCK_MODE["exclusion_ok"] = True
                else:
                    _LOCK_MODE["exclusion_ok"] = False
                    try:
                        os.close(fd_extra)
                    except OSError:
                        pass
                    _log_error(
                        "Lock exclusion probe: O_EXCL is not exclusive on "
                        "this filesystem; sidecar locks are unreliable")
            finally:
                os.close(fd2)
                fd2 = -1
            return
        fd2 = os.open(probe_path, os.O_RDWR)
        _os_lock(fd1, mode)
        try:
            _os_lock(fd2, mode)
        except OSError:
            _LOCK_MODE["exclusion_ok"] = True
        else:
            _LOCK_MODE["exclusion_ok"] = False
            _LOCK_MODE["mode"] = "lockfile"
            _log_lock_fallback(
                "sidecar exclusion probe failed (two handles locked at once)")
    finally:
        for fd in (fd2, fd1):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
        try:
            os.remove(probe_path)
        except OSError:
            pass


def _pid_alive(pid):
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        INVALID_PARAMETER = 87
        handle = kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if handle:
            code = wintypes.DWORD()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            kernel32.CloseHandle(handle)
            return code.value == STILL_ACTIVE
        return kernel32.GetLastError() != INVALID_PARAMETER
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _pid_lock_is_stale(lock_path):
    """Reclaim abandoned lockfiles without stealing a live writer's lock.

    Empty files get a shorter grace period because they represent a process
    interrupted between exclusive creation and writing its owner metadata.
    Populated files retain the normal age and owner checks. A lock older than
    _LOCK_MAX_AGE_SECONDS is stale regardless of owner liveness or host."""

    try:
        age = time.time() - os.path.getmtime(lock_path)
    except OSError:
        return False
    if age < _LOCK_STALE_SECONDS:
        # A process creates the lockfile before writing its PID/host metadata.
        # If it is killed in that tiny window, an empty file remains. Reclaim
        # only after a separate grace period, long enough for a live creator
        # to finish writing its owner record.
        try:
            if age >= _LOCK_INCOMPLETE_SECONDS and os.path.getsize(lock_path) == 0:
                return True
        except OSError:
            return False
        return False
    if age >= _LOCK_MAX_AGE_SECONDS:
        return True
    try:
        with open(lock_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        pid = int(lines[0].strip())
        host = lines[1].strip() if len(lines) > 1 else ""
    except (OSError, ValueError, IndexError):
        return True
    if host != socket.gethostname():
        return False
    return not _pid_alive(pid)


def _acquire_pid_lock(lock_path, display_path, deadline):
    while True:
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
        except FileExistsError:
            if _pid_lock_is_stale(lock_path):
                try:
                    os.remove(lock_path)
                except OSError:
                    pass
                continue
            if time.monotonic() >= deadline:
                raise FileBusyError(f"{display_path} is busy; try again")
            time.sleep(_LOCK_RETRY_SECONDS)
            continue
        except PermissionError as e:
            # Windows can report EACCES (rather than FileExistsError) when
            # O_EXCL encounters a lockfile that another process has open.
            # Treat that sharing conflict as contention and retry until the
            # normal lock timeout, rather than leaking a raw PermissionError.
            if not _lock_busy(e):
                raise
            if time.monotonic() >= deadline:
                raise FileBusyError(f"{display_path} is busy; try again")
            time.sleep(_LOCK_RETRY_SECONDS)
            continue
        try:
            owner = f"{os.getpid()}\n{socket.gethostname()}\n"
            os.write(fd, owner.encode("utf-8"))
        except OSError:
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                os.remove(lock_path)
            except OSError:
                pass
            raise
        return ("pid", fd, lock_path)


def _acquire_sidecar(lock_path, display_path, timeout, deadline):
    while True:
        if file_lock_mode() == "lockfile":
            return _acquire_pid_lock(lock_path, display_path, deadline)
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o666)
        try:
            _os_lock(fd, file_lock_mode())
            return ("os", fd, lock_path)
        except OSError as e:
            try:
                os.close(fd)
            except OSError:
                pass
            if _lock_unsupported(e):
                _LOCK_MODE["mode"] = "lockfile"
                _log_lock_fallback(e.strerror or str(e))
                continue
            if _lock_busy(e):
                if time.monotonic() >= deadline:
                    raise FileBusyError(f"{display_path} is busy; try again")
                time.sleep(_LOCK_RETRY_SECONDS)
                continue
            raise


def _release_sidecar(holder):
    kind, fd, lock_path = holder
    try:
        os.close(fd)
    except OSError:
        pass
    if kind == "pid":
        try:
            os.remove(lock_path)
        except OSError:
            pass


def _acquire_workspace_guard(timeout=_LOCK_TIMEOUT):
    guard_path = os.path.join(BASE_DIR, ".ptos-workspace-restore-guard")
    key = os.path.normcase(os.path.abspath(guard_path))
    held = _lock_held_paths()
    if key in held:
        return None
    lock_path = guard_path + ".lock"
    deadline = time.monotonic() + timeout
    holder = _acquire_sidecar(lock_path, guard_path, timeout, deadline)
    held.add(key)

    def release():
        held.discard(key)
        _release_sidecar(holder)

    return release


def _acquire_file_lock(path, timeout=_LOCK_TIMEOUT):
    """Acquire the sidecar lock for *path*.

    Returns a release callable, or None when the lock is already held by
    this thread (reentrancy — the caller must only call release when it is
    not None). Raises FileBusyError after *timeout* seconds."""
    key = os.path.normcase(os.path.abspath(path))
    held = _lock_held_paths()
    if key in held:
        return None
    guard_release = _acquire_workspace_guard(timeout)
    try:
        if os.path.isfile(_restore_marker_path()):
            if guard_release is not None:
                guard_release()
            raise FileBusyError("Workspace restore is in progress; retry this write")
    except NameError:
        pass
    lock_path = path + ".lock"
    parent = os.path.dirname(lock_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    deadline = time.monotonic() + timeout
    try:
        holder = _acquire_sidecar(lock_path, path, timeout, deadline)
    except BaseException:
        if guard_release is not None:
            guard_release()
        raise
    held.add(key)

    def release():
        held.discard(key)
        _release_sidecar(holder)
        if guard_release is not None:
            guard_release()

    return release


@contextlib.contextmanager
def file_lock(path, timeout=_LOCK_TIMEOUT):
    """Hold an exclusive lock on ``path`` for the duration of the block.

    Locks a sidecar ``path + ".lock"`` (never the data file itself — its
    inode is replaced on rename). Reentrant per thread and path. Raises
    FileBusyError (a PTOSError) after ``timeout`` seconds; the kernel
    releases OS-backend locks if the holder dies, and pid-mode locks are
    reclaimed after _LOCK_STALE_SECONDS when the owner is dead.
    """
    release = _acquire_file_lock(path, timeout)
    try:
        yield
    finally:
        if release is not None:
            release()


# --------------------------------------------------
# Atomic write operations
# --------------------------------------------------

_TMPNAME_ATTEMPTS = 100


def _make_temp_file(path):
    """Create a unique temp file beside *path*: returns (fd, temp_path).

    The unique name means two writers can never collide on the same ``.tmp``
    even if a lock backend is ever bypassed (defence in depth). Created with
    mode 0o666 (honouring the umask) instead of mkstemp's fixed 0600, then
    copymode'd from the target when it exists — the atomic swap replaces the
    live file's inode with this temp, so a 0600 temp would silently drop a
    group-readable log to owner-only on every save. New files get the normal
    umask-respecting mode rather than 0600."""
    dirname = os.path.dirname(path) or "."
    base = os.path.basename(path)
    for _ in range(_TMPNAME_ATTEMPTS):
        temp_path = os.path.join(
            dirname, f"{base}.{os.urandom(4).hex()}.tmp")
        try:
            fd = os.open(temp_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
        except FileExistsError:
            continue
        if os.path.exists(path):
            try:
                shutil.copymode(path, temp_path)
            except OSError:
                pass
        return fd, temp_path
    raise PTOSError(f"Could not create a temp file beside {path}")


_REPLACE_RETRY_DELAY = 0.02
_REPLACE_RETRY_TOTAL = 2.0


def _retry_windows_sharing(op, src, dst):
    deadline = time.monotonic() + _REPLACE_RETRY_TOTAL
    while True:
        try:
            op(src, dst)
            return
        except PermissionError as e:
            if getattr(e, "winerror", None) not in (5, 32, 33):
                raise
            if time.monotonic() >= deadline:
                raise FileBusyError(
                    f"{dst} is in use by another program; try again")
            time.sleep(_REPLACE_RETRY_DELAY)


def replace_with_retry(src, dst):
    """os.replace that survives Windows sharing violations.

    On Windows a target another process holds open without FILE_SHARE_DELETE
    (antivirus, indexer, a viewer) makes the rename fail with PermissionError
    winerror 5/32/33; retrying for a couple of seconds rides out the
    transient, and a persistent one raises FileBusyError (web: HTTP 423)
    with the temp file left in place for the next attempt. POSIX passes
    through — a rename there cannot fail with a sharing violation."""
    if os.name != "nt":
        os.replace(src, dst)
        return
    _retry_windows_sharing(os.replace, src, dst)


def rename_with_retry(src, dst):
    """os.rename with the same Windows sharing-violation retry as
    replace_with_retry (rename fails where replace would overwrite)."""
    if os.name != "nt":
        os.rename(src, dst)
        return
    _retry_windows_sharing(os.rename, src, dst)


def _fsync_dir(dirname):
    """Best-effort fsync of a directory (POSIX) so a rename survives power
    loss; a no-op on Windows and on filesystems that refuse directory fsync."""
    if os.name != "posix":
        return
    try:
        dfd = os.open(dirname or ".", os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(dfd)
    except OSError:
        pass
    finally:
        try:
            os.close(dfd)
        except OSError:
            pass


def atomic_write(filepath, content):
    """Write file atomically: sidecar lock, unique temp, fsync, rename.

    A .bak recovery copy is taken under the lock and removed on success.
    A failure before os.replace leaves the live file untouched (the rename
    is the only mutation), so there is no copy-back restore step."""
    with file_lock(filepath):
        backup_path = filepath + ".bak"
        if os.path.exists(filepath):
            shutil.copy2(filepath, backup_path)
        fd, temp_path = _make_temp_file(filepath)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            replace_with_retry(temp_path, filepath)
        except Exception as e:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
            if os.path.exists(backup_path):
                try:
                    os.remove(backup_path)
                except OSError:
                    pass
            _log_error(f"Atomic write failed for {filepath}: {e}")
            raise
        _fsync_dir(os.path.dirname(filepath) or ".")
        if os.path.exists(backup_path):
            try:
                os.remove(backup_path)
            except OSError:
                pass

def atomic_append(filepath, content):
    """Append a line to a file atomically.

    The read-modify-write span runs under the file's sidecar lock, so two
    appenders can never lose each other's lines. Temp/backup/rollback rules
    match atomic_write."""
    with file_lock(filepath):
        backup_path = filepath + ".bak"
        existing = ""
        if os.path.exists(filepath):
            shutil.copy2(filepath, backup_path)
            with open(filepath, "r", encoding="utf-8") as f:
                existing = f.read()
        fd, temp_path = _make_temp_file(filepath)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                if existing and not existing.endswith("\n"):
                    f.write(existing + "\n")
                elif existing:
                    f.write(existing)
                f.write(content + "\n")
                f.flush()
                os.fsync(f.fileno())
            replace_with_retry(temp_path, filepath)
        except Exception as e:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
            if os.path.exists(backup_path):
                try:
                    os.remove(backup_path)
                except OSError:
                    pass
            _log_error(f"Atomic append failed for {filepath}: {e}")
            raise
        _fsync_dir(os.path.dirname(filepath) or ".")
        if os.path.exists(backup_path):
            try:
                os.remove(backup_path)
            except OSError:
                pass


def _os_write(fd, payload):
    """Single append write — isolated so tests can simulate a partial write.

    On Windows the CRT's ``_write`` on an ``O_APPEND`` handle is *seek to EOF,
    then write* — two syscalls, so two processes can seek to the same position
    and the second write overwrites the first's line. A ``FILE_APPEND_DATA``
    handle makes the kernel position each write at the true end of file
    atomically, matching POSIX ``O_APPEND`` semantics, so the Windows path
    goes through ``WriteFile`` on such a handle.
    """
    if os.name == "nt":
        from ctypes import create_string_buffer, byref
        from ctypes import windll, wintypes, get_last_error
        written = wintypes.DWORD(0)
        buf = create_string_buffer(payload, len(payload))
        if not windll.kernel32.WriteFile(
                fd, buf, len(payload), byref(written), None):
            raise OSError(get_last_error(), "WriteFile failed")
        return written.value
    return os.write(fd, payload)


_ctypes_loaded = False


def _win_kernel():
    import ctypes
    global _ctypes_loaded
    if not _ctypes_loaded:
        import ctypes.wintypes as wt
        ctypes.windll.kernel32.GetFileSizeEx.restype = wt.BOOL
        ctypes.windll.kernel32.SetFilePointerEx.restype = wt.BOOL
        ctypes.windll.kernel32.ReadFile.restype = wt.BOOL
        ctypes.windll.kernel32.WriteFile.restype = wt.BOOL
        ctypes.windll.kernel32.CreateFileW.restype = wt.HANDLE
        ctypes.windll.kernel32.CloseHandle.restype = wt.BOOL
        _ctypes_loaded = True
    import ctypes.wintypes as wt
    return ctypes, wt


def _win_open_append(path):
    ctypes, wt = _win_kernel()
    FILE_READ_DATA = 0x0001
    FILE_APPEND_DATA = 0x0004
    FILE_SHARE_READ = 0x0001
    FILE_SHARE_WRITE = 0x0002
    FILE_SHARE_DELETE = 0x0004
    OPEN_ALWAYS = 4
    FILE_ATTRIBUTE_NORMAL = 0x80
    h = ctypes.windll.kernel32.CreateFileW(
        wt.LPCWSTR(path),
        FILE_READ_DATA | FILE_APPEND_DATA,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, None)
    if not h or h == ctypes.c_void_p(-1).value:
        raise OSError(ctypes.get_last_error(), f"CreateFileW failed: {path}")
    return wt.HANDLE(h)


def _win_handle_size(fd):
    ctypes, wt = _win_kernel()
    size = wt.LARGE_INTEGER()
    if not ctypes.windll.kernel32.GetFileSizeEx(fd, ctypes.byref(size)):
        raise OSError(ctypes.get_last_error(), "GetFileSizeEx failed")
    return size.value


def _win_read_at(fd, pos, n):
    ctypes, wt = _win_kernel()
    k = ctypes.windll.kernel32
    pt = wt.LARGE_INTEGER()
    pt.value = pos
    if not k.SetFilePointerEx(fd, pt, None, 0):
        raise OSError(ctypes.get_last_error(), "SetFilePointerEx failed")
    buf = ctypes.create_string_buffer(n)
    read = wt.DWORD(0)
    if not k.ReadFile(fd, buf, n, ctypes.byref(read), None):
        raise OSError(ctypes.get_last_error(), "ReadFile failed")
    return buf.raw[:read.value]


def _win_close_handle(fd):
    ctypes, wt = _win_kernel()
    ctypes.windll.kernel32.CloseHandle(fd)


def _open_append_handle(filepath):
    if os.name == "nt":
        return _win_open_append(filepath)
    return os.open(filepath, os.O_RDWR | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o666)


def _handle_size(fd):
    if os.name == "nt":
        return _win_handle_size(fd)
    return os.fstat(fd).st_size


def _handle_read_at(fd, pos, n):
    if os.name == "nt":
        return _win_read_at(fd, pos, n)
    os.lseek(fd, pos, os.SEEK_SET)
    return os.read(fd, n)


def _handle_close(fd):
    if os.name == "nt":
        _win_close_handle(fd)
    else:
        os.close(fd)


def _rollback_after_failed_write(fd, filepath, pre_size, payload, written):
    """Best-effort cleanup of a failed/partial append write.

    Truncate back to ``pre_size`` only when the fragment on disk is provably
    ours: either ``written`` is known and the file is exactly
    ``pre_size + written`` bytes, or ``written`` is unknown and the current
    tail byte-matches the start of our own payload. Either way a foreign
    append in between skips the rollback so another writer's lines are never
    cut. Any fragment that stays is isolated by the leading ``\\n`` of the
    next ``append_line_fast`` call, so a skipped rollback is safe. The cut
    goes through ``os.truncate`` (path-based) because a Windows
    ``FILE_APPEND_DATA`` handle cannot ``SetEndOfFile``.
    """
    try:
        now = _handle_size(fd)
        if written is None:
            delta = now - pre_size
            if not 0 < delta <= len(payload):
                return
            if _handle_read_at(fd, pre_size, delta) != payload[:delta]:
                return
        elif now != pre_size + written:
            return
        os.truncate(filepath, pre_size)
    except OSError:
        pass


def append_line_fast(filepath, line):
    """Append one pre-validated text line with a single append-mode write.

    Unlike ``atomic_write``/``atomic_append`` (full-file ``.bak``/``.tmp``/
    rename rewrites), this never rewrites existing bytes, so concurrent
    writers cannot lose one another's lines: the OS positions the write at
    the true end of file — POSIX via an ``O_APPEND`` descriptor, Windows via
    a ``FILE_APPEND_DATA`` handle that writes atomically at EOF where the
    CRT's seek-then-write ``O_APPEND`` would race — and the whole line lands
    in one write. The operation additionally holds the file's sidecar lock
    for its duration, so an append can never land between a rewriting
    editor's read and its rename (the lock the rewriters hold too; one
    exclusive mode on both sides because ``msvcrt`` has no shared
    byte-range lock). A tail that does not end in a newline (a torn
    fragment from an interrupted write, or a hand edit that stripped the
    final newline) is isolated rather than deleted — a leading ``\\n`` is
    written so the new line can never glue onto the fragment. A failed or
    partial write is rolled back via ``_rollback_after_failed_write``
    (guarded so another writer's data is never cut). Callers keep their
    own validation; this is the last write, not a format law.
    """
    data = line.encode("utf-8") + b"\n"
    d = os.path.dirname(filepath)
    if d:
        os.makedirs(d, exist_ok=True)
    with file_lock(filepath):
        fd = None
        try:
            fd = _open_append_handle(filepath)
            pre_size = _handle_size(fd)
            prefix = b""
            if pre_size:
                if _handle_read_at(fd, pre_size - 1, 1) != b"\n":
                    prefix = b"\n"
            payload = prefix + data
            try:
                n = _os_write(fd, payload)
            except OSError:
                _rollback_after_failed_write(fd, filepath, pre_size, payload, None)
                raise
            if n != len(payload):
                _rollback_after_failed_write(fd, filepath, pre_size, payload, n)
                raise OSError(
                    f"Append to {filepath} wrote {n} of {len(payload)} bytes")
        finally:
            if fd is not None:
                try:
                    _handle_close(fd)
                except OSError:
                    pass


def _log_error(message):
    """Log error to ptos_error.log."""
    try:
        log_path = os.path.join(BASE_DIR, "ptos_error.log")
        timestamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {message}\n")
    except Exception:
        pass

def _backup_file(path):
    """Copy path to path.bak before any write operation.
    Silent no-op if file does not exist yet.
    """
    import shutil
    if os.path.exists(path):
        shutil.copy2(path, path + ".bak")


class AtomicWrite:
    """Context manager for atomic file writes under the path's sidecar lock.

    Usage:
        with AtomicWrite(path, "queries") as w:
            data = tomllib.loads(w.read_text())
            ...mutate data...
            tomli_w.dump(data, w.stream)

    The exclusive lock is taken in __enter__ (before the .bak copy) and
    released in __exit__ AFTER os.replace and cache invalidation, so a
    waiting writer re-reads both the new bytes and fresh caches. A nested
    file_lock on the same path is a reentrancy no-op. read_text()/
    read_bytes() read the live file inside the lock.

    On success: unique same-directory temp + fsync + atomic rename, .bak
    removed, cache invalidated. On failure: the temp is removed and the
    error logged — the live file was never touched (the rename is the only
    mutation), so there is no copy-back restore.
    """

    def __init__(self, path, resource=None):
        self.path = path
        self.resource = resource
        self.backup_path = path + ".bak"
        self.temp_path = None
        self._stream = None
        self._release = None

    def __enter__(self):
        self._release = _acquire_file_lock(self.path)
        try:
            if os.path.exists(self.path):
                shutil.copy2(self.path, self.backup_path)
        except BaseException:
            if self._release is not None:
                self._release()
                self._release = None
            raise
        return self

    def read_text(self, encoding="utf-8"):
        """Read the live file — call inside the block (the lock is held).
        Returns "" when the file does not exist yet. Newlines are kept
        untranslated (newline="") so CRLF-preserving writers see the
        original bytes as text."""
        if not os.path.exists(self.path):
            return ""
        with open(self.path, "r", encoding=encoding, newline="") as f:
            return f.read()

    def read_bytes(self):
        """Binary twin of read_text(); b"" when the file does not exist."""
        if not os.path.exists(self.path):
            return b""
        with open(self.path, "rb") as f:
            return f.read()

    @property
    def stream(self):
        if self._stream is None:
            fd, self.temp_path = _make_temp_file(self.path)
            self._stream = os.fdopen(fd, "wb")
        return self._stream

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            self._finish(exc_type, exc_val)
        finally:
            if self._release is not None:
                self._release()
                self._release = None
        return False

    def _finish(self, exc_type, exc_val):
        started = self._stream is not None
        if self._stream is not None:
            try:
                self._stream.flush()
                os.fsync(self._stream.fileno())
            except (OSError, ValueError):
                pass
            try:
                self._stream.close()
            finally:
                self._stream = None

        if exc_type is not None:
            self._remove_temp()
            self._remove_backup()
            if started:
                _log_error(f"Atomic write failed for {self.path}: {exc_val}")
            return

        if self.temp_path is None:
            self._remove_backup()
            return

        try:
            replace_with_retry(self.temp_path, self.path)
        except Exception as e:
            self._remove_temp()
            self._remove_backup()
            _log_error(f"Atomic write failed for {self.path}: {e}")
            raise
        _fsync_dir(os.path.dirname(self.path) or ".")
        self._remove_backup()
        if self.resource:
            _invalidate(self.resource)

    def _remove_temp(self):
        if self.temp_path and os.path.exists(self.temp_path):
            try:
                os.remove(self.temp_path)
            except OSError:
                pass
        self.temp_path = None

    def _remove_backup(self):
        if os.path.exists(self.backup_path):
            try:
                os.remove(self.backup_path)
            except OSError:
                pass

# --------------------------------------------------
# Saved todo views — ["todo.NAME"] config lint
# --------------------------------------------------

TODO_VIEW_LINT_KEYS = ("project", "context", "priority", "due", "search",
                       "linked_to", "include_done", "hide_routines",
                       "groupby", "sort", "add", "area", "attrs", "title",
                       "limit")
TODO_VIEW_LINT_GROUPBYS = ("timeline", "priority", "project", "context", "none")
TODO_VIEW_LINT_SORTS = ("default", "reverse", "most", "fewest")


def lint_todo_views(queries=None):
    """Validate saved ["todo.NAME"] view sections in queries.toml.

    Returns a list of human-readable warnings (empty = clean): unknown
    keys, a bad groupby/sort/limit/add value, or an empty section name.
    Mirrors the strict checks _w_todo applies at resolve time so a
    broken view is caught by `--lint` / `--doctor` before an embed hits
    it. Kept in the engine (not the service) because both CLI entry
    points reach it without importing the service layer.
    """
    if queries is None:
        try:
            queries = get_queries()
        except Exception:
            return []
    if not isinstance(queries, dict):
        return []
    warnings = []
    for key, val in sorted(queries.items()):
        if not key.startswith("todo.") or not isinstance(val, dict):
            continue
        name = key[5:]
        if not name:
            warnings.append("todo view: empty name after the 'todo.' prefix")
            continue
        bad = [k for k in val if k not in TODO_VIEW_LINT_KEYS]
        if bad:
            warnings.append(
                f"todo view '{name}': unsupported key(s) "
                f"{', '.join(sorted(bad))} "
                f"(allowed: {', '.join(sorted(TODO_VIEW_LINT_KEYS))})")
        gb = val.get("groupby")
        if gb and str(gb).strip().lower() not in TODO_VIEW_LINT_GROUPBYS:
            warnings.append(
                f"todo view '{name}': unknown groupby '{gb}' "
                f"(allowed: {', '.join(TODO_VIEW_LINT_GROUPBYS)})")
        srt = val.get("sort")
        if srt and str(srt).strip().lower() not in TODO_VIEW_LINT_SORTS:
            warnings.append(
                f"todo view '{name}': unknown sort '{srt}' "
                f"(allowed: {', '.join(TODO_VIEW_LINT_SORTS)})")
        lim = val.get("limit")
        if lim is not None and lim is not False:
            try:
                int(lim)
            except (TypeError, ValueError):
                warnings.append(
                    f"todo view '{name}': 'limit' must be a whole number, "
                    f"got {lim!r}")
        if "add" in val and not isinstance(val.get("add"), bool):
            warnings.append(f"todo view '{name}': 'add' must be true or false")
        for dkey in ("include_done", "hide_routines"):
            if dkey in val and not isinstance(val.get(dkey), bool):
                warnings.append(
                    f"todo view '{name}': '{dkey}' must be true or false")
    return warnings

# --------------------------------------------------
# Doctor — check PTOS health
# --------------------------------------------------

def doctor_check(verbose=False, fix=False, json_output=False):
    """Run health checks on PTOS installation.
    Returns (errors, warnings, messages).
    """
    errors = []
    warnings = []
    messages = []
    fixes_applied = []
    
    # Python version check
    py_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info < (3, 11):
        errors.append(f"Python 3.11+ required, found {py_version}")
    else:
        messages.append(("Python", f"Python {py_version}"))
    
    # Flask check
    try:
        import flask
        _ = flask
        messages.append(("Flask", "Flask installed"))
    except ImportError:
        errors.append("Flask not installed. Run: pip install flask")

    # File locking backend
    _lock_labels = {"fcntl": "flock", "msvcrt": "msvcrt",
                    "lockfile": "lockfile fallback"}
    mode = file_lock_mode()
    exclusion = _LOCK_MODE.get("exclusion_ok")
    if exclusion is True:
        excl_txt = "exclusion probe passed"
    elif exclusion is False:
        excl_txt = "exclusion probe FAILED"
    else:
        excl_txt = "exclusion not probed"
    messages.append(("File locking",
                     f"{_lock_labels.get(mode, mode)} "
                     f"(sidecar .lock files, {excl_txt})"))

    # .stignore: sidecars and temp files must never sync between devices
    stignore_path = os.path.join(BASE_DIR, ".stignore")
    required_ignores = ("*.tmp", "*.bak", "*.lock")
    if not os.path.exists(stignore_path):
        warnings.append(
            ".stignore missing — transient *.tmp/*.bak/*.lock files may "
            "sync between devices (run --doctor --fix)")
        if fix:
            with open(stignore_path, "w", encoding="utf-8") as f:
                f.write(_STIGNORE)
            fixes_applied.append("Created .stignore")
    else:
        with open(stignore_path, encoding="utf-8", errors="replace") as f:
            existing = f.read()
        have = set(existing.splitlines())
        missing = [p for p in required_ignores if p not in have]
        if missing:
            warnings.append(
                ".stignore is missing: " + ", ".join(missing)
                + " — transient files may sync (run --doctor --fix)")
            if fix:
                with open(stignore_path, "a", encoding="utf-8") as f:
                    if existing and not existing.endswith("\n"):
                        f.write("\n")
                    for pattern in missing:
                        f.write(pattern + "\n")
                fixes_applied.append(
                    "Appended " + ", ".join(missing) + " to .stignore")

    # Config folder check
    if not os.path.isdir(CONFIG_DIR):
        errors.append(f"Config folder missing at {CONFIG_DIR}")
        if fix:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            fixes_applied.append(f"Created config/ folder")
    else:
        messages.append(("config/", "Folder exists"))
    
    # Config files check
    config_file = os.path.join(CONFIG_DIR, "config.toml")
    if not os.path.exists(config_file):
        errors.append("config/config.toml missing")
        if fix:
            _write_if_missing(CONFIG_PATH, _load_starter("config"), "config/config.toml")
            fixes_applied.append("Created config/config.toml")
    else:
        messages.append(("config/config.toml", "Exists"))
    
    schema_file = os.path.join(CONFIG_DIR, "schema.toml")
    if not os.path.exists(schema_file):
        errors.append("config/schema.toml missing")
        if fix:
            _write_if_missing(SCHEMA_PATH, _load_starter("schema"), "config/schema.toml")
            fixes_applied.append("Created config/schema.toml")
    else:
        messages.append(("config/schema.toml", "Exists"))
    
    queries_file = os.path.join(CONFIG_DIR, "queries.toml")
    if not os.path.exists(queries_file):
        warnings.append("config/queries.toml missing (optional)")
        if fix:
            _write_if_missing(QUERIES_PATH, _load_starter("queries"), "config/queries.toml")
            fixes_applied.append("Created config/queries.toml")
    else:
        messages.append(("config/queries.toml", "Exists"))
        warnings.extend(lint_todo_views())

    presets_file = os.path.join(CONFIG_DIR, "presets.toml")
    if not os.path.exists(presets_file):
        warnings.append("config/presets.toml missing (optional)")
        if fix:
            _write_if_missing(PRESETS_PATH, _load_starter("presets"), "config/presets.toml")
            fixes_applied.append("Created config/presets.toml")
    else:
        messages.append(("config/presets.toml", "Exists"))
    
    # Records folder check
    if not os.path.isdir(RECORDS_DIR):
        errors.append(f"Records folder missing at {RECORDS_DIR}")
        if fix:
            os.makedirs(RECORDS_DIR, exist_ok=True)
            fixes_applied.append(f"Created records/ folder")
    else:
        messages.append(("records/", "Folder exists"))
        
        # Check for year log files
        log_files = get_log_files()
        if not log_files:
            errors.append("No records found (create at least one .log file)")
            if fix:
                year_log = os.path.join(RECORDS_DIR, f"{dt.date.today().year}.log")
                open(year_log, "a", encoding="utf-8").close()
                fixes_applied.append(f"Created records/{dt.date.today().year}.log")
        else:
            messages.append(("records/*.log", f"{len(log_files)} file(s)"))
    
    # Templates folder check
    if not os.path.isdir(TEMPLATE_DIR):
        warnings.append("templates/ folder missing (optional)")
        if fix:
            os.makedirs(TEMPLATE_DIR, exist_ok=True)
            fixes_applied.append("Created templates/ folder")
    else:
        messages.append(("templates/", "Folder exists"))
    
    for _name in ("journal", "weekly_review", "monthly_review",
                  "quarterly_review", "yearly_review"):
        _tpl = os.path.join(TEMPLATE_DIR, f"{_name}.md")
        if os.path.exists(_tpl):
            messages.append((f"templates/{_name}.md", "Exists"))
        else:
            warnings.append(f"templates/{_name}.md missing (optional)")
            if fix:
                _write_if_missing(_tpl, _load_starter(_name),
                                  f"templates/{_name}.md")
                fixes_applied.append(f"Created templates/{_name}.md")
    
    # ── Spec checks: TOML validity, config shape, .ptos_home, data sanity ──
    
    # TOML syntax validity
    for label, path in [("schema.toml", SCHEMA_PATH), ("queries.toml", QUERIES_PATH),
                         ("presets.toml", PRESETS_PATH), ("config.toml", CONFIG_PATH)]:
        if os.path.isfile(path):
            try:
                with open(path, "rb") as f:
                    tomllib.load(f)
                messages.append((f"TOML {label}", "Valid syntax"))
            except tomllib.TOMLDecodeError as e:
                errors.append(f"{label}: invalid TOML — {e}")

    if os.path.isfile(QUERIES_PATH):
        try:
            with open(QUERIES_PATH, "rb") as f:
                queries_config = tomllib.load(f)
            for section in ("metrics", "dashboards"):
                entries = queries_config.get(section, {})
                if not isinstance(entries, dict):
                    continue
                for name, entry in entries.items():
                    if (name in queries_config and isinstance(entry, dict)
                            and queries_config[name] == entry):
                        warnings.append(
                            f"queries.toml: top-level [{name}] duplicates "
                            f"[{section}.{name}]; possible folder move corruption")
        except (OSError, tomllib.TOMLDecodeError):
            pass
    
    # Config shape sanity — check for numeric fields in schema
    if os.path.isfile(SCHEMA_PATH):
        try:
            schema = get_schema()
            int_fields = [f for f, m in schema.get("fields", {}).items()
                          if isinstance(m, dict) and m.get("type") == "int"]
            if not int_fields:
                warnings.append("schema.toml: no fields declared type=\"int\" — "
                                "min/max/sum metrics will silently show \"no data\"")
            else:
                messages.append(("schema.toml numeric fields", f"{len(int_fields)} declared"))
        except (SystemExit, Exception):
            pass
    
    # .ptos_home sanity check
    bootstrap = os.path.join(SCRIPT_DIR, ".ptos_home")
    if os.path.isfile(bootstrap):
        with open(bootstrap, encoding="utf-8") as f:
            home_path = f.read().strip()
        tmp_root = os.path.realpath(tempfile.gettempdir())
        if os.path.realpath(home_path).startswith(tmp_root) or "pytest-of-" in home_path:
            if os.path.realpath(home_path) != os.path.realpath(BASE_DIR):
                errors.append(f".ptos_home points at a temp path: {home_path}")
            else:
                messages.append((".ptos_home", f"-> {home_path}"))
        elif not os.path.isdir(home_path):
            errors.append(f".ptos_home points at a nonexistent path: {home_path}")
        else:
            messages.append((".ptos_home", f"-> {home_path}"))
    
    # Data sanity — empty-when-shouldn't-be checks
    current_year_log = os.path.join(RECORDS_DIR, f"{dt.date.today().year}.log")
    if os.path.isfile(current_year_log):
        size = os.path.getsize(current_year_log)
        if size == 0:
            warnings.append(f"records/{dt.date.today().year}.log is 0 bytes — "
                            "check for data loss before assuming fresh install")
        else:
            messages.append((f"records/{dt.date.today().year}.log", f"{size} bytes"))
    
    for folder, path in [("config", CONFIG_DIR), ("todo", TODO_DIR)]:
        if os.path.isdir(path) and not os.listdir(path):
            warnings.append(f"{folder}/ exists but is empty")

    # Sync conflict check
    try:
        conflicts = find_sync_conflicts()
        if conflicts:
            by_type = {}
            for c in conflicts:
                by_type.setdefault(c["file_type"], []).append(c)
            for ftype, files in sorted(by_type.items()):
                warnings.append(f"{len(files)} sync conflict file(s) in {ftype}")
            warnings.append("Run 'ptos --resolve-conflicts' to review and merge")
    except Exception:
        pass
    
    # Output results
    if json_output:
        return {
            "status": "errors" if errors else "warnings" if warnings else "ok",
            "errors": len(errors),
            "warnings": len(warnings),
            "checks": [
                {"name": name, "status": "pass" if name in [m[0] for m in messages] else "fail", "message": msg}
                for name, msg in messages
            ]
        }
    
    return errors, warnings, messages, fixes_applied

def print_doctor_results(errors, warnings, messages, fixes_applied, verbose=False, fix=False):
    """Print doctor check results in human-readable format."""
    print("\nPTOS Doctor")
    print("=" * 40)
    print()
    
    if verbose:
        print("Checks:")
        for name, msg in messages:
            print(f"  [OK]   {name}: {msg}")
    
    if warnings and (verbose or not fix):
        print()
        for w in warnings:
            print(f"  [WARN] {w}")
    
    if errors:
        print()
        for e in errors:
            print(f"  [FAIL] {e}")
    
    if fix and fixes_applied:
        print()
        print("Fixes applied:")
        for f in fixes_applied:
            print(f"  - {f}")
    
    print()
    if errors:
        print(f"Summary: {len(errors)} error(s), {len(warnings)} warning(s)")
    elif warnings:
        print(f"Summary: {len(warnings)} warning(s)")
    else:
        print("All checks passed!")

# --------------------------------------------------
# Backup functions
# --------------------------------------------------

def _backup_manifest(backup_type, included_paths, file_count):
    try:
        version = open(VERSION_FILE, encoding="utf-8").read().strip() or "unknown"
    except OSError:
        version = "unknown"
    return {
        "format": BACKUP_FORMAT,
        "format_version": BACKUP_FORMAT_VERSION,
        "backup_type": backup_type,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "ptos_version": version,
        "included_paths": sorted(included_paths),
        "file_count": file_count,
    }


def _write_backup_manifest(zf, backup_type):
    paths = sorted(zf.namelist())
    file_count = sum(1 for info in zf.infolist() if not info.is_dir())
    zf.writestr(BACKUP_MANIFEST, json.dumps(
        _backup_manifest(backup_type, paths, file_count),
        ensure_ascii=False, indent=2) + "\n")


def _allowed_backup_roots():
    roots = set(BACKUP_FOLDERS) | {"exports"}
    try:
        configured = get_backup_config().get("folders", [])
    except Exception:
        configured = []
    if isinstance(configured, (tuple, list)):
        for value in configured:
            if (isinstance(value, str) and value and value not in {".", ".."}
                    and "/" not in value and "\\" not in value and ":" not in value
                    and not value.endswith((".", " "))
                    and not any(char in value for char in '<>"|?*')):
                roots.add(value)
    return roots


def _validate_backup_archive(zip_path, expected_type):
    """Validate a manifested archive without extracting any untrusted paths."""
    try:
        zf = zipfile.ZipFile(zip_path, "r")
    except (OSError, zipfile.BadZipFile) as e:
        raise PTOSError("Invalid backup ZIP") from e
    with zf:
        infos = zf.infolist()
        if len(infos) > BACKUP_MAX_ENTRIES:
            raise PTOSError("Backup contains too many entries")
        total_size = sum(info.file_size for info in infos)
        if total_size > BACKUP_MAX_UNCOMPRESSED:
            raise PTOSError("Backup exceeds the uncompressed size limit")
        for info in infos:
            if info.flag_bits & 1:
                raise PTOSError("Encrypted backup entries are not supported")
            if info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                raise PTOSError("Unsupported backup compression method")
            if info.compress_size == 0 and info.file_size:
                raise PTOSError("Backup contains an invalid compression ratio")
            if info.compress_size and info.file_size / info.compress_size > BACKUP_MAX_RATIO:
                raise PTOSError("Backup contains an excessive compression ratio")
        try:
            bad_file = zf.testzip()
        except Exception as e:
            raise PTOSError("Backup ZIP integrity check failed") from e
        if bad_file:
            raise PTOSError(f"Backup ZIP integrity check failed: {bad_file}")

        normalized = {}
        canonical_names = set()
        for info in infos:
            name = info.filename
            if not name or "\\" in name or name.startswith("/") or ":" in name:
                raise PTOSError(f"Invalid backup path: {name!r}")
            is_dir = info.is_dir()
            path = name[:-1] if is_dir else name
            parts = path.split("/")
            if any(part in {"", ".", ".."} for part in parts):
                raise PTOSError(f"Invalid backup path: {name!r}")
            canonical = path.casefold()
            if canonical in canonical_names:
                raise PTOSError(f"Duplicate or conflicting backup path: {name!r}")
            canonical_names.add(canonical)
            mode = (info.external_attr >> 16) & 0xFFFF
            kind = mode & 0o170000
            if kind and kind not in {0o100000, 0o040000}:
                raise PTOSError(f"Unsupported backup entry type: {name!r}")
            if (kind == 0o040000) != is_dir and kind:
                raise PTOSError(f"Backup entry type does not match its path: {name!r}")
            if name in normalized:
                raise PTOSError(f"Duplicate backup path: {name!r}")
            normalized[name] = (info, is_dir, parts)

        for name, (_, is_dir, _) in normalized.items():
            if is_dir:
                continue
            prefix = name.rstrip("/").casefold() + "/"
            if any(other.casefold().startswith(prefix)
                   for other in normalized if other != name):
                raise PTOSError(f"Conflicting backup paths: {name!r}")

        manifest_item = normalized.get(BACKUP_MANIFEST)
        if not manifest_item or manifest_item[1]:
            raise PTOSError("Backup manifest is missing")
        if manifest_item[0].file_size > 1024 * 1024:
            raise PTOSError("Backup manifest exceeds the size limit")
        try:
            manifest = json.loads(zf.read(BACKUP_MANIFEST).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError) as e:
            raise PTOSError("Backup manifest is invalid JSON") from e
        if not isinstance(manifest, dict):
            raise PTOSError("Backup manifest must be a JSON object")
        if manifest.get("format") != BACKUP_FORMAT:
            raise PTOSError("Unsupported backup format")
        if (type(manifest.get("format_version")) is not int
                or manifest["format_version"] != BACKUP_FORMAT_VERSION):
            raise PTOSError("Unsupported backup format version")
        if manifest.get("backup_type") == "schema-bundle" and expected_type != "schema-bundle":
            raise PTOSError("This is a Share Schema bundle; use Import Bundle instead of Import Config / Restore")
        if manifest.get("backup_type") != expected_type:
            raise PTOSError(f"Expected a {expected_type} backup")
        if (not isinstance(manifest.get("created_at"), str)
                or not isinstance(manifest.get("ptos_version"), str)):
            raise PTOSError("Backup manifest metadata is incomplete")
        try:
            dt.datetime.fromisoformat(manifest["created_at"])
        except ValueError as e:
            raise PTOSError("Backup manifest timestamp is invalid") from e
        paths = manifest.get("included_paths")
        actual_paths = sorted(name for name in normalized if name != BACKUP_MANIFEST)
        if (not isinstance(paths, list) or any(not isinstance(p, str) for p in paths)
                or paths != actual_paths):
            raise PTOSError("Backup manifest paths do not match the archive")
        file_count = sum(1 for name, (_, is_dir, _) in normalized.items()
                         if name != BACKUP_MANIFEST and not is_dir)
        if type(manifest.get("file_count")) is not int or manifest["file_count"] != file_count:
            raise PTOSError("Backup manifest file count does not match the archive")

        roots = _allowed_backup_roots()
        found_roots = set()
        for name, (_, is_dir, parts) in normalized.items():
            if name == BACKUP_MANIFEST:
                continue
            root = parts[0]
            if root not in roots:
                raise PTOSError(f"Unsupported top-level backup path: {root!r}")
            if len(parts) == 1 and not is_dir:
                raise PTOSError(f"Workspace root must be a directory: {name!r}")
            found_roots.add(root)
            if expected_type == "config":
                if (root != "config" or not (
                        (is_dir and len(parts) == 1)
                        or (not is_dir and len(parts) == 2 and parts[1].endswith(".toml")))):
                    raise PTOSError(f"Invalid config backup path: {name!r}")
            if root == "config" and len(parts) > 1 and parts[-1].endswith(".toml"):
                try:
                    tomllib.loads(zf.read(name).decode("utf-8"))
                except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
                    raise PTOSError(f"Invalid TOML in backup: {name}") from e
        if expected_type == "full" and not {"config", "records"}.issubset(found_roots):
            raise PTOSError("Full backup must include config/ and records/")
        if expected_type == "config" and "config" not in found_roots:
            raise PTOSError("Config backup must include config/")
        return manifest


def _write_zip_tree(zf, source, arc_root):
    zf.write(source, arc_root.rstrip("/") + "/")
    for root, _dirs, files in os.walk(source):
        for name in files:
            if _is_writer_leftover(name):
                continue
            path = os.path.join(root, name)
            arcname = os.path.relpath(path, os.path.dirname(source)).replace(os.sep, "/")
            zf.write(path, arcname)

def backup_data(force=False):
    """Create a timestamped backup ZIP of configured folders.
    Returns the path to the created backup file.
    Automatically removes oldest backups if limit is exceeded.
    Uses atomic write with .tmp file for crash safety.
    
    Args:
        force: If True, backup even if no changes detected
    """
    backup_folders = get_backup_folders()
    
    # Validate mandatory folders exist
    if not os.path.isdir(CONFIG_DIR):
        raise Exception("Cannot create full backup: config/ folder missing")
    if not os.path.isdir(RECORDS_DIR):
        raise Exception("Cannot create full backup: records/ folder missing")
    
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    temp_path = os.path.join(BACKUP_DIR, f".ptos-backup-full-{timestamp}.tmp")
    final_path = os.path.join(BACKUP_DIR, f"ptos-backup-full-{timestamp}.zip")

    # Snapshot *before* the walk: a file synced in while the archive is built
    # is then absent from the snapshot, so the next should_backup() flags it
    # instead of treating it as already backed up.
    snapshot = _scan_backup_files()

    try:
        # Write to .tmp file (skip .bak files)
        with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for folder in backup_folders:
                folder_path = os.path.join(BASE_DIR, folder)
                if os.path.exists(folder_path):
                    _write_zip_tree(zf, folder_path, folder)
            _write_backup_manifest(zf, "full")
        
        # Verify ZIP integrity
        with zipfile.ZipFile(temp_path, "r") as zf:
            bad_file = zf.testzip()
            if bad_file:
                raise Exception(f"ZIP verification failed: {bad_file}")
        
        # Atomic rename to final location
        replace_with_retry(temp_path, final_path)
        
        # Clean up old backups if limit exceeded
        _cleanup_old_backups()

        write_backup_state(snapshot)
        return final_path
        
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        _log_error(f"Backup failed: {e}")
        raise


def backup_if_needed():
    """Create backup only if changes detected since last backup.
    Returns tuple: (backup_created: bool, backup_path: str or None)
    """
    try:
        if should_backup():
            backup_path = backup_data()
            return True, backup_path
        return False, None
    except Exception as e:
        _log_error(f"Smart backup failed: {e}")
        return False, None

def backup_config():
    """Create a timestamped backup ZIP of config/ folder only.
    Returns the path to the created backup file.
    Uses atomic write with .tmp file for crash safety.
    """
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    temp_path = os.path.join(BACKUP_DIR, f".ptos-backup-config-{timestamp}.tmp")
    final_path = os.path.join(BACKUP_DIR, f"ptos-backup-config-{timestamp}.zip")
    
    config_path = os.path.join(BASE_DIR, "config")
    
    try:
        # Write to .tmp file
        with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_DEFLATED) as zf:
            if os.path.exists(config_path):
                zf.write(config_path, "config/")
                for file in os.listdir(config_path):
                    if file.endswith(".toml") and os.path.isfile(os.path.join(config_path, file)):
                        file_path = os.path.join(config_path, file)
                        zf.write(file_path, os.path.join("config", file))
            _write_backup_manifest(zf, "config")
        
        # Verify ZIP integrity
        with zipfile.ZipFile(temp_path, "r") as zf:
            bad_file = zf.testzip()
            if bad_file:
                raise Exception(f"ZIP verification failed: {bad_file}")
        
        # Atomic rename to final location
        replace_with_retry(temp_path, final_path)
        
        # Clean up old backups if limit exceeded
        _cleanup_old_backups()
        
        return final_path
        
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        _log_error(f"Config backup failed: {e}")
        raise

def _restore_marker_path():
    return os.path.join(BASE_DIR, ".ptos-restore-transaction.json")


def _write_restore_marker(transaction_id, folders, existed):
    marker_path = _restore_marker_path()
    fd, temp_path = tempfile.mkstemp(prefix=".ptos-restore-marker-", dir=BASE_DIR)
    data = json.dumps({"id": transaction_id, "folders": folders,
                       "existed": existed}, sort_keys=True).encode("utf-8")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    replace_with_retry(temp_path, marker_path)


def _move_displaced(path, displaced_dir, folder):
    os.makedirs(displaced_dir, exist_ok=True)
    stem = folder.replace("/", "_")
    target = os.path.join(displaced_dir, stem)
    suffix = 1
    while os.path.lexists(target):
        target = os.path.join(displaced_dir, f"{stem}-{suffix}")
        suffix += 1
    rename_with_retry(path, target)


def _recover_pending_restore_locked():
    """Roll back an interrupted restore before the workspace accepts writes."""
    marker_path = _restore_marker_path()
    if not os.path.lexists(marker_path):
        return False
    try:
        if os.path.islink(marker_path) or not os.path.isfile(marker_path):
            raise PTOSError("Restore transaction marker is unsafe; workspace preserved")
        with open(marker_path, "r", encoding="utf-8") as fh:
            marker = json.load(fh)
        transaction_id = marker.get("id")
        folders = marker.get("folders")
        existed = marker.get("existed")
        if (not isinstance(transaction_id, str) or not re.fullmatch(r"[0-9a-f]{32}", transaction_id)
                or not isinstance(folders, list) or not folders
                or folders != sorted(set(folders)) or not isinstance(existed, dict)
                or set(existed) != set(folders)):
            raise PTOSError("Restore transaction marker is malformed; workspace preserved")
        allowed = _allowed_backup_roots()
        if any(not isinstance(folder, str) or folder not in allowed for folder in folders):
            raise PTOSError("Restore transaction marker contains an unknown folder; workspace preserved")
        if any(not isinstance(existed.get(folder), bool) for folder in folders):
            raise PTOSError("Restore transaction marker is incomplete; workspace preserved")
        transaction_dir = os.path.join(BASE_DIR, f".ptos-restore-txn-{transaction_id}")
        real_base = os.path.realpath(BASE_DIR)
        real_transaction = os.path.realpath(transaction_dir)
        if (os.path.islink(transaction_dir)
                or not real_transaction.startswith(real_base + os.sep)):
            raise PTOSError("Restore transaction directory is unsafe; workspace preserved")
        snapshot_dir = os.path.join(transaction_dir, "original")
        displaced_dir = os.path.join(transaction_dir, "displaced")
        for folder in folders:
            destination = os.path.join(BASE_DIR, folder)
            snapshot = os.path.join(snapshot_dir, folder)
            if existed[folder]:
                if os.path.islink(snapshot) or not os.path.isdir(snapshot):
                    raise PTOSError("Restore snapshot is missing; workspace preserved")
                if os.path.lexists(destination):
                    _move_displaced(destination, displaced_dir, folder)
                restore_tmp = os.path.join(BASE_DIR, f".ptos-recover-{transaction_id}-{folder}")
                if os.path.lexists(restore_tmp):
                    if os.path.isdir(restore_tmp) and not os.path.islink(restore_tmp):
                        shutil.rmtree(restore_tmp)
                    else:
                        os.remove(restore_tmp)
                shutil.copytree(snapshot, restore_tmp, symlinks=True)
                rename_with_retry(restore_tmp, destination)
            elif os.path.lexists(destination):
                _move_displaced(destination, displaced_dir, folder)
        os.remove(marker_path)
        shutil.rmtree(transaction_dir, ignore_errors=True)
        return True
    except Exception as e:
        if isinstance(e, PTOSError):
            raise
        raise PTOSError(f"Restore recovery failed; transaction data preserved: {e}") from e


def recover_pending_restore():
    release = _acquire_workspace_guard()
    try:
        return _recover_pending_restore_locked()
    finally:
        if release is not None:
            release()


def _create_recovery_backup(transaction_dir, backup_type, folders):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(BACKUP_DIR,
                        f"ptos-backup-{backup_type}-recovery-{stamp}-{uuid.uuid4().hex[:8]}.zip")
    fd, temp_path = tempfile.mkstemp(prefix=".ptos-recovery-", suffix=".tmp", dir=BACKUP_DIR)
    os.close(fd)
    snapshot = os.path.join(transaction_dir, "original")
    try:
        with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for folder in folders:
                source = os.path.join(snapshot, folder)
                if os.path.isdir(source):
                    _write_zip_tree(zf, source, folder)
            _write_backup_manifest(zf, backup_type)
        replace_with_retry(temp_path, path)
        return path
    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def _restore_from_archive_locked(zip_path, backup_type):
    if not os.path.exists(zip_path):
        raise FileNotFoundError(f"Backup file not found: {zip_path}")
    recover_pending_restore()
    manifest = _validate_backup_archive(zip_path, backup_type)
    roots = sorted({name.rstrip("/").split("/", 1)[0]
                    for name in manifest["included_paths"]})
    if not roots:
        raise PTOSError("Backup contains no workspace folders")
    for folder in roots:
        source = os.path.join(BASE_DIR, folder)
        if os.path.islink(source):
            raise PTOSError(f"Workspace folder is a symlink: {folder}")
        if os.path.lexists(source) and not os.path.isdir(source):
            raise PTOSError(f"Workspace path is not a directory: {folder}")
    transaction_id = uuid.uuid4().hex
    transaction_dir = os.path.join(BASE_DIR, f".ptos-restore-txn-{transaction_id}")
    stage_dir = os.path.join(transaction_dir, "new")
    snapshot_dir = os.path.join(transaction_dir, "original")
    os.makedirs(stage_dir)
    os.makedirs(snapshot_dir)
    marker_written = False
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for info in zf.infolist():
                if info.filename == BACKUP_MANIFEST:
                    continue
                relative = info.filename.rstrip("/")
                target = os.path.join(stage_dir, *relative.split("/"))
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with zf.open(info, "r") as source, open(target, "wb") as output:
                    shutil.copyfileobj(source, output)
        existed = {}
        for folder in roots:
            source = os.path.join(BASE_DIR, folder)
            existed[folder] = os.path.isdir(source)
            if existed[folder]:
                shutil.copytree(source, os.path.join(snapshot_dir, folder), symlinks=True)
        _sweep_writer_leftovers(snapshot_dir)
        _create_recovery_backup(transaction_dir, backup_type, roots)
        _write_restore_marker(transaction_id, roots, existed)
        marker_written = True
        for folder in roots:
            destination = os.path.join(BASE_DIR, folder)
            replacement = os.path.join(stage_dir, folder)
            if os.path.lexists(destination):
                _move_displaced(destination, os.path.join(transaction_dir, "displaced"), folder)
            rename_with_retry(replacement, destination)
        os.remove(_restore_marker_path())
        shutil.rmtree(transaction_dir, ignore_errors=True)
    except Exception as e:
        if marker_written:
            recover_pending_restore()
        else:
            shutil.rmtree(transaction_dir, ignore_errors=True)
        raise PTOSError(f"Failed to restore {backup_type} backup: {e}") from e


def _restore_from_archive(zip_path, backup_type):
    release = _acquire_workspace_guard()
    try:
        return _restore_from_archive_locked(zip_path, backup_type)
    finally:
        if release is not None:
            release()


def restore_data(zip_path):
    """Validate and transactionally restore a full manifested workspace ZIP."""
    _restore_from_archive(zip_path, "full")
    _invalidate_all()


def restore_config(zip_path):
    """Validate and transactionally restore a config-only manifested ZIP."""
    _restore_from_archive(zip_path, "config")
    _invalidate("config")

def list_backups():
    """Return list of backup files with creation dates, sorted newest first.
    Returns list of tuples: (filename, created_datetime, type)
    type is 'full' for ptos-backup-full-*.zip or 'config' for ptos-backup-config-*.zip
    """
    os.makedirs(BACKUP_DIR, exist_ok=True)
    backups = []
    for f in os.listdir(BACKUP_DIR):
        if f.startswith("ptos-backup-full-") and f.endswith(".zip"):
            path = os.path.join(BACKUP_DIR, f)
            mtime = dt.datetime.fromtimestamp(os.path.getmtime(path))
            backups.append((f, mtime, "full"))
        elif f.startswith("ptos-backup-config-") and f.endswith(".zip"):
            path = os.path.join(BACKUP_DIR, f)
            mtime = dt.datetime.fromtimestamp(os.path.getmtime(path))
            backups.append((f, mtime, "config"))
    backups.sort(key=lambda x: x[1], reverse=True)
    return backups

def delete_backup(filename):
    """Delete a specific backup file.
    Returns True on success, raises error on failure.
    """
    backup_path = os.path.join(BACKUP_DIR, filename)
    if not os.path.exists(backup_path):
        raise FileNotFoundError(f"Backup not found: {filename}")
    if not ((filename.startswith("ptos-backup-full-") or filename.startswith("ptos-backup-config-")) and filename.endswith(".zip")):
        raise ValueError("Invalid backup filename")
    os.remove(backup_path)
    return True

def _cleanup_old_backups():
    """Remove oldest full backups if max_backups limit is exceeded.
    Also cleans up config backups if max_config_backups limit is exceeded.
    """
    backups = list_backups()
    
    # Clean up full backups
    full_backups = [(n, m, t) for n, m, t in backups if t == "full"]
    max_full_backups = get_backup_max_backups()
    
    if len(full_backups) > max_full_backups:
        # Get list of filenames to delete (oldest, beyond the limit)
        to_delete = full_backups[max_full_backups:]
        for name, _, _ in to_delete:
            backup_path = os.path.join(BACKUP_DIR, name)
            if os.path.exists(backup_path):
                os.remove(backup_path)
    
    # Clean up config backups
    config_backups = [(n, m, t) for n, m, t in backups if t == "config"]
    max_config_backups = get_backup_max_config_backups()
    
    if len(config_backups) > max_config_backups:
        # Get list of filenames to delete (oldest, beyond the limit)
        to_delete = config_backups[max_config_backups:]
        for name, _, _ in to_delete:
            backup_path = os.path.join(BACKUP_DIR, name)
            if os.path.exists(backup_path):
                os.remove(backup_path)

def migrate_backup_dir():
    """One-time migration: move backups/ from inside BASE_DIR to sibling ptos-backups/."""
    old_path = os.path.join(BASE_DIR, "backups")
    if os.path.isdir(old_path) and old_path != BACKUP_DIR and not os.path.isdir(BACKUP_DIR):
        try:
            print(f"Moving backups from {old_path} to {BACKUP_DIR}...")
            os.makedirs(os.path.dirname(BACKUP_DIR), exist_ok=True)
            shutil.move(old_path, BACKUP_DIR)
            print("Backups moved. Old location no longer used.")
        except Exception as e:
            print(f"Warning: could not migrate backups: {e}")

def check_backup_folders():
    """Check if all required backup folders exist.
    Returns tuple: (all_exist: bool, missing_folders: list)
    """
    backup_folders = get_backup_folders()
    missing = []
    for folder in backup_folders:
        folder_path = os.path.join(BASE_DIR, folder)
        if not os.path.exists(folder_path):
            missing.append(folder)
    return len(missing) == 0, missing

SCHEMA_PATH  = os.path.join(CONFIG_DIR, "schema.toml")
QUERIES_PATH = os.path.join(CONFIG_DIR, "queries.toml")
CONFIG_PATH  = os.path.join(CONFIG_DIR, "config.toml")
PRESETS_PATH = os.path.join(CONFIG_DIR, "presets.toml")

# --------------------------------------------------
# Config cache  (load once, reuse everywhere)
# --------------------------------------------------

_CACHE = {}

# Newest data-file mtime, cached briefly so the per-request "last change"
# indicator never re-walks the tree on every page render.
_LAST_CHANGE_TTL = 5.0
_LAST_CHANGE_CACHE = {"stamp": 0.0, "value": None}

# Maps resource names to the cache keys they depend on
_CACHE_DEPS = {
    "schema":  ["schema", "derived_fields", "numeric_fields", "datetime_fields"],
    "queries": ["queries"],
    "config":  ["config", "date_fmt"],
    "presets": ["presets"],
}

# Monotonic token bumped whenever record-derived data may have changed. A
# builder captures records_gen() before it starts and stores its result only
# if the token is unchanged afterwards, so a write that lands mid-build can
# never be cached as if it were the post-write truth.
_RECORDS_GEN = 0


def bump_records_gen():
    """Signal that record-derived values may be stale."""
    global _RECORDS_GEN
    _RECORDS_GEN += 1


def records_gen():
    return _RECORDS_GEN


def _invalidate(resource):
    """Invalidate cache for a resource and all its dependent keys."""
    if isinstance(resource, str):
        resource = [resource]
    keys = set()
    for r in resource:
        keys.update(_CACHE_DEPS.get(r, [r]))
    for key in keys:
        _CACHE.pop(key, None)
    # Any data write can change what a browse query returns — record content
    # itself, or config/schema-driven row formatting — so drop the record-result
    # cache, the shared per-file parse cache, and bump the generation token.
    _pop_cache_prefixes(("recs:", "pf:", "row:"))
    bump_records_gen()


def _invalidate_all():
    """Invalidate every cached key."""
    for key in list(_CACHE.keys()):
        _CACHE.pop(key, None)
    _WHERE_TOKEN_CACHE.clear()
    _IS_EXPRESSION_CACHE.clear()
    _FILTER_DERIVED_CACHE.clear()
    bump_records_gen()
    # A PTOS write invalidates everything already, so re-baseline the
    # external-change signature to the post-write state instead of letting the
    # watcher report our own write as a foreign one.
    rebaseline_external_watch()


# --------------------------------------------------
# External change detection (folder sync / another tool)
# --------------------------------------------------
#
# Every cache above is only invalidated by PTOS's own writes. When a file
# arrives through folder sync (or is edited in a text editor on another
# machine) the running server keeps serving the old parse until something
# happens to invalidate it. check_external_changes() stats the cache-relevant
# data files, and drops only the keys the changed files actually feed.
#
# Todo/journal/notes are deliberately not watched: nothing in those layers is
# cached in memory (verified — ptos_todo.py holds no module-level caches), so
# they are read from disk on every request already.

_EXT_WATCH_LOCK = threading.Lock()
_EXT_WATCH_STATE = {"signature": None, "last_check": 0.0}
_EXT_CHECK_INTERVAL = 1.0

# Cache keys derived from record files.
_EXT_RECORD_PREFIXES = ("frwl:", "recs:", "pf:", "row:", "history:", "habit:", "calendar:")
# Config file -> the resource key it feeds.
_EXT_CONFIG_KEYS = {
    "config/schema.toml": "schema",
    "config/queries.toml": "queries",
    "config/config.toml": "config",
    "config/presets.toml": "presets",
}


def _data_signature():
    """(relpath, mtime_ns, size) for every cache-relevant data file.

    Paths are relative to BASE_DIR with forward slashes so the signature is
    identical on Windows and POSIX. Directories that do not exist yet are
    simply absent from the tuple.
    """
    entries = []
    for root, _dirs, files in os.walk(RECORDS_DIR):
        for name in files:
            if not name.endswith(".log"):
                continue
            path = os.path.join(root, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            rel = os.path.relpath(path, BASE_DIR).replace(os.sep, "/")
            entries.append((rel, st.st_mtime_ns, st.st_size))
    for rel in _EXT_CONFIG_KEYS:
        path = os.path.join(CONFIG_DIR, os.path.basename(rel))
        try:
            st = os.stat(path)
        except OSError:
            continue
        entries.append((rel, st.st_mtime_ns, st.st_size))
    entries.sort()
    return tuple(entries)


def _diff_signature(old, new):
    """Relative paths whose (mtime_ns, size) differs between two signatures."""
    old_map = {rel: (mtime, size) for rel, mtime, size in old}
    new_map = {rel: (mtime, size) for rel, mtime, size in new}
    changed = set()
    for rel, value in new_map.items():
        if old_map.get(rel) != value:
            changed.add(rel)
    for rel in old_map:
        if rel not in new_map:
            changed.add(rel)
    return sorted(changed)


def _reset_last_change():
    """Drop the cached newest-data-mtime so the next read re-walks the tree."""
    _LAST_CHANGE_CACHE["stamp"] = 0.0
    _LAST_CHANGE_CACHE["value"] = None


def latest_data_mtime():
    """Newest mtime (epoch seconds) across the data folder, or None if empty.

    Walks records/, todo/, journal/ and notes/ plus the config files, skipping
    ``.bak``/``.tmp`` leftovers. The result is cached for a few seconds so a
    page render does not re-walk the tree on every request. Folder-sync tools
    preserve the sender's mtime, so the newest mtime here also reflects a change
    made on another device.
    """
    now = time.monotonic()
    if now - _LAST_CHANGE_CACHE["stamp"] < _LAST_CHANGE_TTL:
        return _LAST_CHANGE_CACHE["value"]
    newest = None
    for root_dir in (RECORDS_DIR, TODO_DIR, JOURNAL_DIR, NOTES_DIR):
        if not root_dir or not os.path.isdir(root_dir):
            continue
        for root, _dirs, files in os.walk(root_dir):
            for name in files:
                if _is_writer_leftover(name):
                    continue
                try:
                    m = os.stat(os.path.join(root, name)).st_mtime
                except OSError:
                    continue
                if newest is None or m > newest:
                    newest = m
    for rel in _EXT_CONFIG_KEYS:
        path = os.path.join(CONFIG_DIR, os.path.basename(rel))
        try:
            m = os.stat(path).st_mtime
        except OSError:
            continue
        if newest is None or m > newest:
            newest = m
    _LAST_CHANGE_CACHE["stamp"] = now
    _LAST_CHANGE_CACHE["value"] = newest
    return newest


def _pop_cache_keys(keys):
    popped = []
    for key in keys:
        if key in _CACHE:
            _CACHE.pop(key, None)
            popped.append(key)
    return popped


def _pop_cache_prefixes(prefixes):
    popped = []
    for key in list(_CACHE.keys()):
        if key.startswith(prefixes):
            _CACHE.pop(key, None)
            popped.append(key)
    return popped


def _invalidate_from_changes(changed):
    """Drop the cache keys invalidated by a set of changed data files."""
    _reset_last_change()
    popped = []
    if "config/schema.toml" in changed:
        # Field definitions changed, so parsed records, suggestions, and the
        # filter memos (which ask the schema whether a field is derived) are
        # all stale.
        popped += _pop_cache_keys(_CACHE_DEPS["schema"])
        _WHERE_TOKEN_CACHE.clear()
        _IS_EXPRESSION_CACHE.clear()
        _FILTER_DERIVED_CACHE.clear()
    for rel, resource in _EXT_CONFIG_KEYS.items():
        if rel == "config/schema.toml":
            continue
        if rel in changed:
            popped += _pop_cache_keys(_CACHE_DEPS.get(resource, [resource]))
    if any(rel.startswith("records/") for rel in changed) \
            or "config/schema.toml" in changed:
        popped += _pop_cache_keys(["log_files", "demo_has_real"])
        popped += _pop_cache_prefixes(_EXT_RECORD_PREFIXES)
        bump_records_gen()
    elif "config/queries.toml" in changed or "config/config.toml" in changed:
        # Time-cycle resolution (queries) and row date formatting (config) both
        # feed browse results, so drop the record-result cache too.
        popped += _pop_cache_prefixes(("recs:", "row:"))
        bump_records_gen()
    return popped


def check_external_changes(force=False):
    """Detect data files changed outside PTOS and invalidate what they feed.

    Cheap enough to call on every page render: at most one stat sweep per
    _EXT_CHECK_INTERVAL seconds, and a sweep already in flight is skipped
    rather than queued (the lock is non-blocking, so this never stalls a
    request behind another thread's sweep).

    The first call only records a baseline — nothing is known about changes
    that happened before PTOS started.

    Args:
        force: ignore the throttle (tests and forced sweeps).

    Returns:
        dict: {checked, changed, files, invalidated}. ``checked`` is False
        when the throttle or the lock skipped the sweep.
    """
    now = time.monotonic()
    if not force and now - _EXT_WATCH_STATE["last_check"] < _EXT_CHECK_INTERVAL:
        return {"checked": False, "changed": False, "files": [], "invalidated": []}
    if not _EXT_WATCH_LOCK.acquire(blocking=False):
        return {"checked": False, "changed": False, "files": [], "invalidated": []}
    try:
        _EXT_WATCH_STATE["last_check"] = now
        signature = _data_signature()
        previous = _EXT_WATCH_STATE["signature"]
        _EXT_WATCH_STATE["signature"] = signature
        if previous is None:
            return {"checked": True, "changed": False, "files": [], "invalidated": []}
        changed = _diff_signature(previous, signature)
        if not changed:
            return {"checked": True, "changed": False, "files": [], "invalidated": []}
        return {"checked": True, "changed": True, "files": changed,
                "invalidated": _invalidate_from_changes(changed)}
    except Exception as e:
        _log_error(f"External change check failed: {e}")
        return {"checked": True, "changed": False, "files": [], "invalidated": []}
    finally:
        _EXT_WATCH_LOCK.release()


def reset_external_watch():
    """Forget the recorded signature so the next check re-baselines.

    Used by --init and tests. Normal writes call rebaseline_external_watch()
    instead, which captures the post-write state so a change landing after the
    write is still detected.
    """
    _EXT_WATCH_STATE["signature"] = None
    _EXT_WATCH_STATE["last_check"] = 0.0
    _reset_last_change()


def rebaseline_external_watch():
    """Record the current disk state as the external-change baseline.

    Called after PTOS writes its own data. Capturing the signature *now*
    (rather than forgetting it) matters: a foreign change that lands after this
    point differs from the baseline and is caught by the next sweep, whereas
    clearing the baseline would absorb it too. The write path is responsible
    for having already invalidated everything the write could change.
    """
    try:
        _EXT_WATCH_STATE["signature"] = _data_signature()
    except Exception as e:
        _log_error(f"External watch re-baseline failed: {e}")
        _EXT_WATCH_STATE["signature"] = None
    _EXT_WATCH_STATE["last_check"] = 0.0
    _reset_last_change()


def _load(key, path):
    """Load a TOML file once and cache it.
    Cache is invalidated via _invalidate(resource) on writes.
    Exits on parse errors or missing files."""
    if key not in _CACHE:
        try:
            with open(path, "rb") as f:
                _CACHE[key] = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            sys.exit(f"Config error in {path}:\n  {e}\n\nFix the file and try again.")
        except OSError as e:
            sys.exit(f"Cannot read {path}:\n  {e}")
    return _CACHE[key]

def get_config():  return _load("config",  CONFIG_PATH)  if os.path.exists(CONFIG_PATH)  else {}


def generate_secret_key(nbytes=32):
    """Generate a random hex secret for the web session cookie.

    Never written to disk: config.toml syncs between devices and lands in
    every backup, so a persisted key would be shared across installs. PTOS
    keeps no session state, so an ephemeral key costs nothing.
    """
    import secrets
    return secrets.token_hex(nbytes)


def session_secret():
    """Return this process's Flask session secret, or a pinned override.

    Deliberately never reads or writes config.toml: that file is synced
    between devices (folder sync) and included in every backup, so a persisted
    key would end up shared across installs — and two devices starting before
    their first sync would each generate one and then race to conflict on the
    file. Any old [server] secret_key in a config is ignored, not honoured.
    """
    return os.environ.get("PTOS_SECRET_KEY") or generate_secret_key(32)


def get_schema():
    if not os.path.exists(SCHEMA_PATH):
        return {}
    return _load("schema", SCHEMA_PATH)

def get_global_fields(schema=None):
    """Return ordered dict of {name: field_def} from [global_fields] in schema.
    These are optional fields that appear on every record type."""
    if schema is None:
        schema = get_schema()
    return schema.get("global_fields", {})

def get_linkable_fields(schema=None):
    """Return set of field names flagged `linkable = true` in schema.
    Scans [fields.*], [global_fields.*], and per-type [type.*.fields.*]."""
    if schema is None:
        schema = get_schema()
    fields = set()
    for fname, fdef in schema.get("fields", {}).items():
        if isinstance(fdef, dict) and fdef.get("linkable"):
            fields.add(fname)
    for fname, fdef in schema.get("global_fields", {}).items():
        if isinstance(fdef, dict) and fdef.get("linkable"):
            fields.add(fname)
    for tdef in schema.get("type", {}).values():
        if not isinstance(tdef, dict):
            continue
        for fname, fdef in (tdef.get("fields") or {}).items():
            if isinstance(fdef, dict) and fdef.get("linkable"):
                fields.add(fname)
    return fields

def get_queries():
    if not os.path.exists(QUERIES_PATH):
        return {}
    return _load("queries", QUERIES_PATH)

_DEMO_SHOW_MODES = ("auto", "always", "never")

def get_demo_show():
    """Value of [demo] show in config.toml, normalised. 'auto' when unset/invalid.

    auto      - demo records count toward aggregates only when the workspace
                holds no real records (a fresh demo install stays meaningful)
    always    - always count demo records
    never     - never count them
    """
    show = (get_config().get("demo") or {}).get("show", "auto")
    show = str(show).strip().lower()
    return show if show in _DEMO_SHOW_MODES else "auto"

def include_demo_records():
    """Whether demo records should count toward aggregate reads.

    True in 'always'; False in 'never'; in 'auto' (the default) true only
    when nothing outside the demo log group exists, so seeding demo data into
    an empty workspace gives a working demo, while a used workspace keeps its
    metrics, boards, habits and thresholds free of sample rows.
    """
    show = get_demo_show()
    if show == "always":
        return True
    if show == "never":
        return False
    if _CACHE.get("demo_has_real") is None:
        group = demo_log_group()
        has_real = False
        for fname in get_log_files():
            if is_demo_logfile(fname):
                continue
            path = os.path.join(RECORDS_DIR, fname)
            try:
                with open(path, encoding="utf-8") as f:
                    if any(line.strip() and not line.startswith("#")
                           for line in f):
                        has_real = True
                        break
            except OSError:
                continue
        _CACHE["demo_has_real"] = has_real
    return not _CACHE["demo_has_real"]

def get_presets():
    """Return presets from current and legacy TOML table layouts.

    Current [presets.NAME] tables take precedence over legacy [NAME] tables
    when both define the same preset.
    """
    if not os.path.exists(PRESETS_PATH):
        return {}
    data = _load("presets", PRESETS_PATH)
    if not isinstance(data, dict):
        return {}
    legacy = {
        name: value for name, value in data.items()
        if name != "presets" and isinstance(value, dict)
    }
    current = data.get("presets", {})
    if not isinstance(current, dict):
        current = {}
    return {**legacy, **current}

def get_thresholds():
    """Return {name: config_dict} for all [threshold.*] sections in queries.toml."""
    q = get_queries()
    return {k.split(".", 1)[1]: v for k, v in q.items()
            if k.startswith("threshold.") and isinstance(v, dict)}


def get_projects():
    """Return {name: config_dict} for all ["project.*"] sections in queries.toml."""
    q = get_queries()
    return {k.split(".", 1)[1]: v for k, v in q.items()
            if k.startswith("project.") and isinstance(v, dict)}


def _query_refs_type(query, selected):
    """Check if a base query's where clause references any of the selected types."""
    where = query.get("where", "")
    if not where:
        return False
    found = re.findall(r'type\s*=\s*(\w+)', where)
    return bool(set(found) & set(selected))


def export_schema_bundle(selected_types):
    """Build 4 filtered TOML dicts for sharing.

    Always includes config.toml. [global_fields] included if defined.
    [shared] included only if referenced by selected types via use = "shared.X".
    [fields] filtered to only those used by selected types.
    Queries, metrics, dashboards, and presets filtered to selected_types.

    Returns dict with keys: schema, queries, presets, config.
    """
    schema = get_schema()
    queries = get_queries()
    presets_raw = get_presets()
    config = get_config()

    selected = set(selected_types)

    # ── schema.toml ──
    out_schema = {}

    # [types] — always include, filtered
    all_types = schema.get("types", {}).get("allowed", [])
    out_schema["types"] = {"allowed": sorted(selected & set(all_types))}

    # [global_fields] — always include
    gf = schema.get("global_fields")
    if gf:
        out_schema["global_fields"] = gf

    # [shared] — only shared defs referenced by selected types
    shared = schema.get("shared", {})
    used_shared = set()
    for t in selected:
        tdef = schema.get("type", {}).get(t, {})
        for fdef in tdef.get("fields", {}).values():
            if isinstance(fdef, dict):
                ref = fdef.get("use", "")
                if ref.startswith("shared."):
                    used_shared.add(ref.split(".", 1)[1])
    if shared and used_shared:
        out_schema["shared"] = {k: v for k, v in shared.items() if k in used_shared}

    # [fields] — only fields used by selected types
    out_fields = {}
    for t in selected:
        tdef = schema.get("type", {}).get(t, {})
        for fname in tdef.get("fields", {}):
            if fname in schema.get("fields", {}):
                out_fields[fname] = schema["fields"][fname]
    if out_fields:
        out_schema["fields"] = out_fields

    # [type.X] — only selected types
    out_types = {}
    for t in selected:
        tdef = schema.get("type", {}).get(t)
        if tdef:
            out_types[t] = tdef
    if out_types:
        out_schema["type"] = out_types

    # ── queries.toml ──
    out_queries = {}

    # Step 1: find which base queries reference selected types
    included_queries = set()
    for key, val in queries.items():
        if isinstance(val, dict) and "where" in val:
            if _query_refs_type(val, selected):
                included_queries.add(key)

    # Step 2: include base queries
    for key in included_queries:
        out_queries[key] = queries[key]

    # Step 3: include metrics that reference included queries
    metrics = queries.get("metrics", {})
    included_metrics = set()
    for mname, mdef in metrics.items():
        refs = set()
        if isinstance(mdef, dict):
            if "derived" in mdef:
                # extract query names from expression
                refs = set(re.findall(r'[a-z_]+', mdef["derived"])) & included_queries
            elif "ratio" in mdef:
                refs = set(mdef["ratio"]) & included_queries
            elif "avg" in mdef:
                refs = {mdef["avg"]} & included_queries
            elif "sum" in mdef:
                refs = {mdef["sum"]} & included_queries
            elif "max" in mdef:
                refs = {mdef["max"]} & included_queries
            elif "min" in mdef:
                refs = {mdef["min"]} & included_queries
        if refs:
            included_metrics.add(mname)
    if included_metrics:
        out_queries["metrics"] = {m: metrics[m] for m in sorted(included_metrics)}

    # Step 4: include dashboards referencing included queries/metrics
    dashboards = queries.get("dashboards", {})
    included_names = included_queries | included_metrics
    included_dashboards = {}
    for dname, ddef in dashboards.items():
        if not isinstance(ddef, dict):
            continue
        refs = [m for m in ddef.get("metrics", []) if m in included_names]
        entry = {}
        if refs:
            entry["metrics"] = refs
        ulabel = (ddef.get("ungrouped_label") or "").strip()
        if ulabel:
            entry["ungrouped_label"] = ulabel
        groups = ddef.get("groups")
        if isinstance(groups, dict):
            clean_groups = {}
            for gname, gitems in groups.items():
                if isinstance(gitems, str):
                    gitems = [gitems]
                kept = [m for m in gitems if m in included_names]
                if kept:
                    clean_groups[gname] = kept
            if clean_groups:
                entry["groups"] = clean_groups
        if entry:
            included_dashboards[dname] = entry
    if included_dashboards:
        out_queries["dashboards"] = included_dashboards

    # Step 5: include aliases pointing to included queries
    aliases = queries.get("aliases", {})
    included_aliases = {}
    for aname, aval in aliases.items():
        if isinstance(aval, dict) and aval.get("alias") in included_names:
            included_aliases[aname] = aval
        elif isinstance(aval, str) and aval in included_names:
            included_aliases[aname] = {"alias": aval}
    if included_aliases:
        out_queries["aliases"] = included_aliases

    # Step 6: always include due config
    due = queries.get("due")
    if due:
        out_queries["due"] = due

    # ── presets.toml ──
    out_presets = {}
    for name, pdef in presets_raw.items():
        if isinstance(pdef, dict) and pdef.get("type") in selected:
            out_presets[name] = pdef
    out_presets_wrap = {"presets": out_presets} if out_presets else {}

    return {
        "schema": out_schema,
        "queries": out_queries,
        "presets": out_presets_wrap,
        "config": config,
    }


def build_schema_bundle_zip(selected_types):
    """Return (bytes, filename) for a manifested schema share ZIP."""
    import io
    import tomli_w

    bundle = export_schema_bundle(selected_types)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in ("schema", "queries", "presets", "config"):
            data = bundle[name]
            if not data:
                continue
            stream = io.BytesIO()
            tomli_w.dump(data, stream)
            zf.writestr(f"config/{name}.toml", stream.getvalue())
        _write_backup_manifest(zf, "schema-bundle")

    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    return buf.getvalue(), f"ptos-schema-share-{ts}.zip"


def _read_schema_bundle_zip(zip_path):
    """Validate a schema-share bundle ZIP and return {name: TOML dict}.

    Accepts manifested bundles (schema-bundle or config).
    """
    if not os.path.exists(zip_path):
        raise FileNotFoundError(f"Bundle file not found: {zip_path}")
    try:
        zf = zipfile.ZipFile(zip_path, "r")
    except (OSError, zipfile.BadZipFile) as e:
        raise PTOSError("Invalid bundle ZIP") from e
    allowed = {
        "config/schema.toml": "schema",
        "config/queries.toml": "queries",
        "config/presets.toml": "presets",
        "config/config.toml": "config",
    }
    with zf:
        infos = zf.infolist()
        if len(infos) > BACKUP_MAX_ENTRIES:
            raise PTOSError("Bundle contains too many entries")
        total_size = sum(info.file_size for info in infos)
        if total_size > BACKUP_MAX_UNCOMPRESSED:
            raise PTOSError("Bundle exceeds the uncompressed size limit")
        for info in infos:
            if info.flag_bits & 1:
                raise PTOSError("Encrypted bundle entries are not supported")
            if info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                raise PTOSError("Unsupported bundle compression method")
            if info.compress_size == 0 and info.file_size:
                raise PTOSError("Bundle contains an invalid compression ratio")
            if info.compress_size and info.file_size / info.compress_size > BACKUP_MAX_RATIO:
                raise PTOSError("Bundle contains an excessive compression ratio")
            mode = (info.external_attr >> 16) & 0xFFFF
            kind = mode & 0o170000
            if kind and kind not in {0o100000, 0o040000}:
                raise PTOSError(f"Unsupported bundle entry type: {info.filename!r}")
        try:
            bad_file = zf.testzip()
        except Exception as e:
            raise PTOSError("Bundle ZIP integrity check failed") from e
        if bad_file:
            raise PTOSError(f"Bundle ZIP integrity check failed: {bad_file}")

        manifest = None
        names = []
        for info in infos:
            name = info.filename
            if not name or "\\" in name or name.startswith("/") or ":" in name:
                raise PTOSError(f"Invalid bundle path: {name!r}")
            is_dir = info.is_dir()
            path = name[:-1] if is_dir else name
            parts = path.split("/")
            if any(part in {"", ".", ".."} for part in parts):
                raise PTOSError(f"Invalid bundle path: {name!r}")
            if (kind := ((info.external_attr >> 16) & 0o170000)) and (kind == 0o040000) != is_dir:
                raise PTOSError(f"Bundle entry type does not match its path: {name!r}")
            if name == BACKUP_MANIFEST:
                if is_dir:
                    raise PTOSError("Bundle manifest is missing")
                if info.file_size > 1024 * 1024:
                    raise PTOSError("Bundle manifest exceeds the size limit")
                try:
                    manifest = json.loads(zf.read(name).decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as e:
                    raise PTOSError("Bundle manifest is invalid JSON") from e
                if not isinstance(manifest, dict):
                    raise PTOSError("Bundle manifest must be a JSON object")
                if manifest.get("format") != BACKUP_FORMAT:
                    raise PTOSError("Unsupported bundle format")
                if (type(manifest.get("format_version")) is not int
                        or manifest["format_version"] != BACKUP_FORMAT_VERSION):
                    raise PTOSError("Unsupported bundle format version")
                if manifest.get("backup_type") not in {"schema-bundle", "config"}:
                    raise PTOSError("Not a schema bundle")
                continue
            if is_dir:
                if path != "config":
                    raise PTOSError(f"Unsupported bundle path: {name!r}")
                continue
            if name not in allowed:
                raise PTOSError(f"Unsupported bundle file: {name!r}")
            names.append(name)

        if manifest is None:
            raise PTOSError("Bundle manifest is missing")
        actual = sorted(names)
        if manifest.get("included_paths") not in (None, actual):
            raise PTOSError("Bundle manifest paths do not match the archive")
        file_count = sum(1 for info in infos
                         if info.filename != BACKUP_MANIFEST and not info.is_dir())
        if manifest.get("file_count") is not None and manifest["file_count"] != file_count:
            raise PTOSError("Bundle manifest file count does not match the archive")

        out = {}
        for name, key in allowed.items():
            try:
                raw = zf.read(name)
            except KeyError:
                continue
            try:
                data = tomllib.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
                raise PTOSError(f"Invalid TOML in bundle: {name}") from e
            if not isinstance(data, dict):
                raise PTOSError(f"Invalid TOML in bundle: {name}")
            out[key] = data
        if not out:
            raise PTOSError("Bundle contains no config files")
        return out


def get_schema_bundle_preview(zip_path):
    """Return a summary of what importing a schema bundle would merge."""
    bundle = _read_schema_bundle_zip(zip_path)
    files = sorted(name for name in (
        "config/schema.toml", "config/queries.toml",
        "config/presets.toml", "config/config.toml") if name.rsplit("/", 1)[-1][:-5] in bundle)
    size = os.path.getsize(zip_path)
    schema = bundle.get("schema", {})
    queries = bundle.get("queries", {})
    presets = bundle.get("presets", {})
    config = bundle.get("config", {})
    types = schema.get("types", {}).get("allowed", [])
    if not isinstance(types, list):
        types = []
    query_keys = [k for k in queries if k not in {"metrics", "dashboards", "aliases", "due"}]
    metrics = queries.get("metrics", {})
    dashboards = queries.get("dashboards", {})
    return {
        "filename": os.path.basename(zip_path),
        "type": "bundle",
        "files": files,
        "file_count": len(files),
        "types": sorted(str(t) for t in types),
        "query_count": len(query_keys),
        "metric_count": len(metrics) if isinstance(metrics, dict) else 0,
        "dashboard_count": len(dashboards) if isinstance(dashboards, dict) else 0,
        "preset_count": len(presets.get("presets", presets)) if isinstance(presets, dict) else 0,
        "config_sections": sorted(config.keys()),
        "total_size": size,
        "total_size_formatted": _format_size(size),
    }


def _deep_merge_dict(base, incoming):
    """Merge incoming into base (dicts merged recursively; other values replaced)."""
    for k, v in incoming.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge_dict(base[k], v)
        else:
            base[k] = copy.deepcopy(v)
    return base


def apply_schema_bundle(zip_path):
    """Merge a share-schema bundle into the current config (non-destructive).

    Creates a config backup first, then unions schema types.allowed and
    deep-merges each bundled TOML file into the existing one. Existing keys
    not present in the bundle are preserved. Local [auth] and [server] config
    sections are kept untouched so a shared bundle cannot change credentials
    or the server bind address.
    """
    bundle = _read_schema_bundle_zip(zip_path)
    merged = {}
    paths = {
        "schema": SCHEMA_PATH,
        "queries": QUERIES_PATH,
        "presets": PRESETS_PATH,
        "config": CONFIG_PATH,
    }

    if "schema" in bundle:
        existing = get_schema() if os.path.exists(SCHEMA_PATH) else {}
        incoming = bundle["schema"] or {}
        result = copy.deepcopy(existing) if isinstance(existing, dict) else {}
        in_types = incoming.get("types", {})
        if isinstance(in_types, dict):
            ex_types = result.get("types", {})
            if not isinstance(ex_types, dict):
                ex_types = {}
            ex_allowed = ex_types.get("allowed", [])
            in_allowed = in_types.get("allowed", [])
            ex_allowed = [str(x) for x in ex_allowed] if isinstance(ex_allowed, list) else []
            in_allowed = [str(x) for x in in_allowed] if isinstance(in_allowed, list) else []
            ex_types["allowed"] = sorted(set(ex_allowed) | set(in_allowed))
            result["types"] = ex_types
        for key, val in incoming.items():
            if key == "types" and isinstance(val, dict):
                other = {k: v for k, v in val.items() if k != "allowed"}
                if other:
                    _deep_merge_dict(result.setdefault("types", {}), other)
            elif isinstance(val, dict) and isinstance(result.get(key), dict):
                _deep_merge_dict(result[key], val)
            else:
                result[key] = copy.deepcopy(val)
        issues = validate_schema_structure(result)
        if issues:
            raise PTOSError("Bundle schema is invalid: " + "; ".join(issues[:5]))
        merged["schema"] = result

    for key in ("queries", "presets", "config"):
        if key not in bundle:
            continue
        path = paths[key]
        existing = (get_queries() if key == "queries" else
                    get_presets() if key == "presets" else
                    get_config()) if os.path.exists(path) else {}
        result = copy.deepcopy(existing) if isinstance(existing, dict) else {}
        incoming = dict(bundle[key] or {})
        if key == "presets" and isinstance(incoming.get("presets"), dict):
            incoming = dict(incoming["presets"])
        if key == "config":
            incoming.pop("auth", None)
            incoming.pop("server", None)
        _deep_merge_dict(result, incoming)
        merged[key] = result

    if not merged:
        raise PTOSError("Bundle contains no config files")
    recovery_path = backup_config()
    with file_lock(CONFIG_DIR):
        for key, data in merged.items():
            import tomli_w
            with AtomicWrite(paths[key], key) as w:
                tomli_w.dump(data, w.stream)
    _invalidate_all()
    return {
        "ok": True,
        "applied": sorted(merged.keys()),
        "count": len(merged),
        "recovery": os.path.basename(recovery_path),
    }


# --------------------------------------------------
# Display helpers  (currency from config)
# --------------------------------------------------

def currency():
    return get_config().get("display", {}).get("currency", "")

def _indian_commas(n):
    """Format integer with Indian grouping: last 3 digits, then groups of 2."""
    s = str(abs(int(n)))
    if len(s) <= 3:
        result = s
    else:
        result = s[-3:]
        s = s[:-3]
        while s:
            result = s[-2:] + "," + result
            s = s[:-2]
    return ("-" if n < 0 else "") + result

def fmt(n):
    """Format a number with the configured currency symbol."""
    c = currency()
    if c == "₹":
        return c + _indian_commas(n)
    return f"{c}{n}"

def fmt_avg(n):
    c = currency()
    if c == "₹":
        return c + _indian_commas(round(n))
    return f"{c}{n:.0f}"


def date_format():
    """Get configured date format for display (cached; cleared with config)."""
    if "date_fmt" not in _CACHE:
        _CACHE["date_fmt"] = get_config().get("display", {}).get("date_format", "indian")
    return _CACHE["date_fmt"]


def fmt_date(date_obj):
    """Format date object according to configured format.
    
    Supports presets: indian (dd/mm/yyyy), us (mm/dd/yyyy), 
    eu (dd.mm.yyyy), readable (15 Apr 2026), iso (yyyy-mm-dd),
    or custom strftime pattern.
    """
    import datetime as dt
    fmt = date_format()
    
    if fmt == "indian":
        return date_obj.strftime("%d/%m/%Y")
    elif fmt == "us":
        return date_obj.strftime("%m/%d/%Y")
    elif fmt == "eu":
        return date_obj.strftime("%d.%m.%Y")
    elif fmt == "readable":
        return date_obj.strftime("%d %b %Y")
    elif fmt == "iso":
        if isinstance(date_obj, dt.date):
            return date_obj.isoformat()
        else:
            return date_obj.strftime("%Y-%m-%d")
    else:
        # Custom strftime format
        try:
            return date_obj.strftime(fmt)
        except (ValueError, AttributeError):
            # Fallback to ISO format on error
            if isinstance(date_obj, dt.date):
                return date_obj.isoformat()
            else:
                return date_obj.strftime("%Y-%m-%d")


def fmt_datetime(dt_obj):
    """Format datetime object: date part uses configured format, time stays HH:MM."""
    return f"{fmt_date(dt_obj)} {dt_obj.strftime('%H:%M')}"

def _disp(s):
    """Convert underscore-separated value to space-separated for display only.
    Applied at render time; never touches stored values or filter expressions."""
    return str(s).replace("_", " ") if s is not None else ""

# --------------------------------------------------
# Schema helpers
# --------------------------------------------------

def numeric_fields():
    """Return list of field names declared as type=int in schema."""
    if "numeric_fields" not in _CACHE:
        _CACHE["numeric_fields"] = [
            f for f, meta in get_schema().get("fields", {}).items()
            if isinstance(meta, dict) and meta.get("type") == "int"
        ]
    return _CACHE["numeric_fields"]

def datetime_fields():
    """Return list of field names declared as type=datetime in schema."""
    if "datetime_fields" not in _CACHE:
        _CACHE["datetime_fields"] = [
            f for f, meta in get_schema().get("fields", {}).items()
            if isinstance(meta, dict) and meta.get("type") == "datetime"
        ]
    return _CACHE["datetime_fields"]

def non_dimension_fields():
    """Return set of fields marked dimension=false in schema (for show_fields filtering)."""
    return {
        f for f, meta in get_schema().get("fields", {}).items()
        if isinstance(meta, dict) and not meta.get("dimension", True)
    }

def numeric_value(kv):
    """Return the first numeric field value found in kv, or None.
    Used as a fallback when no --sum-field is specified."""
    for f in numeric_fields():
        if f in kv:
            v = kv[f]
            if isinstance(v, list):
                v = v[0]
            if str(v).isdigit():
                return int(v)
    return None

def numeric_value_for(kv, field):
    """Return the integer value of a specific named field from kv, or None."""
    if field not in kv:
        return None
    v = kv[field]
    if isinstance(v, list):
        v = v[0]
    try:
        return int(v)
    except (ValueError, TypeError):
        return None


def derived_fields():
    """Return dict of {field_name: {"expr": str, "rtype": str|None}}.
    Reads global [fields.X], type-scoped [type.X.fields.Y], and
    [type.X.derived_fields] (Schema Builder convention).

    Global:  [fields.net]         derived = "amount - advance"
    Scoped:  [type.prescription.fields.net]  derived = "amount - advance"
    Builder: [type.X.derived_fields.Z]       expr = "..."

    Type-scoped fields are only computed for records of that type.
    """
    if "derived_fields" not in _CACHE:
        schema  = get_schema()
        result  = {}
        # global fields
        for f, meta in schema.get("fields", {}).items():
            if isinstance(meta, dict) and "derived" in meta:
                result[f] = {"expr": meta["derived"], "rtype": None}
        # type-scoped fields
        for rtype, type_schema in schema.get("type", {}).items():
            for f, meta in type_schema.get("fields", {}).items():
                if isinstance(meta, dict) and "derived" in meta:
                    key = f"{rtype}.{f}"
                    result[key] = {"expr": meta["derived"], "rtype": rtype}
            for f, meta in type_schema.get("derived_fields", {}).items():
                if isinstance(meta, dict) and "expr" in meta:
                    key = f"{rtype}.{f}"
                    if key not in result:
                        result[key] = {"expr": meta["expr"], "rtype": rtype}
        _CACHE["derived_fields"] = result
    return _CACHE["derived_fields"]


def compute_derived(kv, record_date=None):
    """Compute all derived field values for a record kv dict.
    Returns {field_name: value}. None on any error (silent).
    Type-scoped derived fields are only computed for matching record type.
    """
    import re as _re
    import datetime as _dt

    _today  = _dt.date.today()
    rtype   = kv.get("type", "")
    results = {}

    for fname, defn in derived_fields().items():
        expr       = defn["expr"]
        field_rtype = defn["rtype"]

        # skip type-scoped fields that don't match this record's type
        if field_rtype is not None and field_rtype != rtype:
            continue

        # output key — strip "rtype." prefix if present
        out_key = fname.split(".", 1)[1] if "." in fname else fname

        try:
            uses_date  = bool(_re.search(r'\bdate\b', expr))
            uses_today = 'today' in expr

            if uses_date or uses_today:
                if record_date is None:
                    results[out_key] = None
                    continue

                clean_expr = _re.sub(r'(\d+)d\b', r'\1', expr)

                # auto-convert (today - date) to .days for integer comparison
                # handles both "(today - date)" and "today - date" (with word boundaries)
                clean_expr = _re.sub(
                    r'(\(\s*today\s*-\s*date\s*\)|(?<!\()\btoday\s*-\s*date\b(?!\s*\)))(?:\.days)?',
                    '(today - date).days',
                    clean_expr
                )

                namespace = {
                    "today":     _today,
                    "date":      record_date,
                    "timedelta": _dt.timedelta,
                }
                for token in _re.findall(r'\b[a-z][a-z0-9_]*\b', clean_expr):
                    if token in ("today", "date", "timedelta", "days"):
                        continue
                    val = kv.get(token)
                    if val is not None:
                        if isinstance(val, list): val = val[0]
                        try:
                            num = float(val)
                            namespace[token] = num
                            clean_expr = _re.sub(rf'\b{token}\b', str(num), clean_expr)
                        except (ValueError, TypeError): pass

                _date_eval_re = _re.compile(
                    r'^(?:[\d\s.+\-*/()><=!e]|today|date|timedelta|\.days)+$',
                    _re.IGNORECASE,
                )
                if not _date_eval_re.match(clean_expr):
                    results[out_key] = None
                    continue

                raw = eval(clean_expr, {"__builtins__": {}}, namespace)  # noqa: S307

                if isinstance(raw, _dt.timedelta):
                    results[out_key] = raw.days
                elif isinstance(raw, bool):
                    results[out_key] = "true" if raw else "false"
                elif isinstance(raw, (int, float)):
                    results[out_key] = int(raw) if raw == int(raw) else raw
                else:
                    results[out_key] = str(raw)

            else:
                eval_expr = expr
                tokens = _re.findall(r'[a-z][a-z0-9_]*', expr)
                failed = False
                for token in tokens:
                    val = kv.get(token)
                    if val is None:
                        failed = True; break
                    if isinstance(val, list): val = val[0]
                    try:
                        num = float(val)
                    except (ValueError, TypeError):
                        failed = True; break
                    eval_expr = _re.sub(rf'\b{token}\b', str(num), eval_expr)
                if failed:
                    results[out_key] = None
                    continue
                if not _re.match(r'^[\d\s\.\+\-\*\/\(\)e]+$', eval_expr):
                    results[out_key] = None
                    continue
                raw = float(eval(eval_expr, {"__builtins__": {}}, {}))  # noqa: S307
                results[out_key] = int(raw) if raw == int(raw) else raw

        except Exception:
            results[out_key] = None

    return results

def detect_value_field(results):
    """Return the name of the first numeric field found across results."""
    for line in results:
        _, kv, _ = parse_line(line)
        for f in numeric_fields():
            if f in kv:
                return f
    return None

# --------------------------------------------------
# Time engine
# --------------------------------------------------

def today():
    return dt.date.today()

def parse_date(s):
    """Parse an ISO date string into a date object.
    Accepts YYYY-MM-DD format. Raises ValueError on invalid input."""
    return dt.date.fromisoformat(s)


def parse_from_to(s, as_end=False):
    """Parse a --from/--to argument into a date object.
    Accepts YYYY-MM-DD, YYYY-MM, or YYYY.
    When as_end=True: YYYY → Dec 31, YYYY-MM → last day of month.
    When as_end=False: YYYY → Jan 1, YYYY-MM → 1st of month."""
    if s is None:
        return None
    if re.fullmatch(r"\d{4}", s):
        year = int(s)
        return dt.date(year, 12, 31) if as_end else dt.date(year, 1, 1)
    if re.fullmatch(r"\d{4}-\d{2}", s):
        year, month = map(int, s.split("-"))
        if as_end:
            return dt.date(year + 1, 1, 1) - dt.timedelta(days=1) if month == 12 \
                   else dt.date(year, month + 1, 1) - dt.timedelta(days=1)
        return dt.date(year, month, 1)
    return dt.date.fromisoformat(s)


def month_range(year, month):
    """Return (start_date, end_date) inclusive bounds for a given month.
    Handles December correctly by wrapping to the next year."""
    start = dt.date(year, month, 1)
    end   = dt.date(year + 1, 1, 1) - dt.timedelta(days=1) if month == 12 \
            else dt.date(year, month + 1, 1) - dt.timedelta(days=1)
    return start, end

def quarter_range(year, quarter):
    """Return (start_date, end_date) inclusive bounds for a quarter.
    Quarter is 0-indexed (0 = Jan-Mar, 1 = Apr-Jun, 2 = Jul-Sep, 3 = Oct-Dec)."""
    start_month = quarter * 3 + 1
    start = dt.date(year, start_month, 1)
    end   = dt.date(year + 1, 1, 1) - dt.timedelta(days=1) if start_month + 3 > 12 \
            else dt.date(year, start_month + 3, 1) - dt.timedelta(days=1)
    return start, end

def resolve_cycle(start_day, offset=0):
    """Return (start_date, end_date) for a custom billing cycle.
    A cycle runs from start_day of one month to start_day-1 of the next month.
    offset=0 = current cycle, offset=1 = previous cycle, etc."""
    now = today()
    if now.day >= start_day:
        start = dt.date(now.year, now.month, start_day)
    else:
        prev  = now.replace(day=1) - dt.timedelta(days=1)
        start = dt.date(prev.year, prev.month, start_day)
    for _ in range(offset):
        prev  = start.replace(day=1) - dt.timedelta(days=1)
        start = dt.date(prev.year, prev.month, start_day)
    next_month = (start.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    end = next_month + dt.timedelta(days=start_day - 1) - dt.timedelta(days=1)
    return start, end

def _prior_periods(time_keyword, n, cycles):
    """Return list of (label, start, end) for the N most recent periods
    ending with the one resolved by time_keyword, oldest first.
    Supports: custom cycles, this-month, last-month,
              this-week, this-quarter, YYYY-MM."""
    time_keyword = _TIME_ALIASES.get(time_keyword, time_keyword)
    periods = []

    for name, start_day in cycles.items():
        if re.fullmatch(rf"{name}(?:-\d+)?", time_keyword):
            for i in range(n - 1, -1, -1):
                s, e = resolve_cycle(start_day, i)
                label = name if i == 0 else f"{name}-{i}"
                periods.append((label, s, e))
            return periods

    if re.fullmatch(r"\d{4}-\d{2}", time_keyword):
        year, month = map(int, time_keyword.split("-"))
        for i in range(n - 1, -1, -1):
            m = month - i
            y = year
            while m < 1:
                m += 12
                y -= 1
            s, e = month_range(y, m)
            periods.append((f"{y}-{m:02d}", s, e))
        return periods

    now = today()

    if time_keyword in ("this-month", "last-month"):
        ref = now.replace(day=1)
        if time_keyword == "last-month":
            ref = (ref - dt.timedelta(days=1)).replace(day=1)
        for i in range(n - 1, -1, -1):
            d = ref.replace(day=1)
            for _ in range(i):
                d = (d - dt.timedelta(days=1)).replace(day=1)
            s, e = month_range(d.year, d.month)
            periods.append((d.strftime("%Y-%m"), s, e))
        return periods

    if time_keyword in ("this-week", "last-week"):
        ref_end = now - dt.timedelta(days=now.weekday() + 1)
        if time_keyword == "this-week":
            ref_end = now - dt.timedelta(days=now.weekday() - 6)
        for i in range(n - 1, -1, -1):
            end   = ref_end - dt.timedelta(weeks=i)
            start = end - dt.timedelta(days=6)
            periods.append((start.strftime("%b %d"), start, end))
        return periods

    if time_keyword in ("this-quarter", "last-quarter"):
        q   = (now.month - 1) // 3
        yr  = now.year
        if time_keyword == "last-quarter":
            q -= 1
            if q < 0:
                q, yr = 3, yr - 1
        for i in range(n - 1, -1, -1):
            qi = q - i
            yi = yr
            while qi < 0:
                qi += 4
                yi -= 1
            s, e = quarter_range(yi, qi)
            periods.append((f"Q{qi+1} {yi}", s, e))
        return periods

    return []

def resolve_date(value):
    """
    Resolve a --date argument to an ISO date string.
    Accepts: YYYY-MM-DD, today, yesterday.
    """
    if value is None:
        return today().isoformat()
    if value == "today":
        return today().isoformat()
    if value == "yesterday":
        return (today() - dt.timedelta(days=1)).isoformat()
    try:
        parse_date(value)
        return value
    except ValueError:
        sys.exit(f"Invalid date '{value}'. Use YYYY-MM-DD, today, or yesterday.")

class TimeCode:
    """Named constants for the short time-range codes used throughout PTOS.
    These mirror the keys of _TIME_ALIASES. Use these instead of bare strings
    so that misspellings become AttributeError rather than silent wrong results."""
    TODAY        = "td"
    YESTERDAY    = "yd"
    THIS_WEEK    = "tw"
    LAST_WEEK    = "lw"
    THIS_MONTH   = "tm"
    LAST_MONTH   = "lm"
    THIS_QUARTER = "tq"
    LAST_QUARTER = "lq"
    THIS_YEAR    = "ty"
    LAST_YEAR    = "ly"
    ALL          = "all"

_TIME_ALIASES = {
    "td":  "today",
    "yd":  "yesterday",
    "tw":  "this-week",
    "lw":  "last-week",
    "tm":  "this-month",
    "lm":  "last-month",
    "tq":  "this-quarter",
    "lq":  "last-quarter",
    "ty":  "this-year",
    "ly":  "last-year",
}

def resolve_time(keyword, cycles):
    """Resolve a time keyword into (start_date, end_date) inclusive bounds.

    Accepted keywords:
      td/today, yd/yesterday, tw/this-week, lw/last-week,
      tm/this-month, lm/last-month, tq/this-quarter, lq/last-quarter,
      ty/this-year, ly/last-year, all,
      YYYY-MM-DD (single day), YYYY-MM (literal month), YYYY (literal year),
      <cycle_name> or <cycle_name>-N (custom cycles from config)."""
    keyword = _TIME_ALIASES.get(keyword, keyword)
    now = today()

    # custom cycles  e.g. "clinic", "clinic-1"
    for name, start_day in cycles.items():
        m = re.fullmatch(rf"{name}(?:-(\d+))?", keyword)
        if m:
            offset = int(m.group(1)) if m.group(1) else 0
            return resolve_cycle(start_day, offset)

    # YYYY
    if re.fullmatch(r"\d{4}", keyword):
        year = int(keyword)
        return dt.date(year, 1, 1), dt.date(year, 12, 31)

    # YYYY-MM
    if re.fullmatch(r"\d{4}-\d{2}", keyword):
        year, month = map(int, keyword.split("-"))
        return month_range(year, month)

    # YYYY-MM-DD
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", keyword):
        d = dt.date.fromisoformat(keyword)
        return d, d

    if keyword == "today":     return now, now
    if keyword == "yesterday": y = now - dt.timedelta(days=1); return y, y
    if keyword == "this-week":
        start = now - dt.timedelta(days=now.weekday())
        return start, start + dt.timedelta(days=6)
    if keyword == "last-week":
        end = now - dt.timedelta(days=now.weekday() + 1)
        return end - dt.timedelta(days=6), end
    if keyword == "this-month":  return month_range(now.year, now.month)
    if keyword == "last-month":
        prev = now.replace(day=1) - dt.timedelta(days=1)
        return month_range(prev.year, prev.month)
    if keyword == "this-quarter":
        return quarter_range(now.year, (now.month - 1) // 3)
    if keyword == "last-quarter":
        q    = (now.month - 1) // 3 - 1
        year = now.year
        if q < 0: q, year = 3, year - 1
        return quarter_range(year, q)
    if keyword == "this-year": return dt.date(now.year, 1, 1), dt.date(now.year, 12, 31)
    if keyword == "last-year": return dt.date(now.year - 1, 1, 1), dt.date(now.year - 1, 12, 31)
    if keyword == "all":       return dt.date.min, dt.date.max

    return month_range(now.year, now.month)

# --------------------------------------------------
# Record parsing
# --------------------------------------------------

def _read_quoted(s, j):
    """Read a double-quoted value starting at ``s[j] == '"'``.

    Returns ``(value, next_index)``. Only ``\\"`` and ``\\\\`` are recognised
    escapes (v2). Raises ValueError on an invalid escape or an unterminated
    quote.
    """
    j += 1
    out = []
    n = len(s)
    while j < n:
        c = s[j]
        if c == "\\":
            if j + 1 < n and s[j + 1] in ('"', "\\"):
                out.append(s[j + 1])
                j += 2
                continue
            raise ValueError("invalid escape in quoted value")
        if c == '"':
            return "".join(out), j + 1
        out.append(c)
        j += 1
    raise ValueError("unterminated quoted value")


def _tokenize_v2_fields(s):
    """Tokenize the field part of a v2 line into ``(key, value)`` pairs.

    Fields are whitespace-separated. A value is either a bare token (no
    whitespace, ``"`` or ``\\``) or a double-quoted string. Raises ValueError
    on any v2 violation (missing ``=``, empty key/value, bad quote).
    """
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        while i < n and s[i].isspace():
            i += 1
        if i >= n:
            break
        j = i
        while j < n and s[j] not in "= \t":
            j += 1
        if j >= n or s[j] != "=":
            raise ValueError("field without '='")
        key = s[i:j]
        if not key:
            raise ValueError("empty key")
        j += 1
        if j < n and s[j] == '"':
            val, j = _read_quoted(s, j)
            if j < n and not s[j].isspace():
                raise ValueError("trailing characters after quoted value")
        else:
            k = j
            while k < n and not s[k].isspace():
                k += 1
            val = s[j:k]
            j = k
            if any(c in val for c in ('"', "\\")):
                raise ValueError("bare value contains a quote or backslash")
        if val == "":
            raise ValueError("empty value")
        tokens.append((key, val))
        i = j
    return tokens


def _parse_v2(line):
    """Strict v2 parse. Raises ValueError on any deviation."""
    s = line.strip()
    if not s:
        raise ValueError("empty line")
    i = 0
    n = len(s)
    while i < n and not s[i].isspace():
        i += 1
    date = s[:i]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError("date must be a leading YYYY-MM-DD")
    fields = _tokenize_v2_fields(s[i:])
    if not fields:
        raise ValueError("no fields")
    if fields[0][0] != "type":
        raise ValueError("type must be the first field after the date")
    kv = {}
    note = None
    for key, val in fields:
        if key == "note":
            note = val
            continue
        if key not in kv:
            kv[key] = val
        elif isinstance(kv[key], list):
            kv[key].append(val)
        else:
            kv[key] = [kv[key], val]
    return parse_date(date), kv, (note or "")


_FAST_DATE = re.compile(r'\d{4}-\d{2}-\d{2}(?=[ \t]|\Z)')
_FAST_DATE_FULL = re.compile(r'\d{4}-\d{2}-\d{2}\Z')
_FAST_FIELD = re.compile(
    r'[ \t]+([^= \t]+)=(?:"((?:[^"\\]|\\["\\])*)"|([^\s"\\]+))(?=[ \t]|\Z)')
_FAST_NOEQ = re.compile(r'[ \t]+[^\s=]+(?=[ \t]|\Z)')
_FAST_UNESC = re.compile(r'\\(["\\])')
_FAST_ODD_WS = re.compile(r'[^\S \t]')


def _parse_v2_fast(line):
    """Fast path for `_parse_v2`. Same result, returns None when certainly v1.

    Handles the two common shapes directly (plain single-token lines and
    quoted lines) and delegates anything unusual to the strict `_parse_v2`,
    which stays the single source of truth. Returning None means the line is
    certainly not v2, so the caller falls back to the v1 parser.
    """
    s = line.strip()
    if '"' not in s and "\\" not in s and not _FAST_ODD_WS.search(s):
        if " | " in s:
            return None
        parts = s.split()
        if not parts or len(parts[0]) != 10 or not _FAST_DATE_FULL.match(parts[0]):
            return _parse_v2(line)
        if len(parts) < 2:
            return _parse_v2(line)
        kv, note = {}, None
        for i in range(1, len(parts)):
            k, eq, v = parts[i].partition("=")
            if not eq or not k or not v:
                return None
            if i == 1 and k != "type":
                return None
            if k == "note":
                note = v
            elif k not in kv:
                kv[k] = v
            elif isinstance(kv[k], list):
                kv[k].append(v)
            else:
                kv[k] = [kv[k], v]
        return parse_date(parts[0]), kv, (note or "")
    m = _FAST_DATE.match(s)
    if not m:
        return _parse_v2(line)
    pos, n = m.end(), len(s)
    kv, note, first = {}, None, True
    while pos < n:
        fm = _FAST_FIELD.match(s, pos)
        if fm is None:
            if _FAST_NOEQ.match(s, pos):
                return None
            return _parse_v2(line)
        key = fm.group(1)
        q = fm.group(2)
        val = fm.group(3) if q is None else (_FAST_UNESC.sub(r"\1", q) if "\\" in q else q)
        if val == "":
            return _parse_v2(line)
        if first:
            if key != "type":
                return _parse_v2(line)
            first = False
        if key == "note":
            note = val
        elif key not in kv:
            kv[key] = val
        elif isinstance(kv[key], list):
            kv[key].append(val)
        else:
            kv[key] = [kv[key], val]
        pos = fm.end()
    if first:
        return _parse_v2(line)
    return parse_date(s[:10]), kv, (note or "")


def _parse_v1(line):
    """Legacy v1 parse: single-token values, `|` note tail, type anywhere."""
    main, _, note = line.partition("|")
    parts = main.strip().split()
    if not parts:
        raise ValueError("empty line")
    date  = parts[0]
    kv    = {}
    for p in parts[1:]:
        if "=" not in p:
            continue
        k, v = p.split("=", 1)
        if k not in kv:
            kv[k] = v
        elif isinstance(kv[k], list):
            kv[k].append(v)
        else:
            kv[k] = [kv[k], v]
    return parse_date(date), kv, note.strip()


def parse_line(line):
    """Parse a log line into ``(date, kv_dict, note)``.

    Tries the v2 grammar first via `_parse_v2_fast` (which handles the common
    shapes directly and delegates odd lines to the strict `_parse_v2`), then
    falls back to v1 (unquoted single-token values with a `| note` tail) so a
    not-yet-migrated file still reads. Writers only emit v2.
    """
    line = line.rstrip("\r\n")
    try:
        r = _parse_v2_fast(line)
    except ValueError:
        r = None
    return r if r is not None else _parse_v1(line)

def safe_parse_line(line):
    """Like parse_line but returns None on any error instead of raising."""
    try:
        return parse_line(line)
    except Exception:
        return None

def normalize_field_value(v):
    """Coerce a token into a single-token form (keys, type, tags, options).

    Free-text field values and notes are *not* run through this — they are
    quoted instead (see `build_record_line`). Token fields cannot contain
    whitespace or `|`, so collapsing whitespace runs to `_` and turning `|`
    into `/` keeps a value like `Big Bazaar` readable as `Big_Bazaar` rather
    than quoting a controlled-vocabulary value that no option would match.

    Idempotent: normalizing an already-normalized value returns it
    unchanged, so rebuilding a line from parsed kv never rewrites it.
    """
    return "_".join(str(v).split()).replace("|", "/")


def clean_note(n):
    """Coerce a note into a single line.

    A record is one physical line, so any line break (LF, CR, CRLF) becomes a
    space; `|` and interior spacing are kept, because the note is free text.
    Returns None for an empty or whitespace-only note so callers can treat
    "no note" uniformly.
    """
    if n is None:
        return None
    text = " ".join(str(n).splitlines()).strip()
    return text or None


def _invalid_record_key(k):
    """True when `k` cannot be the key half of a `key=value` pair."""
    s = str(k or "")
    return (not s) or any(c.isspace() for c in s) or "=" in s or "|" in s


# A type/field/config name is the *key* half of a key=value pair, so it obeys
# the same single-token rule as a value: lowercase letters, digits, underscores.
# Matched with fullmatch so a trailing newline cannot sneak a name through.
NAME_RE = re.compile(r"[a-z][a-z0-9_]*")


# Field names reserved by the record grammar. `note` is written last as a
# separate field and returned out-of-band by parse_line, so a schema field
# named `note` would collide with it.
RESERVED_FIELD_NAMES = frozenset({"note"})


def reserved_field_error(name):
    return (f"Invalid field name '{name}' — it is reserved by the record "
            "format (used for the trailing note).")


def is_valid_name(name):
    """True if a type, field, or config name is a legal single-token key."""
    return bool(NAME_RE.fullmatch(str(name or "")))


def invalid_name_error(kind, name):
    """Message for a rejected name, phrased for the UI that surfaced it."""
    return ("Invalid %s name '%s' — use lowercase letters, digits, "
            "underscores (no spaces)." % (kind, name))


def normalize_name(name):
    """Coerce user input into a legal name: lowercase, spaces to underscores.

    Used by the beginner-facing UI, which coerces rather than rejects because
    the value is being typed fresh and nothing references it yet.
    """
    return normalize_field_value(str(name or "")).lower()


def invalid_schema_names(type_schemas, field_meta=None,
                         global_fields=None, shared_defs=None):
    """Return field names in a Schema Builder payload that are not legal keys.

    The builder is an advanced editor that writes field names through
    verbatim, so it checks them here rather than writing a name no record could
    ever match. Covers [fields.*], [global_fields.*], [shared.*], and each
    [type.X.fields.*] plus its `required` list. Sorted and de-duplicated.
    """
    bad = set()

    def _add(name):
        if not is_valid_name(name) or str(name) in RESERVED_FIELD_NAMES:
            bad.add(str(name))

    for mapping in (field_meta, global_fields, shared_defs):
        for name in mapping or {}:
            _add(name)
    for tschema in (type_schemas or {}).values():
        if not isinstance(tschema, dict):
            continue
        for name in tschema.get("fields") or {}:
            _add(name)
        for req in tschema.get("required") or []:
            _add(req)
    return sorted(bad)


def _needs_quote(v):
    """True when a free-text value must be quoted in the v2 grammar."""
    return any(c.isspace() for c in v) or '"' in v or "\\" in v


def _quote_value(v):
    """Wrap a value in double quotes, escaping `\\` and `"`."""
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _render_record_value(key, value):
    """Render one `key=value` pair for a v2 line.

    `tag` values keep the single-token rule (spaces -> `_`, never quoted).
    Any other value is quoted only when it needs it. A line break in any value
    is collapsed to a single space (a record is one physical line). An empty
    value is refused — omit the field instead.
    """
    if key == "tag":
        val = normalize_field_value(value)
        if val == "":
            raise PTOSError(
                f"Invalid empty tag value {value!r} — omit the tag instead.")
        if _needs_quote(val):
            raise PTOSError(
                f"Invalid tag value {value!r} — a tag is a single token with "
                "no quotes or backslashes.")
        return "tag=" + val
    val = str(value)
    if "\n" in val or "\r" in val:
        val = re.sub(r"[\r\n]+", " ", val)
    if val == "":
        raise PTOSError(
            f"Invalid empty value for field '{key}' — omit the field instead.")
    return key + "=" + (_quote_value(val) if _needs_quote(val) else val)


def build_record_line(date, record, note=None):
    """Build a v2 log line from its components.

    Format: ``YYYY-MM-DD type=... key=value ... tag=... note="..."``

    - `type` is always the first field after the date (required, single).
    - Keys and `tag` values keep the single-token rule (spaces -> `_`).
    - Any other value is quoted only when it contains whitespace, `"` or `\\`.
    - The note is written last as ``note=...`` (never as a `|` tail).
    - Empty values are refused.
    Multi-value fields (lists) produce repeated key=value pairs.

    This is the single place a record line is assembled, so no caller can
    write a line that silently loses data on the next read. Never assemble a
    record line by hand; always go through here.
    """
    date = str(date)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise PTOSError(f"Invalid record date '{date}' — use YYYY-MM-DD.")
    try:
        parse_date(date)
    except ValueError:
        raise PTOSError(f"Invalid record date '{date}' — use YYYY-MM-DD.")

    type_val = record.get("type")
    if type_val is None or isinstance(type_val, list):
        raise PTOSError("A record needs a single type=<name> field.")
    type_val = normalize_field_value(type_val)
    if not type_val:
        raise PTOSError("Invalid record type — it cannot be empty.")
    parts = ["type=" + type_val]

    for k, v in record.items():
        if k in ("type", "tag", "note"):
            continue
        key = normalize_field_value(k)
        if _invalid_record_key(key):
            raise PTOSError(
                f"Invalid field key '{k}' — a key cannot be empty or contain "
                "spaces, '=', or '|'.")
        if isinstance(v, list):
            parts.extend(_render_record_value(key, i) for i in v)
        else:
            parts.append(_render_record_value(key, v))

    tags = record.get("tag")
    if tags is not None:
        for t in (tags if isinstance(tags, list) else [tags]):
            parts.append(_render_record_value("tag", t))

    line = date + " " + " ".join(parts)
    note = clean_note(note)
    if note:
        parts_note = _quote_value(note) if _needs_quote(note) else note
        line += " note=" + parts_note
    return line

def _tok_where(expr):
    """Tokenize a filter expression string into a list of tokens.
    Token types: AND, OR, NOT, LPAREN, RPAREN, COND(string).
    """
    tokens = []
    i = 0
    s = expr.strip()
    while i < len(s):
        if s[i].isspace():
            i += 1
            continue
        if s[i] == '(':
            tokens.append(('LPAREN', '('))
            i += 1
        elif s[i] == ')':
            tokens.append(('RPAREN', ')'))
            i += 1
        elif s[i:i+3].upper() == 'AND' and (i+3 >= len(s) or not s[i+3].isalnum()):
            tokens.append(('AND', 'AND'))
            i += 3
        elif s[i:i+2].upper() == 'OR' and (i+2 >= len(s) or not s[i+2].isalnum()):
            tokens.append(('OR', 'OR'))
            i += 2
        elif s[i:i+3].upper() == 'NOT' and (i+3 >= len(s) or not s[i+3].isalnum()):
            tokens.append(('NOT', 'NOT'))
            i += 3
        else:
            j = i
            in_quote = False
            while j < len(s):
                if s[j] in ('"', "'"):
                    in_quote = not in_quote
                if not in_quote and (s[j].isspace() or s[j] in ('(', ')')):
                    break
                j += 1
            tok = s[i:j].strip('"\'')
            if tok:
                tokens.append(('COND', tok))
            i = j
    return _collapse_spaced_ops(tokens)


_WHERE_TOKEN_CACHE = {}
_IS_EXPRESSION_CACHE = {}
_FILTER_DERIVED_CACHE = {}


def _is_expression_cached(s):
    """Memoized _is_expression -- apply_where probes this once per record."""
    hit = _IS_EXPRESSION_CACHE.get(s)
    if hit is None:
        hit = bool(_is_expression(s))
        _IS_EXPRESSION_CACHE[s] = hit
    return hit


def _filter_derived_cached(filters):
    """Memoized _filter_derived_fields, keyed on the filter tuple.

    apply_where asks "does this filter mention a derived field?" once per
    record; the answer depends only on the filter strings.
    """
    key = tuple(filters)
    hit = _FILTER_DERIVED_CACHE.get(key)
    if hit is None:
        hit = _filter_derived_fields(key)
        _FILTER_DERIVED_CACHE[key] = hit
    return hit


def _tok_where_cached(expr):
    """Memoized _tok_where.

    apply_where() runs once per record, so a query over a few thousand records
    re-tokenized the identical filter string thousands of times. The filter set
    is small and bounded (queries.toml plus ad-hoc --where), so a plain dict is
    enough; it is cleared by _invalidate_all().

    Callers must treat the returned list as read-only -- _parse_expr and
    _eval_node only read it.
    """
    tokens = _WHERE_TOKEN_CACHE.get(expr)
    if tokens is None:
        tokens = _tok_where(expr)
        _WHERE_TOKEN_CACHE[expr] = tokens
    return tokens


def _filter_derived_fields(filters):
    """Return the derived field names a filter expression actually references.

    compute_derived() evaluates every derived field for every record, which is
    the single most expensive part of a filtered scan even though most filters
    never mention a derived field. Only compute them when the filter text names
    one. Type-scoped keys are stored as "rtype.field" in the schema but are
    matched in filters by their bare name.

    Deliberately conservative: a substring match (e.g. "balance" matching
    "balance_sheet") only costs an unnecessary compute, never a wrong result.
    """
    if not filters:
        return ()
    blob = " ".join(f for f in filters if isinstance(f, str))
    if not blob:
        return ()
    return tuple(
        fname for fname in derived_fields()
        if (fname.split(".", 1)[1] if "." in fname else fname) in blob
    )


_OP_TOKEN = re.compile(r"^(?P<op>!~|!=|>=|<=|~|=|>|<)$")
_FIELD_TOKEN = re.compile(r"^[A-Za-z_]\w*$")


def _collapse_spaced_ops(tokens):
    """Merge three COND tokens that represent a spaced operator back into one.

    e.g. ``tag != snacks`` tokenizes as COND(tag) COND(!=) COND(snacks);
    recombine them as COND(tag!=snacks) so the parser keeps the operator+value.
    """
    out = []
    i = 0
    while i < len(tokens):
        if (
            i + 2 < len(tokens)
            and tokens[i][0] == "COND"
            and _FIELD_TOKEN.match(tokens[i][1])
            and tokens[i + 1][0] == "COND"
            and _OP_TOKEN.match(tokens[i + 1][1])
            and tokens[i + 2][0] == "COND"
        ):
            out.append(("COND", tokens[i][1] + tokens[i + 1][1] + tokens[i + 2][1]))
            i += 3
        else:
            out.append(tokens[i])
            i += 1
    return out


def quote_filter_value(value):
    """Quote a field value so it survives one filter-expression parse.

    _tok_where splits on whitespace, so ``name=cerena binu`` tokenizes as
    ``name=cerena`` + ``binu`` and never matches the stored value (the bare
    token has no operator, so _eval_cond silently skips it). Wrapping the
    value keeps it in one token; _eval_cond strips the quotes again before
    comparing, so a value that needs no quoting is returned untouched --
    existing filter strings, and the frwl:/recs: cache keys built from them,
    stay byte-identical.

    _tok_where toggles its in-quote state on ``"`` and ``'`` alike, so the
    wrapper must be a character the value does not contain. A value holding
    both quote characters has no representable quoting and is returned
    unchanged (no worse than the unquoted behaviour it had before).
    """
    v = str(value)
    if not (any(c.isspace() for c in v) or "(" in v or ")" in v):
        return v
    if '"' not in v:
        return f'"{v}"'
    if "'" not in v:
        return f"'{v}'"
    return v


def _eval_cond(kv, cond):
    """Evaluate a single condition string against kv dict.
    Operators: =  !=  >  <  >=  <=  ~(contains)  !~(not contains)
    Numeric fields coerced to int; date fields coerced to date; else string compare.
    """
    m = re.match(r"(\w+)(!~|!=|>=|<=|~|=|>|<)(.+)", cond)
    if not m:
        return True  # unparseable — skip silently
    key, op, val = m.groups()
    val = val.strip('"\'')

    cur = kv.get(key, "")
    cur_list = cur if isinstance(cur, list) else [cur]

    if op == "~":
        return any(val.lower() in v.lower() for v in cur_list)
    if op == "!~":
        return all(val.lower() not in v.lower() for v in cur_list)

    if op == "=":
        return key in kv and val in cur_list
    if op == "!=":
        return key not in kv or val not in cur_list

    if key not in kv:
        return False

    # ordered operators — coerce scalar
    # Try: numeric first (covers both schema numeric fields and derived int fields),
    # then date, then fall back to string comparison.
    cur_scalar = cur_list[0] if cur_list else ""
    try:
        cur_scalar, val = float(cur_scalar), float(val)
        # use int if both are whole numbers for cleaner comparison
        if cur_scalar == int(cur_scalar) and float(val) == int(float(val)):
            cur_scalar, val = int(cur_scalar), int(val)
    except (ValueError, TypeError):
        # not numeric — try datetime first, then date
        try:
            cur_scalar = dt.datetime.fromisoformat(str(cur_scalar))
            val        = dt.datetime.fromisoformat(str(val))
        except (ValueError, TypeError):
            try:
                cur_scalar = parse_date(str(cur_scalar))
                val        = parse_date(str(val))
            except (ValueError, TypeError):
                pass  # fall through to string comparison

    ops = {
        ">":  lambda a, b: a > b,
        "<":  lambda a, b: a < b,
        ">=": lambda a, b: a >= b,
        "<=": lambda a, b: a <= b,
    }
    fn = ops.get(op)
    if fn is None:
        return True
    try:
        return fn(cur_scalar, val)
    except TypeError:
        return False


def _parse_expr(tokens, pos):
    """Recursive descent: expr := term (OR term)*"""
    node, pos = _parse_term(tokens, pos)
    while pos < len(tokens) and tokens[pos][0] == 'OR':
        pos += 1
        right, pos = _parse_term(tokens, pos)
        node = ('OR', node, right)
    return node, pos


def _parse_term(tokens, pos):
    """term := factor (AND factor)*"""
    node, pos = _parse_factor(tokens, pos)
    while pos < len(tokens) and tokens[pos][0] == 'AND':
        pos += 1
        right, pos = _parse_factor(tokens, pos)
        node = ('AND', node, right)
    return node, pos


def _parse_factor(tokens, pos):
    """factor := NOT factor | LPAREN expr RPAREN | COND"""
    if pos >= len(tokens):
        return ('COND', ''), pos
    typ, val = tokens[pos]
    if typ == 'NOT':
        child, pos = _parse_factor(tokens, pos + 1)
        return ('NOT', child), pos
    if typ == 'LPAREN':
        node, pos = _parse_expr(tokens, pos + 1)
        if pos < len(tokens) and tokens[pos][0] == 'RPAREN':
            pos += 1
        return node, pos
    if typ == 'COND':
        return ('COND', val), pos + 1
    return ('COND', ''), pos + 1


def _eval_node(node, kv):
    """Walk AST and evaluate against kv dict."""
    kind = node[0]
    if kind == 'COND':
        return _eval_cond(kv, node[1])
    if kind == 'AND':
        return _eval_node(node[1], kv) and _eval_node(node[2], kv)
    if kind == 'OR':
        return _eval_node(node[1], kv) or _eval_node(node[2], kv)
    if kind == 'NOT':
        return not _eval_node(node[1], kv)
    return True


def _is_expression(s):
    """True if string contains boolean keywords or grouping parens."""
    upper = s.upper()
    return (
        '(' in s or ')' in s
        or re.search(r'\bAND\b', upper)
        or re.search(r'\bOR\b',  upper)
        or re.search(r'\bNOT\b', upper)
    )


def apply_where(kv, filters):
    """Return True if kv matches the filter expression(s).

    Two modes — detected automatically:

    Expression mode (single string with AND / OR / NOT / parentheses):
      --where "(category=home OR category=household) AND amount>100"
      --where "NOT stage=closed AND amount>=500"

    Legacy mode (multiple simple conditions, ANDed together — backward compatible):
      --where category=home --where amount>100

    Operators: =  !=  >  <  >=  <=  ~(contains)  !~(not contains)

    Derived fields from schema are computed and merged into kv so they
    can be used in filters just like real fields:
      --where net>1000   (where net = amount - advance)
    """
    if not filters:
        return True

    # merge derived field values into a copy of kv so filters can use them,
    # but only when the filter actually references one
    if _filter_derived_cached(filters):
        # extract date from kv if available (scan_records passes date in kv context)
        rec_date = kv.get("_date")  # injected by scan_records
        computed = compute_derived(kv, record_date=rec_date)
        if computed:
            kv = dict(kv)
            for fname, val in computed.items():
                if val is not None:
                    kv[fname] = str(val) if not isinstance(val, str) else val

    if len(filters) == 1 and _is_expression_cached(filters[0]):
        tokens = _tok_where_cached(filters[0])
        node, _ = _parse_expr(tokens, 0)
        return _eval_node(node, kv)

    # Legacy AND-chain
    for cond in filters:
        tokens = _tok_where_cached(cond)
        if not tokens:
            continue
        if len(tokens) == 1 and tokens[0][0] == 'COND':
            if not _eval_cond(kv, tokens[0][1]):
                return False
        else:
            node, _ = _parse_expr(tokens, 0)
            if not _eval_node(node, kv):
                return False
    return True

# --------------------------------------------------
# Edit / delete engine
# --------------------------------------------------

def find_records_with_location(filters, search=None, start=None, end=None,
                               include_demo=None):
    """Scan all log files and return list of (filepath, line_number, raw_line)
    for every record matching filters + optional date range + optional search.
    Results are cached per (filters, search, start, end, include_demo) for board/habit reuse.
    """
    if start is None: start = dt.date.min
    if end   is None: end   = dt.date.max
    if include_demo is None:
        include_demo = include_demo_records()
    cache_key = f"frwl:{tuple(filters)}:{start}:{end}:{search}:{include_demo}"
    cached = _CACHE.get(cache_key)
    if cached is not None:
        return cached
    matches = []
    fnames = get_log_files()
    for fname in fnames:
        if not include_demo and is_demo_logfile(fname):
            continue
        base = os.path.basename(fname)
        if base[:4].isdigit() and start is not None and end is not None:
            year = int(base[:4])
            if year < start.year or year > end.year:
                continue
        path = os.path.join(RECORDS_DIR, fname)
        for idx, d, kv, note, line in _parsed_file(fname):
            if not (start <= d <= end):
                continue
            if search and search.lower() not in line.lower():
                continue
            kv_with_date = dict(kv); kv_with_date["_date"] = d
            if not apply_where(kv_with_date, filters):
                continue
            matches.append((path, idx, line))
    _CACHE[cache_key] = matches
    return matches


def rewrite_line_in_file(filepath, old_line, new_line, lineno=None):
    """Replace or delete one exact line in a log file.
    old_line:  the stripped line content (used for verification).
    new_line:  replacement string, or None to delete the line.
    lineno:    0-based index into the file — if provided, targets this line
               directly without searching, enabling safe edits of duplicate lines.
    Backs up the file before writing.
    Raises ValueError if the line cannot be found or verified.
    """
    with file_lock(filepath):
        with open(filepath, encoding="utf-8") as f:
            lines = f.readlines()

        if lineno is not None:
            # precise index — verify content matches as a safety check
            if lineno >= len(lines):
                raise ValueError(f"Line {lineno} out of range in {filepath}")
            if lines[lineno].strip() != old_line:
                raise ValueError(
                    f"Line {lineno} content mismatch in {filepath}.\n"
                    f"  Expected: {old_line}\n"
                    f"  Found:    {lines[lineno].strip()}"
                )
            idx = lineno
        else:
            hits = [i for i, l in enumerate(lines) if l.strip() == old_line]
            if not hits:
                raise ValueError(f"Line not found in {filepath}:\n  {old_line}")
            if len(hits) > 1:
                raise ValueError(
                    f"Line appears {len(hits)} times in {filepath} — "
                    f"use lineno to target a specific occurrence.\n  {old_line}"
                )
            idx = hits[0]

        if new_line is None:
            lines.pop(idx)
        else:
            lines[idx] = new_line + "\n"

        atomic_write(filepath, "".join(lines))


def _set_value_is_token(field, rtype, kv):
    """Whether an `--set` value should be normalized to a single token.

    Token fields (tag, option lists, id/links) are normalized; free-text stays
    verbatim so build_record_line quotes it. Falls back to normalizing when the
    schema can't be read (keeps the old behaviour rather than failing)."""
    try:
        return is_token_field(get_schema(), rtype, field, kv)
    except Exception:
        return True


def apply_set(old_line, set_args, new_note):
    """Build a new record line from old_line by applying --set changes and/or --set-note.
    set_args: list of assignment strings. Three forms:
      key=value   replace field entirely (or set date)
      key+=value  append value to a list field (e.g. tag+=urgent)
      key-=value  remove value from a list field (e.g. tag-=urgent)
    new_note: replacement note string, or None to leave unchanged.
    Returns (new_line, changed_date) where changed_date is the new date string
    if the date field was changed (may require moving to a different year file),
    or None otherwise.
    """
    d, kv, note = parse_line(old_line)
    date_str = str(d)
    changed_date = None

    for item in (set_args or []):
        # detect operator: +=  -=  =  (value may be empty for = to delete field)
        m = re.match(r"(\w+)(\+=|-=|=)(.*)", item)
        if not m:
            sys.exit(f"--set: expected key=value, key+=value, or key-=value — got '{item}'")
        k, op, v = m.groups()

        # Token fields (tag, option lists, id/links) are cleaned before
        # comparing so `-=big shop` matches the stored `big_shop` and
        # `+=big shop` does not create a duplicate. Free-text values are left
        # verbatim — build_record_line quotes them. `date` is validated below,
        # not tokenised.
        if k != "date" and _set_value_is_token(k, kv.get("type"), kv):
            v = normalize_field_value(v)

        if op == "=":
            if k == "date":
                try:
                    parse_date(v)
                except ValueError:
                    sys.exit(f"--set date: invalid date '{v}' — use YYYY-MM-DD")
                date_str = v
                changed_date = v
            elif v == "":
                # empty value — delete the field entirely
                kv.pop(k, None)
            else:
                kv[k] = v

        elif op == "+=":
            if k == "date":
                sys.exit("--set: date does not support += modifier")
            cur = kv.get(k)
            if cur is None:
                kv[k] = v                        # field didn't exist — just set it
            elif isinstance(cur, list):
                if v not in cur:
                    kv[k] = cur + [v]            # append only if not already present
            else:
                if cur != v:
                    kv[k] = [cur, v]             # promote scalar to list

        elif op == "-=":
            if k == "date":
                sys.exit("--set: date does not support -= modifier")
            cur = kv.get(k)
            if cur is None:
                pass                             # field not present — nothing to remove
            elif isinstance(cur, list):
                remaining = [x for x in cur if x != v]
                if not remaining:
                    del kv[k]                    # removed last value — drop field entirely
                elif len(remaining) == 1:
                    kv[k] = remaining[0]         # collapse back to scalar
                else:
                    kv[k] = remaining
            else:
                if cur == v:
                    del kv[k]                    # removed only value — drop field

    if new_note is not None:
        note = new_note

    if "id" in kv:
        rid = str(kv["id"])
        old_id = parse_line(old_line)[1].get("id")
        if rid != old_id:
            existing = {item["target"].split(":", 1)[1] for item in list_link_ids()}
            if rid in existing:
                sys.exit(f"id '{rid}' is already in use — pick another.")
    if "links" in kv:
        for tok in _links_list(kv["links"]):
            for subtok in tok.split(","):
                subtok = subtok.strip()
                if subtok and resolve_link(subtok) is None:
                    print(f"Warning: link target '{subtok}' does not resolve — "
                          "saved anyway; lint will flag it as dangling.")

    return build_record_line(date_str, kv, note if note else None), changed_date


def run_set(filters, start, end, set_args, new_note, do_delete, do_all):
    """Core edit/delete workflow called from main().
    1. Find matching records within the date range.
    2. If >1 and not --all: show list and ask user to pick by number.
    3. Show old → new diff and ask confirmation.
    4. Rewrite (or delete) in place; handle cross-year date moves.
    """
    matches = find_records_with_location(filters, start=start, end=end)

    if not matches:
        print("\nNo records found matching the filter.\n")
        return

    # ---- select targets ----
    if do_all:
        targets = matches
    elif len(matches) == 1:
        targets = matches
    else:
        print(f"\n{len(matches)} records matched:\n")
        for i, (fp, ln, line) in enumerate(matches, 1):
            print(f"  [{i}]  {line}")
        print()
        raw = input("Pick number(s) to edit (e.g. 1 or 1,3) or 'all' or Enter to cancel: ").strip()
        if not raw:
            print("Cancelled.")
            return
        if raw.lower() == "all":
            targets = matches
        else:
            try:
                chosen = [int(x.strip()) for x in raw.replace(",", " ").split()]
                targets = [matches[i - 1] for i in chosen]
            except (ValueError, IndexError):
                sys.exit("Invalid selection.")

    # ---- build changes and confirm ----
    plan = []  # (filepath, lineno, old_line, new_line, changed_date)
    for filepath, lineno, old_line in targets:
        if do_delete:
            d, kv, _ = parse_line(old_line)
            rid = kv.get("id")
            rtype = kv.get("type")
            if rid and rtype:
                target = f"{rtype}:{rid}"
                refs = backlink_refs(target)
                if refs:
                    n = len(refs)
                    print(f"Warning: {n} entr{'y' if n == 1 else 'ies'} link to "
                          f"{target} — they will become dangling.")
            plan.append((filepath, lineno, old_line, None, None))
        else:
            new_line, changed_date = apply_set(old_line, set_args, new_note)
            if new_line == old_line:
                print(f"  (no change)  {old_line}")
                continue
            plan.append((filepath, lineno, old_line, new_line, changed_date))

    if not plan:
        print("\nNothing to change.\n")
        return

    print()
    for filepath, lineno, old_line, new_line, changed_date in plan:
        print(f"  file : {os.path.basename(filepath)}")
        print(f"  old  : {old_line}")
        if new_line is None:
            print(f"  new  : [DELETE]")
        else:
            print(f"  new  : {new_line}")
        print()

    confirm = input("Apply? [y/N]: ").strip().lower()
    if confirm != "y":
        print("Cancelled.")
        return

    # ---- apply ----
    # Sort in reverse lineno order so deletions from bottom don't shift
    # the line numbers of records yet to be processed above them.
    plan_sorted = sorted(plan, key=lambda x: (x[0], -(x[1] if x[1] is not None else 0)))
    for filepath, lineno, old_line, new_line, changed_date in plan_sorted:
        if new_line is None:
            rewrite_line_in_file(filepath, old_line, None, lineno=lineno)
            print(f"  Deleted: {old_line}")
        elif changed_date:
            old_year = os.path.basename(filepath)[:4]
            new_year = changed_date[:4]
            rewrite_line_in_file(filepath, old_line, None, lineno=lineno)
            new_path = _resolve_record_path(new_line)
            atomic_append(new_path, new_line)
            moved = f" (moved {old_year}.log → {new_year}.log)" if old_year != new_year else ""
            print(f"  Updated{moved}: {new_line}")
        else:
            rewrite_line_in_file(filepath, old_line, new_line, lineno=lineno)
            print(f"  Updated: {new_line}")

    print()


# --------------------------------------------------
# Query engine
# --------------------------------------------------

_PARSE_STABLE_ATTEMPTS = 8


def _parsed_file(fname):
    """Parsed rows for one records/ file, cached until the file changes.

    Returns a list of ``(lineno, date, kv, note, line)`` for every non-blank,
    non-comment line, in file order. One read+parse of each file is shared by
    every query, metric, threshold, board and habit scan in a request — the
    previous code re-read and re-parsed the same files once per query (a
    dashboard with N queries parsed the corpus ~N×).

    The entry is validated against the file's ``(mtime_ns, size)`` on every
    call, so a plain-text edit, a folder-sync delivery, or a rewritten file is
    picked up without waiting for an invalidation (a generation stamp alone
    would miss a same-process write that bypasses the write paths). Keys are
    ``pf:<fname>`` and are dropped by the same prefix sweep as ``recs:``.

    Because ``append_line_fast`` mutates a file in place, a scan can read a
    file while an append is landing. The read is therefore bracketed by two
    stats and only cached/returned when the ``(mtime_ns, size)`` pair is
    unchanged across the whole read — an equal pair proves no write syscall
    completed mid-read, so the rows describe a clean snapshot, never a torn
    tail. A changing file is re-read (bounded); if it never settles, nothing
    is returned or cached, so a parseable-but-wrong row from a half-write is
    never served.

    The one hole a matching pair cannot prove closed is a write that starts
    before the read and completes after it (both brackets observe the same
    mid-write size). A write that has begun is visible as an unterminated
    tail — every ``append_line_fast`` write ends in ``\\n`` — so when the
    file's last byte is not a line terminator the final (partial) line is
    dropped from the snapshot instead of being served as a parseable row. The
    partial line's own completion flips the signature and the next call
    re-reads, so nothing is permanently hidden; a legacy file that simply
    lacks a trailing newline keeps all of its complete lines and is flagged by
    lint instead of silently losing lines.
    """
    key = "pf:" + fname
    path = os.path.join(RECORDS_DIR, fname)
    not_stable = 0
    while True:
        try:
            st = os.stat(path)
        except OSError:
            return []
        sig = (st.st_mtime_ns, st.st_size)
        cached = _CACHE.get(key)
        if cached is not None and cached[0] == sig:
            return cached[1]
        rows = []
        try:
            with open(path, encoding="utf-8") as f:
                data = f.read()
        except OSError:
            return []
        complete = data.endswith("\n")
        lines = data.split("\n")
        last = len(lines) - 1
        for idx, raw in enumerate(lines):
            if (not complete) and idx == last:
                continue  # partial tail from an in-flight append — never serve
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            try:
                d, kv, note = parse_line(line)
            except (ValueError, IndexError):
                continue  # skip malformed lines silently
            rows.append((idx, d, kv, note, line))
        try:
            st2 = os.stat(path)
        except OSError:
            return rows
        if (st2.st_mtime_ns, st2.st_size) == sig:
            _CACHE[key] = (sig, rows)
            return rows
        not_stable += 1
        if not_stable >= _PARSE_STABLE_ATTEMPTS:
            return []
        time.sleep(0.001)


def scan_records(start, end, filters, search, from_file=None, sum_field=None,
                 return_locations=False, include_demo=None, return_parsed=False):
    """Scan log files and return (matching_lines, numeric_total).
    from_file: if given, read only that file from records/ folder.
    sum_field: if given, sum this specific field instead of the first numeric field found.
    return_locations: if True, append a locations list to the return tuple
        (a list of (filepath, 0-based lineno, raw_line)).
    include_demo: None (default) resolves from [demo] show in config.toml;
        when False, records in the demo log group are skipped entirely.
    return_parsed: if True, append a parsed list to the return tuple — the
        (date, kv, note) for each match, aligned with results/locations, so a
        caller can build rows without re-parsing every line.

    Parsing is shared across calls via ``_parsed_file``; the per-call work is
    only the window/search/where filter and the numeric sum.
    """
    if include_demo is None:
        include_demo = include_demo_records()
    results = []
    total   = 0
    locations = [] if return_locations else None
    parsed = [] if return_parsed else None
    if from_file:
        # validate — relative path within records/, no traversal
        if os.path.isabs(from_file) or ".." in from_file.replace("\\", "/").split("/"):
            sys.exit(f"--file: path must be a relative filename within records/: {from_file}")
        fnames = [from_file]
        if not os.path.exists(os.path.join(RECORDS_DIR, from_file)):
            sys.exit(f"--file: '{from_file}' not found in records/ folder")
    else:
        fnames = get_log_files()
    for fname in fnames:
        if not include_demo and is_demo_logfile(fname):
            continue
        # skip files whose year cannot overlap the query window
        base = os.path.basename(fname)
        if base[:4].isdigit() and start is not None and end is not None:
            year = int(base[:4])
            if year < start.year or year > end.year:
                continue
        path = os.path.join(RECORDS_DIR, fname)
        for idx, d, kv, note, line in _parsed_file(fname):
            if not (start <= d <= end):
                continue
            if search and not _glob_match(search, line):
                continue
            # inject date for derived field date arithmetic
            kv_with_date = dict(kv)
            kv_with_date["_date"] = d
            if not apply_where(kv_with_date, filters):
                continue
            results.append(line)
            if return_locations:
                locations.append((path, idx, line))
            if return_parsed:
                parsed.append((d, kv, note))
            val = numeric_value_for(kv, sum_field) if sum_field else numeric_value(kv)
            if val is not None:
                total += val
    out = [results, total]
    if return_locations:
        out.append(locations)
    if return_parsed:
        out.append(parsed)
    return tuple(out)


def search_records(query):
    """Glob-match ``query`` against every record line, in file order.

    Returns a list of ``(fname, lineno, line)`` for every hit, with ``lineno``
    1-based exactly as a text editor would number the file. Iterates
    ``_parsed_file`` so one read+parse of each ``records/*.log`` is shared with
    every other scan in the request — the previous per-surface loops re-read
    and re-parsed the whole corpus on every search. Like the record-table
    surfaces, demo rows are never hidden from search here; the caller governs
    that. ``_parsed_file`` skips blank, comment and unterminated lines, so a
    query can only match record lines — same practical results as the loops it
    replaces.
    """
    hits = []
    for fname in get_log_files():
        for idx, _d, _kv, _note, line in _parsed_file(fname):
            if _glob_match(query, line):
                hits.append((fname, idx + 1, line))
    return hits

# --------------------------------------------------
# Cross-record links (type:id)
# --------------------------------------------------

_LINK_RE = re.compile(r'\b(links|id)=([^\s|]+)')


def generate_id(length=6):
    """Generate a short random id (lowercase alphanumeric)."""
    import secrets
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def generate_unique_id(length=6, max_attempts=5):
    """Generate a random id guaranteed not to collide with any existing
    record/todo id. sys.exit if a unique id can't be found quickly."""
    existing = {item["target"].split(":", 1)[1] for item in list_link_ids()}
    for _ in range(max_attempts):
        candidate = generate_id(length)
        if candidate not in existing:
            return candidate
    sys.exit("Could not generate a unique id after several attempts — "
             "this should be extremely rare; try again.")


def split_link_target(target):
    """Split a 'type:id' link target into (type, id).
    journal targets are 'journal:YYYY-MM-DD'. Returns None if malformed."""
    if not target or ":" not in target:
        return None
    rtype, _, rid = target.partition(":")
    rtype = rtype.strip().lower()
    rid = rid.strip()
    if not rtype or not rid:
        return None
    return rtype, rid


def _links_list(value):
    """Normalise a links value (string or list) into a list of tokens."""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    return [str(value)]


def resolve_link(target):
    """Resolve a 'type:id' link target to its source location.
    Returns a dict {kind, type, id, filepath, lineno, line} or None.
    Records scan .log files for id=<id>; todos scan todo.txt/done.txt
    for id:<id>; journal targets resolve if the date file exists."""
    parts = split_link_target(target)
    if not parts:
        return None
    rtype, rid = parts

    if rtype == "journal":
        if not (len(rid) == 10 and rid[4] == "-" and rid[7] == "-"):
            return None
        try:
            path = _journal_path(rid)
        except PTOSError:
            return None
        if not os.path.isfile(path):
            return None
        return {"kind": "journal", "type": "journal", "id": rid,
                "filepath": path, "lineno": 1, "line": ""}

    if rtype == "todo":
        for tpath in (TODO_PATH, DONE_PATH):
            if not os.path.isfile(tpath):
                continue
            with open(tpath, encoding="utf-8") as f:
                for lineno, line in enumerate(f, start=1):
                    line = line.rstrip("\n")
                    if re.search(rf"\bid:{re.escape(rid)}(?:\s|$)", line):
                        return {"kind": "todo", "type": "todo", "id": rid,
                                "filepath": tpath, "lineno": lineno, "line": line}
        return None

    if rtype == "note":
        for root, _, files in os.walk(NOTES_DIR):
            for fname in files:
                if fname == "template.md" or not fname.endswith(".md") or "conflict" in fname.lower():
                    continue
                fpath = os.path.join(root, fname)
                with open(fpath, encoding="utf-8") as f:
                    first_line = f.readline()
                if f"ptos-id: {rid}" in first_line:
                    return {"kind": "note", "type": "note", "id": rid,
                            "filepath": fpath, "lineno": 1,
                            "line": first_line.rstrip()}
        return None

    hits = find_records_with_location([f"type={rtype}", f"id={rid}"])
    if not hits:
        return None
    filepath, lineno, raw = hits[0]
    return {"kind": "record", "type": rtype, "id": rid,
            "filepath": filepath, "lineno": lineno, "line": raw}


def list_link_ids():
    """Return all (type, id) targets currently present in records and todos,
    sorted, deduplicated. Used by autocomplete and the link picker."""
    seen = set()
    out = []
    for filepath, lineno, raw in find_records_with_location([], search=None):
        d, kv, _ = parse_line(raw)
        rid = kv.get("id")
        rtype = kv.get("type")
        if rid and rtype:
            key = f"{rtype}:{rid}"
            if key not in seen:
                seen.add(key)
                out.append({"target": key, "kind": "record",
                            "date": str(d), "line": raw.strip()})
    for tpath in (TODO_PATH, DONE_PATH):
        if not os.path.isfile(tpath):
            continue
        with open(tpath, encoding="utf-8") as f:
            for lineno, line in enumerate(f, start=1):
                m = re.search(r'\bid:(\S+)', line)
                if m:
                    key = f"todo:{m.group(1)}"
                    if key not in seen:
                        seen.add(key)
                        out.append({"target": key, "kind": "todo",
                                    "date": "", "line": line.strip()})
    for root, _, files in os.walk(NOTES_DIR):
        for fname in sorted(files):
            if fname == "template.md" or not fname.endswith(".md") or "conflict" in fname.lower():
                continue
            fpath = os.path.join(root, fname)
            nid = _note_id_of(fpath)
            if nid:
                key = f"note:{nid}"
                if key not in seen:
                    seen.add(key)
                    out.append({"target": key, "kind": "note",
                                "date": "", "line": fname})
    out.sort(key=lambda x: x["target"])
    return out


def check_dangling_links():
    """Walk every record/todo/journal carrying links and resolve each target.
    Returns a list of {kind, target, error, filepath, lineno, line} dicts for
    broken links, plus duplicate-id reports for records and todos."""
    problems = []
    seen_ids = {}

    for filepath, lineno, raw in find_records_with_location([], search=None):
        d, kv, _ = parse_line(raw)
        rid = kv.get("id")
        rtype = kv.get("type")
        if rid and rtype:
            key = f"{rtype}:{rid}"
            if key in seen_ids:
                problems.append({
                    "kind": "record", "target": key, "error": "duplicate id",
                    "filepath": filepath, "lineno": lineno, "line": raw.strip()})
            else:
                seen_ids[key] = (filepath, lineno)
        for t in _links_list(kv.get("links")):
            for tok in str(t).split(","):
                tok = tok.strip()
                if not tok:
                    continue
                if resolve_link(tok) is None:
                    problems.append({
                        "kind": "record", "target": tok,
                        "error": "dangling link", "filepath": filepath,
                        "lineno": lineno, "line": raw.strip()})

    for tpath in (TODO_PATH, DONE_PATH):
        if not os.path.isfile(tpath):
            continue
        with open(tpath, encoding="utf-8") as f:
            for lineno, line in enumerate(f, start=1):
                line = line.rstrip("\n")
                m = re.search(r'\bid:(\S+)', line)
                if m:
                    key = f"todo:{m.group(1)}"
                    if key in seen_ids:
                        problems.append({
                            "kind": "todo", "target": key,
                            "error": "duplicate id",
                            "filepath": tpath, "lineno": lineno, "line": line})
                    else:
                        seen_ids[key] = (tpath, lineno)
                for m in re.finditer(r'\blinks:(\S+)', line):
                    for tok in m.group(1).split(","):
                        tok = tok.strip()
                        if not tok:
                            continue
                        if resolve_link(tok) is None:
                            problems.append({
                                "kind": "todo", "target": tok,
                                "error": "dangling link",
                                "filepath": tpath, "lineno": lineno, "line": line})

    for root, _, files in os.walk(NOTES_DIR):
        for fname in sorted(files):
            if fname == "template.md" or not fname.endswith(".md") or "conflict" in fname.lower():
                continue
            fpath = os.path.join(root, fname)
            nid = _note_id_of(fpath)
            if nid:
                key = f"note:{nid}"
                if key in seen_ids:
                    other_fp, other_ln = seen_ids[key]
                    problems.append({
                        "kind": "note", "target": key,
                        "error": "duplicate id",
                        "filepath": fpath, "lineno": 1,
                        "line": f"<!-- ptos-id: {nid} -->"})
                else:
                    seen_ids[key] = (fpath, 1)

    return problems


def backlink_refs(target):
    """Return {kind, filepath, lineno, line} dicts for every record/todo whose
    links= / links: tokens reference the given type:id target."""
    refs = []
    for filepath, lineno, raw in find_records_with_location([], search=None):
        kv = parse_line(raw)[1]
        links = kv.get("links")
        if not links:
            continue
        for tok in _links_list(links):
            if any(t.strip() == target for t in tok.split(",")):
                refs.append({"kind": "record", "filepath": filepath,
                             "lineno": lineno, "line": raw.strip()})
    for tpath in (TODO_PATH, DONE_PATH):
        if not os.path.isfile(tpath):
            continue
        with open(tpath, encoding="utf-8") as f:
            for lineno, line in enumerate(f, start=1):
                line = line.rstrip("\n")
                m = re.search(r'\blinks:(\S+)', line)
                if m and any(t.strip() == target for t in m.group(1).split(",")):
                    refs.append({"kind": "todo", "filepath": tpath,
                                 "lineno": lineno, "line": line})
    return refs


def append_links_to_line(raw_line, new_links):
    """Append/merge a 'links=...' token on a record line, preserving the note.

    Quote-aware: the line is parsed (v2 or v1), the link tokens are merged, and
    the line is rebuilt in canonical v2 order — so a quoted free-text value or
    a note can never be mangled by naive whitespace editing. Returns the new
    line."""
    date, kv, note = parse_line(raw_line)
    all_links = []
    for v in _links_list(kv.get("links")):
        all_links.extend(tok.strip() for tok in str(v).split(",") if tok.strip())
    for v in new_links:
        all_links.extend(tok.strip() for tok in str(v).split(",") if tok.strip())
    merged = []
    for tok in all_links:
        if tok not in merged:
            merged.append(tok)
    if merged:
        kv["links"] = ",".join(merged)
    else:
        kv.pop("links", None)
    return build_record_line(date, kv, note)


def append_record_id(filepath, lineno, old_line, new_id=None):
    """Insert id=<id> into a record line in place. Generates one if not given.

    Quote-aware: the line is parsed and rebuilt (v2), so a quoted free-text
    value or a note is preserved exactly. Returns the new id."""
    if not new_id:
        new_id = generate_unique_id()
    date, kv, note = parse_line(old_line.rstrip("\n"))
    if "id" in kv or re.search(r'\bid=(\S+)', old_line):
        raise ValueError(f"Line already has an id: {old_line}")
    kv["id"] = new_id
    rewrite_line_in_file(filepath, old_line,
                         build_record_line(date, kv, note), lineno=lineno)
    return new_id


def append_todo_id(line, new_id=None):
    """Append id:<id> to a todo.txt line. Generates one if not given.
    Returns (new_line, new_id)."""
    if not new_id:
        new_id = generate_unique_id()
    line = line.rstrip("\n")
    if re.search(r'\bid:(\S+)', line):
        raise ValueError(f"Line already has an id: {line}")
    return line + f" id:{new_id}", new_id


def append_links_to_todo_line(line, new_links):
    """Append/merge links:<tokens> to a todo.txt line. Returns new line."""
    existing = []
    m = re.search(r'\blinks:(\S+)', line)
    if m:
        existing = [t for t in m.group(1).split(",") if t.strip()]
    merged = list(existing)
    for v in new_links:
        for tok in str(v).split(","):
            tok = tok.strip()
            if tok and tok not in merged:
                merged.append(tok)
    parts = [p for p in line.split() if not p.startswith("links:")]
    if merged:
        parts.append("links:" + ",".join(merged))
    return " ".join(parts)


def _resolve_record_path(line):
    """Return the filepath for a record line, respecting log_group in schema.
    Types with log_group set write to records/<log_group>/<year>.log;
    all others write to records/<year>.log (the default)."""
    year = line[:4]
    rtype = None
    for part in line.split():
        if part.startswith("type="):
            rtype = part[5:]
            break
    if rtype:
        schema = get_schema()
        log_group = schema.get("type", {}).get(rtype, {}).get("log_group")
        if log_group:
            d = os.path.join(RECORDS_DIR, log_group, f"{year}.log")
            os.makedirs(os.path.dirname(d), exist_ok=True)
            return d
    return os.path.join(RECORDS_DIR, f"{year}.log")


def _physical_lineno(path):
    """0-based physical line index of a file's final line."""
    count = 0
    try:
        with open(path, "rb") as f:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                count += chunk.count(b"\n")
    except OSError:
        return 0
    return max(0, count - 1)


def append_record(line, return_position=False):
    """Append a single log line to the correct yearly file.
    Extracts the year from the line's first 4 characters,
    routes to records/<YEAR>.log, and appends with one write.
    Creates the records directory and yearly file if missing.

    If return_position=True, returns (filepath, lineno) of the
    newly appended line; otherwise returns None."""
    # Last line of defence: a record is one physical line, and a line the
    # parser cannot read back would vanish from queries. Refuse both rather
    # than corrupt the log.
    if "\n" in line or "\r" in line:
        raise PTOSError(
            "Refusing to write a record line containing a line break.")
    if safe_parse_line(line) is None:
        raise PTOSError(
            f"Refusing to write an unparseable record line: {line!r}")
    os.makedirs(RECORDS_DIR, exist_ok=True)
    path = _resolve_record_path(line)
    file_existed = os.path.exists(path)

    append_line_fast(path, line)
    if not file_existed:
        _CACHE.pop("log_files", None)
    if return_position:
        return path, _physical_lineno(path)

# --------------------------------------------------
# Validation
# --------------------------------------------------

def _get_field_options(schema, type_schema, field, record):
    """
    Return the valid options list for a field given the current record state.
    Returns None for free-text fields or fields with no defined options.
    """
    field_def = type_schema.get("fields", {}).get(field, {})

    # shared reference
    if "use" in field_def:
        key        = field_def["use"].split(".", 1)[1]
        shared_def = schema.get("shared", {}).get(key, {})
        opts       = shared_def.get("options")
        return opts if isinstance(opts, list) else None

    opts = field_def.get("options")

    # flat list
    if isinstance(opts, list):
        return opts

    # parent-dependent
    if isinstance(opts, dict):
        parent = field_def.get("parent")
        if parent:
            parent_val = record.get(parent)
            return opts.get(parent_val, [])
        return None

    # global_fields fallback — field not in type schema, check [global_fields]
    gf = schema.get("global_fields", {}).get(field, {})
    if isinstance(gf, dict) and "options" in gf:
        return gf["options"]

    return None


def is_token_field(schema, rtype, field, record=None):
    """True if `field` holds a single token, so its value is normalized
    (spaces -> `_`) rather than quoted.

    Only `type`, `tag`, `id`, and `links` are tokens. Every schema field —
    including one with `options` — is free-text and keeps its spaces (quoted on
    write), because an option value may itself contain a space
    (``source="money received"``). `validate_record` still matches either form.
    """
    return field in ("type", "tag", "id", "links")


def validate_record(schema, record):
    """Validate a record dict against the schema. Returns list of error strings.
    Checks: type is allowed, required fields present, int fields valid,
    datetime fields valid ISO, field names known, option values valid,
    conditional requirements satisfied. Empty list = valid."""
    problems = []
    rtype    = record.get("type")

    allowed = schema.get("types", {}).get("allowed")
    if allowed is None:
        sys.exit("schema.toml is missing [types] allowed = [...]\nAdd a [types] section listing your record types.")
    if rtype not in allowed:
        problems.append(f"Invalid type '{rtype}' — allowed: {', '.join(str(a) for a in allowed)}")
        return problems

    type_schema = schema.get("type", {}).get(rtype, {})

    # required fields  (now a flat list, not a nested dict)
    for f in type_schema.get("required", []):
        if f not in record:
            problems.append(f"Missing required field: {f}")

    # integer fields  (from global [fields] metadata)
    for field, meta in schema.get("fields", {}).items():
        if isinstance(meta, dict) and meta.get("type") == "int" and field in record:
            if not str(record[field]).isdigit():
                problems.append(f"Field '{field}' must be integer")

    # datetime fields — validate ISO format YYYY-MM-DDTHH:MM
    for field, meta in schema.get("fields", {}).items():
        if isinstance(meta, dict) and meta.get("type") == "datetime" and field in record:
            try:
                dt.datetime.fromisoformat(str(record[field]))
            except (ValueError, TypeError):
                problems.append(
                    f"Field '{field}' must be datetime format YYYY-MM-DDTHH:MM "
                    f"(e.g. 2026-04-20T10:30) — got '{record[field]}'"
                )

    # allowed field names
    allowed_fields = {"type", "tag", "id", "links"}
    allowed_fields.update(schema.get("fields", {}).keys())
    allowed_fields.update(type_schema.get("required", []))
    allowed_fields.update(type_schema.get("fields", {}).keys())
    allowed_fields.update(type_schema.get("conditions", {}).keys())
    allowed_fields.update(schema.get("global_fields", {}).keys())
    for f in record:
        if f not in allowed_fields:
            problems.append(f"Unknown field '{f}'")

    # field value validation  (check against options where defined)
    # fields with no options defined in schema are treated as free-text — skip silently
    # Compare normalized forms: build_record_line stores values as single tokens, so a
    # schema option hand-edited to contain a space ("Big Bazaar") must still match the
    # "Big_Bazaar" that ends up in the file.
    for field, value in record.items():
        if field == "type":
            continue
        opts = _get_field_options(schema, type_schema, field, record)
        if opts is None:
            continue
        allowed = {normalize_field_value(o) for o in opts}
        values = value if isinstance(value, list) else [value]
        for v in values:
            if normalize_field_value(v) not in allowed:
                problems.append(f"Invalid value '{v}' for field '{field}'")

    # conditional required
    for field, rule in type_schema.get("conditions", {}).items():
        condition = rule.get("when", {})
        if all(record.get(k) == v for k, v in condition.items()):
            if field not in record:
                problems.append(f"Field '{field}' required when {condition}")

    return problems


def validate_schema_structure(schema):
    """Validate schema.toml structure and return a list of error strings
    (empty list = schema is valid). Checks:
      - Type, field, and shared names are legal single-token keys
      - Every [types].allowed type has a [type.X] section
      - Field types are int, string, or datetime
      - required fields have a [type.X.fields.Y] definition
      - parent references point to an existing field
      - use references point to an existing [shared.X] key
      - conditions reference existing fields
    """
    issues = []
    valid_field_types = {"int", "string", "datetime", "bool"}

    # --- [types] section ---
    if "types" not in schema or not isinstance(schema.get("types"), dict):
        issues.append("Missing [types] section")
        return issues
    types_allowed = schema["types"].get("allowed", [])
    if not isinstance(types_allowed, list):
        issues.append("[types].allowed must be a list")
        return issues

    # --- name checks -------------------------------------------------------
    # Every name below becomes the key half of a record line's key=value pair,
    # so a name containing a space could never be matched by a filter or a
    # parsed record. Reject it here so `ptos --lint` and the write paths that
    # call this validator catch it instead of writing a field that silently
    # matches nothing.
    for tname in types_allowed:
        if not is_valid_name(tname):
            issues.append(invalid_name_error("type", tname))
    for section in ("fields", "global_fields", "shared"):
        for fname in schema.get(section, {}) or {}:
            if not is_valid_name(fname):
                issues.append(invalid_name_error("field", fname))
            elif fname in RESERVED_FIELD_NAMES:
                issues.append(reserved_field_error(fname))
    for tname, tschema in (schema.get("type") or {}).items():
        if not is_valid_name(tname):
            issues.append(invalid_name_error("type", tname))
        for fname in ((tschema or {}).get("fields") or {}):
            if not is_valid_name(fname):
                issues.append(invalid_name_error("field", fname))
            elif fname in RESERVED_FIELD_NAMES:
                issues.append(reserved_field_error(fname))
        for fname in ((tschema or {}).get("required") or []):
            if not is_valid_name(fname):
                issues.append(invalid_name_error("field", fname))
            elif fname in RESERVED_FIELD_NAMES:
                issues.append(reserved_field_error(fname))

    # --- global [fields] type checks ---
    for fname, fdef in schema.get("fields", {}).items():
        ft = fdef.get("type")
        if ft is not None and ft not in valid_field_types:
            issues.append(f"[fields.{fname}]: unknown type '{ft}' (expected int, string, or datetime)")

    # --- [global_fields] type checks ---
    for fname, fdef in schema.get("global_fields", {}).items():
        ft = fdef.get("type")
        if ft is not None and ft not in valid_field_types:
            issues.append(f"[global_fields.{fname}]: unknown type '{ft}' (expected int, string, or datetime)")

    # --- [shared] type checks ---
    for fname, fdef in schema.get("shared", {}).items():
        ft = fdef.get("type")
        if ft is not None and ft not in valid_field_types:
            issues.append(f"[shared.{fname}]: unknown type '{ft}' (expected int, string, or datetime)")

    # --- per-type checks ---
    all_types = schema.get("type", {})
    for t in types_allowed:
        if t not in all_types:
            issues.append(f"Type '{t}' is in [types].allowed but has no [type.{t}] section")

    all_known_fields = set(schema.get("fields", {}).keys()) | set(schema.get("global_fields", {}).keys())

    for tname, tschema in all_types.items():
        type_fields = tschema.get("fields", {})

        # required fields must have a field definition
        for req in tschema.get("required", []):
            if req not in type_fields and req not in all_known_fields:
                issues.append(f"Type '{tname}': required field '{req}' has no [type.{tname}.fields.{req}] or [global_fields.{req}] definition")

        # per-type field checks
        for fname, fdef in type_fields.items():
            ft = fdef.get("type")
            if ft is not None and ft not in valid_field_types:
                issues.append(f"Type '{tname}': field '{fname}' has unknown type '{ft}' (expected int, string, or datetime)")

            parent = fdef.get("parent")
            if parent is not None and parent not in type_fields:
                issues.append(f"Type '{tname}': field '{fname}' parent='{parent}' but '{parent}' has no [type.{tname}.fields.{parent}] definition")

            use = fdef.get("use")
            if use is not None:
                parts = str(use).split(".", 1)
                if len(parts) != 2:
                    issues.append(f"Type '{tname}': field '{fname}' use='{use}' — expected format 'shared.NAME'")
                else:
                    shared_key = parts[1]
                    if shared_key not in schema.get("shared", {}):
                        issues.append(f"Type '{tname}': field '{fname}' references [shared.{shared_key}] which doesn't exist")

        # tags: check trigger fields exist
        for tag_field, tag_opts in tschema.get("tags", {}).items():
            if tag_field not in type_fields and tag_field not in all_known_fields:
                issues.append(f"Type '{tname}': tags section references field '{tag_field}' with no [type.{tname}.fields.{tag_field}] definition")

            # if options is a dict (parent-dependent), check the parent field
            if isinstance(tag_opts, dict):
                for parent_val, _ in tag_opts.items():
                    pass  # parent values are free-form, not checked

        # conditions: check when-fields exist
        for cond_field, cond_rule in tschema.get("conditions", {}).items():
            condition = cond_rule.get("when", {}) if isinstance(cond_rule, dict) else {}
            for when_field in condition:
                if when_field not in type_fields and when_field not in all_known_fields:
                    issues.append(f"Type '{tname}': condition on '{cond_field}' references field '{when_field}' with no definition")

        # derived fields: validate expressions
        for fname, fdef in type_fields.items():
            if not isinstance(fdef, dict):
                continue
            expr = fdef.get("derived")
            if not expr:
                continue
            if not isinstance(expr, str) or not expr.strip():
                issues.append(f"Type '{tname}': derived field '{fname}' has empty expression")
                continue
            uses_date = bool(re.search(r'\b(today|date|timedelta)\b', expr))
            tokens = re.findall(r'\b[a-z][a-z0-9_]*\b', expr, re.IGNORECASE)
            reserved = {"today", "date", "timedelta", "days"}
            replaced = expr
            for tok in tokens:
                if tok.lower() in reserved:
                    continue
                replaced = re.sub(rf'\b{re.escape(tok)}\b', '1', replaced)
            replaced = re.sub(r'\.days\b', '', replaced)
            date_re = re.compile(r'^(?:[\d\s.+\-*/()><=!e]|today|date|timedelta|\.days)+$', re.IGNORECASE)
            num_re = re.compile(r'^[\d\s\.\+\-\*\/\(\)e]+$')
            check_re = date_re if uses_date else num_re
            if not check_re.match(replaced):
                issues.append(f"Type '{tname}': derived field '{fname}' expression '{expr}' contains unsupported tokens or syntax")
            else:
                try:
                    test_expr = replaced
                    if uses_date:
                        test_expr = re.sub(r'\b(today|date)\b', '1', test_expr)
                        test_expr = test_expr.replace('timedelta', '1')
                    eval(test_expr, {"__builtins__": {}})  # noqa: S307
                except Exception as e:
                    issues.append(f"Type '{tname}': derived field '{fname}' expression syntax error: {e}")

    # ── global [fields] derived expressions ──
    for fname, fdef in schema.get("fields", {}).items():
        if not isinstance(fdef, dict):
            continue
        expr = fdef.get("derived")
        if not expr:
            continue
        if not isinstance(expr, str) or not expr.strip():
            issues.append(f"[fields.{fname}]: derived expression is empty")
            continue
        uses_date = bool(re.search(r'\b(today|date|timedelta)\b', expr))
        tokens = re.findall(r'\b[a-z][a-z0-9_]*\b', expr, re.IGNORECASE)
        reserved = {"today", "date", "timedelta", "days"}
        replaced = expr
        for tok in tokens:
            if tok.lower() in reserved:
                continue
            replaced = re.sub(rf'\b{re.escape(tok)}\b', '1', replaced)
        replaced = re.sub(r'\.days\b', '', replaced)
        date_re = re.compile(r'^(?:[\d\s.+\-*/()><=!e]|today|date|timedelta|\.days)+$', re.IGNORECASE)
        num_re = re.compile(r'^[\d\s\.\+\-\*\/\(\)e]+$')
        check_re = date_re if uses_date else num_re
        if not check_re.match(replaced):
            issues.append(f"[fields.{fname}]: derived expression '{expr}' contains unsupported tokens or syntax")
        else:
            try:
                test_expr = replaced
                if uses_date:
                    test_expr = re.sub(r'\b(today|date)\b', '1', test_expr)
                    test_expr = test_expr.replace('timedelta', '1')
                eval(test_expr, {"__builtins__": {}})  # noqa: S307
            except Exception as e:
                issues.append(f"[fields.{fname}]: derived expression syntax error: {e}")

    return issues


def lint_records(records, schema):
    """Validate all records. Returns set of log file paths containing errors.

    Demo-marked lines are skipped and reported as a count: seeded content is
    held to the starter schema, so it is expected to fail validation against a
    workspace schema that has since diverged.
    """
    total_errors   = 0
    total_warnings = 0
    total_checked  = 0
    type_counts    = {}
    error_files    = set()
    demo_skipped   = 0

    for line in records:
        if not line.strip():
            continue
        if _demo_record_is_demo(line):
            demo_skipped += 1
            continue
        total_checked += 1
        d, kv, note = parse_line(line)
        rtype = kv.get("type", "unknown")
        type_counts[rtype] = type_counts.get(rtype, 0) + 1
        anatomy_errors   = []
        anatomy_warnings = []

        if d == dt.date.min:
            anatomy_errors.append("ERROR: missing or malformed date")
        if "type" not in kv:
            anatomy_errors.append("ERROR: missing type field")
        if "tag" not in kv:
            anatomy_warnings.append("WARNING: no tag")
        if not note or not note.strip():
            anatomy_warnings.append("WARNING: no note")

        schema_problems = validate_record(schema, kv)

        has_issue = anatomy_errors or anatomy_warnings or schema_problems
        if has_issue:
            print(f"\n{'─' * 60}")
            print(line)
            for msg in anatomy_errors:
                print(f"  ✖ {msg}"); total_errors += 1
            for msg in schema_problems:
                print(f"  ✖ {msg}"); total_errors += 1
            for msg in anatomy_warnings:
                print(f"  ⚠ {msg}"); total_warnings += 1
            if d != dt.date.min:
                error_files.add(_resolve_record_path(line))

    # v2 conformance: a line that only parses through the v1 fallback is a
        # legacy line that must be migrated (`ptos --migrate-format`).
        try:
            _parse_v2(line)
        except ValueError:
            total_errors += 1
            print(f"\n{'─' * 60}")
            print(line)
            print("  ✖ legacy v1 line — migrate with `ptos --migrate-format`")
            error_files.add(_resolve_record_path(line))

    type_summary = "  ".join(f"{t}:{n}" for t, n in sorted(type_counts.items()))
    print(f"\nChecked {total_checked} record(s) across {len(type_counts)} type(s)  [{type_summary}]")
    if demo_skipped:
        print(f"  Skipped {demo_skipped} demo record line(s) (tag={DEMO_TAG})")

    for link_issue in check_dangling_links():
        total_errors += 1
        print(f"\n{'─' * 60}")
        print(link_issue.get("line", ""))
        print(f"  ✖ {link_issue['error']}: {link_issue['target']}")
        error_files.add(link_issue.get("filepath", ""))

    print()
    if total_errors == 0 and total_warnings == 0:
        print("✔ All records clean — no errors or warnings")
    else:
        if total_errors:   print(f"✖ {total_errors} error(s) found")
        if total_warnings: print(f"⚠ {total_warnings} warning(s) found")
    print()
    return error_files

def find_unterminated_tail_files():
    """Record files whose last byte is not a newline.

    PTOS writers always newline-terminate, so a file ending mid-line is the
    mark of an interrupted append — its fragment is isolated, never deleted,
    by ``append_line_fast`` — or a hand edit that stripped the final newline.
    Returns ``[(filepath, lineno_of_last_line), ...]`` for lint to flag.
    """
    found = []
    for fname in get_log_files():
        path = os.path.join(RECORDS_DIR, fname)
        try:
            with open(path, "rb") as f:
                f.seek(0, os.SEEK_END)
                if not f.tell():
                    continue
                f.seek(-1, os.SEEK_END)
                if f.read(1) == b"\n":
                    continue
        except OSError:
            continue
        last_lineno = 0
        try:
            with open(path, encoding="utf-8") as f:
                for last_lineno, _ in enumerate(f, 1):
                    pass
        except OSError:
            continue
        found.append((fname, last_lineno))
    return found


def lint_all_records():
    """Lint all records and return structured data for web UI.
    Returns dict with: clean, checked, error_count, warning_count, type_counts, errors, warnings
    Each error/warning includes filepath and lineno for linking to editor.
    """
    schema = get_schema()
    
    total_errors        = 0
    total_warnings      = 0
    total_quality_issues = 0
    total_checked  = 0
    type_counts    = {}
    errors_list    = []
    warnings_list  = []
    quality_list   = []
    demo_skipped   = 0

    for fname in get_log_files():
        path = os.path.join(RECORDS_DIR, fname)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            for lineno, raw_line in enumerate(f, 1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if _demo_record_is_demo(line):
                    demo_skipped += 1
                    continue
                total_checked += 1
                try:
                    d, kv, note = parse_line(line)
                except Exception:
                    errors_list.append({
                        "line": line,
                        "problems": ["cannot parse line"],
                        "filepath": fname,
                        "lineno": lineno
                    })
                    continue
                
                rtype = kv.get("type", "unknown")
                type_counts[rtype] = type_counts.get(rtype, 0) + 1
                line_errors    = []
                line_warnings  = []
                line_quality   = []
                
                if d == dt.date.min:
                    line_errors.append("missing or malformed date")
                if "type" not in kv:
                    line_errors.append("missing type field")
                if "tag" not in kv:
                    line_quality.append("no tag")
                if not note or not note.strip():
                    line_quality.append("no note")
                
                schema_problems = validate_record(schema, kv)
                line_errors.extend(schema_problems)
                try:
                    _parse_v2(line)
                except ValueError:
                    line_errors.append(
                        "legacy v1 line — migrate with `ptos --migrate-format`")

                if line_errors:
                    total_errors += len(line_errors)
                    errors_list.append({
                        "line": line,
                        "problems": line_errors,
                        "filepath": fname,
                        "lineno": lineno
                    })
                
                if line_warnings:
                    total_warnings += len(line_warnings)
                    warnings_list.append({
                        "line": line,
                        "problems": line_warnings,
                        "filepath": fname,
                        "lineno": lineno
                    })
                
                if line_quality:
                    total_quality_issues += len(line_quality)
                    quality_list.append({
                        "line": line,
                        "problems": line_quality,
                        "filepath": fname,
                        "lineno": lineno
                    })

    for fname, last_lineno in find_unterminated_tail_files():
        total_warnings += 1
        warnings_list.append({
            "line": "(end of file)",
            "problems": ["file does not end with a newline — leftover append fragment, isolated"],
            "filepath": fname,
            "lineno": last_lineno,
        })

    for link_issue in check_dangling_links():
        total_errors += 1
        errors_list.append({
            "line": link_issue.get("line", ""),
            "problems": [f"{link_issue['error']}: {link_issue['target']}"],
            "filepath": os.path.basename(link_issue.get("filepath", "")),
            "lineno": link_issue.get("lineno", 1),
        })

    return {
        "clean": total_errors == 0 and total_warnings == 0,
        "checked": total_checked,
        "error_count": total_errors,
        "warning_count": total_warnings,
        "quality_warning_count": total_quality_issues,
        "demo_skipped": demo_skipped,
        "type_counts": type_counts,
        "errors": errors_list,
        "warnings": warnings_list,
        "quality_warnings": quality_list,
    }


def _collect_option_map(schema):
    """Map each non-tag option value containing ``_`` to its spaced form.

    Feeds the config rewrite (`queries.toml`, `presets.toml`) so a reference to
    ``mutual_fund`` becomes ``mutual fund`` alongside the schema. Tag values and
    ``[type.*.tags.*.options]`` value-lists are deliberately excluded — a tag
    keeps its underscores.
    """
    m = {}

    def add(opts):
        if isinstance(opts, list):
            for v in opts:
                if isinstance(v, str) and "_" in v:
                    m[v] = v.replace("_", " ")
        elif isinstance(opts, dict):
            for k, v in opts.items():
                if isinstance(k, str) and "_" in k:
                    m[k] = k.replace("_", " ")
                add(v)

    for sdef in schema.get("shared", {}).values():
        if isinstance(sdef, dict):
            add(sdef.get("options"))
    for td in schema.get("type", {}).values():
        for fd in (td.get("fields") or {}).values():
            if "use" not in fd:
                add(fd.get("options"))
        for tf in (td.get("tags") or {}).values():
            opts = (tf or {}).get("options")
            if isinstance(opts, dict):
                for k in opts:
                    if isinstance(k, str) and "_" in k:
                        m[k] = k.replace("_", " ")
    for gdef in schema.get("global_fields", {}).values():
        if isinstance(gdef, dict):
            add(gdef.get("options"))
    return m


def _decode_schema_options(schema):
    """Decode ``_`` -> space in every non-tag option value, in place.

    Covers `[shared.*]`, `[global_fields.*]`, each `[type.*.fields.*]` (a list,
    or a parent-dependent dict), and the **keys** of a tag group
    (`[type.*.tags.*.options]`) — a key is itself a record field value. A tag
    group's value-lists are left untouched. Returns the number of values changed.
    """
    changed = 0

    def dec(opts):
        nonlocal changed
        if isinstance(opts, list):
            for i, v in enumerate(opts):
                if isinstance(v, str) and "_" in v:
                    opts[i] = v.replace("_", " ")
                    changed += 1
        elif isinstance(opts, dict):
            items = list(opts.items())
            opts.clear()
            for k, v in items:
                dec(v)
                nk = k.replace("_", " ") if isinstance(k, str) and "_" in k else k
                opts[nk] = v
                if nk != k:
                    changed += 1

    for sdef in schema.get("shared", {}).values():
        if isinstance(sdef, dict) and sdef.get("options") is not None:
            dec(sdef["options"])
    for td in schema.get("type", {}).values():
        for fd in (td.get("fields") or {}).values():
            if "use" not in fd and fd.get("options") is not None:
                dec(fd["options"])
        for tf in (td.get("tags") or {}).values():
            opts = (tf or {}).get("options")
            if isinstance(opts, dict):
                items = list(opts.items())
                opts.clear()
                for k, v in items:
                    nk = k.replace("_", " ") if isinstance(k, str) and "_" in k else k
                    opts[nk] = v
                    if nk != k:
                        changed += 1
    for gdef in schema.get("global_fields", {}).values():
        if isinstance(gdef, dict) and gdef.get("options") is not None:
            dec(gdef["options"])
    return changed


def _rewrite_option_refs(text, option_map):
    """Replace whole-token non-tag option values in a config string.

    A replacement that is the right-hand side of a filter operator is quoted
    (`result="not interested"`); a bare token is left unquoted (e.g. an item in
    an `exclude_results` list). Returns ``(new_text, changed)``.
    """
    changed = False
    for old in sorted(option_map, key=len, reverse=True):
        new = option_map[old]
        pattern = re.compile(r"(?<![\w])" + re.escape(old) + r"(?![\w])")
        if not pattern.search(text):
            continue
        def repl(match):
            if re.search(r"(?:=~|!~|!=|>=|<=|=|>|<|~)\s*$", text[:match.start()]):
                return '"' + new + '"'
            return new
        text = pattern.sub(repl, text)
        changed = True
    return text, changed


def _migrate_toml_refs(path, resource, option_map, dry_run):
    """Decode non-tag option values inside one config file. Returns change count.

    Every string is checked: an exact option value is swapped; any embedded
    reference (a `where`/`filters` expression) has whole-token values rewritten
    and re-quoted as needed. A `list` of values (e.g. `exclude_results`) is
    handled by the exact-match case on each item.
    """
    if not os.path.exists(path):
        return 0
    import tomli_w
    with file_lock(path):
        try:
            with open(path, "rb") as f:
                data = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError):
            return 0
        count = [0]

        def walk(node):
            if isinstance(node, dict):
                return {k: walk(v) for k, v in node.items()}
            if isinstance(node, list):
                return [walk(v) for v in node]
            if isinstance(node, str):
                if node in option_map:
                    count[0] += 1
                    return option_map[node]
                new, hit = _rewrite_option_refs(node, option_map)
                if hit:
                    count[0] += 1
                    return new
            return node

        new_data = walk(data)
        if count[0] and not dry_run:
            with AtomicWrite(path, resource) as w:
                tomli_w.dump(new_data, w.stream)
    return count[0]


def migrate_record_format(dry_run=False):
    """Rewrite every record line to the v2 grammar (date, type=, quoted values,
    note= last) and decode ``_`` -> space in every non-tag option value.

    Walks ``records/`` including log-group subdirectories. Each line is parsed
    (v2 first, then the v1 fallback) and rebuilt with build_record_line; a line
    already canonical is left byte-identical. Blank lines and ``#`` comments are
    preserved. A line that cannot be rebuilt (e.g. an empty value, which v2
    refuses) is reported and left untouched for manual fixing.

    Any non-token value keeps its spaces: the v1 writer encoded spaces as ``_``,
    so every schema field value (free text **and** option values) is decoded back
    (``_`` -> space) here and re-quoted by build_record_line. Token fields
    (``type``/``tag``/``id``/``links``) and unknown fields are left untouched —
    the decode is lossy for a literal underscore in free text (e.g. an email),
    which is intended.

    The same decode is applied to the schema's option values and to config
    references (`queries.toml`, `presets.toml`), so a query filter pointing at
    ``mutual_fund`` follows the value it names.

    With dry_run=True nothing is written. Returns a summary dict:
    ``{files, lines, changed, errors, schema_changed, config_changed}``.
    """
    summary = {"files": 0, "lines": 0, "changed": 0, "errors": [],
               "schema_changed": 0, "config_changed": 0}
    schema = get_schema()
    option_map = _collect_option_map(schema)
    if option_map:
        new_schema = copy.deepcopy(schema)
        summary["schema_changed"] = _decode_schema_options(new_schema)
        if summary["schema_changed"] and not dry_run:
            _save_schema(new_schema)
        summary["config_changed"] = (
            _migrate_toml_refs(QUERIES_PATH, "queries", option_map, dry_run)
            + _migrate_toml_refs(PRESETS_PATH, "presets", option_map, dry_run)
            + _migrate_toml_refs(CONFIG_PATH, "config", option_map, dry_run))
    if not os.path.isdir(RECORDS_DIR):
        if not dry_run:
            _invalidate_all()
            rebaseline_external_watch()
        return summary
    for dirpath, _dirs, files in os.walk(RECORDS_DIR):
        for fname in files:
            if not fname.endswith(".log"):
                continue
            path = os.path.join(dirpath, fname)
            summary["files"] += 1
            try:
                with file_lock(path):
                    with open(path, encoding="utf-8") as f:
                        lines = f.readlines()
                    out = []
                    file_changed = 0
                    for raw in lines:
                        stripped = raw.rstrip("\r\n")
                        if not stripped.strip() or stripped.lstrip().startswith("#"):
                            out.append(raw)
                            continue
                        summary["lines"] += 1
                        try:
                            d, kv, note = parse_line(stripped)
                            rtype = kv.get("type")
                            if rtype:
                                known = set(filter_fields_for_type(rtype, schema))
                                for k, v in kv.items():
                                    if k in known and not is_token_field(schema, rtype, k):
                                        if isinstance(v, str) and "_" in v:
                                            kv[k] = v.replace("_", " ")
                                        elif isinstance(v, list):
                                            kv[k] = [x.replace("_", " ")
                                                     if isinstance(x, str) and "_" in x
                                                     else x for x in v]
                            new = build_record_line(d, kv, note or None)
                        except Exception as e:
                            summary["errors"].append((path, f"{stripped!r}: {e}"))
                            out.append(raw)
                            continue
                        if new != stripped:
                            file_changed += 1
                        out.append(new + "\n")
                    if file_changed:
                        summary["changed"] += file_changed
                        if not dry_run:
                            atomic_write(path, "".join(out))
            except OSError as e:
                summary["errors"].append((path, str(e)))
                continue
    if not dry_run:
        _invalidate_all()
        rebaseline_external_watch()
    return summary

# --------------------------------------------------
# Analysis  —  group + pivot return data, render separately
# --------------------------------------------------

def group_results(results, fields, sum_field=None):
    """Return (counts, sums, has_numeric) keyed by tuple of field values.
    sum_field: if given, sum this specific field instead of the first numeric field found.
    """
    counts     = {}
    sums       = {}
    has_amount = False
    for line in results:
        d, kv, _ = parse_line(line)
        key_parts = []
        for field in fields:
            if field == "day": key_parts.append(d.strftime("%Y-%m-%d"))
            elif field == "month": key_parts.append(d.strftime("%Y-%m"))
            elif field == "year": key_parts.append(str(d.year))
            else: key_parts.append(str(kv.get(field, "-")))
        key    = tuple(key_parts)
        amount = numeric_value_for(kv, sum_field) if sum_field else numeric_value(kv)
        counts[key] = counts.get(key, 0) + 1
        if amount is not None:
            sums[key]  = sums.get(key, 0) + amount
            has_amount = True
    return counts, sums, has_amount

def pivot_results(results, row_field, col_field, count_mode=False, sort_col=None, sum_field=None):
    """Return pivot table as (table_dict, sorted_cols, row_order).
    sum_field: if given, sum this specific field instead of the first numeric field found.
    """
    table = {}
    cols  = set()

    def resolve_vals(d, kv, field):
        if field == "month": return [d.strftime("%Y-%m")]
        if field == "year":  return [str(d.year)]
        if field in kv:      return kv[field] if isinstance(kv[field], list) else [kv[field]]
        return None

    for line in results:
        d, kv, _ = parse_line(line)
        row_vals = resolve_vals(d, kv, row_field)
        col_vals = resolve_vals(d, kv, col_field)
        if row_vals is None or col_vals is None:
            continue
        amount = numeric_value_for(kv, sum_field) if sum_field else numeric_value(kv)
        for row in row_vals:
            for col in col_vals:
                cols.add(col)
                table.setdefault(row, {})
                table[row][col] = table[row].get(col, 0)
                if count_mode or amount is None:
                    table[row][col] += 1
                else:
                    table[row][col] += int(amount)

    cols     = sorted(cols)
    row_tots = {row: sum(table[row].get(c, 0) for c in cols) for row in table}

    if sort_col and sort_col in cols:
        rows = sorted(table, key=lambda r: table[r].get(sort_col, 0), reverse=True)
    else:
        rows = sorted(row_tots, key=row_tots.get, reverse=True)

    return table, cols, rows

def render_group(counts, sums, has_amount, fields):
    """Print a grouped count/summary table to stdout.
    CLI-only. has_amount controls whether a total column is shown."""
    label_fn = lambda key: "  ".join(str(k) for k in key) if isinstance(key, tuple) else str(key)

    if has_amount:
        # show count and sum together
        col_w = 7
        print(f"{'':20} {'count':>{col_w}}  {'total':>14}")
        print("-" * 46)
        grand_count = 0
        grand_sum   = 0
        for key in sorted(counts):
            label       = label_fn(key)
            cnt         = counts[key]
            s           = sums.get(key, 0)
            grand_count += cnt
            grand_sum   += s
            print(f"{label:<20} {cnt:>{col_w}}  {fmt(s):>14}")
        print("-" * 46)
        print(f"{'Total':<20} {grand_count:>{col_w}}  {fmt(grand_sum):>14}")
    else:
        grand = 0
        for key in sorted(counts):
            grand += counts[key]
            print(f"{label_fn(key):<20} {counts[key]}")
        print("-" * 40)
        print(f"{'Total':<20} {grand}")

def render_pivot(table, cols, rows, row_field):
    """Print a pivot/cross-tab table to stdout. CLI-only."""
    width = 12
    header = f"{_disp(row_field):15}"
    for c in cols:
        header += f"{str(c):>{width}}"
    header += f"{'Total':>{width}}"
    print()
    print(header)
    print("-" * len(header))

    col_totals = {c: 0 for c in cols}
    grand      = 0
    for row in rows:
        row_total = 0
        line      = f"{str(row):15}"
        for c in cols:
            val = table[row].get(c, 0)
            line += f"{val:>{width}}"
            row_total      += val
            col_totals[c]  += val
        line  += f"{row_total:>{width}}"
        grand += row_total
        print(line)

    print("-" * len(header))
    total_line = f"{'Total':15}"
    for c in cols:
        total_line += f"{col_totals[c]:>{width}}"
    total_line += f"{grand:>{width}}"
    print(total_line)
    print()

def render_summary(results, start, end, time_label, filters, total, sum_field=None):
    """Print a query summary header to stdout. CLI-only."""
    count = len(results)
    rows  = [("Time range", f"{start} to {end} ({time_label})")]
    if results:
        rows.append(("Data span", f"{results[0].split()[0]} to {results[-1].split()[0]}"))
    rows.append(("Records", count))
    if filters:
        rows.append(("Filters", " ".join(filters)))
    if total > 0:
        total_label = f"Total ({sum_field})" if sum_field else "Total"
        avg_label   = f"Average ({sum_field})" if sum_field else "Average"
        rows.append((total_label, fmt(total)))
        rows.append((avg_label,   fmt_avg(total / count)))
    width = max(len(r[0]) for r in rows)
    print()
    print("-" * 50)
    for label, value in rows:
        print(f"{label:<{width}} : {value}")
    print("-" * 50)

# --------------------------------------------------
# Dashboard engine
# --------------------------------------------------

def _run_base_query(name, queries, start, end, cycles, sum_field=None):
    """Run a named base query. Returns (count, total_sum).
    sum_field controls which field is summed; None defaults to amount."""
    q = queries[name]
    where = q.get("where", "") if isinstance(q, dict) else ""
    if not isinstance(where, str):
        sys.exit(f"Query '{name}': 'where' must be a string, got {type(where).__name__}")
    filters = [where] if where.strip() else []
    results, total = scan_records(start, end, filters, None, sum_field=sum_field,
                                  include_demo=include_demo_records())
    return len(results), total

def _run_base_query_lines(name, queries, start, end, cycles, return_parsed=False):
    """Run a named base query. Returns (raw_lines, total_sum).
    Unlike _run_base_query, returns full raw log lines for post-processing.
    With return_parsed=True returns (raw_lines, total_sum, parsed) where parsed
    holds the (date, kv, note) triple per matching line, aligned with
    raw_lines — so a weighted-avg or max/min metric never re-parses what the
    shared ``_parsed_file`` scan already parsed.
    """
    q = queries[name]
    where = q.get("where", "") if isinstance(q, dict) else ""
    if not isinstance(where, str):
        sys.exit(f"Query '{name}': 'where' must be a string, got {type(where).__name__}")
    filters = [where] if where.strip() else []
    out = scan_records(start, end, filters, None,
                       include_demo=include_demo_records(),
                       return_parsed=return_parsed)
    if return_parsed:
        if len(out) == 3:
            return out
        # A mocked/older scan_records ignores return_parsed and returns 2 —
        # keep the 3-tuple contract and let _metric_kvs re-parse the lines.
        lines, total = out
        return lines, total, []
    return out[:2]

def _metric_kvs(lines, parsed):
    """Yield per-line kv dicts for a metric's post-processing pass.

    Prefers the parsed rows returned alongside scan_records (aligned with
    ``lines``), and falls back to re-parsing the raw lines — which is what a
    mocked ``scan_records`` leaves behind.
    """
    if parsed:
        for _d, kv, _note in parsed:
            yield kv
        return
    for line in lines:
        p = safe_parse_line(line)
        if p:
            yield p[1]

def run_metric(name, queries, start, end, cycles, color="", reset=""):
    """Compute and print a named metric. Returns True if found, False if not.

    Metric types (defined under [metrics] in queries.toml):
      sum     — sum of a field across matching records
      avg     — average (simple or weighted)
      ratio   — percentage of two sub-metrics
      max/min — extreme values across matching records
      derived — arithmetic expression referencing other metrics"""
    def _lbl(n):
        label = f"{_disp(n):<24}"
        return f"{color}{label}{reset}" if color else label
    metrics = queries.get("metrics", {})
    if name not in metrics:
        return False
    m = metrics[name]

    if "ratio" in m:
        def _resolve_ratio_operand(op, queries, start, end, cycles):
            """Return (count, total) for op — resolving as metric or base query."""
            metrics = queries.get("metrics", {})
            if op in metrics:
                dep = metrics[op]
                if "sum" in dep:
                    return _run_base_query(dep["sum"], queries, start, end, cycles,
                                          sum_field=dep.get("field"))
                elif "avg" in dep:
                    return _run_base_query(dep["avg"], queries, start, end, cycles)
                elif "ratio" in dep:
                    dq1, dq2 = dep["ratio"]
                    dc1, _ = _resolve_ratio_operand(dq1, queries, start, end, cycles)
                    dc2, _ = _resolve_ratio_operand(dq2, queries, start, end, cycles)
                    return dc1, dc2
            return _run_base_query(op, queries, start, end, cycles)

        q1, q2 = m["ratio"]
        c1, t1 = _resolve_ratio_operand(q1, queries, start, end, cycles)
        c2, t2 = _resolve_ratio_operand(q2, queries, start, end, cycles)
        # use totals (sums) when operands are sum metrics, else counts
        v1 = t1 if t1 else c1
        v2 = t2 if t2 else c2
        if v2 == 0:
            print(f"{_lbl(name)} no data")
        else:
            print(f"{_lbl(name)} {(v1/v2)*100:.1f}%  ({v1}/{v2})")
        return True

    if "avg" in m:
        unit_field   = m.get("unit_field")
        unit_weights = m.get("unit_weights")
        if unit_field and unit_weights:
            # weighted average: divide total by sum of per-record unit weights
            lines, total, parsed = _run_base_query_lines(m["avg"], queries, start, end, cycles,
                                                         return_parsed=True)
            if not lines:
                print(f"{_lbl(name)} no data")
                return True
            units = 0
            for kv in _metric_kvs(lines, parsed):
                val = kv.get(unit_field, "")
                if isinstance(val, list):
                    val = val[0]
                units += unit_weights.get(val, 1)
            print(f"{_lbl(name)} {fmt_avg(total / units)}")
        else:
            count, total = _run_base_query(m["avg"], queries, start, end, cycles)
            if count == 0:
                print(f"{_lbl(name)} no data")
            else:
                print(f"{_lbl(name)} {fmt_avg(total / count)}")
        return True

    if "sum" in m:
        sum_field = m.get("field")
        _, total = _run_base_query(m["sum"], queries, start, end, cycles, sum_field=sum_field)
        print(f"{_lbl(name)} {fmt(total)}")
        return True

    if "max" in m or "min" in m:
        key      = "max" if "max" in m else "min"
        lines, _, parsed = _run_base_query_lines(m[key], queries, start, end, cycles,
                                                 return_parsed=True)
        if not lines:
            print(f"{_lbl(name)} no data")
            return True
        values = []
        for kv in _metric_kvs(lines, parsed):
            v = numeric_value(kv)
            if v is not None:
                values.append(v)
        if not values:
            print(f"{_lbl(name)} no data")
        else:
            result = max(values) if key == "max" else min(values)
            print(f"{_lbl(name)} {fmt(result)}")
        return True

    if "derived" in m:
        # Evaluate arithmetic expression referencing other metric names
        # or base queries.
        # e.g.  derived = "income - (expense + investment)"
        expr = m["derived"]
        tokens = re.findall(r'[a-z][a-z0-9_]*', expr)
        resolved = {}
        for token in tokens:
            if token in metrics and token not in resolved:
                # temporarily capture stdout by running the metric and reading raw value
                dep_m = metrics[token]
                
                # Use the dependency metric's own time window, not the parent's
                dep_time = dep_m.get("time", "tm")  # default to "tm" if not specified
                dep_start, dep_end = resolve_time(dep_time, cycles)
                
                if "sum" in dep_m:
                    _, val = _run_base_query(dep_m["sum"], queries, dep_start, dep_end, cycles,
                                            sum_field=dep_m.get("field"))
                elif "ratio" in dep_m:
                    def _res_derived(op):
                        if op in metrics:
                            dm = metrics[op]
                            # Use the sub-metric's own time
                            dm_time = dm.get("time", "tm")
                            dm_start, dm_end = resolve_time(dm_time)
                            if "sum" in dm:
                                _, t = _run_base_query(dm["sum"], queries, dm_start, dm_end, cycles,
                                                       sum_field=dm.get("field"))
                                return t
                        c, _ = _run_base_query(op, queries, start, end, cycles)
                        return c
                    dc1 = _res_derived(dep_m["ratio"][0])
                    dc2 = _res_derived(dep_m["ratio"][1])
                    val = (dc1 / dc2 * 100) if dc2 else 0
                elif "avg" in dep_m:
                    cnt, total = _run_base_query(dep_m["avg"], queries, dep_start, dep_end, cycles)
                    val = (total / cnt) if cnt else 0
                elif "max" in dep_m or "min" in dep_m:
                    key2 = "max" if "max" in dep_m else "min"
                    dep_lines, _ = _run_base_query_lines(dep_m[key2], queries, dep_start, dep_end, cycles)
                    dep_vals = [numeric_value(parse_line(l)[1]) for l in dep_lines]
                    dep_vals = [v for v in dep_vals if v is not None]
                    val = (max(dep_vals) if key2 == "max" else min(dep_vals)) if dep_vals else 0
                else:
                    val = 0
                resolved[token] = val
            elif token in queries and token not in resolved:
                # resolve as base query — use its own time window
                q = queries[token]
                query_name = token
                if isinstance(q, dict) and "alias" in q:
                    target = q["alias"]
                    if target in queries:
                        query_name = target
                q_resolved = queries.get(query_name, {})
                
                # Use query's own time if specified
                q_time = q_resolved.get("time", "tm") if isinstance(q_resolved, dict) else "tm"
                q_start, q_end = resolve_time(q_time, cycles)
                
                if isinstance(q_resolved, dict) and "where" in q_resolved:
                    _, val = _run_base_query(query_name, queries, q_start, q_end, cycles)
                    resolved[token] = val
                else:
                    resolved[token] = 0
        
        # Add special tokens for date/day arithmetic
        import calendar as _cal
        now = dt.date.today()
        month_days = _cal.monthrange(now.year, now.month)[1]
        month_day = now.day
        
        # Try to use first configured cycle
        cycle_start_day = None
        for _name, day in cycles.items():
            cycle_start_day = day
            break
        
        if cycle_start_day:
            if now.day >= cycle_start_day:
                cycle_start = dt.date(now.year, now.month, cycle_start_day)
            else:
                prev = now.replace(day=1) - dt.timedelta(days=1)
                cycle_start = dt.date(prev.year, prev.month, cycle_start_day)
            next_month = cycle_start.replace(day=28) + dt.timedelta(days=4)
            next_cycle_start = next_month.replace(day=cycle_start_day)
            cycle_end = next_cycle_start - dt.timedelta(days=1)
            cycle_days = (cycle_end - cycle_start).days + 1
            cycle_day = (now - cycle_start).days + 1
        else:
            cycle_days = month_days
            cycle_day = month_day
        
        resolved['cycle_day'] = cycle_day
        resolved['cycle_days'] = cycle_days
        resolved['month_day'] = month_day
        resolved['month_days'] = month_days
        
        eval_expr = expr
        for token, val in resolved.items():
            eval_expr = re.sub(rf'\b{token}\b', str(val), eval_expr)
        if not re.match(r'^[\d\s\.+\-*/()e]+$', eval_expr):
            print(f"{_lbl(name)} unsafe: [{eval_expr!r}]")
            return True
        try:
            result = float(eval(eval_expr))  # noqa: S307
            formatted = fmt(int(result)) if result == int(result) else fmt_avg(result)
            print(f"{_lbl(name)} {formatted}")
        except ZeroDivisionError:
            print(f"{_lbl(name)} no data")
        except Exception as e:
            print(f"{_lbl(name)} error: {e}")
        return True

    return False

def run_dashboard(name, queries, start, end, cycles):
    _ANSI = {"accent": "\033[94m", "warn": "\033[93m", "success": "\033[92m", "error": "\033[91m",
             "purple": "\033[95m", "teal": "\033[96m", "rose": "\033[35;1m", "slate": "\033[90m"}
    _RESET = "\033[0m"
    _BOLD  = "\033[1m"
    dashboards = queries.get("dashboards", {})
    if name not in dashboards:
        return False
    try:
        cfg = get_config()
        highlight_map = cfg.get("dashboard", {}).get("highlights", {}).get(name, {})
    except Exception:
        highlight_map = {}
    print(f"\nDashboard: {_disp(name)}")
    print(f"Period:    {start} to {end}")
    print("-" * 40)
    dashdef = dashboards[name]
    group_defs = dashdef.get("groups") or {}
    has_groups = bool(group_defs)
    unlabel = (dashdef.get("ungrouped_label") or "").strip() or None
    ordered = []
    if has_groups:
        grouped = set()
        for gname, gitems in group_defs.items():
            if isinstance(gitems, str):
                gitems = [gitems]
            for item in gitems:
                grouped.add(item)
        for item in dashdef.get("metrics", []):
            if item not in grouped:
                ordered.append((unlabel, item))
        for gname, gitems in group_defs.items():
            if isinstance(gitems, str):
                gitems = [gitems]
            for item in gitems:
                ordered.append((gname, item))
    else:
        ordered = [(unlabel, item) for item in dashdef.get("metrics", [])]
    prev_group = None
    first = True
    for gname, item in ordered:
        if gname != prev_group and (has_groups or unlabel):
            if not first:
                print()
            if gname:
                print(_BOLD + gname + _RESET)
            first = False
            prev_group = gname
        color = _ANSI.get(highlight_map.get(item, ""), "")
        reset = _RESET if color else ""
        if run_metric(item, queries, start, end, cycles, color=color, reset=reset):
            continue
        if item in queries:
            count, total = _run_base_query(item, queries, start, end, cycles)
            suffix = f"  ({fmt(total)})" if total > 0 else ""
            label = f"{_disp(item):<24}"
            if color:
                label = f"{color}{_BOLD}{label}{reset}"
            print(f"{label} {count}{suffix}")
    print()
    return True

# --------------------------------------------------
# Field discovery
# --------------------------------------------------

def show_fields(results):
    """Analyze records and print all discovered fields grouped by type.
    Flags recommended dimension fields and suggests group/pivot commands.
    CLI-only."""
    bad = non_dimension_fields()
    types = {}
    for line in results:
        d, kv, _ = parse_line(line)
        rtype = kv.get("type", "unknown")
        types.setdefault(rtype, {"fields": {}, "counts": {}})
        for k, v in kv.items():
            types[rtype]["fields"].setdefault(k, set())
            types[rtype]["counts"][k] = types[rtype]["counts"].get(k, 0) + 1
            vals = v if isinstance(v, list) else [v]
            for item in vals:
                if len(types[rtype]["fields"][k]) < 5:
                    types[rtype]["fields"][k].add(str(item))

    pivot_pairs = get_config().get("discovery", {}).get("pivot_pairs", [])

    suggested_groups  = []
    suggested_pivots  = []

    print("\nFields by record type\n")
    for rtype in sorted(types):
        print(f"[{rtype}]\n")
        fields = types[rtype]["fields"]
        counts = types[rtype]["counts"]
        good   = []
        for field in sorted(fields):
            unique = len(fields[field])
            total  = counts[field]
            ratio  = unique / total if total else 1
            is_dim = field not in bad and not field.endswith("_id") and ratio < 0.4
            star   = "★ " if is_dim else "  "
            if is_dim:
                good.append(field)
            print(f"{star}{_disp(field):12} {', '.join(str(v) for v in sorted(fields[field]))}")
        print()
        for f in good[:3]:
            suggested_groups.append(f"ptos -y {rtype} -G {f}")
        for a, b in pivot_pairs:
            if a in good and b in good:
                suggested_pivots.append(f"ptos -y {rtype} -v {a} {b}")

    print("★ = recommended dimension\n")
    if suggested_groups:
        print("Suggested group commands\n")
        for cmd in suggested_groups[:6]: print(cmd)
        print()
    if suggested_pivots:
        print("Suggested pivot commands\n")
        for cmd in suggested_pivots: print(cmd)
        print()

# --------------------------------------------------
# Interactive prompts
# --------------------------------------------------

def choose_from_list(prompt, options, default=None):
    while True:
        print(f"\n{prompt}")
        for i, opt in enumerate(options, 1):
            marker = "   ← default" if opt == default else ""
            print(f"{i}) {opt}{marker}")
        choice = input("\nEnter number: ").strip()
        if not choice and default in options:
            return default
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            return options[int(choice) - 1]

def choose_from_list_optional(prompt, options, default=None):
    """Like choose_from_list but Enter with no input skips (returns empty string).
    When default is provided and valid, Enter accepts it instead of skipping."""
    print(f"\n{prompt} (Enter to skip):")
    for i, opt in enumerate(options, 1):
        print(f"  {i}) {opt}")
    while True:
        raw = input("> ").strip()
        if not raw:
            return default if default in options else ""
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        if raw in options:
            return raw
        print(f"  Enter a number 1–{len(options)} or press Enter to skip.")

def input_text(prompt, default=None):
    while True:
        suffix = f" [{default}]" if default else ""
        val = input(f"\n{prompt}{suffix}: ").strip()
        if not val and default is not None:
            return default
        if val:
            return val

def input_int(prompt, default=None):
    while True:
        suffix = f" [{default}]" if default else ""
        val = input(f"\n{prompt}{suffix}: ").strip()
        if not val and default is not None:
            return str(default)
        if val.isdigit():
            return val

def input_date():
    default = today().isoformat()
    while True:
        val = input(f"\nDate [{default}]: ").strip()
        if not val:
            return default
        try:
            parse_date(val)
            return val
        except ValueError:
            print("Invalid date format (YYYY-MM-DD)")

def input_tags(allowed_tags):
    """Show tag options once. Accept numbers (space/comma separated), custom text, or Enter to skip.
    Returns (selected_tags, new_tags) where new_tags are not in allowed_tags.
    """
    if not allowed_tags:
        # no schema tags — just prompt for free text
        val = input("\nTags (comma separated, or Enter to skip): ").strip()
        if not val:
            return [], []
        tags = [normalize_field_value(t) for t in val.split(",") if t.strip()]
        return tags, tags  # all are new when no schema tags exist

    print("\nTag options (pick numbers, add custom, or Enter to skip):")
    for i, t in enumerate(allowed_tags, 1):
        print(f"  {i}) {t}")
    print("  Enter numbers separated by spaces/commas, custom words, or mix")
    print("  Example: 1 3 or auto,bus or 1 petrol or quick delivery (becomes quick_delivery)")

    val = input("\nTags: ").strip()
    if not val:
        return [], []

    tags = []
    # if input contains commas, treat as comma-separated (spaces within = underscores)
    # otherwise treat as space-separated tokens (numbers or single words)
    if "," in val:
        parts = val.split(",")
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if part.isdigit():
                i = int(part)
                if 1 <= i <= len(allowed_tags):
                    t = allowed_tags[i - 1]
                    if t not in tags:
                        tags.append(t)
            else:
                tokens = part.split()
                if tokens and all(tok.isdigit() for tok in tokens):
                    for tok in tokens:
                        i = int(tok)
                        if 1 <= i <= len(allowed_tags):
                            t = allowed_tags[i - 1]
                            if t not in tags:
                                tags.append(t)
                else:
                    match = next((t for t in allowed_tags if t.lower() == part.lower()), None)
                    t = match if match else normalize_field_value(part)
                    if t not in tags:
                        tags.append(t)
    else:
        # separate numeric tokens (schema picks) from word tokens (custom tag)
        tokens     = val.split()
        num_tokens = [tok for tok in tokens if tok.isdigit()]
        word_tokens = [tok for tok in tokens if not tok.isdigit()]

        # numeric picks
        for tok in num_tokens:
            i = int(tok)
            if 1 <= i <= len(allowed_tags):
                t = allowed_tags[i - 1]
                if t not in tags:
                    tags.append(t)

        # word tokens: check if it's a single known tag, otherwise join as one custom tag
        if word_tokens:
            joined = "_".join(word_tokens)
            # try matching the joined form or a single word against allowed list
            match = next((t for t in allowed_tags
                          if t.lower() == joined.lower()), None)
            if not match and len(word_tokens) == 1:
                match = next((t for t in allowed_tags
                              if t.lower() == word_tokens[0].lower()), None)
            t = match if match else joined
            if t not in tags:
                tags.append(t)

    new_tags = [t for t in tags if t not in allowed_tags]
    return tags, new_tags

# --------------------------------------------------
# Schema interpreter  (field resolution for interactive add)
# --------------------------------------------------

def resolve_options(schema, type_schema, field):
    """
    Return the options list for a field, resolving shared references
    and parent-independent flat lists.  Returns None for free-text fields.
    """
    field_def = type_schema.get("fields", {}).get(field, {})

    # shared reference  →  use = "shared.X"
    if "use" in field_def:
        ref  = field_def["use"]              # e.g. "shared.source"
        key  = ref.split(".", 1)[1]          # e.g. "source"
        shared_def = schema.get("shared", {}).get(key, {})
        opts = shared_def.get("options")
        return opts if isinstance(opts, list) else None

    opts = field_def.get("options")

    # flat list
    if isinstance(opts, list):
        return opts

    # parent-dependent — caller must use resolve_options_for_value
    if isinstance(opts, dict):
        return None

    return None

def resolve_options_for_value(type_schema, field, parent_value):
    """
    Return the options list for a parent-dependent field given the
    parent's current value.  e.g. category options when domain=self.
    """
    field_def = type_schema.get("fields", {}).get(field, {})
    opts      = field_def.get("options", {})
    if isinstance(opts, dict):
        return opts.get(parent_value, [])
    return []


def _save_schema(schema):
    """Save schema to config/schema.toml using tomli-w with atomic write."""
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    toml_path = os.path.join(CONFIG_DIR, "schema.toml")
    with AtomicWrite(toml_path, "schema") as w:
        tomli_w.dump(schema, w.stream)


def add_type(name, required=None):
    """Add a new record type to schema.toml. sys.exit on invalid name or
    a schema that would fail validate_schema_structure for the new type."""
    name = name.strip()
    if not name:
        sys.exit("Error: Type name cannot be empty.")
    if not is_valid_name(name):
        sys.exit("Error: " + invalid_name_error("type", name))

    schema = get_schema()
    types_allowed = schema.setdefault("types", {}).setdefault("allowed", [])
    if name in types_allowed:
        sys.exit(f"Error: Type '{name}' already exists.")

    req = [r.strip() for r in (required or []) if r.strip()]
    for r in req:
        if r in RESERVED_FIELD_NAMES:
            sys.exit("Error: " + reserved_field_error(r))
    types_allowed.append(name)
    type_entry = {"required": req}
    global_fields = schema.setdefault("global_fields", {})
    type_fields = type_entry.setdefault("fields", {})
    for r in req:
        if r in global_fields or r in type_fields:
            continue
        type_fields[r] = {"type": "string"}
    schema.setdefault("type", {})[name] = type_entry

    issues = validate_schema_structure(schema)
    new_issues = [i for i in issues if f"'{name}'" in i]
    if new_issues:
        sys.exit("Schema would be invalid:\n  " + "\n".join(f"  {i}" for i in new_issues))
    _save_schema(schema)
    print(f"Added type '{name}' (required: {', '.join(req) if req else 'none'}).")


def add_type_field(type_name, field_name, field_type="string", options=None, use=None):
    """Add a field to a record type in schema.toml.
    options is an optional flat list of valid values.
    use is an optional shared reference (e.g. "shared.source").
    sys.exit on invalid input or a schema that would fail validation for the type."""
    valid = {"int", "string", "datetime", "bool"}
    if field_type not in valid:
        sys.exit("Error: Unknown field type '%s' (expected %s)."
                 % (field_type, ", ".join(sorted(valid))))
    type_name = type_name.strip()
    field_name = field_name.strip()
    if not field_name or not is_valid_name(field_name):
        sys.exit("Error: " + invalid_name_error("field", field_name))
    if field_name in RESERVED_FIELD_NAMES:
        sys.exit("Error: " + reserved_field_error(field_name))

    schema = get_schema()
    if type_name not in schema.setdefault("type", {}):
        sys.exit(f"Error: Type '{type_name}' not found.")
    fields = schema["type"][type_name].setdefault("fields", {})
    if field_name in fields:
        sys.exit(f"Error: Type '{type_name}' already has field '{field_name}'.")

    field_def = {"type": field_type}
    if use:
        field_def["use"] = use
    elif options:
        field_def["options"] = list(options)
    fields[field_name] = field_def

    issues = validate_schema_structure(schema)
    new_issues = [i for i in issues if f"'{type_name}'" in i]
    if new_issues:
        sys.exit("Schema would be invalid:\n  " + "\n".join(f"  {i}" for i in new_issues))
    _save_schema(schema)
    print(f"Added field '{field_name}' (type={field_type}) to type '{type_name}'.")


def remove_type(name):
    """Remove a record type and its definition from schema.toml.
    sys.exit if the type doesn't exist or removal would break the schema."""
    name = name.strip()
    schema = get_schema()
    types_allowed = schema.setdefault("types", {}).setdefault("allowed", [])
    if name not in types_allowed:
        sys.exit(f"Error: Type '{name}' not found.")

    types_allowed.remove(name)
    schema.setdefault("type", {}).pop(name, None)

    issues = validate_schema_structure(schema)
    if issues:
        sys.exit("Schema would be invalid:\n  " + "\n".join(f"  {i}" for i in issues))
    _save_schema(schema)
    recs = find_records_with_location([f"type={name}"])
    if recs:
        ids_count = sum(1 for _, _, raw in recs if parse_line(raw)[1].get("id"))
        print(f"{len(recs)} existing records use type '{name}' "
              f"(id set on {ids_count} of them); they are not modified but "
              "will fail schema validation from now on.")
    print(f"Removed type '{name}'.")


def rename_type(old_name, new_name):
    """Rename a record type in schema.toml. sys.exit on invalid input,
    if the old name doesn't exist, or the new name is already taken."""
    old_name = old_name.strip()
    new_name = new_name.strip()
    if not new_name:
        sys.exit("Error: Type name cannot be empty.")
    if not re.match(r"^[a-z][a-z0-9_]*$", new_name):
        sys.exit("Error: Invalid type name '%s' — use lowercase letters, digits, underscores." % new_name)

    schema = get_schema()
    types_allowed = schema.setdefault("types", {}).setdefault("allowed", [])
    if old_name not in types_allowed:
        sys.exit(f"Error: Type '{old_name}' not found.")
    if new_name in types_allowed:
        sys.exit(f"Error: Type '{new_name}' already exists.")

    idx = types_allowed.index(old_name)
    types_allowed[idx] = new_name
    type_def = schema.setdefault("type", {}).pop(old_name, {})
    schema["type"][new_name] = type_def

    issues = validate_schema_structure(schema)
    new_issues = [i for i in issues if f"'{new_name}'" in i]
    if new_issues:
        sys.exit("Schema would be invalid:\n  " + "\n".join(f"  {i}" for i in new_issues))
    _save_schema(schema)
    recs = find_records_with_location([f"type={old_name}"])
    if recs:
        print(f"{len(recs)} existing records still use type '{old_name}'; "
              "they are not modified.")
    print(f"Renamed type '{old_name}' → '{new_name}'.")


def replace_type_fields(type_name, required, fields_dict):
    """Replace all field definitions and required list for a type atomically.
    sys.exit on invalid input or schema that would fail validation."""
    type_name = type_name.strip()
    valid_field_types = {"int", "string", "datetime", "bool"}
    schema = get_schema()
    types_allowed = schema.setdefault("types", {}).setdefault("allowed", [])
    if type_name not in types_allowed:
        sys.exit(f"Error: Type '{type_name}' not found.")

    req = [r.strip() for r in (required or []) if r.strip()]
    for r in req:
        if not re.match(r"^[a-z][a-z0-9_]*$", r):
            sys.exit(f"Error: Invalid required field name '{r}'.")
        if r in RESERVED_FIELD_NAMES:
            sys.exit("Error: " + reserved_field_error(r))

    type_def = schema["type"].setdefault(type_name, {})
    type_def["required"] = req
    new_fields = {}
    for fname, fdef in (fields_dict or {}).items():
        fname = fname.strip()
        if not fname or not re.match(r"^[a-z][a-z0-9_]*$", fname):
            sys.exit(f"Error: Invalid field name '{fname}'.")
        if fname in RESERVED_FIELD_NAMES:
            sys.exit("Error: " + reserved_field_error(fname))
        ft = fdef.get("type", "string")
        if ft not in valid_field_types:
            sys.exit(f"Error: Unknown field type '{ft}' for field '{fname}'.")
        entry = {"type": ft}
        if fdef.get("use"):
            entry["use"] = fdef["use"]
        else:
            opts = fdef.get("options")
            if opts:
                entry["options"] = list(opts)
        new_fields[fname] = entry
    existing_fields = type_def.get("fields", {})
    for fname, fdef in existing_fields.items():
        if fname not in new_fields and fdef.get("use"):
            new_fields[fname] = fdef
    type_def["fields"] = new_fields

    issues = validate_schema_structure(schema)
    new_issues = [i for i in issues if f"'{type_name}'" in i]
    if new_issues:
        sys.exit("Schema would be invalid:\n  " + "\n".join(f"  {i}" for i in new_issues))
    _save_schema(schema)
    print(f"Updated type '{type_name}' (required: {', '.join(req) if req else 'none'}, "
          f"fields: {', '.join(new_fields.keys()) if new_fields else 'none'}).")


def add_field_option(type_name, field_name, new_option, option_source,
                    parent_field="", parent_value="", shared_key=""):
    """Add a new option to schema.toml and save."""
    schema = get_schema()
    new_opt = new_option.strip()
    if not new_opt:
        return {"success": False, "error": "Empty option"}
    
    if option_source == "shared":
        if not shared_key:
            return {"success": False, "error": "No shared_key"}
        shared_defs = schema.get("shared", {})
        if shared_key not in shared_defs:
            return {"success": False, "error": f"Shared field {shared_key} not found"}
        opts = shared_defs[shared_key].get("options", [])
        if new_opt in opts:
            return {"success": True}
        opts.append(new_opt)
        shared_defs[shared_key]["options"] = sorted(opts)
    
    elif option_source == "parent_dependent":
        if not type_name:
            return {"success": False, "error": "No type_name"}
        type_schema = schema.get("type", {}).get(type_name, {})
        if not type_schema:
            return {"success": False, "error": f"Type {type_name} not found"}
        field_def = type_schema.get("fields", {}).get(field_name, {})
        if not field_def:
            return {"success": False, "error": f"Field {field_name} not found"}
        opts = field_def.get("options", {})
        if not isinstance(opts, dict):
            return {"success": False, "error": "Not a parent-dependent field"}
        if parent_value not in opts:
            return {"success": False, "error": f"Parent value {parent_value} not found"}
        if new_opt in opts[parent_value]:
            return {"success": True}
        opts[parent_value].append(new_opt)
        opts[parent_value] = sorted(opts[parent_value])
    
    elif option_source == "flat":
        if not type_name:
            return {"success": False, "error": "No type_name"}
        type_schema = schema.get("type", {}).get(type_name, {})
        if not type_schema:
            return {"success": False, "error": f"Type {type_name} not found"}
        field_def = type_schema.get("fields", {}).get(field_name, {})
        if not field_def:
            return {"success": False, "error": f"Field {field_name} not found"}
        opts = field_def.get("options", [])
        if not isinstance(opts, list):
            return {"success": False, "error": "Not a flat options field"}
        if new_opt in opts:
            return {"success": True}
        opts.append(new_opt)
        field_def["options"] = sorted(opts)
    
    else:
        return {"success": False, "error": f"Unknown option_source: {option_source}"}
    
    try:
        _save_schema(schema)
    except Exception as e:
        return {"success": False, "error": str(e)}
    
    return {"success": True}


def add_global_field_option(field_name, new_option):
    """Add a new option to a global field in schema.toml."""
    schema = get_schema()
    new_opt = new_option.strip()
    if not new_opt:
        return {"success": False, "error": "Empty option"}
    
    gfields = schema.get("global_fields", {})
    if field_name not in gfields:
        return {"success": False, "error": f"Global field {field_name} not found"}
    
    fdef = gfields[field_name]
    if not isinstance(fdef, dict):
        return {"success": False, "error": "Invalid field definition"}
    
    opts = fdef.get("options", [])
    if not isinstance(opts, list):
        return {"success": False, "error": "Not an options field"}
    
    if new_opt in opts:
        return {"success": True}
    
    opts.append(new_opt)
    fdef["options"] = sorted(opts)
    
    try:
        _save_schema(schema)
    except Exception as e:
        return {"success": False, "error": str(e)}
    
    return {"success": True}


def resolve_field(schema, type_schema, field, record, default=None):
    """Prompt user for a single field value.
    default is shown as the accepted value when the user presses Enter."""
    # integer field  (from global [fields] metadata)
    field_meta = schema.get("fields", {}).get(field, {})
    if isinstance(field_meta, dict) and field_meta.get("type") == "int":
        return input_int(f"Enter {field}", default=default)

    # datetime field — prompt with format hint and validate
    if isinstance(field_meta, dict) and field_meta.get("type") == "datetime":
        while True:
            suffix = f" [{default}]" if default else ""
            raw = input(f"  {field} (YYYY-MM-DDTHH:MM, e.g. 2026-04-20T10:30){suffix}: ").strip()
            if not raw:
                return default if default else ""
            try:
                dt.datetime.fromisoformat(raw)
                return raw
            except ValueError:
                print(f"  Invalid format. Use YYYY-MM-DDTHH:MM (e.g. 2026-04-20T10:30)")

    field_def = type_schema.get("fields", {}).get(field, {})

    # parent-dependent field  (options depend on another field's value)
    if isinstance(field_def.get("options"), dict):
        parent       = field_def["parent"]
        parent_value = record.get(parent)
        options      = resolve_options_for_value(type_schema, field, parent_value)
        if options:
            d = default if default in options else None
            return choose_from_list(f"Select {field}:", options, default=d)
        return input_text(f"Enter {field}", default=default)

    # flat options or shared reference
    options = resolve_options(schema, type_schema, field)
    if options:
        d = default if default in options else None
        return choose_from_list(f"Select {field}:", options, default=d)

    # free text fallback
    return input_text(f"Enter {field}", default=default)

def resolve_tags(schema, type_schema, record):
    """
    Return sorted list of tag options for a record based on field values.
    Reads from  [type.X.tags.fieldname]  options.value = [...]
    """
    allowed_tags = set()
    tag_section  = type_schema.get("tags", {})

    for field, trigger in tag_section.items():
        # field value(s) in the current record
        value = record.get(field)
        if value is None:
            continue
        values   = value if isinstance(value, list) else [value]
        opts_map = trigger.get("options", {})
        for v in values:
            allowed_tags.update(opts_map.get(v, []))

    return sorted(allowed_tags)

def add_tags_to_schema(schema_path, rtype, record, new_tags):
    """Add new tags to schema.toml using tomli-w via _save_schema().
    Finds the best matching type.X.tags.fieldname options.value section
    based on current record field values. Creates section if missing.
    """
    schema = get_schema()
    type_schema = schema.get("type", {}).get(rtype, {})
    tag_section = type_schema.get("tags", {})

    target_field = None
    target_value = None

    for field, trigger in tag_section.items():
        val = record.get(field)
        if val and not isinstance(val, list):
            target_field = field
            target_value = val
            break

    if not target_field:
        for field in type_schema.get("required", []):
            val = record.get(field)
            if val and field != "type":
                target_field = field
                target_value = val
                break

    if not target_field:
        print(f"  Could not determine tag context — skipping schema update.")
        return

    type_key = rtype
    if "type" not in schema:
        schema["type"] = {}
    if type_key not in schema["type"]:
        schema["type"][type_key] = {}
    if "tags" not in schema["type"][type_key]:
        schema["type"][type_key]["tags"] = {}
    if target_field not in schema["type"][type_key]["tags"]:
        schema["type"][type_key]["tags"][target_field] = {}

    field_tags = schema["type"][type_key]["tags"][target_field]
    option_key = target_value
    if option_key not in field_tags:
        field_tags[option_key] = []

    for tag in new_tags:
        ans = input(f"  Add tag '{tag}' to schema under {rtype} › {target_field}={target_value}? (y/N): ").strip().lower()
        if ans != "y":
            continue
        if tag not in field_tags[option_key]:
            field_tags[option_key].append(tag)
            field_tags[option_key] = sorted(field_tags[option_key])

            try:
                _save_schema(schema)
            except Exception as e:
                print(f"  ✘ Failed to save schema: {e}")
                return
            print(f"  ✔ Added '{tag}' to schema.")


def complete_record(schema, record, skip_optional=False, suggest_fn=None):
    """Fill missing required and conditional fields interactively. Returns (record, note).
    When skip_optional=True, skips tags, note, and global fields prompts.
    suggest_fn(rtype, record) may return {field: default_value} — shown as
    the accepted default (Enter picks it) for still-unset fields."""
    rtype = record.get("type")
    if not rtype:
        rtype          = choose_from_list("Select type:", schema["types"]["allowed"])
        record["type"] = rtype

    type_schema = schema["type"][rtype]
    defaults    = suggest_fn(rtype, record) if suggest_fn else {}

    # required fields
    for field in type_schema.get("required", []):
        if field not in record:
            record[field] = resolve_field(schema, type_schema, field, record, defaults.get(field))

    # conditional required  (e.g. fit when outcome=prescribed)
    for field, rule in type_schema.get("conditions", {}).items():
        if all(record.get(k) == v for k, v in rule.get("when", {}).items()):
            if field not in record:
                record[field] = resolve_field(schema, type_schema, field, record, defaults.get(field))

    if skip_optional:
        return record, None

    # tags — always prompt so user can confirm, add to, or clear preset tags
    allowed = resolve_tags(schema, type_schema, record)
    existing_tags = record.get("tag", [])
    if isinstance(existing_tags, str):
        existing_tags = [existing_tags]
    if existing_tags:
        print(f"\nCurrent tags: {', '.join(existing_tags)}")
        print("Press Enter to keep, or enter new tags to replace/extend.")
    tags, new_tags = input_tags(allowed)
    if new_tags and allowed:
        schema_path = SCHEMA_PATH
        add_tags_to_schema(schema_path, rtype, record, new_tags)
        schema.update(get_schema())
    if tags:
        record["tag"] = tags
    elif existing_tags and not tags:
        pass

    note = input("\nAdd note (optional): ").strip()

    # global optional fields — prompt once after note, all skippable
    gfields = get_global_fields(schema)
    if gfields:
        print("\nAdditional info (all optional — press Enter to skip each):")
        for fname, fdef in gfields.items():
            if fname in record:
                continue
            opts = fdef.get("options", []) if isinstance(fdef, dict) else []
            if opts:
                val = choose_from_list_optional(f"  {fname}", opts, defaults.get(fname))
            else:
                suffix = f" [{defaults.get(fname)}]" if defaults.get(fname) else ""
                val = input(f"  {fname}{suffix}: ").strip()
                if not val and defaults.get(fname):
                    val = defaults[fname]
            if val:
                record[fname] = (normalize_field_value(val)
                                 if is_token_field(schema, record.get("type"), fname, record)
                                 else val)

    return record, note


def filters_to_expr(filters):
    """Convert a list of filter conditions to a single expression string.
    Single expression strings are kept as-is.
    Multiple plain conditions are joined with AND.
    Mixed (expression + plain conditions) wraps the expression in parens then ANDs.
    """
    if not filters:
        return ""
    if len(filters) == 1:
        return filters[0]
    parts = []
    for f in filters:
        # wrap sub-expressions in parens if they contain OR (to preserve precedence)
        if _is_expression(f) and re.search(r'\bOR\b', f.upper()):
            parts.append(f"({f})")
        else:
            parts.append(f)
    return " AND ".join(parts)


_filters_to_expr = filters_to_expr


def save_query(name, args, extra_filters):
    """Save a named query to queries.toml from current CLI args using tomli-w.

    where is always saved as a single expression string.
    """
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    queries = get_queries()
    if name in queries:
        ans = input(f"Query '{name}' already exists. Overwrite? (y/N): ").strip().lower()
        if ans != "y":
            print("Cancelled.")
            return

    where_filters = [item for group in (args.where or []) for item in group]
    type_filter = [f"type={args.type}"] if getattr(args, "type", None) else []
    tag_filters = [f"tag={t}" for t in (args.tag or [])]

    all_conditions = where_filters + type_filter + tag_filters
    expr = _filters_to_expr(all_conditions)

    entry = {}
    if expr:
        entry["where"] = expr

    if getattr(args, "date_from", None) or getattr(args, "date_to", None):
        if getattr(args, "date_from", None):
            entry["from"] = args.date_from
        if getattr(args, "date_to", None):
            entry["to"] = args.date_to
    else:
        entry["time"] = args.time

    if getattr(args, "search", None):
        entry["search"] = args.search

    if getattr(args, "group", None):
        entry["group"] = args.group if isinstance(args.group, list) else [args.group]

    if getattr(args, "pivot", None):
        entry["pivot"] = list(args.pivot)
        if getattr(args, "count", False):
            entry["count"] = True
        if getattr(args, "sort", None):
            entry["sort"] = args.sort

    if getattr(args, "trend", None) is not None:
        entry["trend"] = args.trend

    if getattr(args, "sum", False):
        entry["sum"] = True

    with AtomicWrite(QUERIES_PATH, "queries") as w:
        queries = get_queries()
        queries[name] = entry
        tomli_w.dump(queries, w.stream)

    print(f"\nQuery '{name}' saved to queries.toml")
    print(f"Run with: ptos -q {name}")

def save_as_preset(name, record, note=None, instant=False):
    """Write a preset to presets.toml using tomli-w.
    If a preset with the same name already exists it is replaced.
    note: optional note string to store alongside the record fields.
    instant: flag the preset for one-click (no form) record saving.
    sys.exit on a name that is not a legal single-token key.
    """
    if not is_valid_name(name):
        sys.exit(invalid_name_error("preset", name))
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    presets_path = os.path.join(CONFIG_DIR, "presets.toml")

    # Build new preset entry
    entry = {}
    for k, v in record.items():
        if k == "tag" and isinstance(v, str):
            entry[k] = [v]
        else:
            entry[k] = v
    if note:
        entry["note"] = note
    if instant:
        entry["instant"] = True

    with AtomicWrite(presets_path, "presets") as w:
        data = tomllib.loads(w.read_text())
        if "presets" not in data:
            data["presets"] = {}
        data["presets"][name] = entry
        tomli_w.dump(data, w.stream)
    print(f"Preset '{name}' saved to presets.toml")


def delete_preset(name):
    """Delete a preset from presets.toml using tomli-w."""
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    presets_path = os.path.join(CONFIG_DIR, "presets.toml")
    if not os.path.exists(presets_path):
        return

    with AtomicWrite(presets_path, "presets") as w:
        data = tomllib.loads(w.read_text())
        presets = data.get("presets", {})
        if name not in presets:
            raise ValueError(f"Preset '{name}' not found")
        del presets[name]
        data["presets"] = presets
        tomli_w.dump(data, w.stream)
    print(f"Preset '{name}' deleted from presets.toml")


def set_preset_instant(name, instant):
    """Set or clear the `instant` flag on a preset in presets.toml."""
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    presets_path = os.path.join(CONFIG_DIR, "presets.toml")
    if not os.path.exists(presets_path):
        raise ValueError(f"Preset '{name}' not found")

    with AtomicWrite(presets_path, "presets") as w:
        data = tomllib.loads(w.read_text())
        presets = data.get("presets", {})
        if name not in presets:
            raise ValueError(f"Preset '{name}' not found")

        entry = presets[name]
        if instant:
            entry["instant"] = True
        else:
            entry.pop("instant", None)
        data["presets"] = presets
        tomli_w.dump(data, w.stream)


def interactive_add(schema, date=None, save_preset_name=None, suggest_fn=None):
    """Interactive guided record addition.
    Prompts user for all fields, validates, shows preview, asks for
    confirmation, then appends. Optionally saves as a preset.
    suggest_fn(rtype, record) may return {field: default_value} to pre-fill
    prompts from history (see complete_record)."""
    record, note = complete_record(schema, {}, suggest_fn=suggest_fn)
    problems     = validate_record(schema, record)
    if problems:
        sys.exit(problems[0])
    date = date if date else input_date()
    line = build_record_line(date, record, note)
    print("\nRecord preview:\n")
    print(line)
    ans = input("\nSave? (y/N): ").strip().lower()
    if ans != "y":
        print("Cancelled.")
        return
    append_record(line)
    print("Record added.")
    # --save-preset flag skips the prompt and uses the provided name directly
    if save_preset_name:
        save_as_preset(save_preset_name, record)
    else:
        preset_name = input("\nSave as preset? (name or Enter to skip): ").strip().replace(" ", "_")
        if preset_name:
            save_as_preset(preset_name, record)

def quick_add(args):
    """Non-interactive record addition from command-line args.
    Handles: preset listing, alias resolution, multi-record presets,
    single-record presets with optional field overrides."""
    presets = get_presets()
    if not args.preset:
        print("\nAvailable presets:\n")
        if not presets:
            print("  No presets defined yet.")
            print("  Add them to config/presets.toml or use --save-preset after --add.")
            print()
            return
        for name in sorted(presets):
            p = presets[name]
            if isinstance(p, dict) and "alias" in p:
                print(f"  {name} → {p['alias']}")
            elif isinstance(p, dict) and "records" in p:
                items = p["records"]
                names = [x if isinstance(x, str) else "…" for x in items]
                print(f"  {name} [{', '.join(names)}]")
            else:
                print(" ", name)
        print()
        return

    name = args.preset[0]
    if name not in presets:
        sys.exit(f"Unknown preset: {name}")

    # resolve alias
    if isinstance(presets[name], dict) and "alias" in presets[name]:
        target = presets[name]["alias"]
        if target not in presets:
            sys.exit(f"Preset alias '{name}' points to '{target}' which does not exist.")
        name = target

    preset_data = presets[name]

    # ── multi-record preset ───────────────────────────────────────────────────
    if isinstance(preset_data, dict) and "records" in preset_data:
        schema   = get_schema()
        date_str = resolve_date(args.date)
        added    = []

        # records is a list of preset names — each must resolve to a single-record preset
        resolved = []
        for item in preset_data["records"]:
            if not isinstance(item, str):
                sys.exit(f"Preset '{name}': records list must contain preset names (strings), not inline dicts.\n"
                         f"  Define each record as its own preset and reference it by name.")
            if item not in presets:
                sys.exit(f"Preset '{name}': references unknown preset '{item}'")
            ref = presets[item]
            if isinstance(ref, dict) and "alias" in ref:
                target = ref["alias"]
                if target not in presets:
                    sys.exit(f"Preset '{item}' alias points to unknown preset '{target}'")
                ref = presets[target]
            if isinstance(ref, dict) and "records" in ref:
                sys.exit(f"Preset '{name}': nested multi-record presets not supported ('{item}')")
            resolved.append({k: v for k, v in ref.items() if k not in ("use_count", "usage_count")})

        print(f"\nMulti-record preset '{name}' — {len(resolved)} record(s)\n")
        for i, rec_template in enumerate(resolved, 1):
            print(f"── Record {i} ──────────────────────────────")
            record = dict(rec_template)
            record, note = complete_record(schema, record, skip_optional=True)
            problems = validate_record(schema, record)
            if problems:
                sys.exit(f"Record {i}: {problems[0]}")
            line = build_record_line(date_str, record, note if note else args.note)
            append_record(line)
            added.append(line)
            print(f"✔  {line}\n")
        print(f"\n{len(added)} record(s) added.")
        return

    # ── single-record preset ──────────────────────────────────────────────────
    record = {k: v for k, v in preset_data.items() if k not in ("use_count", "usage_count")}
    for item in args.preset[1:]:
        if "=" not in item:
            continue
        k, v = item.split("=", 1)
        if k == "tag":
            record.setdefault("tag", [])
            if isinstance(record["tag"], list):
                record["tag"].append(v)
            else:
                record["tag"] = [record["tag"], v]
        else:
            record[k] = v
    schema       = get_schema()
    record, note = complete_record(schema, record)
    problems     = validate_record(schema, record)
    if problems:
        sys.exit(problems[0])
    line = build_record_line(resolve_date(args.date), record, note if note else args.note)
    append_record(line)
    print("\nRecord added:\n")
    print(line)

# --------------------------------------------------
# Journal
# --------------------------------------------------

def _realpath_key(path):
    """realpath() normalized for comparison: strips the Windows
    `\\\\?\\` extended-length prefix (and `\\\\?\\UNC\\` → `\\\\`) and
    applies normcase. realpath() can nondeterministically return the
    extended form for one path and the plain form for another while a
    file is being replaced concurrently — commonpath then reports
    "different drives" and containment fails spuriously."""
    r = os.path.realpath(path)
    if r.startswith("\\\\?\\UNC\\"):
        r = "\\\\" + r[8:]
    elif r.startswith("\\\\?\\"):
        r = r[4:]
    return os.path.normcase(r)


def _path_within(full, root):
    """True when *full* resolves inside *root* (symlinks followed).

    Both arguments may be absolute or relative; the comparison runs on the
    realpath pair so `..` segments, symlink escapes, and Windows tricks
    cannot fake containment. Different drives (ValueError from commonpath
    on Windows) are outside."""
    try:
        root_real = _realpath_key(root)
        return os.path.commonpath([_realpath_key(full), root_real]) == root_real
    except ValueError:
        return False


def _valid_backup_name(name):
    """True for a plain backup filename (no separators or `..`) that looks
    like a PTOS backup zip."""
    return (isinstance(name, str) and name == os.path.basename(name)
            and name.startswith("ptos-backup-") and name.endswith(".zip"))


def parse_journal_date(value):
    """Strict YYYY-MM-DD validator for user-supplied journal dates.

    Accepts exactly a calendar date in ISO form — nothing else. Path
    separators, `..` segments, whitespace padding, NUL bytes, relaxed
    3.11 forms (basic format, week dates) and fractional suffixes all
    raise PTOSError, so every journal path built from the result is a
    fixed three-component relative path under JOURNAL_DIR."""
    if not isinstance(value, str):
        raise PTOSError(f"Invalid journal date: {value!r}")
    try:
        d = dt.date.fromisoformat(value)
    except ValueError:
        raise PTOSError(f"Invalid journal date: {value!r}") from None
    if d.isoformat() != value:
        raise PTOSError(f"Invalid journal date: {value!r}")
    return d


def slugify(text):
    """Convert text to a filename-safe slug. 'Hello World!' -> 'hello-world'"""
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[-\s]+', '-', text)
    return text.strip('-') or "untitled"


def get_note_template(category, context=None):
    """Return template content for a note category, with placeholders
    substituted. Falls back to a minimal default if no template exists
    for this category."""
    context = context or {}
    names = [category]
    starter = category
    if category in ("journal", "daily"):
        names = ["journal"]
        starter = "journal"
    names.append("note")
    for name in names:
        template_path = os.path.join(TEMPLATE_DIR, f"{name}.md")
        if os.path.exists(template_path):
            with open(template_path, "r", encoding="utf-8") as f:
                content = f.read()
            break
    else:
        content = _load_starter(starter) or _load_starter("note")
    for key, val in context.items():
        content = content.replace(f"{{{{{key}}}}}", str(val))
    return content


def get_today_journal():
    """Return the path to today's journal file, creating it from
    template if it doesn't exist. Creates year/month subdirectory as needed."""
    return get_journal_path(today().isoformat())


def get_journal_path(date_str):
    """Return the path to a journal file for the given YYYY-MM-DD date,
    creating it from template if it doesn't exist.
    Creates year/month subdirectory as needed."""
    date_str = parse_journal_date(date_str).isoformat()
    month_dir = os.path.join(JOURNAL_DIR, date_str[:4], date_str[5:7])
    path = os.path.join(month_dir, f"{date_str}.md")
    if not _path_within(path, JOURNAL_DIR):
        raise PTOSError(f"Invalid journal date: {date_str!r}")
    os.makedirs(month_dir, exist_ok=True)
    if not os.path.exists(path):
        content = get_note_template("journal", {"date": date_str})
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
    return path


def get_journal_template_content(date_str):
    """Return template content for a journal date without writing to disk."""
    date_str = parse_journal_date(date_str).isoformat()
    return get_note_template("journal", {"date": date_str})


def journal_path(date_str):
    """Return the file path for a journal date (no writes)."""
    date_str = parse_journal_date(date_str).isoformat()
    path = os.path.join(JOURNAL_DIR, date_str[:4], date_str[5:7], f"{date_str}.md")
    if not _path_within(path, JOURNAL_DIR):
        raise PTOSError(f"Invalid journal date: {date_str!r}")
    return path


_journal_path = journal_path


def delete_journal(date_str):
    """Delete a journal file. Cleans empty year/month dirs."""
    path = _journal_path(date_str)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Journal not found: {date_str}")
    os.remove(path)
    month_dir = os.path.dirname(path)
    if os.path.isdir(month_dir) and not os.listdir(month_dir):
        os.rmdir(month_dir)
        year_dir = os.path.dirname(month_dir)
        if os.path.isdir(year_dir) and not os.listdir(year_dir):
            os.rmdir(year_dir)

# --------------------------------------------------
# Notes
# --------------------------------------------------

def _ensure_notes_dir():
    os.makedirs(NOTES_DIR, exist_ok=True)


def _safe_path(rel_path):
    """Resolve a relative path under NOTES_DIR, rejecting anything that
    escapes it (../, absolute paths, symlink tricks)."""
    _ensure_notes_dir()
    if not rel_path:
        return NOTES_DIR
    # A Windows-style path ("C:\x", "C:/x", "\\server\share") is not absolute
    # on POSIX, so it would sail past the join below as a relative segment and
    # land inside NOTES_DIR under a bogus name. Reject it on every platform.
    head = rel_path.replace("/", "\\").split("\\", 1)[0]
    if re.match(r"^[A-Za-z]:$", head) or head == "":
        raise PTOSError("Invalid path")
    full = os.path.normpath(os.path.join(NOTES_DIR, rel_path))
    if not full.startswith(os.path.abspath(NOTES_DIR) + os.sep) \
       and full != os.path.abspath(NOTES_DIR):
        raise PTOSError("Invalid path")
    return full


def _validate_name(name):
    if not name or "/" in name or "\\" in name or name.strip(".") == "":
        raise PTOSError("Invalid name")
    if any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise PTOSError("Invalid name: control characters are not allowed")
    if any(c in '<>:"|?*' for c in name):
        raise PTOSError(
            "Invalid name: < > : \" | ? * are not allowed")
    if name != name.rstrip(" ."):
        raise PTOSError(
            "Invalid name: cannot end with a space or dot")


def note_title(name):
    """Display title for a note file name: drops one trailing .md.
    Folders and extensionless names pass through unchanged."""
    if name.endswith(".md"):
        return name[:-3]
    return name


def list_dir(rel_path=""):
    """Return {folders: [...], files: [...]} for a directory under
    NOTES_DIR. Each entry: {name, display_name, rel_path} — name is the
    real on-disk file name (used for paths), display_name drops a
    trailing .md for files. template.md is shown like any other note
    (it is a folder property, not excluded)."""
    full = _safe_path(rel_path)
    if not os.path.isdir(full):
        raise PTOSError("Folder not found")
    folders, files = [], []
    for name in sorted(os.listdir(full)):
        entry_rel = (rel_path + "/" + name) if rel_path else name
        if os.path.isdir(os.path.join(full, name)):
            folders.append({"name": name, "display_name": name,
                            "rel_path": entry_rel})
        elif name.endswith(".md") and "conflict" not in name.lower():
            files.append({"name": name, "display_name": note_title(name),
                          "rel_path": entry_rel})
    return {"folders": folders, "files": files}


def create_folder(rel_path, name):
    """mkdir under rel_path. name sanitized: no /, no .., no leading dot."""
    _validate_name(name)
    full = _safe_path(os.path.join(rel_path, name))
    try:
        os.makedirs(full, exist_ok=False)
    except FileExistsError:
        raise PTOSError(f"'{name}' already exists")


def create_file(rel_path, name, content):
    """Create name.md (append .md if missing) under rel_path with the
    given content. No date prefix, no auto-slugging."""
    _validate_name(name)
    if not name.endswith(".md"):
        name += ".md"
    full = _safe_path(os.path.join(rel_path, name))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with file_lock(full):
        if os.path.exists(full):
            raise PTOSError(f"'{name}' already exists")
        with AtomicWrite(full) as w:
            w.stream.write(content.encode("utf-8"))


def rename_note(rel_path, new_name):
    """Rename a file or a folder and return the entry's new rel_path.

    Decides by what is being renamed: a *file* gets the `.md`-extension
    treatment (typing `clinic` and `clinic.md` both produce `clinic.md`;
    the result is validated after the typed extension is removed, so the
    rule can never double the extension); a *folder* keeps the name as
    typed. Renaming to the same name is a no-op success. Case-only
    renames (`Clinic` → `clinic`) go through a unique temp name because
    the target "exists" on case-insensitive filesystems (Windows,
    Android shared storage)."""
    full = _safe_path(rel_path)
    if not os.path.exists(full):
        raise PTOSError("Not found")
    is_folder = os.path.isdir(full)
    new_name = (new_name or "").strip()
    if not is_folder:
        while new_name.endswith(".md"):
            new_name = new_name[:-3]
        _validate_name(new_name)
        new_name += ".md"
    else:
        _validate_name(new_name)
    parent = os.path.relpath(os.path.dirname(full), NOTES_DIR)
    if parent == ".":
        parent = ""
    new_rel = (parent + "/" + new_name) if parent else new_name
    new_full = _safe_path(new_rel)
    if new_full == full:
        return new_rel
    if os.path.exists(new_full):
        try:
            same_file = os.path.samefile(full, new_full)
        except OSError:
            same_file = False
        if not same_file:
            raise PTOSError(f"'{new_name}' already exists")
        with file_lock(full):
            tmp_name = (f".ptos-ren-{os.urandom(4).hex()}"
                        + (".md" if not is_folder else ""))
            tmp_full = os.path.join(os.path.dirname(full), tmp_name)
            rename_with_retry(full, tmp_full)
            try:
                rename_with_retry(tmp_full, new_full)
            except OSError:
                rename_with_retry(tmp_full, full)
                raise
    else:
        with file_lock(full):
            rename_with_retry(full, new_full)
    try:
        if os.path.exists(full + ".lock"):
            os.remove(full + ".lock")
    except OSError:
        pass
    return new_rel


_NOTE_ID_RE = re.compile(r'<!--\s*ptos-id:\s*(\S+)\s*-->')


def note_id_of(fpath):
    """Extract the ptos-id from a note file's first line comment.
    Returns the id string or None."""
    try:
        with open(fpath, encoding="utf-8") as f:
            first_line = f.readline()
        m = _NOTE_ID_RE.match(first_line)
        if m:
            return m.group(1)
    except Exception:
        pass
    return None


_note_id_of = note_id_of


def note_id_prefix(text):
    """The leading ptos-id comment of *text* (no trailing newline), or
    None when it doesn't start with one. Callers slice a small head of
    the file first, so whole files never need decoding for this check."""
    m = _NOTE_ID_RE.match(text)
    return m.group(0) if m else None


def note_rev(raw):
    """Version token for note content: first 16 hex characters of the
    SHA-256 of the file's exact bytes. Bytes, not mtime — mtime is coarse
    on Android shared storage and FAT-style filesystems. Notes are small,
    so hashing on every load/save is cheap."""
    import hashlib
    return hashlib.sha256(raw).hexdigest()[:16]


def ensure_note_id(rel_path):
    """Return this note's id, generating and writing one as the first
    line if it doesn't already have one. Called only when a note is
    about to become a link target — never on note creation.

    The read-check-write span runs under the note's sidecar lock and the
    write is atomic, so a concurrent save can neither lose the id nor be
    lost by it. A note that already has one is returned untouched."""
    full = _safe_path(rel_path)
    if not os.path.exists(full):
        raise FileNotFoundError(2, os.strerror(2), full)
    with file_lock(full):
        with open(full, "rb") as f:
            raw = f.read()
        m = _NOTE_ID_RE.match(raw.decode("utf-8", "replace"))
        if m:
            return m.group(1)
        new_id = generate_unique_id()
        with AtomicWrite(full) as w:
            w.stream.write(f"<!-- ptos-id: {new_id} -->\n".encode("utf-8") + raw)
        return new_id


def delete_note_entry(rel_path):
    """Delete a file, or a folder and everything under it. Folder
    delete is destructive and irreversible — route layer must require
    explicit confirmation before calling this."""
    full = _safe_path(rel_path)
    if not os.path.exists(full):
        raise FileNotFoundError(2, os.strerror(2), full)
    with file_lock(full):
        if os.path.isdir(full):
            shutil.rmtree(full)
        else:
            os.remove(full)
    try:
        if os.path.exists(full + ".lock"):
            os.remove(full + ".lock")
    except OSError:
        pass


def find_parent_template(rel_path):
    """Walk up from rel_path toward NOTES_DIR root, returning the
    nearest ancestor's template.md if one exists. Does not check
    rel_path itself — caller already confirmed that's absent."""
    rel_path = rel_path.replace("/", os.sep)
    parts = rel_path.split(os.sep) if rel_path else []
    while parts:
        parts.pop()
        candidate = os.sep.join(parts)
        tpl_path = os.path.join(NOTES_DIR, candidate, "template.md")
        if os.path.isfile(tpl_path):
            with open(tpl_path, encoding="utf-8") as f:
                return {"rel_path": candidate or ".", "content": f.read()}
    return None


def resolve_new_file_template(rel_path):
    """Called when the user clicks 'New File' in a folder. Returns
    what the route layer needs to decide whether to prompt:
      {source: "local", content: str}                    — silent, no prompt
      {source: "choice", parent: {...} or None}           — prompt needed
    """
    local_path = os.path.join(NOTES_DIR, rel_path, "template.md")
    if os.path.isfile(local_path):
        with open(local_path, encoding="utf-8") as f:
            return {"source": "local", "content": f.read()}
    parent = find_parent_template(rel_path)
    return {"source": "choice", "parent": parent}


# --------------------------------------------------
# Editor
# --------------------------------------------------

def resolve_editor():
    """Return the editor command as a list of args.
    Priority: config.editor.command > $EDITOR > notepad (win) / nvim."""
    cmd = get_config().get("editor", {}).get("command")
    if cmd:
        return cmd.split()
    if os.environ.get("EDITOR"):
        return os.environ["EDITOR"].split()
    return ["notepad"] if os.name == "nt" else ["nvim"]

def edit_target(target, date_str=None):
    """Open a PTOS file in the system editor.
    Targets: records, schema, queries, config, presets, daily.
    Single-letter shortcuts supported (r, s, q, c, p, d/j, x).
    date_str (YYYY-MM-DD) selects the journal file for the daily target."""
    shortcuts = {
        "r": "records", "s": "schema", "q": "queries",
        "c": "config",  "p": "presets", "d": "daily", "j": "daily", "x": "script",
    }
    target = shortcuts.get(target, target) if target else "records"
    paths  = {
        "records": os.path.join(RECORDS_DIR, f"{today().year}.log"),
        "schema":  SCHEMA_PATH,
        "queries": QUERIES_PATH,
        "config":  CONFIG_PATH,
        "presets": PRESETS_PATH,
        "daily":   get_journal_path(date_str) if date_str else get_today_journal(),
        "script":  os.path.abspath(sys.argv[0]),
    }
    if target not in paths:
        sys.exit(f"Unknown edit target: {target}")
    editor = resolve_editor()
    try:
        subprocess.run(editor + [paths[target]])
    except FileNotFoundError:
        sys.exit(f"Editor '{editor[0]}' not found.\nSet [editor] command in config/config.toml or set $EDITOR.")

# --------------------------------------------------
# Init
# --------------------------------------------------

def _load_starter(name):
    """Load starter content from starters/ folder.
    Falls back to a minimal stub if the file is missing."""
    base = STARTER_DIR
    md_names = {"journal", "weekly_review", "monthly_review", "quarterly_review",
                "yearly_review", "note", "book", "audiobook", "youtube", "project_note"}
    fname = f"starter_{name}.md" if name in md_names else f"starter_{name}.toml"
    path = os.path.join(base, fname)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read()
    stubs = {
        "config":  "[user]\nname = \"User\"\n\n[display]\ncurrency = \"₹\"\ndate_format = \"indian\"\n",
        "schema":  "[types]\nallowed = []\n",
        "queries": "# no starter queries\n",
        "presets": "# no starter presets\n",
        "journal": '# Daily — {{date}}\n\n## Intention\nHow do I want to live today?\n\n## My 3 priorities\n- [ ]\n- [ ]\n- [ ]\n\n## Remember\n- [ ]\n\n## Project progress *(optional)*\nWhich active project, if any, will I move forward today?\n-\n\n## Evening reflection *(optional)*\n- What went well?\n- What needs attention tomorrow?\n',
        "weekly_review": "# Weekly Review — {{week}}\n\n## 1. LIFE CHECK\n- Health:\n- Family:\n- Career:\n- Finances:\n- Faith:\n- Personal growth:\n- Home:\n\n**What needs attention?**\n\n## 2. PROJECT CHECK\n- Which active projects received attention?\n- What progress did I make?\n- Is anything blocked, stalled or no longer important?\n\n## 3. THIS WEEK'S FOCUS\n**Main focus:**\n\n**Second focus (optional):**\n\nWhich life area or project deserves attention this week?\n\n## 4. IMPORTANT ACTIONS\n1.\n2.\n3.\n\n## 5. CARRY FORWARD\nWhat remains unfinished or needs attention?\n\n-\n\n## 6. LET GO\nWhat can I stop worrying about, postpone or discard?\n\n-\n\n## Guiding thought\nWhat is the next right thing to do, and how can I do it with love?\n",
        "monthly_review": '# Monthly Review — {{month}}\n\n## 1. LIFE AREAS\nFor each area, briefly note what is going well and what needs attention.\n\n- Health:\n- Family:\n- Career:\n- Finances:\n- Faith:\n- Personal growth:\n- Home:\n\n**What has been neglected?**\n\n## 2. PROJECTS\n- What progressed?\n- What was completed?\n- What is stalled or blocked?\n- What should be paused, changed or abandoned?\n\n## 3. NEXT MONTH\n**Main focus:**\n\n**Important project milestones:**\n\n**Other matters needing attention:**\n\n## 4. REFLECTION\n- What did this month teach me?\n- What should I do differently?\n',
        "quarterly_review": '# Quarterly Review — {{quarter}}\n\n## 1. LIFE DIRECTION\nAm I giving appropriate attention to my important life areas?\n\n- Health:\n- Family:\n- Career:\n- Finances:\n- Faith:\n- Personal growth:\n- Home:\n\n## 2. PROJECT PORTFOLIO\n- Which projects deserve continued effort?\n- Which should be completed?\n- Which should be paused or abandoned?\n- Are there important outcomes I have been avoiding?\n\n## 3. RESOURCES\nAm I allocating my time, energy and money wisely?\nWhat constraints should shape my choices?\n\n## 4. NEXT QUARTER\n**The 1–3 most important outcomes I want to pursue:**\n\n1.\n2.\n3.\n\n**What will I deliberately not pursue?**\n',
        "yearly_review": '# Yearly Review — {{year}}\n\n## 1. LOOK BACK\n- What happened this year?\n- What am I grateful for?\n- What did I learn?\n- What was difficult, and how did I respond?\n\n## 2. LIFE AREAS\nHow did I care for each area?\n\n- Health:\n- Family:\n- Career:\n- Finances:\n- Faith:\n- Personal growth:\n- Home:\n\nWhat needs more care in the coming year?\n\n## 3. PROJECTS\n- What did I accomplish?\n- What remains unfinished?\n- Which projects are still meaningful?\n- Which projects should I close, pause or reconsider?\n\n## 4. LOOK FORWARD\n- What kind of person do I want to become?\n- What kind of life do I want to build?\n- Which important outcomes deserve my attention?\n\n## 5. GUIDING PRINCIPLES\nWhat values and principles will guide my decisions?\n',
        "note":    "---\ntitle: {{title}}\ndate: {{date}}\n---\n\n# {{title}}\n\n_Created: {{date}}_\n",
        "book":    "---\ntitle: {{title}}\ndate: {{date}}\nauthor: \"\"\nrating: \"\"\ntags: \"\"\n---\n\n# {{title}}\n\n## Key Takeaways\n\n-\n\n## Favorite Quotes\n\n>\n\n## Would Recommend?\n\n## What I'll Apply\n",
        "audiobook": "---\ntitle: {{title}}\ndate: {{date}}\nauthor: \"\"\nnarrator: \"\"\nrating: \"\"\nduration: \"\"\nspeed: \"1x\"\ntags: \"\"\n---\n\n# {{title}}\n\n## Key Takeaways\n\n-\n\n## Favorite Quotes\n\n>\n\n## Would Recommend?\n\n## What I'll Apply\n",
        "youtube": "---\ntitle: {{title}}\ndate: {{date}}\nchannel: \"\"\nurl: \"\"\nduration: \"\"\ntags: \"\"\n---\n\n# {{title}}\n\n## Key Takeaways\n\n-\n\n## Key Timestamps\n\n- 00:00 —\n\n## Would Rewatch?\n",
        "project_note": "# {{ project name }}\n\n## Goal\n(what does \"done\" or \"successful\" actually look like)\n\n## Why\n(why this, why now — the thing you'd forget under pressure)\n\n## Milestones\n- [ ] Milestone 1: ...\n  - [ ] step\n  - [ ] step\n- [ ] Milestone 2: ...\n- [ ] Milestone 3: ...\n\n## Review\n### {{ date }} — reviewing [current milestone]\n(how's it actually going — steps that stalled, what changed, what you learned)\n\n## Rapid Log\n- {{ date }} • (what happened, what you decided, what you're thinking)\n\n## Links\n- Records: \n- Todos: /todo?project=\n- Board: \n",
    }
    return stubs.get(name, "")

def _write_if_missing(path, content, label):
    if os.path.exists(path):
        print(f"  exists   {label}")
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"  created  {label}")

# --------------------------------------------------
# Demo data
# --------------------------------------------------

_DEMO_TOKENS = {"today", "next_week", "last_week", "yesterday"}

# Markers written on every seeded line so removal never has to guess:
# records carry tag=__demo__, todos carry the +__demo__ project. The
# underscores keep the marker from colliding with a tag/project a user
# would plausibly pick for their own data — a collision here is the one
# case where removal deletes real records.
DEMO_TAG = "__demo__"
DEMO_PROJECT = "__demo__"

# Default folder holding seeded demo records, overridable with
# [demo] log_group in schema.toml. Matches the per-type log_group
# mechanism: records/<group>/<year>.log is a recognised layout that
# get_log_files() already walks.
DEFAULT_DEMO_LOG_GROUP = "demo"

def demo_log_group():
    """Folder name holding seeded demo records (records/<group>/<year>.log)."""
    try:
        schema = get_schema()
    except Exception:
        return DEFAULT_DEMO_LOG_GROUP
    group = (schema.get("demo") or {}).get("log_group")
    return group if isinstance(group, str) and group.strip() else DEFAULT_DEMO_LOG_GROUP

def is_demo_logfile(fname):
    """True when a records/ relative path lives in the demo group folder.

    get_log_files() yields platform-native separators, so normalise before
    taking the first path segment.
    """
    parts = re.split(r"[\\/]", str(fname))
    return bool(parts) and parts[0] == demo_log_group()

def _starter_schema():
    """Parsed starters/starter_schema.toml, or None when unavailable.

    Demo content is held to the starter contract rather than the user's
    live schema, so seeding works on a workspace whose schema has
    diverged (renamed/removed types, narrowed options).
    """
    path = os.path.join(STARTER_DIR, "starter_schema.toml")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except Exception:
        return None

def _load_demo_spec():
    """Load starter_demo.toml, or None when the file is missing."""
    path = os.path.join(STARTER_DIR, "starter_demo.toml")
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return tomllib.load(f)


def _resolve_demo_text(text, base=None):
    """Replace {{today}}/{{-Nd}}/{{+Nd}}/weekday tokens with ISO dates."""
    if base is None:
        base = today()
    result = []
    i = 0
    pattern = re.compile(r"\{\{([^}]+)\}\}")
    for m in pattern.finditer(text):
        result.append(text[i:m.start()])
        i = m.end()
        tok = m.group(1).strip()
        date = base
        if tok in _DEMO_TOKENS:
            if tok == "today":
                pass
            elif tok == "yesterday":
                date = base - dt.timedelta(days=1)
            elif tok == "next_week":
                date = base + dt.timedelta(days=7)
            elif tok == "last_week":
                date = base - dt.timedelta(days=7)
        else:
            delta = _demo_parse_delta(tok)
            if delta is None:
                result.append(m.group(0))
                continue
            date = base + dt.timedelta(days=delta)
        result.append(date.isoformat())
    result.append(text[i:])
    return "".join(result)


def _demo_parse_delta(tok):
    """Parse +Nd / -Nd / Nd offsets, else None."""
    m = re.fullmatch(r"([+-]?)(\d{1,4})d", tok)
    if not m:
        return None
    delta = int(m.group(2))
    return delta if m.group(1) != "-" else -delta


def _demo_fresh():
    """True when the workspace looks brand new and is safe to seed."""
    year_file = os.path.join(RECORDS_DIR, f"{today().year}.log")
    if os.path.exists(year_file):
        try:
            if open(year_file, "rb").read().strip():
                return False
        except OSError:
            return False
    else:
        for f in os.listdir(RECORDS_DIR):
            if f.endswith(".log"):
                return False
    if os.path.isdir(os.path.join(RECORDS_DIR, demo_log_group())):
        return False
    if os.path.isdir(TODO_DIR):
        for f in os.listdir(TODO_DIR):
            if f.endswith(".txt"):
                if open(os.path.join(TODO_DIR, f), "rb").read().strip():
                    return False
    if os.path.isdir(JOURNAL_DIR):
        if any(not _is_writer_leftover(f) for f in os.listdir(JOURNAL_DIR)):
            return False
    if os.path.isdir(NOTES_DIR):
        if any(not _is_writer_leftover(f) for f in os.listdir(NOTES_DIR)):
            return False
    return True


def _seed_temp_demo(spec, base):
    """Write demo content into an isolated temp tree positioned over the data dirs.

    Building the tree validates every record against the starter schema, so
    a bad spec fails here — before the caller has removed anything.
    """
    tempdir = tempfile.mkdtemp(prefix="ptos_demo_")
    records = os.path.join(tempdir, "records", demo_log_group())
    cut_yr = f"{base.year}.log"
    def _sorted(txt):
        return sorted(line.strip() for line in txt.strip().splitlines() if line.strip())
    try:
        os.makedirs(records)
        rec_lines = [
            _resolve_demo_text(line, base)
            for line in spec.get("records", {}).get("lines", [])
        ]
        problems = []
        schema = _starter_schema() or get_schema()
        for line in rec_lines:
            problems.extend(validate_record(schema, parse_line(line)[1]))
        if problems:
            raise ValueError(
                "starter_demo.toml records fail schema validation:\n  - "
                + "\n  - ".join(problems))
        with open(os.path.join(records, cut_yr), "w", encoding="utf-8") as f:
            f.write("\n".join(rec_lines) + "\n")
        todo = spec.get("todo", {})
        todo_dir = os.path.join(tempdir, "todo")
        os.makedirs(todo_dir)
        with open(os.path.join(todo_dir, "todo.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(_sorted(
                "\n".join(_resolve_demo_text(line, base)
                          for line in todo.get("open", [])))) + "\n")
        with open(os.path.join(todo_dir, "done.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(_sorted(
                "\n".join(_resolve_demo_text(line, base)
                          for line in todo.get("done", [])))) + "\n")
        journal = os.path.join(tempdir, "journal", str(base.year), f"{base.month:02d}")
        os.makedirs(journal)
        for entry in spec.get("journal", []):
            date = _resolve_demo_text(str(entry["date"]), base)
            body = _resolve_demo_text(entry["body"], base)
            with open(os.path.join(journal, f"{date}.md"), "w", encoding="utf-8") as f:
                f.write(body)
        notes = os.path.join(tempdir, "notes")
        for rel, content in spec.get("notes", {}).items():
            path = os.path.join(notes, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(_resolve_demo_text(content, base))
    except Exception:
        shutil.rmtree(tempdir, ignore_errors=True)
        raise
    return tempdir


def _install_demo(tempdir):
    """Install seeded demo content from the temp tree into the data dirs."""
    if os.path.isdir(os.path.join(RECORDS_DIR, "demo")):
        shutil.rmtree(os.path.join(RECORDS_DIR, "demo"))
    for src in os.listdir(tempdir):
        dst = os.path.join(BASE_DIR, src)
        os.makedirs(dst, exist_ok=True)
        for item in os.listdir(os.path.join(tempdir, src)):
            s = os.path.join(tempdir, src, item)
            d = os.path.join(dst, item)
            if os.path.isdir(s):
                if os.path.isdir(d):
                    shutil.rmtree(d)
                shutil.copytree(s, d)
            else:
                with open(s, "rb") as fi, open(d, "wb") as fo:
                    fo.write(fi.read())
    shutil.rmtree(tempdir, ignore_errors=True)


def _merge_demo_lines(dst, src_lines):
    """Append the lines of src_lines missing from dst, keeping existing ones.

    Returns the number of lines actually added.
    """
    existing = _read_lines(dst) if os.path.exists(dst) else []
    merged = list(existing)
    added = 0
    for ln in src_lines:
        if ln in merged:
            continue
        merged.append(ln)
        added += 1
    if added == 0:
        return 0
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write("".join(ln + "\n" for ln in merged))
    return added


def _create_demo_file(dst, src):
    """Write src to dst only when dst does not exist. Returns True if created."""
    if os.path.exists(dst):
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        fo.write(fi.read())
    return True


def _install_demo_merged(tempdir):
    """Install demo content from the temp tree without overwriting user data.

    Records and todo lines are merged (existing lines kept, missing ones
    appended). Journal and note files are created only when absent, so a
    journal entry or note the user wrote is never clobbered. Returns
    {records, todos, done, journal, notes} counts of what was added.
    """
    added = {"records": 0, "todos": 0, "done": 0, "journal": 0, "notes": 0}
    try:
        group = demo_log_group()
        src_records = os.path.join(tempdir, "records", group)
        if os.path.isdir(src_records):
            for name in sorted(os.listdir(src_records)):
                if not name.endswith(".log"):
                    continue
                added["records"] += _merge_demo_lines(
                    os.path.join(RECORDS_DIR, group, name),
                    _read_lines(os.path.join(src_records, name)))
        src_todo = os.path.join(tempdir, "todo")
        if os.path.isdir(src_todo):
            for key, fname in (("todos", "todo.txt"), ("done", "done.txt")):
                src = os.path.join(src_todo, fname)
                if os.path.isfile(src):
                    added[key] += _merge_demo_lines(
                        os.path.join(TODO_DIR, fname), _read_lines(src))
        for key, sub in (("journal", "journal"), ("notes", "notes")):
            root = os.path.join(tempdir, sub)
            if not os.path.isdir(root):
                continue
            base = JOURNAL_DIR if sub == "journal" else NOTES_DIR
            for dirpath, _dirs, files in os.walk(root):
                for name in files:
                    src = os.path.join(dirpath, name)
                    rel = os.path.relpath(src, root)
                    if _create_demo_file(os.path.join(base, rel), src):
                        added[key] += 1
    finally:
        shutil.rmtree(tempdir, ignore_errors=True)
    return added


def reinstall_demo_data():
    """Clear the seeded demo story and install it again with today's dates.

    The replacement story is built and validated *before* anything is
    removed, so a bad spec leaves the workspace untouched instead of
    deleting the old story and then failing to install the new one. The old
    story goes next (marker-based, so only demo content is dropped), which
    keeps a re-install from duplicating itself. The new story is merged into
    existing data: user records, todos, journal entries and notes are kept.
    Returns {removed: {...}, installed: {...}}.

    No-op returning zero counts when the starter demo spec is missing.
    """
    spec = _load_demo_spec()
    if spec is None:
        return {"removed": remove_demo_data(), "installed": None}
    base = today()
    _warn_demo_collisions()
    try:
        tempdir = _seed_temp_demo(spec, base)
    except Exception as e:
        print(f"  Re-install cancelled, nothing was changed:\n  {e}")
        return {"removed": None, "installed": None, "error": str(e)}
    removed = remove_demo_data()
    print("\nRe-installing demo data...")
    added = _install_demo_merged(tempdir)
    print(f"  added  records {added.get('records', 0)}"
          f"  todos {added.get('todos', 0)}"
          f"  done {added.get('done', 0)}"
          f"  journal {added.get('journal', 0)}"
          f"  notes {added.get('notes', 0)}")
    return {"removed": removed, "installed": added}


def demo_data_available():
    """True when the starter demo spec is present (so it could be installed)."""
    return _load_demo_spec() is not None


def _line_count(path):
    """Number of non-empty lines in a file, or 0 when missing."""
    try:
        with open(path, encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return 0


def _count_seeded():
    counts = {}
    demo_dir = os.path.join(RECORDS_DIR, demo_log_group())
    counts["records"] = 0
    if os.path.isdir(demo_dir):
        for f in os.listdir(demo_dir):
            if f.endswith(".log"):
                with open(os.path.join(demo_dir, f), encoding="utf-8") as fh:
                    counts["records"] += sum(1 for line in fh if line.strip())
    counts["todos"] = _line_count(os.path.join(TODO_DIR, "todo.txt"))
    counts["done"] = _line_count(os.path.join(TODO_DIR, "done.txt"))
    counts["journal"] = sum(1 for _, _, files in os.walk(JOURNAL_DIR)
                            for f in files if not _is_writer_leftover(f))
    counts["notes"] = sum(1 for _, _, files in os.walk(NOTES_DIR)
                          for f in files if not _is_writer_leftover(f))
    return counts


def _warn_demo_collisions():
    """Print a heads-up when live config items would also match demo records.

    Advisory only — demo rows are excluded from aggregates on a used workspace
    (see [demo] show), so this is about transparency, not a blocker.
    """
    spec = _load_demo_spec()
    if spec is None:
        return
    if include_demo_records():
        # No real records yet, so nothing to collide with: every matching
        # starter item is simply describing the demo data being installed.
        return
    base = today()
    lines = [_resolve_demo_text(ln, base)
             for ln in spec.get("records", {}).get("lines", [])]
    parsed = []
    for ln in lines:
        p = safe_parse_line(ln)
        if p:
            parsed.append(p[1])
    if not parsed:
        return

    def _hits(expr):
        try:
            return any(apply_where(kv, [expr]) for kv in parsed)
        except Exception:
            return False

    queries = get_queries()

    def _cfg_dicts(prefix):
        return {k.split(".", 1)[1]: v for k, v in queries.items()
                if k.startswith(prefix + ".") and isinstance(v, dict)}

    base_queries = {k: v for k, v in queries.items()
                    if isinstance(v, dict) and v.get("where")
                    and not k.startswith(("board.", "habit.", "threshold.",
                                          "calendar.", "project."))}
    metrics = queries.get("metrics") or {}

    def _metric_ref_collides(ref, seen=None):
        """True when a metric/query reference reads records demo rows match.

        Derived metrics (sum/avg/ratio) are followed down to their base
        queries; cycles are broken with `seen`.
        """
        if not ref or not isinstance(ref, str):
            return False
        seen = seen or set()
        if ref in seen:
            return False
        seen.add(ref)
        if ref in base_queries:
            return _hits(str(base_queries[ref]["where"]))
        m = metrics.get(ref)
        if not isinstance(m, dict):
            return False
        for kind in ("sum", "avg", "count", "formula"):
            dep = m.get(kind)
            if isinstance(dep, str):
                return _metric_ref_collides(dep, seen)
            if isinstance(dep, dict):
                if kind == "ratio" or "ratio" in dep:
                    for r in (dep.get("ratio") or []):
                        if _metric_ref_collides(r, seen):
                            return True
        return _metric_ref_collides(m.get("ratio")[0], seen) \
            if m.get("ratio") else False

    live = []
    for name, q in base_queries.items():
        if _hits(str(q["where"])):
            live.append(f"query '{name}'")
    for name, h in _cfg_dicts("habit").items():
        if any(_hits(str(f)) for f in h.get("filters") or []):
            live.append(f"habit '{name}'")
    for name, t in _cfg_dicts("threshold").items():
        if t.get("where") and _hits(str(t["where"])):
            live.append(f"threshold '{name}'")
        elif _metric_ref_collides(t.get("metric")):
            live.append(f"threshold '{name}'")
    for name, c in _cfg_dicts("calendar").items():
        if any(_hits(str(f)) for f in c.get("filters") or []):
            live.append(f"calendar '{name}'")
    for name, b in _cfg_dicts("board").items():
        cols = b.get("columns") or []
        if any(isinstance(l, dict) and _hits(str(l.get("where") or ""))
               for l in cols) or any(_hits(str(c)) for c in cols
                                      if isinstance(c, str)):
            live.append(f"board '{name}'")
    for name, pr in _cfg_dicts("project").items():
        if any(_hits(str(f)) for f in pr.get("tag_filters") or []):
            live.append(f"project '{name}'")
    if not live:
        return
    print("  Note: these existing config items also match the demo records —")
    print(f"        {', '.join(sorted(live))}")
    print("        Demo rows are excluded from aggregates automatically"
          " (set [demo] show in config.toml to change).")


def _seed_demo_data(demo=None, force=False):
    """Seed starter demo content. No-op on a non-fresh workspace unless forced.

    demo: True/False to force the answer, None to ask (default yes).
    force: skip the fresh-workspace check and merge into existing data
           instead of overwriting it (used by reinstall_demo_data).

    Returns the added counts when force-installing, else None.
    """
    spec = _load_demo_spec()
    if spec is None:
        return
    base = today()
    if not force and not _demo_fresh():
        return
    if demo is None and not force:
        demo = _confirm_demo_seed()
    if not demo:
        print("  Skipped demo data.")
        return
    print("\nSeeding demo data...")
    _warn_demo_collisions()
    tempdir = _seed_temp_demo(spec, base)
    if force:
        added = _install_demo_merged(tempdir)
        print(f"  added  records {added.get('records', 0)}"
              f"  todos {added.get('todos', 0)}"
              f"  done {added.get('done', 0)}"
              f"  journal {added.get('journal', 0)}"
              f"  notes {added.get('notes', 0)}")
    else:
        _install_demo(tempdir)
        added = None
        counts = _count_seeded()
        print(f"  records  {counts.get('records', 0)}"
              f"  todos  {counts.get('todos', 0)}"
              f"  done  {counts.get('done', 0)}"
              f"  journal  {counts.get('journal', 0)}"
              f"  notes  {counts.get('notes', 0)}")
        print("  Remove anytime with:  ptos --remove-demo-data")
        print("  …or Settings -> Data -> Remove demo data")
    return added


def _read_lines(path):
    """Lines of a text file with newlines stripped; [] when unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return []


def _demo_record_is_demo(line):
    """True when a record line carries the demo marker (tag=__demo__).

    The marker is the only signal: it survives the user editing a seeded
    line, so removal never depends on the record still matching the spec.
    """
    if not line.strip():
        return False
    parsed = safe_parse_line(line)
    if not parsed:
        return False
    tags = parsed[1].get("tag") or []
    if isinstance(tags, str):
        tags = [tags]
    return any(str(t).strip() == DEMO_TAG for t in tags)


def _demo_todo_is_demo(line):
    """True when a todo.txt line carries the +__demo__ project."""
    stripped = line.strip()
    if not stripped:
        return False
    return any(p == DEMO_PROJECT for p in re.findall(r"\+(\S+)", stripped))


def _demo_journal_pairs(spec):
    """(date, body, path) for each seeded journal entry, dates resolved."""
    base = today()
    out = []
    for entry in spec.get("journal", []):
        date = _resolve_demo_text(str(entry["date"]), base)
        body = _resolve_demo_text(entry["body"], base)
        path = os.path.join(JOURNAL_DIR, str(base.year),
                            f"{base.month:02d}", f"{date}.md")
        out.append((date, body, path))
    return out


def _demo_dir_empty(demo_dir):
    """True when the demo records folder holds no non-blank content at all."""
    for f in os.listdir(demo_dir):
        path = os.path.join(demo_dir, f)
        if os.path.isdir(path):
            if os.listdir(path):
                return False
        elif any(ln.strip() for ln in _read_lines(path)):
            return False
    return True


def _file_equals(path, text):
    """True when a file's contents exactly match the given text."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read() == text
    except OSError:
        return False


def demo_data_present():
    """True when this workspace still holds seeded demo content.

    A seeded journal file is only counted when its content still matches the
    spec — the demo dates are today/-1d/-3d, exactly where real entries live,
    so mere existence of the date file would leave the Remove button showing
    forever on a workspace the user has since written in.
    """
    spec = _load_demo_spec()
    if spec is None:
        return False
    demo_dir = os.path.join(RECORDS_DIR, demo_log_group())
    if os.path.isdir(demo_dir):
        for f in os.listdir(demo_dir):
            if f.endswith(".log") and any(
                    _demo_record_is_demo(ln)
                    for ln in _read_lines(os.path.join(demo_dir, f))):
                return True
    for path in (os.path.join(TODO_DIR, "todo.txt"),
                 os.path.join(TODO_DIR, "done.txt")):
        if any(_demo_todo_is_demo(ln) for ln in _read_lines(path)):
            return True
    return any(_file_equals(p, body)
               for _d, body, p in _demo_journal_pairs(spec))


def remove_demo_data():
    """Remove seeded demo content.

    - records: every tag=__demo__ line is dropped from the demo log group;
      the folder is deleted when nothing is left, otherwise it is kept
    - todos: lines carrying the +__demo__ project are dropped from todo.txt
      and done.txt; every other line survives untouched
    - journal: seeded date files are deleted only on a verbatim match
    - notes and config are never touched

    Returns {records, todos, done, journal, kept_dir} counts.
    """
    counts = {"records": 0, "todos": 0, "done": 0, "journal": 0, "kept_dir": False}
    spec = _load_demo_spec()
    if spec is None:
        return counts
    group = demo_log_group()
    demo_dir = os.path.join(RECORDS_DIR, group)
    if os.path.isdir(demo_dir):
        for f in os.listdir(demo_dir):
            if not f.endswith(".log"):
                continue
            path = os.path.join(demo_dir, f)
            lines = _read_lines(path)
            kept = [ln for ln in lines if not _demo_record_is_demo(ln)]
            if len(kept) == len(lines):
                continue
            counts["records"] += len(lines) - len(kept)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("".join(ln + "\n" for ln in kept))
        if _demo_dir_empty(demo_dir):
            shutil.rmtree(demo_dir)
            print(f"Removed {counts['records']} demo record line(s) and records/{group}/")
        else:
            counts["kept_dir"] = True
            print(f"Removed {counts['records']} demo record line(s)")
            print(f"Kept records/{group}/ — it contains records you added")
    for key, fname in (("todos", "todo.txt"), ("done", "done.txt")):
        path = os.path.join(TODO_DIR, fname)
        if not os.path.exists(path):
            continue
        lines = _read_lines(path)
        kept = [ln for ln in lines if not _demo_todo_is_demo(ln)]
        if len(kept) == len(lines):
            continue
        counts[key] += len(lines) - len(kept)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("".join(ln + "\n" for ln in kept))
        print(f"Removed {counts[key]} demo line(s) from "
              f"{os.path.relpath(path, BASE_DIR)}")
    for date, body, path in _demo_journal_pairs(spec):
        if os.path.exists(path) and _file_equals(path, body):
            os.remove(path)
            counts["journal"] += 1
            print(f"Removed demo journal entry {date}.md")
    _invalidate_all()
    print("Demo data removed.")
    return counts


def _confirm_demo_seed():
    """Ask whether to seed demo data. Default yes (empty answer, no stdin)."""
    try:
        answer = input(
            "\nInstall demo data? Sample records, todos, journal entries and "
            "notes, so every page has content.\nRemove it anytime with "
            "`ptos --remove-demo-data` or Settings -> Data.\n[Y/n]: ")
    except (EOFError, OSError):
        # No usable stdin (piped/cron/service) - keep the old default.
        print()
        return True
    return not answer.strip().lower().startswith("n")


_STIGNORE = """# PTOS ignore rules — transient files that must never sync
*.tmp
*.bak
*.lock
"""


def init_ptos(demo=None):
    """Initialize PTOS directory structure and config files.
    Creates config/, records/, journal/, templates/ directories and
    writes default config.toml, schema.toml, queries.toml, presets.toml,
    journal.md, and the current year's empty record file.
    Safe to re-run — skips existing files.
    demo: True/False to force/skip the demo-data seed, None to ask."""
    recover_pending_restore()
    print("\nInitializing PTOS...\n")

    for d in [CONFIG_DIR, RECORDS_DIR, JOURNAL_DIR, TEMPLATE_DIR, TODO_DIR]:
        os.makedirs(d, exist_ok=True)

    _write_if_missing(CONFIG_PATH,  _load_starter("config"),  "config/config.toml")
    _write_if_missing(SCHEMA_PATH,  _load_starter("schema"),  "config/schema.toml")
    _write_if_missing(QUERIES_PATH, _load_starter("queries"), "config/queries.toml")
    _write_if_missing(PRESETS_PATH, _load_starter("presets"), "config/presets.toml")
    for _name in ("journal", "weekly_review", "monthly_review",
                  "quarterly_review", "yearly_review"):
        _write_if_missing(
            os.path.join(TEMPLATE_DIR, f"{_name}.md"),
            _load_starter(_name),
            f"templates/{_name}.md"
        )
    _write_if_missing(
        os.path.join(TEMPLATE_DIR, "note.md"),
        _load_starter("note"),
        "templates/note.md"
    )
    for cat in ["book", "audiobook", "youtube"]:
        _write_if_missing(
            os.path.join(TEMPLATE_DIR, f"{cat}.md"),
            _load_starter(cat),
            f"templates/{cat}.md"
        )

    year_log = os.path.join(RECORDS_DIR, f"{today().year}.log")
    if not os.path.exists(year_log):
        open(year_log, "a", encoding="utf-8").close()
        print(f"  created  records/{today().year}.log")
    else:
        print(f"  exists   records/{today().year}.log")

    _write_if_missing(os.path.join(BASE_DIR, ".stignore"), _STIGNORE, ".stignore")

    # Write .ptos_home bootstrap file so PTOS_HOME env var is no longer needed
    if not DESKTOP_MODE:
        import tempfile
        tmp_root = os.path.realpath(tempfile.gettempdir())
        real_base = os.path.realpath(BASE_DIR)
        real_script = os.path.realpath(SCRIPT_DIR)
        in_temp_base = real_base.startswith(tmp_root) or "pytest-of-" in real_base
        in_temp_script = real_script.startswith(tmp_root) or "pytest-of-" in real_script
        if in_temp_base and not in_temp_script:
            print(f"REFUSING to set .ptos_home to a temp directory: {BASE_DIR}")
            print("This looks like a test or debug session, not a real install.")
            print("If this is intentional, set PTOS_HOME manually instead of --init.")
            sys.exit(1)
        bootstrap = os.path.join(SCRIPT_DIR, ".ptos_home")
        with open(bootstrap, "w", encoding="utf-8") as f:
            f.write(BASE_DIR + "\n")
        print(f"  created  {bootstrap}  ->  {BASE_DIR}")

    print("\nDone. Edit config/schema.toml to define your record types.\n")
    
    # Initialize version tracking
    init_version()
    print("Version tracked.")

    # Seed demo data on a brand-new workspace so every page has content.
    # demo=None asks (default yes); False skips (--no-demo-data).
    _seed_demo_data(demo=demo)


def set_home(path):
    """Point PTOS at a different data folder.

    - Expands ~ in the path
    - Creates target dir if missing
    - Copies existing data to target, warns if target already has content
    - Writes path to .ptos_home bootstrap file
    """
    import shutil

    path = os.path.expanduser(path)
    target = os.path.abspath(path)

    if target == os.path.abspath(BASE_DIR):
        print(f"  Already pointing at {target}")
        return

    os.makedirs(target, exist_ok=True)

    migrated = []
    skipped = []
    FOLDERS = ["config", "records", "journal", "templates", "todo",
               "exports", "backups", "notes", "scripts"]
    for folder in FOLDERS:
        src = os.path.join(BASE_DIR, folder)
        dst = os.path.join(target, folder)
        if not os.path.isdir(src):
            continue
        if os.path.isdir(dst):
            if os.listdir(dst):
                skipped.append(f"{folder} (destination not empty, left as-is)")
            else:
                shutil.copytree(src, dst, dirs_exist_ok=True)
                migrated.append(folder)
        else:
            shutil.copytree(src, dst)
            migrated.append(folder)

    bootstrap = os.path.join(SCRIPT_DIR, ".ptos_home")

    print(f"\n  .ptos_home  ->  {target}")
    if migrated:
        print(f"  migrated    ->  {', '.join(migrated)}")
    if skipped:
        print(f"  SKIPPED     ->  {', '.join(skipped)}")
        print(f"  WARNING: some folders were not migrated. Review")
        print(f"  {target} manually before restarting the server,")
        print(f"  or your app may start with missing data.")
        confirm = input("\n  Continue anyway and write .ptos_home? [y/N] ")
        if confirm.strip().lower() != "y":
            print("  Aborted. .ptos_home was not changed.")
            return

    with open(bootstrap, "w", encoding="utf-8") as f:
        f.write(target + "\n")
    print(f"\n  Restart the server to use the new data folder.\n")


def set_user_name(name):
    """Set the user name in config.toml using tomli-w."""
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    if not name or not name.strip():
        sys.exit("Error: Name cannot be empty.")

    name = name.strip()

    if not os.path.exists(CONFIG_PATH):
        sys.exit("Error: config.toml not found. Run 'ptos --init' first.")

    with AtomicWrite(CONFIG_PATH, "config") as w:
        config = tomllib.loads(w.read_text())
        if "user" not in config:
            config["user"] = {}
        config["user"]["name"] = name
        tomli_w.dump(config, w.stream)

    print(f"User name set to: {name}")


# --------------------------------------------------
# Favorites (bookmarks) — surgical [favorites] block writer
# --------------------------------------------------

# Matches the section header whether or not the key is quoted, with any
# surrounding whitespace, inner spaces, and a trailing comment — all legal
# TOML (`[favorites] # links`, `[ "favorites" ]`) that a user can hand-edit.
# Missing any of these used to make save_favorites append a SECOND
# [favorites] table, leaving config.toml unparseable ("Cannot declare
# ('favorites',) twice") and taking the whole app's config down.
_FAVORITES_HEADER_RE = re.compile(r'^\s*\[\s*"?favorites"?\s*\]\s*(#.*)?$')
# Any table header line (used to find where the current section ends).
_TABLE_HEADER_RE = re.compile(r"^\s*\[")


def _favorites_block(items):
    """Render the [favorites] section as a list of text lines (no newline).

    One inline-table entry per line, so the file stays one-favourite-per-line
    and hand editing is obvious. json.dumps produces TOML-compatible basic
    string escapes for the name/url values.
    """
    if not items:
        return ["[favorites]", "items = []"]
    lines = ["[favorites]", "items = ["]
    for it in items:
        name = json.dumps(str(it.get("name", "")), ensure_ascii=False)
        url = json.dumps(str(it.get("url", "")), ensure_ascii=False)
        lines.append(f"  {{ name = {name}, url = {url} }},")
    lines.append("]")
    return lines


def save_favorites(items):
    """Rewrite only the [favorites] block in config.toml.

    Everything outside the block — comments, hand formatting, other
    sections — stays byte-identical. The block itself is regenerated, so
    comments *inside* [favorites] are replaced (the deliberate trade-off:
    a full tomli_w rewrite would drop every comment in the file, and
    favourites are saved often). Missing section is appended at EOF;
    empty list writes an empty items array. Preserves the file's LF/CRLF
    style and trailing newline, writes atomically, then invalidates all
    caches (config changes feed time cycles, row formatting, …) and
    rebaselines the external-change watcher so our own write is not
    reported as foreign.
    """
    if not os.path.exists(CONFIG_PATH):
        sys.exit("Error: config.toml not found. Run 'ptos --init' first.")

    with file_lock(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8", newline="") as f:
            text = f.read()

        newline = "\r\n" if "\r\n" in text else "\n"
        lines = text.split(newline)

        block = _favorites_block(items)

        start = None
        for i, line in enumerate(lines):
            if _FAVORITES_HEADER_RE.match(line):
                start = i
                break

        if start is None:
            # Append at EOF, with one blank line of separation when the file
            # does not already end with a blank line.
            if lines and lines[-1].strip():
                lines.append("")
            lines.extend(block)
        else:
            end = len(lines)
            for j in range(start + 1, len(lines)):
                if _TABLE_HEADER_RE.match(lines[j]):
                    end = j
                    break
            # Walk back over the trailing blank/comment run before the next
            # header: those lines read as the *next* section's preamble, so
            # they must survive (deleting them would eat a user's comment on
            # every star). Only the favourites' own body is regenerated.
            while end > start + 1 and (
                not lines[end - 1].strip()
                or lines[end - 1].lstrip().startswith("#")
            ):
                end -= 1
            lines[start:end] = block

        new_text = newline.join(lines)
        # Safety net, regardless of the header regex: the rewritten file must
        # parse, and must round-trip the exact item list we are saving. Any
        # mismatch means a header form the regex still missed (or a value that
        # does not serialize cleanly) — refuse the write and leave the file
        # untouched rather than produce a config.toml the app cannot load.
        try:
            parsed = tomllib.loads(new_text)
        except tomllib.TOMLDecodeError as e:
            raise PTOSError(
                f"config.toml could not be updated safely; favorites unchanged ({e})")
        saved = parsed.get("favorites", {})
        saved_items = saved.get("items") if isinstance(saved, dict) else None
        if saved_items != items:
            raise PTOSError(
                "config.toml could not be updated safely; favorites unchanged")

        with AtomicWrite(CONFIG_PATH, "config") as w:
            w.stream.write(new_text.encode("utf-8"))
        _invalidate_all()


def validate_date_format(fmt):
    """Validate date format string.
    
    Returns True for presets or valid strftime patterns.
    Raises ValueError for invalid formats.
    """
    import datetime as dt
    presets = ["indian", "us", "eu", "readable", "iso"]
    
    if fmt in presets:
        return True
    
    # Check if it looks like a strftime pattern (contains %)
    if '%' not in fmt:
        raise ValueError(f"Invalid date format '{fmt}': not a preset and contains no strftime directives. "
                         f"Use: indian, us, eu, readable, iso, or a valid strftime pattern starting with %.")
    
    # Basic validation: check for % at end or invalid patterns
    if fmt.endswith('%'):
        raise ValueError(f"Invalid date format '{fmt}': cannot end with %")
    
    # Test if it's a valid strftime pattern
    try:
        test_date = dt.datetime(2026, 4, 15, 10, 30)
        result = test_date.strftime(fmt)
        # If result contains a standalone % (not %% escaped), it's likely invalid
        import re
        if re.search(r'(?<!%)%(?!%)', result):
            raise ValueError(f"Invalid date format '{fmt}': contains unprocessed directives")
        return True
    except (ValueError, AttributeError) as e:
        raise ValueError(f"Invalid date format '{fmt}': {e}. "
                         f"Use: indian, us, eu, readable, iso, or a valid strftime pattern.")


def set_date_format(fmt):
    """Set the date format in config.toml using tomli-w."""
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    if fmt is None or not isinstance(fmt, str):
        sys.exit("Error: Date format must be a string.")

    fmt = fmt.strip()
    if not fmt:
        sys.exit("Error: Date format cannot be empty.")

    try:
        validate_date_format(fmt)
    except ValueError as e:
        sys.exit(str(e))

    if not os.path.exists(CONFIG_PATH):
        sys.exit("Error: config.toml not found. Run 'ptos --init' first.")

    with AtomicWrite(CONFIG_PATH, "config") as w:
        config = tomllib.loads(w.read_text())
        if "display" not in config:
            config["display"] = {}
            if "currency" not in config.get("display", {}):
                config["display"]["currency"] = "₹"
        config["display"]["date_format"] = fmt
        tomli_w.dump(config, w.stream)

    print(f"Date format set to: {fmt}")


def set_currency(symbol):
    """Set the currency symbol in config.toml using tomli-w."""
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    if not symbol or not symbol.strip():
        sys.exit("Error: Currency symbol cannot be empty.")
    symbol = symbol.strip()

    if not os.path.exists(CONFIG_PATH):
        sys.exit("Error: config.toml not found. Run 'ptos --init' first.")

    with AtomicWrite(CONFIG_PATH, "config") as w:
        config = tomllib.loads(w.read_text())
        if "display" not in config:
            config["display"] = {}
        config["display"]["currency"] = symbol
        tomli_w.dump(config, w.stream)

    print(f"Currency symbol set to: {symbol}")


def add_cycle(name, day):
    """Add or replace a custom cycle in config.toml.
    Cycles are stored as {name: start_day} under [cycles]."""
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    name = name.strip()
    if not re.match(r"^[a-z][a-z0-9_-]*$", name):
        sys.exit("Error: Invalid cycle name '%s' — use lowercase letters, digits, dashes, underscores." % name)
    try:
        day = int(day)
    except (TypeError, ValueError):
        sys.exit(f"Error: Cycle day must be an integer 1-31, got '{day}'.")
    if not 1 <= day <= 31:
        sys.exit(f"Error: Cycle day must be 1-31, got {day}.")

    if not os.path.exists(CONFIG_PATH):
        sys.exit("Error: config.toml not found. Run 'ptos --init' first.")

    with AtomicWrite(CONFIG_PATH, "config") as w:
        config = tomllib.loads(w.read_text())
        if "cycles" not in config or not isinstance(config.get("cycles"), dict):
            config["cycles"] = {}
        config["cycles"][name] = day
        tomli_w.dump(config, w.stream)

    print(f"Cycle '{name}' set to start on day {day}.")


AUTH_HASH_SCHEME = "pbkdf2_sha256"
AUTH_HASH_ITERATIONS = 200000


def hash_password(password, iterations=None):
    """Hash a web password for storage in config.toml.

    Returns '<scheme>$<iterations>$<salt_hex>$<hash_hex>'. The iteration count
    lives inside the stored string, so raising it later is just a re-save and
    old hashes keep verifying unchanged.
    """
    import hashlib
    import secrets
    if iterations is None:
        iterations = AUTH_HASH_ITERATIONS
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                                 iterations)
    return f"{AUTH_HASH_SCHEME}${iterations}${salt.hex()}${digest.hex()}"


def is_hashed_password(stored):
    """True if the stored value is a PTOS password hash rather than plaintext."""
    return isinstance(stored, str) and stored.startswith(AUTH_HASH_SCHEME + "$")


def verify_password(stored, password):
    """Constant-time check of a password against a stored value.

    A plaintext value (written by an older PTOS) still compares equal, so an
    existing config keeps working and can be upgraded in place on first login.
    """
    import hashlib
    import hmac
    if not isinstance(stored, str) or not stored or not password:
        return False
    if not is_hashed_password(stored):
        return hmac.compare_digest(stored, password)
    parts = stored.split("$")
    if len(parts) != 4:
        return False
    _, iterations, salt_hex, hash_hex = parts
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                                     int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def upgrade_auth_password(username, password):
    """Replace a legacy plaintext password in config.toml with a hash.

    Called after a successful login against a plaintext config. A failure to
    persist must never deny access, so it is reported, not raised.
    """
    try:
        import tomli_w
    except ImportError:
        return False
    try:
        with AtomicWrite(CONFIG_PATH, "config") as w:
            config = tomllib.loads(w.read_text())
            auth = config.get("auth") or {}
            if auth.get("username") != username:
                return False
            if is_hashed_password(auth.get("password")):
                return False
            auth["password"] = hash_password(password)
            config["auth"] = auth
            tomli_w.dump(config, w.stream)
        return True
    except Exception:
        return False


def set_auth(username, password):
    """Set HTTP Basic Auth credentials in config.toml.
    Preserves the existing 'enabled' flag (defaults to true if absent).
    The password is stored as a salted PBKDF2-SHA256 hash, never in plaintext."""
    try:
        import tomli_w
    except ImportError:
        sys.exit("tomli-w not installed: pip install tomli-w")

    if not username or not username.strip():
        sys.exit("Error: Username cannot be empty.")
    if not password or not password.strip():
        sys.exit("Error: Password cannot be empty.")

    if not os.path.exists(CONFIG_PATH):
        sys.exit("Error: config.toml not found. Run 'ptos --init' first.")

    with AtomicWrite(CONFIG_PATH, "config") as w:
        config = tomllib.loads(w.read_text())
        auth = config.setdefault("auth", {})
        enabled = auth.get("enabled", True)
        auth.update({"enabled": enabled, "username": username.strip(),
                     "password": hash_password(password)})
        tomli_w.dump(config, w.stream)

    print("Auth credentials set.")
    print("  Password stored as a salted PBKDF2-SHA256 hash in "
          "config/config.toml.")


# --------------------------------------------------
# Board / Kanban helpers
# --------------------------------------------------

def filter_fields_for_type(type_name, schema=None):
    """Get all field names applicable to a given record type.
    Returns sorted list including 'date', 'type', global fields,
    and type-specific fields."""
    if schema is None:
        schema = get_schema()
    fields = {"date", "type"}
    gf = get_global_fields(schema)
    fields.update(gf.keys())
    tdef = schema.get("type", {}).get(type_name, {})
    fields.update(tdef.get("fields", {}).keys())
    fields.update(tdef.get("required", []))
    for cond_field in tdef.get("conditions", {}):
        fields.add(cond_field)
    return sorted(fields)


def get_column_field_overlap(types, schema=None):
    """Find common shared fields between multiple record types.
    Returns sorted list of field names present in ALL given types."""
    if not types:
        return []
    if schema is None:
        schema = get_schema()
    type_sets = []
    for t in types:
        type_sets.append(set(filter_fields_for_type(t, schema)))
    common = set.intersection(*type_sets) if type_sets else set()
    return sorted(common)


def classify_paste(raw):
    """Classify raw clipboard text as Kind A (valid PTOS line) or Kind B (free-form).

    Returns (kind, detail) where kind is 'line' or 'freeform'.
    For 'line': detail is (date, kv, note) tuple from safe_parse_line.
    For 'freeform': detail is the stripped text.
    Raises SystemExit on empty input or multi-line input."""
    text = (raw or "").strip()
    if not text:
        sys.exit("Error: empty input")
    if "\n" in text:
        lines = [l for l in text.splitlines() if l.strip()]
        if len(lines) > 1:
            sys.exit("Error: multi-line input not supported in v1 (paste one line at a time)")
    parsed = safe_parse_line(text)
    if parsed and parsed[1].get("type"):
        return "line", parsed
    return "freeform", text


def validate_and_append_line(date_override=None, dry_run=False, _parsed=None, _raw=None):
    """Kind A: validate a parsed PTOS line and append if valid.

    _parsed: optional (date, kv, note) tuple from safe_parse_line.
    _raw: optional raw text to parse (used when _parsed is None).
    Returns dict with ok, line, filepath, lineno (or problems on failure)."""
    if _parsed is None:
        if _raw is None:
            sys.exit("Error: no input")
        _parsed = safe_parse_line(_raw)
        if _parsed is None:
            sys.exit("Error: could not parse as a PTOS record line")
    d, kv, note = _parsed
    if not d:
        d = str(dt.date.today()) if date_override is None else date_override
    elif date_override:
        d = date_override
    else:
        d = str(d)
    schema = get_schema()
    problems = validate_record(schema, kv)
    if problems:
        return {"ok": False, "problems": problems}
    line = build_record_line(d, kv, note)
    if dry_run:
        return {"ok": True, "line": line, "dry_run": True}
    filepath, lineno = append_record(line, return_position=True)
    return {"ok": True, "line": line, "filepath": filepath, "lineno": lineno}


# --------------------------------------------------
# Backward-compatible CLI entry point
# --------------------------------------------------
# ptos.py can still be run directly: python ptos.py [args]
# The real CLI implementation now lives in ptos_cli.py.

if __name__ == "__main__":
    from ptos_cli import main
    main()
