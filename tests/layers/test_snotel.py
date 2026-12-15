import json
import unittest
from datetime import date

from great_outdoors.layers import snotel


def station(triplet, network="SNTL", **kw):
    return {
        "stationTriplet": triplet,
        "networkCode": network,
        "name": "Mt Hood Test Site",
        "stateCode": "OR",
        "countyName": "Clackamas",
        "huc": "170800010101",
        "elevation": 5370.0,
        "latitude": 45.32,
        "longitude": -121.72,
        "beginDate": "1980-10-01 00:00",
        "endDate": "2100-01-01 00:00",
    } | kw


class SnotelTests(unittest.TestCase):
    def test_only_snotel_stations_are_kept(self):
        text = json.dumps([station("651:OR:SNTL"), station("2057:AL:SCAN", network="SCAN")])
        rows = snotel.parse_stations(text)
        self.assertEqual([r[0] for r in rows], ["651:OR:SNTL"])
        self.assertEqual((rows[0][8], rows[0][9]), ("1980-10-01", "2100-01-01"))

    def test_readings_keep_station_element_day_value_and_unit(self):
        text = json.dumps(
            [
                {
                    "stationTriplet": "651:OR:SNTL",
                    "data": [
                        {
                            "stationElement": {"elementCode": "SNWD", "storedUnitCode": "in"},
                            "values": [{"date": "2026-12-13", "value": 13}, {"date": "2026-12-14"}],
                        }
                    ],
                }
            ]
        )
        self.assertEqual(
            list(snotel.parse_data(text)),
            [("651:OR:SNTL", "SNWD", "2026-12-13", 13, "in"), ("651:OR:SNTL", "SNWD", "2026-12-14", None, "in")],
        )

    def test_backfill_goes_newest_year_first_and_skips_years_before_a_station_opened(self):
        stations = [("a", 2024), ("b", 2026)]
        today = date(2026, 12, 15)
        self.assertEqual(snotel.next_backfill(stations, set(), today), (2026, ["a", "b"]))
        done = {("a", 2026), ("b", 2026)}
        self.assertEqual(snotel.next_backfill(stations, done, today), (2025, ["a"]))
        done |= {("a", 2025), ("a", 2024)}
        self.assertEqual(snotel.next_backfill(stations, done, today), (None, []))

    def test_backfill_asks_for_at_most_one_batch_of_stations(self):
        stations = [(str(i), 2026) for i in range(120)]
        year, group = snotel.next_backfill(stations, set(), date(2026, 12, 15))
        self.assertEqual(len(group), snotel.BATCH)

    def test_a_request_names_every_element_and_the_date_range(self):
        url = snotel.data_url(["651:OR:SNTL"], date(2026, 1, 1), date(2026, 12, 15))
        self.assertIn("elements=SNWD%2CWTEQ%2CPREC%2CTAVG%2CTMAX%2CTMIN", url)
        self.assertIn("beginDate=2026-01-01", url)

    def test_a_server_error_is_tried_once_more(self):
        calls = []

        def flaky(sqlite, source, url, delay):
            calls.append(delay)
            if len(calls) == 1:
                raise IOError("snotel: HTTP 500 on x")
            return "[]"

        self.assertEqual(snotel.read(None, "x", flaky), "[]")
        self.assertEqual(calls, [snotel.DELAY, snotel.RETRY_DELAY])

    def test_other_errors_are_not_retried(self):
        def missing(sqlite, source, url, delay):
            raise IOError("snotel: HTTP 404 on x")

        with self.assertRaises(IOError):
            snotel.read(None, "x", missing)
