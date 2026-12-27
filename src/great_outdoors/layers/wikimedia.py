import html
import json
import re
import time
from urllib.parse import unquote

from great_outdoors.core import net, pg
from great_outdoors.layers import wikipedia

ARTICLES = "https://en.wikipedia.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"
NAMES_AT_ONCE = 700
PAGES_AT_ONCE = 50
WIDTH = 960
SMALL_WORDS = re.compile(r"(?<= )(Of|The|And|In|At|On|Del|De)(?= )")
TABLE = """
CREATE SCHEMA IF NOT EXISTS src_wikimedia;
CREATE TABLE IF NOT EXISTS src_wikimedia.photos (
    item text NOT NULL,
    label text NOT NULL,
    lon double precision NOT NULL,
    lat double precision NOT NULL,
    kinds text NOT NULL,
    file text NOT NULL,
    is_lead boolean NOT NULL,
    url text NOT NULL,
    page text NOT NULL,
    mime text NOT NULL,
    width integer NOT NULL,
    height integer NOT NULL,
    author text,
    license text,
    license_url text,
    PRIMARY KEY (item, label, file)
)
"""
PARKS = """
SELECT name, facts->>'park_type' FROM things WHERE kind = 'recreation_area' AND status = 'active'
  AND facts->>'park_type' IN ('national', 'state') AND name IS NOT NULL AND geom IS NOT NULL
"""
SPRINGS = """
SELECT DISTINCT name FROM things WHERE kind IN ('hot_spring', 'hot_spring_pool') AND status = 'active' AND name ~* 'spring'
"""
US_SPRINGS = "{ ?item wdt:P31/wdt:P279* wd:Q124714 } UNION { ?item wdt:P31/wdt:P279* wd:Q83471 } ?item wdt:P17 wd:Q30; rdfs:label ?label. FILTER(lang(?label) = 'en')"
USABLE = """p.mime IN ('image/jpeg', 'image/png') AND p.width >= 480
  AND p.license ~* '^(cc[ -]?(by|0)|public domain|attribution|copyrighted free use|fal)'
  AND p.file !~* '\\m(map|logo|seal|locator|sentinel|landsat|satellite)\\M'"""
FACTS = "LicenseShortName|LicenseUrl|Artist"


def spellings(name, park_type):
    names = wikipedia.labels(name) if park_type == "state" else [re.sub(r"\s*\([^)]*\)", "", name).strip()]
    found = []
    for n in names:
        plain = SMALL_WORDS.sub(lambda m: m[0].lower(), n)
        for spelled in (n, plain, plain.replace("&", "and"), plain.replace("&", "and").replace("St ", "St. ")):
            found += [spelled, spelled.replace(" - ", "–")]
    return list(dict.fromkeys(found))


def named(names):
    values = " ".join(f"{json.dumps(n, ensure_ascii=False)}@en" for n in names)
    return f"VALUES ?label {{ {values} }} ?item rdfs:label|skos:altLabel ?label."


def question(which):
    return (
        "SELECT ?item ?label ?image ?article (SAMPLE(?point) AS ?where) (GROUP_CONCAT(DISTINCT ?kind; separator='|') AS ?kinds)"
        f" WHERE {{ {which}"
        " ?item wdt:P625 ?point. OPTIONAL { ?item wdt:P18 ?image }"
        " OPTIONAL { ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/> }"
        " OPTIONAL { ?item wdt:P31/rdfs:label ?kind. FILTER(lang(?kind) = 'en') } }"
        " GROUP BY ?item ?label ?image ?article"
    )


def last_part(row, name, before):
    return unquote(row[name]["value"].rsplit(before, 1)[1]).replace("_", " ") if name in row else None


def lead_files(text):
    reply = json.loads(text)["query"]
    asked = {n["to"]: n["from"] for n in reply.get("normalized", [])}
    return {
        asked.get(p["title"], p["title"]): p["pageimage"].replace("_", " ")
        for p in reply["pages"]
        if p.get("pageimage")
    }


def candidates(found, leads):
    chosen = {}
    for place in found:
        lead = leads.get(place["article"])
        for file in filter(None, (place["file"], lead)):
            key = (place["item"], place["label"], file)
            chosen[key] = place | {"file": file, "is_lead": file == lead}
    return list(chosen.values())


def places(text):
    found = []
    for row in json.loads(text)["results"]["bindings"]:
        point = re.match(r"Point\((\S+) (\S+)\)", row["where"]["value"])
        if point:
            found.append(
                {
                    "item": row["item"]["value"].rsplit("/", 1)[1],
                    "label": row["label"]["value"],
                    "lon": float(point[1]),
                    "lat": float(point[2]),
                    "kinds": row["kinds"]["value"],
                    "file": last_part(row, "image", "/"),
                    "article": last_part(row, "article", "/wiki/"),
                }
            )
    return found


def words(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip() or None


def details(text):
    reply = json.loads(text)["query"]
    asked = {n["to"]: n["from"] for n in reply.get("normalized", [])}
    found = {}
    for page in reply["pages"]:
        if not page.get("imageinfo"):
            continue
        info = page["imageinfo"][0]
        facts = {k: v.get("value") for k, v in info.get("extmetadata", {}).items()}
        found[asked.get(page["title"], page["title"]).removeprefix("File:")] = {
            "url": info["thumburl"],
            "page": info["descriptionurl"],
            "mime": info["mime"],
            "width": info["width"],
            "height": info["height"],
            "author": words(facts.get("Artist")),
            "license": words(facts.get("LicenseShortName")),
            "license_url": facts.get("LicenseUrl"),
        }
    return found


def ask(url, body):
    status, data = net.request(url, body, headers=wikipedia.HEADERS)
    if status != 200:
        raise IOError(f"wikimedia: HTTP {status} on {url}")
    time.sleep(wikipedia.PAUSE)
    return data.decode("utf-8")


def batches(items, size):
    return [items[i : i + size] for i in range(0, len(items), size)]


def load(conn, log=print):
    conn.execute(TABLE)
    names = {s for name, kind in conn.execute(PARKS).fetchall() for s in spellings(name, kind)}
    names = sorted(names | {name for (name,) in conn.execute(SPRINGS).fetchall()})
    run = pg.start_run(conn, "wikimedia", "Wikidata photos")
    try:
        found = [
            p
            for which in [US_SPRINGS, *(named(some) for some in batches(names, NAMES_AT_ONCE))]
            for p in places(ask(wikipedia.SPARQL, {"query": question(which)}))
        ]
        leads = {}
        for titles in batches(sorted({p["article"] for p in found if p["article"]}), PAGES_AT_ONCE):
            body = {
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "prop": "pageimages",
                "piprop": "name",
                "pilimit": "50",
                "titles": "|".join(titles),
            }
            leads |= lead_files(ask(ARTICLES, body))
        found = candidates(found, leads)
        photos = {}
        for files in batches(sorted({p["file"] for p in found}), PAGES_AT_ONCE):
            body = {
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": str(WIDTH),
                "iiextmetadatafilter": FACTS,
                "titles": "|".join(f"File:{f}" for f in files),
            }
            photos |= details(ask(COMMONS, body))
        rows = [p | photos[p["file"]] for p in found if p["file"] in photos]
        conn.execute("DELETE FROM src_wikimedia.photos")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO src_wikimedia.photos VALUES (%(item)s, %(label)s, %(lon)s, %(lat)s, %(kinds)s, %(file)s, %(is_lead)s, %(url)s,"
                " %(page)s, %(mime)s, %(width)s, %(height)s, %(author)s, %(license)s, %(license_url)s) ON CONFLICT DO NOTHING",
                rows,
            )
        conn.commit()
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=len(rows))
    return len(rows)
