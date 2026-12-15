import os
import unittest

from great_outdoors import pg, things
from great_outdoors.refine import climbing
from tests.test_pg import URL

MOAB = (-109.30, 38.72)


def stage(conn, source_id, name, lon_lat=MOAB, source="feed", **kw):
    conn.execute(
        "INSERT INTO stage (source, source_id, name, geom, facts, field_sources, parent_source, parent_source_id)"
        " VALUES (%s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326), %s, %s, %s, %s)",
        (
            source,
            source_id,
            name,
            *lon_lat,
            kw.get("facts", "{}"),
            kw.get("field_sources", '{"name": "feed", "location": "feed"}'),
            kw.get("parent_source"),
            kw.get("parent_source_id"),
        ),
    )


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class ThingsTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        things.register_kind(self.conn, "crag", "CR", "Crag", ("climbing",))

    def tearDown(self):
        self.conn.close()

    def build(self, rows):
        build_id = things.start_build(self.conn, "test")
        things.empty_stage(self.conn)
        for row in rows:
            stage(self.conn, *row[:2], **(row[2] if len(row) > 2 else {}))
        added = things.apply(self.conn, "crag", build_id)
        gone = things.retire(self.conn, ("crag",), build_id)
        return added, gone

    def ids(self):
        return dict(self.conn.execute("SELECT x.source_id, x.thing_id FROM thing_sources x").fetchall())

    def test_each_new_record_gets_the_next_id_for_its_kind(self):
        self.assertEqual(self.build([("a", "Ancient Art"), ("b", "The Titan")]), (2, 0))
        self.assertEqual(self.ids(), {"a": "CR-0000001", "b": "CR-0000002"})

    def test_a_rebuild_keeps_every_id_and_updates_the_facts(self):
        self.build([("a", "Ancient Art")])
        self.assertEqual(self.build([("a", "Ancient Art Tower", {"facts": '{"routes": 4}'})]), (0, 0))
        row = self.conn.execute("SELECT id, name, facts FROM things").fetchone()
        self.assertEqual(row, ("CR-0000001", "Ancient Art Tower", {"routes": 4}))
        changes = self.conn.execute("SELECT change, detail FROM thing_changes ORDER BY id").fetchall()
        self.assertEqual(changes, [("added", None), ("renamed", "Ancient Art")])

    def test_a_record_that_leaves_is_marked_gone_and_keeps_its_id_if_it_returns(self):
        self.build([("a", "Ancient Art"), ("b", "The Titan")])
        self.assertEqual(self.build([("a", "Ancient Art")]), (0, 1))
        self.assertEqual(self.conn.execute("SELECT status FROM things WHERE id='CR-0000002'").fetchone()[0], "gone")
        self.assertEqual(self.build([("a", "Ancient Art"), ("b", "The Titan"), ("c", "Echo Tower")]), (1, 0))
        self.assertEqual(self.ids(), {"a": "CR-0000001", "b": "CR-0000002", "c": "CR-0000003"})
        self.assertEqual(self.conn.execute("SELECT status FROM things WHERE id='CR-0000002'").fetchone()[0], "active")

    def test_every_field_records_its_source_and_names_are_listed(self):
        self.build([("a", "Ancient Art", {"field_sources": '{"name": "feed", "location": "osm"}'})])
        fields = dict(self.conn.execute("SELECT field, source FROM thing_fields").fetchall())
        self.assertEqual(fields, {"name": "feed", "location": "osm"})
        self.assertEqual(
            self.conn.execute("SELECT name, source FROM thing_names").fetchall(), [("Ancient Art", "feed")]
        )

    def test_a_child_points_at_its_parent(self):
        self.build([("a", "Fisher Towers"), ("b", "Ancient Art", {"parent_source": "feed", "parent_source_id": "a"})])
        parent = self.conn.execute("SELECT parent_id FROM things WHERE name='Ancient Art'").fetchone()[0]
        self.assertEqual(parent, "CR-0000001")

    def candidates(self, rows):
        things.empty_candidates(self.conn)
        for source_id, name, lon_lat in rows:
            self.conn.execute(
                "INSERT INTO candidates VALUES ('osm', %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
                (source_id, name, *lon_lat),
            )
        return things.match_nearby(self.conn, ("crag",), 2000, 250, 0.75, 0.3, unnamed_by_distance=True)

    def test_a_close_record_with_the_same_name_joins_the_thing(self):
        self.build([("a", "Bookend, The")])
        near = (MOAB[0] + 0.0005, MOAB[1])
        self.assertEqual(self.candidates([("N1", "The Book End", near)]), (1, 0))
        self.assertEqual(self.ids()["N1"], "CR-0000001")

    def test_a_close_record_with_a_different_name_is_only_noted(self):
        self.build([("a", "West Buttress")])
        self.assertEqual(self.candidates([("N1", "East Buttress", MOAB)]), (0, 1))
        self.assertNotIn("N1", self.ids())
        self.assertEqual(self.conn.execute("SELECT thing_id FROM possible_matches").fetchone()[0], "CR-0000001")

    def test_the_same_name_far_away_is_not_joined(self):
        self.build([("a", "Main Wall")])
        self.assertEqual(self.candidates([("N1", "Main Wall", (MOAB[0] + 0.01, MOAB[1]))])[0], 0)

    def test_an_unnamed_close_record_joins_by_distance(self):
        self.build([("a", "Ancient Art")])
        self.assertEqual(self.candidates([("N1", None, MOAB)]), (1, 0))
        by = self.conn.execute("SELECT matched_by FROM thing_sources WHERE source_id='N1'").fetchone()[0]
        self.assertEqual(by, things.DISTANCE)

    def test_names_are_compared_without_articles_apostrophes_or_spacing(self):
        like = lambda a, b: self.conn.execute("SELECT name_likeness(%s, %s)", (a, b)).fetchone()[0]
        self.assertEqual(like("Titan, The", "The Titan"), 1)
        self.assertEqual(like("Killer's Crack", "Killers Crack"), 1)
        self.assertLess(like("West Buttress", "East Buttress"), 0.75)


class ClimbingLinkTests(unittest.TestCase):
    def test_a_mountain_project_link_gives_the_route_number(self):
        tags = {"climbing:url:mountainproject": "https://www.mountainproject.com/v/107054239"}
        self.assertEqual(climbing.mountain_project_id(tags), "107054239")
        tags = {"climbing:url:mountainproject": "https://www.mountainproject.com/route/105717310/stolen-chimney"}
        self.assertEqual(climbing.mountain_project_id(tags), "105717310")
        self.assertIsNone(climbing.mountain_project_id({}))

    def test_the_route_number_becomes_the_openbeta_id(self):
        self.assertEqual(climbing.openbeta_id("105717310"), "7fde8e9e-12f8-58b3-8215-1c6983dee392")
