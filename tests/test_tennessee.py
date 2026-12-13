import unittest
from datetime import date

from great_outdoors.collectors.state import tennessee
from great_outdoors.db import upsert_facility, upsert_provider
from tests.helpers import setup_db

HOME = (
    '<a href="/big-ridge/camping" data-action="/big-ridge/camping" class="btn" aria-label="Reserve camping at Big Ridge State Park">x</a>'
    '<a href="/big-ridge/cabins" data-action="/big-ridge/cabins" class="btn" aria-label="Reserve cabins at Big Ridge State Park">x</a>'
    '<a href="/big-ridge/shelters" data-action="/big-ridge/shelters" class="btn" aria-label="Reserve shelters at Big Ridge State Park">x</a>'
    '<a href="/big-ridge/camping" data-action="/big-ridge/camping" class="btn" aria-label="Reserve camping at Big Ridge State Park">x</a>'
)


def form(token):
    return (
        f'<form action="" method="post" id="resForm"><input type="hidden" name="csrfToken" value="{token}">'
        '<input type="hidden" name="view" value=""><input type="hidden" name="parkid" value="16"></form>'
    )


def grid(start, statuses):
    heads = "".join(
        f'<th class="date"><span>Sun</span><span>{start.month}/{start.day + i}</span></th>'
        for i in range(len(statuses))
    )
    cells = "".join(f'<td class="{s}"></td>' for s in statuses)
    return (
        f'<table id="parkwideTable"><thead><tr><th></th>{heads}</tr></thead>'
        f'<tbody><tr><td class="text-start site" data-site="Campsite A1" data-description="Campsite A1"></td>{cells}</tr></tbody></table>'
    )


class TennesseeTests(unittest.TestCase):
    def test_camping_and_cabin_pages_become_one_facility_each(self):
        conn = setup_db()
        result = tennessee.load(conn, fetcher=lambda c, pid, url: HOME)
        self.assertEqual(result, {"parks": 1, "camping": 1})
        rows = conn.execute("SELECT ext_id, name, endpoint FROM facilities ORDER BY ext_id").fetchall()
        self.assertEqual(
            [tuple(r) for r in rows],
            [
                ("big-ridge/cabins", "Big Ridge State Park Cabins", "cabins"),
                ("big-ridge/camping", "Big Ridge State Park", "camping"),
            ],
        )

    def test_each_window_posts_the_form_it_was_given_back(self):
        conn = setup_db()
        upsert_provider(conn, "tennessee", "Tennessee", "tennessee", tennessee.BASE)
        fid = upsert_facility(conn, "tennessee", "big-ridge/camping", "campground", "camping", "Big Ridge")
        facility = conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()
        provider = conn.execute("SELECT * FROM providers WHERE id='tennessee'").fetchone()
        posted = []

        def fetcher(c, pid, url, body):
            if body is None:
                return form("t0")
            posted.append(body)
            start = date.fromisoformat(body["pwFromDate"])
            return form(f"t{len(posted)}") + grid(start, ["avail", "sold", "ctr"])

        nights, _, _, requests = tennessee.read_month(conn, provider, facility, "2026-12", date(2026, 12, 8), fetcher)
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

    def test_cabins_without_a_site_name_are_told_apart_by_description(self):
        page = grid(date(2027, 1, 10), ["avail"]).replace(
            'data-site="Campsite A1" data-description="Campsite A1"', 'data-description="Standard Cabin 1 "'
        )
        self.assertEqual(tennessee.parse_grid(page, date(2027, 1, 10))[0]["unit"], "Standard Cabin 1")
