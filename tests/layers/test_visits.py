import json
import unittest

from great_outdoors.layers import visits


class VisitsTests(unittest.TestCase):
    def test_short_unit_names_are_spelled_out(self):
        self.assertEqual(visits.full_name("Zion NP"), "Zion National Park")
        self.assertEqual(visits.full_name("Mount Rushmore NMEM"), "Mount Rushmore National Memorial")
        self.assertEqual(visits.full_name("New River Gorge NP & PRES"), "New River Gorge National Park and Preserve")

    def test_a_month_without_a_count_is_zero(self):
        row = {"UnitCode": "ZION", "UnitName": "Zion NP", "Year": 2025, "Month": 1, "RecreationVisitors": None}
        self.assertEqual(visits.parse(json.dumps([row])), [("ZION", "Zion NP", 2025, 1, 0)])
