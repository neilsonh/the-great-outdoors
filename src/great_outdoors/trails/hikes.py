import heapq
import json
import math
from collections import defaultdict
from statistics import median

WALKED = {"path", "footway", "steps", "bridleway", "cycleway", "track", "pedestrian", "crossing"}
DRIVEN = {
    "motorway",
    "trunk",
    "primary",
    "secondary",
    "tertiary",
    "unclassified",
    "residential",
    "service",
    "living_street",
    "track",
}
CLOSED = {"no", "private"}
METERS_PER_DEGREE = 111195
CELL = 0.002
ROAD_REACHES_M = 100
PATH_REACHES_M = 60
SAME_PLACE_M = 60
SIGHT_M = 40
SHORTEST_TRAIL_M = 240
LONGEST_APPROACH_M = 13000
ONE_WAY_FROM_M = 8000
END_M = 100
STARTS_TRIED = 3
RAPPEL = "rappel"
SAME_WAY_BACK = 1.5
LOOP_SHARES_AT_MOST = 0.6
SAMPLE_M = 20
SMOOTH_M = 100
CLIMB_STEP_M = 1.5
ROUGH_STEP_M = 1
WALL_GRADE = 0.45
WALLS_FROM = 0.03
WALLS_CLIMB_TIMES = 2
PROFILE_POINTS = 120
OUT_AND_BACK, LOOP, ONE_WAY = "out_and_back", "loop", "one_way"


def meters(a, b):
    squeeze = math.cos(math.radians((a[1] + b[1]) / 2))
    return math.hypot((a[0] - b[0]) * squeeze, a[1] - b[1]) * METERS_PER_DEGREE


def steps(line):
    return [(a, b) for a, b in zip(line, line[1:]) if a != b]


def length(line):
    return sum(meters(a, b) for a, b in steps(line))


class Near:
    def __init__(self, points):
        self.cells = defaultdict(list)
        for p in points:
            self.cells[self.cell(p)].append(p)

    @staticmethod
    def cell(p):
        return math.floor(p[0] / CELL), math.floor(p[1] / CELL)

    def closest(self, p, within):
        x, y = self.cell(p)
        around = [q for i in (-1, 0, 1) for j in (-1, 0, 1) for q in self.cells.get((x + i, y + j), ())]
        best = min(around, key=lambda q: meters(p, q), default=None)
        return best if best and meters(p, best) <= within else None


def filled(line, every=25):
    points = [line[0]]
    for a, b in steps(line):
        parts = max(1, math.ceil(meters(a, b) / every))
        points += [(a[0] + (b[0] - a[0]) * i / parts, a[1] + (b[1] - a[1]) * i / parts) for i in range(1, parts + 1)]
    return points


def evenly(line, every):
    total, parts = length(line), max(2, math.ceil(length(line) / every))
    points, along = [line[0]], 0.0
    for a, b in steps(line):
        far = meters(a, b)
        while len(points) <= parts and along + far >= total * len(points) / parts - 1e-6:
            share = (total * len(points) / parts - along) / far
            points.append((a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share))
        along += far
    return points


def rise(heights, step):
    up, base = 0.0, heights[0]
    for h in heights:
        if abs(h - base) >= step:
            up += max(0.0, h - base)
            base = h
    return up


def climb_of(path, trip, heights_at):
    points = evenly(path, SAMPLE_M)
    rough = heights_at(points)
    apart = length(path) / (len(points) - 1)
    reach = max(1, round(SMOOTH_M / apart))
    smooth = [median(rough[max(0, i - reach) : i + reach + 1]) for i in range(len(rough))]
    walls = sum(abs(a - b) / apart > WALL_GRADE for a, b in zip(rough, rough[1:])) / (len(rough) - 1)
    if walls >= WALLS_FROM and rise(rough, ROUGH_STEP_M) > WALLS_CLIMB_TIMES * rise(smooth, CLIMB_STEP_M):
        return None
    climb = rise(smooth, CLIMB_STEP_M) + (rise(smooth[::-1], CLIMB_STEP_M) if trip == OUT_AND_BACK else 0)
    kept = [round(i * (len(points) - 1) / (PROFILE_POINTS - 1)) for i in range(PROFILE_POINTS)]
    profile = [[round(points[i][0], 6), round(points[i][1], 6), round(smooth[i], 1)] for i in sorted(set(kept))]
    return {"climb_m": round(climb), "profile": profile}


class Paths:
    def __init__(self, lines):
        self.links = defaultdict(dict)
        for line in lines:
            for a, b in steps(line):
                self.links[a][b] = self.links[b][a] = meters(a, b)
        self.near = Near(self.links)

    def walk(self, start, slower=frozenset(), only=None):
        cost, before, heap = {start: 0.0}, {}, [(0.0, start)]
        while heap:
            so_far, here = heapq.heappop(heap)
            if so_far > cost[here]:
                continue
            for there, far in self.links[here].items():
                if only is not None and there not in only:
                    continue
                total = so_far + far * (SAME_WAY_BACK if frozenset((here, there)) in slower else 1)
                if total < cost.get(there, math.inf):
                    cost[there], before[there] = total, here
                    heapq.heappush(heap, (total, there))
        return cost, before


def way_to(before, end):
    line = [end]
    while line[-1] in before:
        line.append(before[line[-1]])
    return line[::-1]


def trip_of(paths, start, walked, trail_points):
    cost, before = walked
    end = max((p for p in trail_points if p in cost), key=lambda p: (cost[p], p))
    out = way_to(before, end)
    taken = {frozenset(s) for s in steps(out)}
    _, back_before = paths.walk(end, slower=taken, only=set(out) | trail_points)
    back = way_to(back_before, start)
    shared = sum(meters(a, b) for a, b in steps(back) if frozenset((a, b)) in taken)
    if shared < LOOP_SHARES_AT_MOST * length(out):
        return {"trip": LOOP, "path": out + back[1:], "trip_m": length(out) + length(back), "end": end}
    return {"trip": OUT_AND_BACK, "path": out, "trip_m": 2 * length(out), "end": end}


def hikes_of(trails, trailheads, ways, sights=()):
    drawn = [line for trail in trails for line in trail["lines"]]
    walkable = [w["line"] for w in ways if w["highway"] in WALKED and w.get("access") not in CLOSED]
    paths = Paths(drawn + walkable)
    roads = Near([p for w in ways if w["highway"] in DRIVEN for p in filled(w["line"])])
    starts = {}
    for head in trailheads:
        point = paths.near.closest(head["point"], PATH_REACHES_M)
        if point and roads.closest(head["point"], ROAD_REACHES_M):
            starts[head["id"]] = point
    walks = {head: paths.walk(point) for head, point in starts.items()}
    found = []
    for trail in trails:
        if sum(map(length, trail["lines"])) < SHORTEST_TRAIL_M:
            continue
        points = {p for line in trail["lines"] for p in line}
        nearest = {h: min((cost[p] for p in points if p in cost), default=math.inf) for h, (cost, _) in walks.items()}
        head, trip = best_start(nearest, lambda h, points=points: trip_of(paths, starts[h], walks[h], points), sights)
        hike = {"trail": trail["id"], "name": trail["name"], "start": head if trip else None}
        if trip:
            ends = [h for h, p in starts.items() if h != head and meters(p, trip["end"]) <= SAME_PLACE_M]
            hike |= trip | {"end_head": ends[0] if ends else None}
            road_end = ends or roads.closest(trip["end"], ROAD_REACHES_M)
            if trip["trip"] == OUT_AND_BACK and road_end and trip["trip_m"] / 2 >= ONE_WAY_FROM_M:
                hike |= {"trip": ONE_WAY, "trip_m": trip["trip_m"] / 2}
            hike["sights"] = [s for s in sights_on(trip["path"], sights) if s["kind"] != RAPPEL]
            hike["ropes"] = needs_ropes(trip, sights)
        found.append(hike)
    return without_doubles(found)


def needs_ropes(trip, sights):
    anchors = [s for s in sights if s["kind"] == RAPPEL]
    return any(length(trip["path"]) - a["at_m"] > END_M for a in sights_on(trip["path"], anchors))


def best_start(nearest, trip_from, sights):
    heads = [h for h in sorted(nearest, key=lambda h: (nearest[h], h)) if nearest[h] <= LONGEST_APPROACH_M]
    trips = [(h, trip_from(h)) for h in heads[:STARTS_TRIED]]
    without = [(h, t) for h, t in trips if not needs_ropes(t, sights)]
    return next(iter(without or trips), (None, None))


def sights_on(path, sights):
    along, points = 0.0, []
    for a, b in steps(path):
        points.append((along, a))
        along += meters(a, b)
    points.append((along, path[-1]))
    seen = {}
    for sight in sights:
        gap, at = min((meters(sight["point"], p), at) for at, p in points)
        if gap <= SIGHT_M and sight["name"] not in seen:
            seen[sight["name"]] = {"name": sight["name"], "kind": sight["kind"], "at_m": round(at)}
    return sorted(seen.values(), key=lambda s: s["at_m"])


def without_doubles(hikes):
    kept = []
    for hike in sorted(hikes, key=lambda h: (len(h["name"] or ""), h["trail"])):
        same = [
            k
            for k in kept
            if hike["start"] and k["start"] == hike["start"] and meters(k["end"], hike["end"]) <= SAME_PLACE_M
        ]
        if not same:
            kept.append(hike)
    return kept


def from_the_top(hike, heights_at):
    first, last = heights_at([hike["path"][0], hike["path"][-1]])
    if hike["trip"] != ONE_WAY or first >= last:
        return hike
    sights = [s | {"at_m": round(hike["trip_m"] - s["at_m"])} for s in reversed(hike["sights"])]
    return hike | {
        "path": hike["path"][::-1],
        "start": hike["end_head"],
        "end_head": hike["start"],
        "sights": sights,
    }


def lines_of(shape):
    lines = shape["coordinates"] if shape["type"] == "MultiLineString" else [shape["coordinates"]]
    return [[tuple(p) for p in line] for line in lines]


AREA_TRAILS = """
SELECT t.id, t.name, ST_AsGeoJSON(t.shape, 7)::jsonb
FROM things t JOIN things a ON a.id = %s AND t.shape && a.shape AND ST_Intersects(t.shape, a.shape)
WHERE t.kind = 'trail' AND t.status = 'active' AND t.name IS NOT NULL AND t.facts->>'hiking' = 'true'
"""
AREA_TRAILHEADS = """
SELECT t.id, ST_X(t.geom), ST_Y(t.geom)
FROM things t JOIN things a ON a.id = %s AND t.geom && ST_Expand(a.shape::box2d::geometry, 0.02)
WHERE t.kind = 'trailhead' AND t.status = 'active'
"""
TAGS = """
SELECT x.thing_id, w.tags
FROM thing_sources x
JOIN things t ON t.id = x.thing_id
JOIN src_osm.trails w ON w.geom && t.shape AND match_name(w.name) = match_name(t.name)
WHERE x.thing_id = ANY(%s) AND x.source IN ('osm_trail', 'osm_route')
UNION ALL
SELECT x.thing_id, r.tags FROM thing_sources x JOIN src_osm.routes r ON x.source = 'osm_route' AND x.source_id = r.relation_id::text
WHERE x.thing_id = ANY(%s)
"""


def facts_of(tags):
    facts = {}
    if any("permit" in (t.get("foot"), t.get("access")) for t in tags):
        facts["permit"] = True
    dogs = {t["dog"] for t in tags if t.get("dog")}
    if len(dogs) == 1 and dogs <= {"no", "yes", "leashed"}:
        facts["dogs"] = dogs.pop()
    descriptions = {t["description"] for t in tags if t.get("description")}
    if len(descriptions) == 1:
        facts["description"] = descriptions.pop()
    return facts


def build(conn, area, ways, sights=(), heights_at=None):
    trails = [
        {"id": i, "name": name, "lines": lines_of(shape)}
        for i, name, shape in conn.execute(AREA_TRAILS, (area,)).fetchall()
    ]
    heads = [{"id": i, "point": (x, y)} for i, x, y in conn.execute(AREA_TRAILHEADS, (area,)).fetchall()]
    hikes = hikes_of(trails, heads, ways, sights)
    if heights_at:
        hikes = [from_the_top(h, heights_at) if h.get("path") else h for h in hikes]
    ids = [h["trail"] for h in hikes]
    tags = defaultdict(list)
    for thing, found in conn.execute(TAGS, (ids, ids)).fetchall():
        tags[thing].append(found or {})
    conn.execute("DELETE FROM hikes WHERE area_id = %s", (area,))
    for h in hikes:
        facts = facts_of(tags[h["trail"]]) | {k: h[k] for k in ("sights", "ropes") if h.get(k)}
        if h.get("path") and heights_at:
            facts |= climb_of(h["path"], h["trip"], heights_at) or {}
        path = json.dumps({"type": "LineString", "coordinates": h["path"]}) if h.get("path") else None
        conn.execute(
            "INSERT INTO hikes (trail_id, area_id, trip, start_id, end_id, trip_m, facts, path)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))",
            (
                h["trail"],
                area,
                h.get("trip"),
                h["start"],
                h.get("end_head"),
                h.get("trip_m"),
                json.dumps(facts),
                path,
            ),
        )
    return hikes
