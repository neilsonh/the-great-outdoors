import json
import unittest

from great_outdoors.skiing import openskimap


def feature(fid, country, region, **props):
    places = [{"iso3166_1Alpha2": country, "iso3166_2": region}]
    p = {"id": fid, "name": fid.title(), "places": places, "status": "operating"} | props
    return json.dumps({"geometry": {"type": "Point", "coordinates": [-106.0, 39.6, 3000.0]}, "properties": p})


class SkiingTests(unittest.TestCase):
    def test_only_us_features_are_kept_with_their_state(self):
        lines = [
            '{"type": "FeatureCollection", "features":[',
            feature("vail", "US", "US-CO", activities=["downhill"]),
            ",",
            feature("whistler", "CA", "CA-BC", activities=["downhill"]),
            ",",
            feature("vail", "US", "US-CO", activities=["downhill"]),
            "]}",
        ]
        rows = list(openskimap.us_rows("ski_areas", lines))
        self.assertEqual([(r[0], r[4]) for r in rows], [("vail", "CO")])

    def test_a_ski_area_counts_its_runs_and_lifts(self):
        stats = {
            "runs": {"byActivity": {"downhill": {"byDifficulty": {"easy": {"count": 3}, "advanced": {"count": 2}}}}},
            "lifts": {"byType": {"chair_lift": {"count": 4}, "t-bar": {"count": 1}}},
        }
        self.assertEqual((openskimap.counted(stats, "runs"), openskimap.counted(stats, "lifts")), (5, 5))

    def test_a_run_points_at_its_ski_area(self):
        area = {"properties": {"id": "vail"}}
        line = feature("riva", "US", "US-CO", difficulty="advanced", uses=["downhill"], skiAreas=[area])
        row = list(openskimap.us_rows("runs", [line]))[0]
        self.assertEqual((row[2], row[10], row[11]), ("advanced", "vail", "CO"))

    def test_every_column_gets_a_value(self):
        for table in openskimap.TABLES:
            p = {"id": "x", "places": [], "skiAreas": []}
            self.assertEqual(len(openskimap.ROWS[table](p, None, {})), len(openskimap.columns(table)), table)
