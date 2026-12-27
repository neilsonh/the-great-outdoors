import os
import unittest

from great_outdoors.core import pg
from great_outdoors.trails import refine
from tests.core.test_pg import URL

TABLES = """
CREATE SCHEMA src_osm;
CREATE TABLE src_osm.trails (
    way_id bigint, kind text, name text, sac_scale text, mtb_scale text, mtb_scale_imba text, bicycle text,
    foot text, surface text, piste_type text, piste_difficulty text, tags jsonb, geom geometry(LineString, 4326));
CREATE TABLE src_osm.routes (
    relation_id bigint, route text, name text, network text, mtb_scale text, mtb_scale_imba text,
    tags jsonb DEFAULT '{}', geom geometry(MultiLineString, 4326));
CREATE TABLE src_osm.places (
    osm_type text, osm_id bigint, kind text, name text, tags jsonb DEFAULT '{}', geom geometry(Point, 4326));
"""


def line(west, east, lat=38.6):
    return f"SRID=4326;LINESTRING({west} {lat}, {east} {lat})"


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class TrailRulesTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        self.conn.execute(TABLES)

    def tearDown(self):
        self.conn.close()

    def way(self, way_id, name, west, east, kind="path", lat=38.6, **columns):
        self.conn.execute(
            "INSERT INTO src_osm.trails (way_id, kind, name, mtb_scale, sac_scale, surface, geom) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                way_id,
                kind,
                name,
                columns.get("mtb_scale"),
                columns.get("sac_scale"),
                columns.get("surface"),
                line(west, east, lat),
            ),
        )

    def route(self, relation_id, name, west, east, route="hiking"):
        self.conn.execute(
            "INSERT INTO src_osm.routes (relation_id, route, name, geom) VALUES (%s, %s, %s, ST_Multi(%s::geometry))",
            (relation_id, route, name, line(west, east)),
        )

    def build(self):
        return refine.build(self.conn, lambda line: None)

    def test_touching_pieces_with_one_name_are_one_trail(self):
        self.way(11, "Slickrock Trail", -109.60, -109.59, mtb_scale="3")
        self.way(12, "Slickrock Trail", -109.59, -109.58)
        self.way(13, "Porcupine Rim", -109.59, -109.58)
        counts = self.build()
        self.assertEqual(counts["trail"], 2)
        drawn = self.conn.execute(
            "SELECT GeometryType(geom), ST_NumGeometries(shape) FROM trails WHERE name = 'Slickrock Trail'"
        ).fetchone()
        self.assertEqual(drawn, ("POINT", 2))
        row = self.conn.execute("SELECT use, mtb_scale, length_m FROM trails WHERE name = 'Slickrock Trail'").fetchone()
        self.assertEqual(row[:2], ("mountain biking", "3"))
        self.assertGreater(row[2], 1500)

    def test_a_bike_only_trail_counts_when_graded_and_a_paved_or_ungraded_bike_path_does_not(self):
        self.way(11, "Vertigo", -109.60, -109.59, kind="cycleway", mtb_scale="2", surface="ground")
        self.way(12, "River Parkway", -109.50, -109.49, kind="cycleway", surface="asphalt")
        self.way(13, "City Bikeway", -109.40, -109.39, kind="cycleway", mtb_scale="0", surface="concrete")
        self.way(14, "Creek Bikeway", -109.30, -109.29, kind="cycleway", mtb_scale="0", surface="wood")
        self.way(15, "Skinny Line", -109.20, -109.19, kind="cycleway", mtb_scale="4", surface="wood")
        self.build()
        self.assertEqual(
            self.conn.execute("SELECT name, use FROM trails ORDER BY name DESC").fetchall(),
            [("Vertigo", "mountain biking"), ("Skinny Line", "mountain biking")],
        )

    def test_a_trail_keeps_its_id_when_an_older_bike_only_piece_joins_it(self):
        self.way(20, "Rush Trail", -109.60, -109.59)
        self.build()
        before = self.conn.execute("SELECT id FROM trails").fetchall()
        self.way(10, "Rush Trail", -109.59, -109.58, kind="cycleway", mtb_scale="2")
        self.build()
        self.assertEqual(self.conn.execute("SELECT id FROM trails WHERE status = 'active'").fetchall(), before)

    def test_the_same_name_far_apart_is_two_trails(self):
        self.way(11, "Blue Trail", -109.60, -109.59)
        self.way(12, "Blue Trail", -100.60, -100.59)
        self.assertEqual(self.build()["trail"], 2)

    def test_named_pieces_along_a_route_of_that_name_belong_to_the_route(self):
        self.route(1, "Wonderland Trail", -121.80, -121.70)
        self.way(11, "Wonderland Trail", -121.78, -121.76)
        self.way(12, "Spray Park Trail", -121.78, -121.76)
        counts = self.build()
        self.assertEqual((counts["named_trails_on_a_route"], counts["trail"]), (1, 2))
        thing = self.conn.execute("SELECT thing_id FROM thing_sources WHERE source = 'osm_trail' AND source_id = '11'")
        self.assertEqual(thing.fetchone()[0], "TR-0000001")

    def test_unnamed_paths_plain_tracks_and_bike_routes_are_not_trails(self):
        self.way(11, None, -109.60, -109.59)
        self.way(12, "Forest Road 123", -109.60, -109.59, kind="track", lat=38.7)
        self.way(13, "Gemini Bridges", -109.60, -109.59, kind="track", lat=38.8, mtb_scale="1")
        self.route(1, "US Bicycle Route 70", -109.60, -109.59, route="bicycle")
        self.assertEqual(self.build()["trail"], 1)

    def test_trailheads_and_bike_places_each_get_their_own_kind(self):
        for osm_id, kind in enumerate(("trailhead", "bike_park", "pump_track", "bmx_track", "camp_site")):
            self.conn.execute(
                "INSERT INTO src_osm.places VALUES ('N', %s, %s, %s, '{}', 'SRID=4326;POINT(-109.6 38.6)')",
                (osm_id, kind, kind),
            )
        self.build()
        ids = [r[0][:2] for r in self.conn.execute("SELECT id FROM things ORDER BY id").fetchall()]
        self.assertEqual(ids, ["BP", "BX", "PT", "TH"])

    def trailhead(self, lon, lat=38.6):
        self.conn.execute(
            "INSERT INTO src_osm.places VALUES ('N', 1, 'trailhead', 'Sand Flats', '{}', ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
            (lon, lat),
        )

    def trails_at_the_trailhead(self):
        return [
            r[0]
            for r in self.conn.execute(
                "SELECT t.name FROM trailhead_trails l JOIN things t ON t.id = l.trail_id ORDER BY 1"
            ).fetchall()
        ]

    def test_a_trail_that_touches_a_trailhead_is_linked_to_it(self):
        self.way(11, "Slickrock Trail", -109.60, -109.59)
        self.route(21, "Hell's Revenge", -109.60, -109.58, route="mtb")
        self.way(13, "Porcupine Rim", -109.50, -109.49)
        self.trailhead(-109.60)
        self.build()
        self.build()
        self.assertEqual(self.trails_at_the_trailhead(), ["Hell's Revenge", "Slickrock Trail"])

    def test_a_trail_that_passes_near_a_trailhead_without_touching_is_not_linked(self):
        self.way(11, "Slickrock Trail", -109.60, -109.59)
        self.trailhead(-109.60, lat=38.6005)
        self.build()
        self.assertEqual(self.trails_at_the_trailhead(), [])

    def test_a_rebuild_changes_nothing(self):
        self.route(1, "Wonderland Trail", -121.80, -121.70)
        self.way(11, "Wonderland Trail", -121.78, -121.76)
        self.way(12, "Spray Park Trail", -121.78, -121.76)
        self.build()
        before = self.conn.execute("SELECT id, name FROM things ORDER BY id").fetchall()
        counts = self.build()
        self.assertEqual(self.conn.execute("SELECT id, name FROM things ORDER BY id").fetchall(), before)
        self.assertEqual((counts["named_trails_added"], counts["gone"]), (0, 0))
