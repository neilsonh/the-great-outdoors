import random
import unittest

from great_outdoors.net import Pacer, looks_challenged


class PaceTests(unittest.TestCase):
    def test_gaps_are_lumpy_with_breaks(self):
        p = Pacer(rng=random.Random(1), sleep=lambda s: None)
        gaps = [p.gap((4, 7)) for _ in range(1000)]
        self.assertGreaterEqual(min(gaps), 4 * 0.6)
        breaks = [g for g in gaps if g >= 60]
        self.assertTrue(15 <= len(breaks) <= 45, len(breaks))
        usual = sorted(g for g in gaps if g < 60)
        self.assertAlmostEqual(usual[len(usual) // 2], 5.7, delta=0.8)
        self.assertGreater(usual[-1], 15)

    def test_zero_delay_never_sleeps(self):
        slept = []
        p = Pacer(sleep=slept.append)
        for _ in range(200):
            p.wait((0, 0))
        self.assertEqual(slept, [])

    def test_each_thread_has_its_own_pacer(self):
        import threading

        from great_outdoors.net import pace

        seen = []
        t = threading.Thread(target=lambda: (pace.wait((0, 0)), seen.append(pace._local.pacer)))
        t.start()
        t.join()
        pace.wait((0, 0))
        self.assertIsNot(seen[0], pace._local.pacer)

    def test_challenge(self):
        self.assertTrue(looks_challenged("<html><title>Just a moment...</title>"))
        self.assertFalse(looks_challenged('{"name": "Access Denied Edition"}'))


if __name__ == "__main__":
    unittest.main()
