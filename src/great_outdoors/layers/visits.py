import json
import re
from collections import defaultdict
from datetime import date

from great_outdoors.core import net, pg

URL = "https://irmaservices.nps.gov/v3/rest/stats/visitation?startMonth=1&startYear={year}&endMonth=12&endYear={year}"
HEADERS = {"Accept": "application/json", "User-Agent": "great-outdoors-map/1.0"}
WORDS = {
    "NP": "National Park",
    "NM": "National Monument",
    "NMEM": "National Memorial",
    "NS": "National Seashore",
    "NL": "National Lakeshore",
    "NRA": "National Recreation Area",
    "NPRES": "National Preserve",
    "NRES": "National Reserve",
    "PRES": "Preserve",
}
TABLE = """
CREATE SCHEMA IF NOT EXISTS src_nps;
DROP TABLE IF EXISTS src_nps.visits;
CREATE TABLE src_nps.visits (
    unit_code text NOT NULL,
    unit_name text NOT NULL,
    year integer NOT NULL,
    month integer NOT NULL,
    recreation_visitors bigint NOT NULL,
    PRIMARY KEY (unit_code, year, month)
)
"""


def full_name(unit_name):
    return " ".join(WORDS.get(word, word) for word in re.sub(r"\s*&\s*", " and ", unit_name).split())


def parse(text):
    return [
        (r["UnitCode"], r["UnitName"], r["Year"], r["Month"], r["RecreationVisitors"] or 0) for r in json.loads(text)
    ]


def load(conn, log=print, today=None):
    year = (today or date.today()).year - 1
    run = pg.start_run(conn, "visits", f"NPS visitor use statistics, {year}")
    try:
        status, body = net.request(URL.format(year=year), headers=HEADERS)
        if status != 200:
            raise IOError(f"visits: HTTP {status}")
        rows = parse(body.decode("utf-8"))
        if not rows:
            raise IOError(f"visits: nothing for {year}")
        conn.execute(TABLE)
        with conn.cursor().copy("COPY src_nps.visits FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
        conn.commit()
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=len(rows))
    return len(rows)


def by_name(conn):
    totals = defaultdict(int)
    for name, visitors in conn.execute("SELECT unit_name, recreation_visitors FROM src_nps.visits").fetchall():
        totals[full_name(name)] += visitors
    return totals
