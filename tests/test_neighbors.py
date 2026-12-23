"""Tests for interference from neighbor cells, alone and in both simulators.

Run with:  python3 -m unittest discover -s tests

Author: Rajib Dash
"""
import math
import random
import sys
import unittest
from dataclasses import replace
from pathlib import Path

# The simulators are in another folder, so Python needs to know where to find them
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))

import mrss_sim
import multi_carrier
from mrss_sim import CARRIER_RB, Config, DeviceFlow
from models.neighbors import Neighbors, other_rat
from models.uplink_power import UNLIMITED, Device, Uplink, best_quality, quality

BASE = Config(slots=2500, warmup=250, load5=0.25, load6=0.25, nb_load=0.5)
SITE = multi_carrier.Site(time_ms=300, warmup_ms=40, tdd_mid="DDDDDDDSUU", tdd_new="DDDSU",
                          piece_us=2.0, cores=40, headroom=0.0625, mid5=0.25, mid6=0.25,
                          new=0.5, mid5_ul=0.15, mid6_ul=0.15, new_ul=0.2, ul_power=23.0,
                          nb_load=0.5)
CELL = Neighbors(load=0.5, radius_m=300, beam_db=25, ports=64, same_db=3)
FLOWS = ("5g", "6g", "ul_5g", "ul_6g")


def downlink(cell, count=2000):
    """Downlink interference of many devices, always with the same random numbers."""
    rng = random.Random(1)
    return [cell.downlink(rng, 60 * rng.random()) for _ in range(count)]


def uplink(cell, count=2000):
    """Uplink interference for many bursts, always with the same random numbers."""
    rng, radio = random.Random(1), Uplink(23, cell.radius_m, 0.25)
    return [cell.uplink(rng, radio) for _ in range(count)]


class ModelTest(unittest.TestCase):
    """The interference of single devices."""

    def test_border(self):
        """Parts with the other RAT next door, calculated by hand."""
        self.assertEqual(other_rat(0.5, 0.5), (0, 0))
        for got, want in zip(other_rat(0.5, 0.8), (0.6, 0)):
            self.assertAlmostEqual(got, want)
        for got, want in zip(other_rat(0.8, 0.2), (0, 0.75)):
            self.assertAlmostEqual(got, want)
        self.assertEqual(other_rat(0, 1), (1, 0))
        self.assertEqual(other_rat(1, 0), (0, 1))

    def test_idle_neighbors(self):
        """Without traffic next door there is no interference."""
        cell = replace(CELL, load=0)
        self.assertEqual(set(downlink(cell, 50) + uplink(cell, 50)), {0})

    def test_every_device_gets_worse(self):
        """More load, wider side lobes, less suppression or the other RAT never help a device."""
        for better, worse in ((CELL, replace(CELL, load=0.8)), (CELL, replace(CELL, beam_db=15)),
                              (replace(CELL, same_db=10), CELL), (CELL, replace(CELL, other=1))):
            for draw in (downlink, uplink):
                a, b = draw(better), draw(worse)
                self.assertTrue(all(x <= y * (1 + 1e-9) for x, y in zip(a, b)))
                self.assertLess(sum(a), sum(b))

    def test_narrow_beams_help(self):
        """A larger array hits devices of other cells less often."""
        self.assertLess(sum(downlink(replace(CELL, ports=256))), 0.8 * sum(downlink(CELL)))

    def test_never_stronger_than_own_cell(self):
        """A device would move to a stronger cell. Six neighbors give at most six times."""
        worst = max(downlink(replace(CELL, load=1, beam_db=0, same_db=0)))
        self.assertLessEqual(worst, 6)
        self.assertGreater(worst, 1)

    def test_cell_edge(self):
        """Devices at the edge get more interference than devices in the center."""
        class Fixed(random.Random):
            """Random numbers, but with a fixed first value, which sets the distance."""
            first = None

            def random(self):
                """Return the fixed value once, then random ones."""
                value, self.first = self.first, None
                return super().random() if value is None else value

        def mean(place):
            """Mean interference at a distance of sqrt(place) x radius."""
            total = 0
            for seed in range(500):
                rng = Fixed(seed)
                rng.first = place
                total += CELL.downlink(rng, 30)
            return total / 500
        self.assertGreater(mean(1.0), 5 * mean(0.1))

    def test_small_cells_have_more_uplink_interference(self):
        """In a large cell noise dominates, in a small one the devices next door."""
        self.assertGreater(sum(uplink(replace(CELL, radius_m=150))),
                           2 * sum(uplink(replace(CELL, radius_m=500))))

    def test_floor(self):
        """The downlink floor adds to beams, and does not depend on the number of blocks."""
        device = Device(UNLIMITED, 0.25, floor=0.1)
        self.assertAlmostEqual(device.data(10), 10 * quality(10), delta=1 / 64)
        self.assertAlmostEqual(device.data(200) / 200, device.data(10) / 10, delta=0.01)
        self.assertAlmostEqual(device.data(100, 0, 0.1), 100 * best_quality(0.2), delta=1 / 64)
        blocks = device.blocks_for(20, 273)
        self.assertGreaterEqual(device.data(blocks), 20 - 1 / 64)
        self.assertLess(device.data(blocks - 1), 20)

    def test_uplink_noise_rise(self):
        """Uplink interference works like noise: the SINR falls by the factor 1 + I / N."""
        radio = Uplink(23, 300, 0.25)
        plain = DeviceFlow(0, radio, random.Random(1))
        disturbed = DeviceFlow(0, radio, random.Random(1), CELL, random.Random(2))
        same = random.Random(2)
        for _ in range(20):
            rise = 1 + CELL.uplink(same, radio)
            self.assertAlmostEqual(plain.device().sinr / disturbed.device().sinr, rise)

    def test_downlink_demand(self):
        """Downlink data is known at once, and weak devices need more blocks for it."""
        flow = DeviceFlow(0, None, random.Random(1), replace(CELL, load=0), random.Random(2))
        flow.add(0, 40)
        self.assertEqual(flow.demand([], False), (40, 0))
        self.assertEqual(flow.demand([15], False), (25, 0))
        flow.queue[0][2] = Device(UNLIMITED, 0.25, floor=0.1)
        self.assertEqual(flow.demand([], False)[0], math.ceil(40 / best_quality(0.1)))

    def test_bad_settings(self):
        """Impossible values are refused, also through the simulators."""
        for bad in (dict(load=1.5), dict(other=-1), dict(same_db=-1), dict(radius_m=5)):
            with self.assertRaises(ValueError):
                replace(CELL, **bad)
        for bad in (dict(nb_load=-0.1), dict(nb_load=2.0), dict(nb_share6=1.5)):
            with self.assertRaises(ValueError):
                mrss_sim.simulate(replace(BASE, **bad))
            with self.assertRaises(ValueError):
                multi_carrier.simulate(replace(SITE, **bad))


class SimulatorTest(unittest.TestCase):
    """Neighbor cells in complete runs."""

    def check(self, result, names=FLOWS):
        """No data disappears, and the reserved cores are always enough."""
        for name in names:
            self.assertEqual(result[f"balance_{name}"], 0, name)
            self.assertEqual(result[f"late_{name}"], 0, name)

    def test_perfect_suppression_changes_nothing(self):
        """If nothing of the interference is left, results are the same as without neighbors.

        This is exact only without random errors: with neighbors, a transport block belongs to
        one device, so the same random errors hit other blocks.
        """
        clean = replace(BASE, beam_db=400.0, nb_same_db=400.0, bler=0.0)
        for extra in (dict(), dict(tdd="DDDSU", ul5=0.15, ul6=0.15, ul_power=23.0)):
            cfg = replace(clean, **extra)
            off, on = (mrss_sim.simulate(replace(cfg, nb_load=n)) for n in (0.0, 1.0))
            for key, value in off.items():
                if key != "nb_load":
                    self.assertEqual(value, on[key], key)

    def test_more_load_next_door(self):
        """The same traffic needs more blocks and more cores."""
        runs = [mrss_sim.simulate(replace(BASE, nb_load=n)) for n in (0.0, 0.3, 0.6)]
        for run in runs:
            self.check(run)
            self.assertAlmostEqual(run["offered_5g_gbps"], runs[0]["offered_5g_gbps"])
        for a, b in zip(runs, runs[1:]):
            self.assertGreater(a["quality_5g"], b["quality_5g"] + 0.05)
            self.assertLess(a["avg_cores"], b["avg_cores"] - 0.5)

    def test_hardware_stays_within_the_pool(self):
        """A carrier never has more than its blocks, so even overload does not need more cores."""
        trace = []
        mrss_sim.simulate(replace(BASE, load5=0.5, load6=0.5, nb_load=1.0), trace=trace)
        self.assertLessEqual(max(sum(t["rb"]) for t in trace), CARRIER_RB)
        self.assertLessEqual(max(sum(t["cores"]) for t in trace), BASE.cores)

    def test_different_border(self):
        """With more 6G next door, 5G suffers and 6G does not."""
        base = replace(BASE, nb_same_db=10.0)
        same, more6 = (mrss_sim.simulate(replace(base, nb_share6=s)) for s in (0.5, 1.0))
        self.assertGreater(same["quality_5g"], more6["quality_5g"] + 0.1)
        self.assertAlmostEqual(same["quality_6g"], more6["quality_6g"], delta=0.005)

    def test_with_everything(self):
        """Together with TDD, power limits, beams, switching time and many errors."""
        self.check(mrss_sim.simulate(replace(
            BASE, slots=1200, warmup=100, tdd="DDDSU", ul5=0.2, ul6=0.2, ul_power=23.0, beams=4,
            cores=60, banks=40, bler=0.3, max_tx=2, switch_us=10.0)))

    def test_multi_carrier(self):
        """Mid-band and the new band have neighbors, and LTE does not."""
        site = replace(SITE, carriers="mid,new,lte")
        off, on = (multi_carrier.simulate(replace(site, nb_load=n)) for n in (0.0, 0.5))
        self.check(on, ("mid_5g", "mid_6g", "mid_ul_5g", "mid_ul_6g", "new_6g", "new_ul_6g",
                        "lte_lte"))
        for key in ("mid_5g", "mid_6g", "mid_ul_5g", "mid_ul_6g", "new_6g", "new_ul_6g"):
            self.assertLess(on[f"quality_{key}"], off[f"quality_{key}"], key)
        self.assertEqual(on["quality_lte_lte"], 1)
        # Narrower beams on the new band, and only 6G on both sides
        self.assertGreater(on["quality_new_6g"], on["quality_mid_6g"])

    def test_multi_carrier_beams(self):
        """Neighbors and beams together on both carriers."""
        self.check(multi_carrier.simulate(replace(SITE, beams=2, cores=100)),
                   ("mid_5g", "mid_6g", "mid_ul_5g", "mid_ul_6g", "new_6g", "new_ul_6g"))


if __name__ == "__main__":
    unittest.main()
