import io
import json
import os
import unittest
import unittest.mock
import zipfile
from pathlib import Path

from great_outdoors.camping import checks, popularity
from great_outdoors.camping.collectors.federal import recgov
from great_outdoors.core.db import connect, save_night_counts, upsert_facility
from tests.helpers import AT, camp_payload, setup_db


class RecgovParseTests(unittest.TestCase):
    def test_a_campground_reply_without_campsites_is_a_layout_change(self):
        with self.assertRaisesRegex(ValueError, "layout changed"):
            recgov.parse("camp", json.dumps({"error": "nope"}), "2027-01")
        self.assertEqual(recgov.parse("camp", json.dumps({"campsites": {}, "count": 0}), "2027-01"), [])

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

    def test_nights_without_a_quota_are_not_counted_as_bookable(self):
        conn = setup_db()
        fid = upsert_facility(conn, "recgov", "6", "permit", "permit", "Desolation", state="CA")
        day = {"total": 999, "remaining": 999}
        text = json.dumps(
            {
                "payload": {
                    "availability": {
                        "41": {"date_availability": {"2027-01-01T00:00:00Z": day}},
                        "42": {"date_availability": {"2027-01-01T00:00:00Z": day}},
                    }
                }
            }
        )
        save_night_counts(conn, fid, recgov.parse("permit", text, "2027-01"), AT)
        row = conn.execute("SELECT available, reserved, walk_up FROM night_counts").fetchone()
        self.assertEqual(tuple(row), (0, 0, 2))
        self.assertEqual(checks.failing(conn), [])
        conn.execute("UPDATE night_counts SET available = 1999998")
        self.assertEqual(checks.failing(conn), ["1 of 1 nights count a placeholder quota as open spots"])


class RecgovNightTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.a = upsert_facility(self.conn, "recgov", "100", "campground", "camp", "A")
        self.b = upsert_facility(self.conn, "recgov", "200", "campground", "camp", "B")

    def test_nights_split_into_open_booked_and_closed(self):
        night = "2027-01-02"
        save_night_counts(
            self.conn,
            self.a,
            [{"night": night, "status": s} for s in ("available", "available", "reserved", "reserved", "closed")],
            AT,
        )
        got = popularity.nights(self.conn, self.a, "2027-01-01", "2027-01-05")[night]
        self.assertEqual(got, {"available": 2, "reserved": 2, "closed": 1})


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
        result = recgov.load_ridb(conn, path, {})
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
            ("CA", "broad", "https://www.recreation.gov/permits/234652"),
        )
