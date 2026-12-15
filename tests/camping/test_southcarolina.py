import unittest
import unittest.mock
from collections import Counter
from datetime import date

from great_outdoors.camping.collectors.state import southcarolina as sc
from great_outdoors.core import fetch
from tests.helpers import FIXTURES, setup_db


class SouthCarolinaTests(unittest.TestCase):
    def grid(self):
        return (FIXTURES / "sc_calendar.html").read_text()

    def test_calendar_price_is_open_and_blank_is_taken(self):
        nights = sc.parse_grid(self.grid(), date(2026, 12, 13))
        self.assertEqual(len(nights), 2 * 14)
        self.assertEqual(
            (nights[0]["unit"], nights[0]["name"], nights[0]["status"]), ("1009", "Campsite 1", "available")
        )
        self.assertEqual(Counter(n["status"] for n in nights), {"available": 26, "reserved": 2})

    def test_calendar_for_the_wrong_dates_is_refused(self):
        with self.assertRaises(ValueError):
            sc.parse_grid(self.grid(), date(2026, 12, 14))

    def test_a_table_without_date_headers_is_a_layout_change(self):
        page = self.grid()
        page = page[: page.index("<thead>")] + page[page.index("<tbody") :]
        with self.assertRaisesRegex(IOError, "southcarolina: layout changed"):
            sc.parse_grid(page, date(2026, 12, 13))

    def test_a_table_with_headers_but_no_sites_is_empty(self):
        page = self.grid()
        page = page[: page.index("<tbody")] + "<tbody></tbody></table></body></html>"
        self.assertEqual(sc.parse_grid(page, date(2026, 12, 13)), [])

    def test_january_headers_have_no_leading_zero(self):
        page = self.grid().replace("<span>12/13</span>", "<span>1/3</span>")
        self.assertEqual(sc.parse_grid(page, date(2027, 1, 3))[0]["night"], "2027-01-03")

    def test_call_center_only_sites_are_not_open_online(self):
        page = self.grid().replace('<td class="sold ">', '<td class="ctr ">')
        self.assertIn("closed", {n["status"] for n in sc.parse_grid(page, date(2026, 12, 13))})

    def test_first_come_first_served_sites_are_walk_up(self):
        page = self.grid().replace('<td class="sold ">', '<td class="fcfs ">')
        self.assertIn("walk_up", {n["status"] for n in sc.parse_grid(page, date(2026, 12, 13))})

    def test_only_parks_with_camping_are_listed(self):
        parks = sc.parse_parks((FIXTURES / "sc_home.html").read_text())
        self.assertEqual([p["slug"] for p in parks], ["aiken", "andrew-jackson"])

    def test_inventory_adds_each_park_as_a_campground(self):
        conn = setup_db()
        home = (FIXTURES / "sc_home.html").read_text()
        self.assertEqual(sc.load(conn, fetcher=lambda c, pid, url: home), {"parks": 2})
        row = conn.execute("SELECT name, state, url FROM facilities WHERE ext_id='aiken'").fetchone()
        self.assertEqual(tuple(row), ("Aiken", "SC", "https://reserve.southcarolinaparks.com/aiken/camping/"))

    def test_a_month_is_one_visit_with_a_post_per_two_weeks(self):
        asked = []

        def fetcher(conn, source, url, body, forms):
            asked.append((source, url, forms))
            return [self.grid()] + ["<html>nothing yet</html>"] * (len(forms[1]) - 1)

        provider, facility = {"id": "southcarolina"}, {"ext_id": "aiken"}
        with self.assertRaises(IOError):
            sc.fetch_month(None, provider, facility, "2026-12", date(2026, 12, 12), fetcher)
        self.assertEqual(asked[0][1], "https://reserve.southcarolinaparks.com/aiken/camping/")
        self.assertEqual(
            asked[0][2], ("resForm", [{"view": "parkwide", "pwFromDate": d} for d in ("2026-12-13", "2026-12-27")])
        )

    def test_no_calendar_far_out_means_not_released(self):
        def fetcher(conn, source, url, body, forms):
            return ["<html>no table</html>"] * len(forms[1])

        nights, pages = sc.fetch_month(
            None, {"id": "southcarolina"}, {"ext_id": "aiken"}, "2027-12", date(2026, 12, 13), fetcher
        )
        self.assertEqual(len(nights), 31)
        self.assertEqual({n["status"] for n in nights}, {"not_released"})

    def test_tonight_is_skipped_since_same_day_goes_through_the_park(self):
        self.assertEqual(sc.windows("2026-12", date(2026, 12, 12))[0], date(2026, 12, 13))

    def test_its_own_lock_and_chrome_profile(self):
        self.assertEqual(fetch.group(sc.SOURCE), "southcarolina")
