"""
ptos_web.py  —  Flask web UI for PTOS (mobile-first, responsive)
Place alongside ptos.py and ptos_service.py.
Run:  python ptos_web.py   →  http://localhost:5000
"""

import sys, os, re, glob, fnmatch, datetime as dt, json, platform, subprocess, atexit, queue, threading, time, logging, shutil, gzip as _gzip, hmac, tomllib, html
from collections import OrderedDict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ptos_service as svc
import ptos
ptos.recover_pending_restore()
import ptos_widgets
from ptos import _glob_match
from ptos_service import PTOSError
from urllib.parse import quote, urlsplit

from flask import (Flask, render_template, request, redirect,
                   url_for, jsonify, send_file, Response)
from werkzeug.exceptions import HTTPException

_basedir = getattr(sys, '_MEIPASS', None) or os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__,
    template_folder=os.path.join(_basedir, 'web_templates'),
    static_folder=os.path.join(_basedir, 'web_static'),
    static_url_path="/static")
# Ephemeral by design — see ptos.session_secret(): config.toml is synced and
# backed up, so a persisted key would be shared across installs. PTOS keeps no
# session state, so a key that is random per start costs nothing.
# PTOS_SECRET_KEY pins one for tooling that needs a stable value.
app.secret_key = ptos.session_secret()
app.config["DEBUG"] = False

# Versioned static assets: templates reference files through av(), which appends
# a cache-busting version. The version is a short hash over the names and
# contents under web_static/, so a changed asset gets a new URL automatically —
# no manual bump to forget. With PTOS_DEV=1 it is recomputed (throttled) when a
# web_static/ file's mtime changes, so edits show up without a restart.
def _compute_asset_version():
    import hashlib
    root = os.path.join(_basedir, "web_static")
    h = hashlib.sha256()
    try:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            for name in sorted(filenames):
                fp = os.path.join(dirpath, name)
                rel = os.path.relpath(fp, root).replace("\\", "/")
                h.update(rel.encode("utf-8"))
                h.update(b"\0")
                try:
                    with open(fp, "rb") as fh:
                        h.update(fh.read())
                except OSError:
                    continue
                h.update(b"\0")
    except OSError:
        pass
    return h.hexdigest()[:10]


_ASSET_DEV = os.environ.get("PTOS_DEV") == "1"
_ASSET_DEV_STATE = {"checked": 0.0, "mtime": 0.0}


def _static_max_mtime():
    root = os.path.join(_basedir, "web_static")
    newest = 0.0
    try:
        for dirpath, _dirnames, filenames in os.walk(root):
            for name in filenames:
                try:
                    mt = os.path.getmtime(os.path.join(dirpath, name))
                except OSError:
                    continue
                if mt > newest:
                    newest = mt
    except OSError:
        pass
    return newest


def _refresh_asset_version_if_dev():
    if not _ASSET_DEV:
        return
    now = time.monotonic()
    if now - _ASSET_DEV_STATE["checked"] < 1.0:
        return
    _ASSET_DEV_STATE["checked"] = now
    newest = _static_max_mtime()
    if newest != _ASSET_DEV_STATE["mtime"]:
        _ASSET_DEV_STATE["mtime"] = newest
        global ASSET_VERSION
        ASSET_VERSION = _compute_asset_version()


ASSET_VERSION = _compute_asset_version()

# Static paths that must never be cached (the browser must be able to pick up
# a new version).
_STATIC_NEVER_CACHE = ("/static/manifest.json", "/static/sw.js")

_GZIP_MIN_BYTES = 500
_GZIP_TYPES = ("text/", "application/json", "application/javascript",
               "text/javascript", "image/svg+xml")
# Compression buys nothing over the phone's own loopback connection; it pays
# off over Tailscale/LAN, so skip these client addresses only.
_LOOPBACK_ADDRS = {"127.0.0.1", "::1", "localhost", "::ffff:127.0.0.1"}


def _cfg_server(key, default=None):
    try:
        return svc.get_config().get("server", {}).get(key, default)
    except Exception:
        return default


def _as_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    if value is None:
        return default
    return bool(value)


app.config["TEMPLATES_AUTO_RELOAD"] = _as_bool(
    _cfg_server("templates_auto_reload", False))

log = logging.getLogger("ptos_web")

@app.template_global()
def av(path):
    """Static asset URL with a cache-busting version. Enables long-lived
    immutable caching for web_static/ files."""
    _refresh_asset_version_if_dev()
    sep = "&" if "?" in path else "?"
    return f"{path}{sep}v={ASSET_VERSION}"


app.jinja_env.filters["disp"] = ptos._disp
app.jinja_env.filters["note_title"] = ptos.note_title


@app.after_request
def _static_cache_control(resp):
    """Versioned static assets are immutable; everything else revalidates."""
    if request.path.startswith("/static/"):
        if request.path in _STATIC_NEVER_CACHE or "v=" not in request.query_string.decode("latin-1"):
            resp.headers["Cache-Control"] = "no-cache"
        else:
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    resp.headers.setdefault("Vary", "")
    if "Accept-Encoding" not in resp.headers.get("Vary", ""):
        resp.headers["Vary"] = (resp.headers.get("Vary", "") + " Accept-Encoding").strip()
    return resp


@app.after_request
def _gzip_response(resp):
    """Compress text responses. Never touches streams (SSE) or send_file."""
    if resp.headers.get("Content-Encoding"):
        return resp
    if request.remote_addr in _LOOPBACK_ADDRS:
        return resp
    if "gzip" not in request.headers.get("Accept-Encoding", ""):
        return resp
    ctype = resp.headers.get("Content-Type", "")
    if not any(ctype.startswith(t) for t in _GZIP_TYPES):
        return resp
    if resp.direct_passthrough or resp.is_streamed:
        return resp
    if resp.status_code != 200:
        return resp
    data = resp.get_data()
    if not data or len(data) < _GZIP_MIN_BYTES:
        return resp
    compressed = _gzip.compress(data, 6)
    if len(compressed) >= len(data):
        return resp
    resp.set_data(compressed)
    resp.headers["Content-Encoding"] = "gzip"
    resp.headers["Content-Length"] = str(len(compressed))
    return resp


def get_navigation_sections():
    """Return the master page catalogue used by every navigation surface."""
    return [
        ("log", "Log", [
            ("",            "home",    "home",      "Home",        "H"),
            ("add",         "add",     "add",       "Add Record",  "A"),
            ("todo",        "todo",    "todo",      "Todos",       "T"),
            ("journal",     "journal", "journal",   "Journal",     "J"),
            ("notes",       "notes",   "notes",     "Pages",       "P"),
            ("types",       "types",   "types",     "Types",       "G Y"),
            ("routines",    "routines","routines",  "Routines",    "R"),
            ("favorites",   "favorites","favorites", "Favorites",   "G F"),
        ]),
        ("find", "Find", [
            ("search",      "search",  "search",    "Search",      "F"),
            ("due",         "due",     "due",       "Due List",    "D"),
            ("browse",      "browse",  "browse",    "Browse",      "B"),
            ("entity",      "entity",  "entity",    "Entity",      "G J"),
        ]),
        ("track", "Track", [
            ("queries",     "queries", "query",     "Queries",     "Q"),
            ("board",       "board",   "board",     "Board",       "G B"),
            ("habits",      "habits",  "habits",    "Habits",      "G H"),
            ("calendar",    "calendar","calendar",  "Calendar",    "G C"),
            ("thresholds",  "thresholds","thresholds","Thresholds","G T"),
            ("projects",    "projects","projects",  "Projects",    "G P"),
            ("areas",       "areas",   "areas",     "Areas",       "G A"),
        ]),
        ("setup", "Setup", [
            ("query-builder",  "query_builder",   "query_builder",   "Query Builder",  "G Q"),
            ("schema-builder", "schema_builder",  "schema_builder",  "Schema Builder", "G S"),
            ("editor",         "editor",          "editor",          "Log Editor",     "G L"),
            ("templates",      "templates",       "templates",       "Templates",      "G M"),
            ("lint",           "lint",            "lint",            "Lint",           "G I"),
            ("backup",         "backup",          "backup",          "Backup",         "G U"),
            ("settings",       "settings",        "settings",        "Settings",       "S"),
        ]),
    ]


def get_mobile_navigation_items(config, nav_sections=None):
    """Resolve configured bottom-nav destinations against the master catalogue."""
    nav_sections = nav_sections if nav_sections is not None else get_navigation_sections()
    available = {}
    for _section_id, _section_name, items in nav_sections:
        for url_path, tab_name, icon_name, label, _shortcut in items:
            available[tab_name] = {
                "url": "/" + url_path if url_path else "/",
                "tab_name": tab_name,
                "icon_name": icon_name,
                "label": label,
            }
    defaults = ["home", "queries", "todo", "journal", "browse"]
    selected = config.get("items", defaults) if isinstance(config, dict) else defaults
    if not isinstance(selected, list):
        selected = defaults
    selected = [item for item in selected if isinstance(item, str) and item in available]
    if len(selected) not in (3, 4, 5) or len(set(selected)) != len(selected):
        selected = defaults
    return [available[item] for item in selected]


@app.context_processor
def _inject_globals():
    # Pick up data changed outside PTOS (folder sync). Throttled and
    # non-blocking in the engine, so this costs one stat sweep at most per
    # second and never waits on another thread.
    # "user_name" is included in the returned context dict
    try:
        ptos.check_external_changes()
    except Exception:
        pass
    try:
        cfg = svc.get_config()
    except Exception:
        cfg = {}
    pomo = cfg.get("pomodoro", {})
    # sync conflict count for banner
    try:
        sync_conflict_count = len(ptos.find_sync_conflicts())
    except Exception:
        sync_conflict_count = 0
    try:
        last_change = svc.get_last_change()
    except Exception:
        last_change = {"label": None, "exact": None, "epoch": None, "iso": None}
    try:
        favorites = svc.get_favorites()
    except Exception:
        favorites = []

    # Build return dict early so user_name appears early in function
    user_name = str(cfg.get("user", {}).get("name", "User") or "")
    priority_labels = (
        cfg.get("todo", {}).get("priority_labels", {})
        if isinstance(cfg.get("todo"), dict) else {}
    ) or {}

    def _build_shortcut_map(nav_sections):
        """Build a flat shortcut -> path map from nav_sections.
        Normalizes shortcuts: "H" -> "h", "G B" -> "g b".
        """
        shortcut_map = {}
        # Static non-nav keys
        shortcut_map.update({
            "e": "/add?type=expense",
            "i": "/add?type=income",
            "/": "focus_search",
            "?": "show_help",
            "escape": "close_overlay",
        })
        for sec_id, sec_name, items in nav_sections:
            for url_path, tab_name, icon_name, label, shortcut in items:
                if shortcut:
                    norm = shortcut.lower().replace(" ", "")
                    path = "/" + url_path if url_path else "/"
                    shortcut_map[norm] = path
        return shortcut_map


    def _build_help_overlay(nav_sections):
        """Generate help overlay HTML from nav_sections (single source of truth)."""
        # Collect single-key shortcuts
        single_keys = []
        # Collect G-prefixed shortcuts with section grouping
        g_shortcuts = {}
        for sec_id, sec_name, items in nav_sections:
            for url_path, tab_name, icon_name, label, shortcut in items:
                if not shortcut:
                    continue
                if shortcut.startswith("G "):
                    # G-prefixed: extract the letter after "G "
                    letter = shortcut.split(" ")[1] if " " in shortcut else shortcut[1:]
                    if sec_name not in g_shortcuts:
                        g_shortcuts[sec_name] = []
                    g_shortcuts[sec_name].append((letter, label))
                elif shortcut:
                    single_keys.append((shortcut, label))

        # Build single-key table
        single_rows = "\n".join(
            f'<tr><td><kbd>{html.escape(k)}</kbd></td><td>{html.escape(v)}</td></tr>'
            for k, v in single_keys
        )

        # Build G-prefixed tables by section
        g_tables = []
        for section_name, shortcuts in g_shortcuts.items():
            rows = "\n".join(
                f'<tr><td><kbd>G</kbd> + <kbd>{html.escape(k)}</kbd></td><td>{html.escape(v)}</td></tr>'
                for k, v in shortcuts
            )
            g_tables.append(
                f'<div class="kb-section">\n'
                f'  <h3 class="kb-section-title">{html.escape(section_name)}</h3>\n'
                f'  <table class="kb-table">\n'
                f'    <thead><tr><th>Key</th><th>Action</th></tr></thead>\n'
                f'    <tbody>{rows}</tbody>\n'
                f'  </table>\n'
                f'</div>'
            )
        g_html = "\n".join(g_tables)

        return f'''<div id="kb-overlay" class="kb-overlay" onclick="if(event.target===this)closeKbHelp()" style="display:none;">
  <div class="kb-overlay-content">
    <div class="kb-header">
      <h2 class="kb-title">Keyboard Shortcuts</h2>
      <button class="kb-close" onclick="closeKbHelp()" aria-label="Close">✕</button>
    </div>

    <div class="kb-section">
      <h3 class="kb-section-title">Quick Navigation</h3>
      <table class="kb-table">
        <thead><tr><th>Key</th><th>Page</th></thead>
        <tbody>{single_rows}</tbody>
      </table>
    </div>

    {g_html}

  </div>
</div>'''

    nav_sections = get_navigation_sections()
    shortcut_map = _build_shortcut_map(nav_sections)
    return {
        "frozen": bool(getattr(sys, "frozen", False)),
        "desktop_mode": os.environ.get("DESKTOP_MODE") == "1",
        "pomo_minutes": pomo.get("duration_minutes", 25),
        "pomo_log": bool(pomo.get("log_sessions", True)),
        "sync_conflict_count": sync_conflict_count,
        "last_change": last_change,
        "favorites": favorites,
        "user_name": user_name,
        "priority_labels": priority_labels,
        "fav_urls": [f["url"] for f in favorites],
        "nav_sections": nav_sections,
        "mobile_nav_enabled": _as_bool(cfg.get("mobile_navigation", {}).get("enabled", True), True),
        "mobile_nav_items": get_mobile_navigation_items(cfg.get("mobile_navigation", {}), nav_sections),
        "shortcut_map": shortcut_map,
        "help_overlay_html": _build_help_overlay(nav_sections),
    }

def _wants_json():
    return (
        request.path.startswith("/api/")
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or request.accept_mimetypes.best == "application/json"
    )

@app.errorhandler(PTOSError)
def handle_ptos_error(e):
    if isinstance(e, ptos.FileBusyError):
        # Another writer holds this file's sidecar lock — a busy signal, not a
        # fault. Callers surface str(e) ("... is busy; try again") through
        # their existing per-request error display.
        return jsonify(ok=False, success=False, error=str(e)), 423
    app.logger.warning(f"PTOSError on {request.path}: {e}")
    if _wants_json():
        return jsonify({"success": False, "error": str(e)}), 500
    return render_template("error.html", message=str(e)), 500

@app.errorhandler(Exception)
def handle_unexpected_error(e):
    # @app.errorhandler(Exception) also matches every HTTPException (404, 405,
    # 413, ...), which would turn a missing page into a 500 and log a full
    # traceback for what is an ordinary result. Hand those back untouched so
    # Flask renders its normal status and only genuine faults reach the 500.
    if isinstance(e, HTTPException):
        return e
    app.logger.error(f"Unhandled exception on {request.path}: {e}", exc_info=True)
    if _wants_json():
        return jsonify({"success": False, "error": "Something went wrong."}), 500
    return render_template("error.html",
        message="Something went wrong. Check the server log for details."), 500

# ── Auth credential cache ────────────────────────────────────────────────────
# Basic auth re-sends the password on every request, and PBKDF2-SHA256 at
# 200k iterations costs ~120 ms per check — a phone pays that on every page.
# Verified credentials are cached in memory so the KDF runs once per credential
# per server run. The cache holds a KEYED digest (never the password) mapped to
# the stored value that verified it; because the stored value is part of the
# match, changing the password makes old entries stop matching on their own.
_AUTH_KEY = os.urandom(32)
_AUTH_CACHE = OrderedDict()
_AUTH_CACHE_MAX = 32
_AUTH_CACHE_LOCK = threading.Lock()


def _cred_digest(user, pw):
    return hmac.new(_AUTH_KEY, f"{user}\0{pw}".encode(), "sha256").hexdigest()


def clear_auth_cache():
    """Drop every cached credential (call when the password changes)."""
    with _AUTH_CACHE_LOCK:
        _AUTH_CACHE.clear()


def _cache_auth(digest, stored_pw):
    with _AUTH_CACHE_LOCK:
        _AUTH_CACHE[digest] = stored_pw
        _AUTH_CACHE.move_to_end(digest)
        while len(_AUTH_CACHE) > _AUTH_CACHE_MAX:
            _AUTH_CACHE.popitem(last=False)


def _check_auth(username, password):
    try:
        cfg = svc.get_config()
        auth = cfg.get("auth")
        if auth is None:
            return True
        if not auth.get("enabled", True):
            return True
        stored_user = auth.get("username", "")
        stored_pw = auth.get("password", "")
        # Username first: a wrong username then costs one cheap comparison
        # instead of a 200k-iteration PBKDF2, so unauthenticated floods do not
        # get a free CPU burner.
        if not username or not hmac.compare_digest(str(username), str(stored_user)):
            return False
        digest = _cred_digest(username, password)
        with _AUTH_CACHE_LOCK:
            if _AUTH_CACHE.get(digest) == stored_pw:
                _AUTH_CACHE.move_to_end(digest)
                return True
        if not ptos.verify_password(stored_pw, password):
            # Never cache a failure.
            return False
        if not ptos.is_hashed_password(stored_pw):
            # Legacy plaintext config: the password is now proven correct, so
            # replace it with a hash. Never fatal — a failure here must not
            # lock the user out of their own data.
            ptos.upgrade_auth_password(username, password)
            # Re-read what actually landed; cache only if it is now a hash, so
            # a still-plaintext value never gets cached as "verified".
            fresh = (svc.get_config().get("auth") or {}).get("password", "")
            if not ptos.is_hashed_password(fresh):
                return True
            stored_pw = fresh
        _cache_auth(digest, stored_pw)
        return True
    except Exception:
        return False

_original_exit = sys.exit

@app.before_request
def require_auth():
    if request.path.startswith("/static/"):
        return None
    auth = request.authorization
    if not _check_auth(auth.username if auth else "", auth.password if auth else ""):
        return Response(
            'PTOS — Access denied',
            401,
            {'WWW-Authenticate': 'Basic realm="PTOS"'}
        )

_STATE_CHANGING_METHODS = ("POST", "PUT", "PATCH", "DELETE")

@app.before_request
def _reject_cross_origin_writes():
    """CSRF guard: a state-changing request from another origin is refused.

    Cross-site `text/plain` POSTs need no CORS preflight and the browser
    attaches cached Basic-auth credentials, so JSON-only parsing alone
    cannot stop a drive-by form post. When an `Origin` header is present
    it must match this host (netloc, case-insensitive, including port);
    requests with no Origin — curl, CLI tools, non-browser clients — pass
    through, and a `null` Origin (sandboxed iframe) is rejected.
    """
    if request.method not in _STATE_CHANGING_METHODS:
        return None
    origin = request.headers.get("Origin")
    if not origin:
        return None
    try:
        netloc = urlsplit(origin).netloc
    except ValueError:
        netloc = ""
    if not netloc or netloc.lower() != request.host.lower():
        return jsonify(ok=False, error="Cross-origin request rejected"), 403
    return None

@app.before_request
def _activate_error_trap():
    sys.exit = svc._safe_exit

@app.teardown_request
def _deactivate_error_trap(exc):
    sys.exit = _original_exit

_TIME_OPTIONS_BASE = [
    ("Today","td"),("Yesterday","yd"),("This week","tw"),("Last week","lw"),
    ("This month","tm"),("Last month","lm"),("This quarter","tq"),
    ("Last quarter","lq"),("This year","ty"),("Last year","ly"),("All time","all"),
    ("Specific year","year"),("Specific month","month"),("Specific date","date"),("Date range","range"),
]
_YEAR_RANGE = list(range(dt.date.today().year - 10, dt.date.today().year + 1))

def _build_time_options():
    """Standard time options merged with custom cycles from config.toml."""
    opts = list(_TIME_OPTIONS_BASE)
    try:
        cycles = svc.get_config().get("cycles", {})
        for name in cycles:
            label = name.replace("_", " ").title()
            # insert before Custom (last entry)
            opts.insert(-1, (label, name))
            opts.insert(-1, (f"{label} -1", f"{name}-1"))
    except Exception:
        pass
    return opts

def _get_time_options():
    return _build_time_options()

def _habit_time_options():
    """Time window options for habits: monthly/quarterly/yearly/all + month/range pickers.
    Excludes tiny windows (today/yesterday/this,last week) that look broken on a week grid."""
    keep = {"tm", "lm", "tq", "lq", "ty", "ly", "all", "month", "range"}
    opts = [(label, code) for label, code in _build_time_options() if code in keep]
    try:
        for name in svc.get_config().get("cycles", {}):
            label = name.replace("_", " ").title()
            opts.insert(-1, (label, name))
            opts.insert(-1, (f"{label} -1", f"{name}-1"))
    except Exception:
        pass
    return opts

# module-level for templates — refreshed per-request in routes that need it
TIME_OPTIONS = _build_time_options()
_TIME_DICT   = dict(TIME_OPTIONS)

def _now_str():
    return dt.datetime.now().strftime("%a %d %b")

def _safe_return_to(raw, default="/"):
    r"""Validate a return_to value, falling back to `default` when unusable.

    Delegates to the shared internal-URL validator (`svc._valid_fav_url`)
    so return_to and favourites can never drift: backslashes and control
    characters are rejected (browsers treat `\` like `/` and strip
    tabs/newlines, so `/\evil.com` would resolve off-site).
    """
    if not raw or not isinstance(raw, str) or not svc._valid_fav_url(raw):
        return default
    return raw.strip()

def _after_save_target(raw):
    """Where to send the user once a record add/edit/convert is done.

    Browse is never a landing spot. It used to be the fallback (and the
    Referer for edits started from a record table there, since those links
    pass return_to explicitly), so saving a record dropped the user on the
    results grid instead of somewhere they can see the result. Browse now
    resolves to home; every other origin — home, board, entity, due, the
    convert page — is honoured as-is.
    """
    target = _safe_return_to(raw, default=url_for("home"))
    if target.split("?", 1)[0].rstrip("/") == url_for("browse_get"):
        return url_for("home")
    return target

def _build_period_label(time_code, custom_time, cycles, from_date=None, to_date=None):
    """Human-readable label from a time code (delegates to svc)."""
    return svc.build_period_label(time_code, custom_time, cycles,
                                  from_date=from_date, to_date=to_date)

_TIME_LONG_TO_SHORT = {long: short for short, long in ptos._TIME_ALIASES.items()}

def _picker_time_params(time_code):
    """Map a configured/effective time keyword to the (time, custom_time)
    query params the Queries time picker understands, or (None, None).

    Threshold config stores long keywords (`time = "this-month"`) that
    `resolve_time` accepts but `TimePicker.setTime` silently drops (it only
    matches `<select>` option values), so a raw value would run the query in
    the picker's default window instead of the threshold's. Literal
    YYYY/YYYY-MM/YYYY-MM-DD become the picker's year/month/date modes plus a
    `custom_time`; `range` is omitted (we hold no from/to dates)."""
    if not time_code:
        return None, None
    code = _TIME_LONG_TO_SHORT.get(time_code, time_code)
    if re.fullmatch(r"\d{4}", code):
        return "year", code
    if re.fullmatch(r"\d{4}-\d{2}", code):
        return "month", code
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", code):
        return "date", code
    valid = {c for _, c in _build_time_options()}
    if code in valid:
        return code, None
    return None, None

def _threshold_query_url(t):
    """Deep link that runs a threshold's referenced query/metric on /queries,
    in the same window the status was computed over. Empty string when the
    threshold has no usable metric (error rows render as plain divs)."""
    metric = (t.get("metric") or "").strip()
    if not metric:
        return ""
    kind = t.get("metric_kind") or "q"
    url = f"/queries?run={quote(metric)}&kind={kind}"
    picker, custom = _picker_time_params(t.get("time"))
    if picker:
        url += f"&time={picker}"
        if custom:
            url += f"&custom_time={quote(custom)}"
    return url

def _decorate_thresholds(data):
    """Attach query_url to each threshold status dict (shared by home and
    /thresholds so both render the same clickable rows)."""
    for t in data:
        t["query_url"] = _threshold_query_url(t)
    return data


def _decorate_time_picker(data):
    data["time_options"] = [
        {"label": label, "value": code}
        for label, code in _get_time_options()
    ]
    data["year_range"] = [_YEAR_RANGE[0], _YEAR_RANGE[-1]]
    return data

def _build_field_types(schema):
    """Field-name → type flags for RecordTable (delegates to svc)."""
    return svc.build_field_types(schema)

def _global_dimensions(schema):
    """Union of dimension fields across all types (cross-type group/sort for Browse).

    Mirrors api_type_fields' dimension rule: exclude non-dimension and int fields,
    then always include date/day/month/year."""
    bad = set(svc.non_dimension_fields())
    dims = set()
    fields = dict(schema.get("fields", {}))
    for tdef in schema.get("type", {}).values():
        for fname, fdef in tdef.get("fields", {}).items():
            if isinstance(fdef, dict) and fname not in fields:
                fields[fname] = fdef
    for fname, fdef in fields.items():
        if not isinstance(fdef, dict):
            continue
        if fname in bad or fdef.get("type") == "int":
            continue
        dims.add(fname)
    for vf in ("date", "day", "month", "year"):
        dims.add(vf)
    return sorted(dims)

def _build_field_defs(schema, rtype, current_record=None):
    if not rtype: return []
    type_schema  = schema.get("type", {}).get(rtype, {})
    required     = type_schema.get("required", [])
    conditions   = type_schema.get("conditions", {})   # {field: {when: {k: v}}}

    # collect regular fields — skip derived (virtual, computed at query time, never entered)
    all_fields = list(required)
    for f, fdef in type_schema.get("fields", {}).items():
        if f in all_fields:
            continue
        global_meta = schema.get("fields", {}).get(f, {})
        type_scoped = fdef if isinstance(fdef, dict) else {}
        if (isinstance(global_meta, dict) and "derived" in global_meta) or \
           "derived" in type_scoped:
            continue
        all_fields.append(f)

    # conditional fields are real user-entered fields — shown/hidden by condition
    for f in conditions:
        if f not in all_fields:
            all_fields.append(f)

    parent_fields  = {
        fd.get("parent")
        for fd in type_schema.get("fields", {}).values()
        if isinstance(fd, dict) and fd.get("parent")
    }
    tag_triggers = set(type_schema.get("tags", {}).keys())
    # fields that are keys in any condition's "when" block — changing them
    # may show/hide conditional fields, so they need onParentChange wired up
    condition_triggers = {
        k
        for rule in conditions.values()
        for k in rule.get("when", {}).keys()
    }
    defs   = []
    record = current_record or {}
    for fname in all_fields:
        if fname == "tag": continue
        field_meta = schema.get("fields", {}).get(fname, {})
        is_int      = isinstance(field_meta, dict) and field_meta.get("type") == "int"
        is_date     = isinstance(field_meta, dict) and field_meta.get("type") == "date"
        is_month    = isinstance(field_meta, dict) and field_meta.get("type") == "month"
        is_datetime = isinstance(field_meta, dict) and field_meta.get("type") == "datetime"
        unit       = field_meta.get("unit", "") if isinstance(field_meta, dict) else ""
        field_def  = type_schema.get("fields", {}).get(fname, {})
        parent     = field_def.get("parent") if isinstance(field_def, dict) else None
        has_parent = bool(parent)
        is_parent             = fname in parent_fields
        is_tag_trigger        = fname in tag_triggers
        is_condition_trigger  = fname in condition_triggers

        # show_when: {} = always visible; {k: v} = hide until condition is met
        cond_rule = conditions.get(fname, {})
        show_when = cond_rule.get("when", {}) if cond_rule else {}
        # skip conditional fields whose condition is not currently met —
        # avoids showing fit when outcome=deferred on initial render.
        # JS on the template side can re-request field defs when outcome changes.
        if show_when and not all(
            record.get(k) == v for k, v in show_when.items()
        ):
            continue

        if parent:
            parent_val = record.get(parent, "")
            options    = svc.resolve_options_for_value(type_schema, fname, parent_val)
            option_source = "parent_dependent"
            parent_options = list(field_def.get("options", {}).keys()) if isinstance(field_def.get("options"), dict) else []
            shared_key = ""
        else:
            options = svc.resolve_options(schema, type_schema, fname) or []
            if field_def.get("use"):
                option_source = "shared"
                shared_key = field_def["use"].split(".", 1)[1]
                parent_options = []
            elif isinstance(field_def.get("options"), list):
                option_source = "flat"
                shared_key = ""
                parent_options = []
            else:
                option_source = "none"
                shared_key = ""
                parent_options = []
        
        has_options = bool(options) or option_source in ("parent_dependent", "shared")
        
        defs.append({
            "name":           fname,
            "required":       fname in required,
            "options":        options,
            "has_options":    has_options,
            "option_source":  option_source,
            "shared_key":      shared_key,
            "parent_options": parent_options,
            "type_name":       rtype,
            "is_int":         is_int,
            "is_date":        is_date,
            "is_month":       is_month,
            "is_datetime":    is_datetime,
            "unit":           unit,
            "parent":         parent or "",
            "has_parent":     has_parent,
            "is_parent":            is_parent,
            "is_tag_trigger":       is_tag_trigger,
            "is_condition_trigger": is_condition_trigger,
            "show_when":            show_when,
        })
    return defs


def _build_global_field_defs(schema, current_record=None):
    """Build field def dicts for [global_fields] — rendered in collapsible panel."""
    record = current_record or {}
    defs = []
    for fname, fdef in schema.get("global_fields", {}).items():
        if not isinstance(fdef, dict):
            continue
        defs.append({
            "name":    fname,
            "options": fdef.get("options", []),
            "is_int":  fdef.get("type") == "int",
            "unit":    fdef.get("unit", ""),
            "value":   record.get(fname, ""),
        })
    return defs


def _strip_and_validate_record(schema, record, label):
    """Strip metadata keys + validate a preset record (delegates to svc)."""
    return svc.strip_and_validate_record(schema, record, label)


def _resolve_multi_preset(name):
    """Resolve a multi-record preset (delegates to svc)."""
    return svc.resolve_multi_preset(name)


def _resolve_preset_records(name):
    """Resolve a multi/instant preset into records (delegates to svc)."""
    return svc.resolve_preset_records(name)


def _multi_presets():
    """Multi-record preset map (delegates to svc)."""
    return svc.get_multi_presets()


def _instant_presets():
    """Names of instant single presets (delegates to svc)."""
    return svc.get_instant_presets()


# ------------------------------------------------------------
# Home
# ------------------------------------------------------------

@app.route("/")
def home():
    import tomli_w
    cfg = svc.get_config()
    quick_n = cfg.get("home", {}).get("quick_presets", 10)
    cycles = cfg.get("cycles", {})

    queries = {}
    dashboards = {}
    due_configs = {}
    try:
        queries = svc.get_queries()
        dashboards = queries.get("dashboards", {})
        if not isinstance(dashboards, dict):
            dashboards = {}
        for k, v in queries.items():
            if k.startswith("due.") and isinstance(v, dict):
                due_configs[k[4:]] = v
    except Exception:
        log.exception("Failed to load queries for home page")

    selected_due = request.args.get("due") or "default"
    if selected_due != "default" and selected_due not in due_configs:
        selected_due = "default"

    default_db = cfg.get("dashboard", {}).get("default")
    db_name = (request.args.get("dashboard")
               or (default_db if default_db in dashboards else None)
               or next(iter(dashboards), None))

    time_param  = request.args.get("time", None)
    custom_time = request.args.get("custom_time", "")
    from_date   = request.args.get("from_date") or None
    to_date     = request.args.get("to_date") or None
    if from_date:
        time_code = "range"
        use_window = True
    elif time_param in ("custom", "year", "month", "date") and custom_time and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", custom_time):
        time_code = custom_time
        use_window = True
    else:
        time_code = time_param or "tm"
        use_window = time_param is not None

    def _time_spec(spec):
        if from_date:
            spec["from_date"] = from_date
            if to_date:
                spec["to_date"] = to_date
        else:
            spec["time"] = time_code
        return spec

    note = svc.svc_get_home_note()
    if note["mode"] == "note":
        params = {}
        if due_configs:
            params["due"] = {"from": "default", "to": selected_due}
        if db_name and db_name in dashboards:
            base = default_db if default_db in dashboards else db_name
            params["dashboard"] = {"from": base, "to": db_name}
        source = {"path": note["path"], "rev": note["rev"],
                  "source": "note", "content": note["content"],
                  "params": params,
                  "created": note.get("created", False)}
        banner = ("Your home page is now a note you can edit."
                  if note.get("created") else None)
        return render_template("home.html",
            tab="home", title="Home", now=_now_str(),
            home_note=True, home_source=source, banner=banner,
            has_dashboards=bool(dashboards) and bool(db_name),
            due_configs=list(due_configs.keys()),
            selected_due=selected_due,
            time_options=_get_time_options(),
            year_range=_YEAR_RANGE,
            current_time=request.args.get("time", ""),
            custom_time=request.args.get("custom_time", ""),
            from_date=request.args.get("from_date", ""),
            to_date=request.args.get("to_date", ""))

    specs = []

    def _add(section, spec):
        specs.append({"section": section, "kind": str(spec.get("view", "")),
                      "body": tomli_w.dumps(spec)})

    if db_name and db_name in dashboards:
        d = {"view": "dashboard", "name": db_name}
        if use_window:
            _time_spec(d)
        _add("overview", d)
    if ptos.get_thresholds():
        _add("overview", _time_spec({"view": "threshold", "title": "Thresholds"}))
    if due_configs:
        _add("attention", {"view": "due", "name": selected_due,
                           "title": "Overdue Records", "limit": 5})
    _add("attention", {"view": "todo_summary", "title": "Todos"})
    _add("attention", {"view": "journal", "title": "Journal"})
    _add("quickadd", {"view": "capture", "title": "Capture"})
    freq, rem = svc.get_frequent_presets(quick_n)
    if freq:
        _add("quickadd", {"view": "quick_add", "title": "Quick Add"})
    if svc.get_multi_presets():
        _add("quickadd", {"view": "quick_add_multi", "title": "Quick Add (multi)"})
    r = {"view": "records", "limit": 8, "where": []}
    if use_window:
        _time_spec(r)
        r["title"] = ("Records · "
                      + svc.build_period_label(time_code, custom_time, cycles,
                                               from_date=from_date,
                                               to_date=to_date))
    else:
        r["time"] = "td"
        r["title"] = "Today's Records"
    _add("today", r)

    banner = None
    if note.get("reason") == "create_failed":
        banner = ("Couldn't create your home note — "
                  "showing the default view.")
    elif note.get("reason") == "missing":
        banner = ("The home page note is gone — "
                  "showing the default view.")

    return render_template("home.html",
        tab="home", title="Home", now=_now_str(),
        home_note=False, home_source=None, banner=banner,
        widget_specs=specs,
        has_dashboards=bool(dashboards) and bool(db_name),
        due_configs=list(due_configs.keys()), selected_due=selected_due,
        time_options=_get_time_options(),
        year_range=_YEAR_RANGE,
        current_time=request.args.get("time", ""),
        custom_time=request.args.get("custom_time", ""),
        from_date=request.args.get("from_date", ""),
        to_date=request.args.get("to_date", ""))


@app.route("/api/home/set", methods=["POST"])
def api_home_set():
    body = request.get_json(silent=True)
    if body is None:
        return jsonify(ok=False, error="JSON body required"), 400
    try:
        path = svc.svc_set_home_page_for(body.get("path") or "")
        return jsonify(ok=True, path=path)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e)), 400
    except Exception as e:
        log.exception("home set failed")
        return jsonify(ok=False, error=str(e)), 500


@app.route("/api/home/reset", methods=["POST"])
def api_home_reset():
    body = request.get_json(silent=True)
    if body is None:
        return jsonify(ok=False, error="JSON body required"), 400
    try:
        return jsonify(svc.svc_reset_home_note())
    except PTOSError as e:
        return jsonify(ok=False, error=str(e)), 400
    except Exception as e:
        log.exception("home reset failed")
        return jsonify(ok=False, error=str(e)), 500


# ------------------------------------------------------------
# Due
# ------------------------------------------------------------

@app.route("/due")
def due_page():
    due_name = request.args.get("due", None)  # Select which due config
    days = request.args.get("days", None)
    days_int = int(days) if days is not None else None
    
    # Get all due configs for the tabs
    due_configs = {}
    try:
        queries = svc.get_queries()
        for k, v in queries.items():
            if k.startswith("due.") and isinstance(v, dict):
                due_configs[k[4:]] = v
    except Exception:
        log.exception("Failed to load queries for due page")
    
    no_config = False
    if not due_configs:
        no_config = True
        rows = []; days_used = 7; error = None; used_due = due_name or "default"
    else:
        try:
            data = svc.get_due(config_name=due_name if due_name and due_name != "default" else None, days_override=days_int)
            rows = data["rows"]
            days_used = data["days"]
            used_due = data.get("config") or (due_name or "default")
            error = None
        except PTOSError as e:
            rows = []; days_used = 7; error = str(e); used_due = due_name or "default"
    return_to = "/due" + (f"?{request.query_string.decode()}" if request.query_string else "")
    if request.args.get("legacy") == "1":
        return render_template("due.html", tab="due", title="Due List",
            now=_now_str(), rows=rows, days=days_used, error=error,
            due_configs=list(due_configs.keys()), selected_due=used_due,
            no_config=no_config, return_to=return_to)

    page_error = None
    page_data = None
    embed_spec = {"view": "due", "name": used_due}
    if days is not None:
        embed_spec["days"] = days
    if not no_config:
        try:
            page_data = svc.resolve_embed(embed_spec)
        except PTOSError as e:
            page_error = str(e)
    else:
        page_error = "No due list is configured. Use Configure to create one."
    embed_body = 'view = "due"\nname = ' + json.dumps(used_due)
    if days is not None:
        embed_body += "\ndays = " + json.dumps(str(days))
    select_controls = [
        {"label": "Due view", "param": "due", "body_key": "name", "value": used_due,
         "options": [("Default", "default")] +
                    [(n.replace("_", " "), n) for n in due_configs]},
        {"label": "Days", "param": "days", "value": str(days) if days is not None else str(days_used),
         "options": [("All", "0"), ("1+ days", "1"), ("7+ days", "7"), ("14+ days", "14")]},
    ]
    return render_template("page_shell.html",
        tab="due", title="Due List", page_title="Due List", now=_now_str(),
        configure_url="/query-builder?section=due&edit=" + quote(str(used_due)),
        time_options=[], time_value="", custom_time="", from_date="", to_date="",
        year_range=_YEAR_RANGE, page_data=page_data or {},
        page_spec={"body": embed_body, "kind": "due"},
        page_state={"error": page_error}, select_controls=select_controls,
        due_configs=list(due_configs.keys()))


# ------------------------------------------------------------
# Todo
# ------------------------------------------------------------

@app.route("/todo")
def todo_page():
    saved_views = svc.get_todo_views()
    requested_view = request.args.get("view", "").strip()
    selected_view = requested_view if requested_view in saved_views else ""
    saved_view = saved_views.get(selected_view, {})
    has_prj_param = "project" in request.args or "project" in saved_view
    project = request.args.get("project", saved_view.get("project")) or None
    context = request.args.get("context", saved_view.get("context"))
    pri = request.args.get("priority", saved_view.get("priority"))
    due_filter = request.args.get("due", saved_view.get("due"))
    search = request.args.get("search", saved_view.get("search"))
    linked_to = request.args.get("linked_to", saved_view.get("linked_to"))
    area = request.args.get("area", saved_view.get("area"))
    attrs_filter = {}
    saved_attrs = saved_view.get("attrs")
    if isinstance(saved_attrs, dict):
        attrs_filter.update(saved_attrs)
    for arg_key, arg_value in request.args.items():
        if arg_key.startswith("attr_") and arg_value:
            attrs_filter[arg_key[5:]] = arg_value
    groupby = request.args.get("groupby", saved_view.get("groupby", "timeline"))
    sort = request.args.get("sort", saved_view.get("sort"))
    todo_cfg = svc.get_config().get("todo", {})
    hide_routines_cfg = bool(todo_cfg.get("hide_routines", False))
    hide_routines = bool(project and project.startswith("-")) or (
        not has_prj_param and bool(saved_view.get("hide_routines", hide_routines_cfg)))

    priority_labels = todo_cfg.get("priority_labels", {})

    widget_spec = {
        "view": "todo", "groupby": groupby,
        "include_done": bool(saved_view.get("include_done", True)),
        "hide_routines": bool(hide_routines), "limit": 500,
    }
    if selected_view:
        widget_spec["name"] = selected_view
    for key, value in (("project", project), ("context", context),
                       ("priority", pri), ("due", due_filter),
                       ("search", search), ("linked_to", linked_to),
                       ("area", area), ("sort", sort)):
        if key in request.args:
            widget_spec[key] = request.args.get(key, "")
        elif value and not selected_view:
            widget_spec[key] = value
    if attrs_filter:
        widget_spec["attrs"] = attrs_filter
    embed_body = "\n".join(
        key + " = " + ("true" if value is True else
                       "false" if value is False else json.dumps(value))
        for key, value in widget_spec.items())
    try:
        page_data = svc.resolve_embed(widget_spec)
        page_error = None
    except PTOSError as e:
        page_data = None
        page_error = str(e)

    projects = []
    contexts = []
    attrs = {}
    all_priorities = sorted({
        todo.get("priority", "")
        for group in (page_data or {}).get("groups", [])
        for todo in group.get("todos", [])
        if todo.get("priority")
    })
    try:
        projects = svc.get_todo_projects()
        contexts = svc.get_todo_contexts()
        attrs = svc.get_todo_attributes_with_fallback()
    except PTOSError as e:
        if page_error is None:
            page_error = str(e)

    return render_template("page_shell.html", tab="todo", title="Todos",
        page_title="Todos", now=_now_str(), configure_url="",
        time_options=[], time_value="", custom_time="", from_date="", to_date="",
        year_range=_YEAR_RANGE, page_data=page_data or {},
        projects=projects, contexts=contexts, attrs=attrs,
        priority_labels=priority_labels,
        show_delete=True,
        show_complete=True,
        page_spec={"body": embed_body, "kind": "todo"},
        page_toolbar="todo", page_state={
            "error": page_error,
            "todo": {
                "projects": projects, "contexts": contexts, "attrs": attrs,
                "views": saved_views, "selected_view": selected_view,
                "priorities": all_priorities,
                "priority_labels": priority_labels,
                "filters": {"project": project or "", "context": context or "",
                            "priority": pri or "", "due": due_filter or "",
                            "search": search or "", "linked_to": linked_to or "",
                            "area": area or "", "attrs": attrs_filter},
                "groupby": groupby, "sort": sort or "default",
                "include_done": bool(saved_view.get("include_done", True)),
                "hide_routines": bool(hide_routines),
                "hide_routines_config": hide_routines_cfg,
            },
        }, error=page_error, select_controls=[])


@app.route("/todo/add", methods=["POST"])
def todo_add():
    data = request.get_json(silent=True) or {}
    text = data.get("text", "").strip()
    if not text:
        return jsonify(ok=False, error="No text provided")
    try:
        result = svc.add_todo_line(text)
        return jsonify(ok=True, todo=result["todo"])
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/todo/complete", methods=["POST"])
def todo_complete():
    data = request.get_json(silent=True) or {}
    line_no = data.get("line_no")
    if not line_no:
        return jsonify(ok=False, error="No line_no provided")
    try:
        resp = svc.complete_todo_by_line(int(line_no), expect=data.get("expect"))
        return jsonify(ok=True, done_line_no=resp.get("done_line_no"),
                       done_raw=resp.get("done_raw"))
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/todo/undo", methods=["POST"])
def todo_undo():
    data = request.get_json(silent=True) or {}
    line_no = data.get("line_no")
    if not line_no:
        return jsonify(ok=False, error="No line_no provided")
    try:
        svc.undo_todo_by_line(int(line_no), expect=data.get("expect"))
        return jsonify(ok=True)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/todo/delete", methods=["POST"])
def todo_delete():
    data = request.get_json(silent=True) or {}
    line_no = data.get("line_no")
    if not line_no:
        return jsonify(ok=False, error="No line_no provided")
    try:
        svc.delete_todo_by_line(int(line_no), expect=data.get("expect"))
        return jsonify(ok=True)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/todo/edit", methods=["POST"])
def todo_edit():
    data = request.get_json(silent=True) or {}
    line_no = data.get("line_no")
    updates = data.get("updates", {})
    if not line_no:
        return jsonify(ok=False, error="No line_no provided")
    try:
        result = svc.edit_todo_by_line(int(line_no), updates,
                                       expect=data.get("expect"))
        return jsonify(ok=True, todo=result["todo"])
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/todo/bulk-edit", methods=["POST"])
def todo_bulk_edit():
    data = request.get_json(silent=True) or {}
    line_nos = data.get("line_nos", [])
    updates = data.get("updates", {})
    if not line_nos:
        return jsonify(ok=False, error="No tasks selected")
    try:
        result = svc.bulk_edit_todos([int(ln) for ln in line_nos], updates,
                                     expects=data.get("expects"))
        return jsonify(ok=True, count=result["count"])
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/todo/delete-done", methods=["POST"])
def todo_delete_done():
    data = request.get_json(silent=True) or {}
    line_no = data.get("line_no")
    if not line_no:
        return jsonify(ok=False, error="No line_no provided")
    try:
        svc.delete_done_todo_by_line(int(line_no), expect=data.get("expect"))
        return jsonify(ok=True)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/todo/edit-done", methods=["POST"])
def todo_edit_done():
    data = request.get_json(silent=True) or {}
    line_no = data.get("line_no")
    updates = data.get("updates", {})
    if not line_no:
        return jsonify(ok=False, error="No line_no provided")
    try:
        result = svc.edit_done_todo_by_line(int(line_no), updates,
                                            expect=data.get("expect"))
        return jsonify(ok=True, todo=result["todo"])
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


_REC_LABELS = {
    "1d": "daily", "1w": "weekly", "2w": "biweekly",
    "1m": "monthly", "2m": "bimonthly", "3m": "quarterly", "1y": "yearly",
}
_UNIT_SUFFIX = {"d": "days", "w": "weeks", "m": "months", "y": "years"}


@app.route("/areas")
def areas_index():
    areas = svc.get_areas_with_counts()
    return render_template("areas.html", tab="areas", areas=areas, title="Areas")


@app.route("/api/areas/create-page", methods=["POST"])
def api_areas_create_page():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(ok=False, error="JSON body required"), 400
    try:
        result = svc.svc_create_area_page(data.get("area", ""))
    except PTOSError as e:
        return jsonify(ok=False, error=str(e)), 400
    return jsonify(ok=True, **result)


def _fmt_rec(rec):
    if not rec:
        return ""
    strict = rec.startswith("+")
    val = rec.lstrip("+")
    prefix = "strict " if strict else ""
    label = _REC_LABELS.get(val)
    if label:
        return prefix + label
    m = re.match(r"^(\d+)([dwmy])$", val)
    if m:
        return prefix + f"every {m.group(1)} {_UNIT_SUFFIX[m.group(2)]}"
    return rec


def _now_time_str():
    return dt.datetime.now().strftime("%H:%M")


def _period_of_time(ts):
    try:
        hour = int(ts.split(":")[0])
    except (ValueError, AttributeError, IndexError):
        return "morning"
    if hour < 12:
        return "morning"
    if hour < 17:
        return "afternoon"
    if hour < 21:
        return "evening"
    return "night"


def _fmt_ampm(time_str):
    if not time_str:
        return ""
    try:
        h, m = time_str.split(":", 1)
        hour = int(h)
        int(m)
    except (ValueError, AttributeError):
        return time_str
    period = "AM" if hour < 12 else "PM"
    hour12 = hour % 12 or 12
    return f"{hour12}:{m} {period}"


@app.route("/routines")
def routines_page():
    buckets = svc.get_todos_bucketed()
    today = dt.date.today()
    now_time = _now_time_str()
    all_open = buckets.get("overdue", []) + buckets.get("today", [])
    routine_todos = [t for t in all_open if "+routine" in t.projects]
    done_todos, _ = svc.ptos_todo.load_todos(ptos.DONE_PATH)
    done_routines = [t for t in done_todos
                     if "+routine" in t.projects and t.completed_date == today]
    routine_items = routine_todos + done_routines
    cards = {}
    _VALID_CARDS = {"morning", "afternoon", "evening", "night"}
    for t in routine_items:
        contexts = t.contexts if t.contexts else ["other"]
        for ctx in contexts:
            key = ctx.lstrip("@")
            cards.setdefault(key, []).append(t)
    cards = {k: v for k, v in cards.items() if k in _VALID_CARDS or k == "other"}
    for k in cards:
        cards[k].sort(key=lambda t: (t.due_time is None, t.due_time or "99:99", t.due or today, t.priority or "Z", t.description))
    _SECTION_ORDER = ["morning", "afternoon", "evening", "night"]
    def _section_sort_key(name):
        if name == "other":
            return (2, 0, name)
        try:
            return (0, _SECTION_ORDER.index(name), name)
        except ValueError:
            return (1, 0, name)
    cards = dict(sorted(cards.items(), key=lambda kv: _section_sort_key(kv[0])))

    def _time_to_min(ts):
        parts = ts.split(":")
        return int(parts[0]) * 60 + int(parts[1])

    timed = [t for t in routine_items if t.due_time]
    timed.sort(key=lambda t: t.due_time)
    untimed = [t for t in routine_items if not t.due_time]
    untimed.sort(key=lambda t: (t.priority or "Z", t.description))

    _CTX_PALETTE = ["ctx-blue", "ctx-orange", "ctx-green", "ctx-purple", "ctx-teal", "ctx-rose"]

    def _first_proj(t):
        for p in t.projects:
            if p != "+routine":
                return p
        return None

    seen_projs = []
    for t in routine_items:
        p = _first_proj(t)
        if p and p not in seen_projs:
            seen_projs.append(p)
    project_colors = {}
    for i, name in enumerate(seen_projs):
        project_colors[name] = _CTX_PALETTE[i % len(_CTX_PALETTE)]
    color_legend = [(name, project_colors[name]) for name in seen_projs]
    color_legend.append(("other", "ctx-other"))
    row_colors = {t.line_no: project_colors.get(_first_proj(t), "ctx-other") for t in routine_items}

    now_min = _time_to_min(now_time)
    hour_px = 120
    _MIN_BLOCK_H = 56
    _BLOCK_GAP = 2
    block_data = []
    first_hour = 0
    last_hour = 23
    if timed:
        first_hour = _time_to_min(timed[0].due_time) // 60
        last_end_min = _time_to_min(timed[-1].due_time) + 30
        last_hour = (last_end_min + 59) // 60
        for i, t in enumerate(timed):
            t_min = _time_to_min(t.due_time)
            if i + 1 < len(timed):
                gap = _time_to_min(timed[i + 1].due_time) - t_min
                dur = min(gap, 60)
            else:
                dur = 30
            block_data.append({
                "line_no": t.line_no, "description": t.description,
                "raw_line": t.raw_line,
                "due_time": t.due_time, "priority": t.priority or "",
                "context": (t.contexts[0].lstrip("@") if t.contexts else "other"),
                "color": project_colors.get(_first_proj(t), "ctx-other"),
                "top": int((t_min - first_hour * 60) * hour_px / 60),
                "height": max(int(dur * hour_px / 60), _MIN_BLOCK_H),
                "is_past": (not t.done) and t_min < now_min,
                "overdue": (not t.done) and bool(t.due and t.due < today),
                "done": t.done,
                "projects": t.projects, "contexts": t.contexts or [],
                "due": t.due.isoformat() if t.due else "",
                "threshold": t.threshold.isoformat() if t.threshold else "",
                "threshold_time": t.threshold_time or "",
                "rec": t.rec or "", "id": t.id or "",
                "links": t.links if t.links else [],
            })
        for i in range(1, len(block_data)):
            prev_bottom = block_data[i - 1]["top"] + block_data[i - 1]["height"]
            if block_data[i]["top"] < prev_bottom + _BLOCK_GAP:
                block_data[i]["top"] = prev_bottom + _BLOCK_GAP
    hour_span_px = (last_hour - first_hour + 1) * hour_px
    last_bottom = block_data[-1]["top"] + block_data[-1]["height"] if block_data else 0
    total_height = max(hour_span_px, last_bottom + 8)
    now_top = int((now_min - first_hour * 60) * hour_px / 60)
    show_now = first_hour * 60 <= now_min <= (last_hour + 1) * 60

    return render_template("routines.html", tab="routines",
                           title="Routines", cards=cards, today=today,
                           now_time=now_time,
                           now_context=_period_of_time(now_time),
                           fmt_ampm=_fmt_ampm,
                           fmt_rec=_fmt_rec,
                           timed=timed, untimed=untimed,
                           block_data=block_data,
                           color_legend=color_legend, row_colors=row_colors,
                           first_hour=first_hour, last_hour=last_hour,
                           hour_px=hour_px, total_height=total_height,
                           now_top=now_top, show_now=show_now,
                            projects=svc.get_todo_projects(),
                            contexts=svc.get_todo_contexts(),
                            attrs=svc.get_todo_attributes_with_fallback(),
                            priority_labels=svc.get_config().get("todo", {}).get("priority_labels", {}))



# ------------------------------------------------------------
# Add Record
# ------------------------------------------------------------

@app.route("/add", methods=["GET"])
def add_get():
    try:
        schema = svc.get_schema()
    except PTOSError:
        schema = {"types": {"allowed": []}}
    types   = schema.get("types", {}).get("allowed", [])
    presets = {k: v for k, v in svc.get_presets().items()
               if not (isinstance(v, dict) and ("alias" in v or "records" in v))}
    quick_n = svc.get_config().get("home", {}).get("quick_presets", 10)
    freq_presets, rem_presets = svc.get_frequent_presets(quick_n)
    multi_presets = _multi_presets()
    instant_presets = _instant_presets()
    selected_type = request.args.get("type", "")
    preset_name   = request.args.get("preset", "")
    field_values  = {k: v for k, v in request.args.items()
                     if k not in ("type","preset","date")}
    if "tag" in request.args:
        field_values["tag"] = request.args.getlist("tag")
    if preset_name and not selected_type:
        pd = svc.get_presets().get(preset_name, {})
        if isinstance(pd, dict) and "alias" in pd:
            pd = svc.get_presets().get(pd["alias"], {})
        if pd:
            selected_type = pd.get("type", "")
            for k, v in pd.items():
                if k != "type" and k not in field_values: field_values[k] = v
    
    # Get history defaults to pre-populate form - this also provides context
    # for resolving parent->child field options correctly
    history_defaults = {}
    history_filtered_tags = []  # Tags filtered by current field cascade
    if selected_type:
        try:
            # Build initial context from history defaults + field_values
            temp_history = svc.get_history_suggestions(selected_type)
            history_defaults = temp_history.get("field_defaults", {})
        except Exception:
            pass
    
    # Merge history defaults with field_values (field_values/preset takes priority)
    initial_context = {**history_defaults, **field_values}
    
    # Get filtered history tags based on current cascade context
    if selected_type:
        try:
            history_with_context = svc.get_history_suggestions(selected_type, initial_context)
            history_filtered_tags = history_with_context.get("filtered_tags", [])
        except Exception:
            pass
    
    field_defs  = _build_field_defs(schema, selected_type, initial_context)
    global_field_defs = _build_global_field_defs(schema, field_values)
    tag_options = []
    tag_context = []
    if selected_type:
        ts = schema.get("type", {}).get(selected_type, {})
        tag_options = svc.resolve_tags(schema, ts, initial_context)
        tag_context = svc.get_tag_context(selected_type, field_values)
    return_to = _safe_return_to(
        request.args.get("return_to") or request.referrer,
        default=url_for("browse_get"))
    return render_template("add.html",
        tab="add", title="Add Record", now=_now_str(),
        types=types, frequent_presets=freq_presets, remaining_presets=rem_presets,
        multi_presets=multi_presets,
        instant_presets=instant_presets,
        preset_name=preset_name,
        selected_type=selected_type, field_defs=field_defs,
        global_field_defs=global_field_defs,
        tag_options=tag_options, history_tags=history_filtered_tags,
        tag_context=tag_context,
        field_values=field_values,
        today=dt.date.today().isoformat(),
        msg=None, msg_type=None, last_line=None, return_to=return_to)

def _norm_form_value(schema, rtype, field, value):
    """Normalize a submitted field value to a single token when the field is a
    token (tag/option/id/links), leaving free-text verbatim so
    build_record_line can quote it."""
    return (ptos.normalize_field_value(value)
            if ptos.is_token_field(schema, rtype, field) else value)


@app.route("/add", methods=["POST"])
def add_post():
    try:
        schema = svc.get_schema()
    except PTOSError:
        schema = {"types": {"allowed": []}}
    types  = schema.get("types", {}).get("allowed", [])
    presets = {k: v for k, v in svc.get_presets().items()
               if not (isinstance(v, dict) and ("alias" in v or "records" in v))}
    quick_n = svc.get_config().get("home", {}).get("quick_presets", 10)
    freq_presets, rem_presets = svc.get_frequent_presets(quick_n)
    rtype     = request.form.get("type","").strip()
    date_str  = request.form.get("date", dt.date.today().isoformat()).strip()
    note      = request.form.get("note","").strip() or None
    custom_tags = [ptos.normalize_field_value(t)
                   for t in request.form.get("custom_tags","").split(",") if t.strip()]
    record = {"type": rtype}
    ts     = schema.get("type", {}).get(rtype, {})
    all_f  = list(ts.get("required",[]))
    for f in ts.get("fields",{}):
        if f not in all_f: all_f.append(f)
    for f in ts.get("conditions",{}):
        if f not in all_f: all_f.append(f)
    for fname in all_f:
        if fname == "tag": continue
        val = request.form.get(fname,"").strip()
        if val: record[fname] = _norm_form_value(schema, rtype, fname, val)
    # collect global optional fields from form
    for fname in svc.get_global_fields(schema):
        val = request.form.get(fname, "").strip()
        if val: record[fname] = _norm_form_value(schema, rtype, fname, val)
    tags = [ptos.normalize_field_value(t)
            for t in request.form.getlist("tag")] + custom_tags
    if tags: record["tag"] = tags
    id_val = ptos.normalize_field_value(request.form.get("id", ""))
    links_val = request.form.get("links", "").strip()
    if id_val: record["id"] = id_val
    if links_val:
        record["links"] = ",".join(ptos.normalize_field_value(t)
                                   for t in links_val.split(",") if t.strip())
    
    return_to = _safe_return_to(request.form.get("return_to", ""),
                                default=url_for("browse_get"))
    after_save = _after_save_target(return_to)
    try:   problems = svc.validate_record(schema, record)
    except PTOSError as e: problems = [str(e)]
    if problems:
        fd = _build_field_defs(schema, rtype, record)
        return render_template("add.html",
            tab="add", title="Add Record", now=_now_str(),
            types=types, frequent_presets=freq_presets, remaining_presets=rem_presets,
            multi_presets=_multi_presets(),
            instant_presets=_instant_presets(),
            selected_type=rtype, field_defs=fd,
            global_field_defs=_build_global_field_defs(schema, record),
            tag_options=svc.resolve_tags(schema, ts, record),
            tag_context=svc.get_tag_context(rtype, record),
            field_values=record, today=dt.date.today().isoformat(),
            msg=" | ".join(problems), msg_type="error", last_line=None,
            return_to=return_to)
    try:
        line = svc.build_record_line(date_str, record, note)
        svc.append_record(line)
    except PTOSError as e:
        fd = _build_field_defs(schema, rtype, record)
        return render_template("add.html",
            tab="add", title="Add Record", now=_now_str(),
            types=types, frequent_presets=freq_presets, remaining_presets=rem_presets,
            multi_presets=_multi_presets(),
            instant_presets=_instant_presets(),
            selected_type=rtype, field_defs=fd,
            global_field_defs=_build_global_field_defs(schema, record),
            tag_options=svc.resolve_tags(schema, ts, record),
            tag_context=svc.get_tag_context(rtype, record),
            field_values=record, today=dt.date.today().isoformat(),
            msg=str(e), msg_type="error", last_line=None, return_to=return_to)
    return redirect(after_save)


@app.route("/add-field-option", methods=["POST"])
def add_field_option():
    """Add a new option to schema.toml and return success/error."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "error": "No data"}), 400
        
        type_name = data.get("type_name")
        field_name = data.get("field_name")
        new_option = data.get("new_option", "").strip()
        option_source = data.get("option_source")
        parent_field = data.get("parent_field", "")
        parent_value = data.get("parent_value", "")
        shared_key = data.get("shared_key", "")
        
        if not new_option:
            return jsonify({"success": False, "error": "Empty option"}), 400
        
        result = svc.add_field_option(
            type_name=type_name,
            field_name=field_name,
            new_option=new_option,
            option_source=option_source,
            parent_field=parent_field,
            parent_value=parent_value,
            shared_key=shared_key
        )
        
        if result.get("success"):
            return jsonify({"success": True})
        return jsonify({"success": False, "error": result.get("error", "Failed")}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500



@app.route("/add-global-field-option", methods=["POST"])
def add_global_field_option():
    """Add a new option to a global field."""
    try:
        data = request.get_json() or {}
        field_name = data.get("field_name", "").strip()
        new_option = data.get("new_option", "").strip()
        
        if not field_name or not new_option:
            return jsonify({"success": False, "error": "Missing required fields"}), 400
        
        result = svc.add_global_field_option(field_name, new_option)
        
        if result.get("success"):
            return jsonify({"success": True})
        return jsonify({"success": False, "error": result.get("error", "Failed")}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500



@app.route("/api/schema/add_tag", methods=["POST"])
def api_add_tag():
    """Add a new tag option to schema.toml."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "error": "No data"}), 400
        
        rtype = data.get("rtype", "")
        tag_field = data.get("tag_field", "")
        parent_value = data.get("parent_value", "")
        new_tag = data.get("new_tag", "").strip()
        
        if not rtype or not tag_field or not parent_value:
            return jsonify({"success": False, "error": "Missing required fields"}), 400
        
        if not new_tag:
            return jsonify({"success": False, "error": "Empty tag"}), 400
        
        result = svc.add_tag_option(rtype, tag_field, parent_value, new_tag)
        
        if result.get("success"):
            return jsonify({"success": True, "message": result.get("message", "")})
        return jsonify({"success": False, "error": result.get("error", "Failed")}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/journal")
def journal_get():
    today_d  = dt.date.today()
    date_str = request.args.get("date", today_d.isoformat())
    try:   date = min(dt.date.fromisoformat(date_str), today_d)
    except Exception: date = today_d
    date_str  = date.isoformat()
    prev_date = (date - dt.timedelta(days=1)).isoformat()
    next_date = (date + dt.timedelta(days=1)).isoformat()
    path = ptos.journal_path(date_str)
    if os.path.exists(path):
        content = open(path, encoding="utf-8").read()
        rev = svc.journal_rev(date_str)
    else:
        content = ptos.get_journal_template_content(date_str)
        rev = "absent"
    return render_template("journal.html",
        tab="journal", title="Journal", now=_now_str(),
        date=date_str, today=today_d.isoformat(),
        prev_date=prev_date, next_date=next_date,
        content=content, rev=rev, msg=None)

@app.route("/journal/save", methods=["POST"])
def journal_save():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    date = data.get("date", dt.date.today().isoformat())
    content = data.get("content", "")
    base_rev = data.get("base_rev")
    force = bool(data.get("force"))
    try:
        ptos.parse_journal_date(date)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e)), 400
    try:
        result = svc.save_journal(date, content,
                                  base_rev=base_rev, force=force)
        return jsonify(ok=True, rev=result["rev"])
    except svc.NoteConflictError as e:
        return jsonify(ok=False, conflict=True, rev=e.rev,
                       error=str(e)), 409
    except ptos.FileBusyError as e:
        return jsonify(ok=False, error=str(e)), 423
    except Exception as e:
        return jsonify(ok=False, error=str(e))

@app.route("/journal/copy", methods=["POST"])
def journal_copy():
    """Write the conflict-copy beside a journal entry (server-named file)."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    date = data.get("date", "")
    content = data.get("content", "")
    try:
        ptos.parse_journal_date(date)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e)), 400
    try:
        result = svc.save_journal_copy(date, content)
        return jsonify(ok=True, rev=result["rev"], filename=result["filename"])
    except ptos.FileBusyError as e:
        return jsonify(ok=False, error=str(e)), 423
    except Exception as e:
        return jsonify(ok=False, error=str(e))

@app.route("/journal/delete", methods=["POST"])
def journal_delete():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    date = data.get("date", "")
    base_rev = data.get("base_rev")
    try:
        ptos.parse_journal_date(date)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e)), 400
    try:
        svc.delete_journal(date, base_rev=base_rev)
        return jsonify(ok=True)
    except FileNotFoundError:
        return jsonify(ok=False, error="Journal not found")
    except svc.NoteConflictError as e:
        return jsonify(ok=False, conflict=True, rev=e.rev,
                       error=str(e)), 409
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/notes")
@app.route("/notes/browse")
def notes_browse():
    listing = svc.svc_list_dir("")
    return render_template("notes.html", tab="notes", listing=listing, rel_path="", breadcrumbs=[],
                           title="Pages", page_templates=_notes_page_templates())


@app.route("/notes/browse/<path:rel_path>")
def notes_browse_path(rel_path):
    try:
        listing = svc.svc_list_dir(rel_path)
    except Exception as e:
        return render_template("notes.html", tab="notes", error=str(e),
                               listing={"folders": [], "files": []},
                               rel_path=rel_path, breadcrumbs=_notes_breadcrumbs(rel_path),
                               title="Pages", page_templates=_notes_page_templates())
    return render_template("notes.html", tab="notes", listing=listing,
                           rel_path=rel_path,
                           breadcrumbs=_notes_breadcrumbs(rel_path),
                           title="Pages", page_templates=_notes_page_templates())


def _notes_page_templates():
    try:
        candidates = svc.get_embed_candidates()
    except Exception:
        candidates = {}
    # Load starter_area.md for the Area template
    area_tpl = ""
    try:
        starter_dir = os.path.join(os.path.dirname(__file__), "starters")
        area_path = os.path.join(starter_dir, "starter_area.md")
        if os.path.isfile(area_path):
            with open(area_path, encoding="utf-8") as f:
                area_tpl = f.read()
    except Exception:
        pass
    # Get available areas from todo areas, fallback to schema options
    areas = []
    try:
        areas = svc.get_todo_areas()
    except Exception:
        pass
    if not areas:
        try:
            schema = ptos.get_schema()
            gf = (schema.get("global_fields") or {})
            area_opts = gf.get("area", {}).get("options", [])
            if area_opts:
                areas = area_opts
        except Exception:
            pass
    # Review pages (weekly/monthly/quarterly/yearly): each template file wins,
    # else the bundled starter, so an existing install with no template still
    # gets content. Shared with the CLI through svc.get_review_templates().
    reviews = {}
    try:
        reviews = svc.get_review_templates().get("kinds") or {}
    except Exception:
        pass
    page_templates = {
        "dashboard": next(iter(candidates.get("dashboards") or []), ""),
        "project": next(iter(candidates.get("projects") or []), ""),
        "area": area_tpl,
        "areas": areas,
        "reviews": reviews,
    }
    for kind, period in (("weekly", "week"), ("monthly", "month"),
                         ("quarterly", "quarter"), ("yearly", "year")):
        item = reviews.get(kind) or {}
        page_templates[f"{kind}_review"] = item.get("content", "")
        page_templates[f"current_{period}"] = item.get("default_name", "")
    # Every other markdown template in templates/ is offered by the New Page
    # popup as-is. Journal and the four review kinds already have dedicated
    # entries above (they need period substitution), and the built-in
    # Blank/Dashboard/Project/Area/Folder options keep those names, so they
    # stay out rather than emitting a duplicate <option value>.
    _SPECIAL_TEMPLATES = {"journal", "weekly_review", "monthly_review",
                          "quarterly_review", "yearly_review",
                          "blank", "dashboard", "project", "area", "folder"}
    files = []
    try:
        for t in svc.list_templates():
            if t["name"] in _SPECIAL_TEMPLATES:
                continue
            files.append({"name": t["name"], "label": t["label"],
                          "content": t["content"]})
    except Exception:
        files = []
    files.sort(key=lambda t: (t["name"] != "note", t["label"].lower()))
    page_templates["files"] = files
    return page_templates


@app.route("/notes/edit/<path:rel_path>")
def notes_edit(rel_path):
    note = svc.svc_read_file(rel_path)
    if note is None:
        return "Note not found", 404
    parent_dir = str(os.path.dirname(rel_path)).replace("\\", "/")
    home_page = svc.get_home_page()
    is_home = (home_page is not None
               and rel_path.replace("\\", "/")
               == home_page.replace("\\", "/"))
    return render_template("notes_edit.html", tab="notes", rel_path=rel_path,
                           content=note["content"],
                           rev=note["rev"],
                           breadcrumbs=_notes_breadcrumbs(rel_path),
                           parent_dir=parent_dir,
                           is_home=is_home, title="Pages")


@app.route("/notes/new-folder", methods=["POST"])
def notes_new_folder():
    data = request.get_json(silent=True) or {}
    rel_path = data.get("path", "")
    name = data.get("name", "").strip()
    area = data.get("area", "").strip()
    try:
        if area:
            return jsonify(ok=True, **svc.svc_create_area_page(area))
        if not name:
            return jsonify(ok=False, error="Folder name is required")
        svc.svc_create_folder(rel_path, name)
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/notes/template-check", methods=["POST"])
def notes_template_check():
    data = request.get_json(silent=True) or {}
    rel_path = data.get("path", "")
    result = svc.svc_resolve_template(rel_path)
    return jsonify(ok=True, **result)


@app.route("/templates")
def templates_page():
    error = None
    try:
        items = svc.list_templates()
    except Exception as e:
        log.exception("templates list failed")
        items, error = [], str(e)
    return render_template("templates.html", tab="templates", items=items,
                           error=error, title="Templates")


@app.route("/templates/<path:name>")
def templates_edit(name):
    try:
        selected = svc.get_template(name)
        items = svc.list_templates()
    except Exception as e:
        log.exception("template read failed: %s", name)
        return render_template("templates.html", tab="templates",
                               items=svc.list_templates(), error=str(e),
                               title="Templates"), 404
    return render_template("templates.html", tab="templates", items=items,
                           selected=selected,
                           title=f"Template · {selected['label']}")


@app.route("/api/templates/save", methods=["POST"])
def api_templates_save():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    name = data.get("name", "")
    content = data.get("content", "")
    create = bool(data.get("create"))
    try:
        if create:
            item = svc.create_template(name, content)
        else:
            item = svc.save_template(name, content)
    except Exception as e:
        return jsonify(ok=False, error=str(e))
    return jsonify(ok=True, name=item["name"], filename=item["filename"],
                   label=item["label"])


@app.route("/api/templates/delete", methods=["POST"])
def api_templates_delete():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    name = data.get("name", "")
    try:
        svc.delete_template(name)
    except Exception as e:
        return jsonify(ok=False, error=str(e))
    return jsonify(ok=True)


@app.route("/notes/new-file", methods=["POST"])
def notes_new_file():
    data = request.get_json(silent=True) or {}
    rel_path = data.get("path", "")
    name = data.get("name", "").strip()
    if not name:
        return jsonify(ok=False, error="File name is required")
    content = data.get("content", "")
    try:
        svc.svc_create_file(rel_path, name, content)
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/notes/rename", methods=["POST"])
def notes_rename():
    data = request.get_json(silent=True) or {}
    rel_path = data.get("path", "")
    new_name = data.get("new_name", "").strip()
    if not new_name:
        return jsonify(ok=False, error="New name is required")
    try:
        result = svc.svc_rename(rel_path, new_name)
        return jsonify(ok=True, **result)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/note-link-id", methods=["POST"])
def api_note_link_id():
    data = request.get_json(silent=True) or {}
    rel_path = data.get("path", "")
    if not rel_path:
        return jsonify(ok=False, error="Path is required")
    try:
        nid = svc.svc_ensure_note_id(rel_path)
        return jsonify(ok=True, id=nid, target=f"note:{nid}")
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/notes/delete", methods=["POST"])
def notes_delete():
    data = request.get_json(silent=True) or {}
    rel_path = data.get("path", "")
    force = data.get("force", False)
    if not rel_path:
        return jsonify(ok=False, error="Path is required")
    try:
        if not force:
            check = svc.check_note_delete_links(rel_path)
            if not check["ok"]:
                return jsonify(ok=False, warning=check["warning"],
                               notes=check["notes"], needs_confirm=True)
        svc.svc_delete(rel_path)
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/notes/save", methods=["POST"])
def notes_save():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    rel_path = data.get("path", "")
    content = data.get("content", "")
    base_rev = data.get("base_rev")
    force = bool(data.get("force"))
    try:
        result = svc.svc_save_file(rel_path, content,
                                   base_rev=base_rev, force=force)
        return jsonify(ok=True, rev=result["rev"])
    except svc.NoteConflictError as e:
        return jsonify(ok=False, conflict=True, rev=e.rev,
                       error=str(e)), 409
    except ptos.FileBusyError as e:
        return jsonify(ok=False, error=str(e)), 423
    except Exception as e:
        return jsonify(ok=False, error=str(e))


def _notes_breadcrumbs(rel_path):
    parts = rel_path.replace("\\", "/").split("/") if rel_path else []
    crumbs = [{"label": "Pages", "path": ""}]
    running = []
    for i, part in enumerate(parts):
        running.append(part)
        label = part
        if i == len(parts) - 1 and part.endswith(".md"):
            label = ptos.note_title(part)
        crumbs.append({"label": label, "path": "/".join(running)})
    return crumbs


def _extract_snippet(text, query, context_chars=80):
    if '*' in query or '?' in query:
        regex = fnmatch.translate(query.lower()).replace(r'\Z', '')
        m = re.search(regex, text.lower())
        if m:
            idx = m.start()
        else:
            return text[:160] + ("…" if len(text) > 160 else "")
    else:
        idx = text.lower().find(query.lower())
        if idx == -1:
            return text[:160] + ("…" if len(text) > 160 else "")
    start = max(0, idx - context_chars)
    end = min(len(text), idx + len(query) + context_chars)
    snippet = text[start:end]
    if start > 0:
        snippet = "…" + snippet
    if end < len(text):
        snippet = snippet + "…"
    return snippet


@app.route("/search")
def search_page():
    q = request.args.get("q", "").strip()
    if not q:
        return render_template("search.html",
            tab="search", title="Search", now=_now_str(), query="",
            records=[], journal=[], todo=[])
    records = []
    for fname, lineno, line in ptos.search_records(q):
        records.append({"file": fname, "line": lineno, "text": line.rstrip()})
    journal = []
    try:
        for dirpath, _, fnames in os.walk(svc.JOURNAL_DIR):
            for fname in sorted(fnames):
                if not fname.endswith(".md") or "conflict" in fname.lower():
                    continue
                path = os.path.join(dirpath, fname)
                try:
                    with open(path, encoding="utf-8") as f:
                        content = f.read()
                    if _glob_match(q, content):
                        snippet = _extract_snippet(content, q)
                        journal.append({"file": fname, "snippet": snippet})
                except Exception:
                    pass
    except Exception:
        pass
    todo = []
    for tpath_name in ["todo.txt", "done.txt"]:
        tpath = os.path.join(svc.TODO_DIR, tpath_name)
        try:
            with open(tpath, encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    if _glob_match(q, line):
                        todo.append({"file": tpath_name, "line": i, "text": line.rstrip()})
        except Exception:
            pass
    for dpath in sorted(glob.glob(os.path.join(svc.TODO_DIR, "done.*.txt"))):
        base = os.path.basename(dpath)
        if "conflict" in base.lower():
            continue
        try:
            with open(dpath, encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    if _glob_match(q, line):
                        todo.append({"file": base, "line": i, "text": line.rstrip()})
        except Exception:
            pass
    notes = []
    try:
        for root, _, files in os.walk(ptos.NOTES_DIR):
            for fname in sorted(files):
                if fname == "template.md" or not fname.endswith(".md") or "conflict" in fname.lower():
                    continue
                fpath = os.path.join(root, fname)
                rel = os.path.relpath(fpath, ptos.NOTES_DIR)
                title = ptos.note_title(fname)
                try:
                    with open(fpath, encoding="utf-8") as f:
                        first_line = f.readline().strip()
                    if first_line.startswith("# "):
                        title = first_line[2:]
                except Exception:
                    pass
                try:
                    with open(fpath, encoding="utf-8") as f:
                        content = f.read()
                except Exception:
                    continue
                if _glob_match(q, content):
                    snippet = _extract_snippet(content, q)
                    notes.append({"rel_path": rel, "title": title, "snippet": snippet})
    except Exception:
        pass
    return render_template("search.html",
        tab="search", title="Search", now=_now_str(), query=q,
        records=records, journal=journal, todo=todo, notes=notes)


# ------------------------------------------------------------
# Schema builder
# ------------------------------------------------------------

@app.route("/schema-builder")
def schema_builder():
    try:
        schema = svc.get_schema()
    except Exception:
        schema = {}
    return render_template("schema_builder.html",
        tab="schema_builder", title="Schema Builder",
        now=_now_str(), schema=schema)


@app.route("/schema-builder/save", methods=["POST"])
def schema_builder_save():
    data = request.get_json(silent=True) or {}
    new_types     = data.get("types", [])
    type_schemas  = data.get("type_schemas", {})
    global_fields = data.get("global_fields", {})
    shared_defs   = data.get("shared_defs", {})
    field_meta    = data.get("field_meta", {})
    if not new_types:
        return jsonify(ok=False, error="At least one record type is required")
    for t in new_types:
        if not ptos.is_valid_name(t):
            return jsonify(ok=False, error=ptos.invalid_name_error("type", t))
    bad_names = ptos.invalid_schema_names(type_schemas, field_meta,
                                         global_fields, shared_defs)
    if bad_names:
        return jsonify(ok=False,
            error="Field names must be lowercase letters, numbers, "
                  "underscores (no spaces): " + ", ".join(bad_names))
    try:
        old_schema  = svc.get_schema()
        new_schema  = _build_schema_dict(old_schema, new_types, type_schemas,
                                         new_global_fields=global_fields,
                                         new_shared_defs=shared_defs,
                                         new_field_meta=field_meta)
        svc.save_schema(new_schema)
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/schema-builder/preview-lint", methods=["POST"])
def schema_builder_preview_lint():
    """Preview lint results against unsaved schema changes."""
    data = request.get_json(silent=True) or {}
    new_types     = data.get("types", [])
    type_schemas  = data.get("type_schemas", {})
    global_fields = data.get("global_fields", {})
    shared_defs   = data.get("shared_defs", {})
    field_meta    = data.get("field_meta", {})

    if not new_types:
        return jsonify(ok=False, error="No types provided")

    bad_names = ptos.invalid_schema_names(type_schemas, field_meta,
                                         global_fields, shared_defs)
    if bad_names:
        return jsonify(ok=False,
            error="Field names must be lowercase letters, numbers, "
                  "underscores (no spaces): " + ", ".join(bad_names))

    try:
        old_schema = svc.get_schema()
        new_schema = _build_schema_dict(old_schema, new_types, type_schemas,
                                        new_global_fields=global_fields,
                                        new_shared_defs=shared_defs,
                                        new_field_meta=field_meta)
        # new_schema is already a dict — no TOML round-trip needed for lint preview

        content_parts = []
        for fname in svc.get_log_files():
            fpath = os.path.join(svc.RECORDS_DIR, fname)
            if os.path.exists(fpath):
                with open(fpath, encoding="utf-8") as f:
                    content_parts.append(f.read())
        content = "\n".join(content_parts)

        result = svc.lint_content_with_schema(content, schema_override=new_schema)
        return jsonify(ok=True, data=result)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/types")
@app.route("/types/new")
def types_page():
    schema = svc.get_schema()
    types = schema.get("types", {}).get("allowed", [])
    edit_type = request.args.get("edit", "").strip()
    return_to = request.args.get("return_to", "")
    prefilled_name = request.args.get("name", "").strip()
    note = request.args.get("note", "").strip()
    fields_json = "[]"
    edit_fields = []
    record_count = 0
    tag_rules = []

    if edit_type:
        type_def = schema.get("type", {}).get(edit_type, {})
        req_set = set(type_def.get("required", []))
        derived_set = set(type_def.get("derived_fields", {}).keys())
        for fname, fdef in type_def.get("fields", {}).items():
            if fname in derived_set:
                continue
            opts = fdef.get("options", [])
            field_entry = {
                "name": fname,
                "type": fdef.get("type", "string"),
                "required": fname in req_set,
                "options": list(opts) if opts else [],
            }
            if fdef.get("use"):
                field_entry["use"] = fdef["use"]
            edit_fields.append(field_entry)
        for fname, fdef in type_def.get("fields", {}).items():
            if "derived" in fdef:
                edit_fields.append({
                    "name": fname,
                    "type": fdef.get("type", "string"),
                    "required": False,
                    "options": [],
                    "derived": True,
                    "expr": fdef.get("derived", ""),
                })
        for fname, fdef in type_def.get("derived_fields", {}).items():
            if isinstance(fdef, dict) and "expr" in fdef:
                if not any(f["name"] == fname for f in edit_fields):
                    edit_fields.append({
                        "name": fname,
                        "type": fdef.get("type", "string"),
                        "required": False,
                        "options": [],
                        "derived": True,
                        "expr": fdef.get("expr", ""),
                    })
        for gfname, gfdef in schema.get("global_fields", {}).items():
            if not isinstance(gfdef, dict):
                continue
            edit_fields.append({
                "name": gfname,
                "type": "int" if gfdef.get("is_int") else "string",
                "required": False,
                "options": list(gfdef.get("options", [])),
                "global": True,
            })
        for fname, fdef in schema.get("fields", {}).items():
            if isinstance(fdef, dict) and "derived" in fdef:
                if not any(f["name"] == fname for f in edit_fields):
                    edit_fields.append({
                        "name": fname,
                        "type": fdef.get("type", "string"),
                        "required": False,
                        "options": [],
                        "derived": True,
                        "expr": fdef.get("derived", ""),
                    })
        fields_json = json.dumps(edit_fields)
        tag_rules = []
        for tag_field, tag_def in type_def.get("tags", {}).items():
            if isinstance(tag_def, dict) and "options" in tag_def:
                tag_rules.append({
                    "field": tag_field,
                    "options": tag_def["options"],
                })
        conditions = type_def.get("conditions", {})
        conditions_list = []
        for cfield, cdef in conditions.items():
            if not isinstance(cdef, dict):
                continue
            when = cdef.get("when", {})
            for trigger_field, trigger_value in when.items():
                conditions_list.append({
                    "field": cfield,
                    "trigger_field": trigger_field,
                    "trigger_value": str(trigger_value),
                })
        record_count = svc.get_type_record_count(edit_type)
    elif prefilled_name and note:
        try:
            sug = svc.suggest_new_type(note, schema)
            if sug and sug["name"] == prefilled_name:
                fields_json = json.dumps(sug.get("fields", []))
            else:
                fields_json = json.dumps([{"name": "note_text", "type": "string", "required": False, "options": []}])
        except Exception:
            fields_json = json.dumps([{"name": "note_text", "type": "string", "required": False, "options": []}])
    elif prefilled_name:
        fields_json = json.dumps([{"name": "", "type": "string", "required": False, "options": []}])

    saved = request.args.get("saved") == "1"
    shared_defs = {k: {"options": list(v.get("options", []))} for k, v in schema.get("shared", {}).items() if isinstance(v, dict)}
    return render_template("types.html",
        tab="types", title="Record Types",
        types=types, edit_type=edit_type, prefilled_name=prefilled_name,
        fields_json=fields_json, return_to=return_to,
        record_count=record_count, msg=None, msg_type=None,
        show_saved=saved, tag_rules_json=json.dumps(tag_rules) if edit_type else "[]",
        shared_json=json.dumps(shared_defs),
        conditions_json=json.dumps(conditions_list) if edit_type else "[]")


@app.route("/types", methods=["POST"])
def types_post():
    schema = svc.get_schema()
    types = schema.get("types", {}).get("allowed", [])
    type_name = ptos.normalize_name(request.form.get("type_name", ""))
    original_name = request.form.get("original_name", "").strip()
    fields_json = request.form.get("fields_json", "[]")
    return_to = request.form.get("return_to", "")
    try:
        fields = json.loads(fields_json)
    except Exception:
        fields = []

    try:
        svc.create_type_from_form(type_name, fields, original_name=original_name or None)
        svc._invalidate_history_cache()
    except PTOSError as e:
        edit_fields = []
        if original_name:
            type_def = schema.get("type", {}).get(original_name, {})
            req_set = set(type_def.get("required", []))
            for fname, fdef in type_def.get("fields", {}).items():
                opts = fdef.get("options", [])
                field_entry = {"name": fname, "type": fdef.get("type", "string"),
                               "required": fname in req_set,
                               "options": list(opts) if opts else []}
                if fdef.get("use"):
                    field_entry["use"] = fdef["use"]
                edit_fields.append(field_entry)
        shared_defs = {k: {"options": list(v.get("options", []))} for k, v in schema.get("shared", {}).items() if isinstance(v, dict)}
        conditions = type_def.get("conditions", {}) if original_name else {}
        conditions_list = []
        for cfield, cdef in conditions.items():
            if not isinstance(cdef, dict):
                continue
            when = cdef.get("when", {})
            for trigger_field, trigger_value in when.items():
                conditions_list.append({
                    "field": cfield,
                    "trigger_field": trigger_field,
                    "trigger_value": str(trigger_value),
                })
        return render_template("types.html",
            tab="types", title="Record Types",
            types=types, edit_type=original_name, prefilled_name=type_name,
            fields_json=json.dumps(edit_fields if original_name else fields),
            return_to=return_to, record_count=0,
            msg=str(e), msg_type="error",
            shared_json=json.dumps(shared_defs),
            tag_rules_json=json.dumps([]),
            conditions_json=json.dumps(conditions_list))

    if not return_to:
        return_to = f"/types?edit={type_name}" if original_name else f"/add?type={type_name}"
    if type_name and return_to.startswith("/edit") and "convert=1" in return_to:
        sep = "&" if "?" in return_to else "?"
        return_to = f"{return_to}{sep}target_type={type_name}"
    elif return_to.startswith("/types"):
        sep = "&" if "?" in return_to else "?"
        return_to = f"{return_to}{sep}saved=1"
    return redirect(return_to)


@app.route("/types/delete", methods=["POST"])
def types_delete():
    type_name = request.form.get("type_name", "").strip()
    if type_name:
        try:
            ptos.remove_type(type_name)
            svc._invalidate_history_cache()
            _emit_data_changed("config")
        except SystemExit:
            pass
    return redirect("/types")


@app.route("/settings")
def settings_page():
    cfg = svc.get_config()
    user = cfg.get("user", {})
    display = cfg.get("display", {})
    cycles_raw = cfg.get("cycles", {})
    backup = cfg.get("backup", {})
    todo = cfg.get("todo", {})
    auth = cfg.get("auth", {})
    mobile_navigation = cfg.get("mobile_navigation", {})

    cycles = [{"name": k, "day": v} for k, v in cycles_raw.items()]
    
    today = dt.date.today()
    date_examples = {
        "indian": today.strftime("%d/%m/%Y"),
        "us": today.strftime("%m/%d/%Y"),
        "eu": today.strftime("%d/%m/%Y"),
        "iso": today.strftime("%Y-%m-%d"),
    }
    date_formats = [
        ("indian", "Indian", date_examples["indian"]),
        ("us", "US", date_examples["us"]),
        ("eu", "EU", date_examples["eu"]),
        ("iso", "ISO", date_examples["iso"]),
    ]
    
    dashboards = list(svc.get_dashboard_names()) if hasattr(svc, 'get_dashboard_names') else []
    thresholds = list(ptos.get_thresholds().keys())
    dashboard_highlights = cfg.get("dashboard", {}).get("highlights", {})
    queries = svc.get_queries()
    dashboard_metrics_map = {}
    for db_name in dashboards:
        db_def = queries.get("dashboards", {}).get(db_name, {})
        items = list(db_def.get("metrics", []))
        if not items and isinstance(db_def.get("groups"), dict):
            for gitems in db_def["groups"].values():
                if isinstance(gitems, str):
                    gitems = [gitems]
                for it in gitems:
                    if it not in items:
                        items.append(it)
        dashboard_metrics_map[db_name] = items
    
    return render_template("settings.html",
        tab="settings", title="Settings", now=_now_str(),
        user_name=user.get("name", ""),
        home_page=svc.get_home_page(),
        currency=display.get("currency", "₹"),
        date_format=display.get("date_format", "indian"),
        date_formats=date_formats,
        cycles=cycles,
        backup=backup,
        backup_folders=backup.get("folders", []),
        dashboards=dashboards,
        thresholds=thresholds,
        dashboard_highlights=dashboard_highlights,
        dashboard_metrics_map=dashboard_metrics_map,
        auth_enabled=auth.get("enabled", False),
        auth_username=auth.get("username", ""),
        # The password itself is never handed to the template — only whether
        # one is set, so the field can show "unchanged" instead of a value
        # that would also put the hash in the page source.
        auth_password_set=bool(auth.get("password")),
        todo=todo,
        demo_present=svc.demo_data_present(),
        demo_available=svc.demo_data_available(),
        base_dir=ptos.BASE_DIR,
        mobile_nav_enabled=_as_bool(mobile_navigation.get("enabled", True), True),
        mobile_nav_items=get_mobile_navigation_items(mobile_navigation))


@app.route("/settings/save", methods=["POST"])
def settings_save():
    try:
        data = request.get_json(silent=True) or {}
        cfg = svc.get_config()

        if "mobile_nav_enabled" in data or "mobile_nav_items" in data:
            enabled = _as_bool(data.get("mobile_nav_enabled", cfg.get("mobile_navigation", {}).get("enabled", True)), True)
            items = data.get("mobile_nav_items", cfg.get("mobile_navigation", {}).get("items", ["home", "queries", "todo", "journal", "browse"]))
            valid_tabs = {
                item[1]
                for _section_id, _section_name, section_items in get_navigation_sections()
                for item in section_items
            }
            if not isinstance(items, list) or len(items) not in (3, 4, 5):
                return jsonify(ok=False, error="Choose three, four, or five bottom navigation pages")
            if any(not isinstance(item, str) or item not in valid_tabs for item in items):
                return jsonify(ok=False, error="One or more bottom navigation pages are invalid")
            if len(set(items)) != len(items):
                return jsonify(ok=False, error="Choose each bottom navigation page only once")
            cfg["mobile_navigation"] = {"enabled": enabled, "items": items}

        if "user_name" in data:
            cfg.setdefault("user", {})["name"] = data["user_name"]
        if "currency" in data:
            cfg.setdefault("display", {})["currency"] = data["currency"]
        if "date_format" in data:
            cfg.setdefault("display", {})["date_format"] = data["date_format"]
        if "cycles" in data and isinstance(data["cycles"], list):
            cfg["cycles"] = {c["name"]: int(c["day"]) for c in data["cycles"] if c.get("name") and c.get("day")}
        
        if "auto_backup_on_startup" in data or "auto_backup_on_shutdown" in data or "backup_if_files_changed" in data:
            cfg.setdefault("backup", {})["auto_backup_on_startup"] = bool(data.get("auto_backup_on_startup"))
            cfg.setdefault("backup", {})["auto_backup_on_shutdown"] = bool(data.get("auto_backup_on_shutdown"))
            cfg.setdefault("backup", {})["backup_if_files_changed"] = bool(data.get("backup_if_files_changed"))
        
        if "max_full_backups" in data:
            cfg.setdefault("backup", {})["max_full_backups"] = max(1, min(100, int(data["max_full_backups"])))
        if "max_config_backups" in data:
            cfg.setdefault("backup", {})["max_config_backups"] = max(1, min(100, int(data["max_config_backups"])))
        if "notify_interval" in data:
            cfg.setdefault("todo", {})["notify_interval"] = max(0, min(120, int(data["notify_interval"])))
        if "notify_routines" in data or "notify_once_on_startup" in data:
            cfg.setdefault("todo", {})["notify_routines"] = bool(data.get("notify_routines"))
            cfg.setdefault("todo", {})["notify_once_on_startup"] = bool(data.get("notify_once_on_startup"))
        if "hide_routines" in data:
            cfg.setdefault("todo", {})["hide_routines"] = bool(data.get("hide_routines"))
        if "remind_before_minutes" in data:
            cfg.setdefault("todo", {})["remind_before_minutes"] = max(0, min(120, int(data["remind_before_minutes"])))
        if "reminder_check_interval" in data:
            rci = max(1, int(data["reminder_check_interval"]))
            rb = cfg.get("todo", {}).get("remind_before_minutes", 0)
            if rb > 0:
                rci = min(rci, rb)
            cfg.setdefault("todo", {})["reminder_check_interval"] = rci
        if "archive_months" in data:
            cfg.setdefault("todo", {})["archive_months"] = max(1, min(24, int(data["archive_months"])))

        if "backup_folders" in data and isinstance(data["backup_folders"], list):
            core_folders = ["records", "config", "templates", "journal", "todo", "notes"]
            valid_folders = list(data["backup_folders"])
            for cf in core_folders:
                if cf not in valid_folders:
                    valid_folders.insert(0, cf)
            cfg.setdefault("backup", {})["folders"] = valid_folders
        
        if "auth_enabled" in data:
            enabled = bool(data["auth_enabled"])
            username = data.get("auth_username", "").strip()
            password = data.get("auth_password", "").strip()
            existing = (cfg.get("auth") or {}).get("password", "")
            # An empty field means "keep the current password" — the Settings
            # page no longer pre-fills it, so blank is the normal case on every
            # save that does not change the password.
            if password:
                stored = ptos.hash_password(password)
            else:
                if not existing:
                    return jsonify(ok=False, error="Password required when auth is enabled")
                stored = existing
            if enabled and not username:
                return jsonify(ok=False, error="Username required when auth is enabled")
            cfg["auth"] = {"enabled": enabled, "username": username,
                           "password": stored}
        
        if "dashboard_highlights" in data and isinstance(data["dashboard_highlights"], dict):
            cfg.setdefault("dashboard", {})["highlights"] = data["dashboard_highlights"]
        
        result = svc.save_config(cfg)
        if result.get("ok"):
            if "auth_enabled" in data:
                # The stored password may have changed; drop cached credentials
                # so a replaced password takes effect at once.
                clear_auth_cache()
            return jsonify(ok=True)
        return jsonify(ok=False, error=result.get("message", "Save failed"))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/demo-data/remove", methods=["POST"])
def api_demo_data_remove():
    try:
        return jsonify(svc.remove_demo_data())
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("demo-data remove failed")
        return jsonify(ok=False, error=str(e))


@app.route("/api/demo-data/install", methods=["POST"])
def api_demo_data_install():
    try:
        return jsonify(svc.reinstall_demo_data())
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("demo-data install failed")
        return jsonify(ok=False, error=str(e))


# ------------------------------------------------------------
# Backup
# ------------------------------------------------------------

@app.route("/backup")
def backup_page():
    backups_raw = svc.list_backups()
    # Format dates before passing to template
    backups = [(name, svc.fmt_datetime(created), btype) 
               for name, created, btype in backups_raw]
    return render_template("backup.html",
        tab="backup", title="Backup & Restore", now=_now_str(),
        backups=backups,
        schema_types=svc.get_schema().get("types", {}).get("allowed", []))


@app.route("/backup/create", methods=["POST"])
def backup_create():
    try:
        result = svc.backup_full()
        return jsonify(ok=True, path=result["path"])
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/backup/download/<name>")
def backup_download(name):
    # Prevent path traversal attacks
    if ".." in name or "/" in name or "\\" in name:
        return "Invalid backup name", 400
    
    backup_path = os.path.join(svc.BACKUP_DIR, name)
    
    # Verify path is within BACKUP_DIR
    real_path = os.path.realpath(backup_path)
    real_backup_dir = os.path.realpath(svc.BACKUP_DIR)
    if not real_path.startswith(real_backup_dir + os.sep):
        return "Invalid backup name", 400
    
    if not os.path.exists(backup_path):
        return "Backup not found", 404
    return send_file(backup_path, as_attachment=True, download_name=name)


@app.route("/backup/delete", methods=["POST"])
def backup_delete():
    data = request.get_json(silent=True) or {}
    name = data.get("name", "")
    if not name:
        return jsonify(ok=False, error="No backup name provided")
    try:
        svc.delete_backup(name)
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/backup/check", methods=["GET"])
def backup_check():
    """Check if all required backup folders exist."""
    all_exist, missing = svc.check_backup_folders()
    return jsonify(ok=all_exist, missing=missing)


@app.route("/backup/preview", methods=["GET"])
def backup_preview():
    """Get preview of what will be backed up."""
    try:
        result = svc.get_backup_preview()
        return jsonify(result)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/backup/restore/preview/<name>", methods=["GET"])
def backup_restore_preview(name):
    """Get preview of what will be restored from a backup."""
    try:
        result = svc.get_restore_preview(name)
        return jsonify(result)
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 400


@app.route("/backup/restore/preview-upload", methods=["POST"])
def backup_restore_preview_upload():
    if "file" not in request.files or request.files["file"].filename == "":
        return jsonify(ok=False, error="No file selected"), 400
    backup_type = request.form.get("type", "full")
    if backup_type not in {"full", "config"}:
        return jsonify(ok=False, error="Invalid backup type"), 400
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
        request.files["file"].save(tmp.name)
        tmp_path = tmp.name
    try:
        preview = ptos.get_restore_preview(tmp_path, backup_type)
        if preview.get("error"):
            return jsonify(ok=False, error=preview["error"]), 400
        return jsonify(ok=True, preview=preview)
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 400
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


@app.route("/backup/restore", methods=["POST"])
def backup_restore():
    # Create backup first before restoring
    try:
        result = svc.backup_full()
        print(f"Backup created before restore: {os.path.basename(result['path'])}")
    except Exception as e:
        return jsonify(ok=False, error=f"Failed to create backup before restore: {e}")
    
    if "file" in request.files:
        f = request.files["file"]
        if f.filename == "":
            return jsonify(ok=False, error="No file selected")
        # Save uploaded file to temp, then restore
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            f.save(tmp.name)
            tmp_path = tmp.name
        try:
            svc.restore_full(tmp_path)
            os.unlink(tmp_path)
            _emit_data_changed("records")
            _emit_data_changed("todo")
            _emit_data_changed("notes")
            _emit_data_changed("config")
            return jsonify(ok=True)
        except Exception as e:
            os.unlink(tmp_path)
            return jsonify(ok=False, error=str(e))
    else:
        data = request.get_json(silent=True) or {}
        name = data.get("name", "")
        if not ptos._valid_backup_name(name):
            return jsonify(ok=False, error="Invalid backup name"), 400
        backup_path = os.path.join(svc.BACKUP_DIR, name)
        if not os.path.exists(backup_path):
            return jsonify(ok=False, error="Backup not found")
        try:
            svc.restore_full(backup_path)
            _emit_data_changed("records")
            _emit_data_changed("todo")
            _emit_data_changed("notes")
            _emit_data_changed("config")
            return jsonify(ok=True)
        except Exception as e:
            return jsonify(ok=False, error=str(e))


@app.route("/backup/config", methods=["GET"])
def backup_config_download():
    """Download config backup as a zip file."""
    try:
        result = svc.backup_config_only()
        if result.get("ok"):
            path = result["path"]
            filename = os.path.basename(path)
            return send_file(path, as_attachment=True, download_name=filename)
        return jsonify(ok=False, error="Failed to create config backup")
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/backup/config/restore", methods=["POST"])
def backup_config_restore():
    """Restore config from uploaded zip file."""
    if "file" not in request.files:
        return jsonify(ok=False, error="No file uploaded")
    
    f = request.files["file"]
    if f.filename == "":
        return jsonify(ok=False, error="No file selected")
    
    # Save to temp file
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
        f.save(tmp.name)
        tmp_path = tmp.name
    
    try:
        result = svc.restore_config(tmp_path)
        os.unlink(tmp_path)
        return jsonify(ok=True, message=result.get("message", "Config restored"))
    except Exception as e:
        os.unlink(tmp_path)
        return jsonify(ok=False, error=str(e))


@app.route("/backup/config/restore/<name>", methods=["POST"])
def backup_config_restore_from_list(name):
    """Restore config from existing backup file in backup list."""
    # Validate it's a config backup
    if not name.startswith("ptos-backup-config-") or not name.endswith(".zip"):
        return jsonify(ok=False, error="Not a valid config backup file")
    
    backup_path = os.path.join(svc.BACKUP_DIR, name)
    if not os.path.exists(backup_path):
        return jsonify(ok=False, error=f"Backup file not found: {name}")
    
    try:
        result = svc.restore_config(backup_path)
        return jsonify(ok=True, message=result.get("message", "Config restored"))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/backup/share-schema", methods=["POST"])
def share_schema():
    """Export filtered schema bundle as a ZIP download."""
    data = request.get_json(silent=True) or {}
    types = data.get("types", [])
    if not types:
        return jsonify(ok=False, error="No types selected")
    try:
        zip_bytes, filename = ptos.build_schema_bundle_zip(types)
        return Response(
            zip_bytes,
            mimetype="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/backup/schema-bundle/preview-upload", methods=["POST"])
def backup_schema_bundle_preview_upload():
    """Preview a Share Schema bundle before merging it into config."""
    if "file" not in request.files or request.files["file"].filename == "":
        return jsonify(ok=False, error="No file selected"), 400
    import tempfile
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    tmp_path = tmp.name
    try:
        with tmp:
            request.files["file"].save(tmp_path)
        preview = svc.get_schema_bundle_preview(tmp_path)
        return jsonify(ok=True, preview=preview)
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 400
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


@app.route("/backup/schema-bundle/import", methods=["POST"])
def backup_schema_bundle_import():
    """Merge a Share Schema bundle into config without replacing config files."""
    if "file" not in request.files or request.files["file"].filename == "":
        return jsonify(ok=False, error="No file selected"), 400
    import tempfile
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    tmp_path = tmp.name
    try:
        with tmp:
            request.files["file"].save(tmp_path)
        result = svc.import_schema_bundle(tmp_path)
        return jsonify(ok=True, applied=result.get("applied", []),
                       count=result.get("count", 0), recovery=result.get("recovery"))
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 400
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


# ------------------------------------------------------------
# Sync conflicts (any file-sync tool)
# ------------------------------------------------------------

def _conflict_file_type(conflict_path):
    rel = (conflict_path or "").replace("\\", "/")
    base = rel.rsplit("/", 1)[-1]
    if rel.startswith("notes/") or base.endswith(".md"):
        return "notes"
    if rel.startswith("todo/"):
        return "done" if base.startswith("done") else "todo"
    return "records"


@app.route("/conflicts")
def conflicts_page():
    conflicts = ptos.find_sync_conflicts()
    diffs = {}
    for c in conflicts:
        if c["file_type"] == "records":
            diffs[c["conflict_path"]] = ptos.diff_records_conflict(
                c["original_path"], c["conflict_path"])
        elif c["file_type"] in ("todo", "done"):
            diffs[c["conflict_path"]] = ptos.diff_todos_conflict(
                c["original_path"], c["conflict_path"])
        elif c["file_type"] == "notes":
            note_data = {}
            orig_full = os.path.join(ptos.BASE_DIR, c["original_path"])
            conf_full = os.path.join(ptos.BASE_DIR, c["conflict_path"])
            try:
                with open(orig_full, encoding="utf-8") as f:
                    note_data["orig"] = f.read()[:1000]
            except Exception:
                note_data["orig"] = ""
            try:
                with open(conf_full, encoding="utf-8") as f:
                    note_data["conf"] = f.read()[:1000]
            except Exception:
                note_data["conf"] = ""
            diffs[c["conflict_path"]] = note_data
    return render_template("conflicts.html",
                           conflicts=conflicts, diffs=diffs)


@app.route("/api/conflict/resolve", methods=["POST"])
def api_conflict_resolve():
    from ptos_todo import parse_todo_line, save_todos
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    action = data.get("action")
    conflict_path = data.get("conflict_path", "")
    original_path = data.get("original_path", "")
    conf_full = os.path.join(ptos.BASE_DIR, conflict_path)
    orig_full = os.path.join(ptos.BASE_DIR, original_path)
    if not ptos._path_within(conf_full, ptos.BASE_DIR):
        return jsonify(ok=False, error="Invalid conflict_path"), 400
    if not ptos._path_within(orig_full, ptos.BASE_DIR):
        return jsonify(ok=False, error="Invalid original_path"), 400
    file_type = data.get("file_type") or _conflict_file_type(conflict_path)

    if not os.path.exists(conf_full):
        return jsonify(ok=False, error="Conflict file not found"), 404

    # Optimistic emit: most actions here rewrite the original file; a failed
    # action only costs one harmless refetch. Journal paths map to None (no
    # journal scope yet), so those resolve silently.
    conflict_scope = (svc.scope_for_data_path(conflict_path)
                      or svc.scope_for_data_path(original_path))
    if conflict_scope:
        _emit_data_changed(conflict_scope)

    try:
        if action == "import_records":
            lines = data.get("lines", [])
            resolved = ptos.import_conflict_lines(
                original_path, conflict_path, lines, file_type)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=resolved, remaining=remaining)

        elif action == "import_all_records":
            ptos.import_all_conflict(original_path, conflict_path, file_type)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=True, remaining=remaining)

        elif action == "replace_record":
            line = data.get("line", "")
            target = data.get("target", "")
            resolved = ptos.replace_conflict_line(
                original_path, conflict_path, line, target, file_type)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=resolved, remaining=remaining)

        elif action == "skip_record":
            line = data.get("line", "")
            resolved = ptos.skip_conflict_line(
                original_path, conflict_path, line, file_type)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=resolved, remaining=remaining)

        elif action == "keep_original":
            os.remove(conf_full)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=True, remaining=remaining)

        elif action == "keep_conflict":
            with open(conf_full, "rb") as fh:
                data = fh.read()
            with ptos.AtomicWrite(orig_full) as w:
                w.stream.write(data)
            os.remove(conf_full)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=True, remaining=remaining)

        elif action == "edit_record":
            line = data.get("line", "")
            keep = data.get("choice", "original")
            replacement = line if keep == "conflict" else None
            resolved = ptos.resolve_edit_conflict(
                original_path, conflict_path, line, replacement, file_type)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=resolved, remaining=remaining)

        elif action == "resolve_todo_choice":
            choice = data.get("choice")  # "original" | "conflict" | "skip"
            desc = data.get("description", "")
            resolved = ptos.resolve_todo_edit_conflict(
                original_path, conflict_path, desc, choice, file_type)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=resolved, remaining=remaining)

        elif action == "add_todo":
            todo_line = data.get("line", "")
            if todo_line:
                orig_todos = []
                with open(orig_full, encoding="utf-8") as f:
                    for line in f:
                        line = line.rstrip("\n")
                        if line.strip():
                            orig_todos.append(parse_todo_line(line))
                orig_todos.append(parse_todo_line(todo_line))
                save_todos(orig_full, orig_todos)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, remaining=remaining)

        elif action == "import_all_todos":
            ptos.import_all_conflict(original_path, conflict_path, file_type)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=True, remaining=remaining)

        elif action == "save_merged_note":
            content = data.get("content", "")
            with ptos.AtomicWrite(orig_full) as w:
                w.stream.write(content.encode("utf-8"))
            os.remove(conf_full)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=True, remaining=remaining)

        elif action == "remove_conflict":
            os.remove(conf_full)
            remaining = len(ptos.find_sync_conflicts())
            return jsonify(ok=True, resolved=True, remaining=remaining)

        else:
            return jsonify(ok=False, error=f"Unknown action: {action}"), 400

    except Exception as e:
        return jsonify(ok=False, error=str(e)), 500


def _toml_val(v):
    if isinstance(v, bool):   return "true" if v else "false"
    if isinstance(v, int):    return str(v)
    if isinstance(v, float):  return str(v)
    if isinstance(v, list):
        items = ", ".join(f'"{x}"' if isinstance(x, str) else str(x) for x in v)
        return f"[{items}]"
    if isinstance(v, dict):
        pairs = ", ".join(
            (f'{dk} = "{dv}"' if isinstance(dv, str) else f"{dk} = {dv}")
            for dk, dv in v.items()
        )
        return "{" + pairs + "}"
    return '"'  + str(v).replace("\\", "\\\\").replace('"'  , '\\"') + '"'


import re as _re_validate

_VALID_FIELD_TYPES = {"int", "string", "datetime", "bool"}
_DATE_EVAL_RE = _re_validate.compile(
    r'^(?:[\d\s.+\-*/()><=!e]|today|date|timedelta|\.days)+$',
    _re_validate.IGNORECASE,
)
_NUM_EVAL_RE = _re_validate.compile(r'^[\d\s\.\+\-\*\/\(\)e]+$')
_RESERVED_TOKENS = {"today", "date", "timedelta", "days"}

def _validate_derived_expr(expr, fname, tname=None):
    """Validate a derived field expression. Raises PTOSError on failure."""
    prefix = f"[type.{tname}.fields.{fname}]" if tname else f"[fields.{fname}]"
    if not expr or not expr.strip():
        raise PTOSError(f"{prefix}: derived expression is empty")
    s = expr.strip()
    uses_date = bool(_re_validate.search(r'\b(today|date|timedelta)\b', s))
    tokens = _re_validate.findall(r'\b[a-z][a-z0-9_]*\b', s, _re_validate.IGNORECASE)
    replaced = s
    for t in tokens:
        tl = t.lower()
        if tl in _RESERVED_TOKENS:
            continue
        replaced = _re_validate.sub(rf'\b{_re_validate.escape(t)}\b', '1', replaced)
    # strip .days — engine handles via regex before eval
    replaced = _re_validate.sub(r'\.days\b', '', replaced)
    re_ = _DATE_EVAL_RE if uses_date else _NUM_EVAL_RE
    if not re_.match(replaced):
        raise PTOSError(f"{prefix}: derived expression '{s}' contains unsupported tokens or syntax")
    try:
        test_expr = replaced
        if uses_date:
            test_expr = _re_validate.sub(r'\b(today|date)\b', '1', test_expr)
            test_expr = test_expr.replace('timedelta', '1')
        eval(test_expr, {"__builtins__": {}})  # noqa: S307
    except Exception as e:
        raise PTOSError(f"{prefix}: derived expression syntax error: {e}")


def _toml_kv(k, v):
    return f"{k} = {_toml_val(v)}"


def _build_schema_dict(old_schema, new_types, type_schemas,
                       new_global_fields=None,
                       new_shared_defs=None,
                       new_field_meta=None):
    """
    Merge Schema Builder state with the existing schema dict.
    Returns a plain Python dict ready for tomli_w.dump() via svc.save_schema().
    Same logic as the old _build_schema_toml but produces a dict instead of strings.
    """
    schema = {}

    # ── [types] ──────────────────────────────────────────────────────────────
    schema["types"] = {"allowed": list(new_types)}

    # ── [fields.*] global field metadata ─────────────────────────────────────
    old_fields = old_schema.get("fields", {})
    fm_source  = dict(old_fields)
    if new_field_meta and isinstance(new_field_meta, dict):
        for fname, fmeta in new_field_meta.items():
            if isinstance(fmeta, dict):
                fm_source[fname] = fmeta
    fields_out = {}
    _known_meta = {"type", "aggregatable", "dimension", "unit", "linkable", "derived"}
    for fname, fmeta in fm_source.items():
        if not isinstance(fmeta, dict):
            continue
        if fmeta.get("derived"):
            _validate_derived_expr(fmeta["derived"], fname)
        fd = {}
        fd["type"] = fmeta.get("type", "string")
        if "aggregatable" in fmeta: fd["aggregatable"] = fmeta["aggregatable"]
        if "linkable"     in fmeta: fd["linkable"]     = fmeta["linkable"]
        if "dimension"    in fmeta: fd["dimension"]    = fmeta["dimension"]
        if fmeta.get("unit"):       fd["unit"]         = fmeta["unit"]
        if fmeta.get("derived"):    fd["derived"]      = fmeta["derived"]
        for k, v in fmeta.items():
            if k not in _known_meta:
                fd[k] = v
        fields_out[fname] = fd
    schema["fields"] = fields_out

    # ── [shared.*] ───────────────────────────────────────────────────────────
    sd_source = new_shared_defs if new_shared_defs is not None                 else old_schema.get("shared", {})
    shared_out = {}
    _known_shared = {"type", "options", "is_int"}
    for sname, sdef in sd_source.items():
        if not isinstance(sdef, dict):
            continue
        sd = {"type": "int" if sdef.get("is_int") else "string"}
        opts = sdef.get("options", [])
        if opts:
            sd["options"] = opts
        for k, v in sdef.items():
            if k not in _known_shared:
                sd[k] = v
        shared_out[sname] = sd
    schema["shared"] = shared_out

    # ── [global_fields.*] ────────────────────────────────────────────────────
    gf_source = new_global_fields if new_global_fields is not None                 else old_schema.get("global_fields", {})
    gf_out = {}
    _known_gf = {"type", "options", "linkable", "is_int"}
    for fname, fdef in gf_source.items():
        if not isinstance(fdef, dict):
            continue
        gfd = {"type": "int" if fdef.get("is_int") else "string"}
        opts = fdef.get("options", [])
        if opts:
            gfd["options"] = opts
        if fdef.get("linkable"):
            gfd["linkable"] = True
        for k, v in fdef.items():
            if k not in _known_gf:
                gfd[k] = v
        gf_out[fname] = gfd
    schema["global_fields"] = gf_out

    # ── [type.*] ─────────────────────────────────────────────────────────────
    old_types  = old_schema.get("type", {})
    types_out  = {}

    for tname in new_types:
        ts_new = type_schemas.get(tname, {})
        ts_old = old_types.get(tname, {})
        tdict  = {}

        required = ts_new.get("required", ts_old.get("required", []))
        if required:
            tdict["required"] = list(required)

        # ── fields ──
        fields_new  = ts_new.get("fields", {})
        fields_old  = ts_old.get("fields", {})
        derived_new = ts_new.get("derived_fields", {})

        seen = list(fields_new.keys())
        for fn in derived_new:
            if fn not in seen: seen.append(fn)

        fields_dict = {}
        _known_field = {"use", "parent", "options_by_parent", "options",
                        "is_int", "is_datetime", "is_bool", "type", "linkable"}
        for fname in seen:
            fdef_new     = fields_new.get(fname)
            fdef_old     = fields_old.get(fname, {})
            fdef_derived = derived_new.get(fname)

            if fdef_derived is not None:
                expr = fdef_derived.get("expr", "")
                if expr:
                    _validate_derived_expr(expr, fname, tname)
                fd = {}
                if fdef_derived.get("expr"):  fd["derived"] = fdef_derived["expr"]
                if fdef_derived.get("type"):  fd["type"]    = fdef_derived["type"]
                for k, v in fdef_derived.items():
                    if k not in {"expr", "type"}:
                        fd[k] = v
                fields_dict[fname] = fd
            elif fdef_new is not None:
                fd = {}
                if fdef_new.get("use"):
                    fd["use"] = fdef_new["use"]
                elif fdef_new.get("parent"):
                    fd["parent"] = fdef_new["parent"]
                    by_parent = fdef_new.get("options_by_parent", {})
                    if by_parent:
                        fd["options"] = {pv: list(popts)
                                         for pv, popts in by_parent.items()}
                elif fdef_new.get("is_int"):
                    fd["type"] = "int"
                elif fdef_new.get("is_datetime"):
                    fd["type"] = "datetime"
                elif fdef_new.get("is_bool"):
                    fd["type"] = "bool"
                else:
                    fd["type"] = "string"
                    opts = fdef_new.get("options", [])
                    if opts:
                        fd["options"] = list(opts)
                if fdef_new.get("linkable"):
                    fd["linkable"] = True
                for k, v in fdef_new.items():
                    if k not in _known_field and v is not None:
                        fd[k] = v
                fields_dict[fname] = fd
            else:
                # preserve old field verbatim
                if isinstance(fdef_old, dict):
                    fields_dict[fname] = dict(fdef_old)

        if fields_dict:
            tdict["fields"] = fields_dict

        # ── tags ──
        tags_new = ts_new.get("tags", {})
        tags_old = ts_old.get("tags", {})
        seen_tags = list(tags_new.keys())

        tags_dict = {}
        for tfield in seen_tags:
            tdef_new = tags_new.get(tfield)
            tdef_old = tags_old.get(tfield, {})
            if tdef_new is not None:
                opts_dict = {fval: list(tags)
                             for fval, tags in tdef_new.items() if tags}
                if opts_dict:
                    tags_dict[tfield] = {"options": opts_dict}
            else:
                if isinstance(tdef_old, dict):
                    tags_dict[tfield] = dict(tdef_old)
        if tags_dict:
            tdict["tags"] = tags_dict

        # ── conditions ──
        conditions_new = ts_new.get("conditions", {})
        conditions_old = ts_old.get("conditions", {})
        all_cfields = list(conditions_new.keys())

        conds_dict = {}
        for cname in all_cfields:
            cdef_new = conditions_new.get(cname)
            cdef_old = conditions_old.get(cname, {})
            if cdef_new is not None:
                tfield = cdef_new.get("trigger_field", "")
                tval   = cdef_new.get("trigger_value", "")
                if tfield and tval:
                    conds_dict[cname] = {"when": {tfield: tval}}
            else:
                if isinstance(cdef_old, dict):
                    conds_dict[cname] = dict(cdef_old)
        if conds_dict:
            tdict["conditions"] = conds_dict

        # ── log_group and other unknown top-level type keys ──
        _known_type_keys = {"required", "fields", "tags", "conditions"}
        ts_old = old_types.get(tname, {})
        for k, v in ts_old.items():
            if k not in _known_type_keys and k not in tdict:
                tdict[k] = v
        for k, v in ts_new.items():
            if k not in _known_type_keys:
                tdict[k] = v

        types_out[tname] = tdict

    schema["type"] = types_out

    # ── carry over unknown top-level sections ────────────────────────────────
    # This builder reconstructs the file from known parts only, so any section
    # it does not model would be silently dropped on every save. [demo] (the
    # demo log group) is one such section; this keeps it and any future
    # top-level key the engine reads.
    _known_top = {"types", "fields", "global_fields", "type", "shared"}
    for key, val in old_schema.items():
        if key not in _known_top and key not in schema:
            schema[key] = val
    return schema

# ------------------------------------------------------------
# Board / Kanban
# ------------------------------------------------------------

@app.route("/habits")
def habits():
    time_param = request.args.get("time", "")
    custom_time = request.args.get("custom_time", "")
    from_date = request.args.get("from_date") or None
    to_date = request.args.get("to_date") or None
    if from_date:
        resolved_time = "range"
    elif time_param in ("custom", "year", "month", "date") and custom_time \
            and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", custom_time):
        resolved_time = custom_time
    else:
        resolved_time = time_param or None
    try:
        names = svc.get_habit_names()
    except Exception:
        names = []
    data = {}
    for n in names:
        try:
            data[n] = svc.get_habit_data(n, time=resolved_time,
                                         from_date=from_date, to_date=to_date)
        except Exception:
            continue
    if request.args.get("legacy") == "1":
        return render_template("habits.html",
            tab="habits", title="Habits",
            now=_now_str(), habits=data,
            today_date=dt.date.today().isoformat(),
            time_options=_habit_time_options(),
            time=time_param, custom_time=custom_time,
            from_date=from_date or "", to_date=to_date or "",
            year_range=_YEAR_RANGE,
            habit_record_names=_habit_record_names(),
            types=(svc.get_schema().get("types", {}).get("allowed", []) if hasattr(svc, "get_schema") else []))

    items = []
    page_data = []
    for name, habit in data.items():
        body = 'view = "habit"\nname = ' + json.dumps(name)
        if resolved_time:
            body += "\ntime = " + json.dumps(str(resolved_time))
        if from_date:
            body += "\nfrom_date = " + json.dumps(from_date)
        if to_date:
            body += "\nto_date = " + json.dumps(to_date)
        items.append({"body": body, "interactive": True})
        page_data.append(dict(habit, kind="habit", title=name.replace("_", " "),
                              link="/habits"))
    if from_date:
        picker_time, picker_custom = "range", ""
    elif time_param in ("year", "month", "date"):
        picker_time, picker_custom = time_param, custom_time or ""
    elif re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", str(resolved_time or "")):
        picker_time = {4: "year", 7: "month", 10: "date"}[len(str(resolved_time))]
        picker_custom = str(resolved_time)
    else:
        picker_time, picker_custom = time_param or "", ""
    month_source = picker_custom or from_date or dt.date.today().isoformat()
    month_match = re.match(r"^(\d{4})-(\d{2})", month_source)
    month_year = int(month_match.group(1)) if month_match else dt.date.today().year
    month_num = int(month_match.group(2)) if month_match else dt.date.today().month
    month_label = dt.date(month_year, month_num, 1).strftime("%B %Y")
    return render_template("page_shell.html",
        tab="habits", title="Habits", page_title="Habits", now=_now_str(),
        configure_url="/query-builder?section=habits", time_options=_habit_time_options(),
        time_value=picker_time, custom_time=picker_custom,
        from_date=from_date or "", to_date=to_date or "", year_range=_YEAR_RANGE,
        default_time_label="This month (default)", page_data=page_data,
        page_spec={"items": items, "kind": "habit"},
        page_state={"month": {"year": month_year, "month": month_num},
                    "monthParam": "custom_time",
                    "empty": "No habits configured." if not names else ""},
        month_navigation=True, month_label=month_label, select_controls=[],
        habit_configs={k.split('.', 1)[1]: v for k, v in ptos.get_queries().items() if k.startswith("habit.")},
         habit_record_names=_habit_record_names(),
         types=svc.get_schema().get("types", {}).get("allowed", []))


@app.route("/api/habit/toggle", methods=["POST"])
def habit_toggle():
    data = request.get_json(silent=True) or {}
    habit_name = data.get("habit_name", "")
    date_str = data.get("date", "")
    if not habit_name or not date_str:
        return jsonify(ok=False, error="Missing habit_name or date")
    try:
        result = svc.toggle_habit_day(habit_name, date_str)
        return jsonify(ok=True, **result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("Habit toggle failed")
        return jsonify(ok=False, error=str(e))


# ── Favorites (bookmarks) ─────────────────────────────────────────────────────

@app.route("/favorites")
def favorites_page():
    return render_template("favorites.html", tab="favorites",
                           title="Pinned pages", now=_now_str(),
                           favorites=svc.get_favorites())


@app.route("/api/favorites/add", methods=["POST"])
def api_favorite_add():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    try:
        items = svc.add_favorite(data.get("name", ""), data.get("url", ""))
        return jsonify(ok=True, favorites=items)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/favorites/remove", methods=["POST"])
def api_favorite_remove():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    try:
        items = svc.remove_favorite(data.get("url", ""))
        return jsonify(ok=True, favorites=items)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/favorites/rename", methods=["POST"])
def api_favorite_rename():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    try:
        items = svc.rename_favorite(data.get("url", ""), data.get("name", ""))
        return jsonify(ok=True, favorites=items)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/favorites/move", methods=["POST"])
def api_favorite_move():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    try:
        items = svc.move_favorite(data.get("url", ""), data.get("direction", ""))
        return jsonify(ok=True, favorites=items)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))


@app.route("/thresholds")
@app.route("/thresholds/<time>")
def thresholds_page(time=None):
    # Support query params for custom time / date range (same as home page)
    time_param = request.args.get("time", time)
    custom_time = request.args.get("custom_time", "")
    from_date = request.args.get("from_date") or None
    to_date = request.args.get("to_date") or None
    if from_date:
        resolved_time = "range"
    elif time_param in ("custom", "year", "month", "date") and custom_time and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", custom_time):
        resolved_time = custom_time
    else:
        resolved_time = time_param
    try:
        data = _decorate_thresholds(svc.get_all_threshold_status(
            time=resolved_time, from_date=from_date, to_date=to_date))
    except Exception:
        data = []
    # Manage UI data: raw threshold configs + metric/query candidate names
    try:
        thr_configs = ptos.get_thresholds()
    except Exception:
        thr_configs = {}
    try:
        cand = svc.get_embed_candidates()
        thr_metric_opts = list(cand.get("queries", [])) + list(cand.get("metrics", []))
    except Exception:
        thr_metric_opts = []
    if request.args.get("legacy") == "1":
        return render_template("thresholds.html",
            tab="thresholds", title="Thresholds",
            now=_now_str(), thresholds=data, time=time_param or "",
            custom_time=custom_time, from_date=from_date or "",
            to_date=to_date or "",
            time_options=_get_time_options(), year_range=_YEAR_RANGE,
            threshold_configs=thr_configs, threshold_metric_opts=thr_metric_opts)

    embed_spec = {"view": "threshold", "all": True}
    if resolved_time:
        embed_spec["time"] = resolved_time
    if from_date:
        embed_spec["from_date"] = from_date
    if to_date:
        embed_spec["to_date"] = to_date
    try:
        page_data = svc.resolve_embed(embed_spec)
        _decorate_thresholds(page_data.get("thresholds", []))
        page_error = None
    except PTOSError as e:
        page_data = None
        page_error = str(e)
    embed_body = 'view = "threshold"\nall = true'
    if resolved_time:
        embed_body += "\ntime = " + json.dumps(str(resolved_time))
    if from_date:
        embed_body += "\nfrom_date = " + json.dumps(from_date)
    if to_date:
        embed_body += "\nto_date = " + json.dumps(to_date)
    if from_date:
        picker_time, picker_custom = "range", ""
    elif time_param in ("year", "month", "date"):
        picker_time, picker_custom = time_param, custom_time or ""
    elif re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", str(resolved_time or "")):
        picker_time = {4: "year", 7: "month", 10: "date"}[len(str(resolved_time))]
        picker_custom = str(resolved_time)
    else:
        picker_time, picker_custom = time_param or "", ""
    return render_template("page_shell.html",
        tab="thresholds", title="Thresholds", page_title="Thresholds",
        now=_now_str(), configure_url="/query-builder?section=thresholds",
        time_options=_get_time_options(), time_value=picker_time,
        custom_time=picker_custom, from_date=from_date or "",
        to_date=to_date or "", default_time_label="Per-threshold time",
        year_range=_YEAR_RANGE, page_data=page_data or {},
        page_error=page_error,
        page_spec={"body": embed_body, "kind": "threshold"},
        page_state={"time": time_param or "", "error": page_error},
        threshold_configs=thr_configs, threshold_metric_opts=thr_metric_opts)


@app.route("/calendar")
@app.route("/calendar/<name>")
def calendar_view(name=None):
    try:
        names = svc.get_calendar_names()
    except Exception:
        names = []
    year = request.args.get("year", type=int)
    month = request.args.get("month", type=int)
    # No name = the implicit global "All records" view
    if name:
        try:
            data = svc.get_calendar_data(name, year, month)
        except PTOSError as e:
            data = None
        except Exception as e:
            log.exception("Calendar data load failed")
            data = None
    else:
        data = svc.get_calendar_data("__all__", year, month)
    if request.args.get("legacy") == "1":
        return render_template("calendar.html",
            tab="calendar", title="Calendar",
            now=_now_str(), today=dt.date.today(),
            calendars=names, active=name or "__all__", data=data)

    active = name or "__all__"
    year = year or dt.date.today().year
    month = month or dt.date.today().month
    embed_spec = {"view": "calendar", "name": active,
                  "time": f"{year:04d}-{month:02d}"}
    try:
        page_data = svc.resolve_embed(embed_spec)
        page_error = None
    except PTOSError as e:
        page_data = None
        page_error = str(e)
    embed_body = ('view = "calendar"\nname = ' + json.dumps(active) +
                  "\ntime = " + json.dumps(f"{year:04d}-{month:02d}"))
    month_label = dt.date(year, month, 1).strftime("%B %Y")
    return render_template("page_shell.html",
        tab="calendar", title="Calendar", page_title="Calendar", now=_now_str(),
        configure_url=("/query-builder?section=calendars" if active == "__all__"
                       else "/query-builder?section=calendars&edit=" + quote(active)),
        time_options=[], time_value="", custom_time="", from_date="", to_date="",
        year_range=_YEAR_RANGE, page_data=page_data or {},
        page_spec={"body": embed_body, "kind": "calendar"},
        page_state={"error": page_error, "month": {"year": year, "month": month}},
        month_navigation=True, month_label=month_label,
        select_controls=[{"label": "Calendar", "param": "calendar", "body_key": "name",
                          "path_prefix": "/calendar", "value": active,
                          "options": [("All records", "__all__")] +
                                     [(n.replace("_", " "), n) for n in names]}],
        calendar_configs={k.split('.', 1)[1]: v for k, v in ptos.get_queries().items() if k.startswith("calendar.")},
         calendar_record_names=[],
         types=svc.get_schema().get("types", {}).get("allowed", []))

@app.route("/projects")
def projects_page():
    try:
        projects = svc.get_projects_overview()
    except Exception as e:
        log.exception("Projects load failed")
        projects = []
    if request.args.get("legacy") == "1":
        return render_template("projects.html",
            tab="projects", title="Projects",
            now=_now_str(), today=dt.date.today(),
            projects=projects)

    items = []
    page_data = []
    for project in projects:
        name = str(project.get("name") or "")
        body = 'view = "project"\nname = ' + json.dumps(name)
        items.append({"body": body, "interactive": True})
        data = svc._project_json(project)
        data.update({"title": project.get("label") or name,
                     "link": project.get("link_target") or "/projects"})
        page_data.append(json_safe(data))
    return render_template("page_shell.html",
        tab="projects", title="Projects", page_title="Projects", now=_now_str(),
        configure_url="/projects/new", configure_label="New Project",
        time_options=[], time_value="",
        custom_time="", from_date="", to_date="", year_range=_YEAR_RANGE,
        page_data=page_data, page_spec={"items": items, "kind": "project"},
        page_state={"empty": "No projects configured." if not projects else ""},
        select_controls=[])


@app.route("/projects/new", methods=["GET", "POST"])
def project_new_page():
    boards = []
    try:
        boards = list(svc.get_boards().keys())
    except Exception:
        pass
    if request.method == "GET":
        label = request.args.get("label", "")
        key = svc._name_to_key(label) if label else ""
        return render_template("project_form.html",
            tab="projects", title="New Project",
            mode="new", label=label, key=key,
            todo_project=key, tag_filters=f"project={key}" if key else "",
            board="", notes_path=f"Projects/{label}" if label else "",
            boards=boards, error=None)
    label = request.form.get("label", "").strip()
    key = request.form.get("config_key", "").strip()
    todo_project = request.form.get("todo_project", "").strip()
    tag_raw = request.form.get("tag_filters", "").strip()
    board = request.form.get("board", "").strip()
    notes_path = request.form.get("notes_path", "").strip()
    if not label:
        return render_template("project_form.html",
            tab="projects", title="New Project",
            mode="new", label=label, key=key,
            todo_project=todo_project, tag_filters=tag_raw,
            board=board, notes_path=notes_path,
            boards=boards, error="Label is required")
    if not key:
        key = svc._name_to_key(label)
    tag_filters = [t.strip() for t in tag_raw.split(",") if t.strip()] if tag_raw else []
    cfg = {"label": label, "todo_project": todo_project,
           "tag_filters": tag_filters, "board": board, "notes_path": notes_path}
    try:
        svc.save_project(key, cfg)
    except PTOSError as e:
        return render_template("project_form.html",
            tab="projects", title="New Project",
            mode="new", label=label, key=key,
            todo_project=todo_project, tag_filters=tag_raw,
            board=board, notes_path=notes_path,
            boards=boards, error=str(e))
    if notes_path:
        return redirect(f"/notes/edit/{notes_path}/index.md")
    return redirect("/projects")


@app.route("/projects/<name>/edit", methods=["GET", "POST"])
def project_edit_page(name):
    try:
        projects = ptos.get_projects()
    except Exception:
        projects = {}
    cfg = projects.get(name)
    if not cfg:
        raise PTOSError(f"Project '{name}' not found")
    boards = []
    try:
        boards = list(svc.get_boards().keys())
    except Exception:
        pass
    if request.method == "GET":
        return render_template("project_form.html",
            tab="projects", title=f"Edit: {cfg.get('label', name)}",
            mode="edit", name=name,
            label=cfg.get("label", ""), key=name,
            todo_project=cfg.get("todo_project", ""),
            tag_filters=", ".join(cfg.get("tag_filters", [])),
            board=cfg.get("board", ""),
            notes_path=cfg.get("notes_path", ""),
            boards=boards, error=None)
    label = request.form.get("label", "").strip()
    todo_project = request.form.get("todo_project", "").strip()
    tag_raw = request.form.get("tag_filters", "").strip()
    board = request.form.get("board", "").strip()
    notes_path = request.form.get("notes_path", "").strip()
    if not label:
        return render_template("project_form.html",
            tab="projects", title=f"Edit: {name}",
            mode="edit", name=name,
            label=label, key=name,
            todo_project=todo_project, tag_filters=tag_raw,
            board=board, notes_path=notes_path,
            boards=boards, error="Label is required")
    tag_filters = [t.strip() for t in tag_raw.split(",") if t.strip()] if tag_raw else []
    new_cfg = {"label": label, "todo_project": todo_project,
               "tag_filters": tag_filters, "board": board, "notes_path": notes_path}
    try:
        svc.save_project(name, new_cfg)
    except PTOSError as e:
        return render_template("project_form.html",
            tab="projects", title=f"Edit: {name}",
            mode="edit", name=name,
            label=label, key=name,
            todo_project=todo_project, tag_filters=tag_raw,
            board=board, notes_path=notes_path,
            boards=boards, error=str(e))
    return redirect("/projects")


@app.route("/projects/<name>/delete", methods=["GET", "POST"])
def project_delete_page(name):
    try:
        projects = ptos.get_projects()
    except Exception:
        projects = {}
    cfg = projects.get(name)
    if not cfg:
        raise PTOSError(f"Project '{name}' not found")
    if request.method == "GET":
        return render_template("project_delete.html",
            tab="projects", title=f"Delete: {cfg.get('label', name)}",
            name=name, label=cfg.get("label", name), error=None)
    try:
        svc.delete_project(name)
    except PTOSError as e:
        return render_template("project_delete.html",
            tab="projects", title=f"Delete: {cfg.get('label', name)}",
            name=name, label=cfg.get("label", name), error=str(e))
    return redirect("/projects")


@app.route("/board")
def board():
    try:
        boards = svc.get_boards()
        schema = svc.get_schema()
        types  = schema.get("types", {}).get("allowed", [])
    except Exception:
        boards = {}
        types  = []
    # Pick first board if none selected
    active_board = request.args.get("board")
    if not active_board and boards:
        active_board = list(boards.keys())[0]
    view = request.args.get("view", "kanban")
    if view not in ("kanban", "grid"):
        view = "kanban"
    time_param = request.args.get("time", "")
    custom_time = request.args.get("custom_time", "")
    from_date = request.args.get("from_date") or None
    to_date = request.args.get("to_date") or None
    if from_date:
        resolved_time = "range"
    elif time_param in ("custom", "year", "month", "date") and custom_time \
            and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", custom_time):
        resolved_time = custom_time
    else:
        resolved_time = time_param or None
    board_data = None
    if active_board and active_board in boards:
        try:
            board_data = svc.get_board_data(active_board, time=resolved_time,
                                            from_date=from_date, to_date=to_date)
        except Exception:
            pass
    return render_template("board.html",
        tab="board", title="Board",
        now=_now_str(), boards=boards,
        active_board=active_board,
        board_data=board_data,
        board_configs=boards,
        view=view,
        time=time_param, custom_time=custom_time,
        from_date=from_date or "", to_date=to_date or "",
        time_options=_get_time_options(), year_range=_YEAR_RANGE,
        rollup_fmt=ptos.fmt,
        rollup_avg_fmt=ptos.fmt_avg)


@app.route("/board/advance", methods=["POST"])
def board_advance():
    """Advance (move) a record to another column.
    Creates a new record with the source record's date and target type.
    Source record stays. Returns new record info."""
    data = request.get_json(silent=True) or {}
    old_line = data.get("line", "")
    lineno   = data.get("lineno")
    target   = data.get("target_type", "")
    if not old_line or lineno is None or not target:
        return jsonify(ok=False, error="Missing required fields: line, lineno, target_type")
    if lineno < 0:
        return jsonify(ok=False, error="Invalid line number")
    try:
        result = svc.advance_record(
            old_line, lineno, target,
        )
        return jsonify(ok=True, data=result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("Board advance failed")
        return jsonify(ok=False, error=str(e))


@app.route("/board/move", methods=["POST"])
def board_move():
    """Move a card within a status board: rewrites the board's set_field to
    the target lane's value in place. One record stays one card."""
    data = request.get_json(silent=True) or {}
    board_name = data.get("board", "")
    filepath   = data.get("filepath", "")
    old_line   = data.get("line", "")
    lineno     = data.get("lineno")
    target_lane = data.get("target_lane", "")
    if not board_name or not filepath or not old_line or lineno is None or not target_lane:
        return jsonify(ok=False, error="Missing required fields: board, filepath, line, lineno, target_lane")
    if lineno < 0:
        return jsonify(ok=False, error="Invalid line number")
    try:
        svc.board_move_record(board_name, filepath, old_line, lineno, target_lane)
        return jsonify(ok=True)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("Board move failed")
        return jsonify(ok=False, error=str(e))


@app.route("/api/board/field-overlap", methods=["POST"])
def board_field_overlap():
    """Return common fields shared by all given record types."""
    data = request.get_json(silent=True) or {}
    types = data.get("types", [])
    if not types:
        return jsonify(ok=False, error="No types provided")
    try:
        schema = svc.get_schema()
        overlap = ptos.get_column_field_overlap(types, schema)
        all_fields = set()
        for t in types:
            all_fields.update(ptos.filter_fields_for_type(t, schema))
        all_sorted = sorted(all_fields - {"date", "type", "note"})
        agg_fields = schema.get("fields", {})
        aggregatable_overlap = [
            f for f in overlap
            if f not in ("date", "type", "note") and agg_fields.get(f, {}).get("aggregatable")
        ]
        aggregatable_all = [
            f for f in all_sorted
            if agg_fields.get(f, {}).get("aggregatable")
        ]
        return jsonify(ok=True, overlap=overlap, all_fields=all_sorted,
                       aggregatable_overlap=aggregatable_overlap,
                       aggregatable_all=aggregatable_all)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


# ------------------------------------------------------------
# Entity view
# ------------------------------------------------------------

@app.route("/entity")
def entity_page():
    """Show all records for a single entity (field=value), with table + grid toggle."""
    field = request.args.get("field", "").strip()
    value = request.args.get("value", "").strip()
    if not field or not value:
        try:
            suggestions = svc.get_entity_suggestions()
        except Exception:
            suggestions = []
        return render_template("entity.html",
            tab="entity", title="Entity",
            entity=None, field=field, value=value,
            suggestions=suggestions,
            time="", custom_time="",
            from_date="", to_date="",
            time_options=_get_time_options(), year_range=_YEAR_RANGE,
            fmt=ptos.fmt)

    type_filter = request.args.get("type") or None
    time_param = request.args.get("time", "")
    custom_time = request.args.get("custom_time", "")
    from_date = request.args.get("from_date") or None
    to_date = request.args.get("to_date") or None
    if from_date:
        resolved_time = "range"
    elif time_param in ("custom", "year", "month", "date") and custom_time \
            and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", custom_time):
        resolved_time = custom_time
    else:
        resolved_time = time_param or "all"

    try:
        entity = svc.get_entity_data(field, value, type_filter=type_filter,
                                     time=resolved_time)
    except PTOSError as e:
        return redirect(url_for("browse_get"))

    return render_template("entity.html",
        tab="entity", title=f"Entity: {value}",
        entity=entity, field=field, value=value,
        time=time_param, custom_time=custom_time,
        from_date=from_date or "", to_date=to_date or "",
        time_options=_get_time_options(), year_range=_YEAR_RANGE,
        fmt=ptos.fmt)


@app.route("/api/entity/run", methods=["POST"])
def entity_run():
    """Run an entity query via AJAX (used by the form)."""
    data = request.get_json(silent=True) or {}
    field = data.get("field", "").strip()
    value = data.get("value", "").strip()
    if not field or not value:
        return jsonify(ok=False, error="Field and value are required")
    return jsonify(ok=True, redirect=url_for("entity_page", field=field, value=value))


@app.route("/api/entity/field-values/<field>")
def api_entity_field_values(field):
    """Return top distinct values for a field across all records."""
    time = request.args.get("time", "ty")
    error = None
    try:
        values, total = svc.get_entity_field_values(field, time=time)
    except Exception as e:
        log.exception("Entity field-values lookup failed for %s", field)
        error = str(e)
        values, total = [], 0
    return jsonify(field=field, values=values, total=total, error=error)


# ------------------------------------------------------------
# Query Builder
# ------------------------------------------------------------

def _habit_record_names():
    try:
        res = svc.get_records(["type=habit"], "all")
        recs = res.get("records", []) if isinstance(res, dict) else []
    except Exception:
        recs = []
    names = set()
    for r in recs:
        v = r.get("name") if isinstance(r, dict) else None
        if v:
            names.add(str(v))
    return sorted(names)


@app.route("/query-builder")
def query_builder():
    try:
        queries = svc.get_queries()
        schema  = svc.get_schema()
        types   = schema.get("types", {}).get("allowed", [])
        field_types = _build_field_types(schema)
    except Exception:
        queries = {}
        types   = []
        field_types = {}
    
    # Collect all due configs from ["due.NAME"] dotted keys
    all_due_configs = {}
    for k, v in queries.items():
        if k.startswith("due.") and isinstance(v, dict):
            all_due_configs[k[4:]] = v
    
    # Ensure at least default exists
    if not all_due_configs:
        all_due_configs = {"default": {
            "type": types[0] if types else "",
            "key": "name",
            "sort_by": "",
            "days": 7,
            "exclude_results": []
        }}
    
    boards = {}
    for k, v in queries.items():
        if k.startswith("board.") and isinstance(v, dict):
            name = k[6:]
            cols = v.get("columns", [])
            if cols:
                boards[name] = {
                    "columns": cols,
                    "set_field": v.get("set_field", ""),
                    "time_window": v.get("time_window", "this-month"),
                    "limit": v.get("limit", 0),
                    "card_title_fields": v.get("card_title_fields", ""),
                    "match_field": v.get("match_field", ""),
                    "rollup_field": v.get("rollup_field", ""),
                    "rollup_op": v.get("rollup_op", "count"),
                }

    habits = {}
    for k, v in queries.items():
        if k.startswith("habit.") and isinstance(v, dict):
            name = k[6:]
            habits[name] = {
                "filters": v.get("filters", []),
                "weeks": v.get("weeks", 12),
                "toggleable": v.get("toggleable", True),
            }

    calendars = {}
    for k, v in queries.items():
        if k.startswith("calendar.") and isinstance(v, dict):
            name = k[9:]
            calendars[name] = {
                "filters": v.get("filters", []),
                "time_window": v.get("time_window", "this-month"),
                "display_fields": v.get("display_fields", []),
            }

    thresholds = {}
    for k, v in queries.items():
        if k.startswith("threshold.") and isinstance(v, dict):
            name = k[10:]
            thresholds[name] = {
                "metric": v.get("metric", ""),
                "agg": v.get("agg", ""),
                "sum_field": v.get("sum_field", ""),
                "value": v.get("value", ""),
                "direction": v.get("direction", "max"),
                "time": v.get("time", ""),
                "unit": v.get("unit", ""),
            }

    folder_options = sorted({
        item.get("folder", "") for item in svc.get_queries_catalog().get("items", [])
        if item.get("folder_source") == "explicit" and item.get("folder")
    })

    # Compute folder_tree from query name prefixes (3+ queries share prefix)
    folder_tree = {"": len(queries)}
    name_counts = {}
    for qname in queries:
        prefix = qname.split("_")[0] if "_" in qname else qname
        if prefix and prefix not in name_counts:
            name_counts[prefix] = 0
        if prefix:
            name_counts[prefix] = name_counts.get(prefix, 0) + 1
    for prefix, count in name_counts.items():
        if count >= 3:
            folder_tree[prefix] = count
    if "unfiled" not in folder_tree:
        folder_tree["unfiled"] = 0
    return render_template("query_builder.html",
        tab="query_builder", title="Query Builder",
        now=_now_str(), queries=queries, types=types,
        field_types=field_types,
        time_options=_get_time_options(), year_range=_YEAR_RANGE,
        due_config=all_due_configs, boards=boards, habits=habits,
        calendars=calendars, thresholds=thresholds,
     habit_record_names=_habit_record_names(), folder_tree=folder_tree,
     folder_options=folder_options)


@app.route("/api/query-builder/<kind>", methods=["POST"])
def query_builder_item(kind):
    """Scoped save/delete for a single query-builder section entry.

    POST body: {name, cfg?, action: "save"|"delete"}
    kind: query | metric | dashboard | alias | board | habit | calendar | threshold | due | project
    """
    _SAVE = {
        "query": svc.save_query_entry,
        "metric": svc.save_metric,
        "dashboard": svc.save_dashboard,
        "alias": svc.save_alias,
        "board": svc.save_board,
        "habit": svc.save_habit,
        "calendar": svc.save_calendar,
        "threshold": svc.save_threshold,
        "due": svc.save_due,
        "project": svc.save_project,
        "todo": svc.save_todo_view,
    }
    _DELETE = {
        "query": svc.delete_query_entry,
        "metric": svc.delete_metric,
        "dashboard": svc.delete_dashboard,
        "alias": svc.delete_alias,
        "board": svc.delete_board,
        "habit": svc.delete_habit,
        "calendar": svc.delete_calendar,
        "threshold": svc.delete_threshold,
        "due": svc.delete_due,
        "project": svc.delete_project,
        "todo": svc.delete_todo_view,
    }
    if kind not in _SAVE:
        return jsonify(ok=False, error=f"Unknown kind '{kind}'")
    data = request.get_json(silent=True) or {}
    name = data.get("name", "").strip()
    if not name:
        return jsonify(ok=False, error="No name provided")
    try:
        action = data.get("action", "save")
        if action == "delete":
            _DELETE[kind](name)
        else:
            _SAVE[kind](name, data.get("cfg", {}))
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/query-builder/run", methods=["POST"])
def query_builder_run():
    """Run an unsaved QB query spec (group/trend/pivot + chart) live."""
    data = request.get_json(silent=True) or {}
    try:
        result = svc.run_adhoc_query(data)
        return jsonify(ok=True, data=result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("Ad-hoc query run failed")
        return jsonify(ok=False, error=str(e))


# ------------------------------------------------------------
# Queries
# ------------------------------------------------------------

def _query_folder_badges(folder, catalog_items):
    """Q/M/D/T badge counts for one explicit folder (descendants included)."""
    counts = {"Q": 0, "M": 0, "D": 0, "T": 0}
    kinds = {"queries": "Q", "metrics": "M", "dashboards": "D", "thresholds": "T"}
    for item in catalog_items or []:
        value = item.get("folder", "")
        if item.get("folder_source") != "explicit" or not value:
            continue
        if value == folder or value.startswith(folder + "/"):
            key = kinds.get(item.get("kind"))
            if key:
                counts[key] += 1
    return "".join(
        '<span class="folder-kind-badge folder-kind-%s">%s %d</span>' %
        (key.lower(), key, count)
        for key, count in counts.items() if count
    )


def _query_folder_nodes(nodes, catalog_items):
    out = []
    for node in nodes or []:
        path = node.get("path", "")
        label = path.rsplit("/", 1)[-1]
        out.append(
            '<div class="folder-tree-node" data-folder="%s" '
            'data-count="%d"><span class="folder-tree-toggle">\u25be</span>'
            '<span class="folder-tree-name">%s <span class="folder-tree-count">(%d)</span></span>'
            '<span class="folder-tree-kind-badges">%s</span>'
            '<span class="folder-tree-node-actions">'
            '<button type="button" class="btn btn-link" data-folder-action="rename" aria-label="Rename %s">\u270e</button>'
            '<button type="button" class="btn btn-link" data-folder-action="move" aria-label="Move %s">\u2192</button>'
            '<button type="button" class="btn btn-link" data-folder-action="subfolder" aria-label="New subfolder in %s">+</button>'
            '<button type="button" class="btn btn-link" data-folder-action="delete" aria-label="Delete %s">\u00d7</button>'
            '</span></div>' % (
                html.escape(path, quote=True), node.get("count", 0),
                html.escape(label), node.get("count", 0),
                _query_folder_badges(path, catalog_items),
                html.escape(label, quote=True), html.escape(label, quote=True),
                html.escape(label, quote=True), html.escape(label, quote=True)))
        children = _query_folder_nodes(node.get("children"), catalog_items)
        if children:
            out.append('<div class="folder-tree-children">%s</div>' % children)
    return "".join(out)


def _render_query_folder_tree(folder_data, all_count, catalog_items):
    """Server-render the saved folder tree so folders exist before JS loads."""
    parts = [
        '<div class="folder-tree-node" data-folder="" data-folder-action="select"'
        ' data-folder-all onclick="onFolderSelect(\'\')">'
        '<span class="folder-tree-toggle">\u25be</span>'
        '<span class="folder-tree-name">All <span class="folder-tree-count">(%d)</span></span>'
        '<span class="folder-tree-kind-badges"></span></div>' % all_count,
        '<div class="folder-tree-node" data-folder="unfiled" data-folder-action="select">'
        '<span class="folder-tree-toggle">\u25be</span>'
        '<span class="folder-tree-name">Unfiled <span class="folder-tree-count">(%d)</span></span>'
        '<span class="folder-tree-kind-badges"></span></div>' % folder_data.get("unfiled", 0),
    ]
    parts.append(_query_folder_nodes(folder_data.get("folders"), catalog_items))
    return "".join(parts)


@app.route("/queries")
def queries_get():
    try:
        cand = svc.get_embed_candidates()
        catalog = svc.get_queries_catalog()
        folder_data = svc.list_folders()
        schema = svc.get_schema()
        field_types = _build_field_types(schema)
    except Exception:
        log.exception("Failed to load schema/queries for queries page")
        cand = {"queries": [], "metrics": [], "dashboards": [], "thresholds": []}
        catalog = {"items": [], "folders": {}, "queries": [], "metrics": [], "dashboards": [], "thresholds": []}
        folder_data = {"folders": [], "unfiled": 0, "suggested": []}
        field_types = {}
    if request.args.get("legacy") == "1":
        return render_template("queries_legacy.html",
            tab="queries", title="Queries", now=_now_str(),
            queries=cand["queries"],
            metrics=cand["metrics"],
            dashboards=cand["dashboards"],
            thresholds=cand["thresholds"],
            time_options=_get_time_options(), year_range=_YEAR_RANGE,
            current_time=request.args.get("time", ""),
            custom_time=request.args.get("custom_time", ""),
            from_date=request.args.get("from_date", ""),
            to_date=request.args.get("to_date", ""),
            field_types=field_types)
    all_count = len(catalog.get("items") or [])
    unfiled_count = folder_data.get("unfiled", 0)
    folder_tree_html = _render_query_folder_tree(
        folder_data, all_count, catalog.get("items") or [])
    return render_template("queries.html",
        tab="queries", title="Queries", now=_now_str(),
        queries=cand["queries"],
        metrics=cand["metrics"],
        dashboards=cand["dashboards"],
        thresholds=cand["thresholds"],
        catalog=catalog,
        folders=folder_data,
        folder_tree_html=folder_tree_html,
        all_count=all_count,
        unfiled_count=unfiled_count,
        time_options=_get_time_options(), year_range=_YEAR_RANGE,
        current_time=request.args.get("time", ""),
        custom_time=request.args.get("custom_time", ""),
        from_date=request.args.get("from_date", ""),
        to_date=request.args.get("to_date", ""),
        field_types=field_types)

@app.route("/queries/run", methods=["POST"])
def queries_run():
    data = request.get_json(silent=True) or {}
    kind = data.get("kind","q")
    name = data.get("name","")
    from_date = data.get("from_date") or None
    to_date   = data.get("to_date") or None
    raw_time = data.get("time","") or None
    # reject any value that is not a known alias and not a valid YYYY, YYYY-MM, or YYYY-MM-DD
    _valid = {code for _, code in _get_time_options()}
    if from_date:
        time = "range"
    elif raw_time and raw_time not in _valid and \
       not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", raw_time):
        return jsonify(ok=False, error=f"Invalid time window: {raw_time}")
    else:
        time = raw_time
    try:
        if kind == "d":
            result = svc.get_dashboard(name, time or "tm", use_dashboard_time=True,
                                       from_date=from_date, to_date=to_date)
            result["kind"] = "dashboard"
            # Add human-readable time label
            cfg = svc.get_config()
            cycles = cfg.get("cycles", {})
            custom_time = ""
            time_for_label = time or "tm"
            result["time_label"] = _build_period_label(time_for_label, custom_time, cycles)
        elif kind == "m":
            result = svc.get_metric(name, time or "tm", from_date=from_date, to_date=to_date)
            result["kind"] = "metric"
        else:
            result = svc.run_query(name, time, from_date=from_date, to_date=to_date)
        return jsonify(ok=True, data=result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


# ------------------------------------------------------------
# Markdown embeds (```ptos TOML blocks)
# ------------------------------------------------------------

@app.route("/api/embed/resolve", methods=["POST"])
def api_embed_resolve():
    data = request.get_json(silent=True) or {}
    body = data.get("body", "")
    context = data.get("context") if isinstance(data.get("context"), dict) else None
    if not isinstance(body, str) or not body.strip():
        return jsonify(ok=False, error="Empty embed")
    try:
        spec = tomllib.loads(body)
    except Exception as e:
        return jsonify(ok=False, error="Invalid embed TOML: " + str(e))
    try:
        resolved = svc.resolve_embed(spec, context=context)
        if (spec.get("live") is not False or
                (context and context.get("apply_time"))) and resolved.get("kind") == "threshold":
            _decorate_thresholds(resolved.get("thresholds") or [])
        if resolved.get("kind") == "time_picker":
            _decorate_time_picker(resolved)
        return jsonify(ok=True, data=json_safe(resolved))
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception:
        log.exception("Markdown widget result could not be rendered")
        return jsonify(ok=False, error="This widget could not be rendered")


def json_safe(value, _stack=None):
    """Convert resolver output to JSON-compatible values deterministically."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if _stack is None:
        _stack = set()
    if isinstance(value, dict):
        identity = id(value)
        if identity in _stack:
            raise ValueError("Circular resolver result")
        _stack.add(identity)
        try:
            return {str(key): json_safe(item, _stack)
                    for key, item in value.items()}
        finally:
            _stack.remove(identity)
    if isinstance(value, (list, tuple, set, frozenset)):
        identity = id(value)
        if identity in _stack:
            raise ValueError("Circular resolver result")
        _stack.add(identity)
        try:
            items = sorted(value, key=lambda item: str(item)) \
                if isinstance(value, (set, frozenset)) else value
            return [json_safe(item, _stack) for item in items]
        finally:
            _stack.remove(identity)
    return str(value)


WIDGET_BATCH_MAX_ITEMS = 200


@app.route("/api/widgets/resolve", methods=["POST"])
def api_widgets_resolve():
    """Resolve many embeds in one round trip (home page, batch previews).

    Body: {"items": [{"id": ..., "body": "<TOML>"}, ...]} ->
    {"ok": true, "results": [{"id": ..., "ok": true, "data": ...} |
                             {"id": ..., "ok": false, "error": ...}]}.
    Row caps apply here only: list kinds get limit=100 when the spec
    omits it (todo views are exempt — they keep their own 20 default),
    and a limit above 500 is an error (ptos_widgets). Threshold results
    come back with per-row `query_url` so the widget can link through
    to /queries like the home and /thresholds rows do.
    """
    data = request.get_json(silent=True) or {}
    items = data.get("items")
    if not isinstance(items, list):
        return jsonify(ok=False, error="JSON body required"), 400
    if len(items) > WIDGET_BATCH_MAX_ITEMS:
        return jsonify(ok=False,
                       error=f"Too many items (max {WIDGET_BATCH_MAX_ITEMS})"), 400
    context = data.get("context") if isinstance(
        data.get("context"), dict) else None
    results = []
    for item in items:
        wid = item.get("id") if isinstance(item, dict) else None
        body = item.get("body") if isinstance(item, dict) else None
        if not isinstance(body, str) or not body.strip():
            results.append({"id": wid, "ok": False, "error": "Empty embed"})
            continue
        try:
            spec = tomllib.loads(body)
        except Exception as e:
            results.append({"id": wid, "ok": False,
                            "error": "Invalid embed TOML: " + str(e)})
            continue
        try:
            limit = spec.get("limit")
            if (isinstance(limit, int) and not isinstance(limit, bool)
                    and limit > ptos_widgets.MAX_ROW_LIMIT):
                raise PTOSError(
                    f"'limit' above {ptos_widgets.MAX_ROW_LIMIT} is not "
                    f"allowed (got {limit!r})")
            # Todo views keep their own default limit (20) — the row cap
            # is a records-kind concern and would override the saved view.
            if spec.get("view") == "todo" or (
                    not spec.get("view")
                    and str(spec.get("name") or "")
                    in svc.get_todo_view_names()):
                pass
            elif not limit:
                spec = dict(spec)
                spec["limit"] = ptos_widgets.DEFAULT_ROW_LIMIT
            data = svc.resolve_embed(spec, context=context)
            if data.get("kind") == "threshold":
                _decorate_thresholds(data.get("thresholds") or [])
            if data.get("kind") == "time_picker":
                _decorate_time_picker(data)
            results.append({"id": wid, "ok": True, "data": json_safe(data)})
        except PTOSError as e:
            results.append({"id": wid, "ok": False, "error": str(e)})
        except Exception:
            log.exception("Widget batch item could not be rendered")
            results.append({"id": wid, "ok": False,
                            "error": "This widget could not be rendered"})
    return jsonify(ok=True, results=results)


@app.route("/api/embed/candidates", methods=["GET"])
def api_embed_candidates():
    try:
        cand = svc.get_embed_candidates()
    except Exception as e:
        return jsonify(ok=False, error=str(e))
    groups = [
        {"kind": "q", "label": "Queries", "items": cand["queries"]},
        {"kind": "m", "label": "Metrics", "items": cand["metrics"]},
        {"kind": "d", "label": "Dashboards", "items": cand["dashboards"]},
        {"kind": "t", "label": "Thresholds", "items": cand["thresholds"]},
        {"kind": "b", "label": "Boards", "items": cand["boards"]},
        {"kind": "h", "label": "Habits", "items": cand["habits"]},
        {"kind": "c", "label": "Calendars", "items": cand["calendars"]},
        {"kind": "u", "label": "Due", "items": cand["due"]},
        {"kind": "p", "label": "Projects", "items": cand["projects"]},
        {"kind": "v", "label": "Todo views", "items": cand["todos"]},
    ]
    _skip_time = {"year", "month", "date", "range"}
    time_options = [
        {"label": label, "value": code}
        for label, code in _get_time_options()
        if code not in _skip_time
    ]
    return jsonify(ok=True, groups=groups, time_options=time_options)


@app.route("/api/widgets/catalog", methods=["GET"])
def api_widgets_catalog():
    """Gallery catalog: categories, kind metadata, visible starters."""
    try:
        return jsonify(ok=True, **svc.get_widget_catalog())
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/widgets/options", methods=["GET"])
def api_widgets_options():
    """Option values for one gallery field source (?source=...)."""
    source = request.args.get("source", "")
    try:
        values = svc.get_widget_options(source)
        result = {"ok": True, "source": source, "values": values}
        if request.args.get("detail") == "1" and source.startswith("saved."):
            kind = source.split(".", 1)[1].strip()
            result["items"] = [
                {"name": name, **svc.describe_saved(kind, name)}
                for name in values
            ]
        return jsonify(**result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e)), 400
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 400


@app.route("/api/widgets/validate", methods=["POST"])
def api_widgets_validate():
    """Static spec validation for the gallery form.

    Body: {"body": "<TOML>"} or {"spec": {...}} ->
    {"ok": true, "errors": [{field, message}, ...]}. Always HTTP 200
    with `errors` (an invalid TOML body is one error on the body
    field); only a missing JSON body is 400.
    """
    data = request.get_json(silent=True) or {}
    spec = data.get("spec")
    if spec is None:
        body = data.get("body")
        if not isinstance(body, str) or not body.strip():
            return jsonify(ok=False, error="JSON body required"), 400
        try:
            spec = tomllib.loads(body)
        except Exception as e:
            return jsonify(ok=True, errors=[
                {"field": "body", "message": "Invalid TOML: " + str(e)}])
    try:
        res = svc.validate_widget_spec(spec)
        return jsonify(ok=True, errors=res["errors"])
    except PTOSError as e:
        return jsonify(ok=True, errors=[{"field": "spec", "message": str(e)}])
    except Exception as e:
        return jsonify(ok=True, errors=[{"field": "spec", "message": str(e)}])


@app.route("/dev/widgets")
def dev_widgets():
    from flask import abort
    if not _ASSET_DEV:
        abort(404)
    specs = [
        ("Records", 'view = "query"\nname = "expenses_by_category"'),
        ("Threshold", 'view = "threshold"\nname = "food_spend"'),
        ("Habit", 'view = "habit"\nname = "meditation"'),
        ("Todo", 'view = "todo"\nadd = true'),
        ("Due", 'view = "due"\nname = "default"'),
    ]
    return render_template("dev_widgets.html", dw_specs=specs)


# ------------------------------------------------------------
# Browse
# ------------------------------------------------------------

@app.route("/browse")
def browse_get():
    try:
        schema = svc.get_schema()
        types  = schema.get("types",{}).get("allowed",[])
        field_types = _build_field_types(schema)
        group_dimensions = _global_dimensions(schema)
    except PTOSError:
        types = []
        field_types = {}
        group_dimensions = ["date"]
    log_files = svc.get_log_files()
    if request.args.get("legacy") == "1":
        return render_template("browse_legacy.html",
            tab="browse", title="Browse", now=_now_str(),
            types=types, field_types=field_types, log_files=log_files,
            group_dimensions=group_dimensions,
            time_options=_get_time_options(), year_range=_YEAR_RANGE,
            current_time=request.args.get("time", "td"),
            custom_time=request.args.get("custom_time", ""),
            from_date=request.args.get("from_date", ""),
            to_date=request.args.get("to_date", ""))
    return render_template("browse.html",
        tab="browse", title="Browse", now=_now_str(),
        types=types, field_types=field_types, log_files=log_files,
        group_dimensions=group_dimensions,
        time_options=_get_time_options(), year_range=_YEAR_RANGE,
            current_time=request.args.get("time", "td"),
        custom_time=request.args.get("custom_time", ""),
        from_date=request.args.get("from_date", ""),
        to_date=request.args.get("to_date", ""))

@app.route("/browse/run", methods=["POST"])
def browse_run():
    data   = request.get_json(silent=True) or {}
    raw_time = data.get("time","td")
    from_date = data.get("from_date") or None
    to_date   = data.get("to_date") or None
    _valid = {code for _, code in _get_time_options()}
    if from_date:
        time = "range"
    elif raw_time and raw_time not in _valid and \
       not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", raw_time):
        time = "tm"
    else:
        time = raw_time
    search = data.get("search","") or None
    group  = data.get("group","") or None
    sort   = data.get("sort","") or None
    file   = data.get("file","") or None
    expr   = data.get("expr","").strip()
    where  = data.get("where",[])
    if isinstance(where, str):
        where = [where] if where.strip() else []
    if expr and where:
        combined = ptos.filters_to_expr(where)
        filters  = [f"({combined}) AND ({expr})"] if combined else [expr]
    elif expr:
        filters = [expr]
    elif where:
        filters = where
    else:
        filters = []
    try:
        if group:
            result = svc.get_group(filters, time, [group], from_file=file,
                                   from_date=from_date, to_date=to_date)
            result["kind"] = "group"
        else:
            result = svc.get_records(filters, time, search=search,
                                     sort=sort, from_file=file,
                                     from_date=from_date, to_date=to_date)
            result["kind"] = "records"
        return jsonify(ok=True, data=result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


# ------------------------------------------------------------
# Log Editor
# ------------------------------------------------------------

def _valid_log_filename(name):
    """A log filename (possibly in a log_group subdirectory): no traversal,
    not absolute, not empty. The Log Editor only touches *.log files inside
    RECORDS_DIR."""
    if not name or not isinstance(name, str):
        return False
    if not name.strip():
        return False
    # normalize separators
    if "\\" in name:
        name = name.replace("\\", "/")
    if name.startswith("/") or ":" in name.split("/")[0]:
        return False
    parts = name.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False
    return True


@app.route("/editor")
def editor_get():
    log_files = svc.get_log_files()
    current = request.args.get("file","")
    if not current and log_files: current = log_files[-1]
    if current and not _valid_log_filename(current):
        return "Invalid filename", 400
    content = ""
    if current:
        path = os.path.join(svc.RECORDS_DIR, current)
        if os.path.exists(path):
            with open(path,encoding="utf-8") as f: content = f.read()
    return render_template("editor.html",
        tab="editor", title="Log Editor", now=_now_str(),
        log_files=log_files, current_file=current, content=content, msg=None)

@app.route("/editor/content")
def editor_content():
    """Return file content for AJAX loading (used for goto line feature)."""
    file = request.args.get("file", "")
    if not _valid_log_filename(file):
        return "Invalid filename", 400
    path = os.path.join(svc.RECORDS_DIR, file)
    if not os.path.exists(path):
        return "File not found", 404
    with open(path, encoding="utf-8") as f:
        return f.read(), 200, {"Content-Type": "text/plain"}

@app.route("/editor/save", methods=["POST"])
def editor_save():
    data = request.get_json(silent=True) or {}
    file = data.get("file",""); content = data.get("content","")
    if not _valid_log_filename(file):
        return jsonify(ok=False, error="Invalid filename")
    path = os.path.join(svc.RECORDS_DIR, file)
    if not os.path.exists(path):
        return jsonify(ok=False, error=f"File not found: {file}")
    svc.write_file(path, content)
    _emit_data_changed("records")
    # invalidate caches — editor can modify any config file
    svc.invalidate_all()
    return jsonify(ok=True)


@app.route("/editor/validate", methods=["POST"])
def editor_validate():
    """Quick validation of raw log content using PTOS parser."""
    data = request.get_json(silent=True) or {}
    content = data.get("content", "")
    
    errors = []
    
    for i, line in enumerate(content.split("\n"), 1):
        line = line.strip()
        if not line:
            continue
        
        # Use PTOS parser
        result = svc.safe_parse_line(line)
        if result is None:
            errors.append({"line": i, "problems": ["Cannot parse line - check format"]})
            continue
        
        date, kv, note = result
        problems = []
        
        # Check if date parsed successfully (dt.date.min means invalid)
        if date.year == 1:
            problems.append("Invalid date (expected YYYY-MM-DD)")
        
        # Check for type field
        if "type" not in kv:
            problems.append("Missing type field (use type=)")
        
        # Check for any tokens that weren't parsed (text without =)
        main_part, _, _ = line.partition("|")
        parts = main_part.strip().split()
        if len(parts) > 1:
            unparsed = [p for p in parts[1:] if "=" not in p]
            if unparsed:
                problems.append(f"Invalid text: '{' '.join(unparsed)}' - must be key=value format")
        
        if problems:
            errors.append({"line": i, "problems": problems})
    
    return jsonify(ok=True, errors=errors, warnings=[])


# ------------------------------------------------------------
# Lint
# ------------------------------------------------------------

@app.route("/lint")
def lint_page():
    return render_template("lint.html",
        tab="lint", title="Lint", now=_now_str())

@app.route("/lint/run", methods=["POST"])
def lint_run():
    try:
        result = svc.lint_all()
        return jsonify(ok=True, data=result)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


# ------------------------------------------------------------
# Edit Record (full form)
# ------------------------------------------------------------

def _render_edit(filepath, lineno_int, old_line, return_to, rtype, field_values,
                 msg=None, msg_type=None, title="Edit Record", **extra):
    try:
        schema = svc.get_schema()
    except PTOSError:
        schema = {}
    field_defs = _build_field_defs(schema, rtype, field_values)
    ts = schema.get("type", {}).get(rtype, {})
    schema_tag_options = svc.resolve_tags(schema, ts, field_values)
    current_tags = field_values.get("tag", [])
    if isinstance(current_tags, str):
        current_tags = [t.strip() for t in current_tags.split(",") if t.strip()]
    tag_options = list(current_tags) + [t for t in schema_tag_options if t not in current_tags]
    history_tags = []
    try:
        history_tags = svc.get_history_suggestions(rtype, field_values).get("filtered_tags", [])
    except Exception:
        pass
    tag_context = svc.get_tag_context(rtype, field_values) if rtype else []
    return render_template("edit.html",
        tab="browse", title=title, now=_now_str(),
        filepath=filepath, lineno=lineno_int, old_line=old_line,
        return_to=return_to,
        rtype=rtype, field_defs=field_defs,
        global_field_defs=_build_global_field_defs(schema, field_values),
        tag_options=tag_options, history_tags=history_tags,
        tag_context=tag_context,
        field_values=field_values,
        today=dt.date.today().isoformat(),
        msg=msg, msg_type=msg_type,
        **extra)


def _convert_render_kwargs(schema, source_rtype, note, target, source_kv=None):
    allowed = schema.get("types", {}).get("allowed", [])
    try:
        suggestions = svc.suggest_convert_type(note or "")
    except Exception:
        suggestions = []
    pcts = {s["type"]: s["pct"] for s in suggestions}
    try:
        scrape = svc.scrape_convert_fields(note or "", target, schema)
    except Exception:
        scrape = {"fields": {}, "history_defaults": {}}
    already_converted = None
    if source_kv:
        already_converted = source_kv.get("converted")
    return {
        "convert_mode": True,
        "allowed_types": allowed,
        "convert_source_type": source_rtype,
        "convert_suggestions": suggestions,
        "convert_pcts": pcts,
        "convert_scrape": scrape,
        "convert_already_converted": already_converted,
    }


@app.route("/edit", methods=["GET"])
def edit_get():
    filepath = request.args.get("filepath", "")
    lineno   = request.args.get("lineno", "")
    line     = request.args.get("line", "")
    if not filepath or not line:
        return redirect(url_for("browse_get"))
    try:
        lineno_int = int(lineno) if lineno else None
    except ValueError:
        lineno_int = None
    parsed = svc.safe_parse_line(line)
    if not parsed:
        return redirect(url_for("browse_get"))
    d, kv, note = parsed
    rtype = kv.get("type", "")
    try:
        schema = svc.get_schema()
    except PTOSError:
        schema = {}
    return_to = request.args.get("return_to") or request.referrer or url_for("browse_get")
    if not return_to.startswith("/") or return_to.startswith("//"):
        app.logger.warning("edit_get: return_to '%s' is external, falling back to /browse", return_to)
        return_to = url_for("browse_get")
    app.logger.debug("edit_get: return_to=%s", return_to)

    # ── convert mode: retype the source into a different record type ──
    if request.args.get("convert") == "1":
        allowed = schema.get("types", {}).get("allowed", [])
        suggestions = svc.suggest_convert_type(note or "")
        target = request.args.get("target_type", "").strip()
        if not target or target not in allowed:
            target = (next((s["type"] for s in suggestions if s["type"] != rtype), None)
                      or next((t for t in allowed if t != rtype), None)
                      or rtype)
        if not target:
            return redirect(url_for("browse_get"))
        try:
            draft = svc.convert_draft(line, lineno_int, target)
        except PTOSError:
            return redirect(url_for("browse_get"))
        field_values = {"type": target}
        for k, v in draft["draft"].items():
            if k == "tag":
                field_values[k] = v if isinstance(v, list) else [v]
            else:
                field_values[k] = ", ".join(str(x) for x in v) if isinstance(v, list) else str(v)
        field_values["note"] = draft["note"]
        field_values["date"] = draft["date"]
        scrape = svc.scrape_convert_fields(note, target, schema)
        for f, v in scrape["fields"].items():
            if not field_values.get(f):
                field_values[f] = ", ".join(v) if isinstance(v, list) else str(v)
        for f, v in scrape["history_defaults"].items():
            if not field_values.get(f):
                field_values[f] = v
        for key in request.args:
            if key not in ("filepath", "lineno", "line", "return_to", "convert", "target_type"):
                val = request.args.get(key, "")
                if val:
                    if key == "tag":
                        field_values[key] = [t.strip() for t in val.split(",") if t.strip()]
                    else:
                        field_values[key] = val
        kwargs = _convert_render_kwargs(schema, rtype, note, target, source_kv=kv)
        return _render_edit(filepath, lineno_int, line, return_to, target,
                            field_values, title="Convert Record", **kwargs)

    field_values = {"type": rtype}
    for k, v in kv.items():
        if k == "tag":
            field_values[k] = v if isinstance(v, list) else [v]
        else:
            field_values[k] = ", ".join(v) if isinstance(v, list) else str(v)
    if note:
        field_values["note"] = note
    field_values["date"] = str(d)

    # Override with URL params if present (supports cascade parent field changes)
    for key in request.args:
        if key not in ("filepath", "lineno", "line", "return_to"):
            val = request.args.get(key, "")
            if val:
                field_values[key] = val
    return _render_edit(filepath, lineno_int, line, return_to, rtype, field_values)


@app.route("/edit", methods=["POST"])
def edit_post():
    filepath  = request.form.get("filepath", "")
    old_line  = request.form.get("old_line", "")
    lineno    = request.form.get("lineno", "")
    rtype     = request.form.get("type", "").strip()
    date_str  = request.form.get("date", dt.date.today().isoformat()).strip()
    note      = request.form.get("note", "").strip() or None
    custom_tags = [ptos.normalize_field_value(t)
                   for t in request.form.get("custom_tags", "").split(",") if t.strip()]
    try:
        lineno_int = int(lineno) if lineno else None
    except ValueError:
        lineno_int = None
    try:
        schema = svc.get_schema()
    except PTOSError:
        schema = {}

    if request.form.get("convert") == "1":
        return_to = request.form.get("return_to", "") or url_for("browse_get")
        if not return_to.startswith("/") or return_to.startswith("//"):
            app.logger.warning("edit_post: return_to '%s' is external, falling back to /browse", return_to)
            return_to = url_for("browse_get")
        after_save = _after_save_target(return_to)
        if not rtype:
            source_type = ""
            try:
                _d, kv2, _ = svc.safe_parse_line(old_line)
                source_type = (kv2 or {}).get("type", "")
            except Exception:
                pass
            allowed = schema.get("types", {}).get("allowed", [])
            fallback = next((t for t in allowed if t != source_type), None)
            if fallback:
                return redirect(url_for("edit_get", filepath=filepath, lineno=lineno,
                                        line=old_line, return_to=return_to,
                                        convert="1", target_type=fallback))
            return redirect(after_save)
        keep = request.form.get("remove_original") != "1"
        ov = {}
        ts = schema.get("type", {}).get(rtype, {})
        for fname in list(ts.get("required", [])) + list(ts.get("fields", {})) + list(ts.get("conditions", {})):
            if fname == "tag":
                continue
            val = request.form.get(fname, "").strip()
            if val:
                ov[fname] = _norm_form_value(schema, rtype, fname, val)
        for fname in svc.get_global_fields(schema):
            val = request.form.get(fname, "").strip()
            if val:
                ov[fname] = _norm_form_value(schema, rtype, fname, val)
        tags = [ptos.normalize_field_value(t)
                for t in request.form.getlist("tag")] + [ptos.normalize_field_value(t)
               for t in request.form.get("custom_tags", "").split(",") if t.strip()]
        if tags:
            ov["tag"] = tags
        date_val = request.form.get("date", "").strip()
        if date_val:
            ov["date"] = date_val
        note_val = request.form.get("note", "").strip()
        if "note" in request.form:
            ov["note"] = note_val or None

        if request.form.get("create_and_convert") == "1":
            try:
                note_text = ov.get("note") or note_val or ""
                name = request.form.get("new_type_name", "").strip()
                fields_json = request.form.get("new_type_fields", "[]")
                if not name:
                    raise PTOSError("Type name is required")
                try:
                    import json as _json
                    fields = _json.loads(fields_json)
                except Exception:
                    raise PTOSError("Invalid field data")
                if not isinstance(fields, list):
                    raise PTOSError("Invalid field data")
                new_sug = {"name": name, "fields": fields}
                source_rtype_val = ""
                try:
                    _d, kv2, _ = svc.safe_parse_line(old_line)
                    source_rtype_val = (kv2 or {}).get("type", "")
                except Exception:
                    pass
                result = svc.create_and_convert(
                    note_text, filepath, old_line, lineno_int,
                    new_sug["name"], new_sug, keep=keep, strip_note=True,
                    kv_overrides=ov)
                app.logger.debug("edit_post create_and_convert ok: %s",
                                 result.get("new_line"))
                return redirect(after_save)
            except PTOSError as e:
                if "Convert blocked" in str(e):
                    return redirect(url_for("edit_get",
                        filepath=filepath, lineno=lineno, line=old_line,
                        return_to=return_to, convert="1", target_type=name))
                return_to_err = request.form.get("return_to", "") or url_for("browse_get")
                kwargs_err = _convert_render_kwargs(
                    schema, source_rtype_val,
                    ov.get("note") or note_val, "")
                return _render_edit(
                    filepath, lineno_int, old_line, return_to_err,
                    rtype, {"type": rtype, "note": note_val, "date": dt.date.today().isoformat()},
                    title="Convert Record", msg=str(e), msg_type="error", **kwargs_err)

        try:
            res = svc.convert_record(filepath, old_line, lineno_int, rtype,
                                     kv_overrides=ov, keep=keep)
            app.logger.debug("edit_post convert ok: %s", res.get("new_line"))
            return redirect(after_save)
        except PTOSError as e:
            source_rtype = ""
            try:
                d2, kv2, note2 = svc.safe_parse_line(old_line) or (None, {}, "")
                source_rtype   = (kv2 or {}).get("type", "")
            except Exception:
                d2 = kv2 = None
            field_values = {"type": rtype}
            try:
                draft = svc.convert_draft(old_line, lineno_int, rtype, kv_overrides=ov)
                for k, v in draft["draft"].items():
                    if k == "tag":
                        field_values[k] = v if isinstance(v, list) else [v]
                    else:
                        field_values[k] = ", ".join(str(x) for x in v) if isinstance(v, list) else str(v)
                field_values["note"] = draft["note"]
                field_values["date"] = draft["date"]
            except Exception:
                for k, v in ov.items():
                    if k in ("date", "note"):
                        continue
                    field_values[k] = ", ".join(v) if isinstance(v, list) else str(v)
                field_values["date"] = request.form.get("date", "")
                field_values["note"] = request.form.get("note", "")
            field_values["tag"] = tags
            kwargs = _convert_render_kwargs(schema, source_rtype,
                                            note2 or "", rtype)
            return _render_edit(filepath, lineno_int, old_line, return_to, rtype,
                                field_values, msg=str(e), msg_type="error",
                                title="Convert Record", **kwargs)

    ts    = schema.get("type", {}).get(rtype, {})
    all_f = list(ts.get("required", []))
    for f in ts.get("fields", {}):
        if f not in all_f: all_f.append(f)
    for f in ts.get("conditions", {}):
        if f not in all_f: all_f.append(f)
    new_record = {"type": rtype}
    for fname in all_f:
        if fname == "tag": continue
        val = request.form.get(fname, "").strip()
        if val: new_record[fname] = _norm_form_value(schema, rtype, fname, val)
    # collect global optional fields from form
    for fname in svc.get_global_fields(schema):
        val = request.form.get(fname, "").strip()
        if val: new_record[fname] = _norm_form_value(schema, rtype, fname, val)
    id_val = ptos.normalize_field_value(request.form.get("id", ""))
    links_val = request.form.get("links", "").strip()
    if id_val: new_record["id"] = id_val
    if links_val:
        new_record["links"] = ",".join(ptos.normalize_field_value(t)
                                       for t in links_val.split(",") if t.strip())
    tags = [ptos.normalize_field_value(t)
            for t in request.form.getlist("tag")] + custom_tags
    if tags: new_record["tag"] = tags
    
    parsed = svc.safe_parse_line(old_line)
    if not parsed:
        return redirect(_after_save_target(request.form.get("return_to", "")))
    old_d, old_kv, old_note = parsed
    set_args = []
    if date_str != str(old_d):
        set_args.append(f"date={date_str}")
    all_keys = set(list(old_kv.keys()) + list(new_record.keys())) - {"type"}
    for k in all_keys:
        old_v = old_kv.get(k)
        new_v = new_record.get(k)
        if old_v is None and new_v is None:
            continue
        is_list_field = k == "tag" or isinstance(old_v, list) or isinstance(new_v, list)
        if is_list_field:
            old_list = old_v if isinstance(old_v, list) else ([old_v] if old_v else [])
            new_list = new_v if isinstance(new_v, list) else ([new_v] if new_v else [])
            if set(old_list) != set(new_list):
                for item in set(new_list) - set(old_list):
                    set_args.append(f"{k}+={item}")
                for item in set(old_list) - set(new_list):
                    set_args.append(f"{k}-={item}")
        else:
            old_s = str(old_v or "")
            new_s = str(new_v or "")
            if old_s != new_s:
                set_args.append(f"{k}={new_v}" if new_v else f"{k}=")
    new_note  = note if note != (old_note or "") else None
    return_to = request.form.get("return_to", "") or url_for("browse_get")
    if not return_to.startswith("/") or return_to.startswith("//"):
        app.logger.warning("edit_post: return_to '%s' is external, falling back to /browse", return_to)
        return_to = url_for("browse_get")
    after_save = _after_save_target(return_to)
    if not set_args and new_note is None:
        return redirect(after_save)
    full_path = os.path.join(svc.RECORDS_DIR, filepath)
    if not ptos._path_within(full_path, svc.RECORDS_DIR):
        return redirect(after_save)
    try:
        res = svc.edit_record(full_path, old_line,
                        set_args=set_args, new_note=new_note, lineno=lineno_int)
        return redirect(after_save)
    except PTOSError as e:
        try:
            schema = svc.get_schema()
        except Exception:
            schema = {}
        field_values = dict(new_record)
        field_values["date"] = date_str
        if note: field_values["note"] = note
        field_defs  = _build_field_defs(schema, rtype, field_values)
        ts = schema.get("type", {}).get(rtype, {})
        tag_options = svc.resolve_tags(schema, ts, field_values)
        history_filtered_tags = []
        try:
            history_with_context = svc.get_history_suggestions(rtype, field_values)
            history_filtered_tags = history_with_context.get("filtered_tags", [])
        except Exception:
            pass
        tag_context = svc.get_tag_context(rtype, field_values) if rtype else []
        return render_template("edit.html",
            tab="browse", title="Edit Record", now=_now_str(),
            filepath=filepath, lineno=lineno_int, old_line=old_line,
            return_to=return_to,
            rtype=rtype, field_defs=field_defs,
            global_field_defs=_build_global_field_defs(schema, field_values),
            tag_options=tag_options, history_tags=history_filtered_tags,
            tag_context=tag_context,
            field_values=field_values,
            today=dt.date.today().isoformat(),
            msg=str(e), msg_type="error")


# ------------------------------------------------------------
# Edit / Delete API
# ------------------------------------------------------------

@app.route("/api/records/find", methods=["POST"])
def api_records_find():
    data   = request.get_json(silent=True) or {}
    expr   = data.get("expr", "").strip()
    where  = data.get("where", [])
    time   = data.get("time", "all")
    search = data.get("search", "") or None
    if isinstance(where, str):
        where = [where] if where.strip() else []
    if expr and where:
        combined = ptos.filters_to_expr(where)
        filters  = [f"({combined}) AND ({expr})"] if combined else [expr]
    elif expr:
        filters = [expr]
    elif where:
        filters = where
    else:
        return jsonify(ok=False, error="No filters provided")
    try:
        matches = svc.find_records(filters, time=time, search=search)
        return jsonify(ok=True, matches=matches)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/records/edit", methods=["POST"])
def api_records_edit():
    data     = request.get_json(silent=True) or {}
    filepath = data.get("filepath", "")
    old_line = data.get("old_line", "")
    set_args = data.get("set", [])
    new_note = data.get("note", None)
    lineno   = data.get("lineno", None)
    if lineno is not None:
        try: lineno = int(lineno)
        except Exception: lineno = None
    if not filepath or not old_line:
        return jsonify(ok=False, error="filepath and old_line required")
    if not ptos._path_within(os.path.join(svc.RECORDS_DIR, filepath), svc.RECORDS_DIR):
        return jsonify(ok=False, error="Invalid filepath")
    try:
        result = svc.edit_record(os.path.join(svc.RECORDS_DIR, filepath), old_line,
                                  set_args=set_args, new_note=new_note, lineno=lineno)
        return jsonify(ok=True, **result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/records/delete", methods=["POST"])
def api_records_delete():
    data     = request.get_json(silent=True) or {}
    filepath = data.get("filepath", "")
    old_line = data.get("old_line", "")
    lineno   = data.get("lineno", None)
    if lineno is not None:
        try: lineno = int(lineno)
        except Exception: lineno = None
    if not filepath or not old_line:
        return jsonify(ok=False, error="filepath and old_line required")
    if not ptos._path_within(os.path.join(svc.RECORDS_DIR, filepath), svc.RECORDS_DIR):
        return jsonify(ok=False, error="Invalid filepath")
    try:
        result = svc.delete_record(os.path.join(svc.RECORDS_DIR, filepath), old_line, lineno=lineno)
        return jsonify(ok=True, **result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


# ------------------------------------------------------------
# API
# ------------------------------------------------------------


@app.route("/api/records/bulk_delete", methods=["POST"])
def api_records_bulk_delete():
    data    = request.get_json(silent=True) or {}
    records = data.get("records", [])
    if not records:
        return jsonify(ok=False, error="No records provided")
    # Validate all filepaths before touching anything
    for r in records:
        fp = r.get("filepath", "")
        if not fp or not ptos._path_within(fp, svc.RECORDS_DIR):
            return jsonify(ok=False, error=f"Invalid filepath: {fp}")
    try:
        result = svc.bulk_delete(records)
        return jsonify(ok=True, **result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/records/bulk_set", methods=["POST"])
def api_records_bulk_set():
    data     = request.get_json(silent=True) or {}
    records  = data.get("records", [])
    set_args = data.get("set_args", [])
    if not records:
        return jsonify(ok=False, error="No records provided")
    if not set_args:
        return jsonify(ok=False, error="No set_args provided")
    # Validate all filepaths
    for r in records:
        fp = r.get("filepath", "")
        if not fp or not ptos._path_within(fp, svc.RECORDS_DIR):
            return jsonify(ok=False, error=f"Invalid filepath: {fp}")
    try:
        result = svc.bulk_set(records, set_args)
        return jsonify(ok=True, **result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))

@app.route("/api/type_fields/<rtype>")
def api_type_fields(rtype):
    try:
        schema     = svc.get_schema()
        bad        = svc.non_dimension_fields()
        
        # Parse context from query param (e.g., ?context=domain:self,category:transport)
        context = {}
        ctx_str = request.args.get("context", "")
        if ctx_str:
            for pair in ctx_str.split(","):
                if ":" in pair:
                    k, v = pair.split(":", 1)
                    context[k.strip()] = v.strip()
        
        defs       = _build_field_defs(schema, rtype, context if context else None)
        
        # Get history suggestions with context filtering (like add/edit)
        history    = svc.get_history_suggestions(rtype, context if context else None)
        
        # Add tag field with cascade options if type has tag triggers
        type_schema = schema.get("type", {}).get(rtype, {})
        tag_triggers = type_schema.get("tags", {})
        if tag_triggers:
            # Find the first/primary tag trigger (usually 'category')
            tag_parent = list(tag_triggers.keys())[0] if tag_triggers else None
            # Schema-based tag options (context-dependent, only from tag triggers)
            schema_opts = []
            if tag_parent and tag_parent in context:
                schema_opts = tag_triggers.get(tag_parent, {}).get("options", {}).get(context[tag_parent], [])
            defs.append({
                "name": "tag",
                "required": False,
                "options": schema_opts,
                "is_int": False,
                "unit": "",
                "parent": tag_parent or "",
                "has_parent": bool(tag_parent),
                "is_parent": False,
                "is_tag_trigger": False,
                "is_condition_trigger": False,
                "show_when": {},
            })
        
        dimensions = [f["name"] for f in defs if f["name"] not in bad and not f.get("is_int")]

        # append global_fields so Browse chips and Query Builder can filter on them
        for fname, fdef in schema.get("global_fields", {}).items():
            if not isinstance(fdef, dict):
                continue
            defs.append({
                "name":                 fname,
                "required":             False,
                "options":              fdef.get("options", []),
                "is_int":               fdef.get("type") == "int",
                "is_datetime":          fdef.get("type") == "datetime",
                "unit":                 fdef.get("unit", ""),
                "parent":               "",
                "has_parent":           False,
                "is_parent":            False,
                "is_tag_trigger":       False,
                "is_condition_trigger": False,
                "show_when":            {},
            })
            if fname not in bad and fdef.get("type") != "int":
                dimensions.append(fname)
        
        # Always include date for sorting (applies to all record types)
        if "date" not in dimensions:
            dimensions.insert(0, "date")
        for vf in ("day", "month", "year"):
            if vf not in dimensions:
                dimensions.append(vf)
        
        return jsonify(fields=defs, dimensions=dimensions,
                       history_tags=history.get("filtered_tags", history.get("tags", [])),
                       history_fields=history["field_values"],
                       history_defaults=history["field_defaults"])
    except Exception as e:
        return jsonify(fields=[], dimensions=[], history_tags=[],
                       history_fields={}, history_defaults={}, error=str(e))


@app.route("/api/field_suggest/<rtype>/<field>/<path:value>")
def api_field_suggest(rtype, field, value):
    try:
        suggestions = svc.get_conditional_suggestions(rtype, field, value)
        return jsonify(ok=True, suggestions=suggestions)
    except Exception as e:
        return jsonify(ok=False, suggestions={}, error=str(e))


@app.route("/api/field-options/<rtype>/<parent_field>/<path:parent_value>")
def api_field_options(rtype, parent_field, parent_value):
    """Return child field options for all fields dependent on parent_field."""
    try:
        schema = ptos.get_schema()
        type_schema = schema.get("type", {}).get(rtype, {})
        result = {}
        for fname, fdef in type_schema.get("fields", {}).items():
            if not isinstance(fdef, dict):
                continue
            opts = fdef.get("options")
            if isinstance(opts, dict) and fdef.get("parent") == parent_field:
                result[fname] = opts.get(parent_value, [])
        # Also check global_fields
        for fname, fdef in schema.get("global_fields", {}).items():
            if not isinstance(fdef, dict):
                continue
            opts = fdef.get("options")
            if isinstance(opts, dict) and fdef.get("parent") == parent_field:
                result[fname] = opts.get(parent_value, [])
        return jsonify(ok=True, options=result)
    except Exception as e:
        return jsonify(ok=False, options={}, error=str(e))


@app.route("/api/thresholds/match", methods=["POST"])
def api_thresholds_match():
    data = request.get_json(silent=True) or {}
    try:
        matches = svc.get_matching_thresholds(data)
        return jsonify(ok=True, matches=matches)
    except Exception as e:
        return jsonify(ok=False, matches=[], error=str(e))


@app.route("/api/thresholds/status")
def api_thresholds_status():
    time = request.args.get("time")
    try:
        results = svc.get_all_threshold_status(time=time)
        return jsonify(ok=True, thresholds=results)
    except Exception as e:
        return jsonify(ok=False, thresholds=[], error=str(e))


@app.route("/api/preset_add", methods=["POST"])
def api_preset_add():
    data     = request.get_json(silent=True) or {}
    name     = data.get("name", "").strip()
    date_str = data.get("date", dt.date.today().isoformat()).strip()
    note     = data.get("note", "").strip() or None
    if not name:
        return jsonify(ok=False, error="Preset name required")
    records, notes, err = _resolve_preset_records(name)
    if err:
        return jsonify(ok=False, error=err)
    added = []
    try:
        for record, rec_note in zip(records, notes):
            line = svc.build_record_line(date_str, record, rec_note or note or None)
            svc.append_record(line)
            added.append(line)
    except Exception as e:
        return jsonify(ok=False, error=str(e))
    return jsonify(ok=True, added=added, count=len(added))


@app.route("/api/save_preset", methods=["POST"])
def api_save_preset():
    data   = request.get_json(silent=True) or {}
    name   = data.get("name","").strip().replace(" ","_").lower()
    record = data.get("record", {})
    note   = data.get("note","").strip() or None
    if not name:
        return jsonify(ok=False, error="Preset name cannot be empty")
    if not ptos.is_valid_name(name):
        return jsonify(ok=False, error=ptos.invalid_name_error("preset", name))
    if not record.get("type"):
        return jsonify(ok=False, error="No record type in form — fill at least the type field")
    try:
        svc.save_as_preset(name, record, note=note, instant=bool(data.get("instant")))
        svc.invalidate("presets")
        return jsonify(ok=True, name=name)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/preset_use", methods=["POST"])
def api_preset_use():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if name:
        svc.increment_preset_use(name)
    return jsonify(ok=True)


@app.route("/api/preset_delete", methods=["POST"])
def api_preset_delete():
    data = request.get_json(silent=True) or {}
    name = data.get("name", "").strip()
    if not name:
        return jsonify(ok=False, error="Preset name required")
    try:
        svc.delete_preset(name)
        svc.invalidate("presets")
        return jsonify(ok=True)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route("/api/preset_instant", methods=["POST"])
def api_preset_instant():
    data    = request.get_json(silent=True) or {}
    name    = data.get("name", "").strip()
    instant = bool(data.get("instant"))
    if not name:
        return jsonify(ok=False, error="Preset name required")
    try:
        svc.set_preset_instant(name, instant)
        svc.invalidate("presets")
        return jsonify(ok=True, instant=instant)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


# ── SSE (Server-Sent Events) ──────────────────────────────────────────────────
_sse_clients = []
_sse_lock = threading.Lock()
_pending_notifications = []
_SSE_HEARTBEAT_SECONDS = 15
_SSE_MAX_CLIENTS = 32

def _sse_broadcast(event_type, data=""):
    payload = json.dumps({"type": event_type, "data": data})
    with _sse_lock:
        for q in _sse_clients:
            try:
                q.put_nowait(payload)
            except Exception:
                pass


def _emit_data_changed(scope):
    """Tell connected clients a data scope changed (spec 3.4).

    Installed as ptos_service's data-changed hook at import time, so every
    service write path broadcasts; the external-change sweep calls it directly
    for synced edits. widget_host.js refreshes only the widgets
    whose scope matches (config refreshes everything).
    """
    _sse_broadcast("data-changed", {"scope": scope})
    if scope in ("todo", "notes"):
        # Own todo/notes write: the emission sweep must re-baseline instead of
        # announcing the same change a second time on its next pass.
        _DATA_WATCH["dirty"] = True


# Emission-only watch state for todo/ + notes/. The engine's own
# check_external_changes() watches records/ + config/ (and re-baselines around
# PTOS's own writes, so no double announce there) but deliberately skips
# todo/journal/notes for cache purposes — yet a synced todo or
# note must still refresh widgets. journal/ stays unwatched: no journal widget
# exists until a later phase, and scope_for_data_path maps it to None.
_DATA_WATCH = {"sig": None, "dirty": False}


def _todo_notes_signature():
    """{relpath: (mtime_ns, size)} for todo/ and notes/ (no journal/)."""
    sig = {}
    for sub in ("todo", "notes"):
        root = os.path.join(ptos.BASE_DIR, sub)
        if not os.path.isdir(root):
            continue
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if not d.startswith(".")]
            for fn in fns:
                if fn.endswith((".bak", ".tmp", ".lock")):
                    continue
                fp = os.path.join(dp, fn)
                try:
                    st = os.stat(fp)
                except OSError:
                    continue
                rel = os.path.relpath(fp, ptos.BASE_DIR).replace(os.sep, "/")
                sig[rel] = (st.st_mtime_ns, st.st_size)
    return sig


def _sweep_data_changed():
    """Detect foreign data changes and broadcast one event per scope.

    Returns the scopes emitted (the test seam). Engine-detected records/config
    changes come from ptos.check_external_changes(); todo/notes changes come
    from a local stat signature because the engine does not watch those
    folders. The first pass only records a baseline, mirroring the engine rule
    that changes predating PTOS's start cannot be detected. After an own write
    (hook fired) the todo/notes signature re-baselines silently instead of
    double-announcing.
    """
    emitted = []

    def _emit(scope):
        if scope and scope not in emitted:
            emitted.append(scope)
            _emit_data_changed(scope)

    try:
        result = ptos.check_external_changes()
    except Exception:
        log.exception("External change check failed")
        result = {}
    for rel in (result.get("files") or []):
        _emit(svc.scope_for_data_path(rel))

    if _DATA_WATCH["dirty"]:
        _DATA_WATCH["sig"] = _todo_notes_signature()
        _DATA_WATCH["dirty"] = False
    else:
        sig = _todo_notes_signature()
        old, _DATA_WATCH["sig"] = _DATA_WATCH["sig"], sig
        if old is not None and old != sig:
            for rel in set(old) | set(sig):
                if old.get(rel) != sig.get(rel):
                    _emit(svc.scope_for_data_path(rel))
    return emitted


svc.set_data_changed_hook(_emit_data_changed)

@app.route("/api/events")
def api_events():
    def stream():
        q = queue.Queue()
        with _sse_lock:
            _sse_clients.append(q)
            while len(_sse_clients) > _SSE_MAX_CLIENTS:
                evicted = _sse_clients.pop(0)
                try:
                    evicted.put_nowait(None)
                except Exception:
                    pass
        try:
            yield "retry: 3000\n\n"
            yield "data: connected\n\n"
            with _sse_lock:
                pending = list(_pending_notifications)
                _pending_notifications.clear()
            for tasks in pending:
                payload = json.dumps({"type": "todo-due", "data": tasks})
                q.put_nowait(payload)
            while True:
                try:
                    msg = q.get(timeout=_SSE_HEARTBEAT_SECONDS)
                except queue.Empty:
                    yield ": ping\n\n"
                    continue
                if msg is None:
                    break
                yield f"data: {msg}\n\n"
        except GeneratorExit:
            pass
        finally:
            with _sse_lock:
                if q in _sse_clients:
                    _sse_clients.remove(q)
    resp = Response(stream(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Accel-Buffering"] = "no"
    return resp

# ── Todo notification background thread ─────────────────────────────────────

def _detect_notify_platform():
    if "termux" in os.environ.get("PREFIX", "") or os.path.exists("/data/data/com.termux"):
        return "termux"
    if platform.system() == "Linux":
        return "linux"
    if platform.system() == "Darwin":
        return "macos"
    if platform.system() == "Windows":
        return "windows"
    return None

_notify_platform = _detect_notify_platform()

def _system_notify(title, body):
    try:
        if _notify_platform == "termux":
            subprocess.run(["termux-notification", "--title", title, "--content", body],
                          timeout=5, capture_output=True)
        elif _notify_platform == "linux":
            subprocess.run(["notify-send", title, body],
                          timeout=5, capture_output=True)
        elif _notify_platform == "macos":
            script = f'display notification "{body}" with title "{title}"'
            subprocess.run(["osascript", "-e", script],
                          timeout=5, capture_output=True)
        elif _notify_platform == "windows":
            import html as _html
            safe_title = _html.escape(title)
            safe_body = _html.escape(body)
            ps = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
                "ContentType = WindowsRuntime] | Out-Null;"
                "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, "
                "ContentType = WindowsRuntime] | Out-Null;"
                "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
                "$x.LoadXml('<toast><visual><binding template=\"ToastText02\">"
                "<text id=\"1\">" + safe_title + "</text>"
                "<text id=\"2\">" + safe_body + "</text>"
                "</binding></visual></toast>');"
                "$n = [Windows.UI.Notifications.ToastNotificationManager]"
                "::CreateToastNotifier('PTOS');"
                "$n.Show([Windows.UI.Notifications.ToastNotification]::new($x))"
            )
            result = subprocess.run(["powershell", "-Command", ps],
                                    timeout=5, capture_output=True)
            if result.returncode != 0:
                ps_legacy = (
                    '[void][System.Reflection.Assembly]::LoadWithPartialName("System.Windows.Forms");'
                    '$n=New-Object System.Windows.Forms.NotifyIcon;'
                    '$n.Icon=[System.Drawing.SystemIcons]::Information;'
                    '$n.Visible=$true;'
                    f'$n.ShowBalloonTip(5000,"{safe_title}","{safe_body}",'
                    '[System.Windows.Forms.ToolTipIcon]::Info)'
                )
                subprocess.run(["powershell", "-Command", ps_legacy],
                              timeout=5, capture_output=True)
    except Exception:
        log.exception("_system_notify failed")

def _exclude_routine(t, notify_routines):
    return "+routine" in t.projects and not notify_routines


def _housekeeping_check(notified, notify_routines=False):
    """One due-today check. Returns (current_keys, tasks, body) or (None, None, None)."""
    import datetime as _dt
    import ptos_todo as _todo_mod
    try:
        todos, _ = _todo_mod.load_todos(ptos.TODO_PATH)
        due = _todo_mod.get_due_todos(todos, lookahead_days=1)
        today = _dt.date.today()
        due = [t for t in due if t.due == today and not _exclude_routine(t, notify_routines)]
        current = {(t.line_no, str(t.due), t.due_time) for t in due}
        new = [t for t in due if (t.line_no, str(t.due), t.due_time) not in notified]
        if not new:
            return current, None, None
        now = _dt.datetime.now()
        tasks = []
        for t in new:
            arrived = False
            if t.due_time and t.due:
                due_dt = _dt.datetime.combine(t.due, _dt.time.fromisoformat(t.due_time))
                arrived = due_dt <= now
            tasks.append({"line_no": t.line_no, "description": t.description,
                          "priority": t.priority, "due": str(t.due),
                          "due_time": t.due_time, "arrived": arrived})
        arrived_tasks = [t for t in tasks if t["arrived"]]
        if len(new) == 1:
            t = new[0]
            p = f"({t.priority}) " if t.priority else ""
            body = f"{p}{t.description} (due {t.due})"
        elif arrived_tasks:
            t = arrived_tasks[0]
            p = f"({t['priority']}) " if t["priority"] else ""
            extra = len(new) - 1
            body = f"{p}{t['description']} (due now)"
            if extra:
                body += f" — plus {extra} more due today"
        else:
            body = f"{len(new)} tasks due today/tomorrow"
        return current, tasks, body
    except Exception:
        log.exception("housekeeping error")
        return None, None, None


def _notify_due_tasks(tasks, body):
    with _sse_lock:
        _pending_notifications.clear()
        _pending_notifications.append(tasks)
    _sse_broadcast("todo-due", tasks)
    _system_notify("Todo due", body)


def _housekeeping_loop(interval_minutes=5, notify_routines=False):
    """Background thread: check due todos, broadcast via SSE."""
    notified = set()
    while True:
        # ── todo notifications ──
        current, tasks, body = _housekeeping_check(notified, notify_routines)
        if tasks:
            _notify_due_tasks(tasks, body)
        if current is not None:
            notified = current
        time.sleep(interval_minutes * 60)


def _reminder_key(t):
    return (t.line_no, str(t.due), t.due_time)


def _due_soon(todos, now, remind_before):
    import datetime as _dt
    due_soon = []
    for t in todos:
        if t.done or not t.due or not t.due_time:
            continue
        due_dt = _dt.datetime.combine(t.due, _dt.time.fromisoformat(t.due_time))
        mins_until = (due_dt - now).total_seconds() / 60
        if 0 <= mins_until <= remind_before:
            due_soon.append((t, mins_until))
    return due_soon


def _due_soon_filtered(todos, now, remind_before, notify_routines=False):
    return [(t, m) for t, m in _due_soon(todos, now, remind_before)
            if not _exclude_routine(t, notify_routines)]


def _reminder_loop(check_interval_minutes=2):
    """Background thread: fire a 'due soon' notice when due_time is close.
    Independent of _housekeeping_loop's due-today interval."""
    import datetime as _dt
    import ptos_todo as _todo_mod
    time_notified = set()
    while True:
        try:
            todo_cfg = svc.get_config().get("todo", {})
            remind_before = todo_cfg.get("remind_before_minutes", 0)
            notify_routines = todo_cfg.get("notify_routines", False)
            if remind_before > 0:
                todos, _ = _todo_mod.load_todos(ptos.TODO_PATH)
                now = _dt.datetime.now()
                for t, mins_until in _due_soon_filtered(todos, now, remind_before, notify_routines):
                    key = _reminder_key(t)
                    if key in time_notified:
                        continue
                    p = f"({t.priority}) " if t.priority else ""
                    print(f"[reminder] {p}{t.description} due in {mins_until:.0f} min ({t.due} {t.due_time})")
                    _system_notify("Todo due soon", f"{p}{t.description} (due {t.due_time})")
                    task = {"line_no": t.line_no, "description": t.description, "priority": t.priority,
                            "due": str(t.due), "due_time": t.due_time, "mins_until": round(mins_until)}
                    _sse_broadcast("todo-reminder", [task])
                    time_notified.add(key)
        except Exception:
            log.exception("reminder loop error")
        time.sleep(max(1, svc.get_config().get("todo", {}).get("reminder_check_interval", 2)) * 60)


# ── Shutdown ──────────────────────────────────────────────────────────────────

@app.route("/shutdown", methods=["GET", "POST"])
def shutdown_server():
    _sse_broadcast("shutdown")
    try:
        _exit_backup()
    except Exception:
        pass
    def _exit():
        time.sleep(3)  # Give SSE time to deliver to all tabs
        os._exit(0)
    threading.Thread(target=_exit, daemon=True).start()
    response = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>PTOS Stopped</title>
        <style>
            body { font-family: system-ui, sans-serif; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; background: #1a1a1a; color: #888; }
            h1 { color: #4a4a4a; margin-bottom: 10px; }
        </style>
    </head>
    <body>
        <div style="text-align:center">
            <h1>Server stopped</h1>
            <p>You can close this tab.</p>
        </div>
    </body>
    </html>
    """
    from flask import make_response
    r = make_response(response)
    return r


@app.route("/api/link-candidates")
def api_link_candidates():
    q = request.args.get("q", "")
    return jsonify(svc.get_link_candidates(q))


@app.route("/api/backlinks")
def api_backlinks():
    subject = request.args.get("q", "")
    if not subject:
        return jsonify({"notes": [], "journal": [], "todo": [], "records": []})
    return jsonify(svc.get_backlinks(subject))


@app.route("/api/link-ids")
def api_link_ids():
    try:
        return jsonify(svc.get_link_ids())
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("link-ids failed")
        return jsonify(ok=False, error=str(e))


@app.route("/api/retro-id", methods=["POST"])
def api_retro_id():
    data = request.get_json(silent=True) or {}
    kind = data.get("kind", "record")
    try:
        if kind == "todo":
            return jsonify(svc.retro_id_todo(int(data.get("line_no", 0))))
        if kind == "note":
            path = data.get("path", "")
            if not path:
                raise PTOSError("Missing path")
            nid = svc.svc_ensure_note_id(path)
            return jsonify(ok=True, id=nid, target=f"note:{nid}")
        filepath = data.get("filepath", "")
        lineno = int(data.get("lineno", 0))
        if not filepath or lineno < 1:
            raise PTOSError("Missing filepath/lineno")
        return jsonify(svc.retro_id_record(filepath, lineno))
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("retro-id failed")
        return jsonify(ok=False, error=str(e))


@app.route("/api/link", methods=["POST"])
def api_link():
    data = request.get_json(silent=True) or {}
    source = (data.get("source") or "").strip()
    target = (data.get("target") or "").strip()
    try:
        if not source or not target:
            raise PTOSError("source and target are required (type:id)")
        return jsonify(svc.link_entries(source, target))
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("link failed")
        return jsonify(ok=False, error=str(e))


@app.route("/api/capture", methods=["POST"])
def api_capture():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    try:
        if not text:
            raise PTOSError("text is required")
        result = svc.capture(
            text,
            date=(data.get("date") or None),
            tag=(data.get("tag") or None),
            links=(data.get("links") or None),
            area=(data.get("area") or None),
        )
        return jsonify(result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("capture failed")
        return jsonify(ok=False, error=str(e))


@app.route("/api/paste", methods=["POST"])
def api_paste():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    if not text:
        ct = request.content_type or ""
        if "text/plain" in ct:
            text = (request.get_data(as_text=True) or "").strip()
    try:
        if not text:
            raise PTOSError("text is required")
        result = svc.paste_to_record(
            text,
            date_override=(data.get("date") or None),
            dry_run=bool(data.get("dry_run")),
        )
        return jsonify(result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("paste failed")
        return jsonify(ok=False, error=str(e))


@app.route("/api/suggest-type", methods=["POST"])
def api_suggest_type():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    try:
        schema = svc.get_schema()
    except PTOSError:
        schema = {}
    try:
        sug = svc.suggest_new_type(text, schema) if text else None
        if sug:
            return jsonify(ok=True, suggestion=sug)
        return jsonify(ok=False, error="No suggestion")
    except Exception as e:
        log.exception("suggest-type failed")
        return jsonify(ok=False, error=str(e))


@app.route("/api/pomo-log", methods=["POST"])
def api_pomo_log():
    data = request.get_json(silent=True) or {}
    task = (data.get("task") or "").strip()
    minutes = data.get("minutes")
    try:
        if not task:
            raise PTOSError("task is required")
        if minutes is None:
            raise PTOSError("minutes is required")
        result = svc.pomodoro_log(task, minutes, date=(data.get("date") or None))
        return jsonify(result)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        log.exception("pomo-log failed")
        return jsonify(ok=False, error=str(e))


@app.route("/api/save_query", methods=["POST"])
def api_save_query():
    data    = request.get_json(silent=True) or {}
    name    = data.get("name","").strip().replace(" ","_").lower()
    expr    = data.get("expr","").strip()
    where   = data.get("where", [])
    time    = data.get("time", "tm")
    group   = data.get("group", "") or None
    sort    = data.get("sort", "") or None
    search  = data.get("search", "") or None
    if isinstance(where, str):
        where = [where] if where.strip() else []
    if expr and where:
        combined   = ptos.filters_to_expr(where)
        where_expr = f"({combined}) AND ({expr})" if combined else expr
    elif expr:
        where_expr = expr
    elif where:
        where_expr = ptos.filters_to_expr(where)
    else:
        where_expr = ""
    try:
        result = svc.save_query(name, where_expr, time=time, group=group, search=search, sort=sort)
        return jsonify(ok=True, name=result["name"])
    except PTOSError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:
        return jsonify(ok=False, error=str(e))


# ------------------------------------------------------------
# Run
# ------------------------------------------------------------

def _exit_backup():
    """Run backup on exit if configured."""
    try:
        backup_config = svc.get_backup_config()
        if backup_config.get("auto_backup_on_shutdown", True):
            created, backup_path = svc.backup_if_needed()
            if created:
                print(f"Exit backup created: {os.path.basename(backup_path)}")
            else:
                print("Exit backup skipped: no changes detected")
    except Exception as e:
        print(f"Exit backup failed: {e}")

atexit.register(_exit_backup)

def _warn_if_exposed(host, auth_cfg):
    """Print a warning when the server is reachable from the network without auth.

    Binding beyond loopback with [auth] disabled is the one genuinely dangerous
    misconfiguration PTOS can be put into, so it says so loudly at startup.
    Split out of the __main__ block so it can be tested.
    """
    if host in ("127.0.0.1", "localhost"):
        return False
    if (auth_cfg or {}).get("enabled", False):
        return False
    print(f"WARNING: Server bound to {host} (reachable from network).")
    print("  No [auth] configured -- anyone on the network can access your data.")
    print("  Enable auth in Settings or config.toml before exposing publicly.\n")
    return True


# ── Folder management endpoints ─────────────────────────────────────────────

def _queries_json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


@app.route("/api/queries/bulk-move", methods=["POST"])
def api_queries_bulk_move():
    """Back-compatible bulk move. Accepts items or legacy names, folder may be ''."""
    data = _queries_json_body()
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    items = data.get("items") or data.get("names") or []
    folder = data.get("folder", "")
    if not isinstance(items, list) or not items:
        return jsonify(ok=False, error="items must be a non-empty list"), 400
    if not isinstance(folder, str):
        return jsonify(ok=False, error="folder must be a string"), 400
    try:
        result = svc.bulk_move_queries(items, folder)
    except PTOSError as e:
        return jsonify(ok=False, error=str(e)), 400
    return jsonify(ok=True, moved=result["moved"], errors=result["errors"], undo=result["undo"])


@app.route("/api/queries/folders", methods=["GET"])
def api_queries_folders():
    """List explicit folders as a tree plus inferred prefix suggestions."""
    folder_data = svc.list_folders()
    catalog = svc.get_queries_catalog()
    items = catalog.get("items") or []
    return jsonify(ok=True, **folder_data, catalog=catalog,
                    html=_render_query_folder_tree(folder_data, len(items), items))


@app.route("/api/queries/folders/move", methods=["POST"])
def api_queries_folders_move():
    """Assign selected items to one folder ('' means Unfiled)."""
    data = _queries_json_body()
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    items = data.get("items")
    folder = data.get("folder", "")
    if not isinstance(items, list) or not items:
        return jsonify(ok=False, error="items must be a non-empty list"), 400
    if not isinstance(folder, str):
        return jsonify(ok=False, error="folder must be a string"), 400
    try:
        result = svc.move_items_to_folder(data.get("items") or [], data.get("folder", ""))
    except PTOSError as e:
        return jsonify(ok=False, error=str(e)), 400
    return jsonify(ok=True, moved=result["moved"],
                   errors=result["errors"], undo=result["undo"])


@app.route("/api/queries/folders/rename", methods=["POST"])
def api_queries_folders_rename():
    """Rename a folder, reassigning every item by its folder value only."""
    data = _queries_json_body()
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    result = svc.rename_folder(data.get("from", ""), data.get("to", ""),
                               merge=bool(data.get("merge")))
    if result.get("error") and not result.get("needs_merge"):
        return jsonify(ok=False, error=result["error"]), 400
    if result.get("errors"):
        return jsonify(ok=False, error=result["errors"][0]), 400
    payload = {
        "ok": result.get("ok", False),
        "moved": result.get("moved_count", 0),
        "errors": result.get("errors", []),
        "needs_merge": result.get("needs_merge", False),
        "undo": result.get("undo", {}),
    }
    if result.get("error"):
        payload["error"] = result["error"]
    return jsonify(**payload)


@app.route("/api/queries/folders/delete", methods=["POST"])
def api_queries_folders_delete():
    """Delete a folder by moving all of its items to Unfiled."""
    data = _queries_json_body()
    if data is None:
        return jsonify(ok=False, error="JSON body required"), 400
    result = svc.delete_folder(data.get("folder", ""))
    if result.get("error"):
        return jsonify(ok=False, error=result["error"]), 400
    payload = {
        "ok": result.get("ok", False),
        "moved": result.get("moved_count", 0),
        "errors": result.get("errors", []),
        "undo": result.get("undo", {}),
    }
    if result.get("error"):
        payload["error"] = result["error"]
    return jsonify(**payload)


if __name__ == "__main__":
    # One-time backup dir migration (ptos-data/backups → ptos-backups)
    try:
        ptos.migrate_backup_dir()
    except Exception:
        pass

    # Move legacy notes/<area>/ folders into notes/Areas/
    try:
        moved = svc.svc_migrate_area_folders()
        if moved:
            print(f"Moved {len(moved)} area folder(s) into {svc.AREAS_DIR}/")
    except Exception as e:
        print(f"Area folder migration skipped: {e}")

    # Archive old done tasks on startup
    try:
        todo_cfg = svc.get_config().get("todo", {})
        archive_mo = todo_cfg.get("archive_months", 6)
        import ptos_todo as _todo
        archived = _todo.archive_done_todos(ptos.DONE_PATH, threshold_months=archive_mo)
        if archived:
            print(f"Archived {archived} old done tasks")
    except Exception as e:
        print(f"Archive skipped: {e}")
    
    # ── Check requirements ─────────────────────────────────────────────────────
    missing = []
    if _notify_platform == "termux" and not shutil.which("termux-notification"):
        missing.append("termux-api — run: pkg install termux-api  (also install Termux:API app from F-Droid/Play Store)")
    if missing:
        print("WARNING: missing requirements:")
        for m in missing:
            print(f"  - {m}")
        print()

    # Read server config
    server_cfg = svc.get_config().get("server", {})
    _host = server_cfg.get("host", "127.0.0.1")
    _port = server_cfg.get("port", 5000)

    # Warn if exposed without auth
    _warn_if_exposed(_host, svc.get_config().get("auth", {}))

    print("\nPTOS Web UI")
    _display_host = "localhost" if _host in ("127.0.0.1", "localhost") else _host
    print(f"Open: http://{_display_host}:{_port}\n")


def _startup_backup():
    """Create a startup backup if configured.

    Runs in a daemon thread so the server can bind without waiting on the zip;
    migration stays synchronous in __main__ because the backup depends on it.
    """
    try:
        backup_config = svc.get_backup_config()
        if backup_config.get("auto_backup_on_startup", True):
            created, backup_path = svc.backup_if_needed()
            if created:
                print(f"Startup backup created: {os.path.basename(backup_path)}")
            else:
                print("Startup backup skipped: no changes detected")
        else:
            print("Startup backup disabled in config")
    except PTOSError as e:
        print(f"Startup backup skipped: {e}")
    except Exception as e:
        print(f"Startup backup skipped: {e}")


def _start_startup_backup_thread():
    """Start the startup backup in a daemon thread. Returns the thread."""
    _t = threading.Thread(target=_startup_backup, daemon=True, name="ptos-startup-backup")
    _t.start()
    return _t


def _start_housekeeping_thread():
    """Start due-todo notifications. Returns the started thread or None.
    notify_once_on_startup runs a single check and starts no periodic thread."""
    try:
        todo_cfg = svc.get_config().get("todo", {})
        notify_min = todo_cfg.get("notify_interval", 5)
        notify_routines = todo_cfg.get("notify_routines", False)
        if todo_cfg.get("notify_once_on_startup"):
            _, tasks, body = _housekeeping_check(set(), notify_routines)
            if tasks:
                _notify_due_tasks(tasks, body)
            print(f"Todo notifications: once on startup [{_notify_platform or 'browser-only'}]")
            return None
        if notify_min > 0:
            _t = threading.Thread(target=_housekeeping_loop, args=(notify_min, notify_routines), daemon=True)
            _t.start()
            print(f"Todo notifications enabled (every {notify_min} min) [{_notify_platform or 'browser-only'}]")
            return _t
        return None
    except Exception:
        return None

def _start_reminder_thread():
    """Start the due-time proximity reminder thread if enabled. Returns the thread or None."""
    try:
        todo_cfg = svc.get_config().get("todo", {})
        remind_before = todo_cfg.get("remind_before_minutes", 0)
        if remind_before > 0:
            check_min = todo_cfg.get("reminder_check_interval", 2)
            _t = threading.Thread(target=_reminder_loop, args=(check_min,), daemon=True)
            _t.start()
            print(f"Due-time reminders enabled ({remind_before} min ahead, checked every {check_min} min)")
            notify_min = todo_cfg.get("notify_interval", 5)
            if notify_min > 0 and remind_before < notify_min:
                print(f"  Note: remind_before_minutes ({remind_before}) < notify_interval ({notify_min}); "
                      f"the separate reminder loop still catches the window.")
            return _t
    except Exception:
        pass
    return None


def _start_external_watch_thread():
    """Watch for data files changed outside PTOS (folder sync, another tool).

    Caches are only invalidated by PTOS's own writes, so a file that arrives
    through folder sync would otherwise stay invisible to a running server until
    something else happened to invalidate it. The sweep is a stat per cache-
    relevant file and is throttled + non-blocking in the engine, so this is
    cheap. [server] external_check_seconds = 0 turns it off. Each detected
    change also broadcasts data-changed so widgets refresh live.
    """
    try:
        seconds = float(_cfg_server("external_check_seconds", 5))
    except (TypeError, ValueError):
        seconds = 5.0
    if seconds <= 0:
        return None

    def loop():
        while True:
            time.sleep(seconds)
            try:
                emitted = _sweep_data_changed()
            except Exception:
                log.exception("Data change sweep failed")
                continue
            if emitted:
                log.info("Data changed outside PTOS: %s", ", ".join(emitted))

    _t = threading.Thread(target=loop, daemon=True, name="ptos-external-watch")
    _t.start()
    return _t


def _start_background_threads():
    """Start every long-running background thread, just before app.run.

    Defined after the individual _start_* helpers so the call site is always
    past their definitions -- calling one above its def raises NameError, which
    an enclosing try/except would swallow silently (due-todo notifications
    stopped starting that way once).
    """
    ptos.recover_pending_restore()
    _start_housekeeping_thread()
    _start_reminder_thread()
    _start_external_watch_thread()
    _start_startup_backup_thread()


if __name__ == "__main__":
    _start_background_threads()

    app.run(host=_host, port=_port)
