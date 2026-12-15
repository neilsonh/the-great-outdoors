import unittest
from datetime import date

from great_outdoors.camping.collectors.state import itinio
from great_outdoors.core.db import upsert_facility, upsert_provider
from tests.helpers import setup_db

TN_HOME = (
    '<a href="/big-ridge/camping" class="btn" aria-label="Reserve camping at Big Ridge State Park">x</a>'
    '<a href="/big-ridge/cabins" class="btn">x</a><a href="/policies">x</a>'
)
AR_HOME = (
    '<button data-park-url="/petit-jean" data-park-name="Petit&#x20;Jean&#x20;State&#x20;Park">Petit Jean</button>'
)


def titled(kind, park):
    return f"<title>{kind} at {park} | Some State Parks</title>"


def form(token):
    return (
        f'<form action="" method="post" id="resForm"><input type="hidden" name="csrfToken" value="{token}">'
        '<input type="hidden" name="view" value=""><input type="hidden" name="parkid" value="16"></form>'
    )


def grid(start, statuses, site='data-site="Campsite A1" data-description="Campsite A1"'):
    heads = "".join(
        f'<th class="date"><span>Sun</span><span>{start.month}/{start.day + i}</span></th>'
        for i in range(len(statuses))
    )
    cells = "".join(f'<td class="{s}"></td>' for s in statuses)
    return (
        f'<table id="parkwideTable"><thead><tr><th></th>{heads}</tr></thead>'
        f'<tbody><tr><td class="text-start site" {site}></td>{cells}</tr></tbody></table>'
    )


class ItinioTests(unittest.TestCase):
    def test_parks_are_found_from_either_kind_of_home_page(self):
        self.assertEqual(itinio.parse_slugs(TN_HOME), ["big-ridge"])
        self.assertEqual(itinio.parse_slugs(AR_HOME), ["petit-jean"])

    def test_each_page_that_answers_with_its_own_title_becomes_a_facility(self):
        conn = setup_db()
        base = itinio.SYSTEMS["AR"]["site"]
        pages = {
            "/": AR_HOME,
            "/petit-jean/camping": titled("Camping", "Petit Jean") + form("t"),
            "/petit-jean/cabins": "<title>Reservations | Arkansas State Parks</title>",
            "/petit-jean/lodging": titled("Lodging", "Petit Jean") + form("t"),
        }
        result = itinio.load(conn, "AR", fetcher=lambda c, pid, url: pages[url.removeprefix(base)])
        self.assertEqual(result, {"parks": 1, "pages": 2})
        rows = conn.execute("SELECT ext_id, name, state FROM facilities ORDER BY ext_id").fetchall()
        self.assertEqual(
            [tuple(r) for r in rows],
            [("petit-jean/camping", "Petit Jean", "AR"), ("petit-jean/lodging", "Petit Jean Lodging", "AR")],
        )

    def test_each_window_posts_the_form_it_was_given_back(self):
        conn = setup_db()
        upsert_provider(conn, "itinio:TN", "Tennessee", "itinio", itinio.SYSTEMS["TN"]["site"])
        fid = upsert_facility(conn, "itinio:TN", "big-ridge/camping", "campground", "camping", "Big Ridge")
        facility = conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()
        provider = conn.execute("SELECT * FROM providers WHERE id='itinio:TN'").fetchone()
        posted = []

        def fetcher(c, pid, url, body):
            self.assertEqual(url, "https://reserve.tnstateparks.com/big-ridge/camping")
            if body is None:
                return form("t0")
            posted.append(body)
            return form(f"t{len(posted)}") + grid(date.fromisoformat(body["pwFromDate"]), ["avail", "sold", "ctr"])

        nights, _, _, requests = itinio.read_month(conn, provider, facility, "2026-12", date(2026, 12, 8), fetcher)
        self.assertEqual(
            [(b["csrfToken"], b["pwFromDate"], b["view"], b["parkid"]) for b in posted],
            [("t0", "2026-12-09", "parkwide", "16"), ("t1", "2026-12-23", "parkwide", "16")],
        )
        self.assertEqual(requests, 3)
        self.assertEqual(
            {n["night"]: n["status"] for n in nights if n["night"] < "2026-12-20"},
            {"2026-12-09": "available", "2026-12-10": "reserved", "2026-12-11": "closed"},
        )
        self.assertEqual(nights[0]["unit"], "Campsite A1")

    def test_a_grid_without_date_headers_names_itinio(self):
        page = '<table id="parkwideTable"><thead></thead><tbody></tbody></table>'
        with self.assertRaisesRegex(IOError, "itinio: layout changed"):
            itinio.parse_grid(page, date(2027, 1, 10), itinio.API)

    def test_cabins_without_a_site_name_are_told_apart_by_description(self):
        page = grid(date(2027, 1, 10), ["avail"], site='data-description="Standard Cabin 1 "')
        self.assertEqual(itinio.parse_grid(page, date(2027, 1, 10))[0]["unit"], "Standard Cabin 1")
