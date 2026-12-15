from datetime import date, timedelta

from great_outdoors.core.db import now

DEFAULT_DAYS = 90
DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def cli(conn, args):
    if args.action == "list":
        for r in list_watches(conn):
            print(
                f"#{r['id']} {'on ' if r['active'] else 'off'} {r['provider_id']}:{r['ext_id']} {r['name']}"
                f" {r['start_night'] or 'now'}..{r['end_night'] or 'open'} nights>={r['min_nights']}"
                f"{' weekends' if r['weekends_only'] else ''}{' nights=' + r['days'] if r['days'] else ''} {r['note'] or ''}"
            )
        return 0
    if args.action == "stop":
        for wid in args.args:
            stop(conn, int(wid))
        return 0
    if len(args.args) != 2:
        raise SystemExit(
            "usage: great-outdoors watch add <provider_id> <ext_id> [--start --end --nights --weekends --days --note]"
        )
    try:
        wid = add(conn, find(conn, *args.args), args.start, args.end, args.nights, args.weekends, args.note, args.days)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    print(f"watch #{wid} added")
    return 0


def find(conn, provider_id, ext_id):
    row = conn.execute(
        "SELECT id FROM facilities WHERE provider_id=? AND ext_id=?", (provider_id, str(ext_id))
    ).fetchone()
    if not row:
        raise ValueError(f"no facility {provider_id}:{ext_id}; run `great-outdoors inventory` first or check the id")
    return row["id"]


def add(conn, facility_id, start=None, end=None, nights=1, weekends=False, note=None, days=None):
    if not conn.execute("SELECT 1 FROM facilities WHERE id=?", (facility_id,)).fetchone():
        raise ValueError("That campground is not in the database.")
    days = parse_days(days)
    if not end:
        end = (date.fromisoformat(start or date.today().isoformat()) + timedelta(days=DEFAULT_DAYS)).isoformat()
    cur = conn.execute(
        "INSERT INTO watches (facility_id, start_night, end_night, min_nights, weekends_only, note,"
        " created_at, days) VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (facility_id, start, end, nights, int(bool(weekends)), note, now(), days),
    )
    watch_id = cur.fetchone()[0]
    conn.commit()
    return watch_id


def parse_days(value):
    if not value:
        return None
    items = value.split(",") if isinstance(value, str) else value
    out = set()
    for item in items:
        item = str(item).strip().lower()[:3]
        if item.isdigit() and 0 <= int(item) <= 6:
            out.add(int(item))
        elif item in DAY_NAMES:
            out.add(DAY_NAMES.index(item))
        elif item:
            raise ValueError(f"Unknown night: {item}")
    return ",".join(map(str, sorted(out))) if out and len(out) < 7 else None


def stop(conn, wid):
    row = conn.execute("SELECT facility_id FROM watches WHERE id=?", (wid,)).fetchone()
    conn.execute("UPDATE watches SET active=0 WHERE id=?", (wid,))
    if row and not conn.execute("SELECT 1 FROM watches WHERE facility_id=? AND active=1", (row[0],)).fetchone():
        conn.execute("DELETE FROM availability WHERE unit_id IN (SELECT id FROM units WHERE facility_id=?)", (row[0],))
    conn.commit()


def list_watches(conn):
    return conn.execute(
        "SELECT w.*, f.provider_id, f.ext_id, f.name FROM watches w"
        " JOIN facilities f ON f.id = w.facility_id ORDER BY w.id"
    ).fetchall()
