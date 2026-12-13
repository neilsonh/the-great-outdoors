import unittest
import unittest.mock
from collections import Counter
from datetime import date

from great_outdoors.collectors.state import colorado as co
from tests.helpers import FIXTURES


class ColoradoTests(unittest.TestCase):
    def grid(self):
        return (FIXTURES / "co_calendar.html").read_text()

    def test_cell_kind_decides_the_status(self):
        nights = co.parse_calendar(self.grid(), date(2027, 6, 1))
        self.assertEqual(len(nights), 2 * 14)
        self.assertEqual(
            (nights[0]["unit"], nights[0]["name"], nights[0]["loop"], nights[0]["status"]),
            ("4075", "1002", "Five Points", "available"),
        )
        self.assertEqual(Counter(n["status"] for n in nights), {"available": 17, "reserved": 10, "closed": 1})

    def test_calendar_for_the_wrong_dates_is_refused(self):
        with self.assertRaises(ValueError):
            co.parse_calendar(self.grid(), date(2027, 6, 2))

    def test_parks_get_their_names_from_the_list(self):
        parks = co.parse_parks((FIXTURES / "co_parks.html").read_text())
        self.assertEqual(
            parks,
            [
                {"park_id": "50067", "name": "Arkansas Headwaters Recreation Area"},
                {"park_id": "50019", "name": "Boyd Lake State Park"},
            ],
        )

    def test_paging_label(self):
        self.assertEqual(co.page_of("Page 2 of 6"), (2, 6))
        self.assertEqual(co.page_of(""), (1, 1))

    def test_month_pages_are_matched_to_their_two_weeks(self):
        def fetcher(conn, source, url, body, action):
            self.assertEqual(
                url, "https://www.cpwshop.com/camping/park/r/campgroundDetails.page?parkID=50067&tab=calendar"
            )
            return [self.grid(), self.grid()]

        nights, pages = co.fetch_month(
            None, {"id": "colorado"}, {"ext_id": "50067"}, "2027-06", date(2027, 5, 1), fetcher
        )
        self.assertEqual(len(pages), 2)
        self.assertEqual(min(n["night"] for n in nights), "2027-06-01")

    def test_all_closed_far_out_means_not_released(self):
        closed = self.grid().replace("statuscontaineravailbeyongstay", "statuscontainernotavail")
        closed = closed.replace("statuscontainerreserved", "statuscontainernotavail")
        closed = closed.replace('"statuscontaineravail"', '"statuscontainernotavail"')
        nights, _ = co.fetch_month(
            None, {"id": "colorado"}, {"ext_id": "50067"}, "2027-06", date(2026, 12, 12), lambda *a, **k: [closed]
        )
        self.assertEqual({n["status"] for n in nights}, {"not_released"})
