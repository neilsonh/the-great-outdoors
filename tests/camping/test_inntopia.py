import json
import unittest
from datetime import date

from great_outdoors.camping.collectors.state import inntopia
from tests.helpers import setup_db

BOX = (37.1, -82.7, 40.7, -77.7)


def product(pid, name, quantity):
    return {"ProductId": pid, "ProductName": name, "Quantity": quantity}


class InntopiaTests(unittest.TestCase):
    def test_every_night_is_asked_and_fridays_also_as_a_weekend(self):
        asked = inntopia.stays("2027-01", date(2027, 1, 27))
        self.assertEqual(
            asked,
            [
                (date(2027, 1, 27), 1),
                (date(2027, 1, 28), 1),
                (date(2027, 1, 29), 1),
                (date(2027, 1, 29), 2),
                (date(2027, 1, 30), 1),
                (date(2027, 1, 31), 1),
            ],
        )

    def test_listing_tiles_keep_points_inside_the_state(self):
        page = (
            '<div data-supplier-id="1" data-sort-rank="3" data-name="Babcock State Park" data-lat-lng="38.01,-80.94">'
            '<div data-supplier-id="2" data-name="Bluestone State Park Shelters" data-lat-lng="45.92,-120.68">'
        )
        tiles = inntopia.parse_tiles(page, BOX)
        self.assertEqual(tiles["1"]["lat"], 38.01)
        self.assertEqual((tiles["2"]["lat"], tiles["2"]["lon"]), (None, None))

    def test_a_reply_that_is_not_a_list_is_a_layout_change(self):
        with self.assertRaisesRegex(ValueError, "layout changed"):
            inntopia.parse_products('{"error": "x"}')

    def test_rooms_left_are_open_and_the_rest_booked(self):
        known = {"29": {"name": "Canyon View, King", "quantity": 3}, "30": {"name": "Site 4, Electric", "quantity": 1}}
        found = {"2027-01-10": {"29": {"name": "Canyon View, King", "quantity": 1}}}
        nights = inntopia.nights_for(found, known)
        statuses = sorted((n["unit"], n["status"]) for n in nights)
        self.assertEqual(
            statuses, [("29#1", "available"), ("29#2", "reserved"), ("29#3", "reserved"), ("30#1", "reserved")]
        )

    def test_nights_outside_the_open_season_are_closed(self):
        known = {"30": {"name": "Site 4", "quantity": 1}}
        found = {
            "2027-04-01": {},
            "2027-04-15": {"30": {"name": "Site 4", "quantity": 1}},
            "2027-04-16": {},
            "2027-04-17": {"30": {"name": "Site 4", "quantity": 1}},
            "2027-04-30": {},
        }
        by_night = {n["night"]: n["status"] for n in inntopia.nights_for(found, known)}
        self.assertEqual(
            by_night,
            {
                "2027-04-01": "closed",
                "2027-04-15": "available",
                "2027-04-16": "reserved",
                "2027-04-17": "available",
                "2027-04-30": "closed",
            },
        )

    def test_a_month_remembers_sites_and_merges_the_weekend_stay(self):
        conn = setup_db()
        from great_outdoors.core.db import upsert_facility, upsert_provider

        upsert_provider(conn, "inntopia:WV", "WV", "inntopia", "https://book.test", "https://wv.test", "WV")
        fid = upsert_facility(conn, "inntopia:WV", "11067291", "campground", "products", "Babcock Electric")
        provider = conn.execute("SELECT * FROM providers WHERE id='inntopia:WV'").fetchone()
        facility = conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()

        def fetcher(c, pid, url, body):
            weekend = "arrivalDate=2027-01-29&departureDate=2027-01-31" in url
            single_saturday = "arrivalDate=2027-01-30&departureDate=2027-01-31" in url
            if single_saturday:
                return "[]"
            return json.dumps([product(5, "Site 5, Electric", 1)] + ([product(6, "Site 6", 1)] if weekend else []))

        nights, _, _, requests = inntopia.read_month(conn, provider, facility, "2027-01", date(2027, 1, 29), fetcher)
        self.assertEqual(requests, 4)
        by = {(n["unit"], n["night"]): n["status"] for n in nights}
        self.assertEqual(by[("5#1", "2027-01-30")], "available")
        self.assertEqual(by[("6#1", "2027-01-30")], "available")
        self.assertEqual(by[("6#1", "2027-01-31")], "reserved")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM units WHERE facility_id=?", (fid,)).fetchone()[0], 2)
