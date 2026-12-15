import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlparse

from great_outdoors.camping.collectors.state import camis
from great_outdoors.core.db import upsert_facility, upsert_provider
from great_outdoors.core.names import sleeps_overnight
from tests.helpers import TODAY, setup_db


def _now(url):
    return camis._recent[url][0]


CATEGORIES = [
    {"resourceCategoryId": 1, "localizedValues": [{"name": "Campsite"}]},
    {"resourceCategoryId": 2, "localizedValues": [{"name": "Yurt"}]},
    {"resourceCategoryId": 3, "localizedValues": [{"name": "Day Use Facility"}]},
    {"resourceCategoryId": 4, "localizedValues": [{"name": "Seasonal Marina"}]},
]


def location(lid, name, root, categories, gps="47.5, -122.25"):
    return {
        "resourceLocationId": lid,
        "rootMapId": root,
        "resourceCategoryIds": categories,
        "gpsCoordinates": gps,
        "localizedValues": [{"fullName": name, "shortName": name}],
    }


def resource(name, category):
    return {"resourceCategoryId": category, "localizedValues": [{"name": name}]}


def days(*codes):
    return [{"availability": c, "remainingQuota": None} for c in codes]


def washington(conn):
    upsert_provider(conn, "camis:WA", "Washington", "camis", "https://wa.test")
    fid = upsert_facility(conn, "camis:WA", "-10", "campground", "-100", "Deception Pass")
    facility = conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()
    return conn.execute("SELECT * FROM providers WHERE id='camis:WA'").fetchone(), facility


def replies(categories, resources, grids):
    asked = []

    def fetcher(c, pid, url, body):
        parsed = urlparse(url)
        asked.append(parsed.path)
        if parsed.path == "/api/resourcecategory":
            return json.dumps(categories)
        if parsed.path == "/api/resourcelocation/resources":
            return json.dumps(resources)
        q = parse_qs(parsed.query)
        return json.dumps(grids[(int(q["mapId"][0]), q["bookingCategoryId"][0])])

    return fetcher, asked


class CamisTests(unittest.TestCase):
    def setUp(self):
        camis._recent.clear()

    def test_categories_that_no_longer_name_anywhere_to_sleep_are_a_layout_change(self):
        conn = setup_db()
        provider, facility = washington(conn)
        renamed = [{"resourceCategoryId": 1, "localizedValues": [{"name": "Type A"}]}]
        fetcher, _ = replies(renamed, {"7": resource("A1", 1)}, {})
        with self.assertRaisesRegex(ValueError, "layout changed"):
            camis.read_month(conn, provider, facility, "2026-12", date(2026, 12, 29), fetcher)

    def test_a_park_with_no_overnight_resources_is_an_empty_month(self):
        conn = setup_db()
        provider, facility = washington(conn)
        grids = {(-100, c): {"resourceAvailabilities": {}, "mapLinkAvailabilities": {}} for c in "012"}
        fetcher, _ = replies(CATEGORIES, {"9": resource("Shelter", 3)}, grids)
        nights, _, _, _ = camis.read_month(conn, provider, facility, "2026-12", date(2026, 12, 29), fetcher)
        self.assertEqual(nights, [])

    def test_maps_that_link_back_are_asked_once(self):
        conn = setup_db()
        provider, facility = washington(conn)
        grids = {
            (-100, "0"): {"resourceAvailabilities": {}, "mapLinkAvailabilities": {"-200": [0]}},
            (-200, "0"): {"resourceAvailabilities": {"7": days(0)}, "mapLinkAvailabilities": {"-100": [0]}},
        }
        fetcher, asked = replies(CATEGORIES, {"7": resource("A1", 1)}, grids)
        nights, _, _, requests = camis.read_month(conn, provider, facility, "2026-12", date(2026, 12, 31), fetcher)
        self.assertEqual((len(nights), requests, asked.count("/api/availability/map")), (1, 4, 2))

    def test_categories_and_resources_are_reused_for_an_hour(self):
        conn = setup_db()
        provider, facility = washington(conn)
        grids = {(-100, "0"): {"resourceAvailabilities": {"7": days(0)}, "mapLinkAvailabilities": {}}}
        fetcher, asked = replies(CATEGORIES, {"7": resource("A1", 1)}, grids)
        camis.read_month(conn, provider, facility, "2026-12", date(2026, 12, 31), fetcher)
        _, raw, _, requests = camis.read_month(conn, provider, facility, "2027-01", date(2026, 12, 31), fetcher)
        self.assertEqual((requests, asked.count("/api/resourcecategory")), (1, 1))
        self.assertIn("Campsite", raw)
        url = "https://wa.test/api/resourcecategory"
        self.assertTrue(camis.recent(None, "camis:WA", url, fetcher, now=_now(url) + 3601)[2])

    def test_overnight_categories_are_kept_and_day_use_and_marinas_dropped(self):
        kept = [
            n
            for n in ("Campsite", "Rustic Cabin", "Yurt", "Tepee", "Group Camp", "Vacation House")
            if sleeps_overnight(n)
        ]
        self.assertEqual(len(kept), 6)
        for name in ("Day Use Facility", "Seasonal Marina", "Harbor", "Moorage", "Monthly Campsite", "Dune Pass", None):
            self.assertFalse(sleeps_overnight(name), name)

    def test_only_parks_with_somewhere_to_sleep_are_loaded(self):
        conn = setup_db()
        rows = [
            location(-10, "Deception Pass State Park", -100, [1, 2]),
            location(-11, "Picnic Point", -101, [3]),
            location(-12, "Harbor", -102, [4]),
            location(-13, "No Map", None, [1]),
        ]
        replies = {"/api/resourcecategory": CATEGORIES, "/api/resourceLocation": rows}
        result = camis.load(conn, "WA", fetcher=lambda c, pid, url: json.dumps(replies[urlparse(url).path]))
        self.assertEqual(result, {"parks": 1})
        row = conn.execute("SELECT name, state, endpoint, lat, lon, url FROM facilities").fetchone()
        self.assertEqual(tuple(row)[:5], ("Deception Pass State Park", "WA", "-100", 47.5, -122.25))
        self.assertIn("resourceLocationId=-10", row["url"])

    def test_month_walks_every_map_and_asks_the_next_category_for_sites_the_first_did_not_answer(self):
        conn = setup_db()
        upsert_provider(conn, "camis:WA", "Washington", "camis", "https://wa.test")
        fid = upsert_facility(conn, "camis:WA", "-10", "campground", "-100", "Deception Pass")
        facility = conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()
        provider = conn.execute("SELECT * FROM providers WHERE id='camis:WA'").fetchone()
        resources = {"7": resource("A1", 1), "8": resource("Yurt 1", 2), "9": resource("Shelter", 3)}
        grids = {
            (-100, "0"): {"resourceAvailabilities": {}, "mapLinkAvailabilities": {"-200": [0]}},
            (-200, "0"): {
                "resourceAvailabilities": {"7": days(0, 1, 2), "8": days(5, 5, 5), "9": days(0, 0, 0)},
                "mapLinkAvailabilities": {},
            },
            (-100, "1"): {"resourceAvailabilities": {}, "mapLinkAvailabilities": {"-200": [0]}},
            (-200, "1"): {
                "resourceAvailabilities": {"7": days(5, 5, 5), "8": days(1, 3, 4), "9": days(5, 5, 5)},
                "mapLinkAvailabilities": {},
            },
        }
        asked = []

        def fetcher(c, pid, url, body):
            parsed = urlparse(url)
            if parsed.path == "/api/resourcecategory":
                return json.dumps(CATEGORIES)
            if parsed.path == "/api/resourcelocation/resources":
                return json.dumps(resources)
            q = parse_qs(parsed.query)
            asked.append((int(q["mapId"][0]), q["bookingCategoryId"][0], q["startDate"][0], q["endDate"][0]))
            return json.dumps(grids[(int(q["mapId"][0]), q["bookingCategoryId"][0])])

        nights, _, _, requests = camis.read_month(conn, provider, facility, "2026-12", date(2026, 12, 29), fetcher)
        self.assertEqual(requests, 6)
        self.assertEqual({a[1] for a in asked}, {"0", "1"})
        self.assertEqual((asked[0][2], asked[0][3]), ("2026-12-29", "2026-12-31"))
        got = {(n["unit"], n["night"]): (n["status"], n["unit_type"]) for n in nights}
        self.assertEqual(
            got,
            {
                ("7", "2026-12-29"): ("available", "Campsite"),
                ("7", "2026-12-30"): ("reserved", "Campsite"),
                ("7", "2026-12-31"): ("closed", "Campsite"),
                ("8", "2026-12-29"): ("reserved", "Yurt"),
                ("8", "2026-12-30"): ("walk_up", "Yurt"),
                ("8", "2026-12-31"): ("closed", "Yurt"),
            },
        )

    def test_a_month_starts_today_and_ends_on_its_last_day(self):
        self.assertEqual(camis.span("2027-01", TODAY), (date(2027, 1, 1), date(2027, 1, 31)))
        self.assertEqual(camis.span("2026-12", TODAY)[0], TODAY)
