import json
import os
import tempfile
import time
import unittest
import unittest.mock
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from great_outdoors import collect, fetch, watches
from great_outdoors.db import apply_snapshot, connect, upsert_facility, upsert_provider
from great_outdoors.schedule import ensure_plan, interval_hours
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

    def test_two_not_found_errors_deactivate_the_facility(self):
        def gone(*a):
            raise IOError("recgov: HTTP 404 on x")

        self.run_step(gone)
        self.assertEqual(self.conn.execute("SELECT active FROM facilities").fetchone()[0], 1)
        self.run_step(gone)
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

    def test_a_month_with_nothing_released_is_read_again_within_eight_days(self):
        self.run_step(lambda *a: camp_payload({"1": {"2027-01-20": "NYR"}}))
        due = self.conn.execute(
            "SELECT next_due FROM fetch_plan WHERE facility_id=? AND month='2027-01'", (self.fid,)
        ).fetchone()[0]
        self.assertLess(due, (datetime.now(timezone.utc) + timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def test_a_failed_month_is_retried_within_hours(self):
        def broken(*a):
            raise IOError("recgov: HTTP 502 on x")

        self.run_step(broken)
        due = self.conn.execute(
            "SELECT next_due FROM fetch_plan WHERE facility_id=? AND month='2027-01'", (self.fid,)
        ).fetchone()[0]
        self.assertLess(due, (datetime.now(timezone.utc) + timedelta(hours=7)).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def test_stopping_the_last_watch_drops_its_site_rows(self):
        wid = self.conn.execute("INSERT INTO watches (facility_id, created_at) VALUES (?, ?)", (self.fid, AT)).lastrowid
        self.run_step(lambda *a: camp_payload({"1": {"2027-01-01": "Available"}}))
        watches.stop(self.conn, wid)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM availability").fetchone()[0], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM night_counts").fetchone()[0], 1)

    def test_not_found_is_not_counted_as_a_site_error(self):
        def gone(*a):
            raise IOError("recgov: HTTP 404 on x")

        counts = self.run_step(gone)
        self.assertEqual((counts["errors"], counts["not_found"]), (0, 1))


class FairTurnTests(unittest.TestCase):
    def test_the_system_that_waited_longest_goes_first(self):
        conn = setup_db()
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
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "c.db")
        conn.execute(f"VACUUM INTO '{path}'")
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
