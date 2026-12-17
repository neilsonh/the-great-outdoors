import fcntl
import gzip
import hashlib
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from great_outdoors.core import net
from great_outdoors.core.config import DATA
from great_outdoors.core.db import now, stamp

BLOCK_CODES = {401, 403, 429}
PAUSE_MINUTES, MAX_PAUSE_MINUTES = 15, 120
DELAY = (2.0, 4.0)
SHARED_BACKEND_DELAY = (6.0, 10.0)
HUMAN_PACE_DELAY = (4.0, 7.0)
JSON_HEADERS = {"Accept": "application/json, text/plain, */*"}


class Blocked(Exception):
    pass


class Unreadable(IOError):
    def __init__(self, message, page):
        super().__init__(message)
        self.page = page


OutOfTime = net.OutOfTime
set_deadline = net.set_deadline


SHARED_BACKEND = {"colorado": "aspira"}


def group(source):
    prefix = source.split(":")[0]
    return SHARED_BACKEND.get(prefix, prefix)


def group_lock(source, folder=None):
    folder = Path(folder) if folder else DATA
    folder.mkdir(parents=True, exist_ok=True)
    f = open(folder / f"{group(source)}.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    return f


def wait_for_group(source, seconds, folder=None, every=2):
    until = time.monotonic() + seconds
    while True:
        lock = group_lock(source, folder)
        if lock or time.monotonic() >= until:
            return lock
        time.sleep(every)


def pause_key(source, watch=False):
    return group(source) + (":watch" if watch else "")


def paused_until(conn, source, watch=False):
    keys = [pause_key(source, True)] + ([] if watch else [pause_key(source)])
    rows = conn.execute(
        f"SELECT MAX(paused_until) FROM source_state WHERE source IN ({','.join('?' * len(keys))})"
        " AND paused_until > ?",
        (*keys, now()),
    ).fetchone()
    return rows[0]


def fetch(
    conn, source, url, body=None, delay=DELAY, browser=False, watch=False, forms=None, action=None, headers=JSON_HEADERS
):
    if paused_until(conn, source, watch):
        raise Blocked(f"{pause_key(source, watch)}: paused")
    if net.wait(delay) is None:
        raise OutOfTime(source)
    if action:
        try:
            pages = net.browse(url, lambda page: action(page, delay), profile=group(source))
        except (ImportError, TypeError, AttributeError):
            raise
        except Exception as e:
            raise IOError(f"{source}: {type(e).__name__} in Chrome on {url}: {e}") from e
        return [check(conn, source, url, 200, page.encode("utf-8"), watch) for page in pages]
    if forms:
        form_id, field_sets = forms
        replies = net.submit_form(url, form_id, field_sets, profile=group(source), delay=delay)
        return [check(conn, source, url, status, data, watch) for status, data in replies]
    status, data = net.request(url, body, headers=None if browser else headers, browser=browser, profile=group(source))
    return check(conn, source, url, status, data, watch)


def check(conn, source, url, status, data, watch):
    text = data.decode("utf-8", "replace")
    if status in BLOCK_CODES or (status and net.looks_challenged(text)):
        record_block(conn, pause_key(source), f"HTTP {status} on {url}")
        if watch:
            record_block(conn, pause_key(source, True), f"HTTP {status} on {url}")
        raise Blocked(f"{source}: HTTP {status}")
    if status != 200:
        raise IOError(f"{source}: HTTP {status} on {url}: {text[:200]}")
    record_success(conn, pause_key(source, watch))
    return text


def digest(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def archive(source, name, text):
    at = datetime.now(timezone.utc)
    folder = DATA / "raw" / source.replace(":", "_") / at.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    ext = "json" if text.lstrip()[:1] in ("{", "[") else "html"
    path = folder / f"{name}_{at.strftime('%H%M%S')}.{ext}.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write(text)
    return path


def record_success(conn, source):
    row = conn.execute("SELECT failures, paused_until FROM source_state WHERE source=?", (source,)).fetchone()
    if not row or (not row["failures"] and not row["paused_until"]):
        return
    conn.execute(
        "UPDATE source_state SET failures=GREATEST(failures - 1, 0), paused_until=NULL WHERE source=?", (source,)
    )
    conn.commit()


def record_block(conn, source, error, minutes=None):
    row = conn.execute("SELECT failures FROM source_state WHERE source=?", (source,)).fetchone()
    failures = (row["failures"] if row else 0) + 1
    minutes = minutes or min(PAUSE_MINUTES * 2 ** (failures - 1), MAX_PAUSE_MINUTES)
    until = stamp(datetime.now(timezone.utc) + timedelta(minutes=minutes))
    conn.execute(
        "INSERT INTO source_state (source, paused_until, failures, last_error) VALUES (?, ?, ?, ?)"
        " ON CONFLICT(source) DO UPDATE SET paused_until=excluded.paused_until,"
        " failures=excluded.failures, last_error=excluded.last_error",
        (source, until, failures, error),
    )
    conn.commit()


def reuse(conn, source, url, body, fetcher, seconds, now=None):
    now = time.time() if now is None else now
    kept = conn.recall(url, body, seconds, now)
    if kept is not None:
        return kept, False
    text = fetcher(conn, source, url, body)
    conn.remember(url, body, text, now)
    return text, True
