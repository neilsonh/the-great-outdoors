import calendar
import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

from great_outdoors.camping import states
from great_outdoors.core.db import STAMP, upsert_facility, upsert_place, upsert_provider, upsert_unit
from great_outdoors.core.fetch import HUMAN_PACE_DELAY, Blocked, fetch, paused_until

API = "inntopia"
NAME = "Inntopia state park systems"
WATCH_BUDGET = 2
DELAY = HUMAN_PACE_DELAY
SYSTEMS = states.systems(API)
LISTINGS = "/Ecomm/JSON/SupplierList/{sales}?productcategoryid=1&destination=all"
TILES = "/Ecomm/Listings/SupplierTiles/{sales}/en-US"
PRODUCTS = "/Ecomm/JSON/ProductList/{sales}?"
TILE = re.compile(r'data-supplier-id="(\d+)"[^>]*?data-name="([^"]*)"[^>]*?data-lat-lng="([^"]*)"', re.S)
FRIDAY = 4


def provider_id(code):
    return f"{API}:{code}"


def parse_listings(text):
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError(f"{API}: layout changed: listing reply is not a list")
    return [str(x["SupplierId"]) for x in data]


def point(lat_lng, box):
    try:
        lat, lon = (float(v) for v in lat_lng.split(","))
    except ValueError:
        return None, None
    south, west, north, east = box
    return (lat, lon) if south <= lat <= north and west <= lon <= east else (None, None)


def parse_tiles(page, box):
    found = {}
    for sid, name, lat_lng in TILE.findall(page):
        lat, lon = point(lat_lng, box)
        found[sid] = {"id": sid, "name": " ".join(html.unescape(name).split()), "lat": lat, "lon": lon}
    return found


def load(conn, code, fetcher=None, delay=HUMAN_PACE_DELAY):
    fetcher = fetcher or (lambda c, pid, url, body: fetch(c, pid, url, body, delay=delay))
    system, pid = SYSTEMS[code], provider_id(code)
    api, sales = system["api"], system["sales_id"]
    upsert_provider(conn, pid, system["name"], API, api, system["site"], code)
    ids = parse_listings(fetcher(conn, pid, api + LISTINGS.format(sales=sales), None))
    body = [("supplierIds", i) for i in ids] + [("arrivalDate", ""), ("departureDate", ""), ("adultCount", "2")]
    tiles = parse_tiles(fetcher(conn, pid, api + TILES.format(sales=sales), body), system["box"])
    if ids and not tiles:
        raise IOError(f"{pid}: layout changed: no listing tiles for {len(ids)} listings")
    skip = re.compile(system["skip"], re.I) if system.get("skip") else None
    kept = [t for t in tiles.values() if not (skip and skip.search(t["name"]))]
    for t in kept:
        place = upsert_place(conn, pid, t["id"], t["name"], code, t["lat"], t["lon"])
        upsert_facility(
            conn, pid, t["id"], "campground", "products", t["name"], place, code, t["lat"], t["lon"], url=system["site"]
        )
    conn.commit()
    return {"listings": len(tiles), "kept": len(kept)}


def stays(month, today):
    year, mon = int(month[:4]), int(month[5:7])
    first = max(date(year, mon, 1), today)
    last = date(year, mon, calendar.monthrange(year, mon)[1])
    out, d = [], first
    while d <= last:
        out.append((d, 1))
        if d.weekday() == FRIDAY:
            out.append((d, 2))
        d += timedelta(days=1)
    return out


def products_url(provider, facility, arrive, nights):
    sales = SYSTEMS[provider["state"]]["sales_id"]
    query = {
        "language": "en-US",
        "supplierId": facility["ext_id"],
        "arrivalDate": arrive.isoformat(),
        "departureDate": (arrive + timedelta(days=nights)).isoformat(),
        "adultCount": 2,
        "childCount": 0,
        "childAgeArray": "",
        "packageId": "",
    }
    return provider["base_url"] + PRODUCTS.format(sales=sales) + urlencode(query)


def parse_products(text):
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError(f"{API}: layout changed: product reply is not a list")
    return {
        str(p["ProductId"]): {"name": p.get("ProductName") or "", "quantity": int(p.get("Quantity") or 0)} for p in data
    }


def known_products(conn, facility_id):
    return {
        r[0]: {"name": r[1] or "", "quantity": r[2] or 1}
        for r in conn.execute("SELECT ext_id, name, quantity FROM units WHERE facility_id=?", (facility_id,))
    }


def nights_for(open_by_night, known):
    open_nights = sorted(n for n, found in open_by_night.items() if found)
    first, last = (open_nights[0], open_nights[-1]) if open_nights else (None, None)
    out = []
    for night, found in sorted(open_by_night.items()):
        in_season = first is not None and first <= night <= last
        for pid, product in known.items():
            left = found.get(pid, {}).get("quantity", 0)
            for i in range(max(product["quantity"], left)):
                status = ("available" if i < left else "reserved") if in_season else "closed"
                out.append(
                    {
                        "unit": f"{pid}#{i + 1}",
                        "name": product["name"],
                        "loop": None,
                        "night": night,
                        "status": status,
                        "quantity": None,
                    }
                )
    return out


def read_month(conn, provider, facility, month, today, fetcher):
    texts, open_by_night = [], {}
    for arrive, nights in stays(month, today):
        texts.append(fetcher(conn, provider["id"], products_url(provider, facility, arrive, nights), None))
        found = parse_products(texts[-1])
        for d in range(nights):
            night = (arrive + timedelta(days=d)).isoformat()
            if night.startswith(month):
                merged = open_by_night.setdefault(night, {})
                for pid, p in found.items():
                    if p["quantity"] > merged.get(pid, {}).get("quantity", 0):
                        merged[pid] = p
    seen_at = datetime.now(timezone.utc).strftime(STAMP)
    for found in open_by_night.values():
        for pid, p in found.items():
            upsert_unit(conn, facility["id"], pid, seen_at, name=p["name"])
            conn.execute(
                "UPDATE units SET quantity = GREATEST(COALESCE(quantity, 0), ?) WHERE facility_id=? AND ext_id=?",
                (p["quantity"], facility["id"], pid),
            )
    nights = nights_for(open_by_night, known_products(conn, facility["id"]))
    return nights, "[" + ",".join(texts) + "]", json.dumps(nights, sort_keys=True), len(texts)


def inventory(conn, only=None, log=print):
    for code in [c.upper() for c in only] if only else list(SYSTEMS):
        if paused_until(conn, provider_id(code)):
            log(f"{provider_id(code)} inventory skipped: the site is paused")
            continue
        try:
            log(f"{provider_id(code)} inventory: {load(conn, code)}")
        except Blocked as e:
            log(f"{provider_id(code)} inventory stopped: {e}")
        except Exception as e:
            log(f"{provider_id(code)} inventory failed: {type(e).__name__}: {e}")
