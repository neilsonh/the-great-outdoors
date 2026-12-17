import re

NOT_CAMPING = re.compile(
    r"\b(picnic\w*|pavilions?|day[- ]?use|parking|meeting|banquet|weddings?|amphitheat\w*|track chairs?"
    r"|field trips?|birthday|tours?|tickets?|community (room|center|building)|rental halls?|day passe?s?)\b",
    re.I,
)
PERMIT_NAME = r"\m(permit|permits)\M"
LISTED_AS = f"CASE WHEN f.kind = 'permit' OR f.name ~* '{PERMIT_NAME}' THEN 'permit' ELSE f.kind END"
NEVER_CAMPING = re.compile(r"\b(picnic\w*|pavilions?|storage)\b", re.I)
SHELTER = re.compile(r"\bshelters?\b(?! loop)", re.I)
OVERNIGHT = re.compile(r"\b(overnight|camp\w*|cabins?|yurts?|lean-?tos?|cottages?|lodg\w*)\b", re.I)


def never_camping(name):
    return bool(NEVER_CAMPING.search(name or "")) and not OVERNIGHT.search(name or "")


def wanted(name):
    name = name or ""
    if NEVER_CAMPING.search(name):
        return False
    return not (NOT_CAMPING.search(name) or SHELTER.search(name)) or bool(OVERNIGHT.search(name))


def unwanted(conn):
    rows = conn.execute(
        "SELECT id, provider_id, name, overnight FROM facilities WHERE tier != 'off' AND kind = 'campground'"
        " AND id NOT IN (SELECT facility_id FROM watches WHERE active = 1)"
    ).fetchall()
    return [r for r in rows if never_camping(r["name"]) or (r["overnight"] != 1 and not wanted(r["name"]))]


def switch_off_unwanted(conn):
    off = unwanted(conn)
    conn.executemany("UPDATE facilities SET tier='off' WHERE id=?", [(r["id"],) for r in off])
    return len(off)
