import os
import unittest

from great_outdoors.core import pg
from great_outdoors.hot_springs import noaa, refine
from great_outdoors.layers import wikimedia
from tests.core.test_pg import URL

OSM_PLACES = """
CREATE TABLE src_osm.places (
    osm_type text, osm_id bigint, kind text, name text, tags jsonb DEFAULT '{}', geom geometry(Point, 4326)
)
"""


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class HotSpringRulesTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        self.conn.execute("CREATE SCHEMA src_hotsprings")
        self.conn.execute(noaa.TABLE)
        self.conn.execute("CREATE SCHEMA src_osm")
        self.conn.execute(OSM_PLACES)

    def tearDown(self):
        self.conn.close()

    def noaa(self, name, lat, lon, temp_f=120):
        self.conn.execute(
            "INSERT INTO src_hotsprings.springs (state, name, temp_f, lat, lon) VALUES ('ID', %s, %s, %s, %s)",
            (name, temp_f, lat, lon),
        )

    def osm(self, osm_id, name, lat, lon, tags="{}"):
        self.conn.execute(
            "INSERT INTO src_osm.places VALUES ('N', %s, 'hot_spring', %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
            (osm_id, name, tags, lon, lat),
        )

    def springs(self):
        rows = self.conn.execute("SELECT name, temp_f, pools, ST_Y(geom) FROM hot_springs ORDER BY id").fetchall()
        return [(name, temp, pools, round(lat, 4)) for name, temp, pools, lat in rows]

    def photo(self, label, lat, lon, kinds, file):
        self.conn.execute(
            """INSERT INTO src_wikimedia.photos VALUES
               (%s, %s, %s, %s, %s, %s, false, %s, 'p', 'image/jpeg', 2000, 1000, 'A', 'CC0')""",
            (file, label, lon, lat, kinds, file, file),
        )

    def test_a_spring_gets_its_own_photo_and_never_the_town_named_after_it(self):
        self.conn.execute(wikimedia.TABLE)
        self.osm(1, "Granite Hot Spring", 43.0, -110.0)
        self.osm(2, None, 44.0, -110.0)
        self.osm(3, None, 45.0, -110.0)
        self.osm(6, None, 44.0002, -110.0)
        self.osm(7, "Bagby Hot Springs", 44.9, -122.1)
        self.osm(4, "Steamboat Springs", 40.5, -106.8)
        self.osm(5, "Scenic Hot Springs", 47.7, -121.1)
        self.photo("Granite Hot Springs, Wyoming", 43.005, -110.0, "hot spring", "Granite.jpg")
        self.photo("Fifth Water Hot Springs", 44.0001, -110.0, "hot spring", "Fifth.jpg")
        self.photo("Down The Road Spring", 45.002, -110.0, "hot spring", "Other.jpg")
        self.photo("Bagby Hot Springs", 44.9, -122.1, "hot spring", "BagbyHotSpringsSign.jpg")
        self.photo("Steamboat Springs", 40.5, -106.8, "city in the United States", "Main street.jpg")
        self.photo("Scenic Hot Springs", 47.7, -121.1, "hot spring", "Baths, ca 1900.jpg")
        self.assertEqual(refine.build(self.conn, lambda line: None)["photos"], 2)
        rows = self.conn.execute("SELECT url FROM thing_photos ORDER BY url").fetchall()
        self.assertEqual(rows, [("Fifth.jpg",), ("Granite.jpg",)])

    def test_one_osm_point_beside_a_noaa_spring_is_the_same_spring(self):
        self.noaa("Goldbug Hot Springs", 44.905, -113.93)
        self.osm(1, "Gold Bug", 44.9052, -113.93, '{"access": "yes"}')
        counts = refine.build(self.conn, lambda line: None)
        self.assertEqual((counts["hot_spring"], counts["hot_spring_pool"]), (1, 0))
        self.assertEqual(self.springs(), [("Goldbug Hot Springs", 120, 0, 44.9052)])
        fields = dict(self.conn.execute("SELECT field, source FROM thing_fields").fetchall())
        self.assertEqual(
            (fields["name"], fields["temp_f"], fields["location"], fields["access"]), ("noaa", "noaa", "osm", "osm")
        )
        names = {r[0] for r in self.conn.execute("SELECT name FROM thing_names").fetchall()}
        self.assertEqual(names, {"Goldbug Hot Springs", "Gold Bug"})

    def test_several_osm_points_become_pools_under_the_spring(self):
        self.noaa("River Group", 44.56, -110.83)
        self.osm(1, None, 44.5601, -110.83)
        self.osm(2, "Azure Spring", 44.5603, -110.83)
        refine.build(self.conn, lambda line: None)
        self.assertEqual(self.springs(), [("River Group", 120, 2, 44.56)])
        parents = {r[0] for r in self.conn.execute("SELECT parent_id FROM hot_spring_pools").fetchall()}
        self.assertEqual(parents, {"HS-0000001"})

    def test_an_osm_spring_far_from_any_noaa_spring_stands_alone(self):
        self.noaa("Goldbug Hot Springs", 44.905, -113.93)
        self.osm(1, "Lonely Spring", 45.5, -113.93)
        refine.build(self.conn, lambda line: None)
        self.assertEqual([s[0] for s in self.springs()], ["Goldbug Hot Springs", "Lonely Spring"])

    def test_a_rebuild_changes_nothing(self):
        self.noaa("River Group", 44.56, -110.83)
        self.osm(1, None, 44.5601, -110.83)
        self.osm(2, None, 44.5603, -110.83)
        refine.build(self.conn, lambda line: None)
        before = self.conn.execute("SELECT id, name, parent_id FROM things ORDER BY id").fetchall()
        counts = refine.build(self.conn, lambda line: None)
        self.assertEqual(self.conn.execute("SELECT id, name, parent_id FROM things ORDER BY id").fetchall(), before)
        self.assertEqual((counts["pools_added"], counts["gone"]), (0, 0))
