import json
import unittest

from great_outdoors.layers import avalanche, wildfire

SQUARE = {"type": "Polygon", "coordinates": [[[-120, 39], [-120, 39.1], [-119.9, 39.1], [-119.9, 39], [-120, 39]]]}


def collection(*features):
    return json.dumps({"type": "FeatureCollection", "features": list(features)})


class WildfireTests(unittest.TestCase):
    def test_a_perimeter_keeps_its_id_name_state_and_every_attribute(self):
        properties = {
            "GlobalID": "g1",
            "poly_SourceGlobalID": "{P1}",
            "poly_IRWINID": "{I1}",
            "poly_IncidentName": "Caldor",
            "poly_FeatureCategory": "Wildfire Daily Fire Perimeter",
            "poly_GISAcres": 221835.2,
            "poly_DateCurrent": 1630000000000,
            "attr_FireDiscoveryDateTime": 1628900000000,
            "attr_POOState": "US-CA",
            "attr_FireCause": "Human",
        }
        row = wildfire.parse(collection({"type": "Feature", "properties": properties, "geometry": SQUARE}))[0]
        self.assertEqual((row["id"], row["irwin_id"], row["name"], row["state"]), ("{P1}", "{I1}", "Caldor", "CA"))
        self.assertEqual((row["acres"], row["discovered_ms"]), (221835.2, 1628900000000))
        self.assertEqual(json.loads(row["attributes"])["attr_FireCause"], "Human")
        self.assertEqual(json.loads(row["geometry"]), SQUARE)

    def test_a_perimeter_without_a_source_id_or_shape_still_loads(self):
        row = wildfire.parse(collection({"type": "Feature", "properties": {"GlobalID": "g1"}, "geometry": None}))[0]
        self.assertEqual((row["id"], row["geometry"], row["state"]), ("g1", None, None))

    def test_pages_are_asked_for_in_order(self):
        self.assertIn("resultOffset=400", wildfire.page_url(400))
        self.assertIn("f=geojson", wildfire.page_url(0))

    def test_an_error_reply_is_refused(self):
        with self.assertRaises(ValueError):
            wildfire.parse(json.dumps({"error": {"code": 400}}))


class AvalancheTests(unittest.TestCase):
    def test_a_zone_and_its_forecast_come_from_one_feature(self):
        properties = {
            "name": "Central Sierra Nevada",
            "center": "Sierra Avalanche Center",
            "center_id": "SAC",
            "state": "CA",
            "timezone": "America/Los_Angeles",
            "link": "https://www.sierraavalanchecenter.org/forecasts",
            "off_season": False,
            "danger": "considerable",
            "danger_level": 3,
            "start_date": "2026-12-15T15:00:00",
            "end_date": "2026-12-16T15:00:00",
            "travel_advice": "Careful snowpack evaluation.",
            "warning": {"product": None},
        }
        row = avalanche.parse(
            collection({"type": "Feature", "id": 2458, "properties": properties, "geometry": SQUARE})
        )[0]
        self.assertEqual((row["id"], row["center_id"], row["state"]), ("2458", "SAC", "CA"))
        self.assertEqual(
            (row["danger"], row["danger_level"], row["starts_at"]), ("considerable", 3, "2026-12-15T15:00:00")
        )
        self.assertEqual(json.loads(row["warning"]), {"product": None})

    def test_an_error_reply_is_refused(self):
        with self.assertRaises(ValueError):
            avalanche.parse(json.dumps({"message": "nope"}))
