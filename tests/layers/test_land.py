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

    def test_land_across_the_date_line_does_not_wrap_around_the_world(self):
        self.conn.execute(
            "INSERT INTO src_padus.fee (fid, unit_nm, geom) VALUES (99, 'Ocean Monument', ST_GeomFromText("
            "'MULTIPOLYGON(((179 25, 179.9 25, -179.9 25, -170 25, -170 30, -179.9 30, 179.9 30, 179 30, 179 25)))', 4326))"
        )
        land.cut_into_pieces(self.conn, "src_padus", ("fee",))
        hits = (
            "SELECT count(*) FROM src_padus.fee_pieces WHERE fid = 99 AND ST_Intersects(geom, ST_Point(%s, 28, 4326))"
        )
        self.assertEqual([self.conn.execute(hits, (lon,)).fetchone()[0] for lon in (-81, -175, 179.5)], [0, 1, 1])

    def test_small_places_appear_only_as_you_zoom_in(self):
        rows = self.conn.execute(
            "SELECT level, array_agg(DISTINCT fid ORDER BY fid) FROM src_padus.land_overview GROUP BY 1 ORDER BY 1"
        ).fetchall()
        self.assertEqual(rows, [(5, [1, 2, 3]), (7, [1, 2, 3, 4, 11, 12]), (9, [1, 2, 3, 4, 11, 12])])

    def test_drawing_again_replaces_the_last_drawing(self):
        before = self.conn.execute("SELECT count(*) FROM src_padus.land_overview").fetchone()
        land.draw_public_land(self.conn)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM src_padus.land_overview").fetchone(), before)


VEHICLES = (
    "passengerv highcleara truck fourwd_gt5 twowd_gt50 atv otherwheel tracked__2 other_oh_1 motorcycle passenge_1"
    " highclea_1 truck_date fourwd_g_1 twowd_gt_1 atv_dateso otherwhe_1 motorcyc_1"
).split()


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class ForestRoadTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        self.conn.execute("DROP SCHEMA IF EXISTS src_mvum CASCADE")
        self.conn.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        self.conn.execute("CREATE SCHEMA src_mvum")
        columns = ", ".join(f"{c} text" for c in VEHICLES)
        for table in ("roads", "trails"):
            self.conn.execute(
                f"CREATE TABLE src_mvum.{table} (id text, name text, forestname text, operationa text, seasonal text,"
                f" {columns}, geom geometry(MultiLineString, 4326))"
            )

    def tearDown(self):
        self.conn.execute("DROP SCHEMA src_mvum CASCADE")
        self.conn.commit()
        self.conn.close()

    def add(self, table, number, lon, upkeep=None, seasonal="yearlong", **vehicles):
        row = {"id": number, "operationa": upkeep, "seasonal": seasonal, **vehicles}
        marks = ", ".join(["%s"] * len(row))
        self.conn.execute(
            f"INSERT INTO src_mvum.{table} ({', '.join(row)}, geom) VALUES ({marks},"
            " ST_Multi(ST_MakeLine(ST_SetSRID(ST_MakePoint(%s, 39), 4326), ST_SetSRID(ST_MakePoint(%s, 39.1), 4326))))",
            (*row.values(), lon, lon),
        )

    def test_each_road_says_the_least_vehicle_that_can_drive_it(self):
        everything = {"passengerv": "open", "highcleara": "open", "atv": "open", "motorcycle": "open"}
        self.add("roads", "1", -110, "3 - SUITABLE FOR PASSENGER CARS", **everything)
        self.add("roads", "2", -111, "2 - HIGH CLEARANCE VEHICLES", **everything)
        self.add("trails", "3", -112, fourwd_gt5="open", atv="open")
        self.add("trails", "4", -113, atv="open", motorcycle="open")
        self.add("trails", "5", -114, motorcycle="open")
        self.add("trails", "6", -115)
        land.draw_forest_roads(self.conn)
        rows = self.conn.execute("SELECT number, vehicle FROM src_mvum.drivable ORDER BY number").fetchall()
        self.assertEqual(
            rows, [("1", "car"), ("2", "high_clearance"), ("3", "high_clearance"), ("4", "atv"), ("5", "motorcycle")]
        )

    def test_a_road_listed_many_times_is_drawn_once_with_its_season(self):
        for _ in range(3):
            self.add("roads", "1", -110, "2 - HIGH", "Seasonal", highcleara="open", highclea_1="04/01-11/30")
        self.add("roads", "2", -111, "2 - HIGH", "seasonal", highcleara="open", highclea_1="01/01-12/31")
        self.add("roads", "3", -112, "2 - HIGH", "seasonal", highcleara="open")
        land.draw_forest_roads(self.conn)
        rows = self.conn.execute("SELECT number, seasonal, season FROM src_mvum.drivable ORDER BY number").fetchall()
        self.assertEqual(rows, [("1", True, "04/01-11/30"), ("2", False, None), ("3", True, None)])


if __name__ == "__main__":
    unittest.main()
