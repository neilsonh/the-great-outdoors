import unittest
import uuid

from great_outdoors.climbing import openbeta


def climb(**kw):
    return {
        "climb_id": uuid.UUID("125764e7-8c95-54b7-bd1b-cd635dc4c054"),
        "climb_name": " Slab Warm-Up ",
        "grade_yds": "5.8",
        "grade_vscale": None,
        "grade_french": None,
        "is_sport": None,
        "is_trad": True,
        "is_boulder": None,
        "is_alpine": None,
        "is_top_rope": True,
        "country": "USA",
        "state_province": "Alabama",
        "region": "Griffin Falls",
        "area": None,
        "crag": "",
        "latitude": 34.2876,
        "longitude": -85.9237,
        "length_meters": -1,
        "bolts_count": 4,
        "first_ascent": "unknown",
        "safety": "UNSPECIFIED",
        "description": "",
    } | kw


class OpenBetaTests(unittest.TestCase):
    def test_a_climb_keeps_its_types_and_blanks_become_empty(self):
        row = dict(zip(openbeta.COLUMNS, openbeta.climb_row(climb())))
        self.assertEqual(row["name"], "Slab Warm-Up")
        self.assertEqual(row["types"], ["trad", "top_rope"])
        self.assertEqual((row["length_m"], row["bolts"]), (None, 4))
        self.assertEqual((row["first_ascent"], row["safety"], row["crag"]), (None, None, None))

    def test_only_real_us_states_are_kept(self):
        rows = openbeta.us_climbs(
            [climb(), climb(country="Canada"), climb(state_province="Test Area 2014"), climb(state_province=None)]
        )
        self.assertEqual(len(rows), 1)

    def test_a_climb_listed_twice_is_kept_once(self):
        self.assertEqual(len(openbeta.us_climbs([climb(), climb(climb_name="Again")])), 1)

    def test_every_column_gets_a_value(self):
        self.assertEqual(len(openbeta.climb_row(climb())), len(openbeta.COLUMNS))
