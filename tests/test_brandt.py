import json
import unittest
from datetime import date

from great_outdoors.collectors.state import brandt
from great_outdoors.db import upsert_facility, upsert_provider
from tests.helpers import setup_db


def site(uid, kind, online=True, slot=False, active=True):
    return {
        "UnitID": uid,
        "UnitDesc": f"Site {uid}",
        "UnitType": kind,
        "ReservableOnline": online,
        "IsTimeSlot": slot,
        "IsActive": active,
    }


def details(*sites):
    return "<script>var facilityName = 'X'; var sites = " + json.dumps(list(sites)) + ";\nvar other = 1;</script>"


def unit_reply(uid, taken=(), closed=(), last="2027-12-31"):
    days = [f"{d}T00:00:00" for d in taken]
    inner = {
        "UnitId": uid,
        "UnavailableDates": days + [f"{d}T00:00:00" for d in closed],
        "BlackoutDates": [f"{d}T00:00:00" for d in closed],
        "MaxArrivalDate": f"{last}T00:00:00",
    }
    return json.dumps({"d": json.dumps(inner)})


SEARCH = (
    '<div class="facilitycard" data-facility-id="13" title="Custer State Park"></div>'
    "<div data-facilityid='13' data-latitude='43.7' data-longitude='-103.4'></div>"
    '<div class="facilitycard" data-facility-id="99" title="Golf Club"></div>'
)


class BrandtTests(unittest.TestCase):
    def setUp(self):
        brandt._recent.clear()

    def test_only_sites_you_can_sleep_at_and_book_online_are_read(self):
        page = details(
            site(1, "Cabin Deluxe"),
            site(2, "Campsite Premium", online=False),
            site(3, "Pavilion Type 1", slot=True),
            site(4, "Campsite Improved", active=False),
            site(5, "Meeting Room Type 2"),
        )
        self.assertEqual([s["UnitID"] for s in brandt.parse_sites(page)], [1])
        self.assertEqual(brandt.parse_sites("<html>no sites</html>"), [])

    def test_parks_without_bookable_sites_are_left_out(self):
        conn = setup_db()
        pages = {
            brandt.SEARCH: SEARCH,
            "/FacilityDetails.aspx?facID=13": details(site(1, "Campsite Premium")),
            "/FacilityDetails.aspx?facID=99": details(site(9, "Equipment Rental", slot=True)),
        }
        base = brandt.SYSTEMS["SD"]["base"]
        result = brandt.load(conn, "SD", fetcher=lambda c, pid, url: pages[url.removeprefix(base)])
        self.assertEqual(result, {"parks": 1})
        row = conn.execute("SELECT name, state, lat, lon FROM facilities WHERE provider_id='brandt:SD'").fetchone()
        self.assertEqual(tuple(row), ("Custer State Park", "SD", 43.7, -103.4))

    def test_each_night_is_closed_booked_not_yet_open_or_free(self):
        conn = setup_db()
        upsert_provider(conn, "brandt:SD", "South Dakota", "brandt", "https://sd.test")
        fid = upsert_facility(conn, "brandt:SD", "13", "campground", "units", "Custer")
        facility = conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()
        provider = conn.execute("SELECT * FROM providers WHERE id='brandt:SD'").fetchone()
        asked = []

        def fetcher(c, pid, url, body):
            asked.append(url)
            if body is None:
                return details(site(664, "Cabin"))
            return unit_reply(664, taken=["2026-12-29"], closed=["2026-12-30"], last="2026-12-30")

        nights, _, _, requests = brandt.read_month(conn, provider, facility, "2026-12", date(2026, 12, 28), fetcher)
        self.assertEqual(
            {n["night"]: n["status"] for n in nights},
            {"2026-12-28": "available", "2026-12-29": "reserved", "2026-12-30": "closed", "2026-12-31": "not_released"},
        )
        self.assertEqual(nights[0]["unit_type"], "Cabin")
        self.assertEqual(requests, 2)
        _, _, _, again = brandt.read_month(conn, provider, facility, "2027-01", date(2026, 12, 28), fetcher)
        self.assertEqual((again, len(asked)), (0, 2))
