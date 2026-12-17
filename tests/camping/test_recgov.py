import io
import json
import os
import tempfile
import unittest
import unittest.mock
import zipfile
from pathlib import Path

from great_outdoors.camping import checks, popularity
from great_outdoors.camping.collectors.federal import recgov
from great_outdoors.core.db import connect, save_night_counts, upsert_facility
from great_outdoors.core.net import OutOfTime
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

    def quota_nights(self, endpoint, payload):
        found = recgov.parse(endpoint, json.dumps({"payload": payload}), "2027-05")
        return {n["night"][-2:]: (n["status"], n["quantity"]) for n in found}

    def test_the_tightest_of_several_quotas_decides_the_day(self):
        groups = {"2027-05-01T00:00:00Z": {"total": 12, "remaining": 0}}
        people = {"2027-05-01T00:00:00Z": {"total": 48, "remaining": 20}, "2027-06-01T00:00:00Z": {"total": 48}}
        zone = {"quota_type_maps": {"Groups": groups, "People": people, "Sites": None}}
        self.assertEqual(self.quota_nights("permitdayuse", {"7": zone}), {"01": ("reserved", 0)})
        self.assertEqual(self.quota_nights("permitwbe", {"availability": {"7": zone}}), {"01": ("reserved", 0)})
        self.assertEqual(self.quota_nights("permitwbe", {"availability": {"7": {"quota_type_maps": None}}}), {})

    def test_quota_day_flags(self):
        days = {
            "2027-05-01": {"total": 12, "remaining": 12, "show_lottery": True},
            "2027-05-02": {"total": 12, "remaining": 3, "show_lottery": True},
            "2027-05-03": {"total": 0, "remaining": 0, "show_walkup": True},
            "2027-05-04": {"total": 12, "remaining": 12, "is_hidden": True},
            "2027-05-05": {"total": 0, "remaining": 0},
        }
        got = self.quota_nights("permitdayuse", {"7": {"quota_type_maps": {"Groups": days}}})
        self.assertEqual(
            [got[d][0] for d in sorted(got)], ["lottery", "available", "walk_up", "not_released", "closed"]
        )

    def test_the_site_says_which_system_each_permit_uses(self):
        lists = {key: [] for key in recgov.PERMIT_SYSTEMS} | {
            "water_permit_ids": ["621744"],
            "hunting_permit_ids": ["5121212"],
        }
        got = recgov.permit_endpoints(connect(":memory:"), lambda *a: json.dumps({"payload": lists}))
        self.assertEqual(got, {"621744": "permitwbe", "5121212": "permithunting"})

    def test_request_urls_encode_colons(self):
        url, body = recgov.request_for("camp", "232445", "2027-01")
        self.assertIn("start_date=2027-01-01T00%3A00%3A00.000Z", url)
        self.assertIsNone(body)
        url, _ = recgov.request_for("permitinyo", "445860", "2027-02")
        self.assertIn("end_date=2027-02-28", url)


class PermitZoneTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.asked = []

    def read(self, endpoint, fetcher):
        fid = upsert_facility(self.conn, "recgov", "4675337", "permit", endpoint, "Grand Canyon")
        facility = self.conn.execute("SELECT * FROM facilities WHERE id=?", (fid,)).fetchone()
        return recgov.read_month(self.conn, {"id": "recgov"}, facility, "2027-01", None, fetcher)

    def site(self, conn, source, url, body):
        if len(self.asked) == self.stop_after:
            raise OutOfTime(source)
        self.asked.append(url)
        if url.endswith("/permitcontent/4675337"):
            zones = {str(z): {"name": f"Zone {z}", "is_active": z != 3, "is_hidden": z == 4} for z in range(1, 5)}
            return json.dumps({"payload": {"divisions": zones}})
        day = {"2027-01-02": {"total": 4, "remaining": 1}}
        return json.dumps({"payload": {"quota_type_maps": {"Groups": day}}})

    def test_a_permit_read_zone_by_zone_picks_up_where_it_ran_out_of_time(self):
        self.stop_after = 2
        with self.assertRaises(OutOfTime):
            self.read("permititinerary", self.site)
        self.stop_after = None
        nights, _, _, requests = self.read("permititinerary", self.site)
        self.assertEqual(
            [(n["unit"], n["name"], n["quantity"]) for n in nights], [("1", "Zone 1", 1), ("2", "Zone 2", 1)]
        )
        self.assertEqual((requests, len(self.asked)), (1, 3))

    def test_a_river_out_of_season_has_no_dates_but_other_errors_still_count(self):
        def closed(*a):
            raise IOError('recgov: HTTP 400 on x: {"error":"The season has not been opened for this location"}')

        def broken(*a):
            raise IOError("recgov: HTTP 400 on x: bad request")

        self.assertEqual(self.read("permitwbe", closed)[0], [])
        with self.assertRaises(IOError):
            self.read("permitwbe", broken)

    def test_a_permit_group_we_have_never_seen_is_written_down(self):
        conn = connect(":memory:")
        systems = {key: [] for key in recgov.PERMIT_SYSTEMS} | {
            "drone_permit_ids": ["1", "2"],
            "lottery_permit_ids": [],
        }
        recgov.permit_endpoints(conn, lambda *a: json.dumps({"payload": systems}))
        rows = conn.execute("SELECT label, places FROM unknown_types").fetchall()
        self.assertEqual([tuple(r) for r in rows], [("permit group: drone_permit_ids", 2)])

    def test_permits_missing_from_the_public_file_are_read_from_the_site(self):
        conn = setup_db()
        pages = {
            "1": {"name": "Cape Beach Driving", "is_inactive": False, "addresses": [{"state": "NC"}], "latitude": 35.9},
            "2": {"name": "(OLD) Bus Parking (OLD)", "is_inactive": True},
        }
        for ext, kind in (("2", "permit"), ("4", "permit")):
            upsert_facility(conn, "recgov", ext, kind, "permitvehicle", "x")
        conn.execute("UPDATE facilities SET listed_at = '2026-01-01T00:00:00Z' WHERE ext_id = '2'")

        def fetcher(c, source, url):
            ext = url.rsplit("/", 1)[1]
            if ext not in pages:
                raise IOError(f"recgov: HTTP 404 on {url}")
            return json.dumps({"payload": pages[ext]})

        endpoints = {ext: "permitvehicle" for ext in "1234"}
        self.assertEqual(recgov.load_unlisted(conn, endpoints, "2026-12-01T00:00:00Z", fetcher), 1)
        rows = conn.execute("SELECT ext_id, name, state, active FROM facilities ORDER BY ext_id").fetchall()
        self.assertEqual(
            [tuple(r) for r in rows], [("1", "Cape Beach Driving", "NC", 1), ("2", "x", None, 0), ("4", "x", None, 1)]
        )

    def test_a_broken_download_leaves_the_last_good_list(self):
        path = Path(tempfile.mkdtemp()) / "list.zip"
        path.write_bytes(b"last good")

        def half(url, to):
            part = to.with_suffix(".part")
            part.write_bytes(b"half a file")
            return part

        with self.assertRaises(zipfile.BadZipFile):
            recgov.download_list(path, half)
        self.assertEqual(path.read_bytes(), b"last good")

    def test_a_hunting_permit_has_no_calendar_to_ask_for(self):
        self.stop_after = 0
        self.assertEqual(self.read("permithunting", self.site)[0], [])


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
