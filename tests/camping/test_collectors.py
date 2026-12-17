import contextlib
import io
import threading
import unittest

from great_outdoors.camping.collectors import COLLECTORS, for_provider
from great_outdoors.camping.collectors.state import reserveamerica, usedirect
from great_outdoors.cli import lanes, stop_if_stuck


class CollectorContractTests(unittest.TestCase):
    def test_every_collector_has_the_same_shape(self):
        for name, site in COLLECTORS.items():
            with self.subTest(name):
                self.assertIn(name, (site.API, "colorado"))
                self.assertTrue(site.NAME)
                self.assertEqual(len(site.DELAY), 2)
                self.assertGreater(site.WATCH_BUDGET, 0)
                self.assertTrue(callable(site.read_month))
                self.assertTrue(callable(site.inventory))

    def test_provider_ids_find_their_collector(self):
        self.assertIs(for_provider("usedirect:OhioStateParks"), usedirect)
        self.assertIs(for_provider("reserveamerica:UT"), reserveamerica)
        self.assertIs(for_provider("colorado"), for_provider("aspira:KS"))

    def test_kansas_shares_colorados_lane(self):
        self.assertEqual([pids for pids, _ in lanes(["colorado", "aspira:KS"])], [["colorado", "aspira:KS"]])


class LaneTests(unittest.TestCase):
    PROVIDERS = [
        "brandt:SD",
        "colorado",
        "recgov",
        "reserveamerica:NY",
        "reserveamerica:UT",
        "usedirect:A",
        "usedirect:B",
    ]

    def test_each_site_gets_one_lane_at_its_own_pace(self):
        got = {tuple(pids): delay for pids, delay in lanes(self.PROVIDERS)}
        self.assertEqual(
            got,
            {
                ("brandt:SD",): COLLECTORS["brandt"].DELAY,
                ("colorado",): COLLECTORS["colorado"].DELAY,
                ("recgov",): COLLECTORS["recgov"].DELAY,
                ("reserveamerica:NY", "reserveamerica:UT"): reserveamerica.DELAY,
                ("usedirect:A", "usedirect:B"): usedirect.DELAY,
            },
        )

    def test_recgov_brandt_reserveamerica_and_the_other_state_parks_each_run_apart(self):
        self.assertEqual(lanes(self.PROVIDERS, "recgov"), [(["recgov"], COLLECTORS["recgov"].DELAY)])
        self.assertEqual(lanes(self.PROVIDERS, "brandt"), [(["brandt:SD"], COLLECTORS["brandt"].DELAY)])
        self.assertEqual(
            lanes(self.PROVIDERS, "reserveamerica"),
            [(["reserveamerica:NY", "reserveamerica:UT"], reserveamerica.DELAY)],
        )
        state = [pids for pids, _ in lanes(self.PROVIDERS, "stateparks")]
        self.assertEqual(state, [["usedirect:A", "usedirect:B"]])
        self.assertEqual([pids for pids, _ in lanes(self.PROVIDERS, "aspira")], [["colorado"]])


class StuckRunTests(unittest.TestCase):
    def test_a_run_far_past_its_time_is_stopped_and_says_so(self):
        stopped, out = threading.Event(), io.StringIO()
        with contextlib.redirect_stdout(out):
            stop_if_stuck("tick", 0, grace=0, stop=lambda code: stopped.set())
            self.assertTrue(stopped.wait(5))
        self.assertIn("tick stopped: still running 0 minutes after its 0 seconds were up", out.getvalue())

    def test_a_run_inside_its_time_is_left_alone(self):
        timer = stop_if_stuck("tick", 200, stop=self.fail)
        self.assertTrue(timer.daemon)
        timer.cancel()


if __name__ == "__main__":
    unittest.main()
