from itertools import groupby
from pathlib import Path

from great_outdoors.collectors.state import usedirect
from great_outdoors.names import STATES

STATE_NAMES = {code: name.title() for name, code in STATES.items()}


def title(provider_id, name):
    system = usedirect.SYSTEMS.get(provider_id.removeprefix("usedirect:"))
    return system["title"] if system and provider_id.startswith("usedirect:") else name


def park_rows(conn):
    return conn.execute(
        "SELECT f.state, f.provider_id, pr.name AS provider, pr.booking_url, p.name AS park, f.name, f.url"
        " FROM facilities f JOIN providers pr ON pr.id = f.provider_id LEFT JOIN places p ON p.id = f.place_id"
        " WHERE f.provider_id != 'recgov' AND f.active = 1 AND f.kind = 'campground'"
        " AND COALESCE(f.overnight, 1) = 1 AND f.state IS NOT NULL"
        " ORDER BY f.state, pr.name, p.name, f.name"
    ).fetchall()


def page(code, rows):
    lines = [f"# {STATE_NAMES[code]} state parks", ""]
    for (provider_id, provider, site), in_system in groupby(
        rows, lambda r: (r["provider_id"], r["provider"], r["booking_url"])
    ):
        lines += [f"## [{title(provider_id, provider)}]({site})", "", "| Park | Campgrounds |", "|---|---|"]
        for park, camps in groupby(in_system, lambda r: r["park"] or r["name"]):
            links = ", ".join(f"[{'book' if c['name'] == park else c['name']}]({c['url']})" for c in camps)
            lines.append(f"| {park} | {links} |")
        lines.append("")
    return "\n".join(lines)


def file_name(code):
    return STATE_NAMES[code].lower().replace(" ", "-") + ".md"


def write(conn, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = {}
    for code, rows in groupby(park_rows(conn), lambda r: r["state"]):
        rows = list(rows)
        (folder / file_name(code)).write_text(page(code, rows))
        written[code] = len({(r["provider_id"], r["park"] or r["name"]) for r in rows})
    return written
