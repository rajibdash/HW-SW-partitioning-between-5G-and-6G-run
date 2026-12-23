"""Tests for the distribution of Layer 1 work, without and with Carrier Aggregation.

Run with:  python3 -m unittest discover -s tests

Author: Rajib Dash
"""
import itertools
import sys
import unittest
from pathlib import Path

# The program is in another folder, so Python needs to know where to find it
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from l1_distribution import GUARANTEE, MID, NEW, distribution, serve

LEVELS = (0.0, 0.25, 0.5, 0.75, 1.0)


class DistributionTest(unittest.TestCase):
    """Division of a full carrier."""

    def test_readme_values(self):
        """The full carriers must match the tables of README sections 5, 7.3 and 7.4."""
        for carrier, cores, rate, fronthaul, memory in ((MID, 9.5, 1.9, 13.2, 4.7),
                                                        (NEW, 36.75, 7.3, 51.1, 4.6)):
            work = carrier.work()
            self.assertAlmostEqual(carrier.cores(), cores, delta=0.05)
            self.assertAlmostEqual(carrier.rate(), rate, delta=0.05)
            self.assertAlmostEqual(work["fronthaul"], fronthaul, delta=0.05)
            self.assertAlmostEqual(work["memory"], memory, delta=0.06)

    def test_parts_add_up(self):
        """5G and 6G together always do the work of the full mid-band carrier."""
        full = MID.work()
        for share6 in LEVELS:
            for step, (part5, part6, _) in distribution(share6).items():
                self.assertAlmostEqual(part5 + (part6 or 0), full[step])


class AggregationTest(unittest.TestCase):
    """Traffic without and with Carrier Aggregation."""

    def test_all_combinations(self):
        """No carrier is overfilled, nothing gets lost, and CA never makes 5G or 6G worse."""
        for mid5, mid6, new, reach in itertools.product(LEVELS, repeat=4):
            with self.subTest(mid5=mid5, mid6=mid6, new=new, reach=reach):
                off, on = serve(mid5, mid6, new), serve(mid5, mid6, new, True, reach)
                for s in (off, on):
                    self.assertLessEqual(s.mid5 + s.mid6, 1 + 1e-9)
                    self.assertLessEqual(s.new, 1 + 1e-9)
                    self.assertGreaterEqual(s.mid5 + 1e-9, min(mid5, GUARANTEE))
                    self.assertLessEqual(s.mid5, mid5)
                    self.assertLessEqual(s.mid6 + s.moved, mid6 + 1e-9)
                for before, after in zip(off.rates(), on.rates()):
                    self.assertGreaterEqual(after + 1e-9, before)
                self.assertLessEqual(on.moved, mid6 * reach + 1e-9)

    def test_no_effect_without_need(self):
        """If the mid-band has room for all, CA moves nothing."""
        self.assertEqual(serve(0.5, 0.4, 0.5, True), serve(0.5, 0.4, 0.5))

    def test_work_per_bit_is_equal(self):
        """Moved data needs about the same DSP work on the new band."""
        off, on = serve(0.5, 0.5, 0.2), serve(0.7, 0.5, 0.2, True)
        added5 = (on.mid5 - off.mid5) * MID.cores()
        self.assertAlmostEqual(sum(on.cores()) - sum(off.cores()), added5, delta=0.01)


if __name__ == "__main__":
    unittest.main()
