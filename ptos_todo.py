"""
ptos_todo.py  —  Todo module for PTOS (todo.txt format)
Storage: todo/todo.txt (open tasks), todo/done.txt (completed tasks).
Format: https://github.com/todotxt/todo.txt

Run:  python ptos_todo.py              (list open todos)
      python ptos_todo.py add "..."     (add a todo)
      python ptos_todo.py done N        (mark line N complete)
"""

import os, re, sys, time, calendar, datetime as dt
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ptos import (TODO_PATH, DONE_PATH, append_line_fast,
                  file_lock, _make_temp_file, _fsync_dir, replace_with_retry)

# ── errors ──────────────────────────────────────────────────────────────────

class TodoParseError(Exception):
    """Raised when a single todo.txt line cannot be parsed."""
    pass

# ── data model ──────────────────────────────────────────────────────────────

@dataclass
class Todo:
    raw_line: str = ""
    done: bool = False
    priority: Optional[str] = None          # A-Z or None
    completed_date: Optional[dt.date] = None
    created_date: Optional[dt.date] = None
    description: str = ""
    projects: List[str] = field(default_factory=list)   # ["+Project", ...]
    contexts: List[str] = field(default_factory=list)   # ["@context", ...]
    due: Optional[dt.date] = None
    due_time: Optional[str] = None          # "14:30" or None
    threshold: Optional[dt.date] = None
    threshold_time: Optional[str] = None    # "09:00" or None
    rec: Optional[str] = None               # "1w", "+1m", "3d", etc.
    id: Optional[str] = None                # "t7c2b8" or None
    links: List[str] = field(default_factory=list)  # ["expense:k3f9a1", ...]
    attrs: Dict[str, str] = field(default_factory=dict)
    line_no: int = 0

    @property
    def area(self):
        return self.attrs.get("area")

    @area.setter
    def area(self, value):
        if value:
            self.attrs["area"] = value
        else:
            self.attrs.pop("area", None)

# ── date resolution ─────────────────────────────────────────────────────────

_WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2,
    "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
    "mon": 0, "tue": 1, "wed": 2,
    "thu": 3, "fri": 4, "sat": 5, "sun": 6,
}

def resolve_todo_date(s):
    """Resolve a natural-language date string to (date, time_str|None).

    Accepts: today, tomorrow, yesterday, monday-sunday (next occurrence),
    this_week, next_week, this_month, next_month,
    +Nd (days), +Nw (weeks), +Nm (months), YYYY-MM-DD.
    Time suffixes: "3pm", "3:30pm", "15:30", "3 PM" etc.
    Returns (date, "HH:MM"|None).
    """
    s = s.strip()
    # extract trailing time component
    date_part, time_part = _extract_time_suffix(s)
    date_part = date_part.strip().lower()
    today = dt.date.today()

    resolved_date = None

    if date_part == "today":
        resolved_date = today
    elif date_part == "tomorrow":
        resolved_date = today + dt.timedelta(days=1)
    elif date_part == "yesterday":
        resolved_date = today - dt.timedelta(days=1)
    elif date_part == "this_week":
        days_until_sat = (5 - today.weekday()) % 7
        resolved_date = today + dt.timedelta(days=days_until_sat)
    elif date_part == "next_week":
        days_until_mon = (7 - today.weekday()) % 7
        if days_until_mon == 0:
            days_until_mon = 7
        resolved_date = today + dt.timedelta(days=days_until_mon)
    elif date_part == "this_month":
        last_day = calendar.monthrange(today.year, today.month)[1]
        resolved_date = today.replace(day=last_day)
    elif date_part == "next_month":
        resolved_date = _add_months(today, 1).replace(day=1)
    elif date_part in _WEEKDAYS:
        target = _WEEKDAYS[date_part]
        diff = (target - today.weekday()) % 7
        if diff == 0:
            diff = 7
        resolved_date = today + dt.timedelta(days=diff)
    else:
        # +Nd / +Nw / +Nm
        m = re.match(r'^\+(\d+)([dwm])$', date_part)
        if m:
            n, unit = int(m.group(1)), m.group(2)
            if unit == "d":
                resolved_date = today + dt.timedelta(days=n)
            elif unit == "w":
                resolved_date = today + dt.timedelta(weeks=n)
            elif unit == "m":
                resolved_date = _add_months(today, n)
        else:
            # YYYY-MM-DD
            try:
                resolved_date = dt.date.fromisoformat(date_part)
            except (ValueError, TypeError):
                raise TodoParseError(f"Cannot resolve date: {s!r}")

    return resolved_date, time_part


def _extract_time_suffix(s):
    """Split a string into (date_part, time_str|None).

    Handles: "tomorrow 3pm", "2026-07-12T14:30", "2026-07-12 15:30",
    "monday 9:30am", "+3d 17:00", etc.
    """
    s = s.strip()

    # ISO format: YYYY-MM-DDTHH:MM
    m = re.match(r'^(\d{4}-\d{2}-\d{2})[T ](\d{1,2}:\d{2})$', s)
    if m:
        return m.group(1), _normalise_time(m.group(2))

    # trailing time: "... 3pm", "... 3:30pm", "... 15:30"
    m = re.match(r'^(.+?)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$', s, re.IGNORECASE)
    if m:
        date_part = m.group(1)
        hour = int(m.group(2))
        minute = int(m.group(3) or 0)
        ampm = m.group(4)
        if ampm:
            ampm = ampm.lower()
            if ampm == "pm" and hour < 12:
                hour += 12
            elif ampm == "am" and hour == 12:
                hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return date_part, f"{hour:02d}:{minute:02d}"

    return s, None


def _normalise_time(t):
    """Normalise a HH:MM time string."""
    try:
        h, m = t.split(":")
        return f"{int(h):02d}:{int(m):02d}"
    except (ValueError, AttributeError):
        return None


def _add_months(d, n):
    """Add n months to date d, clamping day to last day of target month."""
    month = d.month - 1 + n
    year = d.year + month // 12
    month = month % 12 + 1
    import calendar
    max_day = calendar.monthrange(year, month)[1]
    return dt.date(year, month, min(d.day, max_day))


_TODO_RESERVED_KEYS = {
    "due", "due_time", "t", "t_time", "rec", "pri", "id", "links",
}
_ATTR_KEY_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
_ATTR_VALUE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def _is_valid_attr_key(key):
    return bool(_ATTR_KEY_RE.match(key)) and key not in _TODO_RESERVED_KEYS


def _is_valid_attr_value(value):
    return bool(_ATTR_VALUE_RE.match(value))


def _parse_attr_token(token):
    key, sep, value = token.partition(":")
    key = key.lower()
    if not sep or not _is_valid_attr_key(key) or not _is_valid_attr_value(value):
        return None
    return key, value


def _is_valid_area_slug(s):
    return bool(s) and bool(_ATTR_VALUE_RE.match(s))


def collect_todo_attributes(todos):
    """Generic key:value todo attributes, with sorted discovered values."""
    collected = {}
    for todo in todos:
        for key, value in getattr(todo, "attrs", {}).items():
            values = collected.setdefault(key, [])
            if value not in values:
                values.append(value)
    return {key: sorted(values) for key, values in sorted(collected.items())}

# ── parsing ─────────────────────────────────────────────────────────────────

def parse_todo_line(line, line_no=0):
    """Parse one todo.txt line into a Todo object.

    Raises TodoParseError on malformed input.  Returns None for blank lines.
    """
    if not line or not line.strip():
        return None

    original = line
    pos = 0

    # completion marker
    done = False
    if line.startswith("x "):
        done = True
        line = line[2:]
        pos += 2

    # completed date (only if done)
    completed_date = None
    if done:
        completed_date, line = _extract_date(line)
        if completed_date is None:
            raise TodoParseError(f"Missing completion date after 'x': {original!r}")

    # priority
    priority = None
    m = re.match(r'^\(([A-Z])\)\s*', line)
    if m:
        priority = m.group(1)
        line = line[m.end():]

    # creation date
    created_date = None
    created_date, line = _extract_date(line)

    # remaining = description + metadata tokens
    remaining = line.strip()

    # extract projects, contexts, due, threshold, rec, pri:X from description
    projects = []
    contexts = []
    due = None
    due_time = None
    threshold = None
    threshold_time = None
    rec = None
    todo_id = None
    links = []
    attrs = {}
    desc_parts = []

    for token in remaining.split():
        if token.startswith("+"):
            projects.append(token)
        elif token.startswith("@"):
            contexts.append(token)
        elif token.lower().startswith("due:"):
            val = token[4:]
            try:
                due, _ = resolve_todo_date(val)
            except TodoParseError:
                desc_parts.append(token)
        elif token.lower().startswith("due_time:"):
            due_time = _normalise_time(token[9:]) or due_time
        elif token.lower().startswith("t:"):
            val = token[2:]
            try:
                threshold, _ = resolve_todo_date(val)
            except TodoParseError:
                desc_parts.append(token)
        elif token.lower().startswith("t_time:"):
            threshold_time = _normalise_time(token[7:]) or threshold_time
        elif token.lower().startswith("rec:") and rec is None:
            rec = token[4:] if len(token) > 4 else None
        elif token.lower().startswith("id:") and todo_id is None:
            todo_id = token[3:] if len(token) > 3 else None
        elif token.lower().startswith("links:") and len(token) > 6:
            links = [t for t in token[6:].split(",") if t.strip()]
        elif token.lower().startswith("pri:") and len(token) == 5 and token[4].isalpha() and priority is None:
            priority = token[4].upper()
        else:
            attr = _parse_attr_token(token)
            if attr:
                attrs[attr[0]] = attr[1]
            else:
                desc_parts.append(token)

    description = " ".join(desc_parts)

    return Todo(
        raw_line=original.rstrip("\n"),
        done=done,
        priority=priority,
        completed_date=completed_date,
        created_date=created_date,
        description=description,
        projects=projects,
        contexts=contexts,
        due=due,
        due_time=due_time,
        threshold=threshold,
        threshold_time=threshold_time,
        rec=rec,
        id=todo_id,
        links=links,
        attrs=attrs,
        line_no=line_no,
    )


def safe_parse_todo_line(line, line_no=0):
    """Parse a todo.txt line, returning None instead of raising."""
    try:
        return parse_todo_line(line, line_no)
    except Exception:
        return None


def _extract_date(s):
    """Try to extract a YYYY-MM-DD date from the start of s.
    Returns (date_or_None, remaining_string)."""
    s = s.strip()
    m = re.match(r'^(\d{4}-\d{2}-\d{2})\s*', s)
    if m:
        try:
            d = dt.date.fromisoformat(m.group(1))
            return d, s[m.end():]
        except ValueError:
            pass
    return None, s

# ── formatting ──────────────────────────────────────────────────────────────

def format_line(todo):
    """Format a Todo object back into a todo.txt line. Round-trip safe."""
    parts = []

    if todo.done:
        parts.append("x")
        if todo.completed_date:
            parts.append(todo.completed_date.isoformat())

    if todo.priority:
        parts.append(f"({todo.priority})")

    if todo.created_date:
        parts.append(todo.created_date.isoformat())

    if todo.description:
        parts.append(todo.description)

    for p in todo.projects:
        parts.append(p)

    for c in todo.contexts:
        parts.append(c)

    if todo.due:
        parts.append(f"due:{todo.due.isoformat()}")
        if todo.due_time:
            parts.append(f"due_time:{todo.due_time}")

    if todo.threshold:
        parts.append(f"t:{todo.threshold.isoformat()}")
        if todo.threshold_time:
            parts.append(f"t_time:{todo.threshold_time}")

    if todo.rec:
        parts.append(f"rec:{todo.rec}")

    if todo.id:
        parts.append(f"id:{todo.id}")

    if todo.links:
        parts.append("links:" + ",".join(todo.links))

    for key, value in getattr(todo, "attrs", {}).items():
        parts.append(f"{key}:{value}")

    return " ".join(parts)

# ── file I/O ────────────────────────────────────────────────────────────────

# Read cache for load_todos — stat-validated exactly like ptos._parsed_file,
# so a todo file edited by any tool (PTOS, a text editor, folder sync) is
# re-read on the next access without an invalidation hook anywhere. Keys are
# the absolute path; values are (stat_sig|None, todos, errors).
_TODO_LOAD_CACHE = {}


def _todo_file_sig(path):
    """(mtime_ns, size, ctime_ns, inode) for a file, or None when absent.

    ctime/inode are part of the key because folder sync (Syncthing) replaces
    the file and preserves the sender's mtime: a same-size delivery would
    otherwise keep the old mtime/size pair and serve the stale parse forever.
    """
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size, st.st_ctime_ns, st.st_ino)
    except OSError:
        return None


def load_todos(path):
    """Load todos from a file.  Bad lines are skipped and collected.

    Re-reads only when the file's (mtime, size) changes, so repeated loads in
    one process are free while a hand-edit, folder-sync delivery, or PTOS
    write is picked up immediately (the next access sees a new stat). The
    lists handed back are fresh copies each call — callers can pop/append to
    them freely without poisoning the cache, and the shared Todo objects are
    effectively read-only: every mutating op (add/complete/undo/edit/batch/
    rewrite) rewrites its file before returning, which flips the cached stat
    and forces a re-parse on the next load.

    ``add_todo`` now appends in place, so a load can race the tail write; the
    read is bracketed by two stats and only cached/returned when they match,
    so a half-written line is never served as a parseable Todo. A file that
    never settles is not cached (bounded retries) and falls back to the last
    good snapshot rather than reporting an empty list. A write that starts
    before the read and completes after it leaves both stats equal, so the
    final line is also dropped when the file does not end in a line
    terminator — every ``append_line_fast`` write ends in ``\\n``, so an
    unterminated tail is provably a partial line, never a complete one.
    """
    last_good = _TODO_LOAD_CACHE.get(path)
    not_stable = 0
    while True:
        sig = _todo_file_sig(path)
        cached = _TODO_LOAD_CACHE.get(path)
        if cached is not None and cached[0] == sig:
            return list(cached[1]), list(cached[2])
        todos = []
        errors = []
        if sig is not None:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = f.read()
            except OSError:
                if last_good is not None:
                    return list(last_good[1]), list(last_good[2])
                return [], []
            complete = data.endswith("\n")
            lines = data.split("\n")
            last = len(lines) - 1
            for i, raw in enumerate(lines, start=1):
                if (not complete) and i == last + 1:
                    continue  # partial tail — never serve
                raw = raw.rstrip("\n")
                if not raw.strip():
                    continue
                t = safe_parse_todo_line(raw, line_no=i)
                if t is None:
                    errors.append((i, raw))
                else:
                    todos.append(t)
            if _todo_file_sig(path) == sig:
                _TODO_LOAD_CACHE[path] = (sig, todos, errors)
                return list(todos), list(errors)
            not_stable += 1
            if not_stable >= 8:
                if last_good is not None:
                    return list(last_good[1]), list(last_good[2])
                return list(todos), list(errors)
            time.sleep(0.001)
        else:
            _TODO_LOAD_CACHE[path] = (sig, todos, errors)
            return list(todos), list(errors)


def save_todos(path, todos):
    """Write todos to a file atomically (.bak + .tmp + rename)."""
    content = "\n".join(format_line(t) for t in todos) + "\n" if todos else ""
    _atomic_write_text(path, content)


def _atomic_write_text(filepath, content):
    """Atomic write under the file's sidecar lock: unique temp, fsync,
    rename. A .bak recovery copy is taken under the lock and removed on
    success; a failure leaves the live file untouched (no copy-back)."""
    import shutil
    with file_lock(filepath):
        backup = filepath + ".bak"
        if os.path.exists(filepath):
            shutil.copy2(filepath, backup)
        os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
        fd, tmp = _make_temp_file(filepath)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            replace_with_retry(tmp, filepath)
        except Exception:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            if os.path.exists(backup):
                try:
                    os.remove(backup)
                except OSError:
                    pass
            raise
        _fsync_dir(os.path.dirname(filepath) or ".")
        if os.path.exists(backup):
            try:
                os.remove(backup)
            except OSError:
                pass

# ── CRUD ────────────────────────────────────────────────────────────────────

def add_todo(path, line_text, line_no=0):
    """Append a raw todo.txt line. Returns the parsed Todo.
    Preprocesses pri:/due:/t: shortcuts automatically."""
    line_text = preprocess_todo_text(line_text)
    t = parse_todo_line(line_text, line_no)
    if t is None:
        raise TodoParseError("Empty todo line")
    # set creation date if not present
    if t.created_date is None:
        t.created_date = dt.date.today()
    formatted = format_line(t)
    append_line_fast(path, formatted)
    return t


def _parse_rec_interval(rec):
    """Parse rec string like '1w', '+1m', '3d' into (strict: bool, amount: int, unit: str)."""
    if not rec:
        return None
    strict = rec.startswith("+")
    val = rec.lstrip("+")
    m = re.match(r'^(\d+)([dwmy])$', val)
    if not m:
        return None
    return strict, int(m.group(1)), m.group(2)


def _advance_date(d, amount, unit):
    """Advance date d by amount in the given unit."""
    if unit == "d":
        return d + dt.timedelta(days=amount)
    elif unit == "w":
        return d + dt.timedelta(weeks=amount)
    elif unit == "m":
        return _add_months(d, amount)
    elif unit == "y":
        return _add_months(d, amount * 12)
    return d


def complete_todo(todo, completion_date=None, todo_path=None, done_path=None):
    """Move a todo from todo.txt to done.txt with completion marker."""
    todo_path = todo_path or TODO_PATH
    done_path = done_path or DONE_PATH
    if completion_date is None:
        completion_date = dt.date.today()

    # load both files
    todos, _ = load_todos(todo_path)
    done, _ = load_todos(done_path)

    # find and remove from todos (by line_no)
    found = False
    new_todos = []
    for t in todos:
        if t.line_no == todo.line_no and not found:
            # mark complete
            t.done = True
            t.completed_date = completion_date
            done.append(t)
            found = True

            # handle recurrence: create new task if rec: + due:
            if t.rec and t.due:
                parsed = _parse_rec_interval(t.rec)
                if parsed:
                    strict, amount, unit = parsed
                    base = t.due if strict else completion_date
                    new_due = _advance_date(base, amount, unit)
                    new_threshold = None
                    if t.threshold:
                        threshold_base = t.threshold if strict else completion_date
                        new_threshold = _advance_date(threshold_base, amount, unit)
                    new_todo = Todo(
                        done=False,
                        priority=t.priority,
                        created_date=completion_date,
                        description=t.description,
                        projects=list(t.projects),
                        contexts=list(t.contexts),
                        due=new_due,
                        due_time=t.due_time,
                        threshold=new_threshold,
                        threshold_time=t.threshold_time,
                        rec=t.rec,
                    )
                    new_todos.append(new_todo)
        else:
            new_todos.append(t)

    if not found:
        raise TodoParseError(f"Todo at line {todo.line_no} not found")

    # rewrite both files
    save_todos(todo_path, new_todos)
    save_todos(done_path, done)

    return todo


def undo_todo(line_no, todo_path=None, done_path=None):
    """Move a todo from done.txt back to todo.txt (undo completion)."""
    todo_path = todo_path or TODO_PATH
    done_path = done_path or DONE_PATH

    todos, _ = load_todos(todo_path)
    done, _ = load_todos(done_path)

    found = False
    new_done = []
    for t in done:
        if t.line_no == line_no and not found:
            t.done = False
            t.completed_date = None
            todos.append(t)
            found = True
        else:
            new_done.append(t)

    if not found:
        raise TodoParseError(f"Done todo at line {line_no} not found")

    save_todos(todo_path, todos)
    save_todos(done_path, new_done)

    return True


def delete_todo(todo_path, line_no):
    """Delete a todo by line number."""
    todos, _ = load_todos(todo_path)
    new_todos = [t for t in todos if t.line_no != line_no]
    if len(new_todos) == len(todos):
        raise TodoParseError(f"Todo at line {line_no} not found")
    save_todos(todo_path, new_todos)


def archive_done_todos(done_path, threshold_months=6):
    """Move old done items to done.YYYY.txt year archive files.

    Items with completed_date older than threshold_months are appended
    to their year's archive file and removed from done.txt.
    Items without a completed_date stay in done.txt (safety fallback).

    Returns the number of items archived.
    """
    if not os.path.exists(done_path):
        return 0

    with file_lock(done_path):
        done, _ = load_todos(done_path)
        if not done:
            return 0

        cutoff = dt.date.today() - dt.timedelta(days=threshold_months * 30)

        recent = []
        old_by_year = {}
        archived_count = 0

        for t in done:
            if t.completed_date and t.completed_date < cutoff:
                year = t.completed_date.year
                old_by_year.setdefault(year, []).append(t)
                archived_count += 1
            else:
                recent.append(t)

        if not old_by_year:
            return 0

        # append old items to year archive files
        done_dir = os.path.dirname(done_path)
        for year, items in sorted(old_by_year.items()):
            archive_path = os.path.join(done_dir, f"done.{year}.txt")
            with file_lock(archive_path):
                # load existing archive to preserve line numbers, then just append raw lines
                existing_lines = ""
                if os.path.exists(archive_path):
                    with open(archive_path, "r", encoding="utf-8") as f:
                        existing_lines = f.read()
                with open(archive_path, "a", encoding="utf-8") as f:
                    for item in items:
                        line = format_line(item)
                        if existing_lines and not existing_lines.endswith("\n"):
                            f.write("\n")
                        existing_lines = ""  # only check first item
                        f.write(line + "\n")

        # rewrite done.txt with only recent items
        save_todos(done_path, recent)

    return archived_count


def rewrite_line_by_number(todo_path, line_no, new_line):
    """Replace a single todo line (by line number) with new raw text.
    Round-trips the file via save_todos (atomic .bak/.tmp pattern).
    Returns True if the file changed."""
    todos, _ = load_todos(todo_path)
    idx = None
    for i, t in enumerate(todos):
        if t.line_no == line_no:
            idx = i
            break
    if idx is None:
        raise TodoParseError(f"Todo at line {line_no} not found")
    if todos[idx].raw_line.rstrip("\n") == new_line.rstrip("\n"):
        return False
    todos[idx] = parse_todo_line(new_line, line_no=line_no)
    save_todos(todo_path, todos)
    return True


def edit_todo(todo_path, line_no, updates):
    """Edit fields on a todo by line number. updates is a dict of field=value."""
    todos, _ = load_todos(todo_path)
    found = False
    for t in todos:
        if t.line_no == line_no:
            found = True
            for key, val in updates.items():
                if key == "priority":
                    t.priority = val.upper() if val else None
                elif key == "description":
                    t.description = val
                elif key == "due":
                    if val:
                        d, tm = resolve_todo_date(val)
                        t.due = d
                        t.due_time = tm
                    else:
                        t.due = None
                        t.due_time = None
                elif key == "threshold":
                    if val:
                        d, tm = resolve_todo_date(val)
                        t.threshold = d
                        t.threshold_time = tm
                    else:
                        t.threshold = None
                        t.threshold_time = None
                elif key == "projects":
                    t.projects = val if isinstance(val, list) else [val]
                elif key == "contexts":
                    t.contexts = val if isinstance(val, list) else [val]
                elif key == "rec":
                    t.rec = val if val else None
                elif key == "id":
                    t.id = val if val else None
                elif key == "links":
                    t.links = val if isinstance(val, list) else ([val] if val else [])
                elif key == "attrs":
                    for attr_key, attr_value in (val or {}).items():
                        if not attr_value:
                            t.attrs.pop(attr_key, None)
                        elif _is_valid_attr_key(attr_key) and _is_valid_attr_value(attr_value):
                            t.attrs[attr_key] = attr_value
                elif key == "area":
                    if val and _is_valid_area_slug(val):
                        t.area = val
                    else:
                        t.area = None
                elif key == "done":
                    t.done = bool(val)
                elif _is_valid_attr_key(str(key).lower()):
                    attr_key = str(key).lower()
                    if val in (None, ""):
                        t.attrs.pop(attr_key, None)
                    elif _is_valid_attr_value(str(val)):
                        t.attrs[attr_key] = str(val)
            break

    if not found:
        raise TodoParseError(f"Todo at line {line_no} not found")

    save_todos(todo_path, todos)
    return [t for t in todos if t.line_no == line_no][0]


def batch_edit_todos(todo_path, line_nos, updates):
    """Apply the same updates to multiple todos by line numbers (single load/save)."""
    todos, _ = load_todos(todo_path)
    matched = []
    for ln in line_nos:
        found = False
        for t in todos:
            if t.line_no == ln:
                found = True
                for key, val in updates.items():
                    if key == "priority":
                        t.priority = val.upper() if val else None
                    elif key == "description":
                        t.description = val
                    elif key == "due":
                        if val:
                            d, tm = resolve_todo_date(val)
                            t.due = d
                            t.due_time = tm
                        else:
                            t.due = None
                            t.due_time = None
                    elif key == "threshold":
                        if val:
                            d, tm = resolve_todo_date(val)
                            t.threshold = d
                            t.threshold_time = tm
                        else:
                            t.threshold = None
                            t.threshold_time = None
                    elif key == "projects":
                        t.projects = val if isinstance(val, list) else [val]
                    elif key == "contexts":
                        t.contexts = val if isinstance(val, list) else [val]
                    elif key == "rec":
                        t.rec = val if val else None
                    elif key == "id":
                        t.id = val if val else None
                    elif key == "links":
                        t.links = val if isinstance(val, list) else ([val] if val else [])
                    elif key == "attrs":
                        for attr_key, attr_value in (val or {}).items():
                            if not attr_value:
                                t.attrs.pop(attr_key, None)
                            elif _is_valid_attr_key(attr_key) and _is_valid_attr_value(attr_value):
                                t.attrs[attr_key] = attr_value
                    elif key == "area":
                        if val and _is_valid_area_slug(val):
                            t.area = val
                        else:
                            t.area = None
                    elif _is_valid_attr_key(str(key).lower()):
                        attr_key = str(key).lower()
                        if val in (None, ""):
                            t.attrs.pop(attr_key, None)
                        elif _is_valid_attr_value(str(val)):
                            t.attrs[attr_key] = str(val)
                matched.append(t)

                break
        if not found:
            raise TodoParseError(f"Todo at line {ln} not found")

    save_todos(todo_path, todos)
    return matched


# ── filtering ───────────────────────────────────────────────────────────────

def filter_todos(todos, project=None, context=None, priority=None,
                 due_before=None, threshold_before=None, include_done=False,
                 linked_to=None, area=None, attrs=None):
    """Filter a list of Todo objects by various criteria.

    project, context, priority can be a single value or a list.
    Matching is OR within a group, AND across groups.
    Project values with a leading `-` EXCLUDE that project (e.g. '-routine'
    drops '+routine' todos); can be mixed with includes in one list.
    linked_to is a 'type:id' target — matches todos whose links contain it.
    area matches the area: slug exactly (case-sensitive). attrs matches
    generic key:value attributes (OR within a key, AND across keys).
    """
    def _norm(p):
        return p if p.startswith("+") else "+" + p

    result = []
    for t in todos:
        if not include_done and t.done:
            continue
        if linked_to:
            targets = linked_to if isinstance(linked_to, list) else [linked_to]
            if not any(tgt in t.links for tgt in targets):
                continue
        if project:
            proj_list = project if isinstance(project, list) else [project]
            inc = [_norm(p[1:]) if p.startswith("-") else _norm(p) for p in proj_list if not p.startswith("-")]
            exc = [_norm(p[1:]) for p in proj_list if p.startswith("-")]
            if inc and not any(p in t.projects for p in inc):
                continue
            if exc and any(p in t.projects for p in exc):
                continue
        if context:
            ctx_list = context if isinstance(context, list) else [context]
            if not any(c in t.contexts for c in ctx_list):
                continue
        if priority:
            pri_list = priority if isinstance(priority, list) else [priority]
            if t.priority not in pri_list:
                continue
        if area:
            area_list = area if isinstance(area, list) else [area]
            if t.area not in area_list:
                continue
        if attrs:
            attr_match = True
            for attr_key, expected in attrs.items():
                values = expected if isinstance(expected, list) else [expected]
                if t.attrs.get(attr_key) not in values:
                    attr_match = False
                    break
            if not attr_match:
                continue
        if due_before and (t.due is None or t.due > due_before):
            continue
        if threshold_before and (t.threshold is not None and t.threshold > threshold_before):
            continue
        result.append(t)
    return result

# ── derived data ────────────────────────────────────────────────────────────

def get_projects(todos):
    """Get all unique +Project tokens from a list of todos."""
    projects = set()
    for t in todos:
        for p in t.projects:
            projects.add(p)
    return sorted(projects)


def get_contexts(todos):
    """Get all unique @context tokens from a list of todos."""
    contexts = set()
    for t in todos:
        for c in t.contexts:
            contexts.add(c)
    return sorted(contexts)

# ── bucketing ───────────────────────────────────────────────────────────────

def bucket_todos(todos):
    """Group open todos into overdue / today / tomorrow / upcoming / someday buckets.

    - overdue: due < today
    - today: due == today
    - tomorrow: due == today+1
    - upcoming: due > today+1 and <= today+7
    - someday: due is None or > today+7

    Todos with threshold > today are hidden until their threshold date arrives.
    """
    today = dt.date.today()
    tomorrow = today + dt.timedelta(days=1)
    week_end = today + dt.timedelta(days=7)

    open_todos = [t for t in todos if not t.done and (t.threshold is None or t.threshold <= today)]

    b_overdue = []
    b_today = []
    b_tomorrow = []
    b_upcoming = []
    b_someday = []

    for t in open_todos:
        if t.due is None:
            b_someday.append(t)
        elif t.due < today:
            b_overdue.append(t)
        elif t.due == today:
            b_today.append(t)
        elif t.due == tomorrow:
            b_tomorrow.append(t)
        elif t.due <= week_end:
            b_upcoming.append(t)
        else:
            b_someday.append(t)

    # sort overdue most overdue first, upcoming by due date
    b_overdue.sort(key=lambda t: t.due)
    b_today.sort(key=lambda t: (t.priority or "Z", t.description))
    b_tomorrow.sort(key=lambda t: (t.priority or "Z", t.description))
    b_upcoming.sort(key=lambda t: t.due)
    b_someday.sort(key=lambda t: (t.priority or "Z", t.description))

    return {
        "overdue": b_overdue,
        "today": b_today,
        "tomorrow": b_tomorrow,
        "upcoming": b_upcoming,
        "someday": b_someday,
        "total_open": len(open_todos),
    }

# ── CLI preprocessing ──────────────────────────────────────────────────────

_PRIORITY_WORDS = {"high": "A", "medium": "B", "med": "B", "low": "C"}
_PRIORITY_TOKEN_RE = re.compile(r"^(?:\(([A-Za-z])\)|pri:([A-Za-z]))$", re.IGNORECASE)


def _extract_priority(text):
    """Hoist the first standalone (X)/pri:X token to the front of *text*.

    Returns (new_text, priority).  Explicit priority tokens are removed from
    wherever they appear and normalised to ``(X)`` so the todo.txt parser (which
    only reads a leading priority) always sees them.  Extra explicit tokens are
    dropped; the first one wins.
    """
    words = []
    explicit = None
    for tok in text.split():
        match = _PRIORITY_TOKEN_RE.match(tok)
        if match:
            if explicit is None:
                explicit = (match.group(1) or match.group(2)).upper()
            continue
        words.append(tok)
    if explicit is None:
        return text, None
    return " ".join([f"({explicit})"] + words), explicit
_REC_WORDS = {
    "daily": "1d", "day": "1d",
    "weekly": "1w", "week": "1w",
    "monthly": "1m", "month": "1m",
    "yearly": "1y", "year": "1y",
    "biweekly": "2w", "bimonthly": "2m", "quarterly": "3m",
}
_CONNECTOR_WORDS = frozenset({
    "for", "with", "at", "on", "in", "to", "of", "and", "or",
    "the", "a", "an", "before", "after", "by",
})
_DATE_SINGLE = frozenset({
    "today", "tomorrow", "yesterday",
    "this_week", "next_week", "this_month", "next_month",
})
_TIME_RE = re.compile(
    r'^(\d{1,2}:\d{2}(?:\s*[AaPp][Mm])?|\d{1,2}\s*[AaPp][Mm])$'
)
_PLUS_RE = re.compile(r'^\+\d+[dwm]$')


def _is_date_token(tok):
    """Return True if token looks like a resolvable date (single-token)."""
    low = tok.lower()
    if low in _DATE_SINGLE or low in _WEEKDAYS:
        return True
    if _PLUS_RE.match(low):
        return True
    try:
        dt.date.fromisoformat(low)
        return True
    except (ValueError, TypeError):
        return False


def _is_prep(tok):
    """Return True if token is a preposition that blocks implicit date scraping."""
    return tok.lower() in {
        "for", "at", "on", "in", "to", "of", "with", "by",
        "before", "after", "the", "a", "an",
    }


def scrape_todo_text(text, projects=None, contexts=None):
    """Scrape free-text into structured todo.txt tokens.

    Detects priority, due/threshold dates, recurrence, known projects/contexts,
    and implicit trailing dates.  Returns a dict:
      {priority, due, due_time, threshold, threshold_time, projects, contexts,
       rec, description_parts}
    Only populated fields are non-None/non-empty.
    """
    tokens = text.split()
    known_proj = set(p.lower() for p in (projects or []))
    known_ctx  = set(c.lower() for c in (contexts or []))

    priority = None
    explicit_priority = None
    for tok in tokens:
        match = _PRIORITY_TOKEN_RE.match(tok)
        if match:
            if explicit_priority is None:
                explicit_priority = (match.group(1) or match.group(2)).upper()
    if explicit_priority:
        priority = explicit_priority
    due = None
    due_time = None
    threshold = None
    threshold_time = None
    rec = None
    proj_found = []
    ctx_found = []
    desc = []

    def _try_date(start, end=None):
        """Try to resolve tokens[start:end] as a date. Returns (iso_str, time_str|None, consumed_count) or None."""
        if end is None:
            end = start + 1
        # try underscore first (this_week, next_month, etc.)
        combined = "_".join(tok.lower() for tok in tokens[start:end])
        try:
            d, tm = resolve_todo_date(combined)
            return d.isoformat(), tm, end - start
        except TodoParseError:
            pass
        # try space (friday 3pm, tomorrow 10am, etc.)
        combined = " ".join(tokens[start:end])
        try:
            d, tm = resolve_todo_date(combined)
            return d.isoformat(), tm, end - start
        except TodoParseError:
            pass
        # for 2-token combos like "next friday", try just the second token
        if end - start == 2 and tokens[start].lower() in ("next", "this"):
            single = tokens[start + 1].lower()
            if single in _WEEKDAYS:
                try:
                    d, tm = resolve_todo_date(single)
                    return d.isoformat(), tm, 1
                except TodoParseError:
                    pass
        return None

    def _try_date_with_time(start):
        """Try to resolve date at start, possibly followed by a time token."""
        res = _try_date(start, start + 1)
        if res and start + 1 < len(tokens) and _TIME_RE.match(tokens[start + 1]):
            res2 = _try_date(start, start + 2)
            if res2:
                return res2
            return res
        return res

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        low = tok.lower()

        # ── 1. priority ──────────────────────────────────────────────────
        if _PRIORITY_TOKEN_RE.match(tok):
            i += 1
            continue
        if explicit_priority is not None:
            pass
        elif low == "very" and i + 1 < len(tokens) and tokens[i + 1].lower() == "low":
            priority = "D"
            i += 2
            continue
        elif low in _PRIORITY_WORDS:
            # consume optional trailing "priority"
            if i + 1 < len(tokens) and tokens[i + 1].lower() == "priority":
                priority = _PRIORITY_WORDS[low]
                i += 2
            else:
                priority = _PRIORITY_WORDS[low]
                i += 1
            continue
        elif low == "priority" and i + 1 < len(tokens) and tokens[i + 1].lower() in _PRIORITY_WORDS:
            priority = _PRIORITY_WORDS[tokens[i + 1].lower()]
            i += 2
            continue

        # ── 2. due [to] DATE [TIME] ─────────────────────────────────────
        if low == "due":
            due_start = i + 1
            if due_start < len(tokens) and tokens[due_start].lower() == "to":
                due_start += 1
            if due_start < len(tokens):
                res = _try_date_with_time(due_start)
                # fallback: 2-token date (next week, this friday, etc.) + optional time
                if not res and due_start + 2 <= len(tokens):
                    res = _try_date(due_start, due_start + 2)
                    if res and due_start + 2 < len(tokens) and _TIME_RE.match(tokens[due_start + 2]):
                        d2, _, _ = res
                        res = (d2, _normalise_time_str(tokens[due_start + 2]), 3)
                if res:
                    due, due_time, consumed = res
                    i = due_start + consumed
                    continue
            # date didn't resolve — fall through, "due" goes to desc
            desc.append(tok)
            i += 1
            continue

        # ── 3. threshold: scheduled / t DATE ─────────────────────────────
        if low in ("scheduled", "t") and i + 1 < len(tokens):
            res = _try_date_with_time(i + 1)
            # fallback: 2-token date + optional time
            if not res and i + 3 <= len(tokens):
                res = _try_date(i + 1, i + 3)
                if res and i + 3 < len(tokens) and _TIME_RE.match(tokens[i + 3]):
                    d2, _, _ = res
                    res = (d2, _normalise_time_str(tokens[i + 3]), 3)
            if res:
                threshold, threshold_time, consumed = res
                i = i + 1 + consumed
                continue

        # ── 4. recurrence ────────────────────────────────────────────────
        if low in _REC_WORDS:
            rec = _REC_WORDS[low]
            i += 1
            continue

        # ── 5. multi-token date (no keyword): "next/this" + week/month/weekday
        if low in ("next", "this") and i + 1 < len(tokens) and not due:
            nxt = tokens[i + 1].lower()
            combined = f"{low}_{nxt}"
            if combined in ("next_week", "this_week", "next_month", "this_month"):
                res = _try_date(i, i + 2)
                if res:
                    due, due_time, _ = res
                    i += 2
                    continue
            if nxt in _WEEKDAYS or nxt in _WEEKDAYS.values():
                # "next friday" / "this mon" → resolve as just the weekday
                res = _try_date(i + 1, i + 2)
                if res:
                    due, due_time, _ = res
                    i += 2
                    continue

        # ── 6. known project (+ prefix optional) ─────────────────────────
        cleaned = tok.lstrip("+")
        if cleaned.lower() in known_proj and cleaned:
            proj_found.append(cleaned)
            i += 1
            continue

        # ── 7. known context (@ prefix optional) ─────────────────────────
        cleaned = tok.lstrip("@")
        if cleaned.lower() in known_ctx and cleaned:
            ctx_found.append(cleaned)
            i += 1
            continue

        # ── 8. implicit trailing date (single token, no prep before) ────
        if (i == len(tokens) - 1 and not due
                and _is_date_token(tok)):
            prev_ok = (i == 0 or not _is_prep(tokens[i - 1]))
            if prev_ok:
                res = _try_date(i, i + 1)
                if res:
                    due, due_time, _ = res
                    i += 1
                    continue

        # ── 9. description ───────────────────────────────────────────────
        desc.append(tok)
        i += 1

    # ── connector sweep on description ───────────────────────────────────────
    cleaned_desc = []
    j = 0
    while j < len(desc):
        if (j + 1 < len(desc)
                and desc[j].lower() in _CONNECTOR_WORDS
                and desc[j + 1].lower() in _CONNECTOR_WORDS):
            j += 2
        else:
            cleaned_desc.append(desc[j])
            j += 1

    result = {}
    if priority:
        result["priority"] = priority
    if due:
        result["due"] = due
    if due_time:
        result["due_time"] = due_time
    if threshold:
        result["threshold"] = threshold
    if threshold_time:
        result["threshold_time"] = threshold_time
    if rec:
        result["rec"] = rec
    if proj_found:
        result["projects"] = proj_found
    if ctx_found:
        result["contexts"] = ctx_found
    if cleaned_desc:
        result["description_parts"] = cleaned_desc
    return result


def _normalise_time_str(s):
    """Normalise a time string like '3pm' or '3:30PM' to 'HH:MM' 24h."""
    m = re.match(r'^(\d{1,2})(?::(\d{2}))?\s*([AaPp][Mm])?$', s)
    if not m:
        return s
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    ampm = m.group(3)
    if ampm:
        ampm = ampm.lower()
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
    return f"{hour:02d}:{minute:02d}"


def preprocess_todo_text(text, projects=None, contexts=None):
    """Preprocess a raw todo.txt input string.

    When projects/contexts are provided, first scrapes free-text for priority,
    due/threshold dates, recurrence, known projects/contexts, and implicit
    trailing dates.  Then converts pri:x → (X) and resolves natural-language
    dates in due:/t:.  Handles two-token patterns like ``due:tomorrow 3pm``
    by combining them.
    """
    text = text.strip()

    # ── step 0a: hoist an explicit (X)/pri:X token to the front ──────────
    text, _explicit_priority = _extract_priority(text)

    # ── step 0: scrape free-text when project/context lists available ────
    if projects or contexts:
        scraped = scrape_todo_text(text, projects=projects, contexts=contexts)
        if scraped:
            parts = []
            if scraped.get("priority"):
                parts.append(f"({scraped['priority']})")
            desc_parts = scraped.get("description_parts", [])
            parts.extend(desc_parts)
            for p in scraped.get("projects", []):
                parts.append(f"+{p}")
            for c in scraped.get("contexts", []):
                parts.append(f"@{c}")
            if scraped.get("due"):
                due_str = f"due:{scraped['due']}"
                if scraped.get("due_time"):
                    due_str += f" {scraped['due_time']}"
                parts.append(due_str)
            if scraped.get("threshold"):
                t_str = f"t:{scraped['threshold']}"
                if scraped.get("threshold_time"):
                    t_str += f" {scraped['threshold_time']}"
                parts.append(t_str)
            if scraped.get("rec"):
                parts.append(f"rec:{scraped['rec']}")
            text = " ".join(parts).strip()
            if not text:
                return text

    # pri:x → (X)
    m = re.match(r'^pri:([a-zA-Z])\s+', text)
    if m:
        text = f"({m.group(1).upper()}) {text[m.end():]}"

    # resolve due: and t: dates
    _TIME_RE = re.compile(
        r'^(\d{1,2}:\d{2}(?:\s*[AaPp][Mm])?|\d{1,2}\s*[AaPp][Mm])$'
    )

    def _resolve_token(tok, next_tok=None):
        low = tok.lower()
        if low.startswith("due:"):
            val = tok[4:]
            combined = val
            if next_tok and _TIME_RE.match(next_tok):
                combined = f"{val} {next_tok}"
            try:
                d, tm = resolve_todo_date(combined)
                if tm:
                    return [f"due:{d.isoformat()}", f"due_time:{tm}"], True
                return [f"due:{d.isoformat()}"], False
            except TodoParseError:
                return [tok], False
        elif low.startswith("t:"):
            val = tok[2:]
            combined = val
            if next_tok and _TIME_RE.match(next_tok):
                combined = f"{val} {next_tok}"
            try:
                d, tm = resolve_todo_date(combined)
                if tm:
                    return [f"t:{d.isoformat()}", f"t_time:{tm}"], True
                return [f"t:{d.isoformat()}"], False
            except TodoParseError:
                return [tok], False
        elif low.startswith("rec:"):
            val = tok[4:]
            _REC_WORDS = {
                "daily": "1d", "weekly": "1w", "monthly": "1m", "yearly": "1y",
                "day": "1d", "week": "1w", "month": "1m", "year": "1y",
                "biweekly": "2w", "bimonthly": "2m", "quarterly": "3m",
            }
            mapped = _REC_WORDS.get(val.lower())
            if mapped:
                return [f"rec:{mapped}"], False
            return [tok], False
        return [tok], False

    tokens = text.split()
    resolved = []
    i = 0
    while i < len(tokens):
        result, consumed = _resolve_token(tokens[i], tokens[i+1] if i+1 < len(tokens) else None)
        resolved.extend(result)
        if consumed:
            i += 2
        else:
            i += 1
    return " ".join(resolved)

# ── notify helper ───────────────────────────────────────────────────────────

def get_due_todos(todos, lookahead_days=1):
    """Return todos that are due today or earlier, respecting threshold.

    When due_time is set, compares against datetime.now() for precision.
    When no time is set, uses date-only comparison (due <= today + lookahead).
    A todo surfaces if:
      - due is set and due <= today + lookahead (with time precision when set)
      - threshold is None or threshold+time <= now
      - done is False
    """
    now = dt.datetime.now()
    today = now.date()
    cutoff_date = today + dt.timedelta(days=lookahead_days)
    result = []
    for t in todos:
        if t.done:
            continue
        if t.due is None:
            continue
        # date-only tasks: simple date comparison
        if t.due_time:
            due_dt = dt.datetime.combine(t.due, dt.time.fromisoformat(t.due_time))
            if due_dt > now + dt.timedelta(days=lookahead_days):
                continue
        else:
            if t.due > cutoff_date:
                continue
        if t.threshold is not None:
            if t.threshold_time:
                threshold_dt = dt.datetime.combine(t.threshold, dt.time.fromisoformat(t.threshold_time))
            else:
                threshold_dt = dt.datetime.combine(t.threshold, dt.time.min)
            if threshold_dt > now:
                continue
        result.append(t)
    result.sort(key=lambda t: (t.due, t.due_time or "99:99"))
    return result

# ── CLI entry point ─────────────────────────────────────────────────────────

def _cli_main():
    """Minimal CLI for standalone testing."""
    if len(sys.argv) < 2:
        todos, _ = load_todos(TODO_PATH)
        open_t = [t for t in todos if not t.done]
        for t in open_t:
            pri = f"({t.priority}) " if t.priority else ""
            due = f" due:{t.due.isoformat()} due_time:{t.due_time}" if t.due and t.due_time else (f" due:{t.due.isoformat()}" if t.due else "")
            proj = " ".join(t.projects)
            ctx = " ".join(t.contexts)
            meta = " ".join(filter(None, [proj, ctx, due]))
            print(f"  {t.line_no:>3}. {pri}{t.description} {meta}".rstrip())
        print(f"\n  {len(open_t)} open, {len(todos) - len(open_t)} done")
        return

    cmd = sys.argv[1]

    if cmd == "add" and len(sys.argv) > 2:
        text = " ".join(sys.argv[2:])
        text = preprocess_todo_text(text)
        t = add_todo(TODO_PATH, text)
        print(f"Added: {format_line(t)}")

    elif cmd == "done" and len(sys.argv) > 2:
        line_no = int(sys.argv[2])
        todos, _ = load_todos(TODO_PATH)
        target = [t for t in todos if t.line_no == line_no]
        if target:
            complete_todo(target[0])
            print(f"Completed line {line_no}")
        else:
            print(f"Line {line_no} not found")

    elif cmd == "list":
        todos, _ = load_todos(TODO_PATH)
        done, _ = load_todos(DONE_PATH)
        open_t = [t for t in todos if not t.done]
        for t in open_t:
            pri = f"({t.priority}) " if t.priority else ""
            due = f" due:{t.due.isoformat()} due_time:{t.due_time}" if t.due and t.due_time else (f" due:{t.due.isoformat()}" if t.due else "")
            print(f"  {t.line_no:>3}. {pri}{t.description}{due}")
        print(f"\n  {len(open_t)} open, {len(done)} done")

    else:
        print("Usage: ptos_todo.py [add \"text\" | done N | list]")

if __name__ == "__main__":
    _cli_main()
