import io
import json
import os
import unittest
import unittest.mock
import zipfile
from datetime import timedelta
from pathlib import Path

from great_outdoors import popularity
from great_outdoors.collectors.federal import recgov
from great_outdoors.db import connect, save_night_counts, upsert_facility
from tests.helpers import AT, TODAY, camp_payload, search_payload, setup_db


class RecgovParseTests(unittest.TestCase):
    def test_camp_statuses_are_normalized_and_other_months_dropped(self):
        text = camp_payload(
            {
                "1": {"2027-01-01": "Available", "2027-01-02": "Reserved", "2027-02-01": "Available"},
                "2": {"2027-01-01": "NYR", "2027-01-02": "Mystery"},
            }
        )
        nights = recgov.parse("camp", text, "2027-01")
        got = {(n["unit"], n["night"]): n["status"] for n in nights}
        self.assertEqual(
            got,
            {
                ("1", "2027-01-01"): "available",
                ("1", "2027-01-02"): "reserved",
                ("2", "2027-01-01"): "not_released",
                ("2", "2027-01-02"): "unknown",
            },
        )

    def test_permit_remaining_becomes_status_and_quantity(self):
        text = json.dumps(
            {
                "payload": {
                    "availability": {
                        "31": {
                            "date_availability": {
                                "2027-05-01T00:00:00Z": {"total": 10, "remaining": 2},
                                "2027-05-02T00:00:00Z": {"total": 10, "remaining": 0},
                                "2027-05-03T00:00:00Z": {"total": 0, "remaining": 0},
                            }
                        }
                    }
                }
            }
        )
        got = {n["night"]: (n["status"], n["quantity"]) for n in recgov.parse("permit", text, "2027-05")}
        self.assertEqual(
            got, {"2027-05-01": ("available", 2), "2027-05-02": ("reserved", 0), "2027-05-03": ("closed", 0)}
        )

    def test_inyo_permit_flags(self):
        text = json.dumps(
            {
                "payload": {
                    "2027-05-01": {"7": {"total": 5, "remaining": 5, "is_walkup": True}},
                    "2027-05-02": {"7": {"not_yet_released": True}},
                }
            }
        )
        got = {n["night"]: n["status"] for n in recgov.parse("permitinyo", text, "2027-05")}
        self.assertEqual(got, {"2027-05-01": "walk_up", "2027-05-02": "not_released"})

    def test_request_urls_encode_colons(self):
        url, body = recgov.request_for("camp", "232445", "2027-01")
        self.assertIn("start_date=2027-01-01T00%3A00%3A00.000Z", url)
        self.assertIsNone(body)
        url, _ = recgov.request_for("permitinyo", "445860", "2027-02")
        self.assertIn("end_date=2027-02-28", url)


class PermitCountTests(unittest.TestCase):
    def test_permits_are_counted_by_quota_not_trailheads(self):
        conn = setup_db()
        fid = upsert_facility(conn, "recgov", "5", "permit", "permit", "Whitney")
        text = json.dumps(
            {
                "payload": {
                    "availability": {
                        "31": {"date_availability": {"2027-05-01T00:00:00Z": {"total": 100, "remaining": 10}}},
                        "32": {"date_availability": {"2027-05-01T00:00:00Z": {"total": 20, "remaining": 0}}},
                    }
                }
            }
        )
        save_night_counts(conn, fid, recgov.parse("permit", text, "2027-05"), AT)
        row = conn.execute("SELECT available, reserved FROM night_counts").fetchone()
        self.assertEqual(tuple(row), (10, 110))


class RecgovSearchTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.a = upsert_facility(self.conn, "recgov", "100", "campground", "camp", "A")
        self.b = upsert_facility(self.conn, "recgov", "200", "campground", "camp", "B")

    def test_night_counts_replace_the_previous_search_and_page_until_short(self):
        pages = [search_payload([("100", 3, 40)], full=True), search_payload([("200", 1, 10)])]
        urls = []
        n = recgov.search_night(self.conn, "2027-01-02", lambda url: (urls.append(url), pages[len(urls) - 1])[1])
        self.assertEqual((n, "start=500" in urls[1]), (2, True))
        got = dict(self.conn.execute("SELECT facility_id, open_sites FROM search_open").fetchall())
        self.assertEqual(got, {self.a: 3, self.b: 1})
        self.assertEqual(self.conn.execute("SELECT sites FROM facilities WHERE id=?", (self.a,)).fetchone()[0], 40)
        recgov.search_night(self.conn, "2027-01-02", lambda url: search_payload([("100", 2, 40)]))
        got = dict(self.conn.execute("SELECT facility_id, open_sites FROM search_open").fetchall())
        self.assertEqual(got, {self.a: 2})

    def test_near_nights_daily_far_nights_a_third_each_day(self):
        nights = recgov.nights_due(TODAY)
        self.assertEqual(nights[:60], [(TODAY + timedelta(days=i)).isoformat() for i in range(60)])
        far = [n for n in nights if n >= (TODAY + timedelta(days=60)).isoformat()]
        self.assertTrue(95 <= len(far) <= 110)
        self.assertEqual(recgov.next_night(self.conn, TODAY), TODAY.isoformat())

    def test_newer_search_replaces_the_grid_open_count(self):
        night = "2027-01-02"
        save_night_counts(
            self.conn,
            self.a,
            [{"night": night, "status": s} for s in ("available", "available", "reserved", "reserved", "closed")],
            AT,
        )
        self.conn.execute("INSERT INTO search_nights VALUES (?, ?, 1)", (night, "2026-12-09T00:00:00Z"))
        self.conn.execute("INSERT INTO search_open VALUES (?, ?, 1)", (self.a, night))
        got = popularity.nights(self.conn, self.a, "2027-01-01", "2027-01-05")[night]
        self.assertEqual(got, {"available": 1, "reserved": 3, "closed": 1})


class InventoryTests(unittest.TestCase):
    def test_ridb_export_loads_places_facilities_units_and_tiers(self):
        def csv_text(header, *rows):
            return "\n".join([",".join(header)] + [",".join(r) for r in rows]) + "\n"

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr(
                "Facilities_API_v1.csv",
                csv_text(
                    [
                        "FacilityID",
                        "ParentRecAreaID",
                        "FacilityName",
                        "FacilityTypeDescription",
                        "Reservable",
                        "FacilityLatitude",
                        "FacilityLongitude",
                    ],
                    ["232445", "2994", "WATCHMAN CAMPGROUND", "Campground", "true", "37.19", "-112.98"],
                    ["234652", "2991", "Half Dome Permits", "Permit", "true", "37.7", "-119.5"],
                    ["999", "", "(OLD) Gone", "Campground", "true", "1", "1"],
                    ["5", "", "Visitor Center", "Facility", "false", "1", "1"],
                ),
            )
            zf.writestr(
                "FacilityAddresses_API_v1.csv",
                csv_text(
                    ["FacilityID", "FacilityAddressType", "AddressStateCode"],
                    ["232445", "Mailing", "Colorado"],
                    ["232445", "Physical", "UT"],
                ),
            )
            zf.writestr(
                "RecAreaAddresses_API_v1.csv",
                csv_text(["RecAreaID", "RecAreaAddressType", "AddressStateCode"], ["2991", "Default", "CA"]),
            )
            zf.writestr(
                "RecAreas_API_v1.csv",
                csv_text(
                    ["RecAreaID", "RecAreaName", "RecAreaLatitude", "RecAreaLongitude"],
                    ["2994", "Zion National Park", "37.3", "-113"],
                    ["2991", "Yosemite National Park", "37.8", "-119.5"],
                ),
            )
            zf.writestr(
                "Campsites_API_v1.csv",
                csv_text(
                    [
                        "CampsiteID",
                        "FacilityID",
                        "CampsiteName",
                        "Loop",
                        "CampsiteType",
                        "CampsiteLatitude",
                        "CampsiteLongitude",
                    ],
                    ["332", "232445", "E002", "Zion Group Sites", "GROUP", "37.1", "-112.9"],
                ),
            )
        path = Path(os.environ["GREAT_OUTDOORS_DATA"]) / "ridb.zip"
        path.write_bytes(buf.getvalue())
        conn = connect(":memory:")
        result = recgov.load_ridb(conn, path, {"recgov_permit": [234652]})
        self.assertEqual(result, {"facilities": 2, "places": 2, "units": 1})
        rows = {
            r["ext_id"]: dict(r)
            for r in conn.execute("SELECT f.*, p.name AS place FROM facilities f JOIN places p ON p.id = f.place_id")
        }
        self.assertEqual(
            (rows["232445"]["name"], rows["232445"]["state"], rows["232445"]["tier"], rows["232445"]["place"]),
            ("Watchman Campground", "UT", "broad", "Zion National Park"),
        )
        self.assertEqual(
            (rows["234652"]["state"], rows["234652"]["tier"], rows["234652"]["url"]),
            ("CA", "famous", "https://www.recreation.gov/permits/234652"),
        )
