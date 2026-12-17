import contextlib
import gzip
import io
import json
import os
import tempfile
import time
import types
import unittest
import unittest.mock
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from great_outdoors.camping import collect, scope, watches
from great_outdoors.camping.schedule import JITTER, ensure_plan, interval_hours
from great_outdoors.core import fetch, net
from great_outdoors.core.db import apply_snapshot, connect, save_night_counts, upsert_facility, upsert_provider
from tests.helpers import AT, TODAY, camp_payload, setup_db


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.fid = upsert_facility(self.conn, "recgov", "1", "campground", "camp", "Test")

    def snap(self, status, at, last=None, qty=1):
        return apply_snapshot(
            self.conn,
            self.fid,
            [{"unit": "s1", "name": "A1", "night": "2027-01-01", "status": status, "quantity": qty}],
            at,
            last,
        )

    def count(self, table):
        return self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_first_sighting_is_state_not_a_change(self):
        self.assertEqual(self.snap("available", "2026-12-01T00:00:00Z"), 0)
        self.assertEqual((self.count("availability"), self.count("changes"), self.count("units")), (1, 0, 1))

    def test_change_is_recorded_once_with_the_window_it_happened_in(self):
        self.snap("available", "2026-12-01T00:00:00Z")
        self.assertEqual(self.snap("available", "2026-12-01T00:05:00Z", "2026-12-01T00:00:00Z"), 0)
        self.assertEqual(self.snap("reserved", "2026-12-01T00:10:00Z", "2026-12-01T00:05:00Z"), 1)
        row = self.conn.execute("SELECT * FROM changes").fetchone()
        self.assertEqual(
            (row["old_status"], row["new_status"], row["last_checked_at"], row["seen_at"]),
            ("available", "reserved", "2026-12-01T00:05:00Z", "2026-12-01T00:10:00Z"),
        )
        cur = self.conn.execute("SELECT status, first_seen, changed_at FROM availability").fetchone()
        self.assertEqual(tuple(cur), ("reserved", "2026-12-01T00:00:00Z", "2026-12-01T00:10:00Z"))

    def test_quantity_change_alone_is_a_change(self):
        self.snap("available", "2026-12-01T00:00:00Z", qty=5)
        self.assertEqual(self.snap("available", "2026-12-01T01:00:00Z", qty=4), 1)


class CollectStepTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.fid = upsert_facility(self.conn, "recgov", "232445", "campground", "camp", "Watchman")
        ensure_plan(self.conn, TODAY, AT)

    def run_step(self, fetcher):
        provider = self.conn.execute("SELECT * FROM providers WHERE id='recgov'").fetchone()
        facility = self.conn.execute("SELECT * FROM facilities WHERE id=?", (self.fid,)).fetchone()
        task = dict(
            self.conn.execute(
                "SELECT * FROM fetch_plan WHERE facility_id=? AND month='2027-01'", (self.fid,)
            ).fetchone()
        )
        counts = Counter()
        collect.step(self.conn, provider, facility, task, TODAY, counts, Counter(), fetcher)
        return counts

    def test_identical_response_is_not_reparsed(self):
        text = camp_payload({"1": {"2027-01-01": "Available"}})
        first = self.run_step(lambda *a: text)
        second = self.run_step(lambda *a: text)
        self.assertEqual((first["nights_seen"], second["unchanged"], second["nights_seen"]), (1, 1, 0))

    def test_empty_facility_month_is_checked_weekly(self):
        text = camp_payload({})
        self.run_step(lambda *a: text)
        self.run_step(lambda *a: text)
        due = self.conn.execute(
            "SELECT next_due FROM fetch_plan WHERE facility_id=? AND month='2027-01'", (self.fid,)
        ).fetchone()[0]
        self.assertGreater(due, "2026-12-14")

    def test_unwatched_campground_keeps_night_counts_only(self):
        self.run_step(lambda *a: camp_payload({"1": {"2027-01-01": "Available"}, "2": {"2027-01-01": "Reserved"}}))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM availability").fetchone()[0], 0)
        row = self.conn.execute("SELECT available, reserved FROM night_counts WHERE night='2027-01-01'").fetchone()
        self.assertEqual(tuple(row), (1, 1))

    def test_watched_campground_keeps_sites_too(self):
        self.conn.execute("INSERT INTO watches (facility_id, created_at) VALUES (?, ?)", (self.fid, AT))
        self.run_step(lambda *a: camp_payload({"1": {"2027-01-01": "Available"}}))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM availability").fetchone()[0], 1)

    def test_month_with_unreleased_nights_comes_back_within_a_week(self):
        self.run_step(lambda *a: camp_payload({"1": {"2027-01-01": "Reserved", "2027-01-20": "NYR"}}))
        due = self.conn.execute(
            "SELECT next_due FROM fetch_plan WHERE facility_id=? AND month='2027-01'", (self.fid,)
        ).fetchone()[0]
        from datetime import datetime, timezone

        week = datetime.now(timezone.utc) + timedelta(hours=interval_hours("edge") * 1.15, minutes=1)
        self.assertLess(due, week.strftime("%Y-%m-%dT%H:%M:%SZ"))

    def due(self, month):
        return self.conn.execute(
            "SELECT next_due FROM fetch_plan WHERE facility_id=? AND month=?", (self.fid, month)
        ).fetchone()[0]

    def whole_park_site(self, requests):
        return types.SimpleNamespace(
            read_month=lambda *a: ([], "[]", "[]", requests), ONE_READ_COVERS_EVERY_MONTH=True, REUSE_SECONDS=21600
        )

    def test_a_read_that_covers_every_month_brings_the_other_months_due_at_once(self):
        later = "2027-06-01T00:00:00Z"
        self.conn.execute("UPDATE fetch_plan SET next_due=? WHERE facility_id=?", (later, self.fid))
        with unittest.mock.patch.object(collect, "for_provider", lambda pid: self.whole_park_site(requests=4)):
            self.run_step(None)
        self.assertLess(self.due("2026-12"), later)
        self.assertLess(self.due("2027-02"), later)
        self.assertGreater(self.due("2027-01"), self.due("2027-02"))

    def test_a_month_answered_from_kept_replies_leaves_the_other_months_alone(self):
        later = "2027-06-01T00:00:00Z"
        self.conn.execute("UPDATE fetch_plan SET next_due=? WHERE facility_id=?", (later, self.fid))
        with unittest.mock.patch.object(collect, "for_provider", lambda pid: self.whole_park_site(requests=0)):
            self.run_step(None)
        self.assertEqual((self.due("2026-12"), self.due("2027-02")), (later, later))

    def test_months_read_moments_ago_are_not_brought_forward_again(self):
        later = "2027-06-01T00:00:00Z"
        just_now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.conn.execute(
            "UPDATE fetch_plan SET next_due=?, last_fetched=? WHERE facility_id=?", (later, just_now, self.fid)
        )
        with unittest.mock.patch.object(collect, "for_provider", lambda pid: self.whole_park_site(requests=4)):
            self.run_step(None)
        self.assertEqual(self.due("2027-02"), later)

    def test_bad_requests_never_retire_a_facility_on_their_own(self):
        def bad(*a):
            raise IOError("recgov: HTTP 400 on x")

        self.run_step(bad)
        self.run_step(bad)
        self.assertEqual(self.conn.execute("SELECT active FROM facilities").fetchone()[0], 1)

    def test_two_not_found_errors_deactivate_the_facility(self):
        def gone(*a):
            raise IOError("recgov: HTTP 404 on x")

        self.run_step(gone)
        self.assertEqual(self.conn.execute("SELECT active FROM facilities").fetchone()[0], 1)
        self.run_step(gone)
        self.assertEqual(self.conn.execute("SELECT active FROM facilities").fetchone()[0], 0)

    def test_a_permit_is_retired_only_when_its_own_page_is_gone(self):
        self.conn.execute("UPDATE facilities SET kind='permit', endpoint='permit'")
        page_is_up = True

        def site(conn, source, url, body):
            if page_is_up and "permitcontent" in url:
                return "{}"
            raise IOError("recgov: HTTP 404 on x")

        for _ in range(3):
            self.run_step(site)
        self.assertEqual(self.conn.execute("SELECT active FROM facilities").fetchone()[0], 1)
        page_is_up = False
        self.run_step(site)
        self.assertEqual(self.conn.execute("SELECT active FROM facilities").fetchone()[0], 0)

    def server_error(self, *a):
        raise IOError("recgov: HTTP 500 on x")

    def healthy_neighbour_read_at(self, at):
        other = upsert_facility(self.conn, "recgov", "999", "campground", "camp", "Neighbour")
        self.conn.execute(
            "INSERT INTO fetch_plan (facility_id, month, next_due, last_fetched) VALUES (?, '2027-01', ?, ?)",
            (other, at, at),
        )

    def fail_since(self, days):
        started = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.conn.execute("UPDATE facilities SET failing_since=? WHERE id=?", (started, self.fid))
        return started

    def active(self):
        return self.conn.execute("SELECT active FROM facilities WHERE id=?", (self.fid,)).fetchone()[0]

    def test_a_facility_failing_for_days_while_its_site_works_is_retired(self):
        self.fail_since(4)
        self.healthy_neighbour_read_at(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.run_step(self.server_error)
        self.assertEqual(self.active(), 0)

    def test_days_of_pages_that_never_loaded_retire_nothing(self):
        def hangs(*a):
            raise IOError("recgov: HTTP 0 on x: Page.goto: Timeout 60000ms exceeded.")

        self.fail_since(4)
        self.healthy_neighbour_read_at(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.run_step(hangs)
        self.assertEqual(self.active(), 1)

    def test_days_of_pages_we_could_not_read_retire_nothing(self):
        def strange(*a):
            raise fetch.Unreadable("recgov: layout changed: no calendar", "<html>please wait</html>")

        self.fail_since(4)
        self.healthy_neighbour_read_at(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.run_step(strange)
        self.assertEqual(self.active(), 1)

    def failure_line(self, fetcher):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.run_step(fetcher)
        return out.getvalue().strip()

    def test_a_failure_is_logged_with_its_park_month_and_kind(self):
        def hangs(*a):
            raise IOError("recgov: HTTP 0 on x: Page.goto: Timeout 60000ms exceeded.")

        line = self.failure_line(hangs)
        self.assertIn("FAILED recgov park 232445 (Watchman) month 2027-01: no answer: ", line)
        self.assertNotIn("page saved", line)
        self.assertIn(": HTTP 500: ", self.failure_line(self.server_error))

    def test_a_page_we_could_not_read_is_kept_beside_its_log_line(self):
        def strange(*a):
            raise fetch.Unreadable("recgov: layout changed: no calendar", "<html>please wait</html>")

        line = self.failure_line(strange)
        self.assertIn(": unreadable page: ", line)
        saved = Path(line.split(" | page saved: ")[1])
        self.assertTrue(saved.name.startswith("failed_232445_2027-01_"))
        with gzip.open(saved, "rt", encoding="utf-8") as f:
            self.assertEqual(f.read(), "<html>please wait</html>")

    def test_a_whole_site_down_for_days_retires_nothing(self):
        started = self.fail_since(4)
        self.healthy_neighbour_read_at(started)
        self.conn.execute("UPDATE facilities SET failing_since=? WHERE id != ?", (started, self.fid))
        self.run_step(self.server_error)
        self.assertEqual(self.active(), 1)

    def test_a_server_error_for_under_three_days_keeps_the_facility(self):
        self.fail_since(2)
        self.healthy_neighbour_read_at(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.run_step(self.server_error)
        self.assertEqual(self.active(), 1)

    def test_a_good_read_clears_the_failing_streak(self):
        self.run_step(self.server_error)
        self.assertIsNotNone(
            self.conn.execute("SELECT failing_since FROM facilities WHERE id=?", (self.fid,)).fetchone()[0]
        )
        self.run_step(lambda *a: camp_payload({"1": {"2027-01-01": "Available"}}))
        self.assertIsNone(
            self.conn.execute("SELECT failing_since FROM facilities WHERE id=?", (self.fid,)).fetchone()[0]
        )

    def test_a_new_watch_sees_sites_even_when_the_grid_has_not_changed(self):
        text = camp_payload({"1": {"2027-01-01": "Available"}})
        self.run_step(lambda *a: text)
        self.conn.execute("INSERT INTO watches (facility_id, created_at) VALUES (?, ?)", (self.fid, AT))
        self.run_step(lambda *a: text)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM availability").fetchone()[0], 1)

    def test_an_unchanged_grid_still_counts_as_fresh(self):
        text = camp_payload({"1": {"2027-01-01": "Available"}})
        self.run_step(lambda *a: text)
        self.conn.execute("UPDATE night_counts SET checked_at='2026-01-01T00:00:00Z'")
        self.run_step(lambda *a: text)
        self.assertGreater(self.conn.execute("SELECT checked_at FROM night_counts").fetchone()[0], "2026-12")

    def test_a_month_with_nothing_released_is_read_again_on_the_weekly_cycle(self):
        self.run_step(lambda *a: camp_payload({"1": {"2027-01-20": "NYR"}}))
        due = self.conn.execute(
            "SELECT next_due FROM fetch_plan WHERE facility_id=? AND month='2027-01'", (self.fid,)
        ).fetchone()[0]
        latest = datetime.now(timezone.utc) + timedelta(hours=interval_hours("weekly") * (1 + JITTER), minutes=1)
        self.assertLess(due, latest.strftime("%Y-%m-%dT%H:%M:%SZ"))

    def test_a_failed_month_is_retried_within_hours(self):
        def broken(*a):
            raise IOError("recgov: HTTP 502 on x")

        self.run_step(broken)
        due = self.conn.execute(
            "SELECT next_due FROM fetch_plan WHERE facility_id=? AND month='2027-01'", (self.fid,)
        ).fetchone()[0]
        self.assertLess(due, (datetime.now(timezone.utc) + timedelta(hours=7)).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def test_stopping_the_last_watch_drops_its_site_rows(self):
        wid = self.conn.execute(
            "INSERT INTO watches (facility_id, created_at) VALUES (?, ?) RETURNING id", (self.fid, AT)
        ).fetchone()[0]
        self.run_step(lambda *a: camp_payload({"1": {"2027-01-01": "Available"}}))
        watches.stop(self.conn, wid)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM availability").fetchone()[0], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM night_counts").fetchone()[0], 1)

    def test_not_found_is_not_counted_as_a_site_error(self):
        def gone(*a):
            raise IOError("recgov: HTTP 404 on x")

        counts = self.run_step(gone)
        self.assertEqual((counts["errors"], counts["not_found"]), (0, 1))


class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "c.db")
        self.conn = setup_db(self.path)
        upsert_provider(self.conn, "usedirect:Y", "Y", "usedirect", "https://y.test/")
        self.a = upsert_facility(self.conn, "usedirect:X", "1", "campground", "grid", "A camp")
        self.b = upsert_facility(self.conn, "usedirect:Y", "2", "campground", "grid", "B camp")
        ensure_plan(self.conn, TODAY, AT)
        self.conn.commit()

    def work(self, fetcher, seconds=5):
        self.conn.commit()
        collect.work(
            ["usedirect:X", "usedirect:Y"], time.time() + seconds, db_path=self.path, today=TODAY, fetcher=fetcher
        )
        self.conn.commit()
        return self.conn

    def test_running_out_of_time_leaves_the_month_due_and_closes_the_run(self):
        def out_of_time(*a, **k):
            raise net.OutOfTime("x")

        after = self.work(out_of_time)
        self.assertEqual(
            after.execute("SELECT COUNT(*) FROM fetch_plan WHERE last_fetched IS NOT NULL").fetchone()[0], 0
        )
        self.assertEqual(after.execute("SELECT COUNT(*) FROM crawl_runs WHERE finished_at IS NULL").fetchone()[0], 0)

    def test_network_errors_in_a_row_rest_the_site(self):
        def timeout(c, source, *a, **k):
            raise IOError(f"{source}: HTTP 0 on x: timed out")

        after = self.work(timeout)
        self.assertEqual(
            after.execute("SELECT COUNT(*) FROM source_state WHERE paused_until IS NOT NULL").fetchone()[0], 1
        )

    def test_parse_errors_do_not_rest_the_whole_site(self):
        def garbled(*a, **k):
            raise ValueError("layout changed")

        after = self.work(garbled, seconds=2)
        self.assertEqual(
            after.execute("SELECT COUNT(*) FROM source_state WHERE paused_until IS NOT NULL").fetchone()[0], 0
        )
        self.assertGreater(
            after.execute("SELECT COUNT(*) FROM fetch_plan WHERE last_fetched IS NOT NULL").fetchone()[0], 2
        )

    def test_an_unexpected_crash_is_recorded_on_the_facility(self):
        def crash(*a, **k):
            raise KeyError("Units")

        after = self.work(crash, seconds=2)
        self.assertEqual(
            after.execute("SELECT COUNT(*) FROM facilities WHERE failing_since IS NOT NULL").fetchone()[0], 2
        )

    def test_the_most_overdue_month_goes_first_across_systems(self):
        self.conn.execute("UPDATE fetch_plan SET next_due='2026-12-08T00:00:00Z' WHERE facility_id=?", (self.a,))
        self.conn.execute("UPDATE fetch_plan SET next_due='2026-12-01T00:00:00Z' WHERE facility_id=?", (self.b,))
        seen = []

        def first(c, source, *a, **k):
            seen.append(source)
            raise fetch.Blocked("stop")

        self.work(first)
        self.assertEqual(seen[0], "usedirect:Y")

    def test_the_system_read_longest_ago_goes_next_even_when_another_is_more_overdue(self):
        self.conn.execute("UPDATE fetch_plan SET next_due='2026-12-01T00:00:00Z' WHERE facility_id=?", (self.a,))
        self.conn.execute("UPDATE fetch_plan SET next_due='2026-12-05T00:00:00Z' WHERE facility_id=?", (self.b,))
        for facility, read in ((self.a, "2026-12-07T00:00:00Z"), (self.b, "2026-12-02T00:00:00Z")):
            self.conn.execute("UPDATE fetch_plan SET last_fetched=? WHERE facility_id=?", (read, facility))
        seen = []

        def first(c, source, *a, **k):
            seen.append(source)
            raise fetch.Blocked("stop")

        self.work(first)
        self.assertEqual(seen[0], "usedirect:Y")

    def test_turns_cut_off_halfway_still_read_every_month_exactly_once(self):
        finished = []
        for _ in range(6):
            left = iter(range(3))

            def three_requests(c, source, *a, left=left, **k):
                if next(left, None) is None:
                    raise net.OutOfTime("x")
                return json.dumps({"Facility": {"Units": {}}})

            self.work(three_requests)
            rows = self.conn.execute("SELECT facility_id, month FROM fetch_plan WHERE last_fetched IS NOT NULL")
            finished += sorted({tuple(r) for r in rows} - set(finished))
        self.assertEqual([facility for facility, _ in finished], [self.a, self.b] * 3)
        self.assertEqual(len(set(finished)), 6)


class NightCountTests(unittest.TestCase):
    def setUp(self):
        self.conn = setup_db()
        self.fid = upsert_facility(self.conn, "recgov", "1", "campground", "camp", "Test")
        ensure_plan(self.conn, TODAY, AT)

    def read(self, statuses):
        provider = self.conn.execute("SELECT * FROM providers WHERE id='recgov'").fetchone()
        facility = self.conn.execute("SELECT * FROM facilities WHERE id=?", (self.fid,)).fetchone()
        task = dict(
            self.conn.execute(
                "SELECT * FROM fetch_plan WHERE facility_id=? AND month='2027-01'", (self.fid,)
            ).fetchone()
        )
        collect.step(
            self.conn, provider, facility, task, TODAY, Counter(), Counter(), lambda *a: camp_payload(statuses)
        )

    def test_a_night_missing_from_a_newer_read_is_dropped(self):
        self.read({"1": {"2027-01-01": "Available", "2027-01-02": "Available"}})
        self.read({"1": {"2027-01-01": "Reserved"}})
        nights = self.conn.execute("SELECT night FROM night_counts ORDER BY night").fetchall()
        self.assertEqual([n[0] for n in nights], ["2027-01-01"])

    def test_lottery_nights_count_as_not_yet_released(self):
        save_night_counts(self.conn, self.fid, [{"unit": "1", "night": "2027-01-03", "status": "lottery"}], AT)
        row = self.conn.execute("SELECT not_released FROM night_counts WHERE night='2027-01-03'").fetchone()
        self.assertEqual(row[0], 1)


class ScopeTests(unittest.TestCase):
    def test_day_use_and_event_spaces_are_not_wanted(self):
        for name in (
            "Day Use Area",
            "Pine Picnic Shelter",
            "Track chair",
            "Wedding Sites",
            "Lakeview Pavilion",
            "Shelter",
            "Hocking Hills Ash Cave Shelter",
            "Storage A",
            "Float Camp Picnic Area",
        ):
            self.assertFalse(scope.wanted(name), name)

    def test_campgrounds_with_a_day_use_area_are_kept(self):
        for name in (
            "Sawmill Creek Campground and Day Use",
            "Pike Lake Cabins and Day Use Shelters",
            "Shelter Loop",
            "Lean-to Shelter",
        ):
            self.assertTrue(scope.wanted(name), name)

    def test_switch_off_spares_overnight_places_permits_and_watches(self):
        conn = setup_db()
        picnic = upsert_facility(conn, "recgov", "1", "campground", "camp", "Day Use Area")
        known = upsert_facility(conn, "recgov", "2", "campground", "camp", "Day Use Area")
        permit = upsert_facility(conn, "recgov", "3", "permit", "permit", "Mt Whitney Day Use")
        watched = upsert_facility(conn, "recgov", "4", "campground", "camp", "Picnic Area")
        conn.execute("UPDATE facilities SET overnight=1 WHERE id=?", (known,))
        conn.execute("INSERT INTO watches (facility_id, created_at) VALUES (?, ?)", (watched, AT))
        shelters = upsert_facility(conn, "recgov", "5", "campground", "camp", "Picnic Shelters 1-7, Gazebo")
        conn.execute("UPDATE facilities SET overnight=1 WHERE id=?", (shelters,))
        self.assertEqual(scope.switch_off_unwanted(conn), 2)
        off = [r[0] for r in conn.execute("SELECT id FROM facilities WHERE tier='off' ORDER BY id")]
        self.assertEqual(off, [picnic, shelters])
        self.assertNotIn(permit, off)


class DayUsePlanTests(unittest.TestCase):
    def test_a_day_use_place_is_planned_for_one_month(self):
        conn = setup_db()
        fid = upsert_facility(conn, "recgov", "1", "campground", "camp", "Boat Docks")
        conn.execute("UPDATE facilities SET overnight=0 WHERE id=?", (fid,))
        ensure_plan(conn, TODAY, AT)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM fetch_plan WHERE facility_id=?", (fid,)).fetchone()[0], 1)


class FairTurnTests(unittest.TestCase):
    def test_the_system_that_waited_longest_goes_first(self):
        path = os.path.join(tempfile.mkdtemp(), "c.db")
        conn = setup_db(path)
        upsert_provider(conn, "usedirect:A", "A", "usedirect", "https://a.test/")
        upsert_provider(conn, "usedirect:B", "B", "usedirect", "https://b.test/")
        a = upsert_facility(conn, "usedirect:A", "1", "campground", "camp", "A camp")
        b = upsert_facility(conn, "usedirect:B", "2", "campground", "camp", "B camp")
        ensure_plan(conn, TODAY, AT)
        conn.execute(
            "UPDATE fetch_plan SET next_due=?, last_fetched=? WHERE facility_id=?", (AT, "2026-12-08T11:00:00Z", a)
        )
        conn.execute(
            "UPDATE fetch_plan SET next_due=?, last_fetched=? WHERE facility_id=?", (AT, "2026-12-01T00:00:00Z", b)
        )
        conn.commit()
        seen = []

        def fetcher(c, source, url, body, **kw):
            seen.append(source)
            raise collect.Blocked("stop")

        collect.work(["usedirect:A", "usedirect:B"], time.time() + 5, db_path=path, today=TODAY, fetcher=fetcher)
        self.assertEqual(seen[0], "usedirect:B")


class LockTests(unittest.TestCase):
    def test_one_process_per_booking_site(self):
        folder = tempfile.mkdtemp()
        first = fetch.group_lock("usedirect:ReserveCalifornia", folder)
        self.assertIsNotNone(first)
        self.assertIsNone(fetch.group_lock("usedirect:Oregon", folder))
        self.assertIsNotNone(fetch.group_lock("recgov", folder))
        first.close()
        self.assertIsNotNone(fetch.group_lock("usedirect:Oregon", folder))


class LaneTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "lane.db"
        conn = connect(self.path)
        for pid in ("usedirect:A", "usedirect:B"):
            upsert_provider(conn, pid, pid, "usedirect", "https://x.test/")
            upsert_facility(conn, pid, "1", "campground", "grid", pid)
        ensure_plan(conn, TODAY, AT)
        conn.close()

    def test_providers_take_turns_on_a_shared_backend(self):
        calls = []

        def fetcher(conn, source, url, body):
            calls.append(source)
            return json.dumps({"Facility": {"Units": {}}})

        results = collect.work(
            ["usedirect:A", "usedirect:B"], time.time() + 30, db_path=self.path, today=TODAY, fetcher=fetcher
        )
        self.assertEqual(
            calls[:6], ["usedirect:A", "usedirect:A", "usedirect:B", "usedirect:B", "usedirect:A", "usedirect:A"]
        )
        self.assertEqual(len(calls), 12)
        self.assertEqual({r["status"] for r in results}, {"complete"})

    def test_a_block_stops_the_whole_lane(self):
        def fetcher(conn, source, url, body):
            raise collect.Blocked(f"{source}: HTTP 403")

        results = collect.work(
            ["usedirect:A", "usedirect:B"], time.time() + 30, db_path=self.path, today=TODAY, fetcher=fetcher
        )
        self.assertEqual(
            [(r["source"], r["status"], r.get("requests")) for r in results],
            [("usedirect:A", "blocked", 1), ("usedirect:B", "stopped", None)],
        )


class PoliteStateTests(unittest.TestCase):
    def test_archives_are_named_by_what_they_hold(self):
        fetch.archive("reserveamerica:UT", "archive-test", "<html></html>")
        fetch.archive("usedirect:X", "archive-test", ' [{"Facility": {}}]')
        names = sorted(p.name.split(".", 1)[1] for p in (fetch.DATA / "raw").glob("*/*/archive-test_*"))
        self.assertEqual(names, ["html.gz", "json.gz"])

    def test_success_never_leaves_a_write_lock_open(self):
        conn = setup_db()
        conn.commit()
        fetch.record_success(conn, "recgov")
        self.assertFalse(conn.in_transaction)
        conn.execute("INSERT INTO source_state (source, failures, paused_until) VALUES ('recgov', 2, NULL)")
        conn.commit()
        fetch.record_success(conn, "recgov")
        self.assertFalse(conn.in_transaction)
        self.assertEqual(conn.execute("SELECT failures FROM source_state").fetchone()[0], 1)

    def test_a_block_on_one_state_pauses_the_whole_shared_backend_briefly(self):
        conn = setup_db()
        fetch.record_block(conn, fetch.pause_key("usedirect:X"), "HTTP 403")
        self.assertTrue(fetch.paused_until(conn, "usedirect:Y"))
        self.assertFalse(fetch.paused_until(conn, "usedirect:Y", watch=True))
        self.assertFalse(fetch.paused_until(conn, "recgov"))
        until = conn.execute("SELECT paused_until FROM source_state").fetchone()[0]
        self.assertLessEqual(until, (datetime.now(timezone.utc) + timedelta(minutes=16)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        for _ in range(6):
            fetch.record_block(conn, "usedirect", "HTTP 403")
        until = conn.execute("SELECT paused_until FROM source_state").fetchone()[0]
        self.assertLessEqual(
            until, (datetime.now(timezone.utc) + timedelta(minutes=121)).strftime("%Y-%m-%dT%H:%M:%SZ")
        )

    def test_a_paused_backend_is_not_requested(self):
        conn = setup_db()
        fetch.record_block(conn, "recgov", "HTTP 429")
        with self.assertRaises(fetch.Blocked):
            fetch.fetch(conn, "recgov", "https://example.invalid/", delay=(0, 0))
