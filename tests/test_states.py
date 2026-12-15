import unittest
from collections import Counter

from great_outdoors import states
from great_outdoors.collectors.state import aspira, brandt, camis, itinio, reserveamerica, usedirect
from great_outdoors.names import STATES

SCRIPTS = {m.API for m in (aspira, brandt, camis, itinio, reserveamerica, usedirect)} | {
    "maine",
    "newjersey",
    "southcarolina",
}


class StateFileTests(unittest.TestCase):
    def test_every_state_has_one_file(self):
        codes = [s["code"] for s in states.all_states()]
        self.assertEqual(len(codes), 50)
        self.assertEqual(len(set(codes)), 50)
        self.assertLessEqual(set(codes), set(STATES.values()))

    def test_every_system_names_a_platform_and_a_site(self):
        for state in states.all_states():
            self.assertTrue(state["systems"], state["file"])
            for s in state["systems"]:
                self.assertTrue(s["site"].startswith("https://"), s)
                self.assertIn(s["platform"], SCRIPTS | states.PLATFORMS_WITHOUT_SCRIPT, s)
                self.assertIsInstance(s["quirks"], list, s)

    def test_keys_are_unique_within_a_platform(self):
        keys = Counter((s["platform"], s["key"]) for st in states.all_states() for s in st["systems"])
        self.assertEqual([k for k, n in keys.items() if n > 1], [])

    def test_collectors_read_their_systems_from_the_state_files(self):
        self.assertEqual(usedirect.SYSTEMS["FairfaxCountyParks"]["state"], "VA")
        self.assertIn("KS", aspira.SYSTEMS)
        self.assertNotIn("KS", reserveamerica.CONTRACTS)

    def test_a_system_marked_not_collected_is_left_out(self):
        self.assertNotIn("AL", itinio.SYSTEMS)
        self.assertNotIn("ID", itinio.SYSTEMS)
        for state in states.all_states():
            for s in state["systems"]:
                if s.get("collect") is False:
                    self.assertTrue(s["quirks"], f"{s['name']} needs a reason in quirks")
        self.assertEqual(camis.SYSTEMS["WA"]["state"], "WA")


class ReadmeTests(unittest.TestCase):
    def test_the_readme_state_table_matches_the_state_files(self):
        from pathlib import Path

        from great_outdoors import catalog

        root = Path(__file__).resolve().parents[1]
        self.assertIn(
            catalog.state_table(root / "parks").replace(str(root / "parks"), "parks"), (root / "README.md").read_text()
        )
