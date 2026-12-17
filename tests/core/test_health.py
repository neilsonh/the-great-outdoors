import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from great_outdoors.core import health
from great_outdoors.core.health import DOWN, IDLE, OK, WARN, Check

NOW = datetime(2026, 12, 15, 22, 0, tzinfo=timezone.utc)


class HealthTests(unittest.TestCase):
    def test_a_short_rest_needs_a_look_and_a_real_block_is_failing(self):
        later = (NOW + timedelta(minutes=12)).isoformat()
        self.assertEqual(
            health.paused((later, "3 network errors in a row: HTTP 0", 1), NOW)[:2],
            (WARN, "resting after errors, back in 12 min"),
        )
        self.assertEqual(health.paused((later, "HTTP 403 on https://x.test/a", 1), NOW)[0], DOWN)
        self.assertEqual(health.paused((later, "timeout", 3), NOW)[0], DOWN)
        own = "HTTP 0 on https://x.test/a: BrowserType.launch_persistent_context: Opening in existing browser session"
        self.assertIn("our own Chrome", health.paused((later, own, 5), NOW)[1])
        self.assertNotIn("blocked", health.paused((later, "timeout", 5), NOW)[1])
        self.assertIsNone(health.paused(((NOW - timedelta(minutes=1)).isoformat(), "x", 5), NOW))
        self.assertIsNone(health.paused(None, NOW))

    def test_details_keep_the_site_and_drop_urls_call_logs_and_page_bodies(self):
        text = "OSError: HTTP 503 on https://ny.example.com/cal.do?x=1 <!DOCTYPE html><html> Call log: navigating"
        self.assertEqual(health.tidy(text), "OSError: HTTP 503 on ny.example.com")
        self.assertTrue(health.tidy("x" * 500).endswith("…"))

    def test_the_page_puts_failures_first_and_says_each_state_in_words(self):
        checks = [
            Check("Camping bookings", "Utah", OK, "fine", NOW, next_at=NOW + timedelta(minutes=30)),
            Check("Camping bookings", "Fairfax", DOWN, "no good answer for 3 days", NOW - timedelta(days=3)),
            Check("One-off loads", "osm", IDLE, "loaded Dec 15"),
            Check("Map layers", "Snow", OK, "readings", NOW, running=True),
        ]
        page = health.render(checks, NOW)
        self.assertLess(page.index("Fairfax"), page.index("Utah"))
        self.assertLess(page.index("Camping bookings"), page.index("Map layers"))
        for words in ("Failing", "Working", "Not scheduled", "Running now", "3 days ago", "data-next="):
            self.assertIn(words, page)
        self.assertIn("1 failing", page)

    def test_an_empty_page_says_how_it_fills_in(self):
        self.assertIn("No sources to report yet", health.render([], NOW))

    def test_writing_replaces_the_page_whole_and_leaves_the_checks_as_json(self):
        folder = Path(tempfile.mkdtemp())
        path = health.write(
            [Check("System", "Database", DOWN, "cannot connect", None, "refused")], NOW, folder / "status.html"
        )
        self.assertIn("cannot connect", path.read_text())
        self.assertEqual(json.loads((folder / "status.json").read_text())[0]["state"], DOWN)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["status.html", "status.json"])

    def test_a_job_that_stopped_reporting_turns_red(self):
        self.assertEqual(health.by_age("Backup", "System", NOW - timedelta(hours=31), NOW, 30, "kept").state, DOWN)
        fresh = health.by_age("Backup", "System", NOW - timedelta(hours=2), NOW, 30, "kept", every_hours=24)
        self.assertEqual((fresh.state, fresh.next_at), (OK, NOW + timedelta(hours=22)))
        self.assertEqual(health.by_age("Backup", "System", None, NOW, 30, "kept").state, DOWN)
