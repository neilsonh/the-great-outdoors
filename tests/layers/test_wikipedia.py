import json
import unittest

from great_outdoors.layers import wikipedia


class WikipediaTests(unittest.TestCase):
    def test_a_park_is_looked_up_by_its_full_name(self):
        self.assertEqual(
            wikipedia.labels("Dr. Edmund A. Babler Memorial SP"), ["Dr. Edmund A. Babler Memorial State Park"]
        )
        self.assertEqual(wikipedia.labels("Patoka Lake (IN)"), ["Patoka Lake", "Patoka Lake State Park"])

    def test_articles_keep_their_title_and_point(self):
        row = {
            "label": {"value": "Dead Horse Point State Park"},
            "where": {"value": "Point(-109.74 38.47)"},
            "article": {"value": "https://en.wikipedia.org/wiki/Dead_Horse_Point_State_Park"},
        }
        found = wikipedia.articles(json.dumps({"results": {"bindings": [row]}}))
        self.assertEqual(found, {"Dead_Horse_Point_State_Park": ("Dead Horse Point State Park", -109.74, 38.47)})

    def test_months_of_views_are_added_up(self):
        self.assertEqual(wikipedia.total_views(json.dumps({"items": [{"views": 3}, {"views": 4}]})), 7)
