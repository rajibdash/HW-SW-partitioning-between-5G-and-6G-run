"""Tests for a 6G carrier that is wider than the 5G carrier.

Run: python3 -m unittest discover -s tests

Three kinds of checks: splits that can be calculated by hand, rules that must hold for any
demand, and whole runs that compare 200 MHz with 100 MHz.

Author: Rajib Dash
"""
import random
import sys
import unittest
from dataclasses import replace
from pathlib import Path

# The simulators are in another folder, so Python needs to know where to find them
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))

import mrss_sim
import multi_carrier
from models.control import Control
from mrss_sim import CARRIER_RB, Config, Limits, Slot, arbitrate, frame, own_blocks

WIDE = Slot(carrier=546, only6=273)            # 200 MHz: 273 shared blocks and 273 for 6G only
QUICK = Config(slots=1500, warmup=200, mhz6=200, cores=20, banks=20)


class SplitTest(unittest.TestCase):
    """The arbitrator alone."""

    def split(self, need, cores=40, slot=WIDE, prio=(0, 0), **settings):
        """One decision with the same number of cores and banks."""
        return arbitrate(need, prio, Limits(Config(cores=cores, banks=cores, **settings)), 0, slot)

    def test_number_of_blocks(self):
        """Each 100 MHz has 273 blocks. Below 100 and above 400 MHz is refused."""
        self.assertEqual([own_blocks(m) for m in (100, 200, 400)], [0, 273, 819])
        for bad in (99, 401):
            self.assertRaises(ValueError, own_blocks, bad)

    def test_splits_by_hand(self):
        """8 and 4 blocks are fixed. 6G uses its own 273 blocks first."""
        self.assertEqual(self.split((0, 600)), [8, 538])        # 6G gets all but the 5G signals
        self.assertEqual(self.split((600, 0)), [273, 4])        # 5G ends at 100 MHz
        self.assertEqual(self.split((265, 269)), [273, 273])    # both fit without sharing
        # 265 shared blocks are free: 133 for 5G and 132 for 6G, which adds its own 273
        self.assertEqual(self.split((900, 900)), [141, 405])
        self.assertEqual(self.split((900, 900), weight6=0.0), [273, 273])

    def test_rules_for_any_demand(self):
        """The split fits and serves no more than needed. The extra blocks cost 5G nothing.

        Only whole cores can be divided, so the last core can go to the other RAT.
        """
        core = CARRIER_RB / 9.5                                 # blocks that one core can do
        rng = random.Random(1)
        for _ in range(3000):
            need = (rng.randint(0, 400), rng.randint(0, 700))
            cores, weight = rng.randint(3, 25), rng.choice((0.0, 0.25, 0.5))
            wide = self.split(need, cores, weight6=weight)
            narrow = self.split(need, cores, Slot(), weight6=weight)
            limits = Limits(Config(cores=cores, banks=cores))
            self.assertTrue(limits.fit(wide, WIDE))
            self.assertLessEqual(wide[0], min(273, 8 + need[0]))
            self.assertLessEqual(wide[1], 4 + need[1])
            self.assertGreaterEqual(wide[0], narrow[0] - core, (need, cores, weight))

    def test_slots_and_control_regions(self):
        """5G control symbols cost nothing on the 6G part, and the 6G region is longer there."""
        cfg = Config(tdd="DDDSU")
        slots, plan = frame(cfg, control=4, only6=273, control6=2)
        self.assertEqual([(s.carrier, s.only6) for s in slots],
                         [(195 + 234, 234)] * 3 + [(39 + 78, 78), (546, 273)])
        size = [Control(slots, plan, 273, (2, 2), 0.0, 4, own).size for own in (0, 273)]
        self.assertEqual(size, [[22, 22, 0], [22, 45, 0]])


class RunTest(unittest.TestCase):
    """Whole runs."""

    def test_more_traffic_than_100_mhz(self):
        """120% load is too much for 100 MHz. With 200 MHz, both RATs deliver everything."""
        busy = replace(QUICK, load5=0.6, load6=0.6)
        for mhz6, low, high in ((100, 0.0, 0.9), (200, 0.97, 1.03)):
            result = mrss_sim.simulate(replace(busy, mhz6=mhz6))
            for rat in ("5g", "6g"):
                part = result[f"goodput_{rat}_gbps"] / result[f"offered_{rat}_gbps"]
                self.assertTrue(low <= part <= high, (mhz6, rat, part))
                self.assertEqual(result[f"balance_{rat}"], 0)

    def test_5g_stays_on_its_part(self):
        """In no slot does 5G use more than 273 blocks, and 6G does use more than that."""
        trace = []
        mrss_sim.simulate(replace(QUICK, load5=0.7, load6=1.2, weight6=0.0), trace=trace)
        self.assertEqual(max(t["rb"][0] for t in trace), CARRIER_RB)
        self.assertGreater(max(t["rb"][1] for t in trace), CARRIER_RB)
        self.assertLessEqual(max(sum(t["rb"]) for t in trace), 546)

    def test_border_with_neighbors(self):
        """Half of a 200 MHz carrier is always 6G, so a smaller 6G share next door means 50%."""
        results = [mrss_sim.simulate(replace(QUICK, nb_load=0.5, nb_share6=x, load5=0.3, load6=0.3))
                   for x in (0.2, 0.5, 0.8)]
        self.assertEqual(results[0]["quality_5g"], results[1]["quality_5g"])
        self.assertGreater(results[1]["quality_5g"], results[2]["quality_5g"])

    def test_both_simulators_agree(self):
        """multi_carrier.py with only the mid-band gives the same latency as mrss_sim.py."""
        one = mrss_sim.simulate(replace(QUICK, slots=1200, load5=0.6, load6=0.9, cores=60,
                                        banks=60))
        two = multi_carrier.simulate(multi_carrier.Site(
            carriers="mid", mhz6=200, mid5=0.6, mid6=0.9, cores=60, piece_us=2.0, time_ms=600,
            warmup_ms=100))
        for rat in ("5g", "6g"):
            self.assertAlmostEqual(one[f"p99_{rat}_ms"], two[f"p99_mid_{rat}_ms"])
            self.assertAlmostEqual(one[f"goodput_{rat}_gbps"], two[f"goodput_mid_{rat}_gbps"])

    def test_aggregation_moves_less(self):
        """With "overflow", 6G data that fits its own 100 MHz has no reason to move."""
        site = multi_carrier.Site(time_ms=300, mid5=0.7, mid6=0.4, new=0.3, ca="overflow",
                                  piece_us=2.0, cores=60)
        moved = [multi_carrier.simulate(replace(site, mhz6=m))["moved_6g"] for m in (100, 200)]
        self.assertGreater(moved[0], 0.2)
        self.assertLess(moved[1], 0.1)


if __name__ == "__main__":
    unittest.main()
