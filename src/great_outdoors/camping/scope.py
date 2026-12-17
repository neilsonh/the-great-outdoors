import re

NOT_CAMPING = re.compile(
    r"\b(picnic\w*|pavilions?|day[- ]?use|parking|meeting|banquet|weddings?|amphitheat\w*|track chairs?"
    r"|field trips?|birthday|tours?|tickets?|community (room|center|building)|rental halls?|day passe?s?)\b",
    re.I,
)
PERMIT_NAME = r"\m(permit|permits)\M"
LISTED_AS = f"CASE WHEN f.kind = 'permit' OR f.name ~* '{PERMIT_NAME}' THEN 'permit' ELSE f.kind END"
OVERNIGHT = re.compile(r"\b(overnight|camp\w*|cabins?|yurts?|lean-?tos?|cottages?|lodg\w*)\b", re.I)


def wanted(name):
    return not NOT_CAMPING.search(name or "") or bool(OVERNIGHT.search(name or ""))


def unwanted(conn):
    rows = conn.execute(
        "SELECT id, provider_id, name FROM facilities WHERE tier != 'off' AND kind = 'campground'"
        " AND COALESCE(overnight, -1) != 1"
        " AND id NOT IN (SELECT facility_id FROM watches WHERE active = 1)"
    ).fetchall()
    return [r for r in rows if not wanted(r["name"])]


def switch_off_unwanted(conn):
    off = unwanted(conn)
    conn.executemany("UPDATE facilities SET tier='off' WHERE id=?", [(r["id"],) for r in off])
    return len(off)
