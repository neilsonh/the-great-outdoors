import unittest
from datetime import date

from great_outdoors.camping.collectors.state import maine
from great_outdoors.core.db import upsert_facility, upsert_provider
from tests.helpers import setup_db

HOME = (
    '<form method="post" action="new-step01"><select name="park" id="park"><option value="">Select</option>'
    '<option value="Lily Bay" >Lily Bay</option><option value="Sebago Lake" >Sebago Lake</option></select></form>'
)
CLOSED = "<p>You must search within the reservation season dates (5/18/2026 - 9/13/2026).</p>"

NOTICE = "<p>The Campground Reservations Call Center is closed\n for the season.</p>"


class MaineTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()

    def test_every_park_is_listed_with_its_location_and_the_booking_site(self):
        self.assertEqual(maine.load(self.conn, fetcher=lambda c, pid, url: HOME), {"parks": 2})
        rows = self.conn.execute("SELECT ext_id, name, state, lat, url FROM facilities ORDER BY ext_id").fetchall()
        self.assertEqual(
            [tuple(r) for r in rows],
            [
                ("Lily Bay", "Lily Bay State Park", "ME", 45.568853, maine.BOOKING),
                ("Sebago Lake", "Sebago Lake State Park", "ME", 43.912, maine.BOOKING),
            ],
        )

    def read(self, reply, home=HOME):
        upsert_provider(self.conn, "maine", "Maine", "maine", maine.BASE)
        fid = upsert_facility(self.conn, "maine", "Sebago Lake", "campground", "units", "Sebago Lake State Park")
        facility = self.conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()
        provider = self.conn.execute("SELECT * FROM providers WHERE id='maine'").fetchone()
        posted = []

        def fetcher(c, pid, url, body):
            posted.append(body)
            return home if body is None else reply

        return maine.read_month(self.conn, provider, facility, "2027-01", date(2026, 12, 13), fetcher), posted

    def test_out_of_season_reads_find_nothing_to_book(self):
        (nights, _, key, requests), posted = self.read(CLOSED)
        self.assertEqual((nights, key, requests), ([], "[]", 2))
        self.assertEqual(posted[1], {"park": "Sebago Lake", "datepicker": "01/01/2027", "submit": "Search"})

    def test_an_open_season_fails_loudly_until_its_calendar_is_read(self):
        with self.assertRaisesRegex(IOError, "calendar reader isn't built yet"):
            self.read("<table>a real grid</table>")

    def test_the_closed_for_the_season_notice_means_nothing_to_book(self):
        (nights, _, key, requests), posted = self.read("", home=NOTICE)
        self.assertEqual((nights, key, requests, posted), ([], "[]", 1, [None]))

    def test_a_home_page_with_neither_form_nor_notice_fails_loudly(self):
        with self.assertRaisesRegex(IOError, "no search form and no closed notice"):
            self.read("", home="<p>Welcome</p>")
