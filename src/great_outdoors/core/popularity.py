TOP_SHARE = 0.2
MOST = 5
FEWEST_COMPARED = 3
NEARBY_M = 50_000

PARENT = "SELECT parent_id FROM things WHERE id = p.thing_id"
STATE = "SELECT state FROM thing_land WHERE thing_id = p.thing_id"
PARK = """
SELECT a.id FROM things t JOIN things a ON a.kind = 'recreation_area' AND a.status = 'active' AND a.shape && t.geom
WHERE t.id = p.thing_id AND ST_Intersects(a.shape, t.geom) ORDER BY ST_Area(a.shape) LIMIT 1
"""
PARENT_OF_KIND = (
    "SELECT a.id FROM things t JOIN things a ON a.id = t.parent_id AND a.kind = '{kind}' WHERE t.id = p.thing_id"
)

TOO_FEW = """
UPDATE popularity SET area = NULL WHERE measure = %(measure)s AND area IN (
    SELECT area FROM popularity WHERE measure = %(measure)s GROUP BY area HAVING count(*) < %(fewest)s)
"""
MARK = """
WITH counted AS (
    SELECT p.thing_id, p.amount, p.area, t.geom::geography AS at
    FROM popularity p JOIN things t ON t.id = p.thing_id WHERE p.measure = %(measure)s
), compared AS (
    SELECT thing_id, rank() OVER w AS place, count(*) OVER (PARTITION BY area) AS among
    FROM counted WHERE area IS NOT NULL WINDOW w AS (PARTITION BY area ORDER BY amount DESC)
    UNION ALL
    SELECT c.thing_id, 1 + count(*) FILTER (WHERE o.amount > c.amount), count(*)
    FROM counted c JOIN counted o ON ST_DWithin(o.at, c.at, %(nearby)s)
    WHERE c.area IS NULL GROUP BY c.thing_id
)
UPDATE popularity p SET popular = true FROM compared c
WHERE c.thing_id = p.thing_id AND c.among >= %(fewest)s
  AND c.place <= LEAST(%(most)s, GREATEST(1, round(c.among * %(share)s)))
"""


def rank(conn, measure, amounts, areas, fewest=FEWEST_COMPARED):
    conn.execute("DELETE FROM popularity WHERE measure = %s", (measure,))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO popularity (thing_id, measure, amount) VALUES (%s, %s, %s)"
            " ON CONFLICT (thing_id) DO UPDATE SET"
            " measure = excluded.measure, amount = excluded.amount, area = NULL, popular = false",
            [(thing_id, measure, amount) for thing_id, amount in amounts],
        )
    area = ", ".join(f"({sql})" for sql in areas)
    conn.execute(f"UPDATE popularity p SET area = COALESCE({area}) WHERE p.measure = %s", (measure,))
    limits = {"measure": measure, "nearby": NEARBY_M, "fewest": fewest, "most": MOST, "share": TOP_SHARE}
    conn.execute(TOO_FEW, limits)
    return conn.execute(MARK, limits).rowcount


def exists(conn, *tables):
    return all(conn.execute("SELECT to_regclass(%s) IS NOT NULL", (table,)).fetchone()[0] for table in tables)
