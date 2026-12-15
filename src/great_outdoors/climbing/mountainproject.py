import html
import math
import random
import re
import time
import uuid
from collections import defaultdict

from great_outdoors.core import db, pg
from great_outdoors.core.config import DATA
from great_outdoors.core.fetch import Blocked, fetch, group_lock

SOURCE = "mountainproject"
SITE = "https://www.mountainproject.com"
INDEX = SITE + "/sitemap.xml"
GAP_SECONDS = (60.0, 75.0)
LAST_REQUEST = DATA / "mountainproject.last"
INDEX_REFRESH_DAYS = 30
NEAR_CAMPGROUND_MILES = 10
CELL_DEGREES = 0.2
PAGE_HEADERS = {"Accept": "text/html,application/xhtml+xml"}
ROUTE_SITEMAP = re.compile(r"<loc>\s*(https://www\.mountainproject\.com/sitemap-routes-\d+\.xml)\s*</loc>")
ROUTE_URL = re.compile(r"<loc>\s*(https://www\.mountainproject\.com/route/(\d+)/[^<\s]*)\s*</loc>")
TYPE = re.compile(r"Type:\s*(.*?)\s*(?:GPS:|FA:|Page Views:|Shared By:|$)")
PITCHES = re.compile(r"(\d+)\s+pitch", re.I)
LENGTH = re.compile(r"([\d,]+)\s*ft\b")
GPS = re.compile(r"GPS:\s*(-?\d+\.\d+),\s*(-?\d+\.\d+)")
STARS = re.compile(r"Avg:\s*([\d.]+)\s+from\s+([\d,]+)\s+votes?")
VIEW = """
CREATE OR REPLACE VIEW public.climbs AS
SELECT c.climb_id, c.name, c.grade_yds, c.grade_vscale, c.grade_french, c.types, c.state, c.region, c.area, c.crag,
       c.first_ascent, c.safety,
       COALESCE(c.length_m, ROUND(m.length_ft * 0.3048)::integer) AS length_m,
       m.pitches, c.bolts, m.stars, m.votes,
       COALESCE(m.lat, c.lat) AS lat, COALESCE(m.lon, c.lon) AS lon,
       CASE WHEN m.lat IS NOT NULL THEN 'mountainproject' ELSE 'openbeta' END AS point_from,
       m.mp_id, m.fetched_at AS mp_read_at,
       ST_SetSRID(ST_MakePoint(COALESCE(m.lon, c.lon), COALESCE(m.lat, c.lat)), 4326) AS geom
FROM src_openbeta.climbs c
LEFT JOIN src_mountainproject.routes m ON m.climb_id = c.climb_id
"""


def climb_id(mp_id):
    return uuid.uuid5(uuid.UUID(int=0), str(mp_id))


def text_of(page):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(page))).strip()


def number(s):
    return int(s.replace(",", ""))


def parse_route(page):
    text = text_of(page)
    kind = TYPE.search(text)
    kind = kind.group(1) if kind else ""
    pitches, length, gps, stars = PITCHES.search(kind), LENGTH.search(kind), GPS.search(text), STARS.search(text)
    return {
        "length_ft": number(length.group(1)) if length else None,
        "pitches": int(pitches.group(1)) if pitches else None,
        "lat": float(gps.group(1)) if gps else None,
        "lon": float(gps.group(2)) if gps else None,
        "stars": float(stars.group(1)) if stars else None,
        "votes": number(stars.group(2)) if stars else None,
    }


def route_sitemaps(index):
    return ROUTE_SITEMAP.findall(index)


def routes_in(sitemap):
    return [(int(mp_id), url) for url, mp_id in ROUTE_URL.findall(sitemap)]


def miles(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def cell(point):
    return (math.floor(point[0] / CELL_DEGREES), math.floor(point[1] / CELL_DEGREES))


def campground_grid(points):
    grid = defaultdict(list)
    for p in points:
        grid[cell(p)].append(p)
    return grid


def near_campground(point, grid):
    r, c = cell(point)
    return any(
        miles(point, p) <= NEAR_CAMPGROUND_MILES
        for dr in (-1, 0, 1)
        for dc in (-1, 0, 1)
        for p in grid.get((r + dr, c + dc), ())
    )


def campground_points(pacing):
    return [
        (r[0], r[1])
        for r in pacing.execute(
            "SELECT lat, lon FROM facilities WHERE active=1 AND lat IS NOT NULL AND lon IS NOT NULL"
        )
    ]


def ensure_view(conn):
    ready = conn.execute(
        "SELECT to_regclass('src_openbeta.climbs') IS NOT NULL AND to_regclass('src_mountainproject.routes') IS NOT NULL"
    ).fetchone()[0]
    if ready:
        conn.execute(VIEW)
        conn.commit()
    return ready


def list_routes(conn, sitemap, grid):
    known = {
        str(r[0]): (r[1], r[2])
        for r in conn.execute(
            "SELECT climb_id, lat, lon FROM src_openbeta.climbs WHERE climb_id = ANY(%s)",
            ([climb_id(mp_id) for mp_id, _ in routes_in(sitemap)],),
        )
    }
    rows = []
    for mp_id, url in routes_in(sitemap):
        point = known.get(str(climb_id(mp_id)))
        if point:
            rows.append((mp_id, climb_id(mp_id), url, 1 if near_campground(point, grid) else 2))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO src_mountainproject.routes (mp_id, climb_id, url, priority) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT (mp_id) DO UPDATE SET url = excluded.url",
            rows,
        )
    return len(rows)


def wait_turn(deadline, last_file=LAST_REQUEST, clock=time.time, sleep=time.sleep, rng=random):
    try:
        last = float(last_file.read_text())
    except (OSError, ValueError):
        last = 0.0
    ready_at = last + rng.uniform(*GAP_SECONDS)
    if ready_at > deadline:
        return False
    if ready_at > clock():
        sleep(ready_at - clock())
    last_file.write_text(str(clock()))
    return True


def next_task(conn):
    stale = conn.execute(
        "SELECT NOT EXISTS (SELECT 1 FROM src_mountainproject.sitemaps)"
        " OR (SELECT MAX(fetched_at) FROM src_mountainproject.sitemaps) < now() - make_interval(days => %s)",
        (INDEX_REFRESH_DAYS,),
    ).fetchone()[0]
    if stale:
        return "index", INDEX
    row = conn.execute("SELECT url FROM src_mountainproject.sitemaps WHERE fetched_at IS NULL ORDER BY url LIMIT 1")
    row = row.fetchone()
    if row:
        return "sitemap", row[0]
    row = conn.execute(
        "SELECT mp_id, url FROM src_mountainproject.routes WHERE fetched_at IS NULL ORDER BY priority, mp_id LIMIT 1"
    ).fetchone()
    return ("route", row) if row else (None, None)


def step(conn, pacing, kind, target, grid):
    url = target[1] if kind == "route" else target
    try:
        page = fetch(pacing, SOURCE, url, delay=(0, 0), headers=PAGE_HEADERS)
    except IOError as e:
        if kind != "route":
            raise
        status = "gone" if " 404 " in str(e) or " 410 " in str(e) else f"error: {e}"[:200]
        conn.execute(
            "UPDATE src_mountainproject.routes SET fetched_at=now(), status=%s WHERE mp_id=%s", (status, target[0])
        )
        conn.commit()
        return status
    if kind == "index":
        urls = route_sitemaps(page)
        if not urls:
            raise IOError(f"{SOURCE}: layout changed: no route sitemaps in the index")
        conn.execute("DELETE FROM src_mountainproject.sitemaps")
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO src_mountainproject.sitemaps (url) VALUES (%s)", [(u,) for u in urls])
        conn.commit()
        return f"index: {len(urls)} route sitemaps"
    if kind == "sitemap":
        found = list_routes(conn, page, grid)
        conn.execute("UPDATE src_mountainproject.sitemaps SET fetched_at=now() WHERE url=%s", (target,))
        conn.commit()
        return f"sitemap: {found} routes matched"
    facts = parse_route(page)
    conn.execute(
        "UPDATE src_mountainproject.routes SET fetched_at=now(), status='read', length_ft=%s, pitches=%s,"
        " lat=%s, lon=%s, stars=%s, votes=%s WHERE mp_id=%s",
        (facts["length_ft"], facts["pitches"], facts["lat"], facts["lon"], facts["stars"], facts["votes"], target[0]),
    )
    conn.commit()
    return "route read"


def run(seconds, log=print):
    deadline = time.time() + seconds
    lock = group_lock(SOURCE)
    if not lock:
        log(f"{SOURCE}: previous run still going; skipping")
        return {}
    pacing = db.connect()
    done = defaultdict(int)
    try:
        with pg.connect() as conn:
            pg.migrate(conn)
            ensure_view(conn)
            grid = campground_grid(campground_points(pacing))
            while True:
                kind, target = next_task(conn)
                if not kind or not wait_turn(deadline):
                    break
                try:
                    done[step(conn, pacing, kind, target, grid).split(":")[0]] += 1
                except (Blocked, IOError) as e:
                    log(f"{SOURCE} stopped: {e}")
                    break
            if done.get("route read"):
                from great_outdoors.climbing import refine

                refine.build(conn, lambda line: None)
    finally:
        pacing.close()
        lock.close()
    log(f"{SOURCE}: {dict(done) or 'nothing to do'}")
    return dict(done)
