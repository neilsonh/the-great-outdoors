import json
import re
import time
from datetime import date
from urllib.parse import quote, unquote

from great_outdoors.core import net, pg

HEADERS = {"Accept": "application/json", "User-Agent": "great-outdoors-map/1.0"}
SPARQL = "https://query.wikidata.org/sparql"
VIEWS = (
    "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
    "{title}/monthly/{year}010100/{year}123100"
)
PAUSE = 0.5
SHORT = {"SP": "State Park", "SRA": "State Recreation Area", "SB": "State Beach"}
TABLE = """
CREATE SCHEMA IF NOT EXISTS src_wikipedia;
CREATE TABLE IF NOT EXISTS src_wikipedia.articles (
    title text NOT NULL,
    label text NOT NULL,
    lon double precision NOT NULL,
    lat double precision NOT NULL,
    year integer NOT NULL,
    views bigint,
    PRIMARY KEY (title, year)
)
"""
STATE_PARKS = """
SELECT name FROM things WHERE kind = 'recreation_area' AND status = 'active'
  AND facts->>'park_type' = 'state' AND name IS NOT NULL AND geom IS NOT NULL
"""


def labels(name):
    name = re.sub(r"\s*\([^)]*\)", "", name)
    for short, long in SHORT.items():
        name = re.sub(rf"\b{short}\b", long, name)
    name = name.strip()
    return [name] if re.search(r"\bState\b", name) else [name, f"{name} State Park"]


def question(names):
    values = " ".join(f"{json.dumps(n, ensure_ascii=False)}@en" for n in names)
    return (
        f"SELECT ?label ?where ?article WHERE {{ VALUES ?label {{ {values} }}"
        " ?item rdfs:label ?label; wdt:P625 ?where."
        " ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/> }"
    )


def articles(text):
    found = {}
    for row in json.loads(text)["results"]["bindings"]:
        point = re.match(r"Point\((\S+) (\S+)\)", row["where"]["value"])
        if point:
            title = unquote(row["article"]["value"].rsplit("/wiki/", 1)[1])
            found[title] = (row["label"]["value"], float(point[1]), float(point[2]))
    return found


def total_views(text):
    return sum(item["views"] for item in json.loads(text)["items"])


def ask(url, body=None):
    status, data = net.request(url, body, headers=HEADERS)
    if status not in (200, 404):
        raise IOError(f"wikipedia: HTTP {status} on {url[:120]}")
    return data.decode("utf-8") if status == 200 else None


def load(conn, log=print, today=None):
    year = (today or date.today()).year - 1
    conn.execute(TABLE)
    names = sorted({label for (name,) in conn.execute(STATE_PARKS).fetchall() for label in labels(name)})
    run = pg.start_run(conn, "wikipedia", f"Wikipedia page views, {year}")
    try:
        found = articles(ask(SPARQL, {"query": question(names)}) or "")
        done = {t for (t,) in conn.execute("SELECT title FROM src_wikipedia.articles WHERE year = %s", (year,))}
        for title, (label, lon, lat) in sorted(found.items()):
            if title in done:
                continue
            time.sleep(PAUSE)
            text = ask(VIEWS.format(title=quote(title, safe=""), year=year))
            conn.execute(
                "INSERT INTO src_wikipedia.articles VALUES (%s, %s, %s, %s, %s, %s)",
                (title, label, lon, lat, year, total_views(text) if text else None),
            )
            conn.commit()
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=len(found))
    return len(found)
