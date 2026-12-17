import os
import unittest

from great_outdoors.core import pg
from great_outdoors.layers import land
from tests.core.test_pg import URL

UNITS = [
    (1, "Price Field Office", "BLM", "FED", "FED", "BLM", "UT", 50000),
    (2, "Fishlake National Forest", "USFS", "FED", "FED", "USFS", "UT", 50000),
    (3, "Goblin Valley State Park", "SPR", "STAT", "STAT", "SPR", "UT", 5000),
    (4, "Unknown", "UNK", "UNK", "STAT", "SDNR", "UT", 500),
    (5, "Homeowners Open Space", "PVT", "PVT", "PVT", "PVT", "UT", 5000),
    (6, "Papahanaumokuakea Marine National Monument", "FWS", "FED", "FED", "FWS", "HI", 283000000),
    (7, "Mariana Trench National Wildlife Refuge", "FWS", "FED", "FED", "FWS", "UNKF", 50000000),
    (8, "Lions Park", "CITY", "LOC", "LOC", "CITY", "UT", 5),
    (9, "Mystery", "UNK", "UNK", "PVT", "PVT", "UT", 5000),
    (10, "Arctic National Wildlife Refuge", "FWS", "FED", "FED", "FWS", "AK", 500),
    (11, "Arctic National Wildlife Refuge", "FWS", "FED", "FED", "FWS", "AK", 500),
    (12, "Fish Springs National Wildlife Refuge", "FWS", "FED", "FED", "FWS", "UT", 500),
]
SOURCES = {10: "FWS_PADUS3_0Fee", 11: "FWS_PADUS4_0Fee", 12: "FWS_PADUS3_0Fee"}


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class PublicLandTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        self.conn.execute("DROP SCHEMA IF EXISTS src_padus CASCADE")
        self.conn.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        self.conn.execute("CREATE SCHEMA src_padus")
        self.conn.execute(
            "CREATE TABLE src_padus.fee (fid int, unit_nm text, mang_name text, mang_type text, own_type text,"
            " own_name text, state_nm text, gis_acres int, pub_access text, agg_src text, geom geometry(MultiPolygon, 4326))"
        )
        for unit in UNITS:
            self.conn.execute(
                "INSERT INTO src_padus.fee VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'OA', %s,"
                " ST_Multi(ST_Buffer(ST_SetSRID(ST_MakePoint(%s, 39), 4326), 0.4)))",
                (*unit, SOURCES.get(unit[0], "State file"), -110 - unit[0]),
            )
        land.draw_public_land(self.conn)

    def tearDown(self):
        self.conn.execute("DROP SCHEMA src_padus CASCADE")
        self.conn.commit()
        self.conn.close()

    def test_only_public_land_is_kept_and_open_ocean_is_not(self):
        rows = self.conn.execute("SELECT fid, owner, name, manager FROM src_padus.land ORDER BY fid").fetchall()
        self.assertEqual(
            rows,
            [
                (1, "blm", "Price Field Office", "BLM"),
                (2, "usfs", "Fishlake National Forest", "USFS"),
                (3, "state", "Goblin Valley State Park", "SPR"),
                (4, "state", None, "SDNR"),
                (8, "local", "Lions Park", "CITY"),
                (11, "fws", "Arctic National Wildlife Refuge", "FWS"),
                (12, "fws", "Fish Springs National Wildlife Refuge", "FWS"),
            ],
        )

    def test_small_places_appear_only_as_you_zoom_in(self):
        rows = self.conn.execute(
            "SELECT level, array_agg(DISTINCT fid ORDER BY fid) FROM src_padus.land_overview GROUP BY 1 ORDER BY 1"
        ).fetchall()
        self.assertEqual(rows, [(5, [1, 2, 3]), (7, [1, 2, 3, 4, 11, 12]), (9, [1, 2, 3, 4, 11, 12])])

    def test_drawing_again_replaces_the_last_drawing(self):
        before = self.conn.execute("SELECT count(*) FROM src_padus.land_overview").fetchone()
        land.draw_public_land(self.conn)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM src_padus.land_overview").fetchone(), before)


if __name__ == "__main__":
    unittest.main()
