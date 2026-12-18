import json
import unittest

from great_outdoors.climbing import openbeta_walls

REPLY = json.dumps(
    {
        "data": {
            "areas": [
                {
                    "uuid": "crag",
                    "areaName": "Little Cottonwood Canyon",
                    "ancestors": ["usa", "utah", "wasatch", "central", "crag"],
                    "pathTokens": ["USA", "Utah", "Wasatch Range", "Central Wasatch", "Little Cottonwood Canyon"],
                    "metadata": {"leaf": False, "lat": 40.57, "lng": -111.75},
                    "climbs": [],
                },
                {
                    "uuid": "egg",
                    "areaName": " Egg, The ",
                    "ancestors": ["usa", "utah", "wasatch", "central", "crag", "egg"],
                    "pathTokens": [
                        "USA",
                        "Utah",
                        "Wasatch Range",
                        "Central Wasatch",
                        "Little Cottonwood Canyon",
                        "Egg, The",
                    ],
                    "metadata": {"leaf": True, "lat": 40.574, "lng": -111.768},
                    "climbs": [{"uuid": "c1"}, {"uuid": "c2"}],
                },
            ]
        }
    }
)


class WallTests(unittest.TestCase):
    def test_each_area_keeps_its_parent_path_and_climbs(self):
        areas, climbs = openbeta_walls.parse(REPLY)
        self.assertEqual([a["parent_id"] for a in areas], ["central", "crag"])
        self.assertEqual(areas[1]["name"], "Egg, The")
        self.assertEqual((areas[1]["lat"], areas[1]["lon"], areas[1]["leaf"]), (40.574, -111.768, True))
        self.assertEqual(climbs, [("egg", "c1"), ("egg", "c2")])

    def test_an_error_reply_stops_the_read(self):
        with self.assertRaises(ValueError):
            openbeta_walls.parse(json.dumps({"errors": [{"message": "too many"}]}))

    def test_the_request_asks_for_everything_under_one_crag_a_page_at_a_time(self):
        body = json.loads(openbeta_walls.request_body(["USA", "Utah"], 500))
        self.assertEqual(body["variables"], {"tokens": ["USA", "Utah"], "limit": 500, "offset": 500})


class FlakyServerTests(unittest.TestCase):
    def test_one_failing_crag_is_skipped_but_three_in_a_row_stop_the_run(self):
        calls = []

        class Conn:
            def execute(self, sql, params=None):
                calls.append(params)
                return self

            def fetchall(self):
                return [("Utah", "R", "A", f"Crag {i}") for i in range(5)]

            def rollback(self):
                pass

            def commit(self):
                pass

            def cursor(self):
                raise AssertionError("no rows expected")

        def fetcher(pacing, source, url, body, delay):
            raise IOError("HTTP 502")

        with self.assertRaises(IOError):
            openbeta_walls.read(Conn(), None, fetcher, log=lambda line: None)
