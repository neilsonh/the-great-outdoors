import csv
import io
import statistics
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path

KEEP_INVENTORY = {"CAMPING", "PERMIT"}


def load(conn, zip_path):
    zip_path = Path(zip_path)
    ids = {r["ext_id"]: r["id"] for r in conn.execute("SELECT id, ext_id FROM facilities WHERE provider_id='recgov'")}
    with zipfile.ZipFile(zip_path) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        with zf.open(name) as f:
            groups, skipped = aggregate(
                csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", errors="replace")), ids
            )
    conn.execute("DELETE FROM history_monthly WHERE source_file=?", (zip_path.name,))
    conn.executemany(
        "INSERT INTO history_monthly (facility_id, month, reservations, nights, median_lead_days,"
        " source_file) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (fid, month, g["n"], g["nights"], int(statistics.median(g["lead"])) if g["lead"] else None, zip_path.name)
            for (fid, month), g in groups.items()
        ],
    )
    conn.commit()
    return {"facility_months": len(groups), "reservations": sum(g["n"] for g in groups.values()), "skipped": skipped}


def aggregate(records, ids):
    groups = defaultdict(lambda: {"n": 0, "nights": 0, "lead": []})
    skipped = 0
    for r in records:
        fid = ids.get(r.get("facilityid") or "")
        start = parse_day(r.get("startdate"))
        if fid is None or start is None or (r.get("inventorytype") or "").upper() not in KEEP_INVENTORY:
            skipped += 1
            continue
        g = groups[(fid, start.strftime("%Y-%m"))]
        g["n"] += 1
        g["nights"] += to_int(r.get("nights"))
        ordered = parse_day(r.get("orderdate"))
        if ordered and ordered <= start:
            g["lead"].append((start - ordered).days)
    return groups, skipped


def parse_day(value):
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def to_int(value):
    try:
        return max(int(float(value)), 0)
    except (TypeError, ValueError):
        return 0
