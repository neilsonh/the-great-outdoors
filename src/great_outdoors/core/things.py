import csv
import json
from pathlib import Path

from great_outdoors.core.names import STATES

ID_DIGITS = 7
OWN_RECORD = "source record"
SHARED_ID = "shared id"
NAME_AND_DISTANCE = "name and distance"
DISTANCE = "distance"
BY_HAND = "by hand"
NAME_AND_PARK = "name and park"
HAND_MATCHES = Path(__file__).parent / "hand_matches.csv"
HAND_LOCATIONS = Path(__file__).parent / "hand_locations.csv"
STAGE = """
CREATE TEMP TABLE IF NOT EXISTS stage (
    source text NOT NULL,
    source_id text NOT NULL,
    name text,
    geom geometry,
    shape geometry,
    facts jsonb NOT NULL DEFAULT '{}',
    field_sources jsonb NOT NULL DEFAULT '{}',
    parent_source text,
    parent_source_id text,
    links jsonb NOT NULL DEFAULT '[]',
    names jsonb NOT NULL DEFAULT '[]',
    PRIMARY KEY (source, source_id)
)
"""
CANDIDATES = """
CREATE TEMP TABLE IF NOT EXISTS candidates (
    source text NOT NULL,
    source_id text NOT NULL,
    name text,
    geom geometry NOT NULL,
    PRIMARY KEY (source, source_id)
)
"""


def register_kind(conn, kind, prefix, label, activities=()):
    conn.execute(
        "INSERT INTO kinds (kind, prefix, label, activities) VALUES (%s, %s, %s, %s)"
        " ON CONFLICT (kind) DO UPDATE SET label = excluded.label, activities = excluded.activities",
        (kind, prefix, label, list(activities)),
    )


def rows_of(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def apply_hand_matches(conn, rows=None):
    rows = rows_of(HAND_MATCHES) if rows is None else rows
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS hand (source text, source_id text, thing_id text)")
    conn.execute("TRUNCATE hand")
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO hand VALUES (%s, %s, %s)",
            [(r["source"], r["source_id"], r["same_as"] or None) for r in rows],
        )
    conn.execute(
        "UPDATE hand h SET thing_id = t.replaced_by FROM things t WHERE t.id = h.thing_id AND t.replaced_by IS NOT NULL"
    )
    conn.execute(
        """
        UPDATE things old SET replaced_by = h.thing_id
        FROM hand h
        JOIN thing_sources x ON x.source = h.source AND x.source_id = h.source_id
        JOIN things target ON target.id = h.thing_id
        WHERE old.id = x.thing_id AND x.thing_id <> h.thing_id AND x.matched_by = %s
        """,
        (OWN_RECORD,),
    )
    joined = conn.execute(
        """
        UPDATE thing_sources x SET thing_id = h.thing_id, matched_by = %s, confidence = 1, matched_at = now()
        FROM hand h JOIN things target ON target.id = h.thing_id
        WHERE x.source = h.source AND x.source_id = h.source_id AND x.thing_id <> h.thing_id
        """,
        (BY_HAND,),
    ).rowcount
    conn.execute("DELETE FROM possible_matches m USING hand h WHERE m.source = h.source AND m.source_id = h.source_id")
    return joined


def apply_hand_locations(conn, kinds, rows=None):
    rows = rows_of(HAND_LOCATIONS) if rows is None else rows
    placed = 0
    for r in rows:
        moved = conn.execute(
            "UPDATE things SET geom = ST_SetSRID(ST_MakePoint(%s, %s), 4326)"
            " WHERE id = (SELECT COALESCE(replaced_by, id) FROM things WHERE id = %s) AND kind = ANY(%s) RETURNING id",
            (float(r["lon"]), float(r["lat"]), r["thing_id"], list(kinds)),
        ).fetchall()
        for (thing_id,) in moved:
            conn.execute(
                "INSERT INTO thing_fields (thing_id, field, source) VALUES (%s, 'location', %s)"
                " ON CONFLICT (thing_id, field) DO UPDATE SET source = excluded.source, updated_at = now()",
                (thing_id, BY_HAND),
            )
        placed += len(moved)
    return placed


def start_build(conn, name):
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('things'))")
    apply_hand_matches(conn)
    return conn.execute("INSERT INTO builds (name) VALUES (%s) RETURNING id", (name,)).fetchone()[0]


def finish_build(conn, build_id, counts):
    conn.execute("UPDATE builds SET finished_at = now(), counts = %s WHERE id = %s", (json.dumps(counts), build_id))
    conn.commit()


def empty_stage(conn):
    conn.execute(STAGE)
    conn.execute("ALTER TABLE stage ADD COLUMN IF NOT EXISTS shape geometry")
    conn.execute("TRUNCATE stage")


def empty_candidates(conn):
    conn.execute(CANDIDATES)
    conn.execute("TRUNCATE candidates")


def mint(conn, kind, build_id):
    new = conn.execute(
        "SELECT COUNT(*) FROM stage s WHERE NOT EXISTS"
        " (SELECT 1 FROM thing_sources x WHERE x.source = s.source AND x.source_id = s.source_id)"
    ).fetchone()[0]
    if not new:
        return 0
    last, prefix = conn.execute(
        "UPDATE kinds SET last_number = last_number + %s WHERE kind = %s RETURNING last_number, prefix", (new, kind)
    ).fetchone()
    conn.execute(
        """
        WITH fresh AS (
            SELECT s.source, s.source_id,
                   %(prefix)s || '-' || lpad((%(base)s + row_number() OVER (ORDER BY s.source, s.source_id))::text,
                                             %(digits)s, '0') AS id
            FROM stage s
            WHERE NOT EXISTS
                (SELECT 1 FROM thing_sources x WHERE x.source = s.source AND x.source_id = s.source_id)
        ), made AS (
            INSERT INTO things (id, kind, last_build_id) SELECT id, %(kind)s, %(build)s FROM fresh RETURNING id
        ), logged AS (
            INSERT INTO thing_changes (build_id, thing_id, change) SELECT %(build)s, id, 'added' FROM made
        )
        INSERT INTO thing_sources (source, source_id, thing_id, matched_by)
        SELECT source, source_id, id, %(own)s FROM fresh
        """,
        {"prefix": prefix, "base": last - new, "digits": ID_DIGITS, "kind": kind, "build": build_id, "own": OWN_RECORD},
    )
    return new


def change_kind(conn, kind, build_id):
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS changing (old_id text, new_id text)")
    conn.execute("TRUNCATE changing")
    found = conn.execute(
        """
        INSERT INTO changing (old_id)
        SELECT DISTINCT t.id
        FROM stage s
        JOIN thing_sources x ON x.source = s.source AND x.source_id = s.source_id AND x.matched_by = %s
        JOIN things t ON t.id = x.thing_id
        WHERE t.kind <> %s
        """,
        (OWN_RECORD, kind),
    ).rowcount
    if not found:
        return 0
    last, prefix = conn.execute(
        "UPDATE kinds SET last_number = last_number + %s WHERE kind = %s RETURNING last_number, prefix", (found, kind)
    ).fetchone()
    conn.execute(
        """
        UPDATE changing c SET new_id = %s || '-' || lpad((%s + n.row)::text, %s, '0')
        FROM (SELECT old_id, row_number() OVER (ORDER BY old_id) AS row FROM changing) n WHERE n.old_id = c.old_id
        """,
        (prefix, last - found, ID_DIGITS),
    )
    conn.execute(
        "INSERT INTO things (id, kind, last_build_id) SELECT new_id, %s, %s FROM changing ORDER BY new_id",
        (kind, build_id),
    )
    conn.execute(
        "INSERT INTO thing_changes (build_id, thing_id, change, detail) SELECT %s, new_id, 'added', old_id FROM changing",
        (build_id,),
    )
    conn.execute("UPDATE thing_sources x SET thing_id = c.new_id FROM changing c WHERE x.thing_id = c.old_id")
    conn.execute("DELETE FROM possible_matches m USING changing c WHERE m.thing_id = c.old_id")
    conn.execute(
        "UPDATE things t SET replaced_by = c.new_id FROM changing c WHERE t.id = c.old_id OR t.replaced_by = c.old_id"
    )
    return found


def apply(conn, kind, build_id):
    added = mint(conn, kind, build_id)
    conn.execute(
        """
        INSERT INTO thing_changes (build_id, thing_id, change, detail)
        SELECT %(build)s, t.id,
               CASE WHEN t.status = 'gone' THEN 'returned' ELSE 'renamed' END,
               CASE WHEN t.status = 'gone' THEN NULL ELSE t.name END
        FROM stage s
        JOIN thing_sources x ON x.source = s.source AND x.source_id = s.source_id
        JOIN things t ON t.id = x.thing_id
        WHERE t.status = 'gone' OR (t.name IS NOT NULL AND t.name IS DISTINCT FROM s.name)
        """,
        {"build": build_id},
    )
    conn.execute(
        """
        UPDATE things t
        SET name = s.name, geom = s.geom, shape = s.shape, facts = s.facts, parent_id = p.thing_id,
            status = CASE WHEN t.status = 'gone' THEN 'active' ELSE t.status END,
            last_seen = now(), last_build_id = %(build)s
        FROM stage s
        JOIN thing_sources x ON x.source = s.source AND x.source_id = s.source_id
        LEFT JOIN thing_sources p ON p.source = s.parent_source AND p.source_id = s.parent_source_id
        WHERE t.id = x.thing_id
        """,
        {"build": build_id},
    )
    conn.execute(
        """
        INSERT INTO thing_sources (source, source_id, thing_id, matched_by, confidence)
        SELECT l->>'source', l->>'source_id', x.thing_id, l->>'matched_by', COALESCE((l->>'confidence')::real, 1)
        FROM stage s
        JOIN thing_sources x ON x.source = s.source AND x.source_id = s.source_id
        CROSS JOIN LATERAL jsonb_array_elements(s.links) l
        ON CONFLICT (source, source_id) DO NOTHING
        """
    )
    conn.execute(
        "DELETE FROM thing_fields f USING stage s, thing_sources x"
        " WHERE x.source = s.source AND x.source_id = s.source_id AND f.thing_id = x.thing_id"
    )
    conn.execute(
        """
        INSERT INTO thing_fields (thing_id, field, source)
        SELECT x.thing_id, f.key, f.value
        FROM stage s
        JOIN thing_sources x ON x.source = s.source AND x.source_id = s.source_id
        CROSS JOIN LATERAL jsonb_each_text(s.field_sources) f
        """
    )
    conn.execute(
        "DELETE FROM thing_names n USING stage s, thing_sources x"
        " WHERE x.source = s.source AND x.source_id = s.source_id AND n.thing_id = x.thing_id"
    )
    conn.execute(
        """
        INSERT INTO thing_names (thing_id, name, source)
        SELECT x.thing_id, n.name, n.source
        FROM stage s
        JOIN thing_sources x ON x.source = s.source AND x.source_id = s.source_id
        CROSS JOIN LATERAL (
            SELECT s.name AS name, COALESCE(s.field_sources->>'name', s.source) AS source
            UNION
            SELECT a->>'name', a->>'source' FROM jsonb_array_elements(s.names) a
        ) n
        WHERE n.name IS NOT NULL
        ON CONFLICT DO NOTHING
        """
    )
    return added


def retire(conn, kinds, build_id):
    gone = conn.execute(
        """
        WITH lost AS (
            UPDATE things SET status = 'gone'
            WHERE kind = ANY(%(kinds)s) AND status = 'active' AND last_build_id IS DISTINCT FROM %(build)s
            RETURNING id
        )
        INSERT INTO thing_changes (build_id, thing_id, change) SELECT %(build)s, id, 'gone' FROM lost RETURNING 1
        """,
        {"kinds": list(kinds), "build": build_id},
    ).fetchall()
    return len(gone)


def match_nearby(conn, kinds, reach_m, sure_m, sure_likeness, maybe_likeness, unnamed_by_distance=False, filler=None):
    likeness = "name_likeness(c.name, t.name, %(filler)s)" if filler else "name_likeness(c.name, t.name)"
    conn.execute("DROP TABLE IF EXISTS best_match")
    conn.execute(
        f"""
        CREATE TEMP TABLE best_match AS
        SELECT c.source, c.source_id, c.name, b.id AS thing_id, b.meters, b.likeness
        FROM candidates c
        CROSS JOIN LATERAL (
            SELECT t.id, ST_Distance(t.center, c.geom::geography) AS meters, {likeness} AS likeness
            FROM things t
            WHERE t.kind = ANY(%(kinds)s) AND t.status = 'active'
              AND ST_DWithin(t.center, c.geom::geography, %(reach)s)
            ORDER BY (ST_Distance(t.center, c.geom::geography) <= %(sure_m)s
                      AND {likeness} >= %(sure)s) DESC,
                     {likeness} DESC, ST_Distance(t.center, c.geom::geography)
            LIMIT 1
        ) b
        WHERE NOT EXISTS
            (SELECT 1 FROM thing_sources x WHERE x.source = c.source AND x.source_id = c.source_id)
        """,
        {"kinds": list(kinds), "reach": reach_m, "sure_m": sure_m, "sure": sure_likeness, "filler": filler},
    )
    sure = conn.execute(
        """
        INSERT INTO thing_sources (source, source_id, thing_id, matched_by, confidence)
        SELECT source, source_id, thing_id,
               CASE WHEN name IS NULL THEN %(distance)s ELSE %(both)s END,
               CASE WHEN name IS NULL THEN 0.5 ELSE likeness END
        FROM best_match
        WHERE meters <= %(sure_m)s AND (likeness >= %(sure)s OR (name IS NULL AND %(unnamed)s))
        RETURNING 1
        """,
        {
            "distance": DISTANCE,
            "both": NAME_AND_DISTANCE,
            "sure_m": sure_m,
            "sure": sure_likeness,
            "unnamed": unnamed_by_distance,
        },
    ).fetchall()
    conn.execute(
        "DELETE FROM possible_matches m USING thing_sources x"
        " WHERE x.source = m.source AND x.source_id = m.source_id AND x.matched_by <> %s",
        (OWN_RECORD,),
    )
    maybe = conn.execute(
        """
        INSERT INTO possible_matches (source, source_id, thing_id, meters, name_likeness)
        SELECT b.source, b.source_id, b.thing_id, b.meters, b.likeness
        FROM best_match b
        WHERE b.name IS NOT NULL AND (b.meters <= %(sure_m)s OR b.likeness >= %(sure)s)
          AND b.likeness >= %(maybe)s
          AND NOT EXISTS
            (SELECT 1 FROM thing_sources x WHERE x.source = b.source AND x.source_id = b.source_id)
        ON CONFLICT (source, source_id, thing_id)
            DO UPDATE SET meters = excluded.meters, name_likeness = excluded.name_likeness
        RETURNING 1
        """,
        {"sure_m": sure_m, "sure": sure_likeness, "maybe": maybe_likeness},
    ).fetchall()
    return len(sure), len(maybe)


def add_names(conn, source):
    conn.execute(
        """
        INSERT INTO thing_names (thing_id, name, source)
        SELECT x.thing_id, c.name, c.source
        FROM candidates c
        JOIN thing_sources x ON x.source = c.source AND x.source_id = c.source_id
        WHERE c.name IS NOT NULL AND c.source = %s AND x.matched_by <> %s
        ON CONFLICT DO NOTHING
        """,
        (source, OWN_RECORD),
    )


def state_codes(conn):
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS state_codes (name text PRIMARY KEY, code text NOT NULL)")
    conn.execute("TRUNCATE state_codes")
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO state_codes VALUES (%s, %s)", [(n.lower(), c) for n, c in STATES.items()])
