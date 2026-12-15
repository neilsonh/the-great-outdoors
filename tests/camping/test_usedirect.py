import json
import unittest
import unittest.mock
from collections import Counter
from datetime import timedelta

from great_outdoors.camping import collect, rank
from great_outdoors.camping.collectors.state import usedirect
from great_outdoors.camping.schedule import ensure_plan
from great_outdoors.core.db import now, upsert_facility, upsert_provider
from tests.helpers import AT, TODAY, setup_db


class UseDirectTests(unittest.TestCase):
    def test_a_reply_without_a_facility_is_a_layout_change(self):
        with self.assertRaisesRegex(ValueError, "layout changed"):
            usedirect.parse(json.dumps({"Message": "An error has occurred."}), "2026-12")
        self.assertEqual(usedirect.parse(json.dumps({"Facility": {"Units": {}}}), "2026-12"), [])

    def test_slices_map_to_statuses(self):
        slices = {
            "a": {"Date": "2026-12-10", "IsFree": True},
            "b": {"Date": "2026-12-11", "ReservationId": 9},
            "c": {"Date": "2026-12-12", "IsBlocked": True},
            "d": {"Date": "2026-12-13", "IsWalkin": True},
            "e": {"Date": "2027-01-01", "IsFree": True},
        }
        text = json.dumps(
            {"Facility": {"Units": {"1": {"UnitId": 43, "ShortName": "EN01", "Name": "Cabin EN01", "Slices": slices}}}}
        )
        got = {n["night"]: n["status"] for n in usedirect.parse(text, "2026-12")}
        self.assertEqual(
            got, {"2026-12-10": "available", "2026-12-11": "reserved", "2026-12-12": "closed", "2026-12-13": "walk_up"}
        )

    def test_month_is_split_into_windows_the_grid_will_fill(self):
        reqs = usedirect.requests_for("https://x.test/", "590", "2026-12", TODAY)
        self.assertEqual(reqs[0][0], "https://x.test/rdr/search/grid")
        spans = [(json.loads(b)["StartDate"], json.loads(b)["EndDate"]) for _, b in reqs]
        self.assertEqual(spans, [("12-07-2026", "12-27-2026"), ("12-28-2026", "12-31-2026")])
        spans = [
            (json.loads(b)["StartDate"], json.loads(b)["EndDate"])
            for _, b in usedirect.requests_for("https://x.test/", "590", "2027-01", TODAY)
        ]
        self.assertEqual(spans, [("01-01-2027", "01-21-2027"), ("01-22-2027", "01-31-2027")])


class DayUseTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        upsert_provider(self.conn, "usedirect:X", "X", "usedirect", "https://x.test/")
        self.fid = upsert_facility(self.conn, "usedirect:X", "7", "campground", "grid", "Lakeside")
        ensure_plan(self.conn, TODAY, AT)

    def step(self, *use_types, month="2027-01"):
        units = {
            str(i): {
                "UnitId": i,
                "Name": "x",
                "UseType": use,
                "Slices": {"a": {"Date": f"{month}-05", "IsFree": True}},
            }
            for i, use in enumerate(use_types)
        }
        one = lambda sql, *a: self.conn.execute(sql, a).fetchone()
        task = dict(one("SELECT * FROM fetch_plan WHERE facility_id=? AND month=?", self.fid, month))
        provider = one("SELECT * FROM providers WHERE id='usedirect:X'")
        facility = one("SELECT * FROM facilities WHERE id=?", self.fid)
        grid = json.dumps({"Facility": {"Units": units}})
        collect.step(self.conn, provider, facility, task, TODAY, Counter(), Counter(), lambda *a: grid)
        return (
            one("SELECT overnight FROM facilities WHERE id=?", self.fid)[0],
            one("SELECT SUM(available) FROM night_counts WHERE facility_id=?", self.fid)[0],
        )

    def soonest(self):
        return self.conn.execute("SELECT MIN(next_due) FROM fetch_plan WHERE facility_id=?", (self.fid,)).fetchone()[0]

    def test_only_overnight_sites_are_counted(self):
        self.assertEqual(self.step(4, 4, 8), (1, 2))

    def test_a_day_use_place_drops_its_nights_and_is_checked_monthly(self):
        self.step(4)
        self.assertEqual(self.step(8, 8), (0, None))
        self.assertGreater(self.soonest(), (TODAY + timedelta(days=20)).isoformat())

    def test_a_place_that_gains_campsites_comes_back(self):
        self.step(8)
        self.assertEqual(self.step(8, 4), (1, 1))
        self.assertLessEqual(self.soonest(), now())

    def test_a_watched_day_use_place_keeps_its_sites(self):
        self.conn.execute("INSERT INTO watches (facility_id, created_at) VALUES (?, ?)", (self.fid, AT))
        self.assertEqual(self.step(8)[1], 1)

    def test_no_sites_in_any_month_means_nothing_to_book_but_one_empty_month_does_not(self):
        self.assertEqual(self.step(), (None, None))
        self.assertEqual(rank.no_sites(self.conn), 0)
        for (month,) in self.conn.execute("SELECT month FROM fetch_plan WHERE facility_id=?", (self.fid,)).fetchall():
            self.step(month=month)
        self.assertEqual(rank.no_sites(self.conn), 1)
        self.assertEqual(self.step(4), (1, 1))


class FairfaxTests(unittest.TestCase):
    def test_only_fairfax_campgrounds_are_kept(self):
        conn = setup_db()
        system = next(s for s in usedirect.systems() if s["name"] == "FairfaxCountyParks")
        places = [{"PlaceId": 1, "Name": "Burke Lake Park", "State": "VA"}]
        facilities = [
            {"FacilityId": 10, "PlaceId": 1, "Name": "Campgrounds", "AllowWebBooking": True},
            {"FacilityId": 11, "PlaceId": 1, "Name": "Picnics and Shelters", "AllowWebBooking": True},
            {"FacilityId": 12, "PlaceId": 1, "Name": "Birthday Party", "AllowWebBooking": True},
        ]
        replies = iter([json.dumps(places), json.dumps(facilities)])
        with unittest.mock.patch.object(usedirect, "fetch", lambda *a, **k: next(replies)):
            loaded = usedirect.load_system(conn, system)
        tiers = dict(conn.execute("SELECT ext_id, tier FROM facilities").fetchall())
        self.assertEqual(tiers, {"10": "broad", "11": "off", "12": "off"})
        self.assertEqual(loaded["facilities"], 1)
