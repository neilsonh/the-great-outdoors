import json
import unittest
from datetime import date, datetime, timedelta

from great_outdoors.camping.collectors.state import newjersey
from great_outdoors.core.db import upsert_facility, upsert_provider
from tests.helpers import setup_db

SEARCH = (
    'var locationModel = [{"LocationId":19,"Name":"WHARTON STATE FOREST","ParkPassOnly":false},'
    '{"LocationId":30,"Name":"LIBERTY STATE PARK","ParkPassOnly":true}];'
)
CABIN = {
    "SiteId": 1482,
    "Name": "Atsion Cabins",
    "ShortName": "Atsion Cabin 1",
    "SiteTypes": [{"TypeId": 1, "Name": "Cabin"}],
}
PICNIC = {
    "SiteId": 900,
    "Name": "Batsto",
    "ShortName": "Pavilion",
    "SiteTypes": [{"TypeId": 14, "Name": "Picnic Shelter"}],
}
DETAILS = (
    f"var siteIcons = {json.dumps([CABIN, PICNIC])};"
    '<form action="/DEP/NJOutdoors/Park/Details" method="post">'
    '<input name="__RequestVerificationToken" type="hidden" value="tok" /></form>'
)


def stamp(day):
    return f"/Date({int(datetime(day.year, day.month, day.day, tzinfo=newjersey.EASTERN).timestamp() * 1000)})/"


OPEN = dict.fromkeys(newjersey.KNOWN_FLAGS, False)


def reply(start, flags):
    days = [{"Date": stamp(start + timedelta(days=i)), **OPEN, **f} for i, f in enumerate(flags)]
    sites = [{"SiteDetails": CABIN, "Dates": days}, {"SiteDetails": PICNIC, "Dates": days}]
    return json.dumps({"success": True, "sites": sites})


class NewJerseyTests(unittest.TestCase):
    def test_parks_that_only_sell_passes_are_skipped(self):
        self.assertEqual([p["LocationId"] for p in newjersey.parse_parks(SEARCH)], [19])

    def test_picnic_shelters_are_not_overnight_sites(self):
        self.assertEqual([s["SiteId"] for s in newjersey.parse_sites(DETAILS)], [1482])

    def test_dates_are_read_as_eastern_nights(self):
        self.assertEqual(newjersey.night_of("/Date(1799557200000)/"), "2027-01-10")

    def test_a_night_with_a_flag_we_do_not_know_is_unknown(self):
        self.assertEqual(newjersey.status_of(OPEN), "available")
        self.assertEqual(newjersey.status_of({}), "available")
        self.assertEqual(newjersey.status_of(OPEN | {"OnHold": True}), "unknown")
        self.assertEqual(newjersey.status_of({"Booked": True}), "reserved")
        self.assertEqual(newjersey.status_of({"Inactive": True}), "closed")

    def test_a_park_page_without_its_site_list_is_a_layout_change(self):
        conn = setup_db()
        upsert_provider(conn, "newjersey", "New Jersey", "newjersey", newjersey.BASE)
        fid = upsert_facility(conn, "newjersey", "19", "campground", "units", "Wharton")
        facility = conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()
        provider = conn.execute("SELECT * FROM providers WHERE id='newjersey'").fetchone()
        with self.assertRaisesRegex(IOError, "layout changed: no siteIcons"):
            newjersey.read_month(conn, provider, facility, "2027-01", date(2026, 12, 13), lambda *a: "<html></html>")
        empty = DETAILS.replace(json.dumps([CABIN, PICNIC]), "[]")
        fetcher = lambda c, pid, url, body: empty if body is None else json.dumps({"success": True, "sites": []})
        nights, _, _, _ = newjersey.read_month(conn, provider, facility, "2027-01", date(2026, 12, 13), fetcher)
        self.assertEqual(nights, [])

    def test_inventory_keeps_parks_with_overnight_sites(self):
        conn = setup_db()
        pages = {newjersey.SEARCH: SEARCH, newjersey.DETAILS.format(park=19): DETAILS}
        result = newjersey.load(conn, fetcher=lambda c, pid, url: pages[url.removeprefix(newjersey.BASE)])
        self.assertEqual(result, {"parks": 1})
        row = conn.execute("SELECT ext_id, name, state FROM facilities").fetchone()
        self.assertEqual(tuple(row), ("19", "Wharton State Forest", "NJ"))

    def test_a_month_posts_one_window_per_thirty_days(self):
        conn = setup_db()
        upsert_provider(conn, "newjersey", "New Jersey", "newjersey", newjersey.BASE)
        fid = upsert_facility(conn, "newjersey", "19", "campground", "units", "Wharton")
        facility = conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()
        provider = conn.execute("SELECT * FROM providers WHERE id='newjersey'").fetchone()
        posted = []

        def fetcher(c, pid, url, body):
            if body is None:
                return DETAILS
            posted.append(body)
            start = date(int(body["fromDate"][6:]), int(body["fromDate"][:2]), int(body["fromDate"][3:5]))
            return reply(start, [{"Booked": True}, {"ClosedSeasonal": True}, {}])

        nights, _, _, requests = newjersey.read_month(conn, provider, facility, "2027-01", date(2026, 12, 13), fetcher)
        self.assertEqual(
            [(b["fromDate"], b["__RequestVerificationToken"]) for b in posted],
            [("01/01/2027", "tok"), ("01/31/2027", "tok")],
        )
        self.assertEqual(requests, 3)
        self.assertEqual({n["unit"] for n in nights}, {"1482"})
        self.assertEqual(
            [(n["night"], n["status"]) for n in nights],
            [
                ("2027-01-01", "reserved"),
                ("2027-01-02", "closed"),
                ("2027-01-03", "available"),
                ("2027-01-31", "reserved"),
            ],
        )
        self.assertEqual(
            (nights[0]["name"], nights[0]["loop"], nights[0]["unit_type"]), ("Atsion Cabin 1", "Atsion Cabins", "Cabin")
        )
