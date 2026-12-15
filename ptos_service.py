"""
ptos_service.py  â€”  Service layer for PTOS
==========================================
This layer orchestrates between web (HTTP) and engine (file I/O).
Returns dicts/lists instead of printing. Zero UI knowledge.

API CONTRACT:
-------------
Public functions should accept/return business objects, not file concepts.
DO NOT expose in public API: filepath, lineno, raw_line, old_line

Public API:
- get_schema() â†’ dict
- get_records(filters, time, search) â†’ List[dict]
- edit_record(context, changes, note) â†’ result
- append_record(record) â†’ result
- get_dashboard(), get_metric(), get_due() â†’ business objects

Used by ptos_web.py (Flask).
ptos.py CLI is unchanged and does not use this file.
"""

import sys
import os
import re
import glob
import functools
import logging
import threading
import time
import datetime as dt
import dataclasses
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# â”€â”€ patch sys.exit BEFORE importing ptos so it never kills the process â”€â”€â”€â”€â”€â”€â”€â”€

def _disp(s):
    """Convert underscore-separated value to space-separated for display only."""
    return str(s).replace("_", " ") if s is not None else ""


def _safe_exit(msg=""):
    raise PTOSError(str(msg))

# _safe_exit is installed per-request in ptos_web.py via before_request/teardown_request
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

import ptos
import ptos_widgets

PTOSError = ptos.PTOSError

log = logging.getLogger("ptos_service")


class NoteConflictError(PTOSError):
    """svc_save_file's base_rev no longer matches the file (another tab, a
    synced device, or an id insertion). Carries the current rev so the
    client can offer Overwrite/Reload â€” web maps it to HTTP 409."""
    def __init__(self, msg, rev):
        super().__init__(msg)
        self.rev = rev


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Path constants (read-only aliases to engine paths)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

JOURNAL_DIR = ptos.JOURNAL_DIR
RECORDS_DIR = ptos.RECORDS_DIR
BACKUP_DIR = ptos.BACKUP_DIR
BASE_DIR = ptos.BASE_DIR
SCHEMA_PATH = ptos.SCHEMA_PATH
QUERIES_PATH = ptos.QUERIES_PATH


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Internal wrappers for engine file operations
# Centralizes file I/O for easier future changes
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def _update_record_in_file(filepath, old_line, new_line, lineno):
    """Update record in file - wraps engine file operations.

    Args:
        filepath: Path to the record file
        old_line: Original record line
        new_line: New record line (or None to delete)
        lineno: Line number for precise targeting
    """
    ptos.rewrite_line_in_file(filepath, old_line, new_line, lineno=lineno)


# â”€â”€ Cache manager â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Each resource maps to its cache key + dependent keys invalidated together.

_CACHE_MAP = {
    "schema":   ["schema", "derived_fields", "numeric_fields", "datetime_fields"],
    "queries":  ["queries"],
    "config":   ["config"],
    "presets":  ["presets"],
}


def invalidate(resource):
    """Invalidate cache for a resource and all its dependents.

    Args:
        resource: One of "schema", "queries", "config", "presets",
                  or a list/tuple of such keys.
    """
    if isinstance(resource, str):
        resource = [resource]
    keys = set()
    for r in resource:
        keys.update(_CACHE_MAP.get(r, [r]))
    for key in keys:
        ptos._CACHE.pop(key, None)


def invalidate_all():
    """Invalidate every cached resource (e.g. after restore)."""
    for key in list(ptos._CACHE.keys()):
        ptos._CACHE.pop(key, None)
    ptos.bump_records_gen()
    ptos.rebaseline_external_watch()


def invalidate_cache(keys):
    """Backwards-compatible wrapper. Prefer invalidate() for new code."""
    invalidate(keys)


def _invalidate_history_cache(rtype=None, rtypes=None):
    """Clear every record-derived cache after a write.

    A local write and an external (synced) change are indistinguishable at
    the disk level, and a write may absorb a foreign change that landed just
    before it. So a write clears ALL record-derived caches rather than only the
    written type's â€” otherwise an absorbed change to another type (or a newly
    delivered log file) would stay invisible until the suggestion TTL expired.
    *rtype* / *rtypes* are accepted for call-site compatibility but do not
    narrow the clear.
    """
    for key in list(ptos._CACHE.keys()):
        if (key.startswith(("history:", "habit:", "calendar:",
                            "frwl:", "recs:", "pf:", "row:"))
                or key in ("log_files", "demo_has_real")):
            ptos._CACHE.pop(key, None)
            _SUGGESTION_STAMP.pop(key, None)
    ptos.bump_records_gen()
    # We just wrote the files ourselves: capture the post-write state so our own
    # write is not reported as foreign, but a change landing after this point is.
    ptos.rebaseline_external_watch()


# â”€â”€ data-changed notification (scoped widget refresh) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Write paths notify a hook so the web layer can broadcast an SSE
# ``data-changed`` event with a scope ("records" | "todo" | "notes" | "config").
# The service stays SSE-agnostic: ptos_web installs the hook at import, the CLI
# leaves it unset and every emit is a no-op, and a broken listener can never
# fail a write that already succeeded on disk.

_DATA_CHANGED_HOOK = None


def set_data_changed_hook(fn):
    """Install the ``scope -> None`` callback (or ``None`` to clear)."""
    global _DATA_CHANGED_HOOK
    _DATA_CHANGED_HOOK = fn


def _emit_changed(*scopes):
    """Notify the installed hook once per scope. Never raises."""
    hook = _DATA_CHANGED_HOOK
    if hook is None:
        return
    for scope in scopes:
        try:
            hook(scope)
        except Exception:
            pass


def scope_for_data_path(rel_path):
    """Map a path inside the data folder to a data-changed scope.

    Contract: **data-folder paths only** (``records/``, ``todo/``,
    ``notes/``, ``config/`` as a folder inside the data folder, absolute
    or relative). Note-save paths are notes-*folder*-relative and must
    NOT come through here â€” ``config/x.md`` means a notes subfolder named
    ``config``, which would mis-scope to ``config``; those writers emit
    ``"notes"`` directly (see ``svc_save_file``). Accepts absolute or
    relative paths and either separator. The *outermost* known folder
    wins, so ``notes/config/x.md`` is ``notes``, not ``config``.
    "journal/" maps to ``None``: no widget reads journals yet (a journal widget
    ships in a later phase), so a journal write must not refresh anything.
    """
    parts = [seg for seg in str(rel_path).replace("\\", "/").split("/") if seg]
    for seg in parts[:-1]:
        low = seg.lower()
        if low in ("records", "todo", "notes", "config"):
            return low
    return None


# â”€â”€ Browse-result cache (bounded) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# get_records stores its fully-built result under a ``recs:`` key so a repeated
# browse doesn't re-scan and re-parse the whole record set. The cache lives in
# ptos._CACHE so every existing invalidation path (service writes, engine
# _invalidate, external-change detection) drops it for free. Entries are capped
# and evicted least-recently-used, since one session can generate a lot of
# distinct filter permutations.

_RECS_MAX = 40


def _recs_get(key):
    value = ptos._CACHE.get(key)
    if value is not None:
        # Refresh recency so the LRU cap keeps hot filters.
        ptos._CACHE.pop(key, None)
        ptos._CACHE[key] = value
    return value


def _recs_put(key, value):
    ptos._CACHE.pop(key, None)
    ptos._CACHE[key] = value
    recs_keys = [k for k in ptos._CACHE
                 if isinstance(k, str) and k.startswith("recs:")]
    for old in recs_keys[:-_RECS_MAX]:
        ptos._CACHE.pop(old, None)


def _copy_records_result(result):
    """Isolated copy of a get_records result for a caller to decorate.

    The top-level dict and each row dict (plus the column/records lists) are
    copied so callers can add ``kind``/``query_name`` keys or mutate a row
    without touching the cached object. Row values are shared by reference, so
    the copy is O(rows) but does not touch field values.
    """
    out = dict(result)
    if isinstance(result.get("records"), list):
        out["records"] = [dict(r) for r in result["records"]]
    if isinstance(result.get("columns"), list):
        out["columns"] = list(result["columns"])
    return out


def _row_from_parsed_cached(line, d, kv, note, dt_fields):
    """Built UI row body for one record, memoized by raw line content.

    A row is a pure function of the record's line (its fields + date, the
    configured date format, and the schema's derived-field rules), so the raw
    line is a complete cache key: two identical records share one row, and an
    edited record yields a new key instead of a stale hit. Schema/config
    changes clear ``row:`` keys through the same invalidation sweep as
    ``recs:``. Callers must copy the returned dict (get_records attaches the
    per-occurrence location) and never mutate it.
    """
    key = "row:" + line
    base = ptos._CACHE.get(key)
    if base is None:
        base = _build_row_from_parsed(d, kv, note, dt_fields=dt_fields)
        if not base:
            return None
        ptos._CACHE[key] = base
    return base


# â”€â”€ Suggestion cache TTL â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Own-type writes drop a type's suggestion caches immediately (see
# _invalidate_history_cache), so the TTL is only a backstop for the writes that
# can't say what they touched: the /editor free-text rewrites (which call the
# engine directly and bypass the service), and a path that writes a log file
# through some route nobody remembered to hook. Without it, a single unhooked
# write left the Add form's dropdowns serving pre-write suggestions until the
# process restarted.

_SUGGESTION_STAMP = {}
_monotonic = time.monotonic


def _suggestion_ttl():
    """Seconds a history/conditional-suggestion cache entry may be reused.
    ``[cache] suggestion_ttl_seconds``; default 300, ``0`` disables the TTL."""
    try:
        raw = ptos.get_config().get("cache", {}).get("suggestion_ttl_seconds", 300)
    except Exception:
        return 300
    try:
        ttl = int(raw)
    except (TypeError, ValueError):
        return 300
    return ttl if ttl >= 0 else 300


def _suggestion_cached(key):
    """Return the cached value for *key* if it is present and not aged out,
    else None (and drop the entry so the next call rebuilds it)."""
    value = ptos._CACHE.get(key)
    if value is None:
        _SUGGESTION_STAMP.pop(key, None)
        return None
    ttl = _suggestion_ttl()
    if ttl <= 0:
        return value
    stamp = _SUGGESTION_STAMP.get(key)
    if stamp is None or (_monotonic() - stamp) >= ttl:
        ptos._CACHE.pop(key, None)
        _SUGGESTION_STAMP.pop(key, None)
        return None
    return value


def _suggestion_store(key, value):
    ptos._CACHE[key] = value
    _SUGGESTION_STAMP[key] = _monotonic()
    return value


def _cycles():
    return ptos.get_config().get("cycles", {})


def _resolve_time(code):
    try:
        return ptos.resolve_time(code or "tm", _cycles())
    except Exception as e:
        raise PTOSError(f"Invalid time '{code}': {e}")


def build_field_types(schema):
    """Field-name â†’ {is_int, is_date, is_month, is_datetime} for RecordTable."""
    ft = {}
    def _set(fname, ftype):
        ft[fname] = {"is_int": ftype == "int", "is_date": ftype == "date",
                      "is_month": ftype == "month", "is_datetime": ftype == "datetime"}
    for fname, fmeta in schema.get("fields", {}).items():
        if isinstance(fmeta, dict):
            _set(fname, fmeta.get("type", ""))
    for tdef in schema.get("type", {}).values():
        for fname, fdef in tdef.get("fields", {}).items():
            if isinstance(fdef, dict) and fname not in ft:
                _set(fname, fdef.get("type", ""))
    _set("date", "date")
    return ft


def build_period_label(time_code, custom_time, cycles, from_date=None, to_date=None):
    """Build a human-readable label from a time code (moved from ptos_web).

    Examples:
      "tm"     â†’ "This month"
      "tw"     â†’ "This week"
      "tq"     â†’ "This quarter"
      "all"    â†’ "All time"
      "2026-04"â†’ "Apr 2026"
      "2026"   â†’ "2026"
      "2026-04-15" â†’ "15 Apr 2026"
      "clinic" â†’ "Clinic"
      "custom" â†’ "Custom"
    """
    labels = {
        "td": "Today", "yd": "Yesterday",
        "tw": "This week", "lw": "Last week",
        "tm": "This month", "lm": "Last month",
        "tq": "This quarter", "lq": "Last quarter",
        "ty": "This year", "ly": "Last year",
        "all": "All time",
    }
    if time_code in labels:
        return labels[time_code]
    if time_code == "range":
        if from_date or to_date:
            parts = []
            if from_date:
                d = dt.date.fromisoformat(from_date) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", from_date) else None
                parts.append("From " + (f"{d.day} {d.strftime('%b %Y')}" if d else from_date))
            if to_date:
                d = dt.date.fromisoformat(to_date) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", to_date) else None
                parts.append("to " + (f"{d.day} {d.strftime('%b %Y')}" if d else to_date))
            return " ".join(parts)
        return "Date range"
    if re.fullmatch(r"\d{4}", time_code):
        return time_code
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", time_code):
        year, month, day = int(time_code[:4]), int(time_code[5:7]), int(time_code[8:10])
        return f"{day} {dt.date(year, month, 1).strftime('%b %Y')}"
    if re.fullmatch(r"\d{4}-\d{2}", time_code):
        year, month = int(time_code[:4]), int(time_code[5:7])
        return dt.datetime(year, month, 1).strftime("%b %Y")
    for cycle_name in (cycles or {}).keys():
        if time_code == cycle_name or time_code.startswith(cycle_name + "-"):
            return cycle_name.capitalize()
    if time_code in ("custom", "year", "month", "date") and custom_time:
        if re.fullmatch(r"\d{4}-\d{2}", custom_time):
            year, month = int(custom_time[:4]), int(custom_time[5:7])
            return dt.datetime(year, month, 1).strftime("%b %Y")
        if re.fullmatch(r"\d{4}", custom_time):
            return custom_time
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", custom_time):
            year, month, day = int(custom_time[:4]), int(custom_time[5:7]), int(custom_time[8:10])
            return f"{day} {dt.date(year, month, 1).strftime('%b %Y')}"
        return "Custom"
    return "Custom"


def _parse_record(line, format_date=True):
    """Parse a raw log line into a flat dict suitable for UI rendering.
    Derived fields from schema are computed and added as virtual columns.
    """
    parsed = ptos.safe_parse_line(line)
    if not parsed:
        return None
    return _build_row_from_parsed(*parsed, format_date=format_date)


def _build_row_from_parsed(d, kv, note, format_date=True, dt_fields=None):
    """Build a UI row dict from an already-parsed (date, kv, note) triple.

    Mirrors _parse_record but skips re-parsing the raw line, so callers that
    already parsed a line (scan_records(return_parsed=True)) pay the cost once.
    """
    row = {"date": fmt_date(d) if format_date else str(d)}
    _dt_fields = dt_fields if dt_fields is not None else set(ptos.datetime_fields())
    for k, v in kv.items():
        raw = ", ".join(v) if isinstance(v, list) else str(v)
        if k in _dt_fields and raw:
            try:
                import datetime as _dt_mod
                parsed_dt = _dt_mod.datetime.fromisoformat(raw)
                row[k] = parsed_dt.strftime("%d-%b-%Y %H:%M")
            except (ValueError, TypeError):
                row[k] = raw
        else:
            row[k] = raw
    # append derived fields â€” pass record date for date arithmetic
    computed = ptos.compute_derived(kv, record_date=d)
    for fname, val in computed.items():
        if val is not None:
            row[fname] = str(val) if not isinstance(val, str) else val
    if note:
        row["note"] = note
    return row


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Configuration (service layer wrappers)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def get_config():
    """Get PTOS configuration.

    Returns:
        dict: Configuration as dict loaded from config.toml.
    """
    return ptos.get_config()


def save_config(config_dict):
    """Save PTOS configuration atomically with backup.

    Args:
        config_dict: Configuration dict to save to config.toml.

    Returns:
        dict: Result with ok and message.
    """
    try:
        import tomli_w
        os.makedirs(os.path.dirname(ptos.CONFIG_PATH), exist_ok=True)
        with ptos.AtomicWrite(ptos.CONFIG_PATH, "config") as w:
            tomli_w.dump(config_dict, w.stream)
        _emit_changed("config")
        return {"ok": True, "message": "Settings saved"}
    except Exception as e:
        return {"ok": False, "message": str(e)}


# â”€â”€ Favorites (bookmarks) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

_FAV_MAX = 100


def _valid_fav_url(url):
    r"""Internal PTOS path + optional query â€” the single internal-URL
    validator, shared with `_safe_return_to`.

    Browsers treat `\` like `/` and strip tab/newline/control characters,
    so `/\evil.com` or `/<TAB>/evil.com` would resolve off-site when
    rendered as `a.href`; both are rejected here, along with any URL that
    parses with a scheme or netloc.
    """
    if not isinstance(url, str):
        return False
    url = url.strip()
    if not url.startswith("/") or url.startswith("//") or len(url) > 2048:
        return False
    if "\\" in url:
        return False
    if any(ord(c) < 32 or ord(c) == 127 for c in url):
        return False
    parts = urllib.parse.urlsplit(url)
    return not parts.scheme and not parts.netloc


def _valid_fav_name(name):
    if not isinstance(name, str):
        return False
    name = name.strip()
    return bool(name) and len(name) <= 200


def _clean_fav_items(items):
    """Filter a raw config items list down to valid {name, url} dicts."""
    out = []
    if not isinstance(items, list):
        return out
    for it in items:
        if not isinstance(it, dict):
            continue
        name, url = it.get("name"), it.get("url")
        if _valid_fav_name(name) and _valid_fav_url(url):
            out.append({"name": name.strip(), "url": url.strip()})
    return out


def get_favorites():
    """List configured favourites, in display order.

    Defensive: a hand-edited or synced-in bad entry is skipped rather
    than breaking the sidebar.
    """
    cfg = ptos.get_config()
    return _clean_fav_items(cfg.get("favorites", {}).get("items"))


def _save_fav_items(items):
    ptos.save_favorites(items)
    return get_favorites()


def add_favorite(name, url):
    """Add (or rename-by-re-starring) a favourite; URL is the identity."""
    if not _valid_fav_name(name):
        raise PTOSError("Favorite name cannot be empty.")
    if not _valid_fav_url(url):
        raise PTOSError("Favorite path must start with '/' (a PTOS page).")
    name, url = name.strip(), url.strip()
    items = get_favorites()
    for it in items:
        if it["url"] == url:
            it["name"] = name
            return _save_fav_items(items)
    if len(items) >= _FAV_MAX:
        raise PTOSError(f"Too many favorites (max {_FAV_MAX}).")
    items.append({"name": name, "url": url})
    return _save_fav_items(items)


def remove_favorite(url):
    """Remove the favourite pointing at url (no-op if absent)."""
    if not _valid_fav_url(url):
        raise PTOSError("Favorite path must start with '/' (a PTOS page).")
    url = url.strip()
    items = [it for it in get_favorites() if it["url"] != url]
    return _save_fav_items(items)


def rename_favorite(url, name):
    """Rename the favourite pointing at url."""
    if not _valid_fav_url(url):
        raise PTOSError("Favorite path must start with '/' (a PTOS page).")
    if not _valid_fav_name(name):
        raise PTOSError("Favorite name cannot be empty.")
    url, name = url.strip(), name.strip()
    items = get_favorites()
    found = False
    for it in items:
        if it["url"] == url:
            it["name"] = name
            found = True
    if not found:
        raise PTOSError("Favorite not found.")
    return _save_fav_items(items)


def move_favorite(url, direction):
    """Move one favourite up or down the list."""
    if not _valid_fav_url(url):
        raise PTOSError("Favorite path must start with '/' (a PTOS page).")
    if direction not in ("up", "down"):
        raise PTOSError("Direction must be 'up' or 'down'.")
    url = url.strip()
    items = get_favorites()
    idx = next((i for i, it in enumerate(items) if it["url"] == url), -1)
    if idx < 0:
        raise PTOSError("Favorite not found.")
    j = idx - 1 if direction == "up" else idx + 1
    if 0 <= j < len(items):
        items[idx], items[j] = items[j], items[idx]
    return _save_fav_items(items)


def _retarget_notes_url(url, old_rel, new_rel, is_folder):
    """Return url's notes path rewritten for a rename, or None if it
    does not reference the renamed entry. Only the two notes prefixes
    are handled; matching is on whole path segments after
    percent-decoding, so Projects/Job never touches Projects/Job2."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme or parts.netloc:
        return None
    for prefix in ("/notes/edit/", "/notes/browse/"):
        if not parts.path.startswith(prefix):
            continue
        rel = urllib.parse.unquote(parts.path[len(prefix):])
        if is_folder:
            if rel == old_rel:
                new_path = new_rel
            elif rel.startswith(old_rel + "/"):
                new_path = new_rel + rel[len(old_rel):]
            else:
                continue
        else:
            if rel != old_rel:
                continue
            new_path = new_rel
        rebuilt = prefix + urllib.parse.quote(new_path, safe="/")
        if parts.query:
            rebuilt += "?" + parts.query
        if parts.fragment:
            rebuilt += "#" + parts.fragment
        return rebuilt
    return None


def update_favorites_after_rename(old_rel, new_rel, is_folder):
    """Rewrite favorites that point at a renamed note or folder.
    Returns how many favorites were updated; 0 (and no config write)
    when nothing matches. Names, order and the rest of config.toml are
    untouched â€” the existing surgical writer does the write. If a
    rewritten URL collides with another favorite's URL, the later one
    is dropped (the URL is the identity)."""
    items = get_favorites()
    rewritten = set()
    out = []
    for i, it in enumerate(items):
        rebuilt = _retarget_notes_url(it["url"], old_rel, new_rel, is_folder)
        if rebuilt is None:
            out.append(it)
            continue
        rewritten.add(i)
        out.append({"name": it["name"], "url": rebuilt})
    if not rewritten:
        return 0
    seen = set()
    deduped = []
    kept_rewrites = 0
    for i, it in enumerate(out):
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        deduped.append(it)
        if i in rewritten:
            kept_rewrites += 1
    _save_fav_items(deduped)
    return kept_rewrites


def _update_project_notes_path_after_rename(old_rel, new_rel):
    """Rewrite any project notes_path that points at a renamed folder
    (exact match or under old_rel/). Returns how many were updated."""
    with ptos.file_lock(ptos.QUERIES_PATH):
        data = _load_queries_toml()
        updates = []
        for key, entry in data.items():
            if not key.startswith("project.") or not isinstance(entry, dict):
                continue
            notes_path = entry.get("notes_path", "")
            if not isinstance(notes_path, str) or not notes_path:
                continue
            if notes_path == old_rel:
                new_path = new_rel
            elif notes_path.startswith(old_rel + "/"):
                new_path = new_rel + notes_path[len(old_rel):]
            else:
                continue
            updates.append((key, new_path))
        for key, new_path in updates:
            _write_queries_toml_key(key, {**data[key], "notes_path": new_path})
    return len(updates)


def get_schema():
    """Get record schema definition.

    Returns:
        dict: Schema loaded from schema.toml with types, fields, and options.
    """
    return ptos.get_schema()


def get_presets():
    """Get saved presets.

    Returns:
        dict: Presets loaded from presets.toml.
    """
    return ptos.get_presets()


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Write operations (atomic)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def append_record(line):
    """Append a record line to the appropriate year log file.

    Args:
        line: Record line string to append.

    Returns:
        dict: Result with ok and message.
    """
    try:
        result = ptos.append_record(line)
        _invalidate_history_cache(rtype=_line_type(line))
        _emit_changed("records")
        return result
    except Exception as e:
        raise PTOSError(str(e))


def write_file(filepath, content):
    """Write content to a file atomically.

    Args:
        filepath: Path to file to write.
        content: String content to write.

    Returns:
        None
    """
    try:
        return ptos.atomic_write(filepath, content)
    except Exception as e:
        raise PTOSError(str(e))


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Backup operations
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def backup_full():
    """Create a full backup of records/, config/, and templates/ folders.

    Returns:
        str: Path to the created backup ZIP file.
    """
    try:
        backup_path = ptos.backup_data()
        return {"ok": True, "path": backup_path}
    except Exception as e:
        raise PTOSError(str(e))


def backup_config_only():
    """Create a config-only backup ZIP.

    Returns:
        str: Path to the created backup ZIP file.
    """
    try:
        backup_path = ptos.backup_config()
        return {"ok": True, "path": backup_path}
    except Exception as e:
        raise PTOSError(str(e))


def get_backup_preview():
    """Get preview of what will be backed up.

    Returns:
        dict: Preview information about backup contents.
    """
    try:
        preview = ptos.get_backup_preview()
        return {"ok": True, "preview": preview}
    except Exception as e:
        raise PTOSError(str(e))


def get_restore_preview(filename):
    """Get preview of what will be restored from a backup file.

    Args:
        filename: Name of backup file to preview.

    Returns:
        dict: Preview information about backup contents.
    """
    try:
        if not ptos._valid_backup_name(filename):
            raise PTOSError(f"Invalid backup name: {filename!r}")
        backup_path = os.path.join(ptos.BACKUP_DIR, filename)
        preview = ptos.get_restore_preview(backup_path)
        return {"ok": True, "preview": preview}
    except Exception as e:
        raise PTOSError(str(e))


def list_backups():
    """List all backup files.

    Returns:
        list: List of tuples (filename, created_datetime, type).
              type is 'full' or 'config'.
    """
    return ptos.list_backups()


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Demo data
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def demo_data_present():
    """True when the workspace still holds seeded demo content."""
    try:
        return bool(ptos.demo_data_present())
    except Exception as e:
        raise PTOSError(str(e))


def remove_demo_data():
    """Remove seeded demo content (tag=__demo__ records, +__demo__ todos, demo journal).

    Notes and config are never touched, and any line the user added survives.

    Returns:
        dict: {ok, removed: {records, todos, done, journal}, kept_dir, message}
    """
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            counts = ptos.remove_demo_data()
    except Exception as e:
        raise PTOSError(str(e))
    _invalidate_history_cache()
    _emit_changed("records", "todo", "notes")
    counts = counts or {}
    return {
        "ok": True,
        "removed": {k: counts.get(k, 0)
                    for k in ("records", "todos", "done", "journal")},
        "kept_dir": bool(counts.get("kept_dir")),
        "message": buf.getvalue().strip() or "Demo data removed.",
    }


def demo_data_available():
    """True when the starter demo spec is present (so it could be installed)."""
    try:
        return bool(ptos.demo_data_available())
    except Exception as e:
        raise PTOSError(str(e))


def reinstall_demo_data():
    """Clear the seeded demo story and re-install it with today's dates.

    Only demo content is cleared; the new story is merged into existing data,
    so user records, todos, journal entries and notes are kept. Journal and
    note files are created only when absent â€” never overwritten.

    Returns:
        dict: {ok, removed: {...}, installed: {...} or None, message}
    """
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            result = ptos.reinstall_demo_data()
    except Exception as e:
        raise PTOSError(str(e))
    _invalidate_history_cache()
    if not (result or {}).get("error"):
        _emit_changed("records", "todo", "notes")
    removed = (result or {}).get("removed") or {}
    installed = (result or {}).get("installed")
    return {
        "ok": True,
        "removed": {k: removed.get(k, 0)
                    for k in ("records", "todos", "done", "journal")},
        "installed": None if installed is None else {
            k: installed.get(k, 0)
            for k in ("records", "todos", "done", "journal", "notes")},
        "message": buf.getvalue().strip() or "Demo data re-installed.",
    }


def delete_backup(filename):
    """Delete a backup file.

    Args:
        filename: Name of backup file to delete.

    Returns:
        bool: True on success.
    """
    try:
        return ptos.delete_backup(filename)
    except Exception as e:
        raise PTOSError(str(e))


def restore_full(zip_path):
    """Restore data from a full backup ZIP.

    Args:
        zip_path: Path to backup ZIP file.

    Returns:
        None
    """
    try:
        ptos.restore_data(zip_path)
        return {"ok": True}
    except Exception as e:
        raise PTOSError(str(e))


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Records
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# History suggestions
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def _history_window_months():
    """[history] window_months: months of history to scan, 0 = all time.
    Missing, garbage or negative values fall back to 24."""
    try:
        raw = ptos.get_config().get("history", {}).get("window_months", 24)
    except Exception:
        return 24
    try:
        months = int(raw)
    except (TypeError, ValueError):
        return 24
    if months < 0:
        return 24
    return months


def _history_start(months):
    """First day of the month *months* ago (dt.date.min when 0 = all time)."""
    if months <= 0:
        return dt.date.min
    today = ptos.today()
    y = today.year
    m = today.month - months
    while m <= 0:
        m += 12
        y -= 1
    return dt.date(y, m, 1)


def _empty_history_aggregate():
    return {"tags": [], "field_values": {}, "field_defaults": {},
            "tags_by_field_value": {}, "cascade": {}}


def _build_history_suggestions(rtype):
    """Scan records of the given type (within [history] window_months) and
    aggregate suggestion data. Expensive part (file scan) â€” cached by
    get_history_suggestions. Returns the scan-derived aggregates; filtered_tags
    is computed per-call by _apply_context_filter since it depends on the
    per-request context_record.

    A single `return_parsed` pass builds free-text values, option defaults,
    per-field tags and the cascade co-occurrence together, so
    get_conditional_suggestions needs no scan of its own."""
    try:
        schema      = ptos.get_schema()
        type_schema = schema.get("type", {}).get(rtype, {})
    except Exception:
        schema = {}
        type_schema = {}

    # separate fields into: has schema options vs free-text vs numeric
    fields_with_options = set()
    numeric_fields      = set()
    for fname, fdef in type_schema.get("fields", {}).items():
        if isinstance(fdef, dict):
            if fdef.get("options") or fdef.get("use"):
                fields_with_options.add(fname)
    for fname, fdef in schema.get("fields", {}).items():
        if isinstance(fdef, dict) and fdef.get("type") == "int":
            numeric_fields.add(fname)

    try:
        _raw, _total, parsed = ptos.scan_records(
            _history_start(_history_window_months()), dt.date.max,
            [f"type={rtype}"], None, return_parsed=True)
    except Exception:
        return _empty_history_aggregate()

    from collections import Counter
    tag_set      = set()
    field_counts = {}   # {fieldname: Counter} â€” all fields
    # Track tags per field value for cascade-aware filtering
    # {fieldname: {fieldvalue: {tags...}}}
    tags_by_field_value = {}
    # Co-occurrence of option fields for cascade pre-fill
    # {field: {value: {other_field: Counter}}}
    cascade = {}

    for _date, kv, _note in parsed:
        option_values = {}
        for f in fields_with_options:
            fv = kv.get(f)
            if fv:
                option_values[f] = fv if isinstance(fv, list) else [fv]

        # tags
        tv = kv.get("tag")
        if tv:
            record_tags = set(tv if isinstance(tv, list) else [tv])
            tag_set.update(record_tags)
            # Track tags per field value for cascade filtering
            for f, fv_list in option_values.items():
                for v in fv_list:
                    tags_by_field_value.setdefault(f, {}).setdefault(v, set()).update(record_tags)

        # cascade co-occurrence between the option fields
        for f, fv_list in option_values.items():
            by_value = cascade.setdefault(f, {})
            for v in fv_list:
                entry = by_value.setdefault(v, {})
                for g, gv_list in option_values.items():
                    if g == f:
                        continue
                    counter = entry.get(g)
                    if counter is None:
                        counter = entry[g] = Counter()
                    for w in gv_list:
                        counter[w] += 1

        # all non-type, non-numeric fields
        for k, v in kv.items():
            if k in ("type", "tag") or k in numeric_fields:
                continue
            vals = v if isinstance(v, list) else [v]
            if k not in field_counts:
                field_counts[k] = Counter()
            for val in vals:
                field_counts[k][val] += 1

    # free-text fields: top 20 values for datalist autocomplete
    field_values = {
        k: [v for v, _ in counter.most_common(20)]
        for k, counter in field_counts.items()
        if counter and k not in fields_with_options
    }

    # schema option fields: single most common value for pre-selection
    field_defaults = {}
    for k, counter in field_counts.items():
        if k in fields_with_options and counter:
            field_defaults[k] = counter.most_common(1)[0][0]

    return {
        "tags":                sorted(tag_set),
        "field_values":        field_values,
        "field_defaults":      field_defaults,
        "tags_by_field_value": tags_by_field_value,
        "cascade":             cascade,
    }


def _apply_context_filter(tags_by_field_value, rtype, context_record):
    """Compute filtered_tags for one context_record from cached aggregates.
    Cheap per-call step (schema is itself cached) â€” run fresh on every
    call so the context-specific result is never shared across requests."""
    try:
        schema      = ptos.get_schema()
        type_schema = schema.get("type", {}).get(rtype, {})
    except Exception:
        schema = {}
        type_schema = {}

    filtered_tags = set()
    if context_record:
        # 1. Schema-defined tags from resolve_tags (based on context field values)
        schema_tags = ptos.resolve_tags(schema, type_schema, context_record)
        filtered_tags.update(schema_tags)

        # 2. Historical tags from records that match context field values
        for field, value in context_record.items():
            if field in tags_by_field_value and value:
                value_str = str(value)
                if value_str in tags_by_field_value[field]:
                    filtered_tags.update(tags_by_field_value[field][value_str])
                # Also check for list values
                if isinstance(value, list):
                    for v in value:
                        v_str = str(v)
                        if v_str in tags_by_field_value[field]:
                            filtered_tags.update(tags_by_field_value[field][v_str])

    return filtered_tags


def _history_cache_key(rtype):
    return f"history:{rtype}:{ptos.today()}"


def _history_aggregate(rtype):
    """Return (cache_key, aggregate), building and caching on a miss."""
    cache_key = _history_cache_key(rtype)
    cached = _suggestion_cached(cache_key)
    if cached is None:
        cached = _suggestion_store(cache_key, _build_history_suggestions(rtype))
    return cache_key, cached


def get_history_suggestions(rtype, context_record=None):
    """Scan records of the given type and return:
      tags: sorted list of all tags ever used for this type
      filtered_tags: tags filtered by context_record's field cascade (schema + history based)
      field_values: {fieldname: [values by freq]} for free-text fields
      field_defaults: {fieldname: most_common_value} for schema option fields
                      (used to pre-select the most likely value on type selection)

    If context_record is provided, filtered_tags includes:
    1. Schema-defined tags from resolve_tags() based on context field values
    2. Historical tags that appeared in past records with matching field values

    The scan is bounded by [history] window_months (0 = all time) and cached
    per rtype + day (key history:{rtype}:{today}) so a month rollover
    re-resolves the window; the context-dependent filter is re-run cheaply on
    every call since context_record varies per request and the aggregates are
    already built. A write that changes any history drops the key immediately,
    and the entry also ages out after [cache] suggestion_ttl_seconds so a write
    that bypasses the service can't leave the Add form on pre-write
    suggestions until the next restart.
    """
    _key, cached = _history_aggregate(rtype)

    filtered_tags = _apply_context_filter(cached["tags_by_field_value"], rtype, context_record)

    return {
        "tags":           cached["tags"],
        "filtered_tags":  sorted(filtered_tags),
        "field_values":   cached["field_values"],
        "field_defaults": cached["field_defaults"],
    }


def get_conditional_suggestions(rtype, field, value):
    """Given a known field=value, return the most common value for every
    other schema-option field across matching history records.
    Used for cascade pre-fill: user picks source=mgm â†’ suggest booked_by=cso.
    Returns: {fieldname: most_common_value}

    Reads the rtype's cached history aggregate â€” the cascade co-occurrence is
    built in the same single pass, so a cascade pick scans and caches nothing
    of its own. A record write drops the aggregate via
    _invalidate_history_cache(); a file changed outside PTOS drops it via
    ptos.check_external_changes(); it also ages out after
    [cache] suggestion_ttl_seconds.
    """
    _key, cached = _history_aggregate(rtype)
    by_value = (cached.get("cascade") or {}).get(field) or {}
    counters = by_value.get(value)
    if counters is None:
        counters = by_value.get(str(value))
    if not counters:
        return {}
    return {f: c.most_common(1)[0][0] for f, c in counters.items() if c}


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
def get_records(filters, time="tm", search=None, sort=None,
                from_file=None, sum_field=None, select=None,
                from_date=None, to_date=None):
    """
    Returns:
      { records: [{date, type, ...fields, note}],
        columns: [col_name, ...],        # ordered, for table headers
        count: int,
        total: int,                      # 0 if no numeric field
        total_fmt: str,
        avg_fmt: str,
        start: str, end: str,
        time_label: str,
        filters: [str] }
    """
    cache_key = (
        f"recs:{ptos.today()}:{tuple(filters or ())}:{time}:{search}:{sort}:"
        f"{from_file}:{sum_field}:{tuple(select) if select else None}:"
        f"{from_date}:{to_date}"
    )
    cached = _recs_get(cache_key)
    if cached is not None:
        return _copy_records_result(cached)
    stamp = ptos.records_gen()
    try:
        if from_date:
            start = ptos.parse_from_to(from_date)
            end = ptos.parse_from_to(to_date, as_end=True) if to_date else dt.date.max
            time_label = "From " + (from_date or "â€¦") + (" to " + to_date if to_date else "")
        else:
            start, end = _resolve_time(time)
            time_label = ptos._TIME_ALIASES.get(time, time)
        raw, total, loc_matches, parsed = ptos.scan_records(
            start, end, filters, search,
            from_file=from_file, sum_field=sum_field,
            return_locations=True, include_demo=True, return_parsed=True)
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

    # results / parsed / locations are aligned; keep duplicates and file order.
    triples = list(zip(raw, parsed, loc_matches))

    if sort:
        def _sk(t):
            d, kv = t[1][0], t[1][1]
            if sort == "date":
                return (0, d, "")
            v = kv.get(sort, "")
            if isinstance(v, list):
                v = v[0] if v else ""
            try:
                return (0, int(v), "")
            except Exception:
                return (1, 0, str(v).lower())
        triples.sort(key=_sk)

    records = []
    col_seen = []
    col_set  = set()
    dt_fields = set(ptos.datetime_fields())

    for line, p, loc in triples:
        d, kv, note = p
        fpath, idx, _l = loc
        base = _row_from_parsed_cached(line, d, kv, note, dt_fields)
        if not base:
            continue
        row = dict(base)
        row["_line"]     = line
        row["_filepath"] = fpath
        row["_lineno"]   = idx
        records.append(row)
        for k in row:
            if k not in col_set and not k.startswith("_"):
                col_seen.append(k)
                col_set.add(k)

    # apply --select column filter
    if select:
        want = set(select) | {"date", "type"}
        col_seen = [c for c in col_seen if c in want]
        records  = [{k: v for k, v in r.items() if k in want} for r in records]

    count = len(records)

    result = {
        "records":    records,
        "columns":    col_seen,
        "count":      count,
        "total":      total,
        "total_fmt":  ptos.fmt(total) if total else "",
        "avg_fmt":    ptos.fmt_avg(total / count) if count and total else "",
        "start":      str(start),
        "end":        str(end),
        "time_label": time_label,
        "filters":    filters,
    }
    if ptos.records_gen() == stamp:
        _recs_put(cache_key, result)
    return _copy_records_result(result)


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Group
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def get_group(filters, time="tm", group_fields=None,
              sum_field=None, from_file=None,
              from_date=None, to_date=None):
    """
    Returns:
      { rows: [{key: str, count: int, total: int, total_fmt: str}],
        fields: [str],
        has_amount: bool,
        grand_count: int,
        grand_total: int,
        grand_total_fmt: str,
        time_label: str,
        start: str, end: str }
    """
    group_fields = group_fields or ["type"]
    try:
        if from_date:
            start = ptos.parse_from_to(from_date)
            end = ptos.parse_from_to(to_date, as_end=True) if to_date else dt.date.max
            time_label = "From " + (from_date or "â€¦") + (" to " + to_date if to_date else "")
        else:
            start, end = _resolve_time(time)
            time_label = ptos._TIME_ALIASES.get(time, time)
        raw, total = ptos.scan_records(start, end, filters, None,
                                       from_file=from_file, sum_field=sum_field,
                                       include_demo=True)
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

    counts, sums, has_amount = ptos.group_results(raw, group_fields, sum_field=sum_field)

    rows = []
    grand_count = 0
    grand_total = 0
    for key in sorted(counts):
        label = "  ".join(str(k) for k in key) if isinstance(key, tuple) else str(key)
        cnt   = counts[key]
        s     = sums.get(key, 0)
        grand_count += cnt
        grand_total += s
        rows.append({
            "key":       label,
            "count":     cnt,
            "total":     s,
            "total_fmt": ptos.fmt(s) if has_amount else "",
        })

    return {
        "rows":            rows,
        "fields":          group_fields,
        "has_amount":      has_amount,
        "grand_count":     grand_count,
        "grand_total":     grand_total,
        "grand_total_fmt": ptos.fmt(grand_total) if has_amount else "",
        "time_label":      time_label,
        "start":           str(start),
        "end":             str(end),
    }


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Pivot
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def get_pivot(filters, time="tm", row_field="type", col_field="month",
              count_mode=False, sort_col=None, sum_field=None):
    """
    Returns:
      { cols: [str],
        rows: [{label: str, <col>: int, ..., total: int}],
        col_totals: {col: int},
        grand: int,
        row_field: str,
        col_field: str,
        time_label: str }
    """
    try:
        start, end = _resolve_time(time)
        raw, _ = ptos.scan_records(start, end, filters, None, include_demo=True)
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

    table, cols, row_order = ptos.pivot_results(
        raw, row_field, col_field, count_mode, sort_col, sum_field=sum_field)

    col_totals = {c: 0 for c in cols}
    grand      = 0
    rows       = []
    for row_label in row_order:
        row_total = 0
        r = {"label": str(row_label)}
        for c in cols:
            val = table[row_label].get(c, 0)
            r[str(c)]    = val
            row_total      += val
            col_totals[c]  += val
        r["total"] = row_total
        grand     += row_total
        rows.append(r)

    return {
        "cols":        [str(c) for c in cols],
        "rows":        rows,
        "col_totals":  {str(k): v for k, v in col_totals.items()},
        "grand":       grand,
        "row_field":   row_field,
        "col_field":   col_field,
        "time_label":  ptos._TIME_ALIASES.get(time, time),
        "start":       str(start),
        "end":         str(end),
    }


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Trend
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def get_trend(filters, time="tm", n=6):
    """
    Returns:
      { periods: [{label, count, total, total_fmt, avg_fmt}],
        has_amount: bool,
        filter_str: str }
    """
    try:
        periods = ptos._prior_periods(time, n, _cycles())
    except Exception as e:
        raise PTOSError(str(e))

    if not periods:
        raise PTOSError(
            f"--trend not supported for time window: {time}\n"
            f"Use: this-month, this-week, this-quarter, YYYY-MM, or a named cycle")

    rows       = []
    has_amount = False
    for label, start, end in periods:
        raw, total = ptos.scan_records(start, end, filters, None,
                                       include_demo=True)
        count = len(raw)
        if total > 0:
            has_amount = True
        rows.append({
            "label":     label,
            "count":     count,
            "total":     total,
            "total_fmt": ptos.fmt(total) if total else "",
            "avg_fmt":   ptos.fmt_avg(total / count) if count and total else "",
        })

    return {
        "periods":    rows,
        "has_amount": has_amount,
        "filter_str": " ".join(filters) if filters else "all",
        "n":          n,
    }


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Due list
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def get_due(config_name=None, days_override=None):
    """
    Returns:
      { rows: [{name, days, status, note, heat, key_val, filepath, lineno, line}],
        count: int,
        rec_type: str,
        days: int,
        key_field: str,
        sort_field: str }
    heat values: 'hot' (>=7d), 'warm' (3-6d), 'cool' (<3d)
    filepath/lineno/line locate the latest record per key (lineno is 0-based).
    """
    try:
        queries = ptos.get_queries()
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

    # resolve config block
    # Configs are stored as ["due.NAME"] dotted keys (save_due /
    # save_queries_full / Query Builder). The default view reads ["due.default"].
    if config_name and config_name not in ("__DEFAULT__",):
        due_cfg = queries.get(f"due.{config_name}")
        if not due_cfg:
            raise PTOSError(f"Due config '{config_name}' not found in queries.toml")
    else:
        due_cfg = queries.get("due.default")
        if not due_cfg:
            due_names = sorted(k[4:] for k, v in queries.items()
                               if k.startswith("due.") and isinstance(v, dict))
            if due_names:
                due_cfg = queries[f"due.{due_names[0]}"]
            else:
                raise PTOSError('No ["due.*"] section in queries.toml')

    due_cfg_name = next(k[4:] for k, v in queries.items()
                        if v is due_cfg and k.startswith("due."))

    rec_type  = due_cfg.get("type")
    key_field = due_cfg.get("key") or "name"   # fall back to name if key omitted
    sort_field = due_cfg.get("sort_by")
    exclude   = due_cfg.get("exclude_results", [])
    days      = days_override if days_override is not None else int(due_cfg.get("days", 7))

    if not rec_type:
        raise PTOSError("[due] config missing 'type'")

    # priority from schema
    priority = {}
    if sort_field:
        try:
            schema    = ptos.get_schema()
            type_meta = schema.get("type", {}).get(rec_type, {})
            options   = type_meta.get("fields", {}).get(sort_field, {}).get("options", [])
            if isinstance(options, list):
                priority = {v: i for i, v in enumerate(options)}
            elif isinstance(options, dict):
                idx = 0
                for vals in options.values():
                    for v in vals:
                        if v not in priority:
                            priority[v] = idx; idx += 1
        except Exception:
            pass

    try:
            raw, _, locations = ptos.scan_records(
                dt.date.min, dt.date.max, [f"type={rec_type}"], None,
                return_locations=True)
    except Exception as e:
        raise PTOSError(str(e))

    latest = {}
    for line, (fp, idx, _raw_line) in zip(raw, locations):
        p = ptos.safe_parse_line(line)
        if not p: continue
        d, kv, note = p
        k = kv.get(key_field)
        if not k: continue
        if k not in latest or d > latest[k]["date"]:
            latest[k] = {"date": d, "kv": kv, "note": note,
                         "filepath": fp, "lineno": idx, "line": line}

    if exclude:
        latest = {k: r for k, r in latest.items()
                  if r["kv"].get("result") not in exclude}

    cutoff  = ptos.today() - dt.timedelta(days=days)
    overdue = [r for r in latest.values() if r["date"] <= cutoff]
    overdue.sort(key=lambda r: (
        priority.get(r["kv"].get(sort_field, ""), 999) if sort_field else 0,
        r["date"]
    ))

    rows = []
    for rec in overdue:
        kv  = rec["kv"]
        gap = (ptos.today() - rec["date"]).days
        rows.append({
            "name":      kv.get("name", kv.get(key_field, "-")),
            "key_val":   kv.get(key_field, "-"),
            "days":      gap,
            "status":    kv.get(sort_field, "") if sort_field else "",
            "note":      rec["note"] or "",
            "heat":      "hot" if gap >= 7 else "warm" if gap >= 3 else "cool",
            "filepath":  rec.get("filepath", ""),
            "lineno":    rec.get("lineno", -1),
            "line":      rec.get("line", ""),
        })

    return {
        "rows":       rows,
        "count":      len(rows),
        "config":     (config_name if config_name and config_name not in ("__DEFAULT__", "default")
                       else due_cfg_name),
        "rec_type":   rec_type,
        "days":       days,
        "key_field":  key_field,
        "sort_field": sort_field or "",
    }


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Metric
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def get_metric(name, time="tm", from_date=None, to_date=None):
    """
    Returns:
      { name: str, value: str, raw: float|int|None }
    """
    try:
        queries = ptos.get_queries()
        cycles  = _cycles()
        if from_date:
            start = ptos.parse_from_to(from_date)
            end = ptos.parse_from_to(to_date, as_end=True) if to_date else dt.date.max
        else:
            start, end = _resolve_time(time)
        metrics = queries.get("metrics", {})
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

    if name not in metrics:
        raise PTOSError(f"Metric '{name}' not found")

    m = metrics[name]

    try:
        if "ratio" in m:
            def _resolve(op):
                if op in metrics:
                    dep = metrics[op]
                    if "sum" in dep:
                        _, t = ptos._run_base_query(dep["sum"], queries, start, end, cycles,
                                                    sum_field=dep.get("field"))
                        return t
                    elif "avg" in dep:
                        cnt, total = ptos._run_base_query(dep["avg"], queries, start, end, cycles)
                        return (total / cnt) if cnt else 0
                    elif "ratio" in dep:
                        v1 = _resolve(dep["ratio"][0])
                        v2 = _resolve(dep["ratio"][1])
                        return (v1 / v2 * 100) if v2 else 0
                # base query â€” return count
                c, _ = ptos._run_base_query(op, queries, start, end, cycles)
                return c
            v1 = _resolve(q1 := m["ratio"][0])
            v2 = _resolve(q2 := m["ratio"][1])
            if v2 == 0:
                return {"name": _disp(name), "value": "no data", "raw": None}
            raw = (v1 / v2) * 100
            return {"name": _disp(name), "value": f"{raw:.1f}%  ({v1:.0f}/{v2:.0f})", "raw": raw}

        if "sum" in m:
            _, total = ptos._run_base_query(m["sum"], queries, start, end, cycles,
                                            sum_field=m.get("field"))
            return {"name": _disp(name), "value": ptos.fmt(total), "raw": total}

        if "avg" in m:
            unit_field = m.get("unit_field")
            unit_weights = m.get("unit_weights")
            if unit_field and unit_weights:
                lines, total, parsed = ptos._run_base_query_lines(
                    m["avg"], queries, start, end, cycles, return_parsed=True)
                if not lines:
                    return {"name": _disp(name), "value": "no data", "raw": None}
                units = 0
                for kv in ptos._metric_kvs(lines, parsed):
                    val = kv.get(unit_field, "")
                    if isinstance(val, list):
                        val = val[0]
                    units += unit_weights.get(val, 1)
                raw = total / units if units else 0
                return {"name": _disp(name), "value": ptos.fmt_avg(raw), "raw": raw}
            else:
                cnt, total = ptos._run_base_query(m["avg"], queries, start, end, cycles)
                if cnt == 0:
                    return {"name": _disp(name), "value": "no data", "raw": None}
                raw = total / cnt
                return {"name": _disp(name), "value": ptos.fmt_avg(raw), "raw": raw}

        if "max" in m or "min" in m:
            key = "max" if "max" in m else "min"
            lines, _, parsed = ptos._run_base_query_lines(
                m[key], queries, start, end, cycles, return_parsed=True)
            values = [v for kv in ptos._metric_kvs(lines, parsed)
                      if (v := ptos.numeric_value(kv)) is not None]
            if not values:
                return {"name": _disp(name), "value": "no data", "raw": None}
            raw = max(values) if key == "max" else min(values)
            return {"name": _disp(name), "value": ptos.fmt(raw), "raw": raw}

        if "derived" in m:
            # Evaluate arithmetic expression referencing metric names or base query names.
            # e.g. derived = "income - (expense + investment)"
            # Metrics are resolved recursively; base queries yield their total.
            import re as _re
            expr   = m["derived"]
            tokens = _re.findall(r'[a-z][a-z0-9_]*', expr)
            resolved = {}
            for token in tokens:
                if token in resolved:
                    continue
                if token in metrics:
                    dep_m = metrics[token]
                    # Use dependency metric's own time window
                    dep_time = dep_m.get("time", "tm")
                    dep_start, dep_end = ptos.resolve_time(dep_time, cycles)
                    if "sum" in dep_m:
                        _, val = ptos._run_base_query(dep_m["sum"], queries, dep_start, dep_end, cycles,
                                                      sum_field=dep_m.get("field"))
                    elif "ratio" in dep_m:
                        dq1, dq2 = dep_m["ratio"][0], dep_m["ratio"][1]
                        def _res(op):
                            if op in metrics:
                                dm = metrics[op]
                                # Use sub-metric's own time
                                dm_time = dm.get("time", "tm")
                                dm_start, dm_end = ptos.resolve_time(dm_time, cycles)
                                if "sum" in dm:
                                    _, t = ptos._run_base_query(dm["sum"], queries, dm_start, dm_end, cycles,
                                                               sum_field=dm.get("field"))
                                    return t
                            c, _ = ptos._run_base_query(op, queries, start, end, cycles)
                            return c
                        dc1, dc2 = _res(dq1), _res(dq2)
                        val = (dc1 / dc2 * 100) if dc2 else 0
                    elif "avg" in dep_m:
                        cnt, total = ptos._run_base_query(dep_m["avg"], queries, dep_start, dep_end, cycles)
                        val = (total / cnt) if cnt else 0
                    elif "max" in dep_m or "min" in dep_m:
                        key2 = "max" if "max" in dep_m else "min"
                        dep_lines, _ = ptos._run_base_query_lines(dep_m[key2], queries, dep_start, dep_end, cycles)
                        dep_vals = [ptos.numeric_value(
                            (ptos.safe_parse_line(l) or (None, {}, None))[1])
                            for l in dep_lines]
                        dep_vals = [v for v in dep_vals if v is not None]
                        val = (max(dep_vals) if key2 == "max" else min(dep_vals)) if dep_vals else 0
                    else:
                        val = 0
                    resolved[token] = val
                elif token in queries:
                    # resolve as base query â€” follow one alias level if needed
                    q_entry    = queries[token]
                    query_name = token
                    if isinstance(q_entry, dict) and "alias" in q_entry:
                        target = q_entry["alias"]
                        if target in queries:
                            query_name = target
                    q_resolved = queries.get(query_name, {})
                    # Use query's own time window
                    q_time = q_resolved.get("time", "tm") if isinstance(q_resolved, dict) else "tm"
                    q_start, q_end = ptos.resolve_time(q_time, cycles)
                    if isinstance(q_resolved, dict) and "where" in q_resolved:
                        _, val = ptos._run_base_query(query_name, queries, q_start, q_end, cycles)
                    else:
                        val = 0
                    resolved[token] = val
            # substitute resolved names with numeric values
            # Handle special tokens for date/day arithmetic
            import calendar as _cal

            now = dt.date.today()

            # Default values (month-based)
            month_days = _cal.monthrange(now.year, now.month)[1]
            month_day = now.day

            # Try to use first configured cycle
            cycle_start_day = None
            for _name, day in cycles.items():
                cycle_start_day = day
                break  # Use first cycle defined

            if cycle_start_day:
                # Calculate cycle start date
                if now.day >= cycle_start_day:
                    cycle_start = dt.date(now.year, now.month, cycle_start_day)
                else:
                    prev = now.replace(day=1) - dt.timedelta(days=1)
                    cycle_start = dt.date(prev.year, prev.month, cycle_start_day)

                # Calculate cycle end (start of next cycle)
                next_month = cycle_start.replace(day=28) + dt.timedelta(days=4)
                next_cycle_start = next_month.replace(day=cycle_start_day)
                cycle_end = next_cycle_start - dt.timedelta(days=1)

                cycle_days = (cycle_end - cycle_start).days + 1
                cycle_day = (now - cycle_start).days + 1  # 1-indexed
            else:
                # No cycle defined, use month
                cycle_days = month_days
                cycle_day = month_day

            # Add special tokens to resolved dict
            resolved['cycle_day'] = cycle_day
            resolved['cycle_days'] = cycle_days
            resolved['month_day'] = month_day
            resolved['month_days'] = month_days

            eval_expr = expr
            for token, val in resolved.items():
                eval_expr = _re.sub(rf'\b{token}\b', str(val), eval_expr)

            # safe eval â€” only digits, spaces, and arithmetic operators (including scientific notation e)
            if not _re.match(r'^[\d\s\.+\-*/()e]+$', eval_expr):
                return {"name": _disp(name), "value": f"unsafe expression: {eval_expr}", "raw": None}
            try:
                raw = float(eval(eval_expr))  # noqa: S307
                formatted = ptos.fmt(int(raw)) if raw == int(raw) else ptos.fmt_avg(raw)
                return {"name": _disp(name), "value": formatted, "raw": raw}
            except Exception as e:
                return {"name": _disp(name), "value": f"eval error: {e}", "raw": None}

    except Exception as e:
        return {"name": _disp(name), "value": f"error: {e}", "raw": None}

    return {"name": _disp(name), "value": "?", "raw": None}


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Thresholds
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def _resolve_value(ref_name, threshold_cfg, time="tm", from_date=None, to_date=None):
    """Resolve a metric or query name to a numeric value.
    Used by get_threshold_status() for both the metric and the target value."""
    queries = ptos.get_queries()
    metrics = queries.get("metrics", {})
    if ref_name in metrics:
        result = get_metric(ref_name, time=time, from_date=from_date, to_date=to_date)
        return result["raw"]
    reserved = {"metrics", "dashboards", "due"}
    q = None
    if ref_name in queries.get("queries", {}):
        q = queries["queries"][ref_name]
    elif ref_name in queries and isinstance(queries[ref_name], dict) and ref_name not in reserved:
        q = queries[ref_name]
    if q is not None:
        where = q.get("where", "") if isinstance(q, dict) else ""
        filters = [where] if where.strip() else []
        agg = threshold_cfg.get("agg", "sum")
        sum_field = threshold_cfg.get("sum_field") if agg == "sum" else None
        result = get_records(filters, time=time, from_date=from_date,
                             to_date=to_date, sum_field=sum_field)
        return result["count"] if agg == "count" else result["total"]
    raise PTOSError(f"'{ref_name}' is not a known metric or query")


def get_threshold_status(name, time=None, from_date=None, to_date=None):
    """Evaluate a single threshold and return its status.

    Returns:
      {name, raw, target, direction, pct, unit, status, agg, sum_field,
       metric, metric_kind, time}
      status: ok | warning | over | met
      metric_kind: "m" when metric names a metrics.* entry, else "q"
      time: the effective window the value was computed over (config `time`
            unless the caller overrode it) â€” callers use it to build a
            matching /queries deep link
    """
    thresholds = ptos.get_thresholds()
    t = thresholds.get(name)
    if not t:
        raise PTOSError(f"Threshold '{name}' not found")

    metric = t.get("metric", "")
    resolved_time = time or t.get("time", "tm")
    raw = _resolve_value(t["metric"], t, resolved_time, from_date, to_date)
    if raw is None:
        raw = 0

    target = t.get("value", 0)
    if isinstance(target, str):
        try:
            target = float(target)
        except (ValueError, TypeError):
            target = _resolve_value(target, t, resolved_time, from_date, to_date)
    if target is None:
        target = 0

    pct = (raw / target * 100) if target else 0
    direction = t.get("direction", "max")
    if direction == "max":
        status = "over" if pct >= 100 else ("warning" if pct >= 80 else "ok")
    else:
        status = "met" if pct >= 100 else ("warning" if pct < 50 else "ok")

    return {
        "name": name,
        "raw": raw,
        "target": target,
        "direction": direction,
        "pct": pct,
        "unit": t.get("unit", ""),
        "status": status,
        "agg": t.get("agg", "sum"),
        "sum_field": t.get("sum_field"),
        "metric": metric,
        "metric_kind": _metric_kind(metric),
        "time": resolved_time,
    }


def _metric_kind(ref_name):
    """Return 'm' when ref_name is a metrics.* entry, 'q' otherwise."""
    try:
        return "m" if ref_name in ptos.get_queries().get("metrics", {}) else "q"
    except Exception:
        return "q"


def get_all_threshold_status(time=None, from_date=None, to_date=None):
    """Return status for every configured threshold."""
    thresholds = ptos.get_thresholds()
    results = []
    for name in thresholds:
        try:
            results.append(get_threshold_status(name, time, from_date, to_date))
        except Exception:
            results.append({"name": name, "raw": 0, "target": 0,
                            "direction": "max", "pct": 0, "unit": "",
                            "status": "error", "metric": ""})
    return results


def get_matching_thresholds(record):
    """Return threshold names whose underlying query's where clause matches
    the given record dict. Used for live add-form feedback."""
    thresholds = ptos.get_thresholds()
    queries = ptos.get_queries()
    matches = []
    for name, t in thresholds.items():
        ref = t.get("metric", "")
        if ref in queries.get("metrics", {}):
            base = queries["metrics"][ref]
            query_name = None
            if isinstance(base, dict):
                query_name = base.get("sum") or base.get("count") or base.get("avg")
        else:
            query_name = ref
            # Also check if ref is a top-level query key (e.g. daily_expense)
            # that doesn't exist in the metrics dict but has a where clause
            if not query_name and ref in queries:
                q_def = queries.get(ref)
                where_expr = q_def.get("where", "") if isinstance(q_def, dict) else ""
                if where_expr and ptos.apply_where(record, [where_expr]):
                    try:
                        status = get_threshold_status(name)
                    except Exception:
                        status = {"name": name, "raw": 0, "target": 0, "direction": "max",
                              "pct": 0, "unit": "", "status": "error", "metric": ""}
                    matches.append(status)
                    continue  # Skip the rest of the matching logic
        if query_name:
            q_def = queries.get("queries", {}).get(query_name)
            if q_def is None:
                reserved = {"metrics", "dashboards", "due"}
                q_def = queries.get(query_name) if query_name not in reserved else None
            where_expr = q_def.get("where", "") if isinstance(q_def, dict) else ""
        else:
            where_expr = ""
        if where_expr and ptos.apply_where(record, [where_expr]):
            try:
                status = get_threshold_status(name)
            except Exception:
                status = {"name": name, "raw": 0, "target": 0, "direction": "max",
                          "pct": 0, "unit": "", "status": "error", "metric": ""}
            matches.append(status)
    return matches


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Dashboard
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def get_dashboard(name, time="tm", use_dashboard_time=False,
                  from_date=None, to_date=None):
    """
    Returns:
      { name: str,
        period: str,
        items: [{name, value, raw}],
        groups: [{name, items}] | None }   # None when no groups configured

    use_dashboard_time: if False (default), each metric/query uses its own time.
                      if True, all use the dashboard's time.
    """
    try:
        queries    = ptos.get_queries()
        cycles     = _cycles()
        dashboards = queries.get("dashboards", {})
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

    if name not in dashboards:
        raise PTOSError(f"Dashboard '{name}' not found")

    # Pre-resolve dashboard time for override case
    if use_dashboard_time and from_date:
        db_start = ptos.parse_from_to(from_date)
        db_end = ptos.parse_from_to(to_date, as_end=True) if to_date else dt.date.max
        period_from, period_to = db_start, db_end
    elif use_dashboard_time:
        db_start, db_end = _resolve_time(time)
        period_from, period_to = db_start, db_end

    items = []
    group_map = {}
    group_order = []
    try:
        cfg = ptos.get_config()
        highlight_map = cfg.get("dashboard", {}).get("highlights", {}).get(name, {})
    except Exception:
        highlight_map = {}

    dashdef = dashboards[name]
    group_defs = dashdef.get("groups") or {}
    has_groups = bool(group_defs)
    ordered = []
    if has_groups:
        grouped = set()
        for gname, gitems in group_defs.items():
            if isinstance(gitems, str):
                gitems = [gitems]
            for item_name in gitems:
                ordered.append((gname, item_name))
                grouped.add(item_name)
        for item_name in dashdef.get("metrics", []):
            if item_name not in grouped:
                ordered.append((None, item_name))
    else:
        for item_name in dashdef.get("metrics", []):
            ordered.append((None, item_name))

    def _push(entry):
        items.append(entry)
        key = group_name if group_name is not None else ""
        if key not in group_map:
            group_map[key] = []
            group_order.append(key)
        group_map[key].append(entry)

    for group_name, item_name in ordered:
        metrics = queries.get("metrics", {})
        queries_dict = queries.get("queries", queries)

        # Determine which time to use for this item
        if use_dashboard_time:
            # Override: use dashboard's time for all
            item_start, item_end = db_start, db_end
            item_time = time
            if from_date:
                item_time = "range"
        else:
            # Use each item's own time from queries.toml, fallback to dashboard's time
            if item_name in metrics:
                # For metrics, read time from metrics section
                q = metrics.get(item_name, {})
            else:
                # For queries, read from queries section
                q = queries_dict.get(item_name, {})
            item_time = q.get("time", time)
            if from_date:
                item_start = ptos.parse_from_to(from_date)
                item_end = ptos.parse_from_to(to_date, as_end=True) if to_date else dt.date.max
                item_time = "range"
            else:
                try:
                    item_start, item_end = _resolve_time(item_time)
                except Exception:
                    item_time = "tm"
                    item_start, item_end = _resolve_time("tm")
        item_period = f"{item_start} to {item_end}"

        if item_name in metrics:
            item = get_metric(item_name, item_time, from_date=from_date, to_date=to_date)
            item["raw_name"] = item_name
            item["kind"] = "metric"
            item["item_time"] = item_time
            item["item_period"] = item_period
            if item_name in highlight_map:
                item["highlight"] = highlight_map[item_name]
            _push(item)
        elif item_name in queries_dict:
            try:
                cnt, total = ptos._run_base_query(item_name, queries, item_start, item_end, cycles)
                value = str(cnt)
                if total > 0:
                    value += f"  ({ptos.fmt(total)})"
                entry = {"name": _disp(item_name), "raw_name": item_name, "value": value, "raw": cnt,
                         "kind": "query", "item_time": item_time, "item_period": item_period}
                if item_name in highlight_map:
                    entry["highlight"] = highlight_map[item_name]
                _push(entry)
            except Exception as e:
                entry = {"name": _disp(item_name), "raw_name": item_name, "value": f"error: {e}", "raw": None,
                         "kind": "query", "item_time": item_time, "item_period": item_period}
                if item_name in highlight_map:
                    entry["highlight"] = highlight_map[item_name]
                _push(entry)
        else:
            _push({"name": _disp(item_name), "value": "not found", "raw": None,
                   "kind": "unknown", "item_time": item_time, "item_period": item_period})

    if from_date:
        period_from = ptos.parse_from_to(from_date)
        period_end = ptos.parse_from_to(to_date, as_end=True) if to_date else dt.date.max
    else:
        period_from, period_end = _resolve_time(time)

    groups = None
    if has_groups:
        groups = []
        unlabel = (dashdef.get("ungrouped_label") or "").strip()
        if group_map.get(""):
            groups.append({"name": unlabel, "items": group_map[""]})
        for g in group_order:
            if g != "":
                groups.append({"name": g, "items": group_map[g]})
    else:
        unlabel = (dashdef.get("ungrouped_label") or "").strip()
        if unlabel and group_map.get(""):
            groups = [{"name": unlabel, "items": group_map[""]}]

    return {
        "name":   _disp(name),
        "period": f"{period_from} to {period_end}",
        "items":  items,
        "groups": groups,
    }


def get_dashboard_names():
    """Return list of all dashboard names."""
    try:
        queries = ptos.get_queries()
        return list(queries.get("dashboards", {}).keys())
    except Exception:
        return []


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Lint
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def run_lint():
    """
    Returns:
      { clean: bool,
        checked: int,
        type_counts: {type: count},
        errors: [{line, problems: [str]}],
        warnings: [{line, problems: [str]}],
        error_count: int,
        warning_count: int,
        demo_skipped: int }
    """
    try:
        schema  = ptos.get_schema()
        raw, _  = ptos.scan_records(dt.date.min, dt.date.max, [], None,
                                   include_demo=True)
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

    errors       = []
    warnings     = []
    type_counts  = {}
    total_checked = 0
    demo_skipped = 0

    for line in raw:
        if not line.strip():
            continue
        if ptos._demo_record_is_demo(line):
            demo_skipped += 1
            continue
        total_checked += 1
        p = ptos.safe_parse_line(line)
        if not p:
            errors.append({"line": line, "problems": ["Malformed line â€” cannot parse"]})
            continue
        d, kv, note = p
        rtype = kv.get("type", "unknown")
        type_counts[rtype] = type_counts.get(rtype, 0) + 1

        hard = []
        soft = []
        if d == dt.date.min:
            hard.append("Missing or malformed date")
        if "type" not in kv:
            hard.append("Missing type field")
        if "tag" not in kv:
            soft.append("No tag")
        if not note:
            soft.append("No note")

        schema_problems = ptos.validate_record(schema, kv)
        hard.extend(schema_problems)

        if hard:
            errors.append({"line": line, "problems": hard})
        if soft:
            warnings.append({"line": line, "problems": soft})

    return {
        "clean":         len(errors) == 0 and len(warnings) == 0,
        "checked":       total_checked,
        "type_counts":   type_counts,
        "errors":        errors,
        "warnings":      warnings,
        "error_count":   len(errors),
        "warning_count": len(warnings),
        "demo_skipped":  demo_skipped,
    }


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Query runner (resolves saved query to correct call)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

_CHART_KINDS   = ("bar", "hbar", "line", "stacked")
_CHART_BY_VIEW = {"group": ("bar", "hbar"),
                  "trend": ("bar", "line"),
                  "pivot": ("stacked", "bar")}
_Y_KINDS       = ("count", "total", "avg")
_CHART_KEYS    = ("trend", "pivot", "chart", "y")


def _query_view_kind(entry):
    """Which chartable view a query entry is: group | trend | pivot | None.

    Dispatch order matches run_query (group wins over pivot wins over trend).
    """
    if not isinstance(entry, dict):
        return None
    if entry.get("group"):
        return "group"
    if entry.get("pivot") and len(entry["pivot"]) >= 2:
        return "pivot"
    if entry.get("trend") not in (None, ""):
        return "trend"
    return None


def _validate_chart(chart, view):
    """Strict chart check for save paths and embed overrides.

    Returns the normalized chart name, or None for empty/"none".
    Raises PTOSError on unknown values or view-incompatible combos.
    """
    chart = str(chart or "").strip().lower()
    if not chart or chart == "none":
        return None
    if chart not in _CHART_KINDS:
        raise PTOSError(
            f"Unknown chart '{chart}' â€” use "
            + ", ".join(_CHART_KINDS) + " (or none)")
    allowed = _CHART_BY_VIEW.get(view)
    if not allowed:
        raise PTOSError(
            "chart requires a group, trend or pivot query â€” "
            "records, metric and dashboard results have no chart")
    if chart not in allowed:
        raise PTOSError(
            f"Chart '{chart}' is not valid for a {view} query â€” use "
            + ", ".join(allowed))
    return chart


def _validate_y(y, view):
    """Strict y check (trend series selector) for save paths.

    Returns the normalized y name, or None for empty/"default".
    """
    y = str(y or "").strip().lower()
    if not y or y == "default":
        return None
    if y not in _Y_KINDS:
        raise PTOSError(
            f"Unknown y '{y}' â€” use " + ", ".join(_Y_KINDS) + " (or default)")
    if view != "trend":
        raise PTOSError("y (count/total/avg) only applies to trend queries")
    return y


def _coerce_chart(value, view):
    """Lenient chart check for hand-edited saved config at run time.

    Invalid values fall back to the table (None) instead of raising.
    """
    try:
        return _validate_chart(value, view)
    except PTOSError:
        return None


def _coerce_y(value, view):
    """Lenient y check for hand-edited saved config at run time."""
    try:
        return _validate_y(value, view)
    except PTOSError:
        return None


def _reject_chart_overrides(chart, y):
    """Explicit chart/y overrides are illegal on non-chartable kinds."""
    _validate_chart(chart, None)
    if y is not None:
        _validate_y(y, None)


def _apply_chart_keys(entry, cfg):
    """Write trend/pivot/chart/y from a UI-style cfg onto a query entry.

    Keys present in cfg (even when empty) are *owned* by the form: an empty
    value deletes the key instead of preserving the old one, so clearing
    Trend/Pivot/Chart in the Query Builder actually removes it from
    queries.toml. Returns the owned-key set for the caller's preserve loop.
    Raises PTOSError on malformed trend/pivot values or invalid chart/y.
    """
    owned = {k for k in _CHART_KEYS if k in cfg}
    if "trend" in owned:
        raw = cfg.get("trend")
        if isinstance(raw, str):
            raw = raw.strip()
        if raw in (None, "", 0, "0"):
            pass  # cleared â€” omit key
        else:
            try:
                n = int(raw)
            except (TypeError, ValueError):
                raise PTOSError(f"trend must be a number of periods, got {raw!r}")
            if n < 1:
                raise PTOSError(f"trend must be at least 1 period, got {n}")
            entry["trend"] = n
    if "pivot" in owned:
        raw = cfg.get("pivot")
        parts = None
        if isinstance(raw, str):
            parts = [p.strip() for p in raw.split(",") if p.strip()]
        elif isinstance(raw, (list, tuple)):
            parts = [str(p).strip() for p in raw if str(p).strip()]
        if parts:
            if len(parts) < 2:
                raise PTOSError(
                    "pivot needs two fields (row, column), got "
                    + repr(raw))
            entry["pivot"] = parts[:2]
    if "chart" in owned or "y" in owned:
        view = _query_view_kind(entry)
        if "chart" in owned:
            c = _validate_chart(cfg.get("chart"), view)
            if c:
                entry["chart"] = c
        if "y" in owned:
            y = _validate_y(cfg.get("y"), view)
            if y:
                entry["y"] = y
    return owned


def run_query(name, time=None, from_date=None, to_date=None,
              chart=None, y=None):
    """
    Resolves a named query and returns structured data.
    Returns a dict with a 'kind' key indicating the result type:
      kind='records'   â†’ get_records() result
      kind='group'     â†’ get_group() result
      kind='pivot'     â†’ get_pivot() result
      kind='trend'     â†’ get_trend() result
      kind='metric'    â†’ get_metric() result
      kind='dashboard' â†’ get_dashboard() result

    `chart` / `y` override the saved query's chart config (embed path);
    an explicit override is validated strictly (bad values raise), while a
    hand-edited saved value that fails validation falls back to the table.
    group/pivot/trend results carry `chart` (and trend also `y`) in the
    payload when set.
    """
    try:
        queries    = ptos.get_queries()
        metrics    = queries.get("metrics", {})
        dashboards = queries.get("dashboards", {})
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

    if name in dashboards:
        _reject_chart_overrides(chart, y)
        result = get_dashboard(name, time or "tm",
                               from_date=from_date, to_date=to_date)
        result["kind"] = "dashboard"
        return result

    if name in metrics:
        _reject_chart_overrides(chart, y)
        result = get_metric(name, time or "tm",
                            from_date=from_date, to_date=to_date)
        result["kind"] = "metric"
        return result

    q = queries.get(name)
    if not q or not isinstance(q, dict):
        raise PTOSError(f"Query '{name}' not found")

    # resolve alias â€” follow one level
    if "alias" in q:
        target = q["alias"]
        if target not in queries:
            raise PTOSError(f"Alias '{name}' points to '{target}' which does not exist")
        name = target
        q    = queries[target]
        if not isinstance(q, dict):
            raise PTOSError(f"Query '{name}' not found")

    return _run_query_spec(q, name, time, from_date, to_date, chart, y)


def _run_query_spec(q, name, time, from_date, to_date, chart, y):
    """Execute one resolved query-config dict (shared by run_query and the
    ad-hoc QB preview). `q` is a saved-shape spec: where (str or list),
    time, group (list), pivot (list), trend (int), sort, search, sum,
    sum_field, and optionally saved chart/y.

    `chart` / `y` are explicit overrides (embed path / unsaved QB state):
    an explicit non-None value is validated strictly (bad values raise),
    while a hand-edited saved value that fails validation falls back to
    the table.
    """
    effective_time = time or q.get("time", "tm")

    raw_where = q.get("where")
    if isinstance(raw_where, list):
        # old array format â€” convert to single expression
        expr = ptos.filters_to_expr(raw_where)
        filters = [expr] if expr else []
    elif isinstance(raw_where, str) and raw_where.strip():
        filters = [raw_where]
    else:
        filters = []

    effective_search = q.get("search") or None
    where_expr = filters[0] if filters else ""

    if "group" in q:
        result = get_group(filters, effective_time, q["group"],
                           sum_field=q.get("sum_field"),
                           from_date=from_date, to_date=to_date)
        result["kind"]       = "group"
        result["query_name"] = name
        result["where_expr"] = where_expr
        result["query_time"] = q.get("time", "tm")
        result["query_group"] = q.get("group")
        result["query_sort"] = q.get("sort")
        result["query_sum"] = q.get("sum")
        result["query_search"] = q.get("search")
        eff_chart = (_validate_chart(chart, "group") if chart is not None
                     else _coerce_chart(q.get("chart"), "group"))
        if eff_chart:
            result["chart"] = eff_chart
        return result

    if "pivot" in q and len(q["pivot"]) >= 2:
        result = get_pivot(filters, effective_time,
                           q["pivot"][0], q["pivot"][1],
                           count_mode=q.get("count", False),
                           sort_col=q.get("sort"))
        result["kind"]       = "pivot"
        result["query_name"] = name
        result["where_expr"] = where_expr
        result["query_time"] = q.get("time", "tm")
        result["query_pivot"] = q.get("pivot")
        result["query_sort"] = q.get("sort")
        result["query_sum"] = q.get("sum")
        result["query_search"] = q.get("search")
        eff_chart = (_validate_chart(chart, "pivot") if chart is not None
                     else _coerce_chart(q.get("chart"), "pivot"))
        if eff_chart:
            result["chart"] = eff_chart
        return result

    if "trend" in q:
        result = get_trend(filters, effective_time, int(q["trend"]))
        result["kind"]       = "trend"
        result["query_name"] = name
        result["where_expr"] = where_expr
        result["query_time"] = q.get("time", "tm")
        result["query_trend"] = q.get("trend")
        result["query_sum"] = q.get("sum")
        eff_chart = (_validate_chart(chart, "trend") if chart is not None
                     else _coerce_chart(q.get("chart"), "trend"))
        if eff_chart:
            result["chart"] = eff_chart
        eff_y = (_validate_y(y, "trend") if y is not None
                 else _coerce_y(q.get("y"), "trend"))
        if eff_y:
            result["y"] = eff_y
        return result

    _reject_chart_overrides(chart, y)
    result = get_records(filters, effective_time, search=effective_search,
                         from_date=from_date, to_date=to_date)
    result["kind"]       = "records"
    result["query_name"] = name
    result["where_expr"] = where_expr
    result["query_time"] = q.get("time", "tm")
    result["query_sort"] = q.get("sort")
    result["query_sum"] = q.get("sum")
    result["query_search"] = q.get("search")
    return result


def run_adhoc_query(cfg, time=None, from_date=None, to_date=None):
    """Run an UNSAVED query spec (Query Builder editor state) through the
    same pipeline as `run_query`, without reading or writing queries.toml.

    `cfg` mirrors the QB form: where (list of chip strings or expr string),
    expr (the expression box, merged with where like /browse/run), search,
    sort, group (single field name), sum, trend ("" / number-string),
    pivot ("row, col" string or 2-item list), sum_field, chart, y, name.
    An explicit non-empty `chart`/`y` is validated strictly; empty means
    "no chart". The result dict matches run_query's per-kind shape (plus
    `chart`/`y` when set), so the client renders it with the same
    `renderResult` used on the Queries page.
    """
    if not isinstance(cfg, dict):
        raise PTOSError("Query config must be a table")

    where = cfg.get("where") or []
    if isinstance(where, str):
        where = [where] if where.strip() else []
    expr = str(cfg.get("expr") or "").strip()
    if expr and where:
        combined = ptos.filters_to_expr(where)
        filters = [f"({combined}) AND ({expr})"] if combined else [expr]
    elif expr:
        filters = [expr]
    else:
        filters = where

    spec = {"where": filters[0] if filters else "",
            "time": time or cfg.get("time") or "tm",
            "search": cfg.get("search") or None,
            "sort": cfg.get("sort") or None,
            "sum_field": cfg.get("sum_field") or None}
    if cfg.get("sum"):
        spec["sum"] = True

    group = str(cfg.get("group") or "").strip()
    if group:
        spec["group"] = [group]

    pivot = cfg.get("pivot")
    if isinstance(pivot, str):
        pivot = [p.strip() for p in pivot.split(",") if p.strip()]
    elif isinstance(pivot, (list, tuple)):
        pivot = [str(p).strip() for p in pivot if str(p).strip()]
    else:
        pivot = []
    if len(pivot) >= 2:
        spec["pivot"] = pivot[:2]

    trend = cfg.get("trend")
    try:
        trend_n = int(trend) if trend not in (None, "") else 0
    except (TypeError, ValueError):
        trend_n = 0
    if trend_n >= 1:
        spec["trend"] = trend_n

    chart = cfg.get("chart") or None
    y     = cfg.get("y") or None
    return _run_query_spec(spec, str(cfg.get("name") or ""),
                           time or spec["time"], from_date, to_date,
                           chart, y)


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Embed widgets (markdown ```ptos blocks)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def resolve_embed(spec, context=None):
    """Resolve a markdown embed spec into widget data.

    `spec` is the dict parsed from a fenced ```ptos TOML block. Dispatch
    is table-driven: each widget kind is registered in ptos_widgets with
    its own allowed keys and resolver (see _register_builtin_widgets).
    Common keys: view, name, time, from_date, to_date, limit, title,
    span, hide_on, live; the query kind additionally accepts chart. Unknown
    keys are an error, not silently ignored.

    `time = "@home"` ("follow the home time") is substituted here:
    `context` (the home page's {time, from_date, to_date}) decides the
    window, defaulting to "tm". When `apply_time` is true, that selected
    window overrides every time-aware widget. Otherwise `time = "@home"`
    follows the context and resolves to "tm" outside home. `span`/`hide_on`
    are home layout hints; `live` is read by the markdown preview and
    ignored by the resolver.

    `view` is optional â€” when omitted the kind is inferred from which
    queries.toml section holds `name` (dashboard â†’ metric â†’ threshold â†’
    board â†’ habit â†’ calendar â†’ due â†’ project â†’ todo â†’ base query);
    inference succeeds only when exactly one section owns `name` (an
    ambiguous name raises PTOSError listing the candidates). `name` may
    only be omitted when `view` is explicit and the kind does not need
    one (todo, threshold, records, todo_summary, journal, capture,
    quick_add, quick_add_multi). Returns the underlying result dict
    with `title` and `link` attached; raises PTOSError on bad input or
    an unknown name.
    """
    if not isinstance(spec, dict):
        raise PTOSError("Embed must be a TOML table")
    if "live" in spec and not isinstance(spec["live"], bool):
        raise PTOSError("Embed 'live' must be true or false")
    name = str(spec.get("name") or "").strip()
    view = str(spec.get("view") or "").strip().lower()
    if not name and not view:
        raise PTOSError("Embed is missing 'name'")
    time = spec.get("time") or None
    from_date = spec.get("from_date") or None
    to_date = spec.get("to_date") or None
    if time == "@home":
        ctx = context if isinstance(context, dict) else {}
        time = str(ctx.get("time") or "tm")
        if time == "range":
            from_date = from_date or ctx.get("from_date") or None
            to_date = to_date or ctx.get("to_date") or None
            if not from_date:
                time = "tm"

    try:
        queries = ptos.get_queries()
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

    if not view:
        owners = ptos_widgets.infer_kinds(name, queries)
        if not owners:
            raise PTOSError(
                f"Embed references unknown query/metric/dashboard/threshold/"
                f"board/habit/calendar/due/project '{name}'")
        if len(owners) > 1:
            raise PTOSError(
                f"Embed '{name}' exists in multiple sections "
                f"({', '.join(owners)}) â€” add an explicit view to pick one "
                f'(e.g. view = "{owners[0]}")')
        view = owners[0]

    entry = ptos_widgets.get_kind(view)
    if entry is None:
        raise PTOSError(f"Unknown embed view '{view}'")
    if entry["needs_name"] and not name:
        raise PTOSError("Embed is missing 'name'")
    ctx = context if isinstance(context, dict) else {}
    if ctx.get("apply_time") and entry["kind"] in {
            "query", "metric", "dashboard", "threshold", "board",
            "habit", "calendar", "records"}:
        time = str(ctx.get("time") or "tm")
        from_date = ctx.get("from_date") or None
        to_date = ctx.get("to_date") or None
        if time == "range" and not from_date:
            time = "tm"
            to_date = None
    unknown = ptos_widgets.unknown_keys(entry, spec)
    if unknown:
        allowed = ", ".join(sorted(ptos_widgets.allowed_keys(entry)))
        raise PTOSError(
            f"Embed view '{entry['kind']}' does not accept: "
            f"{', '.join(unknown)} (allowed: {allowed})")
    value_errors = ptos_widgets.runtime_field_errors(entry, spec)
    if value_errors:
        first = value_errors[0]
        raise PTOSError(first["message"])
    result, link = entry["resolve"](spec, name, time, from_date, to_date)

    limit = spec.get("limit")
    if limit and isinstance(result.get("records"), list):
        try:
            n = int(limit)
        except (TypeError, ValueError):
            raise PTOSError(f"Embed 'limit' must be a whole number, got {limit!r}")
        if n > 0:
            result["records"] = result["records"][:n]
            result["count"] = len(result["records"])
    elif limit and isinstance(result.get("rows"), list):
        try:
            n = int(limit)
        except (TypeError, ValueError):
            raise PTOSError(f"Embed 'limit' must be a whole number, got {limit!r}")
        if n > 0:
            result["rows"] = result["rows"][:n]
            result["count"] = len(result["rows"])

    result["title"] = (spec.get("title") or result.get("title") or name
                       or entry["kind"].capitalize())
    result["link"] = link
    return result


def _decorate_dashboard_items(db, from_date, to_date):
    """Attach per-item query_url and period sub-label to a dashboard result.

    Mirrors what the old inline home route did per stat card; the widget
    renderer paints them directly."""
    try:
        cycles = _cycles()
    except Exception:
        cycles = {}
    def _dec(item):
        kind = item.get("kind", "unknown")
        raw = item.get("raw_name") or item.get("name")
        if kind in ("query", "metric") and raw:
            suffix = "&kind=m" if kind == "metric" else ""
            item["query_url"] = ("/queries?run=" + urllib.parse.quote(str(raw))
                                 + suffix)
        if not item.get("sub"):
            item_time = item.get("item_time") or "tm"
            item["sub"] = build_period_label(item_time, None, cycles,
                                             from_date=from_date,
                                             to_date=to_date)
    for it in db.get("items") or []:
        _dec(it)
    for g in db.get("groups") or []:
        for it in g.get("items") or []:
            _dec(it)
    return db


def _w_dashboard(spec, name, time, from_date, to_date):
    result = get_dashboard(name, time or "tm", use_dashboard_time=bool(time),
                           from_date=from_date, to_date=to_date)
    result["kind"] = "dashboard"
    result["tone"] = spec.get("tone", "")
    _decorate_dashboard_items(result, from_date, to_date)
    return result, "/queries?run=" + urllib.parse.quote(name) + "&kind=d"


def _w_metric(spec, name, time, from_date, to_date):
    result = get_metric(name, time or "tm", from_date=from_date, to_date=to_date)
    result["kind"] = "metric"
    result["tone"] = spec.get("tone", "")
    return result, "/queries?run=" + urllib.parse.quote(name) + "&kind=m"


def _w_threshold(spec, name, time, from_date, to_date):
    if not name:
        statuses = get_all_threshold_status(time=time, from_date=from_date,
                                            to_date=to_date)
        try:
            selected = (None if spec.get("all") else
                        ptos.get_config().get("home", {}).get("thresholds"))
        except Exception:
            selected = None
        if selected:
            lookup = {t["name"]: t for t in statuses}
            statuses = [lookup[n] for n in selected if n in lookup]
        return {"kind": "threshold", "thresholds": statuses, "name": "", "tone": spec.get("tone", "")}, "/thresholds"
    status = get_threshold_status(name, time, from_date, to_date)
    result = {"kind": "threshold", "name": name, "thresholds": [status], "tone": spec.get("tone", "")}
    return result, "/thresholds"


def _w_query(spec, name, time, from_date, to_date):
    result = run_query(name, time, from_date=from_date, to_date=to_date,
                       chart=spec.get("chart"))
    result["tone"] = spec.get("tone", "")
    return result, "/queries?run=" + urllib.parse.quote(name)


def _w_records(spec, name, time, from_date, to_date):
    """Records embed â€” saved query via run_query, or a raw-where scan.

    Named (a saved query name) delegates to run_query so chart/compat
    behavior is identical to the query kind. Nameless scans with the
    spec's `where` list (default: today's records) and attaches
    field_types for interactive RecordTable mounts; a spec `limit` is
    applied as a tail slice so the home page shows the LAST n rows."""
    if name:
        result = run_query(name, time, from_date=from_date, to_date=to_date,
                           chart=spec.get("chart"))
        return result, "/queries?run=" + urllib.parse.quote(name)
    where = spec.get("where") or []
    if isinstance(where, str):
        where = [where] if where else []
    if not all(isinstance(w, str) for w in where):
        raise PTOSError("Embed 'where' must be a string or list of strings")
    result = get_records(list(where), time or "td",
                         from_date=from_date, to_date=to_date)
    result["kind"] = "records"
    try:
        result["field_types"] = build_field_types(get_schema())
    except Exception:
        result["field_types"] = {}
    limit = spec.get("limit")
    if limit:
        try:
            n = int(limit)
        except (TypeError, ValueError):
            raise PTOSError(f"Embed 'limit' must be a whole number, got {limit!r}")
        if n > 0:
            result["records"] = result["records"][-n:]
            result["count"] = len(result["records"])
    result["tone"] = spec.get("tone", "")
    return result, "/browse"


def _w_board(spec, name, time, from_date, to_date):
    result = get_board_data(name, time, from_date=from_date, to_date=to_date)
    result["kind"] = "board"
    result["tone"] = spec.get("tone", "")
    return result, "/board?board=" + urllib.parse.quote(name)


def _w_habit(spec, name, time, from_date, to_date):
    result = get_habit_data(name, time, from_date=from_date, to_date=to_date)
    result["kind"] = "habit"
    result["tone"] = spec.get("tone", "")
    return result, "/habits"


def _w_calendar(spec, name, time, from_date, to_date):
    result = get_calendar_data(
        name, *_calendar_embed_month(time, from_date))
    result["kind"] = "calendar"
    result["tone"] = spec.get("tone", "")
    return result, ("/calendar" if name == "__all__"
                    else "/calendar/" + urllib.parse.quote(name))


def _w_due(spec, name, time, from_date, to_date):
    # The due window is config-driven (["due.*"] days); embed time specs
    # are ignored so the widget always mirrors what /due shows.
    days_override = spec.get("days")
    if days_override is not None:
        try:
            days_override = int(days_override)
        except (TypeError, ValueError):
            raise PTOSError("Embed 'days' must be one of 0, 1, 7 or 14")
        if days_override not in (0, 1, 7, 14):
            raise PTOSError("Embed 'days' must be one of 0, 1, 7 or 14")
    result = get_due(config_name=name if name not in ("default",
                                                       "__DEFAULT__") else None,
                      days_override=days_override)
    result["kind"] = "due"
    result["tone"] = spec.get("tone", "")
    result["full_count"] = result.get("count", 0)
    link = "/due"
    if name and name not in ("default", "__DEFAULT__"):
        link += "?due=" + urllib.parse.quote(name)
    if days_override is not None:
        link += ("&" if "?" in link else "?") + "days=" + str(days_override)
    return result, link


def _w_project(spec, name, time, from_date, to_date):
    result = _project_json(_project_embed_data(name))
    result["tone"] = spec.get("tone", "")
    return result, "/projects"


TODO_VIEW_FILTERS = ("project", "context", "priority", "due", "search",
                     "linked_to", "include_done", "hide_routines", "groupby",
                     "sort", "add", "area", "attrs")
TODO_VIEW_KEYS = TODO_VIEW_FILTERS + ("title", "limit")
TODO_DUE_VALUES = ("overdue", "today", "tomorrow", "upcoming",
                   "someday", "none", "week")
_TODO_GROUPBYS = ("timeline", "priority", "project", "context", "none")
_TODO_SORTS = (None, "", "default", "reverse", "most", "fewest")


AREAS_DIR = "Areas"


def _area_title(area):
    return area.replace("-", " ").replace("_", " ").title()


def _area_slug(value):
    """Return a normalized area slug, or None when unset.

    Areas are note-page slugs (`[a-z0-9_-]+`); anything else raises
    `PTOSError` so a bad URL or widget key surfaces instead of silently
    filtering every task out.
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    if not all(("a" <= c <= "z") or ("0" <= c <= "9") or c in "_-"
               for c in s):
        raise PTOSError(
            "`area` must be a lowercase slug (letters, digits, _, -)")
    return s


def _attr_filters(attrs):
    """Validate generic attribute filters for query_todos.

    Accepts an inline TOML object (`{ area = "work" }`) or widget chips
    (`["area:work"]`); both normalize to `{key: [value, ...]}`.
    """
    if not attrs:
        return {}
    if isinstance(attrs, (list, tuple)):
        pairs = []
        for item in attrs:
            parsed = ptos_todo._parse_attr_token(str(item))
            if not parsed:
                raise PTOSError(
                    f"Invalid value for todo attribute: {item}")
            pairs.append(parsed)
        result = {}
        for key, value in pairs:
            result.setdefault(key, [])
            if value not in result[key]:
                result[key].append(value)
        return result
    if not isinstance(attrs, dict):
        raise PTOSError("`attrs` must be an object of key:value filters")
    result = {}
    for key, value in attrs.items():
        key = str(key).strip().lower()
        if not ptos_todo._is_valid_attr_key(key):
            raise PTOSError(f"Invalid todo attribute key: {key}")
        values = value if isinstance(value, (list, tuple)) else [value]
        cleaned = []
        for item in values:
            if not ptos_todo._is_valid_attr_value(str(item)):
                raise PTOSError(f"Invalid value for todo attribute {key}: {item}")
            if str(item) not in cleaned:
                cleaned.append(str(item))
        result[key] = cleaned
    return result


def _todo_json(t):
    """Serialize a Todo for widget payloads (raw_line drives expect)."""
    return {
        "line_no": t.line_no,
        "raw_line": t.raw_line,
        "description": t.description,
        "priority": t.priority or "",
        "due": t.due.isoformat() if t.due else "",
        "due_time": t.due_time or "",
        "threshold": t.threshold.isoformat() if t.threshold else "",
        "threshold_time": t.threshold_time or "",
        "rec": t.rec or "",
        "projects": list(t.projects),
        "contexts": list(t.contexts),
        "id": t.id or "",
        "links": list(t.links),
        "attrs": dict(getattr(t, "attrs", {})),
        "area": t.area or "",
        "done": bool(t.done),
        "completed_date": (t.completed_date.isoformat()
                           if t.completed_date else ""),
    }


def _w_todo(spec, name, time, from_date, to_date):
    """Todo view embed â€” saved ["todo.NAME"] section + inline overrides.

    Deliberately config-driven only (no time window â€” a todo list is
    always "now, bucketed"), matching what /todo shows via query_todos.
    An omitted `name` renders the default open-todo view (grouped
    timeline, widget limit). Inline spec keys win over the saved view.
    """
    if time or from_date or to_date:
        raise PTOSError(
            "Todo views do not support time/from_date/to_date â€” "
            "they always show the live todo list")
    queries = ptos.get_queries()
    cfg_all = ptos.get_config()

    saved = {}
    if name:
        value = queries.get(f"todo.{name}")
        if not isinstance(value, dict):
            if value is None:
                raise PTOSError(f"Todo view '{name}' not found")
            raise PTOSError("Todo view settings must be an object")
        saved = dict(queries[f"todo.{name}"])
    bad_saved = [k for k in saved if k not in TODO_VIEW_KEYS]
    if bad_saved:
        raise PTOSError(
            f"Todo view '{name}' has unsupported keys: "
            f"{', '.join(sorted(bad_saved))} "
            f"(allowed: {', '.join(sorted(TODO_VIEW_KEYS))})")

    filters = {k: saved[k] for k in TODO_VIEW_KEYS if k in saved}
    for k in TODO_VIEW_KEYS:
        if k in spec:
            filters[k] = spec[k]

    add = filters.get("add")
    if add is not None and not isinstance(add, bool):
        raise PTOSError("Embed 'add' must be true or false")

    groupby = str(filters.get("groupby") or "timeline").strip().lower()
    if groupby not in _TODO_GROUPBYS:
        raise PTOSError(
            f"Embed 'groupby' must be one of: "
            f"{', '.join(_TODO_GROUPBYS)} â€” got {groupby!r}")
    sort = filters.get("sort")
    sort = str(sort).strip().lower() if sort else None
    if sort not in _TODO_SORTS:
        raise PTOSError(
            f"Embed 'sort' must be one of: "
            f"{', '.join(s for s in _TODO_SORTS if s)} â€” got {sort!r}")

    limit = filters.get("limit")
    if limit is None or limit is False:
        limit = 20
    else:
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            raise PTOSError(f"Embed 'limit' must be a whole number, got {limit!r}")

    todo_cfg = cfg_all.get("todo", {})
    project = filters.get("project") or None
    hide = filters.get("hide_routines")
    if hide is None:
        hide = (not project) and bool(todo_cfg.get("hide_routines", False))

    area = _area_slug(filters.get("area"))
    attrs = _attr_filters(filters.get("attrs"))

    buckets = query_todos(
        project=project,
        context=filters.get("context") or None,
        priority=filters.get("priority") or None,
        due=filters.get("due") or None,
        search=filters.get("search") or None,
        linked_to=filters.get("linked_to") or None,
        hide_routines=bool(hide),
        include_done=bool(filters.get("include_done")),
        groupby=groupby,
        sort=sort,
        limit=limit,
        priority_labels=todo_cfg.get("priority_labels", {}),
        area=area,
        attrs=attrs,
    )

    groups = [{"key": k, "label": l, "color": c,
               "todos": [_todo_json(t) for t in todos]}
              for k, l, c, todos in buckets.get("grouped", [])]
    if buckets.get("done"):
        groups.append({
            "key": "done", "label": "Done", "color": "var(--success)",
            "todos": [_todo_json(t) for t in buckets["done"]],
        })

    counts = {k: len(buckets.get(k) or [])
              for k in ("overdue", "today", "tomorrow", "upcoming", "someday")}
    result_filters = {k: filters[k] for k in ("project", "context", "priority",
                                              "due", "area")
                      if filters.get(k)}
    if attrs:
        result_filters["attrs"] = attrs
    result = {
        "kind": "todo",
        "groups": groups,
        "counts": counts,
        "total_open": buckets.get("total_open", sum(counts.values())),
        "add": bool(add),
        "filters": result_filters,
        "title": saved.get("title") or None,
    }

    params = []
    for key, val in (("project", project),
                     ("context", filters.get("context") or None),
                     ("priority", filters.get("priority") or None),
                     ("due", filters.get("due") or None),
                     ("search", filters.get("search") or None),
                     ("linked_to", filters.get("linked_to") or None),
                     ("area", area),
                     ("groupby", groupby if groupby != "timeline" else None)):
        if val:
            params.append(f"{key}={urllib.parse.quote(str(val))}")
    for key, values in sorted(attrs.items()):
        for value in values:
            params.append(
                f"attr_{urllib.parse.quote(key)}={urllib.parse.quote(str(value))}")
    link = "/todo" + ("?" + "&".join(params) if params else "")
    return result, link


def _w_todo_summary(spec, name, time, from_date, to_date):
    area = _area_slug(spec.get("area"))
    overdue, due_today = get_todo_summary_counts(area=area)
    link = "/todo"
    if area:
        link += "?area=" + urllib.parse.quote(area)
    return {"kind": "todo_summary", "overdue": overdue,
            "due_today": due_today, "area": area,
            "tone": spec.get("tone", "")}, link


def _w_journal(spec, name, time, from_date, to_date):
    preview = get_journal_preview()
    return {"kind": "journal", "preview": preview,
            "date": ptos.today().isoformat(), "tone": spec.get("tone", "")}, "/journal"


def _w_capture(spec, name, time, from_date, to_date):
    return {"kind": "capture", "tone": spec.get("tone", "")}, ""


def _w_quick_add(spec, name, time, from_date, to_date):
    try:
        n = int(ptos.get_config().get("home", {}).get("quick_presets", 10))
    except Exception:
        n = 10
    freq, rem = get_frequent_presets(n)
    instant = get_instant_presets()
    return {"kind": "quick_add", "frequent": freq, "remaining": rem,
            "instant": sorted(instant), "tone": spec.get("tone", "")}, ""


def _w_quick_add_multi(spec, name, time, from_date, to_date):
    return {"kind": "quick_add_multi", "presets": get_multi_presets(),
            "tone": spec.get("tone", "")}, ""


def _w_time_picker(spec, name, time, from_date, to_date):
    return {"kind": "time_picker",
            "title": spec.get("title") or "Time window",
            "tone": spec.get("tone", "")}, ""


def _wf(key, label, type_, **kw):
    d = {"key": key, "label": label, "type": type_}
    d.update(kw)
    return d


def _widget_fields(kind, *, view_options, name=None, time=True, limit=True,
                   extra=()):
    """Common gallery field list (view/name/time/from/to/title/limit/
    span/hide_on/live).

    `name` is a (label, options_from, required, help) tuple when the
    kind takes a saved-item name, else None (name stays in the
    whitelist but is hidden from the form). `time` False hides the
    time window (and the from/to dates) for kinds that are always
    "live, now". `extra` appends the kind's own fields.
    """
    fields = [
        _wf("view", "Show as", "select", options=list(view_options),
            help="This widget always renders the same way; kept for the "
                 "TOML spec.",
            **({} if len(view_options) > 1 else {"show_if": False})),
    ]
    if name:
        label, src, req, help_ = name
        fields.append(_wf("name", label, "saved_item", required=req,
                          help=help_,
                          **({"options_from": src} if src else {})))
    else:
        fields.append(_wf("name", "Name", "saved_item", show_if=False,
                          help="Unused for this widget."))
    if time:
        fields.append(_wf("time", "Time window", "time_window",
                          options_from="time",
                          help="Window for time-based data."))
        fields.append(_wf("from_date", "From date", "text", advanced=True,
                          help="ISO date, for custom range windows."))
        fields.append(_wf("to_date", "To date", "text", advanced=True,
                          help="ISO date, for custom range windows."))
    else:
        fields.append(_wf("time", "Time window", "time_window", show_if=False,
                          help="Not used â€” this widget always shows the "
                               "live list."))
        fields.append(_wf("from_date", "From date", "text", advanced=True,
                          show_if=False, help="Not used by this widget."))
        fields.append(_wf("to_date", "To date", "text", advanced=True,
                          show_if=False, help="Not used by this widget."))
    fields.append(_wf("title", "Title", "text", advanced=True,
                      help="Heading shown above the widget."))
    fields.append(_wf("limit", "Max rows", "number", min=1, advanced=True,
                      show_if=limit,
                      help="Cap the number of rows shown."))
    fields.append(_wf("span", "Wide on home", "number", advanced=True,
                      help="2 = double width in the home grid (1 or 2)."))
    fields.append(_wf("hide_on", "Hide on", "multiselect",
                      options=["phone", "desktop"], advanced=True,
                      help="Hide this widget on phones or desktops (home "
                           "layout only)."))
    fields.append(_wf("live", "Interactive in note preview", "bool",
                      default=True, advanced=True,
                      help="Interactive by default; set false to make this "
                           "widget read-only in markdown previews."))
    # Tone field for data-driven colours (optional, for widgets that support it)
    fields.append(_wf("tone", "Tone", "select",
                      options=["chart-1", "chart-2", "chart-3", "chart-4",
                               "chart-5", "chart-6", "chart-7", "chart-8",
                               "success", "error", "warn"],
                      advanced=True,
                      help="Color tone for data-driven display. Choose a chart "
                           "color, or semantic tones (success/error/warn)."))
    fields.extend(extra)
    return fields


_TODO_STARTERS = (
    {"id": "tasks_today", "label": "Today's tasks",
     "description": "Tasks due today, grouped by timeline.",
     "body": 'view = "todo"\ndue = "today"\ntone = "chart-1"\n'},
    {"id": "tasks_overdue", "label": "Overdue tasks",
     "description": "Tasks past their due date.",
     "body": 'view = "todo"\ndue = "overdue"\ntone = "error"\n'},
    {"id": "tasks_week", "label": "Due this week",
     "description": "Tasks due within the next seven days.",
     "body": 'view = "todo"\ndue = "week"\ngroupby = "timeline"\ntone = "chart-2"\n'},
    {"id": "tasks_top", "label": "Top priority",
     "description": "Your priority-A tasks.",
     "body": 'view = "todo"\npriority = "A"\ntone = "chart-3"\n'},
    {"id": "tasks_by_project", "label": "Tasks by project",
     "description": "All open tasks grouped by project.",
     "body": 'view = "todo"\ngroupby = "project"\ntone = "chart-4"\n'},
)

_RECORDS_STARTERS = (
    {"id": "records_today", "label": "Today's records",
     "description": "Everything you logged today.",
     "body": 'view = "records"\ntime = "td"\nlimit = 8\n'},
    {"id": "records_month", "label": "This month's records",
     "description": "This month's records, newest first.",
     "body": 'view = "records"\ntime = "tm"\nlimit = 10\n'},
)


def _register_builtin_widgets():
    """Register the built-in embed kinds into ptos_widgets.

    owns_name predicates mirror the historical inference checks
    exactly (see resolve_embed's docstring for the order). Gallery
    metadata (label/description/icon/category/named/fields/starters)
    is declared alongside each kind; _widget_fields builds the common
    field list and its keys are validated against each kind's
    whitelist at registration.
    """
    reg = ptos_widgets.register
    reg("dashboard", _w_dashboard, infer_order=10,
        owns_name=lambda n, q: (isinstance(q.get("dashboards"), dict)
                                and n in q["dashboards"]),
        label="Dashboard",
        description="A group of saved metric and query numbers.",
        icon="layout", category="numbers", named=True,
        interactive_default=False,
        fields=_widget_fields(
            "dashboard", view_options=("dashboard",),
            name=("Dashboard", "saved.dashboard", True,
                  "Saved dashboard name from the Query Builder.")))
    reg("metric", _w_metric, infer_order=20,
        owns_name=lambda n, q: (isinstance(q.get("metrics"), dict)
                                and n in q["metrics"]),
        label="Metric",
        description="One saved number â€” a sum, count or average.",
        icon="hash", category="numbers", named=True,
        interactive_default=False,
        fields=_widget_fields(
            "metric", view_options=("metric",),
            name=("Metric", "saved.metric", True,
                  "Saved metric name from the Query Builder.")))
    reg("threshold", _w_threshold, keys=("all",), needs_name=False,
        infer_order=30,
        owns_name=lambda n, q: n in ptos.get_thresholds(),
        label="Threshold",
        description="Budget or target warnings with status bars.",
        icon="gauge", category="goals", named=True,
        interactive_default=False,
        starters=({"id": "thresholds_month", "label": "Thresholds",
                   "description": "All thresholds for this month.",
                   "body": 'view = "threshold"\ntime = "tm"\ntone = "success"\n'},),
        fields=_widget_fields(
            "threshold", view_options=("threshold",),
            name=("Threshold", "saved.threshold", False,
                  "Saved threshold name â€” leave empty to show all "
                  "(filtered by the home thresholds setting)."),
            extra=(_wf("all", "All thresholds", "bool", advanced=True,
                       help="Include every configured threshold."),)))
    reg("board", _w_board, infer_order=40,
        owns_name=lambda n, q: isinstance(q.get(f"board.{n}"), dict),
        label="Board",
        description="Kanban columns from a saved board.",
        icon="columns", category="projects", named=True,
        interactive_default=False,
        fields=_widget_fields(
            "board", view_options=("board",),
            name=("Board", "saved.board", True,
                  "Saved board name from the Query Builder.")))
    reg("habit", _w_habit, infer_order=50,
        owns_name=lambda n, q: isinstance(q.get(f"habit.{n}"), dict),
        label="Habit",
        description="Calendar heatmap and streak for a habit.",
        icon="calendar-check", category="goals", named=True,
        interactive_default=True,
        fields=_widget_fields(
            "habit", view_options=("habit",),
            name=("Habit", "saved.habit", True,
                  "Saved habit name from the Query Builder.")))
    reg("calendar", _w_calendar, infer_order=60,
        owns_name=lambda n, q: (n == "__all__"
                                or isinstance(q.get(f"calendar.{n}"), dict)),
        label="Calendar",
        description="Month grid of records for a calendar view.",
        icon="calendar", category="goals", named=True,
        interactive_default=False,
        fields=_widget_fields(
            "calendar", view_options=("calendar",),
            name=("Calendar", "saved.calendar", True,
                  "Saved calendar name â€” __all__ is the global "
                  "'All records' view.")))
    reg("due", _w_due, keys=("days",), infer_order=70,
        owns_name=lambda n, q: (n in ("default", "__DEFAULT__")
                                or isinstance(q.get(f"due.{n}"), dict)),
        label="Due",
        description="Due and overdue tasks from a saved due view.",
        icon="clock", category="tasks", named=True,
        interactive_default=False,
starters=({"id": "due_default", "label": "Overdue records",
                   "description": "Default due view â€” overdue and "
                                 "upcoming tasks.",
                   "body": 'view = "due"\nname = "default"\nlimit = 5\ntone = "warn"\n'},),
        fields=_widget_fields(
            "due", view_options=("due",), time=False,
            name=("Due view", "saved.due", True,
                  "Saved due view name, e.g. default."),
            extra=(_wf("days", "Days", "select",
                       options=["0", "1", "7", "14"], advanced=True,
                       help="Override the saved due window."),)))
    reg("project", _w_project, infer_order=80,
        owns_name=lambda n, q: isinstance(q.get(f"project.{n}"), dict),
        label="Project",
        description="Project overview with drift, records and notes.",
        icon="folder", category="projects", named=True,
        interactive_default=False,
        fields=_widget_fields(
            "project", view_options=("project",), time=False,
            name=("Project", "saved.project", True,
                  "Saved project name from the Query Builder.")))
    reg("todo", _w_todo, keys=TODO_VIEW_FILTERS, needs_name=False,
        infer_order=85,
        owns_name=lambda n, q: isinstance(q.get(f"todo.{n}"), dict),
        label="Task list",
        description="Live todo list with filters.",
        icon="check-square", category="tasks", named=True,
        interactive_default=True,
        starters=_TODO_STARTERS,
        fields=_widget_fields(
            "todo", view_options=("todo",), time=False,
            name=("Saved todo view", "saved.todo", False,
                  "Optional saved view to start from â€” inline filters "
                  "below override it."),
            extra=(
                _wf("project", "Projects", "chips",
                    options_from="todo.projects",
                    help="Only these +Projects (empty = all)."),
                _wf("context", "Contexts", "chips",
                    options_from="todo.contexts",
                    help="Only these @contexts (empty = all)."),
                _wf("priority", "Priorities", "chips",
                    options_from="todo.priorities",
                    help="Only these priorities, e.g. A."),
                _wf("due", "Due", "select", options=list(TODO_DUE_VALUES),
                    help="Cut to one due bucket, or none/week."),
                _wf("search", "Search", "text",
                    help="Glob search over the description, e.g. call*."),
                _wf("linked_to", "Linked to", "text", advanced=True,
                    help="Only todos linking to a type:id target."),
                _wf("include_done", "Include done", "bool", advanced=True,
                    help="Append a recent-done bucket."),
                _wf("hide_routines", "Hide routines", "bool", advanced=True,
                    help="Drop +routine todos when no project filter is set."),
                _wf("groupby", "Group by", "select",
                    options=list(_TODO_GROUPBYS)),
                _wf("sort", "Sort", "select",
                    options=[s for s in _TODO_SORTS if s]),
                _wf("add", "Show add box", "bool", advanced=True,
                    help="Show the quick-add box in the widget."),
                _wf("area", "Area", "chips",
                    options_from="todo.areas",
                    help="Only this area (empty = all)."),
                _wf("attrs", "Attributes", "chips",
                    options_from="todo.attrs",
                    help="Generic key:value todo attributes to filter by."),
            )))
    reg("query", _w_query, views=("group", "pivot", "trend"),
        keys=("chart",), infer_order=90,
        owns_name=lambda n, q: (isinstance(q.get(n), dict)
                                and n not in ("metrics", "dashboards")),
        label="Query",
        description="Saved query as a table or chart.",
        icon="search", category="tables", named=True,
        interactive_default=False,
        fields=_widget_fields(
            "query", view_options=("query", "group", "pivot", "trend"),
            name=("Query", "saved.query", True,
                  "Saved query name from the Query Builder."),
            extra=(_wf("chart", "Chart", "select",
                       options=["bar", "hbar", "line", "stacked"],
                       advanced=True,
                       help="Chart style for group (bar/hbar), trend "
                            "(bar/line) and pivot (stacked/bar) views."),)))
    reg("records", _w_records, keys=("where", "chart"), needs_name=False,
        infer_order=99,
        label="Records",
        description="Live records table from a filter expression.",
        icon="table", category="tables", named=False,
        interactive_default=True,
        starters=_RECORDS_STARTERS,
        fields=_widget_fields(
            "records", view_options=("records",),
            name=("Name", "", False,
                  "Unused â€” records views take a filter instead."),
            extra=(
                _wf("where", "Filter", "field_filter",
                    help="Filter expression, e.g. type=expense AND "
                         "amount>100."),
                _wf("chart", "Chart", "select",
                    options=["bar", "hbar", "line", "stacked"],
                    advanced=True,
                    help="Reserved â€” records views render as a table."),
            )))
    reg("todo_summary", _w_todo_summary, keys=("area",), needs_name=False,
        infer_order=99,
        label="Task summary",
        description="Counts of open, due and overdue tasks.",
        icon="list", category="tasks", named=False,
        interactive_default=False,
        fields=_widget_fields(
            "todo_summary", view_options=("todo_summary",), limit=False, time=False,
            extra=(
                _wf("area", "Area", "chips", options_from="todo.areas",
                    help="Only count tasks in this area."),
            )), quick_add=True,
        starters=({"id": "task_summary", "label": "Task summary",
                   "description": "Counts of open, due and overdue tasks.",
                   "body": 'view = "todo_summary"\n'},))
    reg("journal", _w_journal, needs_name=False, infer_order=99,
        label="Journal",
        description="Recent journal entries.",
        icon="book", category="capture", named=False,
        interactive_default=False,
        fields=_widget_fields(
            "journal", view_options=("journal",), limit=False, time=False,
            extra=()), quick_add=True,
        starters=({"id": "journal_preview", "label": "Journal",
                   "description": "Recent journal entries.",
                   "body": 'view = "journal"\n'},))
    reg("capture", _w_capture, needs_name=False, infer_order=99,
        label="Quick capture",
        description="Type a line and save it as a capture record.",
        icon="inbox", category="capture", named=False,
        interactive_default=False,
        starters=({"id": "capture_box", "label": "Quick capture",
                   "description": "Type a line and save it.",
                   "body": 'view = "capture"\n'},),
        fields=_widget_fields(
            "capture", view_options=("capture",), limit=False, time=False,
            extra=()), quick_add=True)
    reg("quick_add", _w_quick_add, needs_name=False, infer_order=99,
        label="Quick add",
        description="One-tap buttons for your common presets.",
        icon="zap", category="capture", named=False,
        interactive_default=False,
        starters=({"id": "quick_add_bar", "label": "Quick add",
                   "description": "One-tap buttons for your common presets.",
                   "body": 'view = "quick_add"\n'},),
        fields=_widget_fields(
            "quick_add", view_options=("quick_add",), limit=False, time=False,
            extra=()), quick_add=True)
    reg("quick_add_multi", _w_quick_add_multi, needs_name=False,
        infer_order=99,
        label="Quick add multi",
        description="Pick from multi-field presets.",
        icon="layers", category="capture", named=False,
        interactive_default=False,
        starters=({"id": "quick_add_multi_bar", "label": "Quick add multi",
                   "description": "Pick from multi-field presets.",
                   "body": 'view = "quick_add_multi"\n'},),
        fields=_widget_fields(
            "quick_add_multi", view_options=("quick_add_multi",), limit=False,
            time=False, extra=()), quick_add=True)
    reg("time_picker", _w_time_picker, needs_name=False, infer_order=99,
        label="Time window picker",
        description="Choose the time window for time-aware widgets on Home.",
        icon="calendar", category="numbers", named=False,
        interactive_default=True,
        starters=({"id": "time_window_picker", "label": "Time window",
                   "description": "A Home-wide time window selector.",
                   "body": 'view = "time_picker"\nlive = true\n'},),
        fields=_widget_fields("time_picker", view_options=("time_picker",), limit=False,
                              time=False, extra=()),
        quick_add=True)


_register_builtin_widgets()


def _calendar_embed_month(time, from_date):
    """Resolve (year, month) for a calendar embed from its window spec.

    from_date wins (its month is shown); otherwise `time` resolves to its
    start month; with neither the current month is used. Resolution falls
    back to today for an unparseable window, matching the calendar page.
    """
    ref = None
    if from_date:
        try:
            ref = ptos.parse_from_to(from_date)
        except Exception:
            ref = None
    if ref is None and time:
        try:
            ref = _resolve_time(time)[0]
        except Exception:
            ref = None
    ref = ref or ptos.today()
    return ref.year, ref.month


def _project_embed_data(name):
    """Return the drift signals for one configured ["project.NAME"] entry."""
    overview = get_projects_overview()
    for p in overview:
        if p.get("name") == name:
            return p
    raise PTOSError(f"Project '{name}' not found in queries.toml")


def _project_json(data):
    result = dict(data)
    result["notes"] = [
        {**note, "display_name": ptos.note_title(str(note.get("path") or ""))}
        for note in result.get("notes", [])
    ]
    for key in ("open_items", "done_items"):
        rows = []
        for task in result.get(key, []):
            due = getattr(task, "due", None)
            completed = getattr(task, "completed_date", None)
            rows.append({
                "description": getattr(task, "description", ""),
                "priority": getattr(task, "priority", "") or "",
                "due": due.isoformat() if due else "",
                "completed_date": completed.isoformat() if completed else "",
                "projects": list(getattr(task, "projects", []) or []),
                "contexts": list(getattr(task, "contexts", []) or []),
            })
        result[key] = rows
    result["kind"] = "project"
    return result


def get_todo_view_names():
    """Saved ["todo.NAME"] view sections, for the embed picker menu."""
    try:
        all_q = get_queries()
    except Exception:
        all_q = {}
    return sorted(k[5:] for k in all_q
                  if k.startswith("todo.") and isinstance(all_q[k], dict))


def get_todo_views():
    """Return saved Todo view definitions keyed by their short names."""
    try:
        all_q = get_queries()
    except Exception:
        all_q = {}
    return {k[5:]: dict(v) for k, v in all_q.items()
            if k.startswith("todo.") and isinstance(v, dict) and k[5:]}


def _folder_of(entry, name, auto_counts=None):
    folder = ""
    if isinstance(entry, dict):
        raw = entry.get("folder", "")
        if isinstance(raw, str):
            raw = raw.strip().replace("\\", "/")
            parts = [p.strip() for p in raw.split("/") if p.strip()]
            folder = "/".join(parts[:3])
    if folder:
        return folder, "explicit"
    if auto_counts:
        prefix = name.split("_", 1)[0] if "_" in name else ""
        if prefix and auto_counts.get(prefix, 0) >= 3:
            return prefix, "auto"
    return "", ""


def get_queries_catalog():
    """Return catalog entries for queries/metrics/dashboards/thresholds with folder metadata."""
    q = get_queries()
    queries = [k for k, v in q.items()
               if isinstance(v, dict) and k not in _RESERVED_TOP_KEYS
               and not k.startswith(("due.", "board.", "habit.", "calendar.", "threshold.", "todo."))]
    metrics = list((q.get("metrics") or {}).keys())
    dashboards = list((q.get("dashboards") or {}).keys())
    thresholds = [k[len("threshold."):] for k in q.keys() if k.startswith("threshold.")]

    def auto_counts(names, getter):
        counts = {}
        for name in names:
            entry = getter(name)
            if isinstance(entry, dict):
                raw = entry.get("folder", "")
                if isinstance(raw, str) and raw.strip():
                    continue
            prefix = name.split("_", 1)[0] if "_" in name else ""
            if prefix:
                counts[prefix] = counts.get(prefix, 0) + 1
        return counts

    q_counts = auto_counts(queries, lambda n: q.get(n))
    m_counts = auto_counts(metrics, lambda n: (q.get("metrics") or {}).get(n))
    d_counts = auto_counts(dashboards, lambda n: (q.get("dashboards") or {}).get(n))
    t_counts = auto_counts(thresholds, lambda n: q.get(f"threshold.{n}"))

    items = []
    for name in queries:
        folder, source = _folder_of(q.get(name), name, q_counts)
        items.append({"kind": "queries", "name": name, "folder": folder, "folder_source": source})
    for name in metrics:
        folder, source = _folder_of((q.get("metrics") or {}).get(name), name, m_counts)
        items.append({"kind": "metrics", "name": name, "folder": folder, "folder_source": source})
    for name in dashboards:
        folder, source = _folder_of((q.get("dashboards") or {}).get(name), name, d_counts)
        items.append({"kind": "dashboards", "name": name, "folder": folder, "folder_source": source})
    for name in thresholds:
        folder, source = _folder_of(q.get(f"threshold.{name}"), name, t_counts)
        items.append({"kind": "thresholds", "name": name, "folder": folder, "folder_source": source})

    folders = {}
    for it in items:
        f = it["folder"] or "unfiled"
        folders[f] = folders.get(f, 0) + 1
    return {
        "items": items,
        "queries": queries, "metrics": metrics, "dashboards": dashboards, "thresholds": thresholds,
        "folders": folders,
    }




def rename_folder(old_name, new_name):
    """Reassign all items from old_name folder to new_name.

    Names of items are unchanged; only the folder value changes.
    If new_name is empty, items go to Unfiled.
    Returns dict with ok, moved_count, and any errors.
    """
    if not old_name:
        return {"ok": False, "error": "No folder specified"}
    if not new_name:
        return clear_folder(old_name)

    # Validate new_name
    try:
        _validate_name(new_name)
    except PTOSError as e:
        return {"ok": False, "error": str(e)}

    # Load current queries
    q = get_queries()

    # Find all items in old folder across all kinds
    moved = 0
    errors = []

    # Queries
    for name, entry in q.items():
        if isinstance(entry, dict) and not name.startswith(("due.", "board.", "habit.", "calendar.", "threshold.", "todo.")):
            if _normalize_folder(entry.get("folder", "")) == old_name:
                entry["folder"] = new_name
                moved += 1

    # Metrics
    metrics = q.get("metrics") or {}
    for name, entry in metrics.items():
        if isinstance(entry, dict):
            if _normalize_folder(entry.get("folder", "")) == old_name:
                entry["folder"] = new_name
                moved += 1

    # Dashboards
    dashboards = q.get("dashboards") or {}
    for name, entry in dashboards.items():
        if isinstance(entry, dict):
            if _normalize_folder(entry.get("folder", "")) == old_name:
                entry["folder"] = new_name
                moved += 1

    # Thresholds
    for name in q.keys():
        if name.startswith("threshold."):
            entry = q[name]
            if isinstance(entry, dict):
                if _normalize_folder(entry.get("folder", "")) == old_name:
                    entry["folder"] = new_name
                    moved += 1

    # Save the updated queries
    try:
        _write_queries_toml()
    except Exception as e:
        return {"ok": False, "error": f"Failed to save: {e}"}

    return {"ok": True, "moved_count": moved, "errors": errors}


def clear_folder(folder_name):
    """Move all items from folder_name to Unfiled (clear folder).

    Returns dict with ok, moved_count, and any errors.
    """
    if not folder_name:
        return {"ok": False, "error": "No folder specified"}

    # Load current queries
    q = get_queries()

    moved = 0
    errors = []

    # Queries
    for name, entry in q.items():
        if isinstance(entry, dict) and not name.startswith(("due.", "board.", "habit.", "calendar.", "threshold.", "todo.")):
            if _normalize_folder(entry.get("folder", "")) == folder_name:
                entry["folder"] = ""
                moved += 1

    # Metrics
    metrics = q.get("metrics") or {}
    for name, entry in metrics.items():
        if isinstance(entry, dict):
            if _normalize_folder(entry.get("folder", "")) == folder_name:
                entry["folder"] = ""
                moved += 1

    # Dashboards
    dashboards = q.get("dashboards") or {}
    for name, entry in dashboards.items():
        if isinstance(entry, dict):
            if _normalize_folder(entry.get("folder", "")) == folder_name:
                entry["folder"] = ""
                moved += 1

    # Thresholds
    for name in q.keys():
        if name.startswith("threshold."):
            entry = q[name]
            if isinstance(entry, dict):
                if _normalize_folder(entry.get("folder", "")) == folder_name:
                    entry["folder"] = ""
                    moved += 1

    # Save the updated queries
    try:
        _write_queries_toml()
    except Exception as e:
        return {"ok": False, "error": f"Failed to save: {e}"}

    return {"ok": True, "moved_count": moved, "errors": errors}
def get_embed_candidates():
    """Return the embeddable names grouped by kind, for the ``/`` menu.

    Lists base queries, metrics, dashboards, thresholds, boards, habits,
    calendars, due sections, projects and todo views that a ```ptos
    embed can reference. Mirrors the filtering each owning page applies
    so the page and the editor menu can never drift apart.
    """
    try:
        all_q = get_queries()
    except Exception:
        all_q = {}
    queries = [k for k in all_q
               if k not in ("metrics", "dashboards", "due")
               and not k.startswith(("board.", "habit.", "calendar.",
                                     "due.", "project.", "threshold.",
                                     "todo."))
               and not (isinstance(all_q[k], dict) and "alias" in all_q[k])]
    thresholds = [k[10:] for k in all_q
                  if k.startswith("threshold.") and isinstance(all_q[k], dict)]
    boards = [k[6:] for k in all_q
              if k.startswith("board.") and isinstance(all_q[k], dict)]
    calendars = [k[9:] for k in all_q
                 if k.startswith("calendar.") and isinstance(all_q[k], dict)]
    due = sorted(k[4:] for k in all_q
                 if k.startswith("due.") and isinstance(all_q[k], dict))
    projects = [k[8:] for k in all_q
                if k.startswith("project.") and isinstance(all_q[k], dict)]
    if "default" in due:
        due = ["default"] + [d for d in due if d != "default"]
    return {
        "queries": queries,
        "metrics": list((all_q.get("metrics") or {}).keys()),
        "dashboards": list((all_q.get("dashboards") or {}).keys()),
        "thresholds": thresholds,
        "boards": sorted(boards),
        "habits": get_habit_names(),
        "calendars": sorted(calendars),
        "due": due,
        "projects": sorted(projects),
        "todos": get_todo_view_names(),
    }


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Widget catalog â€” gallery metadata, option sources, form validation
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def _saved_description_time(value):
    labels = {
        "td": "today", "yd": "yesterday", "tw": "this week",
        "lw": "last week", "tm": "this month", "lm": "last month",
        "tq": "this quarter", "lq": "last quarter", "ty": "this year",
        "ly": "last year", "all": "all time",
        "this-month": "this month", "last-month": "last month",
        "this-week": "this week", "last-week": "last week",
        "this-year": "this year", "last-year": "last year",
    }
    raw = str(value or "").strip()
    return labels.get(raw.lower(), raw.replace("-", " "))


def _saved_definition(kind, name, queries):
    if kind == "query":
        return queries.get(name)
    if kind in ("metric", "dashboard"):
        section = queries.get({"metric": "metrics",
                               "dashboard": "dashboards"}[kind]) or {}
        return section.get(name) if isinstance(section, dict) else None
    value = queries.get(f"{kind}.{name}")
    if kind == "habit" and not isinstance(value, dict):
        habits = (get_config().get("habits") or {})
        return habits.get(name) if isinstance(habits, dict) else None
    return value


def describe_saved(kind, name, cfg=None):
    """Describe a saved widget item without resolving or querying its data."""
    kind = str(kind or "").strip().lower()
    name = str(name or "").strip()
    if cfg is None:
        try:
            cfg = _saved_definition(kind, name, get_queries())
        except Exception:
            cfg = None
    if not isinstance(cfg, dict):
        return {"description": kind.replace("_", " ").title() or "Saved item",
                "tag": ""}

    parts = []
    tag = ""
    if kind == "query":
        where = str(cfg.get("where") or "").strip()
        if where:
            parts.append(where)
        group = cfg.get("group") or cfg.get("pivot")
        if group:
            parts.append("by " + str(group))
        if cfg.get("time"):
            parts.append(_saved_description_time(cfg["time"]))
        tag = "chart" if (cfg.get("chart") or group or cfg.get("trend")) else "table"
    elif kind == "metric":
        if cfg.get("ratio"):
            pair = cfg["ratio"]
            parts.append("Ratio of " + " to ".join(map(str, pair))
                         if isinstance(pair, (list, tuple)) else
                         "Ratio of " + str(pair))
        else:
            for op in ("avg", "sum", "count", "min", "max"):
                if op in cfg:
                    label = {"avg": "Average", "sum": "Sum", "count": "Count",
                             "min": "Minimum", "max": "Maximum"}[op]
                    parts.append(label + " of " + str(cfg[op]))
                    break
    elif kind == "dashboard":
        count = sum(len(cfg.get(k) or []) for k in ("metrics", "queries"))
        parts.append(f"{count} item" + ("s" if count != 1 else "")
                     if count else "Saved dashboard")
    elif kind == "threshold":
        if cfg.get("metric"):
            parts.append("Metric " + str(cfg["metric"]))
        if cfg.get("value") is not None:
            parts.append("target " + str(cfg["value"]))
        if cfg.get("time"):
            parts.append(_saved_description_time(cfg["time"]))
        tag = "limit"
    elif kind == "board":
        columns = cfg.get("columns") or []
        parts.append("Columns: " + ", ".join(map(str, columns[:4]))
                     if columns else "Saved board")
    elif kind == "habit":
        parts.append(str(cfg.get("frequency") or cfg.get("cadence")
                         or cfg.get("where") or "Configured habit"))
    elif kind == "calendar":
        filters = cfg.get("filters") or []
        parts.append((f"{len(filters)} filter" +
                      ("s" if len(filters) != 1 else "")) if filters
                     else "All records")
        if cfg.get("time_window"):
            parts.append(_saved_description_time(cfg["time_window"]))
    elif kind == "due":
        parts.append(str(cfg.get("title") or "Due and overdue tasks"))
        if cfg.get("days") is not None:
            parts.append(f"{cfg['days']} day window")
    elif kind == "project":
        parts.append(str(cfg.get("description") or cfg.get("where")
                         or "Project overview"))
    elif kind == "todo":
        filters = [f"{key}: {cfg[key]}" for key in
                   ("due", "priority", "project", "context") if cfg.get(key)]
        parts.extend(filters or ["Saved task list"])
    description = " Â· ".join(p for p in parts if p)
    return {"description": description[:160] or
            kind.replace("_", " ").title() or "Saved item", "tag": tag}


_SAVED_KIND_KEY = {
    "dashboard": "dashboards", "metric": "metrics", "threshold": "thresholds",
    "board": "boards", "habit": "habits", "calendar": "calendars",
    "due": "due", "project": "projects", "query": "queries", "todo": "todos",
}


def get_widget_options(source):
    """Values for a gallery field's options_from source string.

    Sources: todo.projects, todo.contexts, todo.areas, todo.attrs,
    todo.priorities, time, schema.types, schema.fields (union across all allowed types,
    for expression autocomplete), schema.fields:<type>, saved.<kind>
    (dashboard, metric, threshold, board, habit, calendar, due, project,
    query, todo). Unknown sources raise PTOSError so a typo surfaces
    instead of silently rendering an empty dropdown.
    """
    source = str(source or "").strip()
    if source == "todo.projects":
        return list(get_todo_projects())
    if source == "todo.contexts":
        return list(get_todo_contexts())
    if source == "todo.areas":
        return list(get_todo_areas())
    if source == "todo.attrs":
        attrs = get_todo_attributes()
        return [f"{key}:{value}"
                for key in sorted(attrs)
                for value in sorted(attrs[key])]
    if source == "todo.priorities":
        try:
            labels = (get_config().get("todo") or {}).get("priority_labels")
        except Exception:
            labels = None
        if isinstance(labels, dict) and labels:
            return sorted(labels)
        return ["A", "B", "C", "D"]
    if source == "time":
        codes = ["@home"] + list(ptos._TIME_ALIASES) + ["all"]
        try:
            for name in get_config().get("cycles", {}):
                codes.extend([name, f"{name}-1"])
        except Exception:
            pass
        return codes
    if source == "schema.types":
        try:
            schema = ptos.get_schema()
        except Exception:
            schema = {}
        return list((schema.get("types") or {}).get("allowed") or [])
    if source == "schema.fields":
        try:
            schema = ptos.get_schema()
        except Exception:
            schema = {}
        out = []
        for t in (schema.get("types") or {}).get("allowed") or ():
            for f in ptos.filter_fields_for_type(t):
                if f not in out:
                    out.append(f)
        return out
    if source.startswith("schema.fields:"):
        rtype = source.split(":", 1)[1].strip()
        return [str(f) for f in ptos.filter_fields_for_type(rtype)]
    if source.startswith("saved."):
        kind = source.split(".", 1)[1].strip()
        ckey = _SAVED_KIND_KEY.get(kind)
        if ckey is None:
            raise PTOSError(f"Unknown option source '{source}'")
        cand = get_embed_candidates()
        vals = list(cand.get(ckey) or [])
        if kind == "calendar" and "__all__" not in vals:
            vals = ["__all__"] + vals
        return vals
    raise PTOSError(f"Unknown option source '{source}'")


def get_widget_catalog():
    """Gallery catalog: categories, per-kind metadata, visible starters.

    Starters whose body names a saved item the workspace does not have
    are hidden (threshold is the deliberate exception â€” a nameless
    threshold starter shows every configured threshold). The catalog
    only reports what is usable; nothing here writes config.
    """
    import tomllib
    try:
        cand = get_embed_candidates()
    except Exception:
        cand = {}
    kinds_out = [ptos_widgets.catalog_entry(e) for e in ptos_widgets.kinds()]
    kind_counts = {}
    for kind in kinds_out:
        category = kind.get("category")
        if category:
            kind_counts[category] = kind_counts.get(category, 0) + 1
    starters = []
    for entry in ptos_widgets.kinds():
        ckey = _SAVED_KIND_KEY.get(entry["kind"])
        for st in ptos_widgets.starters_for(entry):
            body = st.get("body", "")
            try:
                spec = tomllib.loads(body) if body.strip() else {}
            except Exception:
                continue
            nm = str(spec.get("name") or "").strip()
            if ckey and entry.get("named") and nm:
                if nm not in (cand.get(ckey) or []):
                    continue  # hidden until the user has that item
            starters.append({
                "id": st.get("id"),
                "label": st.get("label"),
                "description": st.get("description", ""),
                "body": body,
                "kind": entry["kind"],
                "category": entry.get("category"),
            })
    return {
        "categories": [dict(c, count=kind_counts.get(c["id"], 0))
                       for c in ptos_widgets.CATEGORIES],
        "kinds": kinds_out,
        "starters": starters,
    }


def validate_widget_spec(spec):
    """Static form validation for a widget spec: {"ok", "errors"}.

    Mirrors the resolver's input rules (kind detection, unknown keys,
    name-required) plus the registry's field metadata (required,
    types, select options), so the gallery form can show inline errors
    without running any data query. `errors` is a list of
    {field, message} dicts; an empty list means the spec is structurally
    valid (a bad saved name still fails at render time).
    """
    if not isinstance(spec, dict):
        raise PTOSError("Widget spec must be a TOML table")
    view = str(spec.get("view") or "").strip().lower()
    name = str(spec.get("name") or "").strip()
    if not name and not view:
        return {"ok": False, "errors": [
            {"field": "name",
             "message": "Choose a saved item or set a view"}]}
    entry = None
    if view:
        entry = ptos_widgets.get_kind(view)
        if entry is None:
            return {"ok": False, "errors": [
                {"field": "view", "message": f"Unknown view '{view}'"}]}
    else:
        try:
            queries = ptos.get_queries()
        except Exception:
            queries = {}
        owners = ptos_widgets.infer_kinds(name, queries)
        if not owners:
            return {"ok": False, "errors": [
                {"field": "name",
                 "message": f"No widget kind owns '{name}' â€” add "
                            f'view = "..." to pick one'}]}
        if len(owners) > 1:
            return {"ok": False, "errors": [
                {"field": "view",
                 "message": f"'{name}' exists in multiple sections "
                            f"({', '.join(owners)}) â€” pick a view"}]}
        entry = ptos_widgets.get_kind(owners[0])
    errors = []
    for k in ptos_widgets.unknown_keys(entry, spec):
        errors.append({"field": k,
                       "message": f"'{k}' is not a valid key for "
                                  f"{entry['kind']} views"})
    limit = spec.get("limit")
    if (isinstance(limit, int) and not isinstance(limit, bool)
            and limit > ptos_widgets.MAX_ROW_LIMIT):
        errors.append({"field": "limit",
                       "message": f"Max rows above "
                                  f"{ptos_widgets.MAX_ROW_LIMIT} is not "
                                  f"allowed"})
    if "span" in spec:
        s = spec["span"]
        if (isinstance(s, bool) or not isinstance(s, int)
                or s not in (1, 2)):
            errors.append({"field": "span",
                           "message": "Wide on home must be 1 or 2"})
    field_errs = ptos_widgets.field_errors(entry, spec)
    if (entry["needs_name"] and not name
            and not any(e["field"] == "name" for e in field_errs)):
        errors.append({"field": "name", "message": "Choose a saved item"})
    errors.extend(field_errs)
    return {"ok": not errors, "errors": errors}


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Save query
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def save_query(name, where_expr, time="tm", group=None, search=None,
               pivot=None, count=False, sort=None, trend=None, overwrite=False):
    """Save a named query to queries.toml using tomli-w.

    where_expr: a single expression string already in canonical form,
                e.g. "type=expense AND domain!=work"

    Returns: {"ok": True, "name": name}
    Raises:  PTOSError on failure or name conflict (when overwrite=False).
    """
    import tomli_w
    name = ptos.normalize_name(name)
    if not name:
        raise PTOSError("Query name cannot be empty")
    if not ptos.is_valid_name(name):
        raise PTOSError(ptos.invalid_name_error("query", name))

    try:
        data = ptos._load("queries", ptos.QUERIES_PATH)
    except Exception:
        data = {}

    if name in data and name not in ("metrics", "dashboards", "due") and not overwrite:
        raise PTOSError(f"Query '{name}' already exists in queries.toml")

    entry = {}
    if where_expr and where_expr.strip():
        entry["where"] = where_expr.strip()
    entry["time"] = time
    if group:
        entry["group"] = group if isinstance(group, list) else [group]
    if sort:
        entry["sort"] = sort
    if search:
        entry["search"] = search
    if pivot and len(pivot) >= 2:
        entry["pivot"] = pivot
        if count:
            entry["count"] = True
    if trend is not None:
        entry["trend"] = trend

    data[name] = entry

    with ptos.AtomicWrite(ptos.QUERIES_PATH, "queries") as w:
        tomli_w.dump(data, w.stream)

    return {"ok": True, "name": name}


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Edit / Delete
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def find_records(filters, time="all", search=None):
    """Find records matching filters + time + search.
    Returns list of {filepath, filename, line, parsed} dicts.
    parsed is a flat dict of the record fields for display.
    """
    try:
        start, end = _resolve_time(time)
    except PTOSError:
        start, end = __import__("datetime").date.min, __import__("datetime").date.max

    matches = ptos.find_records_with_location(filters, search=search,
                                               start=start, end=end,
                                               include_demo=True)
    results = []
    for filepath, _idx, line in matches:
        row = _parse_record(line)
        results.append({
            "filepath": filepath,
            "filename": os.path.basename(filepath),
            "line":     line,
            "parsed":   row or {},
        })
    return results


def _line_type(line):
    """type= of a raw record line, or None if it won't parse."""
    if not line:
        return None
    parsed = ptos.parse_line(line)
    return parsed[1].get("type") if parsed else None


def _touched_types(*lines):
    """The set of record types across *lines* â€” the types a write invalidated.
    Returns None when no type could be read, which makes the caller fall back
    to clearing every suggestion cache (the safe direction)."""
    found = {t for t in (_line_type(line) for line in lines) if t}
    return found or None


def edit_record(filepath, old_line, set_args=None, new_note=None, lineno=None):
    """Apply --set changes and/or note replacement to one record.
    lineno: 0-based file line index for precise targeting (handles duplicates).
    Returns {"old_line", "new_line", "changed_date"} or raises PTOSError.
    """
    try:
        new_line, changed_date = ptos.apply_set(old_line, set_args or [], new_note)
    except SystemExit as e:
        raise PTOSError(str(e))
    except Exception as e:
        raise PTOSError(str(e))

    if new_line == old_line:
        raise PTOSError("No changes â€” new record is identical to old.")

    try:
        if changed_date:
            import os as _os
            old_year = _os.path.basename(filepath)[:4]
            new_year = changed_date[:4]
            _update_record_in_file(filepath, old_line, None, lineno=lineno)
            new_path = ptos._resolve_record_path(new_line)
            # Read existing and append atomically
            existing = ""
            if _os.path.exists(new_path):
                with open(new_path, "r", encoding="utf-8") as f:
                    existing = f.read()
            content = existing.rstrip() + "\n" + new_line + "\n"
            write_file(new_path, content)
        else:
            _update_record_in_file(filepath, old_line, new_line, lineno=lineno)
    except ValueError as e:
        raise PTOSError(str(e))
    except Exception as e:
        raise PTOSError(str(e))

    # Both types, not just the old one: changing type=invoice to type=expense
    # on edit leaves the *new* type's history aggregate stale too, and the Add
    # form for that type would keep offering pre-edit values.
    _invalidate_history_cache(rtypes=_touched_types(old_line, new_line))
    _emit_changed("records")
    return {"old_line": old_line, "new_line": new_line,
            "changed_date": changed_date}


def delete_record(filepath, old_line, lineno=None):
    """Delete one record line from its log file.
    lineno: 0-based file line index for precise targeting (handles duplicates).
    Returns {"deleted_line"} or raises PTOSError.
    """
    try:
        _update_record_in_file(filepath, old_line, None, lineno=lineno)
    except ValueError as e:
        raise PTOSError(str(e))
    except Exception as e:
        raise PTOSError(str(e))
    _invalidate_history_cache(rtype=_line_type(old_line))
    _emit_changed("records")
    return {"deleted_line": old_line}



def bulk_delete(records):
    """Delete multiple records.
    records: list of {filepath, line, lineno} dicts.
    Returns {deleted, errors} counts.
    """
    deleted = 0
    errors  = []
    touched = set()
    # Group by filepath so we only backup each file once
    from collections import defaultdict
    by_file = defaultdict(list)
    for r in records:
        by_file[r["filepath"]].append(r)

    for filepath, recs in by_file.items():
        if not ptos._path_within(filepath, ptos.RECORDS_DIR):
            errors.append(f"Invalid filepath: {filepath}")
            continue
        # Delete in reverse lineno order so indices stay valid
        sorted_recs = sorted(recs, key=lambda r: r.get("lineno", 0) or 0, reverse=True)
        for r in sorted_recs:
            try:
                _update_record_in_file(filepath, r["line"], None, lineno=r.get("lineno"))
                deleted += 1
                t = _line_type(r["line"])
                if t:
                    touched.add(t)
            except Exception as e:
                errors.append(str(e))
    if deleted:
        _invalidate_history_cache(rtypes=touched or None)
        _emit_changed("records")
    return {"deleted": deleted, "errors": errors}


def bulk_set(records, set_args):
    """Apply --set changes to multiple records.
    records: list of {filepath, line, lineno} dicts.
    set_args: list of "field=value" strings.
    Returns {updated, errors} counts.
    """
    updated = 0
    errors  = []
    touched = set()
    from collections import defaultdict
    by_file = defaultdict(list)
    for r in records:
        by_file[r["filepath"]].append(r)

    for filepath, recs in by_file.items():
        if not ptos._path_within(filepath, ptos.RECORDS_DIR):
            errors.append(f"Invalid filepath: {filepath}")
            continue
        for r in recs:
            try:
                new_line, changed_date = ptos.apply_set(r["line"], set_args, None)
                if new_line != r["line"]:
                    _update_record_in_file(filepath, r["line"], new_line,
                                           lineno=r.get("lineno"))
                    updated += 1
                    # A bulk set can change the type itself, so both the old
                    # and the new type's suggestions are now stale.
                    for t in (_line_type(r["line"]), _line_type(new_line)):
                        if t:
                            touched.add(t)
            except Exception as e:
                errors.append(str(e))
    if updated:
        _invalidate_history_cache(rtypes=touched or None)
        _emit_changed("records")
    return {"updated": updated, "errors": errors}


def increment_preset_use(name):
    """Increment use_count for a named preset using tomllib/tomli_w.
    Adds the field if not present. Silent no-op on any error."""
    try:
        import tomli_w
        path = ptos.PRESETS_PATH
        if not os.path.exists(path):
            return
        with ptos.file_lock(path):
            with open(path, "rb") as f:
                try:
                    import tomllib
                except ImportError:
                    import tomli as tomllib
                data = tomllib.load(f)
            presets = data.get("presets", {})
            if name not in presets:
                return
            presets[name]["use_count"] = presets[name].get("use_count", 0) + 1
            data["presets"] = presets
            with ptos.AtomicWrite(path, "presets") as w:
                tomli_w.dump(data, w.stream)
    except Exception:
        pass


def get_frequent_presets(n=6):
    """Return top N single presets sorted by use_count descending.
    Remaining presets sorted alphabetically for fast scanning.
    Multi-record and alias presets excluded.
    Returns (frequent, remaining) tuple for home page display."""
    presets = ptos.get_presets()
    singles = {
        k: v for k, v in presets.items()
        if isinstance(v, dict)
        and not v.get("records")
        and not v.get("alias")
    }
    ranked = sorted(
        singles.keys(),
        key=lambda k: (-singles[k].get("use_count", 0), k)
    )
    return ranked[:n], sorted(ranked[n:])


def strip_and_validate_record(schema, record, label):
    """Strip non-schema metadata keys (use_count, return_to, instant, alias,
    note) from a preset record dict, then validate it. Returns (record, note,
    err) where note is the preset's stored note (or None)."""
    known = {"type", "tag"}
    known.update(schema.get("fields", {}).keys())
    known.update(schema.get("global_fields", {}).keys())
    rtype = record.get("type")
    if rtype:
        ts = schema.get("type", {}).get(rtype, {})
        known.update(ts.get("required", []))
        known.update(ts.get("fields", {}).keys())
    note = record.get("note") or None
    record = {k: v for k, v in record.items() if k in known}
    problems = validate_record(schema, record)
    if problems:
        return None, None, f"preset '{label}': {problems[0]}"
    return record, note, None


def resolve_multi_preset(name):
    """Resolve a multi-record preset into its record/note lists."""
    presets = ptos.get_presets()
    pd = presets.get(name, {})
    if isinstance(pd, dict) and "alias" in pd:
        pd = presets.get(pd["alias"], {})
    if not isinstance(pd, dict) or "records" not in pd:
        return None, None, f"'{name}' is not a multi-record preset"
    try:
        schema = get_schema()
    except Exception as e:
        return None, None, str(e)
    resolved = []
    notes = []
    for item in pd["records"]:
        if not isinstance(item, str):
            return None, None, "records list must contain preset names"
        if item not in presets:
            return None, None, f"references unknown preset '{item}'"
        ref = presets[item]
        if isinstance(ref, dict) and "alias" in ref:
            ref = presets.get(ref["alias"], {})
        if isinstance(ref, dict) and "records" in ref:
            return None, None, "nested multi-record presets not supported"
        record, note, err = strip_and_validate_record(schema, dict(ref), item)
        if err:
            return None, None, err
        resolved.append(record)
        notes.append(note)
    return resolved, notes, None


def resolve_preset_records(name):
    """Resolve a preset into the list of records to append. Supports both
    multi-record presets (`records = [...]`) and single presets flagged
    `instant = true`. Returns (records, notes, err) with one note per record."""
    presets = ptos.get_presets()
    pd = presets.get(name, {})
    if isinstance(pd, dict) and "alias" in pd:
        pd = presets.get(pd["alias"], {})
    if not isinstance(pd, dict):
        return None, None, f"'{name}' is not a multi-record or instant preset"
    if "records" in pd:
        return resolve_multi_preset(name)
    if pd.get("instant"):
        try:
            schema = get_schema()
        except Exception as e:
            return None, None, str(e)
        record, note, err = strip_and_validate_record(schema, dict(pd), name)
        if err:
            return None, None, err
        return [record], [note], None
    return None, None, f"'{name}' is not a multi-record or instant preset"


def get_multi_presets():
    """Multi-record preset name â†’ comma-joined ref list (home chips)."""
    result = {}
    for name, p in ptos.get_presets().items():
        if not isinstance(p, dict) or "records" not in p:
            continue
        records, notes, err = resolve_multi_preset(name)
        if records is not None:
            refs = p["records"]
            result[name] = ", ".join(refs) if isinstance(refs, list) else ""
    return result


def get_instant_presets():
    """Names of single presets flagged `instant = true` (excludes aliases
    and multi-record presets). These render as one-click save buttons."""
    result = set()
    for name, p in ptos.get_presets().items():
        if not isinstance(p, dict) or "records" in p or "alias" in p:
            continue
        if p.get("instant"):
            result.add(name)
    return result


def restore_config(zip_path):
    """Restore config from a backup zip file.
    Validates contents, backs up current config first, then restores atomically.
    """
    import zipfile
    import uuid
    import shutil

    if not os.path.exists(zip_path):
        raise PTOSError(f"Backup file not found: {zip_path}")

    # Validate zip contents and check for path traversal
    try:
        base_dir = os.path.abspath(ptos.BASE_DIR)
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            for name in names:
                # Check that only config folder files are present
                if not name.startswith("config/") or not name.endswith(".toml"):
                    raise PTOSError(f"Invalid config backup: '{name}' is not a valid config file")
                # Prevent zip slip (path traversal)
                resolved_path = os.path.abspath(os.path.join(base_dir, name))
                if not resolved_path.startswith(base_dir + os.sep):
                    raise PTOSError(f"Invalid path in backup: {name}")
    except zipfile.BadZipFile:
        raise PTOSError("Invalid zip file")

    # Backup current config first - abort if this fails
    try:
        current_backup = ptos.backup_config()
    except Exception as e:
        raise PTOSError(f"Failed to create backup before restore: {e}")

    # Restore config atomically using temp directory
    temp_dir = os.path.join(ptos.BACKUP_DIR, f".config-restore-{uuid.uuid4().hex[:8]}")
    config_path = os.path.join(ptos.BASE_DIR, "config")

    try:
        # Extract to temp directory
        os.makedirs(temp_dir)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(temp_dir)

        # Verify extraction
        temp_config = os.path.join(temp_dir, "config")
        if not os.path.isdir(temp_config):
            raise PTOSError("Invalid backup: config folder not found after extraction")

        # Atomic swap with rollback: backup to config.bak, copy new, cleanup on success
        config_bak = config_path + ".bak"

        # Backup existing config to config.bak
        if os.path.exists(config_path):
            if os.path.exists(config_bak):
                shutil.rmtree(config_bak)
            ptos.rename_with_retry(config_path, config_bak)

        # Copy new config â€” each file under its sidecar lock, atomically,
        # so a settings/schema save racing this restore serializes.
        try:
            os.makedirs(config_path, exist_ok=True)
            for f in os.listdir(temp_config):
                src_f = os.path.join(temp_config, f)
                if not os.path.isfile(src_f):
                    continue
                with open(src_f, "rb") as fh:
                    data = fh.read()
                with ptos.AtomicWrite(os.path.join(config_path, f)) as w:
                    w.stream.write(data)
        except Exception:
            # Rollback: restore config.bak
            if os.path.exists(config_bak):
                if os.path.exists(config_path):
                    shutil.rmtree(config_path)
                ptos.rename_with_retry(config_bak, config_path)
            raise

        # Success: delete config.bak
        if os.path.exists(config_bak):
            shutil.rmtree(config_bak)

        # Cleanup temp
        shutil.rmtree(temp_dir)

    except Exception as e:
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        raise PTOSError(f"Failed to restore config: {e}")

    # Invalidate caches
    invalidate_all()
    _emit_changed("config")

    return {"ok": True, "message": "Config restored successfully"}


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Board / Kanban
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def get_boards():
    """Get all board configurations from queries.toml.
    Returns dict of {board_name: {columns: [...]}}."""
    try:
        queries = ptos.get_queries()
    except Exception as e:
        raise PTOSError(str(e))
    boards = {}
    for k, v in queries.items():
        if k.startswith("board.") and isinstance(v, dict):
            name = k[6:]
            cols = v.get("columns", [])
            if isinstance(cols, list) and cols:
                boards[name] = {"columns": cols}
    return boards


def get_habit_names():
    """List configured [habit.*] entries, for the /habits index page."""
    try:
        queries = ptos.get_queries()
    except Exception as e:
        raise PTOSError(str(e))
    return sorted(k.split(".", 1)[1] for k in queries if k.startswith("habit."))


def get_habit_data(habit_name, time=None, from_date=None, to_date=None):
    """Return streak + presence grid/months for a configured habit.

    Grid columns are real calendar weeks starting Monday; today is the last
    cell of the current (possibly partial) week. Window resolution:
      - from_date/to_date â†’ explicit inclusive range
      - time â†’ any resolve_time keyword (incl. "weeks" for the per-habit window)
        or YYYY / YYYY-MM / YYYY-MM-DD literal
      - neither â†’ the app-wide default window (`tm`, this month)
    The streak is computed independently over the habit's configured `weeks`
    (default 12) ending today, so the badge never truncates to the display
    window. Future days past today are never rendered. Cached per habit +
    window under habit:{habit_name}:...; dropped by _invalidate_history_cache()
    after a record write and by ptos.check_external_changes() when a record
    file changed outside PTOS."""
    time = time or None
    # The day is part of the key so a "current window" (tm, or the rolling
    # `weeks` span) re-resolves after midnight instead of serving the previous
    # day's grid until some unrelated write clears the cache.
    cache_key = (f"habit:{habit_name}:{ptos.today()}:{time or 'tm'}:"
                 f"{from_date or ''}:{to_date or ''}")
    cached = ptos._CACHE.get(cache_key)
    if cached is not None:
        return cached

    try:
        queries = ptos.get_queries()
    except Exception as e:
        raise PTOSError(str(e))
    cfg = queries.get(f"habit.{habit_name}")
    if not cfg or not isinstance(cfg, dict):
        raise PTOSError(f"Habit '{habit_name}' not found in queries.toml")

    filters = cfg.get("filters", [])
    if not filters:
        raise PTOSError(f"Habit '{habit_name}' has no filters defined")
    weeks = int(cfg.get("weeks", 12))

    today = ptos.today()

    if from_date:
        start = ptos.parse_from_to(from_date)
        end = ptos.parse_from_to(to_date, as_end=True) if to_date else dt.date.max
    elif time == "weeks":
        monday = today - dt.timedelta(days=today.weekday())
        start = monday - dt.timedelta(days=(weeks - 1) * 7)
        end = today
    elif time:
        start, end = _resolve_time(time)
    else:
        start, end = _resolve_time("tm")

    end = min(end, today)
    grid_start = start - dt.timedelta(days=start.weekday())
    if grid_start < dt.date.min:
        grid_start = dt.date.min
    max_days = 260 * 7  # cap giant windows (e.g. "all time") at ~5 years of columns
    while (end - grid_start).days + 1 > max_days:
        grid_start += dt.timedelta(days=7)

    # Streak span: the habit's configured weeks, decoupled from the display
    # window so the badge isn't truncated by a narrow view (e.g. this month).
    streak_monday = today - dt.timedelta(days=today.weekday())
    streak_start = streak_monday - dt.timedelta(days=(weeks - 1) * 7)
    scan_start = min(grid_start, streak_start)
    if scan_start < dt.date.min:
        scan_start = dt.date.min

    matches = ptos.find_records_with_location(filters, start=scan_start, end=end,)

    present_all = set()
    for _, _, line in matches:
        try:
            d, _, _ = ptos.parse_line(line)
            present_all.add(d)
        except Exception:
            continue

    days_present = {d for d in present_all if grid_start <= d <= end}

    streak = 0
    cursor = today
    if today not in present_all:
        cursor = today - dt.timedelta(days=1)
    while cursor in present_all:
        streak += 1
        cursor -= dt.timedelta(days=1)

    grid = []
    month_labels = []
    cur_month = None
    for i in range((end - grid_start).days + 1):
        d = grid_start + dt.timedelta(days=i)
        key = (d.year, d.month)
        if key != cur_month:
            cur_month = key
            month_labels.append({
                "label": dt.date(d.year, d.month, 1).strftime("%b"),
                "column": i // 7,
            })
        grid.append({
            "date": str(d),
            "present": d in days_present,
            "is_today": d == today,
        })

    months = []
    cur_month = None
    if start <= end:
        for i in range((end - start).days + 1):
            d = start + dt.timedelta(days=i)
            key = (d.year, d.month)
            if key != cur_month:
                cur_month = key
                # The first block's leading cells are the real Monday-floored
                # days before the window, so days logged there still show (a
                # calendar month view); later blocks keep blank leading cells.
                if not months:
                    lead = d - dt.timedelta(days=d.weekday())
                    leading = [{"date": str(lead + dt.timedelta(days=j)),
                                "present": (lead + dt.timedelta(days=j)) in days_present,
                                "is_today": (lead + dt.timedelta(days=j)) == today}
                               for j in range(d.weekday())]
                else:
                    leading = [{"date": None, "present": False, "is_today": False}] \
                        * d.weekday()
                month = {"name": d.strftime("%B %Y"), "days": leading}
                months.append(month)
            months[-1]["days"].append({
                "date": str(d),
                "present": d in days_present,
                "is_today": d == today,
            })

    for month in months:
        pad = (-len(month["days"])) % 7
        if pad:
            month["days"].extend(
                {"date": None, "present": False, "is_today": False} for _ in range(pad)
            )

    range_label = f"{_fmt_range(start)} \u2013 {_fmt_range(end)}, {end.year}"

    result = {
        "habit_name": habit_name,
        "streak": streak,
        "weeks": weeks,
        "grid": grid,
        "months": months,
        "month_labels": month_labels,
        "range_label": range_label,
        "total_days": len(grid),
        "days_done": len(days_present),
        "toggleable": cfg.get("toggleable", True),
    }
    ptos._CACHE[cache_key] = result
    return result


def toggle_habit_day(habit_name, date_str):
    """Toggle a habit record for a given date.

    If no record exists for that date+habit, append one.
    If a record exists, delete it.
    Returns {action, date, present, streak, days_done} or raises PTOSError.
    """
    today = dt.date.today()
    try:
        target = dt.date.fromisoformat(date_str)
    except (ValueError, TypeError):
        raise PTOSError(f"Invalid date: {date_str}")
    if target > today:
        raise PTOSError("Cannot toggle a future date")

    try:
        queries = ptos.get_queries()
    except Exception as e:
        raise PTOSError(str(e))
    cfg = queries.get(f"habit.{habit_name}")
    if not cfg or not isinstance(cfg, dict):
        raise PTOSError(f"Habit '{habit_name}' not found in queries.toml")
    filters = cfg.get("filters", [])
    if not filters:
        raise PTOSError(f"Habit '{habit_name}' has no filters defined")

    toggleable = cfg.get("toggleable", True)
    if not toggleable:
        raise PTOSError(f"Habit '{habit_name}' is not toggleable")

    matches = ptos.find_records_with_location(
        filters, start=target, end=target
    )

    if matches:
        filepath, lineno, line = matches[0]
        delete_record(filepath, line, lineno=lineno)
        action = "removed"
        present = False
    else:
        record = {}
        for f in filters:
            if "=" in f and not f.startswith(("!", "~")):
                k, _, v = f.partition("=")
                record[k] = v
        line = ptos.build_record_line(date_str, record)
        append_record(line)
        action = "added"
        present = True

    weeks = int(cfg.get("weeks", 12))
    streak_start = today - dt.timedelta(days=today.weekday() + (weeks - 1) * 7)
    all_matches = ptos.find_records_with_location(
        filters, start=streak_start, end=today
    )
    present_all = set()
    for _, _, ln in all_matches:
        try:
            d, _, _ = ptos.parse_line(ln)
            present_all.add(d)
        except Exception:
            continue
    streak = 0
    cursor = today
    if today not in present_all:
        cursor = today - dt.timedelta(days=1)
    while cursor in present_all:
        streak += 1
        cursor -= dt.timedelta(days=1)

    days_done = len({d for d in present_all
                     if streak_start <= d <= today})

    return {
        "action": action,
        "date": date_str,
        "present": present,
        "streak": streak,
        "days_done": days_done,
    }


def _fmt_range(d):
    return f"{d.strftime('%b')} {d.day}"


def get_calendar_names():
    """List configured [calendar.*] entries, for the /calendar index page."""
    try:
        queries = ptos.get_queries()
    except Exception as e:
        raise PTOSError(str(e))
    return sorted(k.split(".", 1)[1] for k in queries if k.startswith("calendar."))


def get_calendar_data(name, year=None, month=None):
    """Return a month grid of records for a calendar view.

    name == "__all__" renders the implicit global view (every record, no
    config entry needed); any other name must match a [calendar.*] table.
    year/month default to the initial month from the calendar's time_window
    (falling back to the current month); pass explicit values to navigate
    to a different month. An optional ``display_fields`` list on the calendar
    config picks which record field values label each entry (in that order);
    without it the first two non-reserved values are used. Cached per
    (name, year, month, config fingerprint) under key
    calendar:{name}:{year}:{month}:{fp}; the fingerprint folds in filters and
    display_fields so a config change takes effect without waiting on an
    invalidation. Dropped by _invalidate_history_cache() after a record write
    and by ptos.check_external_changes() when a record file changed outside
    PTOS."""
    y = year
    m = month
    display_fields = None

    if name == "__all__":
        filters = []
        time_window = "this-month"
    else:
        try:
            queries = ptos.get_queries()
        except Exception as e:
            raise PTOSError(str(e))
        cfg = queries.get(f"calendar.{name}")
        if not cfg or not isinstance(cfg, dict):
            raise PTOSError(f"Calendar '{name}' not found in queries.toml")
        filters = cfg.get("filters", [])
        if not filters:
            raise PTOSError(f"Calendar '{name}' has no filters defined")
        time_window = cfg.get("time_window", "this-month")
        df = cfg.get("display_fields")
        if isinstance(df, list):
            display_fields = [str(f).strip() for f in df if str(f).strip()]

    if y is None or m is None:
        try:
            initial = _resolve_time(time_window)[0]
        except Exception:
            initial = ptos.today()
        y = y or initial.year
        m = m or initial.month

    # Key on the resolved month: a "current month" request (year/month None)
    # must carry the concrete year and month, or it would keep serving the
    # previous month after a rollover until some write cleared the cache.
    import hashlib
    _fp = hashlib.sha1(
        repr((filters, display_fields)).encode("utf-8")).hexdigest()[:8]
    cache_key = f"calendar:{name}:{y}:{m}:{_fp}"
    cached = ptos._CACHE.get(cache_key)
    if cached is not None:
        return cached

    import calendar as _cal
    first_weekday, days_in_month = _cal.monthrange(y, m)
    start = dt.date(y, m, 1)
    end = dt.date(y, m, days_in_month)

    matches = ptos.find_records_with_location(filters, start=start, end=end,)

    by_day = {}
    _cal_skip = ("type", "tag", "id", "links", "note")
    for fp, idx, line in matches:
        try:
            d, kv, note = ptos.parse_line(line)
        except Exception:
            continue
        t = kv.get("type", "")
        t = ", ".join(t) if isinstance(t, list) else str(t)
        fields = []
        if display_fields:
            for fname in display_fields:
                if fname == "note":
                    val = note or ""
                else:
                    v = kv.get(fname)
                    if v is None:
                        continue
                    val = ", ".join(v) if isinstance(v, list) else str(v)
                if val == "":
                    continue
                fields.append(val)
        else:
            for k, v in kv.items():
                if k in _cal_skip:
                    continue
                val = ", ".join(v) if isinstance(v, list) else str(v)
                if val == "":
                    continue
                fields.append(val)
                if len(fields) == 2:
                    break
        by_day.setdefault(d.day, []).append({
            "line": line,
            "type": t,
            "fields": fields,
            "note": note or "",
        })

    weeks = []
    week = [None] * first_weekday
    for day in range(1, days_in_month + 1):
        week.append({"day": day, "records": by_day.get(day, []),
                     "count": len(by_day.get(day, []))})
        if len(week) == 7:
            weeks.append(week)
            week = []
    if week:
        week += [None] * (7 - len(week))
        weeks.append(week)

    prev_m, prev_y = (12, y - 1) if m == 1 else (m - 1, y)
    next_m, next_y = (1, y + 1) if m == 12 else (m + 1, y)

    result = {
        "calendar_name": name,
        "filters": filters,
        "year": y, "month": m,
        "weeks": weeks,
        "total_records": len(matches),
        "prev": {"year": prev_y, "month": prev_m},
        "next": {"year": next_y, "month": next_m},
    }
    ptos._CACHE[cache_key] = result
    return result


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Projects
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def _iter_bracket_refs(search_dir, label):
    """Yield (path, snippet) for files under search_dir containing [[label]]."""
    needle = f"[[{label}]]"
    if not os.path.isdir(search_dir):
        return
    for root, _, files in os.walk(search_dir):
        for fname in files:
            if not fname.endswith(".md"):
                continue
            fpath = os.path.join(root, fname)
            try:
                with open(fpath, encoding="utf-8") as f:
                    for i, line in enumerate(f, 1):
                        if needle in line:
                            snippet = line.strip()[:80]
                            yield (os.path.relpath(fpath, search_dir), snippet)
                            break
            except Exception:
                continue


def _folder_mtime(folder):
    """Return the most recent mtime of any file under folder, or None."""
    if not os.path.isdir(folder):
        return None
    latest = None
    for root, _, files in os.walk(folder):
        for fname in files:
            try:
                mtime = os.path.getmtime(os.path.join(root, fname))
                if latest is None or mtime > latest:
                    latest = mtime
            except Exception:
                continue
    return latest


def _iter_tag_filter_records(tag_filters):
    """Yield (filepath, lineno, date, kv, note) for records matching tag_filters."""
    start = dt.date.min
    end = dt.date.max
    matches = ptos.find_records_with_location(tag_filters, start=start, end=end,)
    for filepath, lineno, raw_line in matches:
        try:
            d, kv, note = ptos.parse_line(raw_line)
            yield (filepath, lineno, d, kv, note)
        except (ValueError, IndexError):
            continue


def get_projects_overview():
    """Compute drift signals for all configured ["project.*"] entries.

    Returns a list of dicts sorted by staleness (coolest first):
      {name, label, stale_days, heat, open_todos, done_todos, overdue_todos,
       todo_added, todo_done, todo_delta, record_count, notes, journals,
       board_stalls, has_board, link_target, drift}
    heat: 'hot' (>30d stale), 'warm' (7-30d), 'cool' (<7d)
    drift: 'ok', 'stale', 'stalled'
    """
    try:
        projects = ptos.get_projects()
    except Exception:
        projects = {}
    if not projects:
        return []

    today = dt.date.today()
    now_ts = time.time()

    # Load todos (open + done) once
    todos_all = []
    done_all = []
    try:
        todos_all, _ = ptos_todo.load_todos(ptos.TODO_PATH)
    except Exception:
        pass
    try:
        done_all, _ = ptos_todo.load_todos(ptos.DONE_PATH)
    except Exception:
        pass

    # Month window for stall calculation
    month_start = today.replace(day=1)

    results = []
    for name, cfg in projects.items():
        label = cfg.get("label", name)
        todo_project = cfg.get("todo_project", "")
        tag_filters = cfg.get("tag_filters", [])
        board_name = cfg.get("board", "")
        notes_path = cfg.get("notes_path", "")

        # â”€â”€ Staleness (last touched) â”€â”€
        last_date = None
        last_source = None

        # Records matching tag_filters
        if tag_filters:
            for filepath, lineno, d, kv, _note in _iter_tag_filter_records(tag_filters):
                if last_date is None or d > last_date:
                    last_date = d
                    last_source = "record"

        # Todos matching todo_project
        if todo_project:
            proj_token = f"+{todo_project}"
            for t in todos_all + done_all:
                if proj_token in t.projects:
                    tdate = t.completed_date if t.done else t.created_date
                    if tdate and (last_date is None or tdate > last_date):
                        last_date = tdate
                        last_source = "todo"

        # Notes folder mtime
        if notes_path:
            full_notes = os.path.join(ptos.NOTES_DIR, notes_path)
            mt = _folder_mtime(full_notes)
            if mt is not None:
                note_date = dt.date.fromtimestamp(mt)
                if last_date is None or note_date > last_date:
                    last_date = note_date
                    last_source = "notes"

        # Journal references (scan all journal)
        journal_refs = []
        if label:
            for rel, snippet in _iter_bracket_refs(ptos.JOURNAL_DIR, label):
                journal_refs.append({"path": rel, "snippet": snippet})
                # Try to extract date from journal path (YYYY/MM/YYYY-MM-DD.md)
                try:
                    jdate = dt.date.fromisoformat(rel.replace("\\", "/").split("/")[-1].replace(".md", ""))
                    if last_date is None or jdate > last_date:
                        last_date = jdate
                        last_source = "journal"
                except (ValueError, IndexError):
                    pass

        # Note references
        note_refs = []
        if label:
            for rel, snippet in _iter_bracket_refs(ptos.NOTES_DIR, label):
                note_refs.append({"path": rel, "snippet": snippet})

        stale_days = (today - last_date).days if last_date else 999
        heat = "hot" if stale_days > 30 else "warm" if stale_days > 7 else "cool"

        # â”€â”€ Todo stall (this month) â”€â”€
        open_count = 0
        done_count = 0
        overdue_count = 0
        added_count = 0
        done_month_count = 0
        open_items = []
        done_items = []

        if todo_project:
            proj_token = f"+{todo_project}"
            for t in todos_all:
                if proj_token in t.projects:
                    open_count += 1
                    open_items.append(t)
                    if t.due and t.due < today:
                        overdue_count += 1
                    if t.created_date and t.created_date >= month_start:
                        added_count += 1
            for t in done_all:
                if proj_token in t.projects:
                    done_count += 1
                    done_items.append(t)
                    if t.completed_date and t.completed_date >= month_start:
                        done_month_count += 1

        todo_delta = added_count - done_month_count

        # â”€â”€ Board stall â”€â”€
        board_stalls = []
        has_board = bool(board_name)
        if board_name:
            try:
                board_data = get_board_data(board_name)
                lane_keys = board_data.get("columns", [])
                records_by_lane = board_data.get("data", {})
                lanes_info = board_data.get("lanes", {})
                stamp_field = board_data.get("stamp_field")
                for lane in lane_keys:
                    oldest = None
                    oldest_days = 0
                    for rec in records_by_lane.get(lane, []):
                        try:
                            if stamp_field and rec.get(stamp_field):
                                rd = ptos.parse_date(rec[stamp_field])
                            else:
                                rd = ptos.parse_line(rec.get("_line", ""))[0]
                            age = (today - rd).days
                            if oldest is None or age > oldest_days:
                                oldest = rd
                                oldest_days = age
                        except Exception:
                            continue
                    if oldest and oldest_days > 3:
                        board_stalls.append({
                            "column": lane,
                            "label": (lanes_info.get(lane, {}) or {}).get("label") or lane,
                            "oldest_days": oldest_days,
                        })
            except Exception:
                pass

        # â”€â”€ Record count + items â”€â”€
        record_count = 0
        record_items = []
        if tag_filters:
            for filepath, lineno, d, kv, rec_note in _iter_tag_filter_records(tag_filters):
                record_count += 1
                row = {"date": ptos.fmt_date(d) if hasattr(ptos, 'fmt_date') else str(d)}
                for k, v in kv.items():
                    row[k] = str(v)
                if rec_note:
                    row["note"] = rec_note
                row["_filepath"] = filepath
                row["_lineno"] = lineno
                record_items.append(row)

        # â”€â”€ Link target â”€â”€
        if has_board:
            link_target = f"/board?board={board_name}"
        elif todo_project:
            link_target = f"/todo?project={todo_project}"
        elif notes_path:
            link_target = f"/notes/edit/{notes_path}/index.md"
        elif note_refs:
            link_target = f"/notes/edit/{note_refs[0]['path']}"
        else:
            link_target = None

        # â”€â”€ Drift status â”€â”€
        if stale_days > 60 and open_count > 0:
            drift = "stalled"
        elif overdue_count > 0 or stale_days > 30:
            drift = "stale"
        else:
            drift = "ok"

        results.append({
            "name": name,
            "label": label,
            "stale_days": stale_days,
            "heat": heat,
            "open_todos": open_count,
            "done_todos": done_count,
            "overdue_todos": overdue_count,
            "todo_added": added_count,
            "todo_done": done_month_count,
            "todo_delta": todo_delta,
            "open_items": open_items,
            "done_items": done_items,
            "record_count": record_count,
            "record_items": record_items,
            "notes": note_refs,
            "journals": journal_refs,
            "board_stalls": board_stalls,
            "has_board": has_board,
            "board_name": board_name,
            "link_target": link_target,
            "drift": drift,
        })

    results.sort(key=lambda p: -p["stale_days"])
    return results


def _name_to_key(label):
    """Convert a project label to a config key: 'Find a Job' â†’ 'find_a_job'."""
    s = label.lower().strip()
    s = re.sub(r'[^a-z0-9]+', '_', s)
    s = s.strip('_')
    return s


def _iso_date(value, default=None):
    """Resolve a date arg (today/yesterday/YYYY-MM-DD) to an ISO date string.
    Raise PTOSError instead of SystemExit so web and CLI both handle it."""
    try:
        iso = ptos.resolve_date(value) if value else (
            default if default else ptos.today().isoformat())
    except SystemExit:
        raise PTOSError(f"Invalid date '{value}'")
    return iso


def capture(text, date=None, tag=None, links=None, area=None):
    """Write a quick capture as a type=capture record.

    The captured text is stored in the trailing note. Raises PTOSError
    if the capture type is missing from the schema or the text is empty.
    Returns {ok, line, filepath, lineno}."""
    schema = ptos.get_schema()
    allowed = schema.get("types", {}).get("allowed", [])
    if "capture" not in allowed:
        raise PTOSError("Type 'capture' is not in your schema â€” add it with: ptos --add-type capture")
    text = (text or "").strip()
    if not text:
        raise PTOSError("Capture text is empty.")
    record = {"type": "capture"}
    if tag:
        record["tag"] = tag if isinstance(tag, list) else [str(tag)]
    if links:
        record["links"] = links
    if area:
        record["area"] = area
    problems = ptos.validate_record(schema, record)
    if problems:
        raise PTOSError("Validation failed: " + "; ".join(problems))
    date_str = _iso_date(date)
    line = ptos.build_record_line(date_str, record, note=text)
    filepath, lineno = ptos.append_record(line, return_position=True)
    _invalidate_history_cache(rtype="capture")
    _emit_changed("records")
    return {"ok": True, "line": line, "filepath": filepath, "lineno": lineno}


def paste_to_record(raw, date_override=None, dry_run=False):
    """Paste pipeline: classify input, handle Kind A (validate+append) or
    Kind B (capture+ suggestions).

    Returns dict with:
      kind: "line" or "capture"
      For kind "line": ok, line, filepath, lineno (or ok=False, problems)
      For kind "capture": ok, filepath, lineno, line, suggested_type,
                          scraped_fields, review_url"""
    kind, detail = ptos.classify_paste(raw)
    if kind == "line":
        result = ptos.validate_and_append_line(
            date_override=date_override, dry_run=dry_run, _parsed=detail)
        result["kind"] = "line"
        if result.get("ok") and not dry_run:
            _emit_changed("records")
        return result
    text = detail
    if dry_run:
        suggestions = suggest_convert_type(text)
        scraped = {}
        if suggestions:
            scraped = scrape_convert_fields(text, suggestions[0]["type"])
        return {"kind": "freeform", "ok": True, "dry_run": True,
                "suggested_type": suggestions[0]["type"] if suggestions else None,
                "scraped_fields": scraped.get("fields", {})}
    cap_result = capture(text, date=date_override)
    suggestions = suggest_convert_type(text)
    scraped = {}
    target_type = ""
    if suggestions:
        target_type = suggestions[0]["type"]
        scraped = scrape_convert_fields(text, target_type)
    review_url = ""
    if target_type:
        from urllib.parse import quote
        review_url = (f"/edit?convert=1&filepath={cap_result['filepath']}"
                      f"&lineno={cap_result['lineno']}"
                      f"&line={quote(cap_result['line'])}"
                      f"&target_type={target_type}")
    return {"kind": "capture", "ok": True,
            "filepath": cap_result["filepath"],
            "lineno": cap_result["lineno"],
            "line": cap_result["line"],
            "suggested_type": target_type or None,
            "scraped_fields": scraped.get("fields", {}),
            "review_url": review_url}


def pomodoro_log(task, minutes, date=None):
    """Log a completed pomodoro session as a type=pomodoro record.

    Silently no-ops (returns {"ok": False, "skipped": ...}) when
    [pomodoro] log_sessions is false or the pomodoro type is missing from
    the schema. Returns {ok, skipped?, line, filepath, lineno}."""
    cfg = ptos.get_config().get("pomodoro", {})
    if not cfg.get("log_sessions", True):
        return {"ok": False, "skipped": "log_sessions is false in config.toml"}
    schema = ptos.get_schema()
    allowed = schema.get("types", {}).get("allowed", [])
    if "pomodoro" not in allowed:
        return {"ok": False, "skipped": "type 'pomodoro' is not in schema.toml"}
    try:
        minutes = int(minutes)
    except (TypeError, ValueError):
        raise PTOSError(f"minutes must be a whole number, got '{minutes}'")
    if minutes < 1:
        raise PTOSError("minutes must be at least 1")
    record = {"type": "pomodoro", "task": str(task or "").strip(), "minutes": minutes}
    if not record["task"]:
        raise PTOSError("task is empty.")
    date_str = _iso_date(date)
    line = ptos.build_record_line(date_str, record)
    filepath, lineno = ptos.append_record(line, return_position=True)
    _invalidate_history_cache(rtype="pomodoro")
    _emit_changed("records")
    return {"ok": True, "line": line, "filepath": filepath, "lineno": lineno}


def _get_board_cfg(board_name):
    """Load a board's config dict from queries.toml, or raise PTOSError."""
    try:
        queries = ptos.get_queries()
    except Exception as e:
        raise PTOSError(str(e))
    cfg = queries.get(f"board.{board_name}")
    if not cfg or not isinstance(cfg, dict):
        raise PTOSError(f"Board '{board_name}' not found in queries.toml")
    return cfg


def _derive_lane_set_value(where, set_field):
    """Derive a status lane's drag target value from its where expression.

    Returns the single distinct plain `set_field=value` assignment in the
    expression, or None when there is none / it is ambiguous (multi-value
    with '|', '~' contains, comparisons, or multiple distinct values).
    """
    if not set_field or not where:
        return None
    vals = re.findall(
        rf"\b{re.escape(set_field)}=(\"[^\"]*\"|'[^']*'|[^\s()]+)", where)
    plain = [v.strip("\"'") for v in vals if "|" not in v and "~" not in v]
    if plain and len(set(plain)) == 1:
        return plain[0]
    return None


def _normalize_board_lanes(columns, set_field=None, schema=None):
    """Normalize a board's columns list into lane dicts.

    Each column item is either:
      - a bare string  â†’ type lane (where = type=X); type boards only
      - a dict {label, where, set?} â†’ filter lane; status boards only

    Returns a list of lanes: {key, label, kind, where, set_value, types}.
    key is the unique lane identifier (label for filter lanes, type name
    for type lanes). set_value resolves the drag target value. types are
    the type names named in the lane's where.
    Raises PTOSError on structural/parse violations."""
    lanes = []
    for i, item in enumerate(columns or []):
        if isinstance(item, str):
            t = item.strip()
            if not t:
                raise PTOSError("Board has an empty type name column")
            if set_field:
                raise PTOSError(
                    f"Status board (set_field configured) cannot have a bare type "
                    f"column '{t}' â€” use {{label, where}} dicts")
            if schema is not None:
                allowed = set((schema.get("types", {}) or {}).get("allowed", []))
                if t not in allowed:
                    raise PTOSError(f"Type '{t}' is not in schema types")
            lanes.append({"key": t, "label": t, "kind": "type",
                          "where": f"type={t}", "set_value": None, "types": [t]})
        elif isinstance(item, dict):
            label = str(item.get("label", "")).strip()
            where = str(item.get("where", "")).strip()
            if not label:
                raise PTOSError("Filter lane must have a non-empty 'label'")
            if not where:
                raise PTOSError(f"Filter lane '{label}' must have a non-empty 'where'")
            if not set_field:
                raise PTOSError(
                    f"Filter lane '{label}' requires board set_field (status board); "
                    "type boards take bare type names only")
            try:
                ptos.apply_where({}, [where])
            except Exception as e:
                raise PTOSError(f"Filter lane '{label}': invalid where '{where}': {e}")
            sv = item.get("set")
            if sv is not None and not isinstance(sv, str):
                raise PTOSError(f"Filter lane '{label}': 'set' must be a string")
            set_value = (str(sv).strip() if sv else "") or _derive_lane_set_value(where, set_field)
            types = [tt for grp in re.findall(r"\btype=([A-Za-z_0-9]+)", where)
                     for tt in grp.split("|") if tt]
            lanes.append({"key": label, "label": label, "kind": "filter",
                          "where": where, "set_value": set_value, "types": types,
                          "raw": item})
        else:
            raise PTOSError(
                f"Board column must be a type name string or a {{label, where}} "
                f"dict, got {type(item).__name__}")
    keys = [l["key"] for l in lanes]
    if len(set(keys)) != len(keys):
        dup = next(k for k in keys if keys.count(k) > 1)
        raise PTOSError(f"Board lanes must have unique labels/keys; duplicate '{dup}'")
    return lanes


def get_board_data(board_name, time=None, from_date=None, to_date=None):
    """Load record data for each column of a board.
    The display window is resolved from explicit time/from_date/to_date params
    (URL-driven override) when given, otherwise falls back to the board's
    config time_window. Returns dict mapping lane key â†’ list of parsed
    record dicts with _filepath, _lineno, _line for edit support."""
    cfg = _get_board_cfg(board_name)

    set_field = cfg.get("set_field")
    if set_field and isinstance(set_field, str):
        set_field = set_field.strip() or None
    stamp_field = cfg.get("stamp_field")
    if stamp_field and isinstance(stamp_field, str):
        stamp_field = stamp_field.strip() or None
    columns = cfg.get("columns", [])
    if not columns:
        raise PTOSError(f"Board '{board_name}' has no columns defined")

    schema = ptos.get_schema()
    allowed = set((schema.get("types", {}) or {}).get("allowed", []))
    for item in columns:
        if isinstance(item, str) and item not in allowed:
            raise PTOSError(f"Type '{item}' in board '{board_name}' is not in schema types")

    lanes = _normalize_board_lanes(columns, set_field, schema)
    lane_keys = [l["key"] for l in lanes]
    lane_info = {l["key"]: {k: l[k] for k in ("label", "kind", "where", "set_value", "types")}
                 for l in lanes}
    types_used = sorted({t for l in lanes for t in l["types"]})

    overlap = ptos.get_column_field_overlap(types_used, schema)
    field_info = {}
    for l in lanes:
        if l["kind"] == "type":
            field_info[l["key"]] = sorted(
                set(ptos.filter_fields_for_type(l["types"][0], schema)))
        else:
            merged = {"date", "type"}
            for t in l["types"]:
                merged |= set(ptos.filter_fields_for_type(t, schema))
            field_info[l["key"]] = sorted(merged)

    # Time window: URL params override the board's config default
    cfg_time_window = cfg.get("time_window", "this-month")
    if from_date:
        start = ptos.parse_from_to(from_date)
        end = ptos.parse_from_to(to_date, as_end=True) if to_date else dt.date.max
        time_window = "range"
    elif time:
        start, end = _resolve_time(time)
        time_window = time
    elif cfg_time_window == "last-3-months":
        today = dt.date.today()
        first = today.replace(day=1)
        end = today + dt.timedelta(days=365)
        start = (first - dt.timedelta(days=1)).replace(day=1)
        start = (start - dt.timedelta(days=1)).replace(day=1)
        time_window = "last-3-months"
    else:
        time_window = cfg_time_window
        start, end = _resolve_time(time_window)

    limit = cfg.get("limit", 0)  # 0 = no limit

    rollup_field = cfg.get("rollup_field")
    rollup_op = cfg.get("rollup_op", "count")

    result = {}
    total_by_type = {}
    truncated_by_type = {}
    rollup_by_type = {}
    full_by_type = {}

    for lane in lanes:
        key = lane["key"]
        filters = [lane["where"]]
        try:
            loc_matches = ptos.find_records_with_location(filters, start=start,
                                                          end=end,)
        except Exception:
            loc_matches = []

        records = []
        for fp, idx, line in loc_matches:
            row = _parse_record(line)
            if not row:
                continue
            row["_filepath"] = fp
            row["_lineno"] = idx
            row["_line"] = line
            records.append(row)

        # Sort by date descending (newest first)
        records.sort(key=lambda r: r.get("date", ""), reverse=True)
        total = len(records)

        # Rollup over the full matched set, before limit truncation
        if rollup_field and rollup_field in field_info[key]:
            vals = []
            for r in records:
                raw = r.get(rollup_field)
                try:
                    vals.append(float(raw))
                except (TypeError, ValueError):
                    continue
            if rollup_op == "sum":
                rollup_by_type[key] = sum(vals)
            elif rollup_op == "avg":
                rollup_by_type[key] = (sum(vals) / len(vals)) if vals else None
            else:
                rollup_by_type[key] = len(vals)
        else:
            rollup_by_type[key] = None

        if limit and total > limit:
            full_by_type[key] = records
            records = records[:limit]
            truncated_by_type[key] = total
        else:
            full_by_type[key] = records
        result[key] = records
        total_by_type[key] = total

    card_title_fields = cfg.get("card_title_fields")
    if isinstance(card_title_fields, str):
        card_title_fields = [f.strip() for f in card_title_fields.split(",") if f.strip()]
    elif not isinstance(card_title_fields, list):
        card_title_fields = []

    match_field = cfg.get("match_field")
    if not match_field or not isinstance(match_field, str):
        match_field = None
    if match_field:
        match_field = match_field.strip() or None

    # Cross-column matching: records sharing a match_field value get the same
    # color, provided that value appears in >=2 distinct columns (so a lone
    # record with no sibling in another column stays uncolored). Generic: the
    # field name comes solely from the board's match_field config.
    if match_field:
        col_for_value = {}
        for key in lane_keys:
            for r in full_by_type[key]:
                v = r.get(match_field)
                if v is None or str(v).strip() == "":
                    continue
                col_for_value.setdefault(str(v), set()).add(key)

        # Assign colors by sorted order over the visible matched set so that,
        # for <=16 distinct codes, every code gets its own distinct color (no
        # overlap). Colors are deterministic for the same code set; past 16
        # codes fewer colors than codes forces reuse (fundamental limit).
        _MATCH_COLORS = ("accent", "purple", "teal", "rose",
                         "slate", "warn", "success", "error",
                         "indigo", "cyan", "lime", "amber",
                         "pink", "brown", "navy", "olive")
        matched = sorted(v for v, cols in col_for_value.items() if len(cols) >= 2)
        color_of = {v: _MATCH_COLORS[i % len(_MATCH_COLORS)]
                    for i, v in enumerate(matched)}
        for key in lane_keys:
            for r in result[key]:
                v = r.get(match_field)
                if v is None or str(v).strip() == "":
                    continue
                s = str(v)
                if s not in color_of:
                    continue
                r["_link_color"] = color_of[s]
                r["_link_group"] = s

        # Grid: rows keyed by matched value, unmatched grouped per column.
        grid_rows = []
        for val in matched:
            cells = {}
            for key in lane_keys:
                cells[key] = [r for r in result[key]
                              if r.get(match_field) == val]
            grid_rows.append({"value": val, "color": color_of[val],
                              "cells": cells})
        unmatched = {}
        matched_set = set(matched)
        for key in lane_keys:
            unmatched[key] = [r for r in result[key]
                              if not r.get(match_field)
                              or str(r.get(match_field)).strip() == ""
                              or r.get(match_field) not in matched_set]
        has_matching = len(matched) > 0
    else:
        grid_rows = []
        unmatched = {}
        has_matching = False

    return {
        "columns": lane_keys,
        "lanes": lane_info,
        "set_field": set_field,
        "stamp_field": stamp_field,
        "data": result,
        "counts": total_by_type,
        "truncated": truncated_by_type,
        "time_window": time_window,
        "overlap": overlap,
        "field_info": field_info,
        "board_name": board_name,
        "card_title_fields": card_title_fields,
        "rollups": rollup_by_type,
        "rollup_op": rollup_op,
        "match_field": match_field,
        "grid_rows": grid_rows,
        "unmatched": unmatched,
        "has_matching": has_matching,
    }


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Entity view
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def get_entity_data(field, value, type_filter=None, time="all"):
    """Fetch all records for a single field=value entity.

    Returns dict with entity info, records, summary stats, and type breakdown.
    Used by /entity (web) and --entity (CLI).
    """
    filters = [f"{field}={ptos.quote_filter_value(value)}"]

    # Always fetch ALL records first to get the full column union
    result_all = get_records(filters, time, sort="date")

    # Compute stable columns from ALL records (never changes with type filter)
    all_columns = result_all["columns"]

    if type_filter:
        result = get_records(filters + [f"type={type_filter}"], time, sort="date")
    else:
        result = result_all

    records = result["records"]
    types_present = {}
    total_amount = 0
    name = None

    for r in records:
        t = r.get("type", "?")
        types_present[t] = types_present.get(t, 0) + 1
        amt = r.get("amount")
        if amt:
            try:
                total_amount += int(float(str(amt).replace(",", "")))
            except (ValueError, TypeError):
                pass
        if r.get("name") and not name:
            name = r["name"]

    # Detect entity label: use name if present, else just the value
    label = name if name else value

    # Detect total amounts by type
    amount_by_type = {}
    for r in records:
        t = r.get("type", "?")
        amt = r.get("amount")
        if amt:
            try:
                amount_by_type[t] = amount_by_type.get(t, 0) + int(float(str(amt).replace(",", "")))
            except (ValueError, TypeError):
                pass

    # Detect any numeric fields across all records for summary
    numeric_fields = {}
    for r in records:
        for k, v in r.items():
            if k.startswith("_") or k in ("type", "date", "note", "tag"):
                continue
            try:
                numeric_fields[k] = numeric_fields.get(k, 0) + int(float(str(v).replace(",", "")))
            except (ValueError, TypeError):
                pass

    return {
        "field": field,
        "value": value,
        "label": label,
        "records": records,
        "columns": all_columns,
        "count": result["count"],
        "start": result["start"],
        "end": result["end"],
        "time_label": result["time_label"],
        "types": types_present,
        "total_amount": total_amount,
        "amount_by_type": amount_by_type,
        "numeric_fields": {k: v for k, v in numeric_fields.items() if v},
        "type_filter": type_filter,
    }


def get_entity_suggestions(schema=None, time="ty"):
    """Return cross-type field suggestions for the entity landing page.

    Scans the schema to find fields appearing on 2+ types, then scans
    records for the given time window to count distinct values per field.
    Returns list of {field, types, count} sorted by type count desc.
    """
    if schema is None:
        schema = ptos.get_schema()

    allowed = set(schema.get("types", {}).get("allowed", []))

    # Find cross-type fields (appear on 2+ types)
    field_types = {}
    for t in allowed:
        for f in ptos.filter_fields_for_type(t, schema):
            if f in ("date", "type", "note"):
                continue
            if f not in field_types:
                field_types[f] = set()
            field_types[f].add(t)

    cross_type = {f: types for f, types in field_types.items() if len(types) >= 2}
    if not cross_type:
        return []

    # Scan records for value counts
    try:
        start, end = _resolve_time(time)
    except Exception:
        start, end = _resolve_time("ty")

    raw_lines, _ = ptos.scan_records(start, end, [], None)

    value_counts = {f: set() for f in cross_type}
    for line in raw_lines:
        parsed = ptos.safe_parse_line(line)
        if not parsed:
            continue
        _, kv, _ = parsed
        for f in cross_type:
            v = kv.get(f)
            if v is not None and str(v).strip():
                value_counts[f].add(str(v).strip())

    # Build result sorted by type count desc, then field name
    suggestions = []
    for f, types in sorted(cross_type.items(), key=lambda x: (-len(x[1]), x[0])):
        suggestions.append({
            "field": f,
            "types": sorted(types),
            "count": len(value_counts.get(f, set())),
        })

    return suggestions


def get_entity_field_values(field, time="ty"):
    """Return top distinct values for a field across all records.

    Returns (values: list[str], total: int) where values are the top 20
    by frequency and total is the total distinct count.
    """
    from collections import Counter

    try:
        start, end = _resolve_time(time)
    except Exception:
        start, end = _resolve_time("ty")

    raw_lines, _ = ptos.scan_records(start, end, [], None)

    counts = Counter()
    for line in raw_lines:
        parsed = ptos.safe_parse_line(line)
        if not parsed:
            continue
        _, kv, _ = parsed
        v = kv.get(field)
        if v is not None and str(v).strip():
            counts[str(v).strip()] += 1

    total = len(counts)
    values = [v for v, _ in counts.most_common()]
    return values, total


def advance_record(old_line, lineno, target_type, target_ctx_fields=None):
    """Move a record from one column/type to another.
    Creates a NEW record with the target_type and copies shared fields.
    Source record is kept unchanged.

    The new record always keeps the source record's original date so the
    advanced card stays in the period being browsed.

    target_ctx_fields: optional dict of extra field values for the target type
                       (e.g. field values captured from the drag context).

    Returns dict with new record info or redirect info if fields need filling."""
    try:
        parsed = ptos.safe_parse_line(old_line)
        if not parsed:
            raise PTOSError("Could not parse source record")
        d, kv, note = parsed

        schema = ptos.get_schema()
        source_type = kv.get("type", "")
        allowed = set(schema.get("types", {}).get("allowed", []))
        if target_type not in allowed:
            raise PTOSError(f"Target type '{target_type}' is not in schema")

        # Find shared fields between source and target
        source_fields = set(ptos.filter_fields_for_type(source_type, schema))
        target_fields = set(ptos.filter_fields_for_type(target_type, schema))
        shared = source_fields & target_fields

        # Build new record
        new_kv = {"type": target_type}
        for f in shared:
            if f in ("date", "type", "note"):
                continue
            if f in kv:
                new_kv[f] = kv[f]

        # Apply any context-provided field values (override shared)
        if target_ctx_fields:
            for f, v in target_ctx_fields.items():
                new_kv[f] = v

        new_date_str = str(d)
        new_line = ptos.build_record_line(new_date_str, new_kv, note or None)

        # Check if target type has required fields not yet filled
        tdef = schema.get("type", {}).get(target_type, {})
        required = tdef.get("required", [])
        missing = [f for f in required if f not in new_kv]

        if missing:
            return {
                "ok": True,
                "target_type": target_type,
                "missing_required": missing,
                "draft": {k: v for k, v in new_kv.items() if k != "type"},
                "note": note or "",
            }

        new_filepath, new_lineno = ptos.append_record(new_line, return_position=True)
        _invalidate_history_cache(rtype=target_type)
        _emit_changed("records")
        return {
            "ok": True,
            "new_line": new_line,
            "new_filepath": new_filepath,
            "new_lineno": new_lineno,
            "missing_required": [],
            "target_type": target_type,
        }
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def move_record(filepath, old_line, field, value, lineno=None,
                stamp_field=None, stamp_value=None):
    """Rewrites one record's field=value in place â€” a status-board drag move.

    The card stays one record and one row; no new record is created.
    lineno: 0-based file line index for precise targeting (handles duplicates).
    stamp_field/stamp_value: optional second field=value written atomically in
    the same operation as the primary field (e.g. a 'last moved' timestamp) â€”
    not a separate write.
    Returns {"old_line", "new_line"} or raises PTOSError."""
    try:
        set_args = [f"{field}={value}"]
        if stamp_field:
            set_args.append(f"{stamp_field}={stamp_value}")
        new_line, _ = ptos.apply_set(old_line, set_args, None)
    except SystemExit as e:
        raise PTOSError(str(e))
    except Exception as e:
        raise PTOSError(str(e))

    if new_line == old_line:
        raise PTOSError(f"Record is already {field}={value}")

    try:
        _update_record_in_file(filepath, old_line, new_line, lineno=lineno)
    except ValueError as e:
        raise PTOSError(str(e))
    except Exception as e:
        raise PTOSError(str(e))
    _invalidate_history_cache(rtypes=_touched_types(old_line, new_line))
    _emit_changed("records")
    return {"old_line": old_line, "new_line": new_line}


def board_move_record(board_name, filepath, old_line, lineno, target_lane):
    """Move a card within a status board: rewrites the board's set_field to
    the target lane's resolved value, in place.

    Resolves set_field and the target lane's set_value from board config
    server-side â€” never trusts the client. Refuses paths that escape
    RECORDS_DIR. Returns move_record's dict or raises PTOSError."""
    cfg = _get_board_cfg(board_name)
    set_field = cfg.get("set_field")
    if not set_field or not isinstance(set_field, str) or not set_field.strip():
        raise PTOSError(f"Board '{board_name}' is not a status board (no set_field)")
    set_field = set_field.strip()

    if not ptos._path_within(filepath, ptos.RECORDS_DIR):
        raise PTOSError("Invalid filepath")

    lanes = _normalize_board_lanes(cfg.get("columns", []), set_field)
    target = next((l for l in lanes if l["key"] == target_lane), None)
    if not target:
        raise PTOSError(f"Board '{board_name}' has no lane '{target_lane}'")
    if not target["set_value"]:
        raise PTOSError(
            f"Lane '{target_lane}' has no resolvable set value â€” add a 'set' key "
            f"or a single {set_field}=value in its 'where'")
    stamp_field = cfg.get("stamp_field")
    if stamp_field and isinstance(stamp_field, str):
        stamp_field = stamp_field.strip() or None
    stamp_value = ptos.resolve_date(None) if stamp_field else None
    return move_record(filepath, old_line, set_field, target["set_value"],
                       lineno=lineno, stamp_field=stamp_field,
                       stamp_value=stamp_value)


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Convert records (type â†’ type) + rule-based suggestion engine
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def convert_draft(old_line, lineno, target_type, kv_overrides=None, tag_add=None, tag_del=None, strip_note=True):
    """Build a conversion draft: a new record line with the target_type,
    copying the shared fields from the source. Never writes anything.

    Rules:
      - date carries over (date stays the source's date)
      - shared schema fields copy; id/links NEVER copy (no cross-link rewiring)
      - tag always carries (tag is schema-free, universally allowed)
      - kv_overrides overlay shared copies (blank-string values remove a field)
      - tag_add / tag_del adjust the carried tag set without replacing it
      - note carries over, scrubbed of the scraped tokens unless strip_note
        is False; an explicit blank note override clears the note entirely
    Returns a dict with source_type/target_type/date/note/draft/new_line/
    missing_required. Raises PTOSError for unknown types. A same-type target
    is allowed and duplicates the record: every field of that type copies
    (id/links still never copy), with date/note/tag carried as usual.
    """
    try:
        parsed = ptos.safe_parse_line(old_line)
        if not parsed:
            raise PTOSError("Could not parse source record")
        d, kv, note = parsed
        source_type = kv.get("type", "")
        if not source_type:
            raise PTOSError("Source record has no type")

        schema = ptos.get_schema()
        allowed = schema.get("types", {}).get("allowed", [])
        if target_type not in allowed:
            raise PTOSError(f"Target type '{target_type}' is not in schema")

        ov = dict(kv_overrides or {})
        date_override_present = "date" in ov
        new_date_str = str(ov.pop("date", None) or d)
        note_override_present = "note" in ov
        note_override = ov.pop("note", None)

        source_fields = set(ptos.filter_fields_for_type(source_type, schema))
        target_fields = set(ptos.filter_fields_for_type(target_type, schema))
        shared = source_fields & target_fields

        new_kv = {"type": target_type}
        for f in shared:
            if f in ("date", "type", "note", "id", "links"):
                continue
            if f in kv:
                new_kv[f] = kv[f]

        for f, v in ov.items():
            if f == "tag":
                continue
            if v is None or (isinstance(v, str) and v == ""):
                new_kv.pop(f, None)
            else:
                new_kv[f] = v

        # tag handling: carried source tags â†’ tag_add/del tweaks â†’ full replace
        raw_tag = kv.get("tag")
        if isinstance(raw_tag, list):
            tags = list(raw_tag)
        elif raw_tag:
            tags = [t.strip() for t in str(raw_tag).split(",") if t.strip()]
        else:
            tags = []
        for t in (tag_add or []):
            if t not in tags:
                tags.append(t)
        for t in (tag_del or []):
            tags = [x for x in tags if x != t]
        if "tag" in ov:
            rep = ov["tag"]
            tags = list(rep) if isinstance(rep, list) else ([rep] if rep else [])
        if tags:
            new_kv["tag"] = tags
        else:
            new_kv.pop("tag", None)

        # note: explicit override (even blank = clear) wins; else strip scraps
        if note_override_present:
            final_note = note_override or None
        elif strip_note and note:
            scrape = scrape_convert_fields(note, target_type, schema)
            final_note = strip_scraped_note(note, scrape)
            scraped_date = scrape.get("fields", {}).get("date")
            if scraped_date and not date_override_present:
                new_date_str = scraped_date
            scraped_tags = scrape.get("fields", {}).get("tag", [])
            for t in (scraped_tags or []):
                if t not in tags:
                    tags.append(t)
            if tags:
                new_kv["tag"] = tags
            else:
                new_kv.pop("tag", None)
        else:
            final_note = note or None

        new_line = ptos.build_record_line(new_date_str, new_kv, final_note)

        tdef = schema.get("type", {}).get(target_type, {})
        missing = [f for f in tdef.get("required", []) if f not in new_kv]

        return {
            "ok": True,
            "source_type": source_type,
            "target_type": target_type,
            "date": new_date_str,
            "note": final_note or "",
            "draft": {k: v for k, v in new_kv.items() if k != "type"},
            "new_line": new_line,
            "missing_required": missing,
        }
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def convert_record(filepath, old_line, lineno, target_type, kv_overrides=None, keep=False, tag_add=None, tag_del=None, strip_note=True):
    """Convert a record to the target_type: append the new record line, then
    delete the source (unless keep=True). When kept, capture records are marked
    with ``converted=<target_type>`` so they are not converted again.
    Refuses while required target fields are unfilled. Returns dict with the
    new record's file/line info."""
    draft = convert_draft(old_line, lineno, target_type, kv_overrides,
                          tag_add=tag_add, tag_del=tag_del, strip_note=strip_note)
    if draft["missing_required"]:
        raise PTOSError(
            "Convert blocked â€” target type requires: " + ", ".join(draft["missing_required"]))
    if not ptos._path_within(filepath, ptos.RECORDS_DIR):
        raise PTOSError("Invalid filepath")
    try:
        new_filepath, new_lineno = ptos.append_record(draft["new_line"], return_position=True)
    except Exception as e:
        raise PTOSError(str(e))
    if not keep:
        delete_record(filepath, old_line, lineno=lineno)
    else:
        try:
            parsed = ptos.parse_line(old_line)
            if parsed and parsed[1].get("type") == "capture":
                _mark_converted(filepath, old_line, lineno, target_type)
        except Exception:
            pass
    # Always invalidate: new record (target_type) was appended, and
    # possibly an old record was deleted â€” full invalidation is cheapest.
    _invalidate_history_cache()
    _emit_changed("records")
    return {
        "ok": True,
        "draft": draft,
        "new_line": draft["new_line"],
        "new_filepath": new_filepath,
        "new_lineno": new_lineno,
        "source_deleted": not keep,
    }


_CONVERT_STOPWORDS = frozenset({
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with",
    "at", "from", "by", "is", "was", "are", "were", "it", "this", "that",
    "my", "your", "me", "i", "we", "be", "as", "got", "get", "just", "bought",
})

def _convert_vocab_add(vocab, value):
    """Add a schema option value / tag to a vocabulary set: the normalized
    value itself plus every underscore fragment. All lowercase."""
    if value is None:
        return
    s = str(value).lower()
    vocab.add(s)
    for part in s.replace("_", " ").split():
        if len(part) > 1:
            vocab.add(part)

def _convert_word_tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if len(w) > 1 and w not in _CONVERT_STOPWORDS]

def _schema_type_vocab(schema, rtype):
    """Word vocabulary a type is recognized by: its name plus every option
    value / tag key (and tag option words) the schema defines for it.
    Per-type fields only â€” global fields are shared by every type so they
    add no discrimination."""
    vocab = set()
    tdef = schema.get("type", {}).get(rtype, {})
    _convert_vocab_add(vocab, rtype)
    for fdef in tdef.get("fields", {}).values():
        if not isinstance(fdef, dict):
            continue
        opts = fdef.get("options")
        if isinstance(opts, list):
            for o in opts:
                _convert_vocab_add(vocab, o)
        elif isinstance(opts, dict):
            for k, sub in opts.items():
                _convert_vocab_add(vocab, k)
                if isinstance(sub, dict):
                    for v in sub.get("options", []):
                        _convert_vocab_add(vocab, v)
    for tag_def in tdef.get("tags", {}).values():
        if not isinstance(tag_def, dict):
            continue
        sub = tag_def.get("options") or tag_def
        if isinstance(sub, dict):
            for k, opts in sub.items():
                _convert_vocab_add(vocab, k)
                for o in (opts if isinstance(opts, list) else []):
                    _convert_vocab_add(vocab, o)
    return vocab

def _history_vocab(rtype):
    """Vocabulary learned from past records of a type (cached per type):
    tags plus previously-used values of free-text fields."""
    vocab = set()
    try:
        hist = get_history_suggestions(rtype)
    except Exception:
        return vocab
    for values in hist.get("field_values", {}).values():
        for v in values:
            _convert_vocab_add(vocab, v)
    for tg in hist.get("tags", []):
        _convert_vocab_add(vocab, tg)
    return vocab

def suggest_convert_type(text, source_kv=None, use_history=True, schema=None):
    """Rule-based offline type guesser for record conversion.

    Scores every schema type by how many of its distinguishing vocabulary
    words (type name + per-type option values + tag words) appear in the
    text. When use_history, a small bonus is folded in for the strongest
    candidates from the type's cached history vocabulary. Deterministic and
    advisory-only â€” the caller chooses whether/how to convert.

    Returns a sorted list of {"type", "score", "pct"} (pct = share of the
    top score); empty list when nothing matches. source_kv is accepted for
    API symmetry and currently unused.
    """
    del source_kv
    try:
        if schema is None:
            schema = ptos.get_schema()
    except Exception:
        return []
    tokens = _convert_word_tokens(text or "")
    if not tokens:
        return []

    scored = []
    for rtype in schema.get("types", {}).get("allowed", []):
        vocab = _schema_type_vocab(schema, rtype)
        score = sum(1 for t in tokens if t in vocab)
        if rtype in tokens:
            score += 3
        if use_history and score > 0:
            score += 0.35 * sum(1 for t in tokens if t in _history_vocab(rtype))
        if score > 0:
            scored.append({"type": rtype, "score": score})

    if not scored:
        return []
    scored.sort(key=lambda s: (-s["score"], s["type"]))
    top = scored[0]["score"]
    for s in scored:
        s["pct"] = int(round(s["score"] / top * 100))
    return scored


_AMOUNT_CUR = re.compile(r"(?:[$â‚¬Â£â‚¹]|\brs\b|\binr\b)\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE)
_AMOUNT_PLAIN = re.compile(r"(\d+(?:[.,]\d+)?)")
_CONNECTOR_WORDS = frozenset({"for", "with", "at", "on", "in", "to", "of", "and", "or", "the", "a", "an"})

_WEEKDAY_NAMES = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}


def _date_last_week(m=None):
    today = ptos.today()
    end = today - dt.timedelta(days=today.weekday() + 1)
    return (end - dt.timedelta(days=6)).isoformat()


def _date_this_week(m=None):
    today = ptos.today()
    start = today - dt.timedelta(days=today.weekday())
    return start.isoformat()


def _date_last_month(m=None):
    today = ptos.today()
    first = today.replace(day=1)
    prev = first - dt.timedelta(days=1)
    return prev.replace(day=1).isoformat()


def _date_past_weekday(name):
    today = ptos.today()
    target = _WEEKDAY_NAMES[name.lower()]
    diff = (today.weekday() - target) % 7
    if diff == 0:
        diff = 7
    return (today - dt.timedelta(days=diff)).isoformat()


def _date_next_weekday(name):
    today = ptos.today()
    target = _WEEKDAY_NAMES[name.lower()]
    diff = (target - today.weekday()) % 7
    if diff == 0:
        diff = 7
    return (today + dt.timedelta(days=diff)).isoformat()


def scrape_convert_fields(note, rtype, schema=None):
    """Rule-based field scraper for conversion suggestions (advisory only).

    Pulls evidence-based fills out of a free-text note for the target type:
      - a currency/plain number â†’ the type's amount field
        (currency-prefixed rs/inr/$â€¦/â‚¹â€¦ is preferred over a bare number)
      - tokens matching the target's schema option values â†’ that field
      - @tag / +tag / #tag tokens â†’ tag list
      - date expressions (today, yesterday, last week, last monday, etc.)
        â†’ the ``date`` field
    Plus conservative history_defaults: the most common past value of option
    fields the text didn't mention.

    Every lifted token's character span is returned in "strip_spans" so the
    note can be scrubbed of exactly what became a field.

    Returns {"fields": {...}, "history_defaults": {...}, "strip_spans": [...]}.
    """
    try:
        if schema is None:
            schema = ptos.get_schema()
        tdef    = schema.get("type", {}).get(rtype, {})
        tfields = tdef.get("fields", {})
        tnames  = set(tfields) | set(tdef.get("required", [])) | set(tdef.get("conditions", {}))
        has_tags = bool(tdef.get("tags"))
    except Exception:
        return {"fields": {}, "history_defaults": {}, "strip_spans": []}
    if not tnames and not has_tags:
        return {"fields": {}, "history_defaults": {}, "strip_spans": []}

    result = {}
    spans  = set()
    ntext  = note or ""

    # amount-like field (currency-prefixed first, bare number as fallback)
    if "amount" in tnames:
        m = _AMOUNT_CUR.search(ntext) or _AMOUNT_PLAIN.search(ntext)
        if m:
            result["amount"] = m.group(1).replace(",", "")
            spans.add(m.span())

    # tokens that are exactly a schema option value
    option_map = {}
    for fname in tnames:
        resolved = resolve_options(schema, tdef, fname)
        if resolved:
            for o in resolved:
                option_map.setdefault(str(o).lower().replace(" ", "_"), []).append(fname)
        else:
            fdef = tfields.get(fname, {})
            nested = fdef.get("options", {})
            if isinstance(nested, dict):
                seen = set()
                for v in nested.values():
                    if isinstance(v, list):
                        for o in v:
                            k = str(o).lower().replace(" ", "_")
                            if k not in seen:
                                seen.add(k)
                                option_map.setdefault(k, []).append(fname)
    for m in re.finditer(r"[^\s|]+", ntext):
        raw = m.group(0)
        token_l = re.sub(r"[^a-z0-9_]", "", raw.lower())
        if not token_l or token_l in result:
            continue
        fnames = option_map.get(token_l)
        if fnames and len(set(fnames)) == 1:
            result[fnames[0]] = token_l
            spans.add(m.span())

    # @tag / +tag / #tag â†’ tag list
    tags = []
    for m in re.finditer(r"(?:[@+#])[A-Za-z0-9_]+", ntext):
        tags.append(m.group(0)[1:].replace("_", " "))
        spans.add(m.span())

    # bare words matching known tag options â†’ tag list
    # Only the last word of the note, if it matches a known tag option
    # AND is preceded by a connector/preposition (for, with, on, etc.).
    # This catches "spent 200 on snacks" but not "bought coffee" where
    # "coffee" is the thing being described, not a category tag.
    known_tags = set()
    tag_section = tdef.get("tags", {})
    for tag_def in tag_section.values():
        if not isinstance(tag_def, dict):
            continue
        sub = tag_def.get("options") or tag_def
        if isinstance(sub, dict):
            for opts in sub.values():
                if isinstance(opts, list):
                    for o in opts:
                        known_tags.add(str(o).lower().replace(" ", "_"))
    if known_tags:
        option_words = set(option_map.keys())
        all_tokens = list(re.finditer(r"[^\s|]+", ntext))
        if len(all_tokens) >= 2:
            last = all_tokens[-1]
            prev = all_tokens[-2]
            raw = last.group(0)
            token_l = re.sub(r"[^a-z0-9_]", "", raw.lower())
            prev_l = re.sub(r"[^a-z0-9_]", "", prev.group(0).lower())
            if (token_l and token_l not in result and last.span() not in spans
                    and token_l in known_tags and token_l not in option_words
                    and prev_l in _CONNECTOR_WORDS):
                tags.append(token_l.replace("_", " "))
                # NOTE: no spans.add() â€” bare word tags are prefilled only,
                # not stripped from the note (the user may have meant it as
                # prose, not an explicit tag).

    if tags:
        result["tag"] = tags

    # date expressions â†’ "date" field (only when the target type has a date)
    if "date" in tnames or True:
        _DATE_EXPRS = [
            (r"last\s+week", _date_last_week),
            (r"this\s+week", _date_this_week),
            (r"last\s+month", _date_last_month),
            (r"last\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
             lambda m: _date_past_weekday(m.group(1))),
            (r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
             lambda m: _date_next_weekday(m.group(1))),
            (r"yesterday", lambda m: (ptos.today() - dt.timedelta(days=1)).isoformat()),
            (r"today", lambda m: ptos.today().isoformat()),
            (r"\+(\d+)[dD]", lambda m: (ptos.today() + dt.timedelta(days=int(m.group(1)))).isoformat()),
        ]
        for pat, resolver in _DATE_EXPRS:
            m = re.search(pat, ntext, re.IGNORECASE)
            if m:
                try:
                    result["date"] = resolver(m)
                    spans.add(m.span())
                except Exception:
                    pass
                break

    # history defaults for option fields the text left alone
    history_defaults = {}
    try:
        field_defaults = get_history_suggestions(rtype).get("field_defaults", {})
    except Exception:
        field_defaults = {}
    for fname, default in field_defaults.items():
        if not default or fname in result:
            continue
        resolved = resolve_options(schema, tdef, fname) or []
        if default in resolved:
            history_defaults[fname] = default
    return {"fields": result, "history_defaults": history_defaults, "strip_spans": sorted(spans)}


_STRIP_MARK = "\ue000"


def strip_scraped_note(note, scrape):
    """Remove the scraped token spans from a note and collapse whitespace.

    When a removal leaves two adjacent connector words (for/with/at/on/in/
    to/of/and/or/the/a/an), both are dropped so "for rs 69 with" becomes a
    plain gap instead of "for with".  A single orphan connector at the start
    or end of the remaining text is also dropped.  Returns the reduced note
    (whitespace-collapsed) or None when nothing remains.
    """
    if not note or not scrape:
        return note
    spans = sorted((s, e) for s, e in scrape.get("strip_spans", []) if e > s)
    if not spans:
        return note
    tokens = [(m.group(0), m.start(), m.end()) for m in re.finditer(r"\S+", note)]
    removed = set()
    for i, (tok, ts, te) in enumerate(tokens):
        if any(ts < e and te > s for s, e in spans):
            removed.add(i)
    drop = set()
    for ri in sorted(removed):
        li = ri - 1
        while li >= 0 and li in removed:
            li -= 1
        ri2 = ri + 1
        while ri2 < len(tokens) and ri2 in removed:
            ri2 += 1
        left_tok  = tokens[li][0].lower()  if 0 <= li  < len(tokens) and li  not in removed else None
        right_tok = tokens[ri2][0].lower() if 0 <= ri2 < len(tokens) and ri2 not in removed else None
        if left_tok in _CONNECTOR_WORDS and right_tok in _CONNECTOR_WORDS:
            drop.add(li)
            drop.add(ri2)
    changed = True
    while changed:
        changed = False
        kept = [i for i in range(len(tokens))
                if i not in removed and i not in drop]
        if not kept:
            break
        first, last = kept[0], kept[-1]
        if tokens[first][0].lower() in _CONNECTOR_WORDS:
            drop.add(first)
            changed = True
        if tokens[last][0].lower() in _CONNECTOR_WORDS:
            drop.add(last)
            changed = True
    keep = [tokens[i][0] for i in range(len(tokens)) if i not in removed and i not in drop]
    reduced = " ".join(keep)
    return reduced or None


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# New type suggestion from free text (capture notes, etc.)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

_ACTION_WORDS = {
    "bought": "purchase", "purchased": "purchase", "paid": "purchase", "spent": "purchase",
    "sold": "sale", "earned": "sale", "received": "sale",
    "walked": "activity", "ran": "activity", "exercised": "activity", "swam": "activity",
    "cycled": "activity", "jogged": "activity", "hiked": "activity",
    "called": "call", "phoned": "call", "rang": "call",
    "read": "study", "studied": "study", "learned": "study", "practised": "study",
    "cooked": "meal", "ate": "meal", "drank": "meal", "had": "meal",
    "met": "meeting", "attended": "meeting",
    "wrote": "document", "drafted": "document", "sent": "document",
    "delivered": "delivery", "shipped": "delivery",
    "booked": "booking", "reserved": "booking", "ordered": "booking",
    "repaired": "repair", "fixed": "repair", "serviced": "repair",
}

_PERSON_PREP = {"for", "with", "to", "from", "by", "of", "about"}

_DURATION_RE = re.compile(
    r"(\d+)\s*(minutes?|mins?|hours?|hrs?|days?|weeks?|months?)",
    re.IGNORECASE,
)


def suggest_new_type(note, schema=None):
    """Suggest a new record type from free text (e.g. a capture note).

    Analyses the text for action words (â†’ type name), currency amounts
    (â†’ amount field), @tags (â†’ category field), duration patterns
    (â†’ duration field), and person references (â†’ person field).

    Returns ``{name, fields: [{name, type, options?, required?}]}`` or None
    when the text carries no useful signals or the suggested name already
    exists in the schema.
    """
    if not note or not note.strip():
        return None

    try:
        if schema is None:
            schema = ptos.get_schema()
    except Exception:
        return None

    existing = set(schema.get("types", {}).get("allowed", []))
    tokens_raw = re.findall(r"[a-zA-Z0-9]+", note)
    tokens_lower = [t.lower() for t in tokens_raw]

    # â”€â”€ 0. cross-check: does an existing type plausibly cover this? â”€â”€â”€
    # The convert gate is 50% â€” if suggest_convert_type found a match
    # at or above that, don't offer to create a new type (the caller
    # chose to ignore a strong existing match). But if convert only
    # found weak matches (<50%), the new-type path is free to run.
    try:
        existing_check = suggest_convert_type(note, use_history=True, schema=schema)
        if existing_check and existing_check[0]["pct"] >= 50:
            return None
    except Exception:
        pass

    # â”€â”€ 1. infer type name from action words â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    type_name = None
    for tok in tokens_lower:
        if tok in _ACTION_WORDS:
            type_name = _ACTION_WORDS[tok]
            break
    if not type_name:
        type_name = "note"

    if type_name in existing:
        return None

    # â”€â”€ 2. extract signals â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    fields = []

    # amount (currency-prefixed preferred, bare number fallback)
    amt = _AMOUNT_CUR.search(note)
    if not amt:
        amt = _AMOUNT_PLAIN.search(note)
    if amt:
        fields.append({"name": "amount", "type": "int", "required": True})

    # @tags â†’ category field with options
    tags = re.findall(r"@([a-zA-Z0-9_]+)", note)
    unique_tags = list(dict.fromkeys(tags))
    if unique_tags:
        fields.append({"name": "category", "type": "string",
                        "options": unique_tags})

    # duration
    dur = _DURATION_RE.search(note)
    if dur:
        fields.append({"name": "duration", "type": "int"})

    # person (capitalised word after person-prepositions)
    person = None
    for i, tok in enumerate(tokens_raw):
        if i > 0 and tokens_lower[i - 1] in _PERSON_PREP and tok[0:1].isupper():
            # skip common false positives
            if tok.lower() not in {"rs", "inr", "pm", "am", "the", "a"}:
                person = tok
                break
    if person:
        fields.append({"name": "person", "type": "string"})

    # â”€â”€ 3. build result â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if not fields:
        fields.append({"name": "note_text", "type": "string"})

    return {"name": type_name, "fields": fields}


def create_type_from_suggestion(spec):
    """Create a new record type from a suggest_new_type() spec dict.

    Returns ``{ok: True, type_name: "..."}`` or raises PTOSError.
    """
    name = spec["name"]
    required = [f["name"] for f in spec["fields"] if f.get("required")]
    try:
        ptos.add_type(name, required)
    except (SystemExit, Exception) as e:
        raise PTOSError(str(e))
    for f in spec["fields"]:
        if f["name"] in required:
            continue
        try:
            ptos.add_type_field(name, f["name"], f.get("type", "string"),
                                f.get("options"))
        except (SystemExit, Exception) as e:
            raise PTOSError(str(e))
    _invalidate_history_cache()
    return {"ok": True, "type_name": name}


def create_and_convert(note, filepath, old_line, lineno, target_name,
                       new_type_spec, keep=False, strip_note=True,
                       kv_overrides=None):
    """Create a new type from a spec dict, then convert the source record.

    The source is always kept (keep=True); ``convert_record`` handles marking
    capture records with ``converted=<target_name>``.
    If the type already exists (e.g. from a prior failed attempt), creation is
    skipped and the conversion proceeds directly.
    """
    try:
        create_type_from_suggestion(new_type_spec)
    except PTOSError as e:
        if "already exists" not in str(e):
            raise
    result = convert_record(filepath, old_line, lineno, target_name,
                            kv_overrides=kv_overrides,
                            keep=True, strip_note=strip_note)
    return result


def get_type_record_count(type_name):
    """Return the number of records using the given type."""
    recs = ptos.find_records_with_location([f"type={type_name}"],
                                           include_demo=False)
    return len(recs)


def create_type_from_form(type_name, fields, original_name=None):
    """Create or update a record type from web form data.
    fields: list of {name, type, required, options}.
    If original_name is set, this is an edit (rename + field replace).
    Raises PTOSError on error."""
    type_name = type_name.strip()
    if not type_name:
        raise PTOSError("Type name is required")
    if not re.match(r"^[a-z][a-z0-9_]*$", type_name):
        raise PTOSError("Type name: lowercase letters, digits, underscores only")

    required = [f["name"] for f in fields if f.get("required")]
    fields_dict = {}
    for f in fields:
        fname = f.get("name", "").strip()
        if not fname:
            continue
        fdef = {"type": f.get("type", "string")}
        opts = f.get("options")
        if opts:
            fdef["options"] = list(opts)
        fields_dict[fname] = fdef

    if original_name:
        if original_name != type_name:
            ptos.rename_type(original_name, type_name)
        ptos.replace_type_fields(type_name, required, fields_dict)
    else:
        ptos.add_type(type_name, required)
        for fname, fdef in fields_dict.items():
            if fname not in (required or []):
                ptos.add_type_field(type_name, fname, fdef.get("type", "string"),
                                    fdef.get("options"))
    _emit_changed("config")


def _mark_converted(filepath, old_line, lineno, target_type):
    """Add ``converted=<target_type>`` to a record line in-place."""
    line = old_line.rstrip()
    token = f"converted={target_type}"
    if token in line:
        return
    if "|" in line:
        head, tail = line.split("|", 1)
        new_line = head.rstrip() + " " + token + " |" + tail
    else:
        new_line = line + " " + token
    try:
        ptos.rewrite_line_in_file(filepath, old_line.rstrip("\n"),
                                  new_line, lineno=lineno)
    except Exception:
        pass


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Query TOML management â€” scoped writes (preferred)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

_RESERVED_TOP_KEYS = ("metrics", "dashboards", "due")
_DOTTED_PREFIXES = ("board.", "habit.", "calendar.", "due.", "threshold.", "project.", "todo.")
_NAME_RE = re.compile(r'^[a-z][a-z0-9_]*$')


def _load_queries_toml():
    """Load queries.toml as a plain dict.

    ``tomllib`` sometimes reads ``[board.kanban]`` as nested
    ``{"board": {"kanban": {...}}}`` and sometimes as flat
    ``{"board.kanban": {...}}`` depending on how the TOML was written.
    The scoped functions need flat dotted keys, so we flatten dotted-key
    prefixes after loading to guarantee a consistent representation.

    Sections like ``metrics`` and ``dashboards`` stay nested because
    ``save_queries_full`` and ``get_metric`` write/read them that way.
    """
    import tomllib
    _NESTED_SECTIONS = {"metrics", "dashboards"}
    if not os.path.exists(ptos.QUERIES_PATH):
        return {}
    try:
        with open(ptos.QUERIES_PATH, "rb") as f:
            raw = tomllib.load(f)
    except Exception:
        return {}
    flat = {}
    for k, v in raw.items():
        if isinstance(v, dict) and k not in _NESTED_SECTIONS:
            sub = {}
            nested_entries = {}
            for sk, sv in v.items():
                if isinstance(sv, dict):
                    nested_entries[f"{k}.{sk}"] = sv
                else:
                    sub[sk] = sv
            for fk, fv in nested_entries.items():
                flat[fk] = fv
            if sub:
                flat[k] = sub
        else:
            flat[k] = v
    return flat


def _lookup_entry(existing, prefix, name):
    """Look up ``[prefix.name]`` handling both flat and nested TOML layouts."""
    flat_key = f"{prefix}.{name}"
    if flat_key in existing:
        return existing[flat_key]
    section = existing.get(prefix)
    if isinstance(section, dict):
        return section.get(name, {})
    return {}


def _has_entry(existing, prefix, name):
    """Check ``[prefix.name]`` exists, handling both flat and nested layouts."""
    flat_key = f"{prefix}.{name}"
    if flat_key in existing:
        return True
    section = existing.get(prefix)
    return isinstance(section, dict) and name in section


def _remove_entry(data, prefix, name):
    """Remove ``[prefix.name]`` from *data*, handling both flat and nested."""
    flat_key = f"{prefix}.{name}"
    data.pop(flat_key, None)
    section = data.get(prefix)
    if isinstance(section, dict):
        section.pop(name, None)
        if not section:
            data.pop(prefix, None)


def _write_queries(data):
    """Atomic-write a dict to queries.toml."""
    import tomli_w
    with ptos.AtomicWrite(ptos.QUERIES_PATH, "queries") as w:
        tomli_w.dump(data, w.stream)


_QUERIES_WRITE_DEPTH = threading.local()


def _locked_queries(fn):
    """Run *fn* under queries.toml's sidecar lock, so its whole
    load â†’ mutate â†’ write span cannot interleave with another writer.
    Reentrant (a nested lock on the same path is a no-op); the path is
    resolved at call time so tests that repoint ptos.QUERIES_PATH work.
    Emits the ``config`` data-changed scope once per OUTERMOST write: a
    writer that calls another locked writer (save_query_entry â†’
    _write_queries_toml_key) must not announce the same save twice."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        depth = getattr(_QUERIES_WRITE_DEPTH, "depth", 0)
        _QUERIES_WRITE_DEPTH.depth = depth + 1
        try:
            with ptos.file_lock(ptos.QUERIES_PATH):
                result = fn(*args, **kwargs)
        finally:
            _QUERIES_WRITE_DEPTH.depth = depth
        if depth == 0:
            _emit_changed("config")
        return result
    return wrapper


@_locked_queries
def _write_queries_toml_key(key, value):
    """Set ``data[key] = value`` (or delete if *value* is None) and write back.

    Uses flat dict keys (e.g. ``"board.kanban"``) so ``tomllib`` reads them
    back as flat dotted keys â€” preserving backward compatibility with
    ``get_projects()`` and ``get_thresholds()`` which iterate ``q.items()``
    looking for ``k.startswith("project.")`` / ``k.startswith("threshold.")``.

    Also removes any nested counterpart (e.g. ``data["board"]["kanban"]``)
    left over from hand-written TOML that ``tomllib`` parsed as nested dicts.
    """
    data = _load_queries_toml()
    if "." in key:
        prefix, subkey = key.split(".", 1)
        section = data.get(prefix)
        if isinstance(section, dict):
            section.pop(subkey, None)
            if not section:
                data.pop(prefix, None)
    if value is None:
        data.pop(key, None)
    else:
        data[key] = value
    _write_queries(data)


def _validate_name(name):
    """Return stripped name or raise PTOSError if invalid."""
    name = name.strip()
    if not name or not _NAME_RE.match(name):
        raise PTOSError("Config key: lowercase letters, digits, underscores only")
    return name


def _is_reserved_key(name):
    """True if *name* collides with a section key or a dotted-key prefix."""
    if name in _RESERVED_TOP_KEYS:
        return True
    return any(name.startswith(p) for p in _DOTTED_PREFIXES)


def _preserve_unknown(existing_entry, new_entry):
    """Copy keys from *existing_entry* that are absent from *new_entry*."""
    if not isinstance(existing_entry, dict):
        return new_entry
    merged = dict(existing_entry)
    merged.update(new_entry)
    return merged


# â”€â”€ Query â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@_locked_queries
def _normalize_folder(value):
    """Normalize a folder path like 'A/B/C' or return '' to clear it."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise PTOSError("folder must be a string")
    raw = value.strip().replace("\\", "/")
    if not raw:
        return ""
    parts = [p.strip() for p in raw.split("/") if p.strip()]
    if not parts:
        return ""
    if len(parts) > 3:
        raise PTOSError("folder may have at most 3 levels")
    for part in parts:
        if not ptos.is_valid_name(part):
            raise PTOSError(f"Invalid folder segment '{part}': use letters, digits, underscores")
    return "/".join(parts)


def save_query_entry(name, cfg):
    """Write/update a single bare-key query entry in queries.toml."""
    name = _validate_name(name)
    if _is_reserved_key(name):
        raise PTOSError(f"Cannot use reserved name '{name}' as a query")
    entry = {}
    if cfg.get("where", "").strip():
        entry["where"] = cfg["where"].strip()
    entry["time"] = cfg.get("time", "tm")
    group = cfg.get("group")
    if group:
        entry["group"] = group if isinstance(group, list) else [group.strip()]
    if cfg.get("sort"):
        entry["sort"] = cfg["sort"] if isinstance(cfg["sort"], str) else str(cfg["sort"])
    if cfg.get("search"):
        entry["search"] = cfg["search"] if isinstance(cfg["search"], str) else str(cfg["search"])
    if cfg.get("sum"):
        entry["sum"] = True
    folder = _normalize_folder(cfg.get("folder", ""))
    if folder:
        entry["folder"] = folder
    owned = _apply_chart_keys(entry, cfg)
    owned.add("folder")  # explicit empty folder clears it
    existing = _load_queries_toml()
    merged = _preserve_unknown(existing.get(name, {}), entry)
    for k in owned:
        if k not in entry:
            merged.pop(k, None)
    _write_queries_toml_key(name, merged)
    return {"ok": True, "name": name}


@_locked_queries
def delete_query_entry(name):
    """Remove a single bare-key query from queries.toml."""
    name = _validate_name(name)
    if _is_reserved_key(name):
        raise PTOSError(f"Cannot use reserved name '{name}' as a query")
    existing = _load_queries_toml()
    if name not in existing:
        raise PTOSError(f"Query '{name}' not found")
    _write_queries_toml_key(name, None)
    return {"ok": True, "name": name}


# â”€â”€ Metric â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _build_metric_entry(cfg, existing_entry=None):
    """Build a metric TOML entry from UI-style dict."""
    entry = {}
    kind = cfg.get("kind", "avg")
    base = cfg.get("base", "").strip()
    base2 = cfg.get("base2", "").strip()
    derived = cfg.get("derived", "").strip()
    unit_field = cfg.get("unit_field", "").strip()
    unit_weights = cfg.get("unit_weights") or {}

    if derived:
        entry["derived"] = derived
    elif kind == "ratio" and base and base2:
        entry["ratio"] = [base, base2]
    elif kind in ("avg", "sum", "max", "min") and base:
        entry[kind] = base

    if kind == "avg" and unit_field:
        entry["unit_field"] = unit_field
    if kind == "avg" and unit_weights:
        entry["unit_weights"] = unit_weights

    for k, v in (cfg.get("_raw") or {}).items():
        entry[k] = v

    if cfg.get("time"):
        entry["time"] = cfg["time"]

    folder = _normalize_folder(cfg.get("folder", ""))
    if folder:
        entry["folder"] = folder
    elif existing_entry and "folder" in existing_entry and not str(cfg.get("folder", "")).strip():
        # explicit clear when caller owns folder field (empty string passed)
        if "folder" in cfg:
            pass
        else:
            entry["folder"] = existing_entry["folder"]

    if existing_entry:
        entry = _preserve_unknown(existing_entry, entry)
        # honor explicit clear
        if "folder" in cfg and not folder:
            entry.pop("folder", None)
    return entry


@_locked_queries
def save_metric(name, cfg):
    """Write/update a single [metrics.NAME] entry in queries.toml."""
    name = _validate_name(name)
    data = _load_queries_toml()
    metrics = dict(data.get("metrics") or {})
    existing_entry = metrics.get(name, {})
    metrics[name] = _build_metric_entry(cfg, existing_entry)
    data["metrics"] = metrics
    _write_queries(data)
    return {"ok": True, "name": name}


@_locked_queries
def delete_metric(name):
    """Remove a single [metrics.NAME] entry from queries.toml."""
    name = _validate_name(name)
    data = _load_queries_toml()
    metrics = data.get("metrics") or {}
    if name not in metrics:
        raise PTOSError(f"Metric '{name}' not found")
    del metrics[name]
    if metrics:
        data["metrics"] = metrics
    else:
        data.pop("metrics", None)
    _write_queries(data)
    return {"ok": True, "name": name}


# â”€â”€ Dashboard â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _build_dashboard_entry(cfg, existing_entry=None):
    """Build a dashboard TOML entry from UI-style dict."""
    entry = {}
    items = cfg.get("metrics", [])
    if items:
        entry["metrics"] = items
    groups = cfg.get("groups")
    if isinstance(groups, dict) and groups:
        clean_groups = {}
        for gname, gitems in groups.items():
            if isinstance(gitems, str):
                gitems = [gitems]
            gitems = [str(i) for i in gitems if str(i)]
            if gname.strip() and gitems:
                clean_groups[gname.strip()] = gitems
        if clean_groups:
            entry["groups"] = clean_groups
    unlabel = (cfg.get("ungrouped_label") or "").strip()
    if unlabel:
        entry["ungrouped_label"] = unlabel
    folder = _normalize_folder(cfg.get("folder", ""))
    if folder:
        entry["folder"] = folder
    if existing_entry:
        entry = _preserve_unknown(existing_entry, entry)
        if "folder" in cfg and not folder:
            entry.pop("folder", None)
    return entry


@_locked_queries
def save_dashboard(name, cfg):
    """Write/update a single [dashboards.NAME] entry in queries.toml."""
    name = _validate_name(name)
    data = _load_queries_toml()
    dashboards = dict(data.get("dashboards") or {})
    existing_entry = dashboards.get(name, {})
    dashboards[name] = _build_dashboard_entry(cfg, existing_entry)
    data["dashboards"] = dashboards
    _write_queries(data)
    return {"ok": True, "name": name}


@_locked_queries
def delete_dashboard(name):
    """Remove a single [dashboards.NAME] entry from queries.toml."""
    name = _validate_name(name)
    data = _load_queries_toml()
    dashboards = data.get("dashboards") or {}
    if name not in dashboards:
        raise PTOSError(f"Dashboard '{name}' not found")
    del dashboards[name]
    if dashboards:
        data["dashboards"] = dashboards
    else:
        data.pop("dashboards", None)
    _write_queries(data)
    return {"ok": True, "name": name}


# â”€â”€ Alias â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@_locked_queries
def save_alias(name, cfg):
    """Write/update a single alias entry in queries.toml."""
    name = _validate_name(name)
    if _is_reserved_key(name):
        raise PTOSError(f"Cannot use reserved name '{name}' as an alias")
    alias = cfg.get("alias", "").strip()
    if not alias:
        raise PTOSError("Alias target is required")
    _write_queries_toml_key(name, {"alias": alias})
    return {"ok": True, "name": name}


@_locked_queries
def delete_alias(name):
    """Remove a single alias entry from queries.toml."""
    name = _validate_name(name)
    existing = _load_queries_toml()
    entry = existing.get(name, {})
    if not isinstance(entry, dict) or "alias" not in entry:
        raise PTOSError(f"Alias '{name}' not found")
    _write_queries_toml_key(name, None)
    return {"ok": True, "name": name}


# â”€â”€ Board â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@_locked_queries
def save_board(name, cfg):
    """Write/update a single ["board.NAME"] entry in queries.toml.

    columns items are either bare type strings (type board) or
    {label, where, set?} dicts (status board, requires set_field)."""
    if not name or not str(name).strip():
        raise PTOSError("Config key: lowercase letters, digits, underscores only")
    existing = _load_queries_toml()
    if not _has_entry(existing, "board", name):
        name = _validate_name(name)
    cols = cfg.get("columns", [])
    if not cols or not isinstance(cols, list):
        raise PTOSError(f"Board '{name}' must have a non-empty columns list")
    set_field = cfg.get("set_field")
    if set_field and isinstance(set_field, str):
        set_field = set_field.strip() or None
    schema = ptos.get_schema()
    _normalize_board_lanes(cols, set_field, None)
    entry = {"columns": cols}
    if set_field:
        entry["set_field"] = set_field
    if cfg.get("time_window"):
        entry["time_window"] = cfg["time_window"]
    if cfg.get("limit"):
        entry["limit"] = int(cfg["limit"])
    raw_ctf = cfg.get("card_title_fields")
    if raw_ctf:
        entry["card_title_fields"] = raw_ctf
    match_field = cfg.get("match_field")
    if match_field and isinstance(match_field, str) and match_field.strip():
        entry["match_field"] = match_field.strip()
    stamp_field = cfg.get("stamp_field")
    if stamp_field and isinstance(stamp_field, str) and stamp_field.strip():
        entry["stamp_field"] = stamp_field.strip()
    rollup_field = cfg.get("rollup_field")
    if rollup_field:
        fmeta = schema.get("fields", {}).get(rollup_field, {})
        if not fmeta.get("aggregatable"):
            raise PTOSError(
                f"Board '{name}': rollup_field '{rollup_field}' is not aggregatable in schema")
        lanes = _normalize_board_lanes(cols, set_field, None)
        types_used = sorted({t for l in lanes for t in l["types"]})
        if types_used:
            present = [t for t in types_used
                       if rollup_field in ptos.filter_fields_for_type(t, schema)]
            if not present:
                raise PTOSError(
                    f"Board '{name}': rollup_field '{rollup_field}' does not apply to any column type")
        entry["rollup_field"] = rollup_field
        entry["rollup_op"] = cfg.get("rollup_op", "count")
    existing = _load_queries_toml()
    entry = _preserve_unknown(_lookup_entry(existing, "board", name), entry)
    _write_queries_toml_key(f"board.{name}", entry)
    return {"ok": True, "name": name}


@_locked_queries
def delete_board(name):
    """Remove a single ["board.NAME"] entry from queries.toml."""
    name = _validate_name(name)
    existing = _load_queries_toml()
    if not _has_entry(existing, "board", name):
        raise PTOSError(f"Board '{name}' not found")
    _remove_entry(existing, "board", name)
    _write_queries(existing)
    return {"ok": True, "name": name}
    _write_queries_toml_key(f"board.{name}", None)
    return {"ok": True, "name": name}


# â”€â”€ Habit â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@_locked_queries
def save_habit(name, cfg):
    """Write/update a single ["habit.NAME"] entry in queries.toml."""
    if not name or not str(name).strip():
        raise PTOSError("Config key: lowercase letters, digits, underscores only")
    existing = _load_queries_toml()
    if not _has_entry(existing, "habit", name):
        name = _validate_name(name)
    hfilters = cfg.get("filters", [])
    if not hfilters or not isinstance(hfilters, list):
        raise PTOSError(f"Habit '{name}' must have a non-empty filters list")
    entry = {"filters": hfilters}
    if cfg.get("weeks"):
        entry["weeks"] = int(cfg["weeks"])
    if "toggleable" in cfg:
        entry["toggleable"] = bool(cfg["toggleable"])
    existing = _load_queries_toml()
    entry = _preserve_unknown(_lookup_entry(existing, "habit", name), entry)
    _write_queries_toml_key(f"habit.{name}", entry)
    return {"ok": True, "name": name}


@_locked_queries
def delete_habit(name):
    """Remove a single ["habit.NAME"] entry from queries.toml."""
    name = _validate_name(name)
    existing = _load_queries_toml()
    if not _has_entry(existing, "habit", name):
        raise PTOSError(f"Habit '{name}' not found")
    _remove_entry(existing, "habit", name)
    _write_queries(existing)
    return {"ok": True, "name": name}
    _write_queries_toml_key(f"habit.{name}", None)
    return {"ok": True, "name": name}


# â”€â”€ Calendar â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@_locked_queries
def save_calendar(name, cfg):
    """Write/update a single ["calendar.NAME"] entry in queries.toml."""
    if not name or not str(name).strip():
        raise PTOSError("Config key: lowercase letters, digits, underscores only")
    existing = _load_queries_toml()
    if not _has_entry(existing, "calendar", name):
        name = _validate_name(name)
    cfilters = cfg.get("filters", [])
    if not cfilters or not isinstance(cfilters, list):
        raise PTOSError(f"Calendar '{name}' must have a non-empty filters list")
    entry = {"filters": cfilters}
    if cfg.get("time_window"):
        entry["time_window"] = cfg["time_window"]
    df = cfg.get("display_fields")
    if isinstance(df, list):
        df = [str(f).strip() for f in df if str(f).strip()]
        if df:
            entry["display_fields"] = df
    existing = _load_queries_toml()
    entry = _preserve_unknown(_lookup_entry(existing, "calendar", name), entry)
    _write_queries_toml_key(f"calendar.{name}", entry)
    return {"ok": True, "name": name}


@_locked_queries
def delete_calendar(name):
    """Remove a single ["calendar.NAME"] entry from queries.toml."""
    name = _validate_name(name)
    existing = _load_queries_toml()
    if not _has_entry(existing, "calendar", name):
        raise PTOSError(f"Calendar '{name}' not found")
    _remove_entry(existing, "calendar", name)
    _write_queries(existing)
    return {"ok": True, "name": name}
    _write_queries_toml_key(f"calendar.{name}", None)
    return {"ok": True, "name": name}


# â”€â”€ Threshold â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@_locked_queries
def save_threshold(name, cfg):
    """Write/update a single ["threshold.NAME"] entry in queries.toml."""
    if not name or not str(name).strip():
        raise PTOSError("Config key: lowercase letters, digits, underscores only")
    existing = _load_queries_toml()
    if not _has_entry(existing, "threshold", name):
        name = _validate_name(name)
    if not cfg.get("metric", "").strip():
        raise PTOSError(f"Threshold '{name}' must have a metric")
    entry = {"metric": cfg["metric"].strip()}
    if cfg.get("agg", "").strip():
        entry["agg"] = cfg["agg"].strip()
    if cfg.get("sum_field", "").strip():
        entry["sum_field"] = cfg["sum_field"].strip()
    raw_val = cfg.get("value", "")
    if isinstance(raw_val, (int, float)):
        entry["value"] = raw_val
    elif isinstance(raw_val, str) and raw_val.strip():
        entry["value"] = raw_val.strip()
    entry["direction"] = cfg.get("direction", "max")
    if cfg.get("time", "").strip():
        entry["time"] = cfg["time"].strip()
    if cfg.get("unit", "").strip():
        entry["unit"] = cfg["unit"].strip()
    folder = _normalize_folder(cfg.get("folder", ""))
    if folder:
        entry["folder"] = folder
    existing = _load_queries_toml()
    entry = _preserve_unknown(_lookup_entry(existing, "threshold", name), entry)
    if "folder" in cfg and not folder:
        entry.pop("folder", None)
    _write_queries_toml_key(f"threshold.{name}", entry)
    return {"ok": True, "name": name}


@_locked_queries
def delete_threshold(name):
    """Remove a single ["threshold.NAME"] entry from queries.toml."""
    name = _validate_name(name)
    existing = _load_queries_toml()
    if not _has_entry(existing, "threshold", name):
        raise PTOSError(f"Threshold '{name}' not found")
    _remove_entry(existing, "threshold", name)
    _write_queries(existing)
    return {"ok": True, "name": name}
    _write_queries_toml_key(f"threshold.{name}", None)
    return {"ok": True, "name": name}


# â”€â”€ Due â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@_locked_queries
def save_todo_view(name, cfg):
    """Write or update a saved Todo view in queries.toml."""
    if not name or not str(name).strip():
        raise PTOSError("Config key: lowercase letters, digits, underscores only")
    existing = _load_queries_toml()
    if not _has_entry(existing, "todo", name):
        name = _validate_name(name)
    if not isinstance(cfg, dict):
        raise PTOSError("Todo view settings must be an object")
    allowed = set(TODO_VIEW_KEYS)
    unknown = sorted(set(cfg) - allowed)
    if unknown:
        raise PTOSError("Unsupported Todo view setting(s): " + ", ".join(unknown))
    entry = {}
    for key in ("project", "context", "priority", "due", "search", "linked_to",
                "groupby", "sort", "title", "area"):
        value = cfg.get(key)
        if isinstance(value, str) and value.strip():
            entry[key] = value.strip()
    if entry.get("due") and entry["due"].lower() not in TODO_DUE_VALUES:
        raise PTOSError("Todo view due must be one of: " + ", ".join(TODO_DUE_VALUES))
    if entry.get("groupby") and entry["groupby"].lower() not in _TODO_GROUPBYS:
        raise PTOSError("Todo view groupby must be one of: " + ", ".join(_TODO_GROUPBYS))
    if entry.get("sort") and entry["sort"].lower() not in {"default", "reverse", "most", "fewest"}:
        raise PTOSError("Todo view sort must be one of: default, reverse, most, fewest")
    if entry.get("priority"):
        if not re.fullmatch(r"[A-Z]", entry["priority"].upper()):
            raise PTOSError("Todo view priority must be a single letter")
        entry["priority"] = entry["priority"].upper()
    if entry.get("area"):
        slug = _area_slug(entry["area"])
        if slug is None:
            raise PTOSError("Todo view area must be a slug (lowercase, digits, hyphens, underscores)")
        entry["area"] = slug
    for key in ("include_done", "hide_routines", "add"):
        if key in cfg:
            if not isinstance(cfg[key], bool):
                raise PTOSError(f"Todo view {key} must be true or false")
            entry[key] = cfg[key]
    if "limit" in cfg:
        try:
            limit = int(cfg["limit"])
        except (TypeError, ValueError):
            raise PTOSError("Todo view limit must be a whole number")
        if limit < 1:
            raise PTOSError("Todo view limit must be at least 1")
        entry["limit"] = limit
    existing = _load_queries_toml()
    old_entry = _lookup_entry(existing, "todo", name)
    if isinstance(old_entry, dict):
        entry = {key: value for key, value in old_entry.items()
                 if key not in allowed} | entry
    _write_queries_toml_key(f"todo.{name}", entry)
    return {"ok": True, "name": name}


@_locked_queries
def delete_todo_view(name):
    """Remove a saved Todo view from queries.toml."""
    name = _validate_name(name)
    existing = _load_queries_toml()
    if not _has_entry(existing, "todo", name):
        raise PTOSError(f"Todo view '{name}' not found")
    _remove_entry(existing, "todo", name)
    _write_queries(existing)
    return {"ok": True, "name": name}


@_locked_queries
def save_due(name, cfg):
    """Write/update a single ["due.NAME"] entry in queries.toml."""
    if not name or not str(name).strip():
        raise PTOSError("Config key: lowercase letters, digits, underscores only")
    existing = _load_queries_toml()
    if not _has_entry(existing, "due", name):
        name = _validate_name(name)
    entry = {}
    if cfg.get("type"):
        entry["type"] = cfg["type"]
    if cfg.get("key"):
        entry["key"] = cfg["key"]
    if cfg.get("sort_by"):
        entry["sort_by"] = cfg["sort_by"]
    if cfg.get("days"):
        entry["days"] = cfg["days"]
    if cfg.get("exclude_results") and isinstance(cfg["exclude_results"], list):
        entry["exclude_results"] = cfg["exclude_results"]
    existing = _load_queries_toml()
    entry = _preserve_unknown(_lookup_entry(existing, "due", name), entry)
    _write_queries_toml_key(f"due.{name}", entry)
    return {"ok": True, "name": name}


@_locked_queries
def delete_due(name):
    """Remove a single ["due.NAME"] entry from queries.toml."""
    name = _validate_name(name)
    existing = _load_queries_toml()
    if not _has_entry(existing, "due", name):
        raise PTOSError(f"Due config '{name}' not found")
    _remove_entry(existing, "due", name)
    _write_queries(existing)
    return {"ok": True, "name": name}
    _write_queries_toml_key(f"due.{name}", None)
    return {"ok": True, "name": name}


# â”€â”€ Project â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@_locked_queries
def save_project(name, cfg):
    """Write/update a single ["project.NAME"] entry in queries.toml.
    Atomic write. Validates label is present.
    When notes_path is set, ensures the project's notes folder and
    index.md hub file exist (idempotent â€” never overwrites)."""
    name = _validate_name(name)
    label = cfg.get("label", "").strip()
    if not label:
        raise PTOSError("Project label is required")
    entry = {"label": label}
    for key in ("todo_project", "board", "notes_path"):
        val = cfg.get(key, "").strip() if isinstance(cfg.get(key), str) else ""
        if val:
            entry[key] = val
    tag_filters = cfg.get("tag_filters", [])
    if tag_filters and isinstance(tag_filters, list):
        entry["tag_filters"] = tag_filters
    notes_path = entry.get("notes_path", "")
    if notes_path:
        ptos._safe_path(notes_path)
    existing = _load_queries_toml()
    entry = _preserve_unknown(_lookup_entry(existing, "project", name), entry)
    _write_queries_toml_key(f"project.{name}", entry)
    if notes_path:
        _ensure_project_notes_hub(notes_path, label)
    return {"ok": True, "name": name}


def _ensure_project_notes_hub(notes_path, label):
    """Create a project's notes folder and index.md hub file if they don't
    already exist. Idempotent + non-destructive: never overwrites an
    existing index.md. Non-interactive (server-side): resolves the nearest
    folder template automatically instead of prompting."""
    full_dir = ptos._safe_path(notes_path)
    os.makedirs(full_dir, exist_ok=True)
    index_rel = os.path.join(notes_path, "index.md").replace("\\", "/")
    full_index = ptos._safe_path(index_rel)
    with ptos.file_lock(full_index):
        if os.path.exists(full_index):
            return
        tpl = ptos.resolve_new_file_template(notes_path)
        if tpl and tpl.get("source") == "local":
            content = tpl.get("content", "")
        elif tpl and tpl.get("parent"):
            content = tpl["parent"].get("content", "")
        else:
            content = ptos._load_starter("project_note") or f"# {label}\n\n"
        today = dt.date.today().isoformat()
        content = content.replace("{{ project name }}", label).replace("{{ date }}", today)
        with ptos.AtomicWrite(full_index, "notes") as w:
            w.stream.write(content.encode("utf-8"))


@_locked_queries
def delete_project(name):
    """Remove a single ["project.NAME"] entry from queries.toml. Atomic write."""
    name = _validate_name(name)
    existing = _load_queries_toml()
    if not _has_entry(existing, "project", name):
        raise PTOSError(f"Project '{name}' not found")
    _remove_entry(existing, "project", name)
    _write_queries(existing)
    return {"ok": True, "name": name}
    _write_queries_toml_key(f"project.{name}", None)
    return {"ok": True, "name": name}


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Query TOML management (full write â€” RETIRED, use scoped functions above)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

@_locked_queries
def save_queries_full(raw_queries, raw_metrics, raw_dashboards, raw_aliases=None, raw_due=None, raw_boards=None, raw_habits=None, raw_calendars=None, raw_thresholds=None, raw_projects=None):
    """Build and write queries.toml using tomli-w with atomic write.

    Merge-based: reads existing TOML first. Sections where the parameter is None
    are preserved from the existing file (no data loss on partial saves). Sections
    where the parameter is provided are rebuilt from the caller's data. Unknown
    fields within each entry are preserved from the existing TOML.

    raw_queries:    {name: {where, time, group, search, sort, sum, folder}}
    raw_metrics:    {name: {kind, base, base2, derived, unit_field, unit_weights, time, ..., folder}}
    raw_dashboards: {name: {metrics: [...], folder}}
    raw_aliases:    {name: {alias: target}}   (optional, None = preserve existing)
    raw_due:        {config_name: {type, key, sort_by, days, exclude_results}} (optional, None = preserve existing)
    raw_boards:     {name: {columns, set_field, time_window, limit, card_title_fields, match_field, rollup_field, rollup_op, folder}} (optional, None = preserve existing); columns items are type strings or {label, where, set?} dicts
    raw_habits:     {name: {filters, weeks, toggleable, folder}}  (optional, None = preserve existing)
    raw_calendars:  {name: {filters, time_window, folder}}  (optional, None = preserve existing)
    raw_thresholds: {name: {metric, agg, sum_field, value, direction, time, unit, folder}}  (optional, None = preserve existing)
    raw_projects:   {name: {label, todo_project, tag_filters, board, notes_path}}  (optional, None = preserve existing)

    Raises:
        PTOSError on invalid names or write failure.
    """
    import tomli_w
    import tomllib

    if raw_aliases is None:
        raw_aliases = {}

    # Read existing TOML for merge-based writes
    existing = {}
    if os.path.exists(ptos.QUERIES_PATH):
        try:
            with open(ptos.QUERIES_PATH, "rb") as f:
                existing = tomllib.load(f)
        except Exception:
            existing = {}

    def _clean_bare_name(n):
        if n.startswith("board."):
            return n[6:]
        if n.startswith("calendar."):
            return n[9:]
        if n.startswith("threshold."):
            return n[10:]
        return n

    def _is_config_key(n):
        return any(n.startswith(p) for p in ("board.", "habit.", "calendar.", "due.", "threshold.", "todo."))

    def _merge_entry(existing_entry, new_entry):
        """Merge new_entry on top of existing_entry, preserving unknown keys."""
        if not isinstance(existing_entry, dict):
            return new_entry
        merged = dict(existing_entry)
        merged.update(new_entry)
        return merged

    all_names = [n for n in (list(raw_queries) + list(raw_metrics)
                             + list(raw_dashboards) + list(raw_aliases))
                 if not _is_config_key(n)]
    board_names = list(raw_boards or {})
    calendar_names = list(raw_calendars or {})
    threshold_names = list(raw_thresholds or {})
    # Every config section name becomes part of a dotted key in queries.toml and
    # is passed back through URLs and CLI flags, so habits, projects, and due
    # views hold the same single-token rule as the sections above.
    habit_names = list(raw_habits or {})
    project_names = list(raw_projects or {})
    due_names = list(raw_due or {})
    for n in (all_names + board_names + calendar_names + threshold_names
              + habit_names + project_names + due_names):
        bare = _clean_bare_name(n)
        if not ptos.is_valid_name(bare):
            raise PTOSError(
                "Invalid name '%s' â€” use lowercase letters, numbers, underscores"
                % n)

    data = {}

    # â”€â”€ Queries â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    for name, q in raw_queries.items():
        if _is_config_key(name):
            continue
        entry = {}
        if q.get("where", "").strip():
            entry["where"] = q["where"].strip()
        entry["time"] = q.get("time", "tm")
        group = q.get("group")
        if group:
            entry["group"] = group if isinstance(group, list) else [group.strip()]
        if q.get("sort"):
            entry["sort"] = q["sort"] if isinstance(q["sort"], str) else str(q["sort"])
        if q.get("search"):
            entry["search"] = q["search"] if isinstance(q["search"], str) else str(q["search"])
        if q.get("sum"):
            entry["sum"] = True
        if q.get("folder"):
            entry["folder"] = q["folder"].strip()
        owned = _apply_chart_keys(entry, q)
        # preserve unknown query fields from existing, minus form-owned keys
        # the form deliberately cleared
        existing_q = existing.get(name, {})
        if isinstance(existing_q, dict):
            for ek, ev in existing_q.items():
                if ek not in entry and ek not in owned:
                    entry[ek] = ev
        data[name] = entry

    # â”€â”€ Metrics â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    metrics = {}
    for name, m in raw_metrics.items():
        entry = {}
        kind = m.get("kind", "avg")
        base = m.get("base", "").strip()
        base2 = m.get("base2", "").strip()
        derived = m.get("derived", "").strip()
        unit_field = m.get("unit_field", "").strip()
        unit_weights = m.get("unit_weights") or {}

        if derived:
            entry["derived"] = derived
        elif kind == "ratio" and base and base2:
            entry["ratio"] = [base, base2]
        elif kind in ("avg", "sum", "max", "min") and base:
            entry[kind] = base

        if kind == "avg" and unit_field:
            entry["unit_field"] = unit_field
        if kind == "avg" and unit_weights:
            entry["unit_weights"] = unit_weights

        if m.get("folder"):
            entry["folder"] = m["folder"].strip()

        for k, v in (m.get("_raw") or {}).items():
            entry[k] = v

        if m.get("time"):
            entry["time"] = m["time"]

        # preserve unknown metric fields from existing
        existing_m = (existing.get("metrics") or {}).get(name, {})
        if isinstance(existing_m, dict):
            for ek, ev in existing_m.items():
                if ek not in entry:
                    entry[ek] = ev
        metrics[name] = entry
    if metrics:
        data["metrics"] = metrics

    # â”€â”€ Dashboards â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    dashboards = {}
    for name, db in raw_dashboards.items():
        entry = {}
        items = db.get("metrics", [])
        if items:
            entry["metrics"] = items
        groups = db.get("groups")
        if isinstance(groups, dict) and groups:
            clean_groups = {}
            for gname, gitems in groups.items():
                if isinstance(gitems, str):
                    gitems = [gitems]
                items = [str(i) for i in gitems if str(i)]
                if gname.strip() and items:
                    clean_groups[gname.strip()] = items
            if clean_groups:
                entry["groups"] = clean_groups
        unlabel = (db.get("ungrouped_label") or "").strip()
        if unlabel:
            entry["ungrouped_label"] = unlabel
        if db.get("folder"):
            entry["folder"] = db["folder"].strip()
        # preserve unknown dashboard fields from existing
        existing_db = (existing.get("dashboards") or {}).get(name, {})
        if isinstance(existing_db, dict):
            for ek, ev in existing_db.items():
                if ek not in entry:
                    entry[ek] = ev
        dashboards[name] = entry
    if dashboards:
        data["dashboards"] = dashboards

    # â”€â”€ Aliases â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    for name, a in (raw_aliases or {}).items():
        if _is_config_key(name):
            continue
        alias = a.get("alias", "").strip()
        if alias:
            data[name] = {"alias": alias}

    # â”€â”€ Due configs â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if raw_due is not None:
        for due_name, due_cfg in raw_due.items():
            if not due_cfg or not isinstance(due_cfg, dict):
                continue
            entry = {}
            if due_cfg.get("type"):
                entry["type"] = due_cfg["type"]
            if due_cfg.get("key"):
                entry["key"] = due_cfg["key"]
            if due_cfg.get("sort_by"):
                entry["sort_by"] = due_cfg["sort_by"]
            if due_cfg.get("days"):
                entry["days"] = due_cfg["days"]
            if due_cfg.get("exclude_results") and isinstance(due_cfg["exclude_results"], list):
                entry["exclude_results"] = due_cfg["exclude_results"]
            # preserve unknown due fields from existing
            existing_due = {k[4:]: v for k, v in existing.items() if k.startswith("due.") and isinstance(v, dict)}.get(due_name, {})
            if isinstance(existing_due, dict):
                for ek, ev in existing_due.items():
                    if ek not in entry:
                        entry[ek] = ev
            data[f"due.{due_name}"] = entry
    else:
        # preserve existing due configs
        for k, v in existing.items():
            if k.startswith("due.") and isinstance(v, dict):
                data[k] = v

    # â”€â”€ Boards â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if raw_boards is not None:
        schema = ptos.get_schema()
        for name, board_cfg in raw_boards.items():
            bare = _clean_bare_name(name)
            cols = board_cfg.get("columns", [])
            if not cols or not isinstance(cols, list):
                raise PTOSError(f"Board '{name}' must have a non-empty columns list")
            set_field = board_cfg.get("set_field")
            if set_field and isinstance(set_field, str):
                set_field = set_field.strip() or None
            _normalize_board_lanes(cols, set_field, None)
            entry = {"columns": cols}
            if set_field:
                entry["set_field"] = set_field
            if board_cfg.get("time_window"):
                entry["time_window"] = board_cfg["time_window"]
            if board_cfg.get("limit"):
                entry["limit"] = int(board_cfg["limit"])
            raw_ctf = board_cfg.get("card_title_fields")
            if raw_ctf:
                entry["card_title_fields"] = raw_ctf
            match_field = board_cfg.get("match_field")
            if match_field and isinstance(match_field, str) and match_field.strip():
                entry["match_field"] = match_field.strip()
            stamp_field = board_cfg.get("stamp_field")
            if stamp_field and isinstance(stamp_field, str) and stamp_field.strip():
                entry["stamp_field"] = stamp_field.strip()
            rollup_field = board_cfg.get("rollup_field")
            if rollup_field:
                fmeta = schema.get("fields", {}).get(rollup_field, {})
                if not fmeta.get("aggregatable"):
                    raise PTOSError(
                        f"Board '{name}': rollup_field '{rollup_field}' is not aggregatable in schema")
                lanes = _normalize_board_lanes(cols, set_field, None)
                types_used = sorted({t for l in lanes for t in l["types"]})
                if types_used:
                    present = [t for t in types_used
                               if rollup_field in ptos.filter_fields_for_type(t, schema)]
                    if not present:
                        raise PTOSError(
                            f"Board '{name}': rollup_field '{rollup_field}' does not apply to any column type")
                entry["rollup_field"] = rollup_field
                entry["rollup_op"] = board_cfg.get("rollup_op", "count")
            if board_cfg.get("folder"):
                entry["folder"] = board_cfg["folder"].strip()
            # preserve unknown board fields from existing
            existing_board = existing.get(f"board.{bare}", {})
            if isinstance(existing_board, dict):
                for ek, ev in existing_board.items():
                    if ek not in entry:
                        entry[ek] = ev
            data[f"board.{bare}"] = entry
    else:
        # preserve existing board configs
        for k, v in existing.items():
            if k.startswith("board.") and isinstance(v, dict):
                data[k] = v

    # â”€â”€ Habits â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if raw_habits is not None:
        for name, habit_cfg in raw_habits.items():
            bare = _clean_bare_name(name)
            hfilters = habit_cfg.get("filters", [])
            if not hfilters or not isinstance(hfilters, list):
                raise PTOSError(f"Habit '{name}' must have a non-empty filters list")
            entry = {"filters": hfilters}
            if habit_cfg.get("weeks"):
                entry["weeks"] = int(habit_cfg["weeks"])
            if "toggleable" in habit_cfg:
                entry["toggleable"] = bool(habit_cfg["toggleable"])
            if habit_cfg.get("folder"):
                entry["folder"] = habit_cfg["folder"].strip()
            # preserve unknown habit fields from existing
            existing_habit = existing.get(f"habit.{bare}", {})
            if isinstance(existing_habit, dict):
                for ek, ev in existing_habit.items():
                    if ek not in entry:
                        entry[ek] = ev
            data[f"habit.{bare}"] = entry
    else:
        # preserve existing habit configs
        for k, v in existing.items():
            if k.startswith("habit.") and isinstance(v, dict):
                data[k] = v

    # â”€â”€ Calendars â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if raw_calendars is not None:
        for name, cal_cfg in raw_calendars.items():
            bare = _clean_bare_name(name)
            cfilters = cal_cfg.get("filters", [])
            if not cfilters or not isinstance(cfilters, list):
                raise PTOSError(f"Calendar '{name}' must have a non-empty filters list")
            entry = {"filters": cfilters}
            if cal_cfg.get("time_window"):
                entry["time_window"] = cal_cfg["time_window"]
            if cal_cfg.get("folder"):
                entry["folder"] = cal_cfg["folder"].strip()
            df = cal_cfg.get("display_fields")
            if isinstance(df, list):
                df = [str(f).strip() for f in df if str(f).strip()]
                if df:
                    entry["display_fields"] = df
            # preserve unknown calendar fields from existing
            existing_cal = existing.get(f"calendar.{bare}", {})
            if isinstance(existing_cal, dict):
                for ek, ev in existing_cal.items():
                    if ek not in entry:
                        entry[ek] = ev
            data[f"calendar.{bare}"] = entry
    else:
        # preserve existing calendar configs
        for k, v in existing.items():
            if k.startswith("calendar.") and isinstance(v, dict):
                data[k] = v

    # â”€â”€ Thresholds â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if raw_thresholds is not None:
        for name, thr_cfg in raw_thresholds.items():
            bare = _clean_bare_name(name)
            if not thr_cfg.get("metric", "").strip():
                raise PTOSError(f"Threshold '{name}' must have a metric")
            entry = {"metric": thr_cfg["metric"].strip()}
            if thr_cfg.get("agg", "").strip():
                entry["agg"] = thr_cfg["agg"].strip()
            if thr_cfg.get("sum_field", "").strip():
                entry["sum_field"] = thr_cfg["sum_field"].strip()
            raw_val = thr_cfg.get("value", "")
            if isinstance(raw_val, (int, float)):
                entry["value"] = raw_val
            elif isinstance(raw_val, str) and raw_val.strip():
                entry["value"] = raw_val.strip()
            entry["direction"] = thr_cfg.get("direction", "max")
            if thr_cfg.get("time", "").strip():
                entry["time"] = thr_cfg["time"].strip()
            if thr_cfg.get("folder"):
                entry["folder"] = thr_cfg["folder"].strip()
            # preserve unknown threshold fields from existing
            existing_thr = existing.get(f"threshold.{bare}", {})
            if isinstance(existing_thr, dict):
                for ek, ev in existing_thr.items():
                    if ek not in entry:
                        entry[ek] = ev
            data[f"threshold.{bare}"] = entry
    else:
        # preserve existing threshold configs
        for k, v in existing.items():
            if k.startswith("threshold.") and isinstance(v, dict):
                data[k] = v

    # â”€â”€ Projects â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if raw_projects is not None:
        for name, proj_cfg in raw_projects.items():
            bare = _clean_bare_name(name)
            label = proj_cfg.get("label", "").strip()
            if not label:
                raise PTOSError(f"Project '{name}' must have a label")
            entry = {"label": label}
            for key in ("todo_project", "board", "notes_path"):
                val = proj_cfg.get(key, "").strip() if isinstance(proj_cfg.get(key), str) else ""
                if val:
                    entry[key] = val
            tag_filters = proj_cfg.get("tag_filters", [])
            if tag_filters and isinstance(tag_filters, list):
                entry["tag_filters"] = tag_filters
            existing_proj = existing.get(f"project.{bare}", {})
            if isinstance(existing_proj, dict):
                for ek, ev in existing_proj.items():
                    if ek not in entry:
                        entry[ek] = ev
            data[f"project.{bare}"] = entry
    else:
        # preserve existing project configs
        for k, v in existing.items():
            if k.startswith("project.") and isinstance(v, dict):
                data[k] = v

    # preserve saved todo views (no SaveAll path owns them yet)
    for k, v in existing.items():
        if k.startswith("todo.") and isinstance(v, dict):
            data[k] = v

    with ptos.AtomicWrite(ptos.QUERIES_PATH, "queries") as w:
        tomli_w.dump(data, w.stream)


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Display helpers
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def fmt_date(date_obj):
    """Format date object according to configured format.

    Supports presets: indian (dd/mm/yyyy), us (mm/dd/yyyy),
    eu (dd.mm.yyyy), readable (15 Apr 2026), iso (yyyy-mm-dd),
    or custom strftime pattern.
    """
    import datetime as dt
    fmt = ptos.date_format()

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


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Lint (service layer wrappers)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def lint_all():
    """Lint all records and return structured data.

    Returns:
        dict: Lint results including errors, warnings, quality warnings, and counts.
    """
    return ptos.lint_all_records()


def validate_content(content):
    """Validate raw log file content.

    Args:
        content: String content of a log file.

    Returns:
        dict: Validation results with errors list.
    """
    errors = []
    for lineno, raw_line in enumerate(content.split("\n"), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            d, kv, note = ptos.parse_line(line)
        except Exception:
            errors.append({
                "line": line,
                "problems": ["cannot parse line"],
                "lineno": lineno
            })
            continue

        line_errors = []
        if d == dt.date.min:
            line_errors.append("missing or malformed date")
        if "type" not in kv:
            line_errors.append("missing type field")

        schema = ptos.get_schema()
        schema_problems = ptos.validate_record(schema, kv)
        line_errors.extend(schema_problems)

        if line_errors:
            errors.append({
                "line": line,
                "problems": line_errors,
                "lineno": lineno
            })

    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "errors": errors
    }


def lint_content_with_schema(content, schema_override=None):
    """Lint content against a specific schema (for schema builder preview).

    Args:
        content: String content to lint.
        schema_override: Optional schema dict to use instead of current schema.

    Returns:
        dict: Lint results with errors and quality warnings.
    """
    schema = schema_override if schema_override is not None else ptos.get_schema()
    errors = []
    warnings = []
    quality_warnings = []

    for lineno, raw_line in enumerate(content.split("\n"), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            d, kv, note = ptos.parse_line(line)
        except Exception:
            errors.append({
                "line": line,
                "problems": ["cannot parse line"],
                "lineno": lineno
            })
            continue

        line_errors = []
        line_quality = []

        if d == dt.date.min:
            line_errors.append("missing or malformed date")
        if "type" not in kv:
            line_errors.append("missing type field")
        if "tag" not in kv:
            line_quality.append("no tag")
        if not note or not note.strip():
            line_quality.append("no note")

        schema_problems = ptos.validate_record(schema, kv)
        line_errors.extend(schema_problems)

        if line_errors:
            errors.append({
                "line": line,
                "problems": line_errors,
                "lineno": lineno
            })

        if line_quality:
            quality_warnings.append({
                "line": line,
                "problems": line_quality,
                "lineno": lineno
            })

    return {
        "clean": len(errors) == 0 and len(quality_warnings) == 0,
        "error_count": len(errors),
        "quality_warning_count": len(quality_warnings),
        "errors": errors,
        "quality_warnings": quality_warnings,
    }


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Engine wrapper functions (for web layer)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def resolve_options(schema, type_schema, field):
    """Get options for a field from schema."""
    return ptos.resolve_options(schema, type_schema, field)


def resolve_options_for_value(type_schema, field, parent_value):
    """Get options for a field based on parent field value."""
    return ptos.resolve_options_for_value(type_schema, field, parent_value)


def resolve_tags(schema, type_schema, record):
    """Get available tags for a record based on current field values."""
    return ptos.resolve_tags(schema, type_schema, record)


def get_tag_context(rtype, record):
    """Get tag field names and their parent values for a record type.

    Returns a list of dicts with tag_field name and current parent_value.
    """
    try:
        schema = ptos.get_schema()
        type_schema = schema.get("type", {}).get(rtype, {})
        tag_section = type_schema.get("tags", {})

        result = []
        for tag_field, trigger in tag_section.items():
            parent_value = record.get(tag_field, "")
            if parent_value:
                result.append({
                    "tag_field": tag_field,
                    "parent_value": parent_value
                })

        return result
    except Exception as e:
        return []


def add_field_option(type_name, field_name, new_option, option_source,
                    parent_field="", parent_value="", shared_key=""):
    """Add a new option to schema.toml."""
    result = ptos.add_field_option(type_name, field_name, new_option, option_source,
                                   parent_field, parent_value, shared_key)
    if isinstance(result, dict) and result.get("success"):
        _emit_changed("config")
    return result


def add_global_field_option(field_name, new_option):
    """Add a new option to a global field in schema.toml."""
    result = ptos.add_global_field_option(field_name, new_option)
    if isinstance(result, dict) and result.get("success"):
        _emit_changed("config")
    return result


def add_tag_option(rtype, tag_field, parent_value, new_tag):
    """Add a new tag option to schema.toml.

    Args:
        rtype: Record type (e.g., 'expense', 'income')
        tag_field: The tag field name (e.g., 'category', 'source')
        parent_value: The parent value this tag belongs to (e.g., 'food', 'salary')
        new_tag: The new tag option to add

    Returns:
        dict: Result with success boolean and optional error message.
    """
    try:
        schema = ptos.get_schema()
        type_schema = schema.get("type", {}).get(rtype, {})
        tag_section = type_schema.get("tags", {})

        if tag_field not in tag_section:
            return {"success": False, "error": f"No tags section for {tag_field}"}

        tag_options = tag_section.get(tag_field, {}).get("options", {})
        if not isinstance(tag_options, dict):
            return {"success": False, "error": f"Tags for {tag_field} not parent-dependent"}

        if parent_value not in tag_options:
            return {"success": False, "error": f"Parent value '{parent_value}' not found in {tag_field} tags"}

        new_tag = ptos.normalize_field_value(new_tag)
        if not new_tag:
            return {"success": False, "error": "Empty tag"}

        if new_tag in tag_options.get(parent_value, []):
            return {"success": True, "message": f"Tag '{new_tag}' already exists"}

        tag_options[parent_value].append(new_tag)
        tag_options[parent_value] = sorted(tag_options[parent_value])

        # Save schema (handles backup + atomic write + cache invalidation)
        ptos._save_schema(schema)
        _emit_changed("config")

        return {"success": True, "message": f"Added '{new_tag}' to {tag_field}.{parent_value}"}
    except Exception as e:
        raise PTOSError(str(e))


def validate_record(schema, record):
    """Validate a record against schema. Returns list of problems."""
    try:
        return ptos.validate_record(schema, record)
    except Exception as e:
        raise PTOSError(str(e))


def build_record_line(date, record, note=None):
    """Build a record line string from date, record dict, and optional note."""
    try:
        return ptos.build_record_line(date, record, note)
    except Exception as e:
        raise PTOSError(str(e))

def get_global_fields(schema):
    """Get list of global optional field names."""
    return ptos.get_global_fields(schema)


def get_log_files():
    """Get list of record log files."""
    return ptos.get_log_files()


def safe_parse_line(line):
    """Safely parse a record line. Returns (date, kv_dict, note) or None."""
    return ptos.safe_parse_line(line)


def non_dimension_fields():
    """Get list of non-dimension field names."""
    return ptos.non_dimension_fields()


def get_today_journal():
    """Get path to today's journal template."""
    return ptos.get_today_journal()


def _journal_full(date_str):
    """Validated absolute path for a journal date (no writes)."""
    date = ptos.parse_journal_date(date_str).isoformat()
    full = os.path.join(ptos.JOURNAL_DIR, date[:4], date[5:7], f"{date}.md")
    if not ptos._path_within(full, ptos.JOURNAL_DIR):
        raise PTOSError(f"Invalid journal date: {date_str!r}")
    return date, full


def save_journal(date_str, content, base_rev=None, force=False):
    """Save journal content for a given date; returns {"rev": ...}.

    base_rev enables the same optimistic concurrency as note saves â€” a
    stale rev raises NoteConflictError (web: HTTP 409) instead of
    overwriting, unless force is set."""
    date, full = _journal_full(date_str)
    month_dir = os.path.dirname(full)
    os.makedirs(month_dir, exist_ok=True)
    return _save_text_locked(full, content, base_rev, force)


def save_journal_copy(date_str, content):
    """Write the journal conflict-copy beside the entry, under a
    server-generated name (the date is validated; only the clock-derived
    suffix varies). Returns {"rev", "filename"}."""
    date, full = _journal_full(date_str)
    stamp = dt.datetime.now().strftime("%H%M")
    month_dir = os.path.dirname(full)
    os.makedirs(month_dir, exist_ok=True)
    copy_path = os.path.join(month_dir, f"{date} (my edits {stamp}).md")
    if not ptos._path_within(copy_path, ptos.JOURNAL_DIR):
        raise PTOSError(f"Invalid journal date: {date_str!r}")
    result = _save_text_locked(copy_path, content)
    result["filename"] = os.path.basename(copy_path)
    return result


def journal_rev(date_str):
    """Current rev token for a journal date ('absent' when the file is
    missing)."""
    _, full = _journal_full(date_str)
    if not os.path.isfile(full):
        return "absent"
    with open(full, "rb") as f:
        return ptos.note_rev(f.read())


def delete_journal(date_str, base_rev=None):
    """Delete a journal file. Cleans empty year/month dirs. When base_rev
    is given, a stale rev raises NoteConflictError instead of deleting."""
    date, full = _journal_full(date_str)
    if not os.path.isfile(full):
        raise FileNotFoundError(f"Journal not found: {date_str}")
    if base_rev is not None:
        with ptos.file_lock(full):
            if not os.path.isfile(full):
                raise FileNotFoundError(f"Journal not found: {date_str}")
            with open(full, "rb") as f:
                cur_rev = ptos.note_rev(f.read())
            if base_rev != cur_rev:
                raise NoteConflictError(
                    "This journal entry changed elsewhere", rev=cur_rev)
            ptos.delete_journal(date)
            return {"ok": True}
    ptos.delete_journal(date)
    return {"ok": True}


def svc_list_dir(rel_path=""):
    return ptos.list_dir(rel_path)


def svc_create_folder(rel_path, name):
    ptos.create_folder(rel_path, name)
    _emit_changed("notes")


def _area_raw_template():
    """Return starter_area.md exactly as shipped (placeholders intact)."""
    starter_dir = os.path.join(os.path.dirname(__file__), "starters")
    area_path = os.path.join(starter_dir, "starter_area.md")
    if not os.path.isfile(area_path):
        raise PTOSError("Area page template not found")
    with open(area_path, encoding="utf-8") as f:
        return f.read()


def _area_page_content(area):
    """Return starter_area.md with the area placeholders filled in."""
    content = _area_raw_template()
    return content.replace("{{AREA}}", area).replace(
        "{{AREA_TITLE}}", _area_title(area))


def _ensure_areas_template():
    """Create notes/Areas/template.md once; never overwrite a user edit."""
    full = os.path.join(ptos.NOTES_DIR, AREAS_DIR, "template.md")
    if os.path.isfile(full):
        return False
    ptos.create_file(AREAS_DIR, "template.md", _area_raw_template())
    return True


def _ensure_area_home(folder_rel_path, content):
    """Write Home.md in an area folder unless it already exists."""
    home_full = os.path.join(ptos.NOTES_DIR, folder_rel_path, "Home.md")
    if os.path.exists(home_full):
        return False
    ptos.create_file(folder_rel_path, "Home", content)
    return True


def _fill_area_placeholders(rel_path, name, content):
    """Fill area placeholders for a note created under Areas/<slug>/.

    Nested subfolders use the first segment under Areas as the area, and a
    folder-local template.md is left untouched so it can be authored
    literally (it still overrides Areas/template.md, the normal rule).
    """
    if not content or "{{AREA" not in content:
        return content
    base = name[:-3] if name.endswith(".md") else name
    if base == "template":
        return content
    parts = [p for p in rel_path.replace("\\", "/").split("/") if p]
    if len(parts) < 2 or parts[0] != AREAS_DIR:
        return content
    try:
        slug = _area_slug(parts[1])
    except PTOSError:
        return content
    if not slug:
        return content
    return content.replace("{{AREA}}", slug).replace(
        "{{AREA_TITLE}}", _area_title(slug))


def _repair_area_folder_refs(old_rel, new_rel):
    """Retarget favorites, home page and project notes paths after a move."""
    try:
        update_favorites_after_rename(old_rel, new_rel, True)
    except Exception:
        log.exception("Favorites not updated after area move: %s", old_rel)
    try:
        _update_project_notes_path_after_rename(old_rel, new_rel)
    except Exception:
        log.exception("Project paths not updated after area move: %s", old_rel)
    try:
        _update_home_page_after_rename(old_rel, new_rel, True)
    except Exception:
        log.exception("Home page not updated after area move: %s", old_rel)


def svc_migrate_area_folders(areas=None):
    """Move legacy notes/<area>/ folders with a Home.md into notes/Areas/.

    Everything inside moves, including a folder-local template.md (it keeps
    overriding Areas/template.md, per the normal inheritance rule). A folder
    is left alone when it has no Home.md (it was never an area page) or when
    Areas/<area> already exists. Returns the moved rel paths.
    """
    names = list(areas) if areas is not None else []
    if areas is None:
        try:
            names = get_todo_areas_with_fallback()
        except Exception:
            names = []
    moved = []
    for area in names:
        try:
            slug = _area_slug(area)
        except PTOSError:
            continue
        if not slug:
            continue
        src_rel = slug
        dst_rel = f"{AREAS_DIR}/{slug}"
        src_full = os.path.join(ptos.NOTES_DIR, src_rel)
        dst_full = os.path.join(ptos.NOTES_DIR, dst_rel)
        if not os.path.isdir(src_full) or os.path.isdir(dst_full):
            continue
        if not os.path.isfile(os.path.join(src_full, "Home.md")):
            continue
        try:
            os.makedirs(os.path.dirname(dst_full), exist_ok=True)
            with ptos.file_lock(dst_full):
                if os.path.isdir(dst_full):
                    continue
                ptos.rename_with_retry(src_full, dst_full)
        except Exception:
            log.exception("Area folder migration failed for %s", src_rel)
            continue
        moved.append(dst_rel)
        _repair_area_folder_refs(src_rel, dst_rel)
        _emit_changed("notes")
    if moved:
        try:
            _ensure_areas_template()
        except Exception:
            log.exception("Failed to seed %s/template.md", AREAS_DIR)
    return moved


def _migrate_area_folder(slug):
    try:
        svc_migrate_area_folders([slug])
    except Exception:
        log.exception("Area folder migration failed for %s", slug)


def svc_create_area_page(area):
    """Create (or reuse) notes/Areas/<slug>/Home.md, without overwriting."""
    slug = _area_slug(area)
    if not slug:
        raise PTOSError("`area` is required")
    _migrate_area_folder(slug)
    template_created = _ensure_areas_template()
    folder_rel = f"{AREAS_DIR}/{slug}"
    created = _ensure_area_home(folder_rel, _area_page_content(slug))
    if created or template_created:
        _emit_changed("notes")
    return {"rel_path": f"{folder_rel}/Home.md", "created": created}


def svc_create_file(rel_path, name, content):
    content = _fill_area_placeholders(rel_path, name, content)
    ptos.create_file(rel_path, name, content)
    _emit_changed("notes")


def svc_rename(rel_path, new_name):
    """Rename a note or folder, then retarget favorites (and any project
    notes_path) that pointed at it. The rename is never undone: if a
    follow-up config update fails, the rename stands and the caller
    gets a warning. Returns {rel_path, favorites_updated, warning}."""
    full = ptos._safe_path(rel_path)
    was_folder = os.path.isdir(full)
    new_rel = ptos.rename_note(rel_path, new_name)
    _emit_changed("notes")
    favorites_updated = 0
    warning = None
    try:
        favorites_updated = update_favorites_after_rename(
            rel_path, new_rel, was_folder)
        if was_folder:
            _update_project_notes_path_after_rename(rel_path, new_rel)
    except Exception as e:
        log.exception("Rename succeeded but favorites update failed: %s", e)
        warning = "Renamed, but favorites could not be updated"
    try:
        _update_home_page_after_rename(rel_path, new_rel, was_folder)
    except Exception as e:
        log.exception("Rename succeeded but home page update failed: %s", e)
        warning = (warning
                   or "Renamed, but the home page setting could not be "
                      "updated")
    return {"rel_path": new_rel, "favorites_updated": favorites_updated,
            "warning": warning}


def svc_delete(rel_path):
    ptos.delete_note_entry(rel_path)
    try:
        _clear_home_if_deleted(rel_path)
    except Exception:
        log.exception("Note deleted but home page setting could not be "
                      "cleared")
    _emit_changed("notes")


def svc_ensure_note_id(rel_path):
    """Generate and persist an id for a note if it doesn't have one.
    Returns the id string."""
    nid = ptos.ensure_note_id(rel_path)
    _emit_changed("notes")
    return nid


def check_note_delete_links(rel_path):
    """Check if a note (or folder of notes) has incoming backlinks.
    Returns a dict with ok=True if safe, or ok=False with warning details."""
    full = ptos._safe_path(rel_path)
    notes_to_check = []
    if os.path.isdir(full):
        for root, _, files in os.walk(full):
            for fname in files:
                if fname == "template.md" or not fname.endswith(".md"):
                    continue
                fpath = os.path.join(root, fname)
                nid = ptos.note_id_of(fpath)
                if nid:
                    bl = get_backlinks(f"note:{nid}")
                    if bl:
                        rel = os.path.relpath(fpath, ptos.NOTES_DIR).replace("\\", "/")
                        notes_to_check.append({"path": rel, "id": nid, "backlinks": bl})
    else:
        nid = ptos.note_id_of(full)
        if nid:
            bl = get_backlinks(f"note:{nid}")
            if bl:
                notes_to_check.append({"path": rel_path, "id": nid, "backlinks": bl})
    if notes_to_check:
        total = sum(len(n["backlinks"]) for n in notes_to_check)
        return {"ok": False, "warning": f"{total} incoming link(s) to {len(notes_to_check)} note(s)", "notes": notes_to_check}
    return {"ok": True}


def svc_read_file(rel_path):
    """Read a note. Returns None when absent, else {"content", "rev"}.

    The file is read once as bytes so the returned rev always describes
    exactly the content returned; line breaks are normalized to \\n the
    way the old text-mode read did, so editors see unchanged text."""
    full = ptos._safe_path(rel_path)
    if not os.path.isfile(full):
        return None
    with open(full, "rb") as f:
        raw = f.read()
    content = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return {"content": content, "rev": ptos.note_rev(raw)}


def _same_text(raw, new):
    """Byte equality modulo line endings.

    svc_read_file normalizes CRLF/CR to LF, so a CRLF file loaded into an
    editor and saved back unchanged would never match its own bytes â€”
    the identical-content rescue must compare the text, not the encoding."""
    if raw == new:
        return True
    return (raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            == new.replace(b"\r\n", b"\n").replace(b"\r", b"\n"))


def _save_text_locked(full, content, base_rev=None, force=False, prepare=None):
    """Locked byte-atomic text save shared by notes and journals.

    Returns {"rev": <new version token>}. base_rev enables optimistic
    concurrency: when it no longer matches the file (another tab, a synced
    device, or an id insertion) a NoteConflictError carrying the current rev
    is raised instead of overwriting â€” unless force is set. A save whose
    bytes already equal the file succeeds without rewriting. prepare(raw,
    content) may rewrite the outgoing content from the on-disk bytes (the
    notes id-prefix rule); None keeps content verbatim. Missing base_rev
    (CLI, older clients) writes as before â€” still locked and atomic."""
    with ptos.file_lock(full):
        exists = os.path.isfile(full)
        raw = b""
        if exists:
            with open(full, "rb") as f:
                raw = f.read()
        cur_rev = ptos.note_rev(raw) if exists else "absent"
        if base_rev is not None and not force and base_rev != cur_rev:
            if exists and _same_text(raw, content.encode("utf-8")):
                return {"rev": cur_rev}
            raise NoteConflictError("This note changed elsewhere", rev=cur_rev)
        if prepare is not None:
            content = prepare(raw, content)
        with ptos.AtomicWrite(full) as w:
            w.stream.write(content.encode("utf-8"))
        with open(full, "rb") as f:
            new_raw = f.read()
        return {"rev": ptos.note_rev(new_raw)}


def svc_save_file(rel_path, content, base_rev=None, force=False):
    """Atomically save a note; returns {"rev": <new version token>}.

    base_rev enables optimistic concurrency (see _save_text_locked). The
    file's ptos-id first line is re-prepended whenever the incoming content
    dropped it, so an editor save can never lose the id. Missing base_rev
    (CLI, older clients) writes as before â€” still locked and atomic."""
    full = ptos._safe_path(rel_path)
    parent = os.path.dirname(full)
    if parent and not os.path.isdir(parent):
        raise FileNotFoundError(2, os.strerror(2), full)

    def _keep_id_prefix(raw, content):
        if not raw:
            return content
        prefix = ptos.note_id_prefix(raw[:200].decode("utf-8", "replace"))
        if prefix and not ptos.note_id_prefix(content):
            return prefix + "\n" + content
        return content

    result = _save_text_locked(full, content, base_rev, force,
                               prepare=_keep_id_prefix)
    _emit_changed("notes")
    return result


def svc_resolve_template(rel_path):
    return ptos.resolve_new_file_template(rel_path)


def svc_parent_template(rel_path):
    return ptos.find_parent_template(rel_path)


# â”€â”€ Workspace templates (templates/*.md) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
#
# The templates folder holds the starter content a new page can begin from
# (note, book, audiobook, youtube, journal, the four reviews, and any template
# the user adds). The notes popup and this editor both read the files directly
# so an edit takes effect on the next "New Page" without a restart.

def _template_stem(name):
    """Normalise a template name to a bare stem (never a path).

    Accepts "book" or "book.md"; rejects separators, control characters and
    Windows-illegal name characters via the engine's note-name rule."""
    raw = str(name or "").strip()
    if raw.lower().endswith(".md"):
        raw = raw[:-3]
    ptos._validate_name(raw)
    return raw


def template_full_path(name):
    """Absolute path of templates/<stem>.md. Raises PTOSError for a bad name."""
    stem = _template_stem(name)
    base = os.path.realpath(ptos.TEMPLATE_DIR)
    full = os.path.realpath(os.path.join(base, stem + ".md"))
    if os.path.dirname(full) != base:
        raise PTOSError("Template name cannot contain a path.")
    return full


def template_display_name(stem):
    """Human label for a template stem (weekly_review -> Weekly Review)."""
    return " ".join(str(stem).replace("_", " ").replace("-", " ").split()).title()


def _template_meta(stem, full, content):
    st = os.stat(full)
    return {
        "name": stem,
        "filename": stem + ".md",
        "label": template_display_name(stem),
        "size": st.st_size,
        "mtime": st.st_mtime,
        "modified": ptos.fmt_datetime(dt.datetime.fromtimestamp(st.st_mtime)),
        "content": content,
    }


def list_templates():
    """Every markdown template in the workspace templates folder, sorted.

    A hand-edited or synced-in unreadable file is skipped rather than taking
    the whole page down. Returns [] when the folder does not exist yet."""
    base = ptos.TEMPLATE_DIR
    if not os.path.isdir(base):
        return []
    items = []
    for fn in sorted(os.listdir(base)):
        if not fn.lower().endswith(".md"):
            continue
        full = os.path.join(base, fn)
        if not os.path.isfile(full):
            continue
        try:
            with open(full, encoding="utf-8") as f:
                content = f.read()
            items.append(_template_meta(fn[:-3], full, content))
        except OSError:
            continue
    return items


def get_template(name):
    """Read one template. Raises PTOSError when it does not exist."""
    full = template_full_path(name)
    if not os.path.isfile(full):
        raise PTOSError(f"Template not found: {_template_stem(name)}.md")
    with open(full, encoding="utf-8") as f:
        content = f.read()
    return _template_meta(_template_stem(name), full, content)


def _normalise_template_text(content):
    return str(content or "").replace("\r\n", "\n").replace("\r", "\n")


def save_template(name, content):
    """Atomically write templates/<stem>.md (create or overwrite).

    Line endings are normalised to LF and the write goes through the same
    lock + .bak + .tmp + rename path as every other data write."""
    full = template_full_path(name)
    text = _normalise_template_text(content)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with ptos.file_lock(full):
        with ptos.AtomicWrite(full) as w:
            w.stream.write(text.encode("utf-8"))
    return get_template(name)


def create_template(name, content=""):
    """Create a new template, refusing to overwrite an existing one."""
    full = template_full_path(name)
    if os.path.exists(full):
        raise PTOSError(f"Template already exists: {_template_stem(name)}.md")
    return save_template(name, content)


def delete_template(name):
    """Delete one template file (route/CLI layer owns the confirmation)."""
    full = template_full_path(name)
    if not os.path.isfile(full):
        raise PTOSError(f"Template not found: {_template_stem(name)}.md")
    with ptos.file_lock(full):
        os.remove(full)
    try:
        if os.path.exists(full + ".lock"):
            os.remove(full + ".lock")
    except OSError:
        pass


REVIEW_TEMPLATES = {
    "weekly": ("weekly_review", "Weekly Review", "week"),
    "monthly": ("monthly_review", "Monthly Review", "month"),
    "quarterly": ("quarterly_review", "Quarterly Review", "quarter"),
    "yearly": ("yearly_review", "Yearly Review", "year"),
}


def _review_template_content(name, context):
    """Resolve a review template: templates/<name>.md wins, else the starter.

    Deliberately not get_note_template(), which falls back to templates/note.md
    for a missing category â€” a review page must not inherit the generic note
    stub."""
    content = ""
    path = os.path.join(ptos.TEMPLATE_DIR, f"{name}.md")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            content = f.read()
    if not content:
        content = ptos._load_starter(name)
    for key, val in context.items():
        content = content.replace(f"{{{{{key}}}}}", str(val))
    return content


def get_review_templates(as_of=None):
    """The four review-page templates with their current period labels.

    Each kind resolves independently (a user's templates/monthly_review.md
    only overrides monthly), and every page name stays flat under
    notes/Reviews â€” the period token already carries the year."""
    day = as_of or ptos.today()
    iso_year, iso_week, _ = day.isocalendar()
    current = {
        "week": f"{iso_year}-W{iso_week:02d}",
        "month": f"{day.year}-{day.month:02d}",
        "quarter": f"{day.year}-Q{(day.month - 1) // 3 + 1}",
        "year": str(day.year),
    }
    kinds = {}
    for kind, (name, label, period) in REVIEW_TEMPLATES.items():
        context = {period: current[period], "date": day.isoformat()}
        kinds[kind] = {
            "label": label,
            "content": _review_template_content(name, context),
            "default_name": current[period],
        }
    return {
        "kinds": kinds,
        "current_week": current["week"],
        "current_month": current["month"],
        "current_quarter": current["quarter"],
        "current_year": current["year"],
    }


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Home page (the home note)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

HOME_DEFAULT_PAGE = "Home.md"
_HOME_PAGE_INVALID_LOGGED = False


def _home_page_raw():
    return (get_config().get("home") or {}).get("page")


def get_home_page():
    """Configured home note path.

    Returns the note path (default `Home.md` on a workspace that has
    never chosen one) or None when the setting has been cleared and
    the home page must fall back to the built-in default."""
    global _HOME_PAGE_INVALID_LOGGED
    raw = _home_page_raw()
    if raw is None:
        return HOME_DEFAULT_PAGE
    raw = str(raw).strip()
    if not raw:
        return None
    normalized = raw.replace("\\", "/")
    parts = normalized.split("/")
    valid = (not normalized.startswith("/")
             and not any(part in ("", ".", "..") for part in parts)
             and normalized.lower().endswith(".md")
             and not any(ord(ch) < 32 or ord(ch) == 127 for ch in normalized))
    if valid:
        try:
            ptos._safe_path(normalized)
        except Exception:
            valid = False
    if not valid:
        if not _HOME_PAGE_INVALID_LOGGED:
            log.warning("Ignoring invalid [home] page value; using built-in Home fallback")
            _HOME_PAGE_INVALID_LOGGED = True
        return None
    return normalized


def set_home_page(path):
    """Point [home] page at a note (str), or clear it (None/"").

    A cleared page never auto-recreates: / falls back to the built-in
    widgets until a note is picked again."""
    cfg = get_config()
    home = dict(cfg.get("home") or {})
    if path:
        home["page"] = str(path)
    else:
        home["page"] = ""
    cfg["home"] = home
    res = save_config(cfg)
    if not res.get("ok"):
        raise PTOSError(res.get("message") or "Could not update config.toml")
    return get_home_page()


def clear_home_page():
    return set_home_page("")


def build_home_note():
    """Default Home.md content (D2): a greeting heading, a time-window
    picker and fenced data widgets, sectioned like the built-in page.

    Gating mirrors the built-in default at generation time: the
    dashboard only when one exists, thresholds only when configured,
    quick-add only when frequent presets exist, quick-add-multi only
    when multi presets exist, due only when a due view exists. After
    the note is generated it is the user's â€” later config changes never
    rewrite it."""
    import tomli_w
    cfg = get_config()
    quick_n = cfg.get("home", {}).get("quick_presets", 10)
    queries = {}
    try:
        queries = get_queries()
    except Exception:
        queries = {}
    if not isinstance(queries, dict):
        queries = {}
    dashboards = queries.get("dashboards") or {}
    if not isinstance(dashboards, dict):
        dashboards = {}
    due_configs = {
        k[4:]: v for k, v in queries.items()
        if k.startswith("due.") and isinstance(v, dict)
    }
    default_db = cfg.get("dashboard", {}).get("default")
    db_name = ((default_db if default_db in dashboards else None)
               or next(iter(dashboards), None))

    def fence(spec):
        return "```ptos\n" + tomli_w.dumps(spec).rstrip() + "\n```"

    overview = []
    if db_name:
        overview.append(fence({"view": "dashboard", "name": db_name}))
    if ptos.get_thresholds():
        overview.append(fence({
            "view": "threshold", "title": "Thresholds", "time": "tm"}))
    attention = []
    if due_configs:
        attention.append(fence({
            "view": "due", "name": "default", "title": "Overdue Records",
            "limit": 5}))
    attention.append(fence({"view": "todo_summary", "title": "Todos"}))
    attention.append(fence({"view": "journal", "title": "Journal"}))
    quickadd = [fence({"view": "capture", "title": "Capture"})]
    freq, _rem = get_frequent_presets(quick_n)
    if freq:
        quickadd.append(fence({"view": "quick_add", "title": "Quick Add"}))
    if get_multi_presets():
        quickadd.append(fence({
            "view": "quick_add_multi", "title": "Quick Add (multi)"}))
    today = [fence({
        "view": "records", "limit": 8, "where": [], "time": "td",
        "title": "Today's Records"})]

    parts = ["# {{greeting}}, {{name}}", "",
             fence({"view": "time_picker", "title": "Time window"}), ""]
    sections = (("Overview", overview),
                ("Needs your attention", attention),
                ("Quick add", quickadd),
                ("Today", today))
    for heading, blocks in sections:
        if not blocks:
            continue
        parts.append(f"## {heading}")
        parts.append("")
        for b in blocks:
            parts.append(b)
            parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def svc_get_home_note():
    """Resolve the home note for the / page.

    Returns {"mode": "note", path, content, rev, created} or
    {"mode": "fallback", reason}. The default path with no config entry
    yet is created from the template on first visit (the setting is then
    recorded); a cleared setting never recreates; a configured path
    whose file has vanished falls back so a bad path can't blank the
    home page."""
    raw = _home_page_raw()
    page = get_home_page()
    if not page:
        return {"mode": "fallback", "reason": "cleared" if not raw else "invalid"}
    note = None
    try:
        note = svc_read_file(page)
    except Exception:
        log.exception("Home note unreadable: %s", page)
        note = None
    if note is None:
        if raw is None:
            try:
                os.makedirs(ptos.NOTES_DIR, exist_ok=True)
                content = build_home_note()
                res = svc_save_file(page, content)
                try:
                    set_home_page(page)
                except Exception:
                    log.exception("Home note created but [home] page "
                                  "could not be recorded")
                return {"mode": "note", "path": page, "content": content,
                        "rev": res["rev"], "created": True}
            except Exception:
                log.exception("Could not create the home note")
                return {"mode": "fallback", "reason": "create_failed"}
        return {"mode": "fallback", "reason": "missing"}
    return {"mode": "note", "path": page, "content": note["content"],
            "rev": note["rev"], "created": False}


def svc_set_home_page_for(path):
    """Make an existing note the home page ("Make this my home")."""
    path = str(path or "").strip()
    if not path:
        raise PTOSError("Home page path cannot be empty")
    try:
        note = svc_read_file(path)
    except Exception as e:
        raise PTOSError(str(e))
    if note is None:
        raise PTOSError(f"Note not found: {path}")
    return set_home_page(path)


def svc_reset_home_note():
    """Rewrite the home note from the default template (D3).

    Whatever note is there now is copied to a timestamped sibling
    first â€” `Home (backup YYYY-MM-DD HHMM).md` in the note's own folder
    â€” and [home] page is re-pointed at the note. Returns
    {ok, path, backup}."""
    import shutil
    page = get_home_page() or HOME_DEFAULT_PAGE
    try:
        full = ptos._safe_path(page)
    except Exception as e:
        raise PTOSError(str(e))
    content = build_home_note()
    backup_rel = None
    with ptos.file_lock(full):
        if os.path.isfile(full):
            stem = page[:-3] if page.endswith(".md") else page
            stamp = dt.datetime.now().strftime("%Y-%m-%d %H%M")
            cand = f"{stem} (backup {stamp}).md"
            n = 2
            while os.path.isfile(ptos._safe_path(cand)):
                cand = f"{stem} (backup {stamp}) ({n}).md"
                n += 1
            shutil.copy2(full, ptos._safe_path(cand))
            backup_rel = cand
        svc_save_file(page, content, force=True)
    set_home_page(page)
    return {"ok": True, "path": page, "backup": backup_rel}


def _update_home_page_after_rename(old_rel, new_rel, is_folder):
    """Retarget [home] page when the home note (or a folder holding it)
    is renamed. Called by svc_rename; a failure must never undo the
    rename. Returns 1 when the setting changed, else 0."""
    cur = _home_page_raw()
    page = (HOME_DEFAULT_PAGE if cur is None
            else (str(cur).strip() if cur else ""))
    if not page:
        return 0
    p = page.replace("\\", "/")
    old_n = str(old_rel).replace("\\", "/").strip("/")
    new_n = str(new_rel).replace("\\", "/").strip("/")
    if p == old_n:
        set_home_page(new_n)
        return 1
    if is_folder and p.startswith(old_n + "/"):
        set_home_page(new_n + p[len(old_n):])
        return 1
    return 0


def _clear_home_if_deleted(rel_path):
    """Clear [home] page when the home note (or a folder holding it)
    is deleted, so / falls back cleanly. Returns 1 when cleared."""
    cur = _home_page_raw()
    page = (HOME_DEFAULT_PAGE if cur is None
            else (str(cur).strip() if cur else ""))
    if not page:
        return 0
    p = page.replace("\\", "/")
    rel_n = str(rel_path).replace("\\", "/").strip("/")
    if p == rel_n or p.startswith(rel_n + "/"):
        clear_home_page()
        return 1
    return 0


def save_as_preset(name, record, note=None, instant=False):
    """Save a record as a preset."""
    try:
        return ptos.save_as_preset(name, record, note, instant=instant)
    except Exception as e:
        raise PTOSError(str(e))


def delete_preset(name):
    """Delete a preset by name."""
    try:
        ptos.delete_preset(name)
    except Exception as e:
        raise PTOSError(str(e))


def set_preset_instant(name, instant):
    """Set or clear the instant flag on a preset."""
    try:
        ptos.set_preset_instant(name, instant)
    except Exception as e:
        raise PTOSError(str(e))


def get_backup_config():
    """Get backup configuration."""
    return ptos.get_backup_config()


def backup_if_needed():
    """Create backup if there are changes since last backup."""
    try:
        return ptos.backup_if_needed()
    except Exception as e:
        raise PTOSError(str(e))


def check_backup_folders():
    """Check if all required backup folders exist. Returns (all_exist, missing_list)."""
    return ptos.check_backup_folders()


def atomic_write(filepath, content):
    """Write content to file atomically."""
    try:
        return ptos.atomic_write(filepath, content)
    except Exception as e:
        raise PTOSError(str(e))


def write_toml(filepath, data, resource=None):
    """Write a dict to a TOML file atomically, with cache invalidation.
    Wraps ptos.AtomicWrite so callers never need to import ptos directly.

    Args:
        filepath: Destination path (e.g. svc.QUERIES_PATH).
        data:     Dict to serialise as TOML.
        resource: Cache resource name to invalidate on success (e.g. "queries").
    """
    import tomli_w
    try:
        with ptos.AtomicWrite(filepath, resource) as w:
            tomli_w.dump(data, w.stream)
    except Exception as e:
        raise PTOSError(str(e))


def get_queries():
    """Get queries configuration."""
    return ptos.get_queries()


def save_schema(schema_dict):
    """Save schema dict to schema.toml atomically with backup and cache invalidation.

    Args:
        schema_dict: Complete schema dict to write.

    Raises:
        PTOSError on failure.
    """
    try:
        ptos._save_schema(schema_dict)
        _invalidate_history_cache()
        _emit_changed("config")
    except Exception as e:
        raise PTOSError(str(e))


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Todo module
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

import ptos_todo


TODO_DIR  = ptos.TODO_DIR
def get_todos(include_done=False):
    """Load all todos from todo.txt. Returns list of Todo dataclass instances."""
    try:
        todos, errors = ptos_todo.load_todos(ptos.TODO_PATH)
        if include_done:
            done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
            todos = todos + done
        return todos
    except Exception as e:
        raise PTOSError(str(e))


def get_todos_bucketed():
    """Load todos and return bucketed dict (overdue/today/upcoming/someday)."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        return ptos_todo.bucket_todos(todos)
    except Exception as e:
        raise PTOSError(str(e))


def query_todos(project=None, context=None, priority=None, due=None,
                search=None, linked_to=None, hide_routines=False,
                include_done=False, groupby=None, sort=None, limit=None,
                priority_labels=None, area=None, attrs=None):
    """Open todos bucketed + filtered â€” the /todo page's query, shared
    with the todo widget so the two can never drift.

    Semantics match the page's query params exactly (pinned by
    tests/test_todo_page_snapshot.py): project/context/priority/search/
    linked_to are single values (priority also accepts a list); a `-`
    project prefix excludes; project and context are normalized on input
    (`+`/`@` optional, matched case-insensitively); attrs filters generic
    `key:value` todo attributes; search is a glob over the description;
    hide_routines drops `+routine` when no
    explicit project is given; `due` must be one of `overdue`/`today`/
    `tomorrow`/`upcoming`/`someday`/`none`/`week` and `priority` a
    single Aâ€“Z letter â€” any other value raises `PTOSError` naming the
    field instead of being silently ignored. `due` cuts to one due-range
    bucket, `none` for no-due buckets only, or `week` (due on or within
    the next 7 days, overdue included).
    Returns the bucketed dict with Todo objects (same shape as
    get_todos_bucketed(), with total_open recomputed after filtering).

    Widget-only extras (page callers pass none of these): `include_done`
    adds a recent-first `done` bucket (same 50 cap as the page's done
    strip, filtered like the open buckets, never counted in
    total_open); `groupby` adds `grouped` via group_todos (timeline is
    the default); `sort` reorders those groups (`default`/`reverse`/
    `most`/`fewest`); `limit` truncates the grouped todos in group
    order (the done bucket stays whole).
    """
    buckets = get_todos_bucketed()

    if due is not None and str(due).strip() != "":
        d = str(due).strip().lower()
        if d not in TODO_DUE_VALUES:
            raise PTOSError(
                "`due` must be one of: " + ", ".join(TODO_DUE_VALUES))
        due = d
    else:
        due = None
    pri_list = None
    if priority:
        raw_pri = priority if isinstance(priority, (list, tuple)) \
            else [priority]
        pri_list = []
        for p in raw_pri:
            s = str(p).strip()
            if len(s) != 1 or not s.isalpha():
                raise PTOSError(
                    "`priority` must be a single letter A-Z "
                    "(or a list of them)")
            pri_list.append(s.upper())

    area = _area_slug(area)
    attrs = _attr_filters(attrs)

    def _filter_list(todos):
        result = todos
        if project:
            neg = project.startswith("-")
            body = project[1:] if neg else project
            want = (body if body.startswith("+") else "+" + body).lower()
            if neg:
                result = [t for t in result
                          if want not in [p.lower() for p in t.projects]]
            else:
                result = [t for t in result
                          if want in [p.lower() for p in t.projects]]
        elif hide_routines:
            result = [t for t in result if "+routine" not in t.projects]
        if context:
            want_ctx = context if context.startswith("@") else "@" + context
            want_ctx = want_ctx.lower()
            result = [t for t in result
                      if want_ctx in [c.lower() for c in t.contexts]]
        if pri_list:
            result = [t for t in result if t.priority in pri_list]
        if search:
            result = [t for t in result
                      if ptos._glob_match(search, t.description)]
        if linked_to:
            result = [t for t in result if linked_to in t.links]
        if area:
            result = [t for t in result if t.area == area]
        if attrs:
            for key, values in attrs.items():
                result = [t for t in result if t.attrs.get(key) in values]
        return result

    for key in ("overdue", "today", "tomorrow", "upcoming", "someday"):
        buckets[key] = _filter_list(buckets[key])

    if due == "week":
        cutoff = ptos.today() + dt.timedelta(days=7)
        for key in ("overdue", "today", "tomorrow", "upcoming", "someday"):
            buckets[key] = [t for t in buckets[key]
                            if t.due and t.due <= cutoff]
    elif due:
        if due in buckets:
            for key in ("overdue", "today", "tomorrow", "upcoming", "someday"):
                if key != due:
                    buckets[key] = []
        elif due == "none":
            buckets["overdue"] = []
            buckets["today"] = []
            buckets["tomorrow"] = []
            buckets["upcoming"] = []

    if include_done:
        try:
            done_all, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        except Exception:
            done_all = []
        done_f = _filter_list(done_all)
        buckets["done"] = sorted(
            done_f,
            key=lambda t: (t.completed_date or dt.date.min),
            reverse=True)[:50]

    buckets["total_open"] = sum(
        len(buckets[k]) for k in
        ("overdue", "today", "tomorrow", "upcoming", "someday"))

    if groupby:
        grouped = group_todos(buckets, groupby, priority_labels or {})
        if sort == "reverse":
            grouped = list(reversed(grouped))
        elif sort in ("most", "fewest"):
            grouped = sorted(grouped, key=lambda g: len(g[3]),
                             reverse=(sort == "most"))
        if isinstance(limit, int) and limit > 0:
            remaining = limit
            trimmed = []
            for gkey, glabel, gcolor, gtodos in grouped:
                if remaining <= 0:
                    break
                take = gtodos[:remaining]
                remaining -= len(take)
                if take:
                    trimmed.append((gkey, glabel, gcolor, take))
            grouped = trimmed
        buckets["grouped"] = grouped

    return buckets


def group_todos(buckets, groupby, priority_labels):
    """Build the (key, label, color, todos) sections for a groupby mode.

    Extracted from the /todo page route so the page and the todo widget
    share one grouping implementation; the widget's "none" mode returns
    a single untitled flat group (the page never uses it).
    """
    _pri_order = {"A": 0, "B": 1, "C": 2, "D": 3}
    _pri_colors = {"A": "var(--error)", "B": "var(--warn)", "C": "var(--accent)", "D": "var(--sub)"}
    _pri_labels = {"A": "Critical", "B": "Important", "C": "Moderate", "D": "Low"}
    all_open = buckets["overdue"] + buckets["today"] + buckets["tomorrow"] + buckets["upcoming"] + buckets["someday"]

    if groupby == "priority":
        _groups = {}
        for t in all_open:
            p = t.priority or ""
            _groups.setdefault(p, []).append(t)
        grouped = []
        for p in ("A", "B", "C", "D"):
            if p in _groups:
                lbl = f"({p}) {priority_labels.get(p, _pri_labels.get(p, p))}"
                grouped.append((f"pri-{p}", lbl, _pri_colors.get(p, "var(--sub)"), sorted(_groups[p], key=lambda t: (t.due or dt.date.max, t.description))))
        if "" in _groups:
            grouped.append(("pri-none", "No Priority", "var(--border)", sorted(_groups[""], key=lambda t: (t.due or dt.date.max, t.description))))
    elif groupby == "project":
        _groups = {}
        for t in all_open:
            projs = t.projects or [""]
            for p in projs:
                _groups.setdefault(p, []).append(t)
        no_proj = _groups.pop("", None)
        grouped = []
        for p in sorted(_groups.keys()):
            lbl = p if p.startswith("+") else f"+{p}"
            grouped.append(("proj-" + p.lower().lstrip("+"), lbl, "var(--accent)", sorted(_groups[p], key=lambda t: (_pri_order.get(t.priority or "Z", 4), t.description))))
        if no_proj:
            grouped.append(("proj-none", "No Project", "var(--sub)", sorted(no_proj, key=lambda t: (_pri_order.get(t.priority or "Z", 4), t.description))))
    elif groupby == "context":
        _groups = {}
        for t in all_open:
            ctxs = t.contexts or [""]
            for c in ctxs:
                _groups.setdefault(c, []).append(t)
        no_ctx = _groups.pop("", None)
        grouped = []
        for c in sorted(_groups.keys()):
            lbl = c if c.startswith("@") else f"@{c}"
            grouped.append(("ctx-" + c.lower().lstrip("@"), lbl, "var(--accent)", sorted(_groups[c], key=lambda t: (_pri_order.get(t.priority or "Z", 4), t.description))))
        if no_ctx:
            grouped.append(("ctx-none", "No Context", "var(--sub)", sorted(no_ctx, key=lambda t: (_pri_order.get(t.priority or "Z", 4), t.description))))
    elif groupby == "none":
        grouped = [("all", "", "var(--sub)", list(all_open))]
    else:
        # timeline (default) â€” reuse existing bucket order
        _timeline = [
            ("overdue", "Overdue", "var(--error)", buckets["overdue"]),
            ("today", "Today", "var(--accent)", buckets["today"]),
            ("tomorrow", "Tomorrow", "var(--success)", buckets["tomorrow"]),
            ("upcoming", "Upcoming", "#f0ad4e", buckets["upcoming"]),
            ("someday", "Someday", "var(--sub)", buckets["someday"]),
        ]
        grouped = [(k, l, c, t) for k, l, c, t in _timeline if t]
    return grouped


def get_todo_summary_counts(area=None):
    """Return (overdue_count, due_today_count) without loading full todo dicts."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        today = ptos.today()
        overdue = 0
        due_today = 0
        for t in todos:
            if t.done or not t.due:
                continue
            if area and t.area != area:
                continue
            if t.threshold and t.threshold > today:
                continue
            if t.due < today:
                overdue += 1
            elif t.due == today:
                due_today += 1
        return overdue, due_today
    except Exception:
        return 0, 0


def get_journal_preview(date_str=None):
    """Return first line of journal entry for date, or None if no entry exists."""
    if date_str is None:
        date_str = ptos.today().isoformat()
    path = ptos.journal_path(date_str)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped:
                    return stripped[:120]
        return None
    except Exception:
        return None


def add_todo_line(text):
    """Add a raw todo.txt line. Preprocesses pri:/due:/t: shortcuts.

    When projects/contexts are available, scrapes free-text for priority,
    due/threshold dates, recurrence, known projects/contexts, and implicit
    trailing dates before resolving prefix syntax.
    """
    try:
        projects = get_todo_projects()
        contexts = get_todo_contexts()
        text = ptos_todo.preprocess_todo_text(text, projects=projects, contexts=contexts)
        t = ptos_todo.add_todo(ptos.TODO_PATH, text)
        _emit_changed("todo")
        return {"ok": True, "todo": dataclasses.asdict(t)}
    except Exception as e:
        raise PTOSError(str(e))


_TODO_STALE_MSG = "Task changed on disk â€” refresh and try again"


def _verify_todo_expect(todos, line_no, expect):
    """Stale-line guard for todo actions (spec 4.4).

    `expect` is the raw line the client was looking at; when provided it
    must still match the file's line at `line_no`, else the line number
    has shifted (another view, the todo page or a synced update moved
    it) and acting would hit the wrong task. No expect = no check
    (CLI/old callers keep working). A missing line is left for the
    operation itself to report.
    """
    if not isinstance(expect, str) or not expect:
        return
    for t in todos:
        if t.line_no == line_no:
            if t.raw_line.rstrip("\n") != expect.rstrip("\n"):
                raise PTOSError(_TODO_STALE_MSG)
            return


def complete_todo_by_line(line_no, expect=None):
    """Mark a todo as complete (move to done.txt)."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        target = [t for t in todos if t.line_no == line_no]
        if not target:
            raise PTOSError(f"Todo at line {line_no} not found")
        _verify_todo_expect(todos, line_no, expect)
        ptos_todo.complete_todo(target[0], todo_path=ptos.TODO_PATH,
                                done_path=ptos.DONE_PATH)
        resp = {"ok": True}
        done_raw = ptos_todo.format_line(target[0])
        done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        for t in reversed(done):
            if t.raw_line.rstrip("\n") == done_raw:
                resp["done_line_no"] = t.line_no
                resp["done_raw"] = done_raw
                break
        _emit_changed("todo")
        return resp
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def undo_todo_by_line(line_no, expect=None):
    """Undo a completed todo (move from done.txt back to todo.txt)."""
    try:
        done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        _verify_todo_expect(done, line_no, expect)
        ptos_todo.undo_todo(line_no, todo_path=ptos.TODO_PATH,
                            done_path=ptos.DONE_PATH)
        _emit_changed("todo")
        return {"ok": True}
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def delete_todo_by_line(line_no, expect=None):
    """Delete a todo by line number."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        _verify_todo_expect(todos, line_no, expect)
        ptos_todo.delete_todo(ptos.TODO_PATH, line_no)
        _emit_changed("todo")
        return {"ok": True}
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def edit_todo_by_line(line_no, updates, expect=None):
    """Edit fields on a todo by line number."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        _verify_todo_expect(todos, line_no, expect)
        t = ptos_todo.edit_todo(ptos.TODO_PATH, line_no, updates)
        _emit_changed("todo")
        return {"ok": True, "todo": dataclasses.asdict(t)}
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def bulk_edit_todos(line_nos, updates, expects=None):
    """Edit multiple open todos by line numbers.

    `expects` maps line_no -> raw line as the client saw it; when given,
    every requested line must still match or the batch is refused whole.
    """
    try:
        if expects:
            todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
            for ln in line_nos:
                want = expects.get(ln, expects.get(str(ln)))
                _verify_todo_expect(todos, ln, want)
        results = ptos_todo.batch_edit_todos(ptos.TODO_PATH, line_nos, updates)
        _emit_changed("todo")
        return {"ok": True, "count": len(results)}
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def delete_done_todo_by_line(line_no, expect=None):
    """Delete a done todo by line number."""
    try:
        done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        _verify_todo_expect(done, line_no, expect)
        ptos_todo.delete_todo(ptos.DONE_PATH, line_no)
        _emit_changed("todo")
        return {"ok": True}
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def edit_done_todo_by_line(line_no, updates, expect=None):
    """Edit fields on a done todo by line number."""
    try:
        done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        _verify_todo_expect(done, line_no, expect)
        t = ptos_todo.edit_todo(ptos.DONE_PATH, line_no, updates)
        _emit_changed("todo")
        return {"ok": True, "todo": dataclasses.asdict(t)}
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def get_todo_projects():
    """Get all unique +Project tokens from open todos."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        return ptos_todo.get_projects(todos + done)
    except Exception as e:
        raise PTOSError(str(e))


def get_todo_attributes():
    """Get generic key:value attributes from open and done todos."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        return ptos_todo.collect_todo_attributes(todos + done)
    except Exception as e:
        raise PTOSError(str(e))


def _schema_area_options():
    try:
        schema = ptos.get_schema()
    except Exception:
        return []
    area_field = (schema.get("global_fields") or {}).get("area", {}) or {}
    return [a for a in (area_field.get("options") or []) if a]


def get_todo_attributes_with_fallback():
    """Schema-defined area values first, then any in-use attribute values."""
    try:
        in_use = get_todo_attributes()
    except Exception:
        in_use = {}
    area_options = _schema_area_options()
    schema_values = {"area": area_options} if area_options else {}
    merged = {}
    for key in sorted(set(schema_values) | set(in_use)):
        values = list(schema_values.get(key, []))
        for value in in_use.get(key, []):
            if value not in values:
                values.append(value)
        merged[key] = values
    return merged


def get_todo_areas():
    """Get all unique area: slugs from open and done todos, sorted."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        return sorted({t.area for t in todos + done if t.area})
    except Exception as e:
        raise PTOSError(str(e))


def get_todo_areas_with_fallback():
    """Schema-defined areas first, then any in-use todo areas not in the schema."""
    return get_todo_attributes_with_fallback().get("area", [])


def get_areas_with_counts():
    """Get all areas with task counts for the areas index page."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        areas = get_todo_areas_with_fallback()
        record_areas = set()
        try:
            record_result = get_records([], time="all", sum_field=None)
            for rec in record_result.get("records", []):
                if rec.get("area"):
                    record_areas.add(rec["area"])
        except Exception:
            pass
        known = set(areas)
        areas = areas + sorted(a for a in record_areas if a not in known)
        today = ptos.today()
        record_counts = {}
        if areas:
            from_date = today.replace(day=1).isoformat()
            if today.month == 12:
                to_date = today.replace(day=31).isoformat()
            else:
                next_month = today.replace(month=today.month + 1, day=1)
                to_date = (next_month - dt.timedelta(days=1)).isoformat()
            for area in areas:
                try:
                    records_result = get_records(
                        [f"area={ptos.quote_filter_value(area)}"],
                        from_date=from_date, to_date=to_date)
                    record_counts[area] = records_result["count"]
                except Exception:
                    record_counts[area] = 0
        result = []
        for area in areas:
            area_todos = [t for t in todos if t.area == area]
            area_done = [t for t in done if t.area == area]
            overdue = 0
            due_today = 0
            for t in area_todos:
                if t.due:
                    try:
                        due_date = ptos.parse_date(t.due)
                        if due_date < today:
                            overdue += 1
                        elif due_date == today:
                            due_today += 1
                    except Exception:
                        pass
            try:
                todo_slug = _area_slug(area)
            except PTOSError:
                todo_slug = None
            new_dir = f"{AREAS_DIR}/{todo_slug}" if todo_slug else ""
            legacy_dir = area
            page_dir = ""
            if new_dir and os.path.isfile(
                    os.path.join(ptos.NOTES_DIR, new_dir, "Home.md")):
                page_dir = new_dir
            elif os.path.isfile(
                    os.path.join(ptos.NOTES_DIR, legacy_dir, "Home.md")):
                page_dir = legacy_dir
            if new_dir and os.path.isdir(os.path.join(ptos.NOTES_DIR, new_dir)):
                folder_dir = new_dir
            elif os.path.isdir(os.path.join(ptos.NOTES_DIR, legacy_dir)):
                folder_dir = legacy_dir
            else:
                folder_dir = page_dir
            has_page = bool(page_dir)
            quoted_page = urllib.parse.quote(page_dir, safe="/")
            quoted_folder = urllib.parse.quote(folder_dir, safe="/")
            result.append({
                "area": area,
                "slug": area,
                "title": _area_title(area),
                "open": len(area_todos),
                "done": len(area_done),
                "overdue": overdue,
                "due_today": due_today,
                "records_this_month": record_counts.get(area, 0),
                "has_folder": bool(folder_dir),
                "has_page": has_page,
                "todo_linkable": bool(todo_slug),
                "page_path": f"{page_dir}/Home.md" if has_page else "",
                "page_url": f"/notes/edit/{quoted_page}/Home.md" if has_page else "",
                "folder_url": f"/notes/browse/{quoted_folder}" if folder_dir else "",
            })
        return result
    except Exception as e:
        raise PTOSError(str(e))


def get_todo_contexts():
    """Get all unique @context tokens from open todos."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        done, _ = ptos_todo.load_todos(ptos.DONE_PATH)
        return ptos_todo.get_contexts(todos + done)
    except Exception as e:
        raise PTOSError(str(e))


def archive_old_todos(threshold_months=6):
    """Archive old done tasks to year files. Returns count archived."""
    try:
        return ptos_todo.archive_done_todos(ptos.DONE_PATH, threshold_months)
    except Exception as e:
        raise PTOSError(str(e))


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# Backlinks / link candidates â€” shared scan helper
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

_BRACKET_RE = re.compile(r'\[\[([^\]]+)\]\]')


def _snippet(text, start, span=60):
    """Short snippet (~span chars) centered around a match start."""
    s = max(0, start - span // 2)
    return text[s:s + span]


def _iter_link_matches(linkable_fields):
    """Walk notes/journal/todo/records and yield match dicts:
    {"source": "note"|"journal"|"todo"|"record",
     "value": matched text,
     "loc": {...per-source location dict...}}

    Uses ptos.* attribute access so test monkeypatching of engine paths works.
    """
    def _scan_brackets(path, source, make_loc):
        try:
            with open(path, encoding="utf-8") as f:
                content = f.read()
            for m in _BRACKET_RE.finditer(content):
                yield {"source": source, "value": m.group(1),
                       "loc": make_loc(m.start(), content)}
        except Exception:
            return

    def _read_lines(path):
        try:
            with open(path, encoding="utf-8") as f:
                return f.readlines()
        except Exception:
            return []

    def _note_loc(rel, title, path, start, content):
        return {"rel_path": rel, "title": title,
                "path": path, "snippet": _snippet(content, start)}

    try:
        for root, _, files in os.walk(ptos.NOTES_DIR):
            for fname in sorted(files):
                if fname == "template.md" or not fname.endswith(".md") or "conflict" in fname.lower():
                    continue
                fpath = os.path.join(root, fname)
                rel = os.path.relpath(fpath, ptos.NOTES_DIR)
                title = fname[:-3]
                try:
                    with open(fpath, encoding="utf-8") as f:
                        first_line = f.readline().strip()
                    if first_line.startswith("# "):
                        title = first_line[2:]
                except Exception:
                    pass
                yield from _scan_brackets(
                    fpath, "note",
                    lambda s, c, rel=rel, title=title, path=fpath:
                        _note_loc(rel, title, path, s, c))
    except Exception:
        pass

    try:
        for date_dir_path in sorted(glob.glob(os.path.join(ptos.JOURNAL_DIR, "*", "*", "*.md"))):
            if "conflict" in os.path.basename(date_dir_path).lower():
                continue
            date_str = os.path.splitext(os.path.basename(date_dir_path))[0]
            yield from _scan_brackets(
                date_dir_path, "journal",
                lambda s, c, date_str=date_str, path=date_dir_path:
                    {"date": date_str, "path": path,
                     "snippet": _snippet(c, s)})
    except Exception:
        pass

    for tpath_name in ["todo.txt", "done.txt"]:
        tpath = os.path.join(ptos.TODO_DIR, tpath_name)
        done = tpath_name == "done.txt"
        lines = _read_lines(tpath)
        for lineno, line in enumerate(lines, start=1):
            for m in _BRACKET_RE.finditer(line):
                yield {"source": "todo", "value": m.group(1),
                       "loc": _todo_loc(line, lineno, done, tpath)}
            if "project" in linkable_fields:
                for m in re.finditer(r'\+\S+', line):
                    yield {"source": "todo", "value": m.group(0)[1:],
                           "loc": _todo_loc(line, lineno, done, tpath)}
            if "context" in linkable_fields:
                for m in re.finditer(r'@\S+', line):
                    yield {"source": "todo", "value": m.group(0)[1:],
                           "loc": _todo_loc(line, lineno, done, tpath)}
            for m in re.finditer(r'\blinks:([\w:,\-]+)', line):
                for token in m.group(1).split(","):
                    token = token.strip()
                    if token:
                        yield {"source": "todo", "value": token,
                               "loc": _todo_loc(line, lineno, done, tpath)}

    try:
        for fname in ptos.get_log_files():
            path = os.path.join(ptos.RECORDS_DIR, fname)
            lines = _read_lines(path)
            _kv_re = None
            if linkable_fields:
                _kv_re = re.compile(r'\b(' + '|'.join(re.escape(f) for f in linkable_fields) + r')=(\S+)')
            for lineno, line in enumerate(lines, start=1):
                if _kv_re:
                    for m in _kv_re.finditer(line):
                        yield {"source": "record",
                               "value": m.group(2),
                               "loc": _record_loc(line, fname, m.group(1), lineno, m.start(2))}
                for m in re.finditer(r'\blinks=([\w:,\-]+)', line):
                    for token in m.group(1).split(","):
                        token = token.strip()
                        if token:
                            yield {"source": "record", "value": token,
                                   "loc": _record_loc(line, fname, "links", lineno, line.find(token))}
    except Exception:
        pass


def _todo_loc(line, lineno, done, path):
    return {"line": line.strip(), "lineno": lineno, "done": done, "path": path}


def _record_loc(line, fname, field, lineno, value_start):
    return {"date": line[:10], "type": _record_type(line),
            "field": field, "path": fname, "lineno": lineno,
            "snippet": _snippet(line, value_start)}


def _record_type(line):
    try:
        return line.split()[1].split("=", 1)[1]
    except Exception:
        return ""


def get_link_candidates(q):
    """Collect unique candidate strings (from brackets + linkable fields)
    filtered by q. Mirrors the old /api/link-candidates endpoint."""
    q = (q or "").lower()
    results = []
    seen = set()
    for m in _iter_link_matches(ptos.get_linkable_fields()):
        v = m["value"].strip()
        if not v or v.lower() in seen or q not in v.lower():
            continue
        seen.add(v.lower())
        results.append(v)
    return sorted(results)[:20]


def get_backlinks(subject):
    """Return every reference to subject across notes/journal/todo/records."""
    subject = (subject or "").strip().lower()
    out = {"notes": [], "journal": [], "todo": [], "records": []}
    if not subject:
        return out
    for m in _iter_link_matches(ptos.get_linkable_fields()):
        if m["value"].strip().lower() != subject:
            continue
        key = "notes" if m["source"] == "note" else \
              "records" if m["source"] == "record" else m["source"]
        out[key].append(m["loc"])
    return out


def get_link_ids():
    """All type:id targets currently present (for autocomplete / link picker)."""
    try:
        return ptos.list_link_ids()
    except Exception as e:
        raise PTOSError(str(e))


def retro_id_record(filepath, lineno):
    """Generate + append id=<id> to a record line in place.
    lineno is the 0-based file index (engine convention)."""
    try:
        with open(filepath, encoding="utf-8") as f:
            lines = f.readlines()
        if lineno < 0 or lineno >= len(lines):
            raise PTOSError(f"Line {lineno + 1} out of range in {filepath}")
        raw = lines[lineno].rstrip("\n")
        d, kv, _ = ptos.parse_line(raw)
        rtype = kv.get("type")
        if not rtype:
            raise PTOSError("Can't assign an id to a line without a type field")
        if kv.get("id"):
            raise PTOSError(f"Line already has id={kv['id']}")
        new_id = ptos.append_record_id(filepath, lineno, raw)
        _invalidate_history_cache()
        _emit_changed("records")
        return {"ok": True, "id": new_id, "target": f"{rtype}:{new_id}"}
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def retro_id_todo(line_no):
    """Generate + append id:<id> to a todo line in place."""
    try:
        todos, _ = ptos_todo.load_todos(ptos.TODO_PATH)
        target = [t for t in todos if t.line_no == line_no]
        if not target:
            raise PTOSError(f"Todo at line {line_no} not found")
        t = target[0]
        if t.id:
            raise PTOSError(f"Todo already has id:{t.id}")
        new_line, new_id = ptos.append_todo_id(t.raw_line)
        ptos_todo.rewrite_line_by_number(ptos.TODO_PATH, t.line_no, new_line)
        _emit_changed("todo")
        return {"ok": True, "id": new_id, "target": f"todo:{new_id}"}
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))


def _relative_time(local_dt):
    """Human 'how long ago' label for a local datetime, or an absolute date."""
    delta = dt.datetime.now() - local_dt
    secs = delta.total_seconds()
    if secs < 0:
        return "just now"
    if secs < 60:
        return "just now"
    if secs < 3600:
        mins = int(secs // 60)
        return f"{mins} min ago"
    if secs < 86400:
        hrs = int(secs // 3600)
        mins = int((secs % 3600) // 60)
        return f"{hrs} hr {mins} min ago" if mins else f"{hrs} hr ago"
    return ptos.fmt_datetime(local_dt)


def get_last_change():
    """When the data folder was last touched, for the shell indicator.

    Reads the newest mtime across records/todo/journal/notes/config (see
    ``ptos.latest_data_mtime``). Returns a dict with a short ``label`` for the
    topbar, an ``exact`` local timestamp for the tooltip, and ``epoch``/``iso``
    for anything that wants the raw value. All None when the folder is empty.
    """
    mtime = ptos.latest_data_mtime()
    if not mtime:
        return {"label": None, "exact": None, "epoch": None, "iso": None}
    local = dt.datetime.fromtimestamp(mtime)
    return {
        "label": _relative_time(local),
        "exact": ptos.fmt_datetime(local),
        "epoch": int(mtime),
        "iso": local.isoformat(),
    }


def link_entries(src_target, dst_target):
    """Add dst_target to the source entry's links field. Returns the new target
    list. Raises PTOSError if the source can't carry links."""
    try:
        src = ptos.resolve_link(src_target)
        if src is None:
            raise PTOSError(f"Source '{src_target}' not found â€” give it an id first "
                            "(edit it and press Generate, or use --retro-id).")
        dst_resolves = ptos.resolve_link(dst_target) is not None
        if src["kind"] == "journal":
            raise PTOSError("Journal entries can't carry links= tokens â€” write [[...]] "
                            "in the prose instead.")
        if src["kind"] == "todo":
            new_line = ptos.append_links_to_todo_line(src["line"], [dst_target])
            updated = ptos_todo.rewrite_line_by_number(src["filepath"], src["lineno"], new_line)
        else:
            new_line = ptos.append_links_to_line(src["line"], [dst_target])
            ptos.rewrite_line_in_file(src["filepath"], src["line"], new_line, lineno=src["lineno"])
            updated = True
        _invalidate_history_cache()
        links = []
        for tok in re.findall(r'links[=:](\S+)', new_line):
            links.extend(x.strip() for x in tok.split(",") if x.strip())
        _emit_changed({"todo": "todo", "note": "notes"}.get(src["kind"], "records"))
        return {"ok": True, "source": src_target, "target": dst_target,
                "resolves": dst_resolves, "updated": updated, "links": links}
    except PTOSError:
        raise
    except Exception as e:
        raise PTOSError(str(e))

@_locked_queries
def bulk_move_queries(items, folder):
    """Move named query/metric/dashboard/threshold entries to folder.

    items: list of {"kind": "queries|metrics|dashboards|thresholds", "name": "..."}
           or legacy list of query names.
    folder: target folder path ('A/B') or '' to clear.
    """
    folder = _normalize_folder(folder)
    existing = _load_queries_toml()
    moved = 0
    errors = []

    norm = []
    for it in (items or []):
        if isinstance(it, str):
            norm.append({"kind": "queries", "name": it})
        elif isinstance(it, dict):
            norm.append({"kind": it.get("kind", "queries"), "name": it.get("name", "")})
    for it in norm:
        kind = (it.get("kind") or "queries").strip()
        name = str(it.get("name") or "").strip()
        if kind not in ("queries", "metrics", "dashboards", "thresholds"):
            errors.append(f"Unsupported kind '{kind}'")
            continue
        if not name:
            errors.append("Missing name")
            continue
        if kind == "queries":
            if not isinstance(existing.get(name), dict) or name in _RESERVED_TOP_KEYS or name.startswith(("due.", "board.", "habit.", "calendar.", "threshold.", "todo.")):
                errors.append(f"Query '{name}' not found")
                continue
            entry = dict(existing.get(name) or {})
            if folder:
                entry["folder"] = folder
            else:
                entry.pop("folder", None)
            existing[name] = entry
            moved += 1
        elif kind == "metrics":
            metrics = dict(existing.get("metrics") or {})
            if name not in metrics:
                errors.append(f"Metric '{name}' not found")
                continue
            entry = dict(metrics.get(name) or {})
            if folder:
                entry["folder"] = folder
            else:
                entry.pop("folder", None)
            metrics[name] = entry
            existing["metrics"] = metrics
            moved += 1
        elif kind == "dashboards":
            dashboards = dict(existing.get("dashboards") or {})
            if name not in dashboards:
                errors.append(f"Dashboard '{name}' not found")
                continue
            entry = dict(dashboards.get(name) or {})
            if folder:
                entry["folder"] = folder
            else:
                entry.pop("folder", None)
            dashboards[name] = entry
            existing["dashboards"] = dashboards
            moved += 1
        else:  # thresholds
            key = f"threshold.{name}" if not name.startswith("threshold.") else name
            if not isinstance(existing.get(key), dict):
                errors.append(f"Threshold '{name}' not found")
                continue
            entry = dict(existing.get(key) or {})
            if folder:
                entry["folder"] = folder
            else:
                entry.pop("folder", None)
            existing[key] = entry
            moved += 1

    if moved:
        _write_queries(existing)
    return {"moved": moved, "errors": errors}
