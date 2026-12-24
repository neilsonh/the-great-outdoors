import unittest

from great_outdoors.trails import hikes

LAT = 38.6
MILE = 0.0185


def east(start, end, lat=LAT, parts=20):
    return [(start + (end - start) * i / parts, lat) for i in range(parts + 1)]


def way(line, highway="path", **tags):
    return {"line": line, "highway": highway, **tags}


def trail(name, *lines, id=None):
    return {"id": id or name, "name": name, "lines": list(lines)}


def head(name, lon, lat=LAT):
    return {"id": name, "point": (lon, lat)}


def road_at(lon, lat=LAT):
    return way([(lon, lat - 0.01), (lon, lat), (lon, lat + 0.01)], "residential")


class HikeTests(unittest.TestCase):
    def only(self, *args, **kwargs):
        found = hikes.hikes_of(*args, **kwargs)
        self.assertEqual(len(found), 1)
        return found[0]

    def test_a_hike_starts_at_the_trailhead_and_counts_the_walk_in_and_back(self):
        hike = self.only(
            [trail("Angels Landing", east(MILE, 2 * MILE))], [head("Grotto", 0)], [way(east(0, MILE)), road_at(0)]
        )
        self.assertEqual((hike["trip"], hike["start"]), ("out_and_back", "Grotto"))
        self.assertAlmostEqual(hike["trip_m"] / 1609, 4, delta=0.05)

    def test_a_trailhead_no_road_reaches_is_not_a_start(self):
        heads = [head("Grotto", 0), head("Scout Lookout", MILE)]
        hike = self.only([trail("Angels Landing", east(MILE, 2 * MILE))], heads, [way(east(0, MILE)), road_at(0)])
        self.assertEqual(hike["start"], "Grotto")

    def test_a_trail_with_no_way_in_keeps_its_place_without_a_trip(self):
        hike = self.only([trail("South Fork", east(0, MILE))], [], [])
        self.assertIsNone(hike["start"])
        self.assertNotIn("trip_m", hike)

    def test_a_ring_is_a_loop(self):
        s = MILE / 2
        ring = [(0, LAT), (s, LAT), (s, LAT + s), (0, LAT + s), (0, LAT)]
        hike = self.only([trail("Sand Bench", ring)], [head("Court", 0)], [road_at(-0.0005)])
        self.assertEqual(hike["trip"], "loop")
        self.assertAlmostEqual(hike["trip_m"], hikes.length(ring), delta=1)

    def test_a_long_trail_between_two_roads_is_one_way(self):
        heads = [head("North", 0), head("South", 10 * MILE)]
        hike = self.only([trail("West Rim", east(0, 10 * MILE))], heads, [road_at(0), road_at(10 * MILE)])
        self.assertEqual((hike["trip"], hike["start"], hike["end_head"]), ("one_way", "North", "South"))
        self.assertAlmostEqual(hike["trip_m"] / 1609, 10, delta=0.1)

    def test_scraps_and_second_copies_are_left_out(self):
        trails = [
            trail("Museum", east(0, 0.0005)),
            trail("Kolob Arch Trail", east(0, MILE)),
            trail("Kolob Arch", east(0, MILE)),
        ]
        self.assertEqual(self.only(trails, [head("Lee Pass", 0)], [road_at(0)])["name"], "Kolob Arch")

    def test_a_start_that_needs_a_rope_is_avoided_or_flagged(self):
        top, bottom = head("Top", 0), head("Bottom", 5 * MILE)
        subway = [trail("The Subway", east(2 * MILE, 2.5 * MILE))]
        ways = [way(east(0, 2 * MILE)), way(east(2.5 * MILE, 5 * MILE)), road_at(0), road_at(5 * MILE)]
        anchor = [{"name": "Rappel", "kind": "rappel", "point": (MILE, LAT)}]
        self.assertEqual(self.only(subway, [top, bottom], ways, anchor)["start"], "Bottom")
        flagged = self.only(subway, [top], ways, anchor)
        self.assertTrue(flagged["ropes"])
        self.assertEqual(flagged["sights"], [])

    def test_sights_are_listed_in_walking_order(self):
        sights = [
            {"name": "Summit", "kind": "peak", "point": (MILE, LAT)},
            {"name": "Lookout", "kind": "viewpoint", "point": (MILE / 2, LAT)},
            {"name": "Far Peak", "kind": "peak", "point": (MILE, LAT + 0.01)},
        ]
        hike = self.only([trail("Ridge", east(0, MILE))], [head("Lot", 0)], [road_at(0)], sights)
        self.assertEqual([s["name"] for s in hike["sights"]], ["Lookout", "Summit"])

    def test_going_down_first_is_climbed_on_the_way_back(self):
        path = east(0, 2 * MILE)
        down = lambda points: [500 - 100 * lon / MILE for lon, _ in points]
        self.assertAlmostEqual(hikes.climb_of(path, "out_and_back", down)["climb_m"], 200, delta=12)
        self.assertAlmostEqual(hikes.climb_of(path, "one_way", down)["climb_m"], 0, delta=1)

    def test_a_one_way_hike_starts_at_its_high_end(self):
        sight = {"name": "Spring", "kind": "spring", "at_m": 300}
        hike = {"trip": "one_way", "trip_m": 1000, "path": [(0, LAT), (1, LAT)], "start": "Low", "end_head": "High"}
        turned = hikes.from_the_top(hike | {"sights": [sight]}, lambda points: [lon for lon, _ in points])
        self.assertEqual((turned["start"], turned["end_head"], turned["path"][0]), ("High", "Low", (1, LAT)))
        self.assertEqual(turned["sights"][0]["at_m"], 700)
        back = hikes.from_the_top(hike | {"trip": "out_and_back", "sights": []}, lambda points: [0, 1])
        self.assertEqual(back["start"], "Low")

    def test_canyon_walls_leave_the_climb_unknown(self):
        path = east(0, MILE)
        walls = lambda points: [100 + (60 if i % 12 == 0 else 0) for i in range(len(points))]
        self.assertIsNone(hikes.climb_of(path, "out_and_back", walls))

    def test_a_permit_dogs_and_description_come_from_the_map(self):
        tags = [{"foot": "permit", "dog": "no", "description": "Chains to hold on to."}, {"dog": "no"}]
        self.assertEqual(hikes.facts_of(tags), {"permit": True, "dogs": "no", "description": "Chains to hold on to."})
        self.assertEqual(hikes.facts_of([{"dog": "no"}, {"dog": "yes"}]), {})


if __name__ == "__main__":
    unittest.main()
