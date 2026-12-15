import json
from datetime import date
from pathlib import Path

from great_outdoors.core.db import apply_snapshot, connect, save_night_counts, upsert_provider

AT = "2026-12-08T12:00:00Z"


TODAY = date(2026, 12, 8)


def camp_payload(statuses):
    sites = {}
    for site_id, nights in statuses.items():
        sites[site_id] = {
            "campsite_id": site_id,
            "site": f"A{site_id}",
            "loop": "Loop A",
            "campsite_type": "STANDARD",
            "availabilities": {f"{n}T00:00:00Z": s for n, s in nights.items()},
            "quantities": {f"{n}T00:00:00Z": 1 for n in nights},
        }
    return json.dumps({"campsites": sites, "count": len(sites)})


def put(conn, fid, nights, at=AT, last=None):
    apply_snapshot(conn, fid, nights, at, last)
    save_night_counts(conn, fid, nights, at)


def setup_db(path=":memory:"):
    conn = connect(path)
    upsert_provider(conn, "recgov", "Recreation.gov", "recgov")
    upsert_provider(conn, "usedirect:X", "X", "usedirect", "https://x.test/")
    return conn


def ra_row(site_id, label, loop, letters):
    cells = "".join(f"<div class='td status {c}'>x</div>" for c in letters)
    return (
        f"<div class='br'><div class='td sn'><div class='siteListLabel'><a href='/camping/x?siteId={site_id}&amp;a=1'>"
        f"{label}</a></div></div><div class='td loopName' title='{loop}'>L</div>{cells}</div>"
    )


def ra_calendar(start_day, total, rows):
    return f"<span id='resulttotal_dr_top'>{total}</span><div id='day01date'>{start_day}</div>" + "".join(rows)


FIXTURES = Path(__file__).resolve().parent / "fixtures"
