import unittest
import unittest.mock
from collections import Counter
from datetime import date

from great_outdoors.camping.collectors.state import reserveamerica as ra
from great_outdoors.camping.schedule import ensure_plan
from great_outdoors.core import fetch
from great_outdoors.core.db import save_night_counts, upsert_facility, upsert_provider
from great_outdoors.core.names import state_code
from great_outdoors.core.net import OutOfTime
from tests.helpers import AT, FIXTURES, TODAY, ra_calendar, ra_row, setup_db


class ReserveAmericaTests(unittest.TestCase):
    def test_calendar_letters_become_statuses_by_night(self):
        page = ra_calendar(8, 1, [ra_row("101", "A01", "North Loop", "arxwz")])
        nights = ra.parse_calendar(page, date(2026, 12, 8))
        self.assertEqual(
            [(n["unit"], n["night"], n["status"]) for n in nights][:4],
            [
                ("101", "2026-12-08", "available"),
                ("101", "2026-12-09", "reserved"),
                ("101", "2026-12-10", "closed"),
                ("101", "2026-12-11", "walk_up"),
            ],
        )
        self.assertEqual((nights[0]["name"], nights[0]["loop"], nights[4]["status"]), ("A01", "North Loop", "unknown"))

    def test_call_the_park_counts_as_closed_and_unknown_letters_carry_the_legend(self):
        legend = (
            "<div class='calendarLegend'><div class='status P' title='Call the park.'>P</div>"
            "<div class='status Q' title='Something new'>Q</div></div>"
        )
        page = ra_calendar(8, 1, [ra_row("101", "A01", "North Loop", "pq")]) + legend
        nights = ra.parse_calendar(page, date(2026, 12, 8))
        self.assertEqual(
            [(n["status"], n["raw"]) for n in nights],
            [("closed", "p (Call the park.)"), ("unknown", "q (Something new)")],
        )

    def test_calendar_that_ignored_the_date_is_rejected(self):
        with self.assertRaises(ra.WrongDates):
            ra.parse_calendar(ra_calendar(1, 1, []), date(2026, 12, 8))

    def test_a_page_without_the_calendar_header_is_a_layout_change(self):
        with self.assertRaisesRegex(IOError, "layout changed: no #day01date"):
            ra.parse_calendar("<html><body>Service unavailable</body></html>", date(2026, 12, 8))

    def test_a_page_without_the_calendar_keeps_the_page_for_the_failure_log(self):
        page = "<html><body>Service unavailable</body></html>"
        with self.assertRaises(IOError) as raised:
            ra.parse_calendar(page, date(2026, 12, 8))
        self.assertEqual(raised.exception.page, page)

    def test_a_park_of_pavilions_only_is_day_use_and_switched_off(self):
        types = "".join(
            f"<div class='site_type_item_redesigned'><a href='/campsiteFilterAction.do?sitefilter={t}&startIdx=0'>{t} (0)</a></div>"
            for t in ("Pavilion", "Tent Shelter")
        )
        with self.assertRaises(ra.DayUseOnly):
            ra.parse_calendar(f"<html><body>{types}</body></html>", date(2026, 12, 8))
        conn = setup_db()
        upsert_provider(conn, "reserveamerica:NY", "New York", "reserveamerica", "https://ny.test")
        fid = upsert_facility(conn, "reserveamerica:NY", "6585", "campground", "calendar", "Seneca Lake State Park")
        provider = conn.execute("SELECT * FROM providers WHERE id='reserveamerica:NY'").fetchone()
        facility = {"id": fid, "ext_id": "6585"}
        nights, _ = ra.fetch_month(conn, provider, facility, "2027-02", TODAY, lambda *a, **k: types)
        self.assertEqual(nights, [])
        self.assertEqual(conn.execute("SELECT tier FROM facilities WHERE id = ?", (fid,)).fetchone()[0], "off")

    def test_a_park_with_camping_but_no_calendar_is_still_a_layout_change(self):
        types = "<div class='site_type_item_redesigned'><a href='/x.do?sitefilter=Lean-to&startIdx=0'>Lean-to</a></div>"
        with self.assertRaisesRegex(IOError, "layout changed"):
            ra.parse_calendar(types, date(2026, 12, 8))

    def test_a_park_with_no_matching_sites_is_empty(self):
        page = "<span id='resulttotal_dr_top'>0</span><div>No sites found</div>"
        self.assertEqual(ra.parse_calendar(page, date(2026, 12, 8)), [])
        self.assertEqual(ra.parse_calendar(ra_calendar(8, 0, []), date(2026, 12, 8)), [])

    def test_a_park_that_lists_no_sites_is_empty_unless_we_know_of_something_to_book(self):
        page = "<div class='matchSummary'>No matching site found</div><div>ALL (0)</div>"
        conn = setup_db()
        upsert_provider(conn, "reserveamerica:OR", "Oregon", "reserveamerica", "https://or.test")
        fid = upsert_facility(conn, "reserveamerica:OR", "7506", "campground", "calendar", "TouVelle")
        provider = conn.execute("SELECT * FROM providers WHERE id='reserveamerica:OR'").fetchone()
        facility = {"id": fid, "ext_id": "7506"}

        def read():
            return ra.fetch_month(conn, provider, facility, "2027-02", TODAY, lambda *a, **k: page)[0]

        add = "INSERT INTO night_counts (facility_id, night, closed, available, checked_at) VALUES (?, ?, ?, ?, '')"
        self.assertEqual(read(), [])
        conn.execute(add, (fid, "2027-02-01", 4, 0))
        self.assertEqual(read(), [])
        conn.execute(add, (fid, "2027-02-02", 0, 6))
        with self.assertRaisesRegex(IOError, "layout changed or no sites listed"):
            read()

    def test_a_place_booked_by_phone_or_lottery_is_never_asked_for(self):
        fetcher = unittest.mock.Mock()
        for park in ("1280083", "1280086"):
            read = ra.read_month(None, {"id": "reserveamerica:VT"}, {"ext_id": park}, "2027-01", TODAY, fetcher)
            self.assertEqual(read, ([], "", "[]", 0))
        fetcher.assert_not_called()

    def test_status_letter_is_found_whatever_classes_surround_it(self):
        row = ra_row("101", "A01", "Loop", "a").replace("'td status a'", "'td status sat r'")
        self.assertEqual(ra.parse_calendar(ra_calendar(8, 1, [row]), date(2026, 12, 8))[0]["status"], "reserved")
        bare = ra_row("101", "A01", "Loop", "a").replace("'td status a'", "'td status'")
        with self.assertRaisesRegex(ValueError, "status cell without a letter"):
            ra.parse_calendar(ra_calendar(8, 1, [bare]), date(2026, 12, 8))

    def test_real_calendars_parse(self):
        for code, sites in (("GA", 94), ("TX", 41)):
            with self.subTest(code):
                page = (FIXTURES / f"ra_calendar_{code}.html").read_text()
                nights = ra.parse_calendar(page, date(2026, 12, 9))
                self.assertTrue(nights)
                self.assertEqual(ra.total(page, "resulttotal_dr_top"), sites)

    def test_windows_start_today_and_cover_the_month(self):
        self.assertEqual(ra.windows("2026-12", TODAY), [date(2026, 12, 8), date(2026, 12, 22)])
        self.assertEqual(len(ra.windows("2027-02", TODAY)), 2)

    def test_month_pages_through_sites_and_windows(self):
        conn = setup_db()
        upsert_provider(conn, "reserveamerica:UT", "Utah", "reserveamerica", "https://ut.test")
        provider = conn.execute("SELECT * FROM providers WHERE id='reserveamerica:UT'").fetchone()
        urls = []

        def fetcher(c, source, url, body, browser=False):
            urls.append(url)
            start = int(url.split("calarvdate=")[1][3:5])
            idx = int(url.split("startIdx=")[1])
            return ra_calendar(start, 26, [ra_row(str(100 + idx), f"S{idx}", "Loop", "a" * 14)])

        nights, pages = ra.fetch_month(conn, provider, {"id": 1, "ext_id": "344291"}, "2027-01", TODAY, fetcher)
        self.assertEqual(len(pages), 6)
        self.assertEqual({n["unit"] for n in nights}, {"100", "125"})
        self.assertEqual(len(nights), 2 * 31)

    def test_a_park_too_big_for_one_turn_picks_up_where_it_stopped(self):
        conn = setup_db()
        upsert_provider(conn, "reserveamerica:OK", "Oklahoma", "reserveamerica", "https://ok.test")
        provider = conn.execute("SELECT * FROM providers WHERE id='reserveamerica:OK'").fetchone()
        urls = []
        turn = iter([4, 10])
        left = [next(turn)]

        def fetcher(c, source, url, body, browser=False):
            if not left[0]:
                raise OutOfTime(source)
            left[0] -= 1
            urls.append(url)
            start = int(url.split("calarvdate=")[1][3:5])
            idx = int(url.split("startIdx=")[1])
            return ra_calendar(start, 26, [ra_row(str(100 + idx), f"S{idx}", "Loop", "a" * 14)])

        park = {"id": 1, "ext_id": "1260040"}
        with self.assertRaises(OutOfTime):
            ra.read_month(conn, provider, park, "2027-01", TODAY, fetcher)
        left[0] = next(turn)
        nights, _, _, asked = ra.read_month(conn, provider, park, "2027-01", TODAY, fetcher)
        self.assertEqual((asked, len(urls), len(set(urls))), (2, 6, 6))
        self.assertEqual(len(nights), 2 * 31)
        left[0] = 10
        self.assertEqual(ra.read_month(conn, provider, park, "2027-01", TODAY, fetcher)[3], 6)

    def test_a_park_opened_for_the_first_time_is_asked_again_when_it_shows_today(self):
        conn = setup_db()
        upsert_provider(conn, "reserveamerica:UT", "Utah", "reserveamerica", "https://ut.test")
        provider = conn.execute("SELECT * FROM providers WHERE id='reserveamerica:UT'").fetchone()
        urls = []

        def fetcher(c, source, url, body, browser=False):
            urls.append(url)
            start = 8 if len(urls) == 1 else int(url.split("calarvdate=")[1][3:5])
            return ra_calendar(start, 1, [ra_row("100", "S1", "Loop", "r" * 14)])

        nights, pages = ra.fetch_month(conn, provider, {"id": 1, "ext_id": "343061"}, "2027-01", TODAY, fetcher)
        self.assertEqual((urls[0], len(pages)), (urls[1], 3))
        self.assertEqual(len(nights), 31)

    def test_past_the_booking_window_one_page_is_enough(self):
        conn = setup_db()
        upsert_provider(conn, "reserveamerica:OR", "Oregon", "reserveamerica", "https://or.test")
        provider = conn.execute("SELECT * FROM providers WHERE id='reserveamerica:OR'").fetchone()
        urls = []

        def fetcher(c, source, url, body, browser=False):
            urls.append(url)
            start = int(url.split("calarvdate=")[1][3:5])
            return ra_calendar(start, 300, [ra_row("1", "A1", "Loop", "x" * 14)])

        nights, pages = ra.fetch_month(conn, provider, {"id": 1, "ext_id": "402165"}, "2027-07", TODAY, fetcher)
        self.assertEqual(len(urls), 1)
        self.assertEqual({n["status"] for n in nights}, {"not_released"})

    def test_a_closed_page_inside_the_window_is_still_fetched_in_full(self):
        conn = setup_db()
        upsert_provider(conn, "reserveamerica:OR", "Oregon", "reserveamerica", "https://or.test")
        provider = conn.execute("SELECT * FROM providers WHERE id='reserveamerica:OR'").fetchone()

        def fetcher(c, source, url, body, browser=False):
            start = int(url.split("calarvdate=")[1][3:5])
            return ra_calendar(start, 30, [ra_row("1", "A1", "Loop", "x" * 14)])

        nights, pages = ra.fetch_month(conn, provider, {"id": 1, "ext_id": "402165"}, "2027-01", TODAY, fetcher)
        self.assertEqual(len(pages), 6)
        self.assertEqual({n["status"] for n in nights}, {"closed"})

    def test_months_past_the_next_two_are_not_planned(self):
        conn = setup_db()
        upsert_provider(conn, "reserveamerica:OR", "Oregon", "reserveamerica", "https://or.test")
        fid = upsert_facility(conn, "reserveamerica:OR", "402165", "campground", "camp", "South Beach")
        save_night_counts(conn, fid, [{"night": "2027-09-01", "status": "closed"}], AT)
        ensure_plan(conn, TODAY, AT)
        planned = [
            r[0] for r in conn.execute("SELECT month FROM fetch_plan WHERE facility_id=? ORDER BY month", (fid,))
        ]
        self.assertEqual((planned[0], planned[-1]), ("2026-12", "2027-02"))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM night_counts").fetchone()[0], 0)

    def test_directory_pages_into_parks_and_facilities(self):
        conn = setup_db()

        def park(pid, name, lat, lon):
            return (
                f"<table><tr class='br'><td><a href='campgroundDetails.do?contractCode=UT&amp;parkId={pid}' class='book now'>"
                f"Enter Date</a></td><td><a href='campgroundDetails.do?contractCode=UT&amp;parkId={pid}'>{name}<br></a></td>"
                f"<td><a href='javascript: x(&#39;UT{pid}&#39;, &#39;{lon}:{lat}&#39; )'>Map</a></td></tr></table>"
            )

        pages = {0: "<span id='resulttotal'>2</span>" + park("1", "GOBLIN VALLEY STATE PARK", 38.56, -110.70), 25: ""}
        result = ra.load(conn, "UT", fetcher=lambda c, pid, url: pages[int(url.split("startIdx=")[1])])
        self.assertEqual(result, {"parks": 1})
        row = conn.execute(
            "SELECT f.name, f.state, f.endpoint, f.lat, p.name FROM facilities f JOIN places p"
            " ON p.id = f.place_id WHERE f.provider_id='reserveamerica:UT'"
        ).fetchone()
        self.assertEqual(tuple(row), ("Goblin Valley State Park", "UT", "calendar", 38.56, "Goblin Valley State Park"))


class ReserveAmericaContractTests(unittest.TestCase):
    def test_georgia_calendar_with_newlines_between_divs(self):
        nights = ra.parse_calendar((FIXTURES / "ra_calendar_GA.html").read_text(), date(2026, 12, 9))
        self.assertEqual(len(nights), 2 * 14)
        self.assertEqual(
            (nights[0]["unit"], nights[0]["name"], nights[0]["loop"], nights[0]["status"]),
            ("1100", "Cottage 01", "2 Bedroom Cottage", "walk_up"),
        )
        self.assertEqual(Counter(n["status"] for n in nights), {"available": 22, "reserved": 4, "walk_up": 2})

    def test_texas_by_phone_only_counts_as_closed(self):
        nights = ra.parse_calendar((FIXTURES / "ra_calendar_TX.html").read_text(), date(2026, 12, 9))
        self.assertEqual(Counter((n["raw"], n["status"]) for n in nights), {("w", "walk_up"): 15, ("c", "closed"): 13})

    def test_texas_directory_names_link_to_facility_details(self):
        parks, total = ra.parse_directory((FIXTURES / "ra_directory_TX.html").read_text(), "TX")
        self.assertEqual(total, 86)
        self.assertEqual(
            parks[0], {"park_id": "1200091", "name": "Abilene State Park", "lat": 32.2406139, "lon": -99.8790778}
        )
        self.assertEqual(len(parks), 2)

    def test_directory_url_with_and_without_a_slug(self):
        self.assertEqual(
            ra.directory_url("NY", 25),
            "https://newyorkstateparks.reserveamerica.com/camping/NewYork/r/"
            "campgroundDirectoryList.do?contractCode=NY&startIdx=25",
        )
        self.assertEqual(
            ra.directory_url("MD"),
            "https://parkreservations.maryland.gov/campgroundDirectoryList.do?contractCode=MD&startIdx=0",
        )

    def test_every_contract_is_its_own_state_on_one_shared_backend(self):
        for code in ra.CONTRACTS:
            self.assertEqual(state_code(code), code)
            self.assertEqual(fetch.group(ra.provider_id(code)), "reserveamerica")
