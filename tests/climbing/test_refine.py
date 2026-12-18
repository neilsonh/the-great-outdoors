import json
import os
import unittest

from great_outdoors.climbing import refine
from great_outdoors.core import pg, things
from tests.core.test_pg import URL


class ClimbingLinkTests(unittest.TestCase):
    def test_a_mountain_project_link_gives_the_route_number(self):
        tags = {"climbing:url:mountainproject": "https://www.mountainproject.com/v/107054239"}
        self.assertEqual(refine.mountain_project_id(tags), "107054239")
        tags = {"climbing:url:mountainproject": "https://www.mountainproject.com/route/105717310/stolen-chimney"}
        self.assertEqual(refine.mountain_project_id(tags), "105717310")
        self.assertIsNone(refine.mountain_project_id({}))

    def test_the_route_number_becomes_the_openbeta_id(self):
        self.assertEqual(refine.openbeta_id("105717310"), "7fde8e9e-12f8-58b3-8215-1c6983dee392")


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class ClimbingMapTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        for kind in refine.KINDS:
            things.register_kind(self.conn, *kind)
        build = things.start_build(self.conn, "test")
        self.stage(build, refine.AREA, [("wasatch", "Central Wasatch", -111.7, 40.6, None)])
        self.stage(
            build,
            refine.CRAG,
            [
                ("lcc", "Little Cottonwood", -111.75, 40.57, "wasatch"),
                ("bcc", "Big Cottonwood", -111.6, 40.65, "wasatch"),
            ],
        )
        routes = [(f"lcc{i}", f"Route {i}", -111.75 + i * 0.001, 40.57, "lcc") for i in range(3)]
        routes.append(("bcc0", "Boulder Problem", -111.6, 40.65, "bcc"))
        self.stage(build, refine.ROUTE, routes, types={"lcc0": ["trad", "top_rope"], "bcc0": ["boulder"]})

    def stage(self, build, kind, rows, types=None):
        things.empty_stage(self.conn)
        parent = "climbing_area" if kind == refine.CRAG else "crag"
        for source_id, name, lon, lat, parent_id in rows:
            facts = {"state": "UT", "types": (types or {}).get(source_id, ["sport"])}
            self.conn.execute(
                "INSERT INTO stage (source, source_id, name, geom, facts, parent_source, parent_source_id)"
                " VALUES (%s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326), %s, %s, %s)",
                (kind, source_id, name, lon, lat, json.dumps(facts), parent if parent_id else None, parent_id),
            )
        things.apply(self.conn, kind, build)

    def tearDown(self):
        self.conn.close()

    def map(self):
        refine.build_climbing_map(self.conn)
        return {
            row[0] or row[1]: row[1:]
            for row in self.conn.execute(
                "SELECT name, kind, total, trad, sport, top_rope, boulder, alpine, show_from, show_until FROM climbing_map"
            ).fetchall()
        }

    def test_every_group_counts_its_routes_by_type(self):
        shown = self.map()
        self.assertEqual(shown["climbing_state"][1:7], (4, 1, 2, 1, 1, 0))
        self.assertEqual(shown["Central Wasatch"][1:7], (4, 1, 2, 1, 1, 0))
        self.assertEqual(shown["Little Cottonwood"][1:7], (3, 1, 2, 1, 0, 0))
        self.assertEqual(shown["Route 0"][1:7], (1, 1, 0, 1, 0, 0))

    def test_each_group_hands_over_to_what_is_inside_it_as_you_zoom_in(self):
        shown = self.map()
        state, wasatch, little, big = (
            shown[n] for n in ("climbing_state", "Central Wasatch", "Little Cottonwood", "Big Cottonwood")
        )
        self.assertEqual(state[7], 0)
        self.assertEqual(wasatch[7], state[8])
        self.assertEqual((little[7], big[7]), (wasatch[8], wasatch[8]))
        self.assertEqual(shown["Route 1"][7:], (little[8], refine.NEVER))
        self.assertLess(wasatch[8], little[8])

    def test_a_place_whose_routes_share_one_point_stays_one_group(self):
        shown = self.map()
        self.assertEqual(shown["Big Cottonwood"][8], refine.NEVER)
        self.assertNotIn("Boulder Problem", shown)
