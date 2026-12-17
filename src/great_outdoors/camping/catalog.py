from itertools import groupby
from pathlib import Path

from great_outdoors.camping import states
from great_outdoors.camping.collectors.federal.recgov import HUNTING, VEHICLE
from great_outdoors.camping.collectors.state import usedirect
from great_outdoors.camping.scope import LISTED_AS
from great_outdoors.core.names import STATES

STATE_NAMES = {code: name.title() for name, code in STATES.items()}


def title(provider_id, name):
    system = usedirect.SYSTEMS.get(provider_id.removeprefix("usedirect:"))
    return system["name"] if system and provider_id.startswith("usedirect:") else name


def park_rows(conn):
    return conn.execute(
        "SELECT f.state, f.provider_id, pr.name AS provider, pr.booking_url, p.name AS park, f.name, f.url"
        " FROM facilities f JOIN providers pr ON pr.id = f.provider_id LEFT JOIN places p ON p.id = f.place_id"
        " WHERE f.provider_id != 'recgov' AND f.active = 1 AND f.tier != 'off'"
        f" AND {LISTED_AS} = 'campground'"
        " AND COALESCE(f.overnight, 1) = 1 AND f.state IS NOT NULL"
        " ORDER BY f.state NULLS FIRST, pr.name, p.name NULLS FIRST, f.name"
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


REPO = Path(__file__).resolve().parents[3]
PARKS = REPO / "parks"
PERMITS_PAGE = REPO / "docs" / "permits.md"


def permit_rows(conn):
    return conn.execute(
        "SELECT f.provider_id = 'recgov' AS federal, f.endpoint, f.state, p.name AS park, f.name, f.url"
        " FROM facilities f LEFT JOIN places p ON p.id = f.place_id"
        f" WHERE f.active = 1 AND f.tier != 'off' AND {LISTED_AS} = 'permit'"
        " ORDER BY f.state NULLS LAST, p.name NULLS FIRST, f.name"
    ).fetchall()


def permit_link(row):
    return f"[{row['name']}]({row['url']})" if row["url"] else row["name"]


def permit_table(rows):
    lines = ["| State | Permit |", "|---|---|"]
    return lines + [f"| {STATE_NAMES.get(r['state'], r['state'] or '')} | {permit_link(r)} |" for r in rows]


def permits_page(rows):
    hunting = [r for r in rows if r["endpoint"] == HUNTING]
    vehicle = [r for r in rows if r["endpoint"] == VEHICLE]
    federal = [r for r in rows if r["federal"] and r["endpoint"] not in (HUNTING, VEHICLE)]
    state = [r for r in rows if not r["federal"]]
    lines = ["# Permits", "", "## Federal permits", "", *permit_table(federal)]
    lines += ["", "## State permits", "", "| State | Park | Permit |", "|---|---|---|"]
    lines += [
        f"| {STATE_NAMES.get(r['state'], r['state'] or '')} | {r['park'] or ''} | {permit_link(r)} |" for r in state
    ]
    lines += ["", "## Hunting permits", "", *permit_table(hunting)]
    lines += ["", "## Vehicle permits", "", *permit_table(vehicle)]
    return "\n".join(lines) + "\n"


def write_permits_page(conn, path=PERMITS_PAGE):
    rows = permit_rows(conn)
    Path(path).write_text(permits_page(rows))
    return len(rows)


PLATFORM_NAMES = {
    "aspira": "Aspira",
    "baxter": "Own site",
    "brandt": "Brandt",
    "camis": "Camis",
    "inntopia": "Inntopia",
    "itinio": "Itinio",
    "maine": "Own site",
    "newjersey": "Own site",
    "reserveamerica": "ReserveAmerica",
    "southcarolina": "Own site",
    "usedirect": "UseDirect",
}
CAMPING_PAGE = REPO / "docs" / "camping.md"
TABLE_START = "| State | Booking site | Platform | Script |"
TABLE_END = "\n\n## "


def script_cell(system, prefix=""):
    if system["platform"] in states.PLATFORMS_WITHOUT_SCRIPT:
        return "not yet"
    if system.get("collect") is False:
        return "not collected"
    path = f"{prefix}src/great_outdoors/camping/collectors/state/{system['platform']}.py"
    return f"[`{system['platform']}.py`]({path})"


def state_table(root=REPO, prefix="../"):
    lines = [TABLE_START, "|---|---|---|---|"]
    for state in states.all_states():
        page = file_name(state["code"])
        exists = (Path(root) / "parks" / page).exists()
        name = f"[{state['name']}]({prefix}parks/{page})" if exists else state["name"]
        systems = state["systems"]
        sites = ", ".join(f"[{s['name']}]({s['site']})" for s in systems)
        platforms = ", ".join(dict.fromkeys(PLATFORM_NAMES[s["platform"]] for s in systems))
        scripts = ", ".join(dict.fromkeys(script_cell(s, prefix) for s in systems))
        files = f"[settings]({prefix}states/{state['file']})"
        lines.append(f"| {name} | {sites} | {platforms} | {scripts}, {files} |")
    return "\n".join(lines)


def write_camping_page(path=CAMPING_PAGE, root=REPO):
    text = Path(path).read_text()
    start = text.index(TABLE_START)
    end = text.index(TABLE_END, start)
    Path(path).write_text(text[:start] + state_table(root) + text[end:])
