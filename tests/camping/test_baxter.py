import json
import unittest
from datetime import date

from great_outdoors.camping.collectors.state import baxter

SITES = [
    {"id": "221", "name": "Lean-To 1", "loop": "Abol", "type": "Lean-To"},
    {"id": "587", "name": "Cabin Crew Camp", "loop": "Chimney Pond", "type": "Cabin"},
]


def week(bookings, blackouts):
    return json.dumps({"success": 1, "data": {"bookings": bookings, "blackouts": blackouts}})


class BaxterTests(unittest.TestCase):
    def test_only_the_dates_and_blackout_types_are_kept_from_a_week(self):
        reply = week(
            {"221": {"2027-07-12": {"personID": "84", "adult": "2", "date": "2027-07-12"}}},
            {"587": {"2027-07-13": {"blackoutTypeWord": "Closed", "note": ""}}},
        )
        self.assertEqual(
            baxter.parse_week(reply),
            {"bookings": {"221": ["2027-07-12"]}, "blackouts": {"587": {"2027-07-13": "Closed"}}},
        )

    def test_an_empty_week_comes_back_as_lists(self):
        self.assertEqual(baxter.parse_week(week([], [])), {"bookings": {}, "blackouts": {}})

    def test_booked_closed_phone_only_open_and_unreleased_nights(self):
        merged = {
            "bookings": {"221": ["2027-04-10"]},
            "blackouts": {"587": {"2027-04-10": "Closed", "2027-04-11": "Offline Only"}},
        }
        nights = baxter.nights_for(SITES, merged, ["2027-04-10", "2027-04-11", "2027-04-20"], "2027-04-14")
        found = {(n["unit"], n["night"]): n["status"] for n in nights}
        self.assertEqual(
            found,
            {
                ("221", "2027-04-10"): "reserved",
                ("587", "2027-04-10"): "closed",
                ("221", "2027-04-11"): "available",
                ("587", "2027-04-11"): "walk_up",
                ("221", "2027-04-20"): "not_released",
                ("587", "2027-04-20"): "not_released",
            },
        )

    def test_a_new_blackout_type_is_unknown(self):
        merged = {"bookings": {}, "blackouts": {"221": {"2027-04-10": "Storm"}}}
        night = baxter.nights_for(SITES[:1], merged, ["2027-04-10"], "2027-04-14")[0]
        self.assertEqual((night["status"], night["raw"]), ("unknown", "blackout Storm"))

    def test_admin_and_deleted_sites_are_left_out(self):
        base = {"campgroundName": "Abol ", "campsiteTypeWord": "Tent", "campsiteNumber": "3", "campsiteName": ""}
        reply = json.dumps(
            {
                "data": [
                    base | {"campsiteID": "1", "deleted": "0", "adminOnly": "0", "campgroundAdminOnly": "0"},
                    base | {"campsiteID": "2", "deleted": "1", "adminOnly": "0", "campgroundAdminOnly": "0"},
                    base | {"campsiteID": "3", "deleted": "0", "adminOnly": "1", "campgroundAdminOnly": "0"},
                ]
            }
        )
        self.assertEqual(baxter.parse_campsites(reply), [{"id": "1", "name": "Tent 3", "loop": "Abol", "type": "Tent"}])

    def test_four_months_ahead_clamps_to_the_month_end(self):
        self.assertEqual(baxter.add_months(date(2026, 10, 31), 4), date(2027, 2, 28))
        self.assertEqual(baxter.add_months(date(2026, 12, 14), 4), date(2027, 4, 14))

    def test_a_month_is_read_a_week_at_a_time_from_today(self):
        self.assertEqual(
            baxter.weeks("2026-12", date(2026, 12, 14)), [date(2026, 12, 14), date(2026, 12, 21), date(2026, 12, 28)]
        )
