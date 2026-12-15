import tempfile
import unittest
import uuid
from pathlib import Path

from great_outdoors.climbing import mountainproject as mp

PAGE = """
<table><tr><td>Type:</td><td> Trad, Aid, 500 ft (152 m), 4 pitches, Grade III </td></tr>
<tr><td>GPS:</td><td><a>38.72143, -109.30389</a></td></tr>
<tr><td>FA:</td><td>Paul Sibley, Bill Roos 1969</td></tr></table>
<span>Avg: 3.7 from 1,710 votes</span>
"""


class MountainProjectTests(unittest.TestCase):
    def test_an_openbeta_id_is_the_uuid5_of_the_route_number(self):
        self.assertEqual(mp.climb_id(105717310), uuid.UUID("7fde8e9e-12f8-58b3-8215-1c6983dee392"))

    def test_a_route_page_gives_length_pitches_gps_and_stars(self):
        self.assertEqual(
            mp.parse_route(PAGE),
            {"length_ft": 500, "pitches": 4, "lat": 38.72143, "lon": -109.30389, "stars": 3.7, "votes": 1710},
        )

    def test_a_single_pitch_boulder_has_no_length_or_pitches(self):
        facts = mp.parse_route("<td>Type:</td><td>Boulder</td> <span>Avg: 2 from 1 vote</span>")
        self.assertEqual((facts["length_ft"], facts["pitches"], facts["votes"], facts["lat"]), (None, None, 1, None))

    def test_only_route_sitemaps_are_followed(self):
        index = (
            "<sitemap><loc>https://www.mountainproject.com/sitemap-routes-0.xml</loc></sitemap>"
            "<sitemap><loc>https://www.mountainproject.com/sitemap-photos-0.xml</loc></sitemap>"
        )
        self.assertEqual(mp.route_sitemaps(index), ["https://www.mountainproject.com/sitemap-routes-0.xml"])

    def test_route_numbers_come_from_the_sitemap_urls(self):
        sitemap = "<url><loc>https://www.mountainproject.com/route/105717310/stolen-chimney</loc></url>"
        self.assertEqual(
            mp.routes_in(sitemap), [(105717310, "https://www.mountainproject.com/route/105717310/stolen-chimney")]
        )

    def test_routes_within_ten_miles_of_a_campground_go_first(self):
        grid = mp.campground_grid([(38.70, -109.30)])
        self.assertTrue(mp.near_campground((38.72, -109.31), grid))
        self.assertFalse(mp.near_campground((39.20, -109.30), grid))

    def test_a_request_waits_a_minute_after_the_last_even_across_runs(self):
        with tempfile.TemporaryDirectory() as d:
            last = Path(d) / "last"
            last.write_text("1000")
            slept = []
            rng = type("R", (), {"uniform": staticmethod(lambda a, b: 60.0)})
            ok = mp.wait_turn(2000, last, clock=lambda: 1010, sleep=slept.append, rng=rng)
            self.assertTrue(ok)
            self.assertEqual(slept, [50])

    def test_no_request_when_the_wait_runs_past_the_deadline(self):
        with tempfile.TemporaryDirectory() as d:
            last = Path(d) / "last"
            last.write_text("1000")
            rng = type("R", (), {"uniform": staticmethod(lambda a, b: 60.0)})
            self.assertFalse(mp.wait_turn(1030, last, clock=lambda: 1010, sleep=lambda s: None, rng=rng))
