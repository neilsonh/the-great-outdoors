import json
import os
import unittest
import uuid

from great_outdoors.climbing import openbeta, openbeta_walls, refine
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


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class WallTests(unittest.TestCase):
    CLIMB = "INSERT INTO src_openbeta.climbs (climb_id, name, types, state, region, area, crag, lat, lon) VALUES (%s, %s, '{trad}', 'Utah', 'Wasatch Range', 'Central Wasatch', 'Little Cottonwood Canyon', 40.57, %s)"
    AREA = "INSERT INTO src_openbeta.areas (area_id, name, parent_id, path) VALUES (%s, %s, %s, %s)"
    PATH = ["USA", "Utah", "Wasatch Range", "Central Wasatch", "Little Cottonwood Canyon"]
    IDS = {
        name: str(uuid.uuid5(uuid.NAMESPACE_URL, name)) for name in ("crag", "gate", "slab", "egg", "r1", "r2", "r3")
    }

    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        self.conn.execute("CREATE SCHEMA IF NOT EXISTS src_openbeta")
        self.conn.execute(openbeta.TABLE)
        self.conn.execute(openbeta_walls.TABLES)
        self.conn.execute("CREATE SCHEMA IF NOT EXISTS src_osm")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS src_osm.places (osm_type text, osm_id bigint, kind text, name text,"
            " tags jsonb DEFAULT '{}', geom geometry(Point, 4326), shape geometry)"
        )
        i = self.IDS
        for name, lon in (("r1", -111.76), ("r2", -111.761), ("r3", -111.75)):
            self.conn.execute(self.CLIMB, (i[name], name.upper(), lon))
        self.conn.execute(self.AREA, (i["crag"], "Little Cottonwood Canyon", None, self.PATH))
        self.conn.execute(self.AREA, (i["gate"], "Gate Buttress", i["crag"], [*self.PATH, "Gate Buttress"]))
        self.conn.execute(
            self.AREA,
            (i["slab"], "Green Adjective Slab", i["gate"], [*self.PATH, "Gate Buttress", "Green Adjective Slab"]),
        )
        self.conn.execute(self.AREA, (i["egg"], "Egg, The", i["crag"], [*self.PATH, "Egg, The"]))
        for area, climb in (("slab", "r1"), ("slab", "r2"), ("crag", "r3")):
            self.conn.execute("INSERT INTO src_openbeta.area_climbs VALUES (%s, %s)", (i[area], i[climb]))

    def tearDown(self):
        self.conn.close()

    def parent_of(self, name):
        return self.conn.execute(
            "SELECT p.name FROM things t JOIN things p ON p.id = t.parent_id WHERE t.name = %s AND t.status = 'active'",
            (name,),
        ).fetchone()

    def test_walls_sit_between_the_crag_and_its_routes(self):
        refine.build(self.conn, lambda line: None)
        self.assertEqual(self.parent_of("R1"), ("Green Adjective Slab",))
        self.assertEqual(self.parent_of("Green Adjective Slab"), ("Gate Buttress",))
        self.assertEqual(self.parent_of("Gate Buttress"), ("Little Cottonwood Canyon",))
        self.assertEqual(self.parent_of("R3"), ("Little Cottonwood Canyon",))

    def test_a_wall_with_no_routes_is_left_out(self):
        refine.build(self.conn, lambda line: None)
        self.assertIsNone(self.parent_of("Egg, The"))
        routes = self.conn.execute("SELECT (facts->>'routes')::int FROM things WHERE name = 'Gate Buttress'").fetchone()
        self.assertEqual(routes, (2,))
