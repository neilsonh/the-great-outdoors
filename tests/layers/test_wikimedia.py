import json
import unittest

from great_outdoors.layers import wikimedia


class WikimediaTests(unittest.TestCase):
    def test_a_national_park_is_looked_up_under_each_way_its_name_is_written(self):
        found = wikimedia.spellings("Black Canyon Of The Gunnison National Park", "national")
        self.assertIn("Black Canyon of the Gunnison National Park", found)
        self.assertIn(
            "Denali National Park and Preserve", wikimedia.spellings("Denali National Park & Preserve", "national")
        )
        self.assertIn(
            "Wrangell–St. Elias National Park and Preserve",
            wikimedia.spellings("Wrangell - St Elias National Park & Preserve", "national"),
        )

    def test_a_state_park_is_looked_up_by_its_full_name_too(self):
        self.assertEqual(wikimedia.spellings("Patoka Lake (IN)", "state"), ["Patoka Lake", "Patoka Lake State Park"])

    def test_places_keep_their_point_kinds_and_file(self):
        row = {
            "item": {"value": "http://www.wikidata.org/entity/Q1"},
            "label": {"value": "Zion National Park"},
            "where": {"value": "Point(-113.0 37.3)"},
            "kinds": {"value": "national park"},
            "image": {"value": "http://commons.wikimedia.org/wiki/Special:FilePath/Angels%20Landing.jpg"},
            "article": {"value": "https://en.wikipedia.org/wiki/Zion_National_Park"},
        }
        self.assertEqual(
            wikimedia.places(json.dumps({"results": {"bindings": [row]}})),
            [
                {
                    "item": "Q1",
                    "label": "Zion National Park",
                    "lon": -113.0,
                    "lat": 37.3,
                    "kinds": "national park",
                    "file": "Angels Landing.jpg",
                    "article": "Zion National Park",
                }
            ],
        )

    def test_the_article_lead_photo_is_a_candidate_beside_the_listed_one(self):
        reply = {"pages": [{"title": "Zion National Park", "pageimage": "Angels_Landing.jpg"}, {"title": "Other"}]}
        leads = wikimedia.lead_files(json.dumps({"query": reply}))
        place = {"item": "Q1", "label": "Zion", "article": "Zion National Park", "file": "Old.jpg"}
        found = wikimedia.candidates([place, place | {"item": "Q2", "article": None, "file": None}], leads)
        self.assertEqual([(p["file"], p["is_lead"]) for p in found], [("Old.jpg", False), ("Angels Landing.jpg", True)])

    def test_details_carry_the_photographer_and_license(self):
        info = {
            "thumburl": "https://u.test/960.jpg",
            "descriptionurl": "https://c.test/File:A.jpg",
            "mime": "image/jpeg",
            "width": 2000,
            "height": 1000,
            "extmetadata": {
                "Artist": {"value": "<a href='x'>Ana &amp; Bo</a>"},
                "LicenseShortName": {"value": "CC BY 2.0"},
            },
        }
        page = {"title": "File:A b.jpg", "imageinfo": [info]}
        reply = {
            "normalized": [{"from": "File:A_b.jpg", "to": "File:A b.jpg"}],
            "pages": [page, {"title": "File:Gone.jpg"}],
        }
        found = wikimedia.details(json.dumps({"query": reply}))
        self.assertEqual(list(found), ["A_b.jpg"])
        self.assertEqual((found["A_b.jpg"]["author"], found["A_b.jpg"]["license"]), ("Ana & Bo", "CC BY 2.0"))
