import html
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from great_outdoors.core.config import DATA

OK, WARN, DOWN, IDLE = "ok", "warn", "down", "idle"
WORDS = {OK: "Working", WARN: "Needs a look", DOWN: "Failing", IDLE: "Not scheduled"}
ORDER = {DOWN: 0, WARN: 1, OK: 2, IDLE: 3}
PAGE = DATA / "status.html"
STALE_MINUTES = 15
REFRESH_SECONDS = 60
BACKUPS = DATA / "backups"
REFINE_LATE_HOURS = 30
BACKUP_LATE_HOURS = 30
CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")
BLOCKED = re.compile(r"\b(403|429)\b|captcha|challenge|forbidden|access denied|blocked", re.I)
REPEATED_RESTS = 3
OWN_BROWSER = "BrowserType.launch"
URL = re.compile(r"https?://([^/\s]+)\S*")
DETAIL_CHARS = 180


def tidy(text):
    text = URL.sub(r"\1", (text or "").split("Call log:")[0].split("<")[0])
    text = " ".join(text.split())
    return text if len(text) <= DETAIL_CHARS else text[: DETAIL_CHARS - 1].rstrip() + "…"


@dataclass
class Check:
    group: str
    name: str
    state: str
    summary: str
    last_good: datetime | None = None
    detail: str = ""
    via: str = ""
    running: bool = False
    next_at: datetime | None = None


def utc(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def hours_since(value, now):
    value = utc(value)
    return None if value is None else (now - value).total_seconds() / 3600


def ago(value, now):
    hours = hours_since(value, now)
    if hours is None:
        return "never"
    minutes = int(hours * 60)
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes} min ago"
    if hours < 48:
        return f"{int(hours)} h ago"
    return f"{int(hours // 24)} days ago"


def spaced(name):
    return CAMEL.sub(" ", name)


def by_age(name, group, seen, now, late_hours, summary, via="", every_hours=None):
    hours = hours_since(seen, now)
    if hours is None:
        return Check(group, name, DOWN, "never ran", None, via=via)
    state = DOWN if hours > late_hours else OK
    next_at = utc(seen) + timedelta(hours=every_hours) if every_hours else None
    detail = f"nothing new for {int(hours)} hours" if state == DOWN else ""
    return Check(group, name, state, summary, utc(seen), detail, via, next_at=next_at)


def system(conn, now, backups=BACKUPS):
    out = []
    row = conn.execute("SELECT MAX(finished_at) FROM builds").fetchone()
    stuck = conn.execute(
        "SELECT name FROM builds WHERE finished_at IS NULL AND started_at < now() - interval '3 hours'"
    ).fetchall()
    check = by_age(
        "Nightly rebuild of clean places", "System", row[0], now, REFINE_LATE_HOURS, "rebuilt", every_hours=24
    )
    if stuck:
        check.state, check.detail = WARN, "a build never finished: " + ", ".join(r[0] for r in stuck)
    out.append(check)
    dumps = sorted(Path(backups).glob("outdoors-*.dump")) if Path(backups).exists() else []
    newest = datetime.fromtimestamp(dumps[-1].stat().st_mtime, timezone.utc) if dumps else None
    out.append(
        by_age(
            "Database backup", "System", newest, now, BACKUP_LATE_HOURS, f"{len(dumps)} backups kept", every_hours=24
        )
    )
    return out


def paused(pause, now):
    until = utc(pause[0]) if pause and pause[0] else None
    if not until or until <= now:
        return None
    error, failures = pause[1] or "", pause[2] or 0
    minutes = max(1, int((until - now).total_seconds() // 60))
    back = f"back in {minutes} min" if minutes < 120 else f"back in {minutes // 60} h"
    if OWN_BROWSER in error:
        return DOWN, f"our own Chrome could not start, {back}", error, until
    if BLOCKED.search(error):
        return DOWN, f"blocked by the site, {back}", error, until
    if failures >= REPEATED_RESTS:
        return DOWN, f"no answer {failures} times in a row, {back}", error, until
    return WARN, f"resting after errors, {back}", error, until


def unreachable(error, now):
    return [Check("System", "Database", DOWN, "cannot connect", None, f"{type(error).__name__}: {error}")]


def counts(checks):
    return {state: sum(c.state == state for c in checks) for state in ORDER}


def sorted_groups(checks):
    groups = {}
    for c in checks:
        groups.setdefault(c.group, []).append(c)
    for rows in groups.values():
        rows.sort(key=lambda c: (ORDER[c.state], c.name.lower()))
    return sorted(groups.items(), key=lambda item: (min(ORDER[c.state] for c in item[1]), item[0]))


STYLE = """
:root { --bg: #f6f6f4; --panel: #ffffff; --ink: #1c1d1f; --muted: #5d6066; --line: #e2e2de;
  --ok: #1f7a4d; --warn: #9a5b00; --down: #b42318; --idle: #6b6f76; --radius: 8px; color-scheme: light dark; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #141517; --panel: #1c1d20; --ink: #ececea; --muted: #a2a5ab; --line: #2c2e32;
    --ok: #4cc38a; --warn: #f0a742; --down: #ff6b5e; --idle: #8b8f96; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
  font: 15px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif; }
main { max-width: 1100px; margin: 0 auto; padding: 32px 20px 64px; }
h1 { font-size: 22px; margin: 0 0 4px; letter-spacing: -0.01em; }
.meta { color: var(--muted); margin: 0 0 20px; }
.tally { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 28px; }
.tally span { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 6px 12px;
  font-variant-numeric: tabular-nums; }
.stale { border: 1px solid var(--down); color: var(--down); border-radius: var(--radius); padding: 10px 14px;
  margin-bottom: 20px; background: var(--panel); }
section { margin-bottom: 28px; }
h2 { font-size: 15px; margin: 0 0 8px; color: var(--muted); font-weight: 600; }
table { width: 100%; border-collapse: collapse; background: var(--panel); border: 1px solid var(--line);
  border-radius: var(--radius); overflow: hidden; }
td { padding: 9px 12px; border-top: 1px solid var(--line); vertical-align: top; }
tr:first-child td { border-top: 0; }
td.state { width: 150px; white-space: nowrap; font-weight: 600; }
td.state::before { content: ""; display: inline-block; width: 9px; height: 9px; border-radius: 50%;
  margin-right: 8px; background: currentColor; vertical-align: 1px; }
.ok { color: var(--ok); } .warn { color: var(--warn); } .down { color: var(--down); } .idle { color: var(--idle); }
td.name { width: 30%; } .via { display: block; color: var(--muted); font-size: 13px; }
td.when { width: 150px; white-space: nowrap; color: var(--muted); font-variant-numeric: tabular-nums; text-align: right; }
td.when b { display: block; color: var(--ink); font-weight: 600; }
td.when b.live { color: var(--ok); }
.detail { display: block; color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
@media (max-width: 640px) { td.state { width: auto; } td.name { width: auto; } td.when { display: none; } }
"""

SCRIPT = """
function tick() {
  for (const el of document.querySelectorAll("[data-next]")) {
    const m = Math.round((new Date(el.dataset.next) - Date.now()) / 60000);
    el.textContent = m <= 0 ? "Due now" : m < 60 ? "next in " + m + " min" :
      m < 2880 ? "next in " + Math.floor(m / 60) + " h" : "next in " + Math.floor(m / 1440) + " days";
  }
}
setInterval(tick, 15000);
const built = new Date(document.body.dataset.built);
const minutes = (Date.now() - built) / 60000;
if (minutes > %d) {
  const note = document.getElementById("stale");
  note.hidden = false;
  note.textContent = "This page was last rebuilt " + Math.round(minutes) +
    " minutes ago. The collectors rebuild it on every run, so they may all be stopped.";
}
"""


def activity(c, now):
    if c.running:
        return "<b class='live'>Running now</b>"
    if c.next_at is None:
        return ""
    if c.next_at <= now:
        return "<b>Due now</b>"
    return f"<b data-next='{c.next_at.isoformat()}'>next in {until(c.next_at, now)}</b>"


def until(when, now):
    minutes = max(1, int((when - now).total_seconds() // 60))
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 48 * 60:
        return f"{minutes // 60} h {minutes % 60} min" if minutes < 600 else f"{minutes // 60} h"
    return f"{minutes // 1440} days"


def render(checks, now):
    tally = counts(checks)
    parts = [
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        f"<meta http-equiv='refresh' content='{REFRESH_SECONDS}'>",
        "<title>The Great Outdoors: data status</title>",
        f"<style>{STYLE}</style></head>",
        f"<body data-built='{now.isoformat()}'><main>",
        "<h1>Data status</h1>",
        f"<p class='meta'>Built {now.astimezone().strftime('%a %b %-d, %-I:%M %p')} from what every collector "
        f"recorded. Reloads every minute.</p>",
        "<p class='stale' id='stale' hidden></p>",
        "<div class='tally'>"
        + "".join(f"<span class='{s}'>{tally[s]} {WORDS[s].lower()}</span>" for s in ORDER if tally[s])
        + "</div>",
    ]
    if not checks:
        parts.append("<p class='meta'>No sources to report yet. Run a collector or a load and this page fills in.</p>")
    for group, rows in sorted_groups(checks):
        parts.append(f"<section><h2>{html.escape(group)}</h2><table>")
        for c in rows:
            via = f"<span class='via'>{html.escape(c.via)}</span>" if c.via else ""
            detail = f"<span class='detail'>{html.escape(tidy(c.detail))}</span>" if c.detail else ""
            parts.append(
                f"<tr><td class='state {c.state}'>{WORDS[c.state]}</td>"
                f"<td class='name'>{html.escape(c.name)}{via}</td>"
                f"<td>{html.escape(c.summary)}{detail}</td>"
                f"<td class='when'>{activity(c, now)}<span title='last good read'>{ago(c.last_good, now)}</span></td></tr>"
            )
        parts.append("</table></section>")
    parts.append(f"</main><script>{SCRIPT % STALE_MINUTES}</script></body></html>")
    return "".join(parts)


def write(checks, now, path=PAGE):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}")
    temp.write_text(render(checks, now))
    os.replace(temp, path)
    path.with_suffix(".json").write_text(
        json.dumps([c.__dict__ for c in checks], indent=1, default=lambda v: v.isoformat())
    )
    return path
