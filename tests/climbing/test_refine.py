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

    def map(self, zoom):
        refine.build_climbing_map(self.conn)
        return {
            row[0]: row[1:]
            for row in self.conn.execute(
                "SELECT name, kind, thing_id IS NOT NULL, members, total, trad, sport, top_rope, boulder, alpine, box"
                " FROM climbing_map WHERE zoom = %s",
                (zoom,),
            ).fetchall()
        }

    def test_zoomed_out_an_area_is_one_marker_that_counts_its_routes_by_type(self):
        shown = self.map(3)
        self.assertEqual(list(shown), ["Central Wasatch"])
        self.assertEqual(shown["Central Wasatch"][:9], ("climbing_group", True, 2, 4, 1, 2, 1, 1, 0))

    def test_zoomed_in_each_crag_is_its_own_marker(self):
        shown = self.map(16)
        self.assertEqual(shown["Little Cottonwood"][:4], ("crag", True, 1, 3))
        self.assertEqual(shown["Big Cottonwood"][:4], ("crag", True, 1, 1))

    def test_a_group_box_holds_every_crag_in_it(self):
        west, south, east, north = map(float, self.map(3)["Central Wasatch"][9].split(","))
        self.assertEqual([round(v, 3) for v in (west, south, east, north)], [-111.749, 40.57, -111.6, 40.65])


class ClimbingGroupTests(unittest.TestCase):
    def crag(self, id, x, total=1):
        return {"id": id, "total": total, "state": "UT", "x": x, "y": 0.0}

    def test_crags_in_a_long_line_do_not_chain_into_one_group(self):
        reach = refine.GROUP_GAP_PX * refine.EARTH_M / (refine.TILE_PX * 2**10)
        line = [self.crag(f"c{i}", i * reach * 0.8, total=10 - i) for i in range(6)]
        groups = refine.group_climbing(line, 10)
        self.assertGreater(len(groups), 1)
        self.assertEqual(sorted(m["id"] for g in groups for m in g), [f"c{i}" for i in range(6)])

    def test_a_group_is_named_after_the_area_holding_most_of_its_routes(self):
        hidden, quail = ["jt", "Joshua Tree"], ["q", "Quail Springs"]
        group = [
            {
                "id": "a",
                "kind": "crag",
                "name": "A",
                "total": 8,
                "state": "CA",
                "above": [hidden, ["hv", "Hidden Valley"], ["a", "A"]],
            },
            {
                "id": "b",
                "kind": "crag",
                "name": "B",
                "total": 2,
                "state": "CA",
                "above": [hidden, ["hv", "Hidden Valley"], ["b", "B"]],
            },
            {"id": "c", "kind": "crag", "name": "C", "total": 1, "state": "CA", "above": [hidden, quail, ["c", "C"]]},
        ]
        self.assertEqual(refine.describe_group(group, {}), (None, "climbing_group", "Hidden Valley"))
        self.assertEqual(refine.describe_group(group[:2], {}), ("hv", "climbing_group", "Hidden Valley"))
        self.assertEqual(refine.describe_group(group[1:], {}), ("jt", "climbing_group", "Joshua Tree"))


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

    def test_a_crag_is_ranked_by_the_votes_on_every_route_under_it(self):
        refine.build(self.conn, lambda line: None)
        self.conn.execute("UPDATE things SET facts = facts || '{\"votes\": 600}' WHERE name IN ('R1', 'R3')")
        refine.rank_climbs(self.conn)
        rows = self.conn.execute("SELECT name, amount FROM popularity JOIN things ON id = thing_id").fetchall()
        self.assertIn(("Little Cottonwood Canyon", 1200), rows)
        self.assertIn(("Gate Buttress", 600), rows)
        self.assertIn(("R3", 600), rows)

    def test_a_wall_with_no_routes_is_left_out(self):
        refine.build(self.conn, lambda line: None)
        self.assertIsNone(self.parent_of("Egg, The"))
        routes = self.conn.execute("SELECT (facts->>'routes')::int FROM things WHERE name = 'Gate Buttress'").fetchone()
        self.assertEqual(routes, (2,))
