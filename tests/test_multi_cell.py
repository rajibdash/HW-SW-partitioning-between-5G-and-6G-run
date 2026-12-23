"""Tests for the simulator with seven cells. Run: python3 -m unittest discover -s tests

Author: Rajib Dash
"""
import random
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

# The simulators are in another folder, so Python needs to know where to find them
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))

import mrss_sim
from models.neighbors import SITES, LiveNeighbors, Neighbors, other_rat
from models.uplink_power import Uplink
from mrss_sim import CARRIER_RB, Config, Slot, arbitrate
from multi_cell import (CELLS, NEXT, SMALLEST, BorderLimits, Meter, Network, experiments,
                        new_border, overlap, save_csv, simulate)

SHORT = Network(slots=1200, warmup=200, load=0.4)
TDD = replace(SHORT, tdd="DDDSU", load=0.3, ul_load=0.2, slots=1500)
BEAMS = replace(SHORT, beams=2, cores=30, banks=40, slots=700)


class ModelTest(unittest.TestCase):
    """The parts of the model, without a complete run."""

    def test_every_cell_has_six_different_neighbors(self):
        """The pattern must fit together: my neighbor on one side has me on its other side."""
        self.assertEqual(sorted(NEXT), list(range(1, CELLS)))
        for k in range(SITES):
            self.assertEqual((NEXT[k] + NEXT[(k + 3) % SITES]) % CELLS, 0)
            # Two steps in the directions k and k + 2 end at the neighbor in direction k + 1
            self.assertEqual((NEXT[k] + NEXT[(k + 2) % SITES]) % CELLS, NEXT[(k + 1) % SITES])

    def test_overlap(self):
        """Common blocks, compared with a plain count of every block."""
        self.assertEqual(overlap((200, 30), (100, 100)), ((100, 27), (30, 0)))
        rng = random.Random(1)
        for _ in range(300):
            cells = []
            for _ in range(2):
                used5 = rng.randint(0, CARRIER_RB)
                cells.append((used5, rng.randint(0, CARRIER_RB - used5)))
            maps = [[0 if b < n5 else 1 if b >= CARRIER_RB - n6 else None
                     for b in range(CARRIER_RB)] for n5, n6 in cells]
            want = tuple(tuple(sum(a == r and b == x for a, b in zip(*maps))
                               for x in (r, 1 - r)) for r in (0, 1))
            self.assertEqual(overlap(*cells), want)

    def test_fixed_signals_do_not_disturb_data(self):
        """A neighbor without data must look idle, although it sends its fixed signals."""
        self.assertEqual(overlap((48, 4), (8, 4), fixed=(8, 4)), ((0, 0), (0, 0)))
        self.assertEqual(overlap((48, 4), (28, 4), fixed=(8, 4)), ((20, 0), (0, 0)))
        meter = Meter(SHORT, (8, 4))
        for _ in range(100):
            meter.slot((48, 4), [(28, 4)] * SITES, True)
        self.assertAlmostEqual(meter.live[0].seen[0][0], 0.5)
        for _ in range(500):                               # nothing new to measure
            meter.slot((8, 4), [(8, 4)] * SITES, True)
        self.assertAlmostEqual(meter.live[0].seen[0][0], 0.5)
        meter = Meter(SHORT, (8, 4))
        for _ in range(100):
            meter.slot((48, 44), [(8, 4)] * SITES, True)
        self.assertEqual([live.seen[0][0] for live in meter.live], [0, 0])

    def test_same_rule_as_fixed_neighbors(self):
        """With full cells, the overlap must agree with other_rat() of the older model."""
        own, other = (150, 123), (80, 193)
        parts = other_rat(own[1] / CARRIER_RB, other[1] / CARRIER_RB)
        for r in (0, 1):
            self.assertAlmostEqual(overlap(own, other)[r][1] / own[r], parts[r])

    def test_live_neighbors_repeat_fixed_ones(self):
        """The same load gives the same interference, whether it is a setting or measured."""
        args = dict(radius_m=300, beam_db=25, ports=64, same_db=3)
        fixed = Neighbors(load=0.6, other=0.25, **args)
        live = LiveNeighbors(load=0, seen=[(0.6, 0.25, 1.0)] * SITES, **args)
        a, b = random.Random(3), random.Random(3)
        self.assertEqual([fixed.downlink(a, 10) for _ in range(300)],
                         [live.downlink(b, 10) for _ in range(300)])

    def test_meter(self):
        """After many equal slots, the average is the overlap. It then follows a change."""
        meter = Meter(SHORT)
        self.assertIsNot(meter.live[0].seen, meter.live[1].seen)
        for _ in range(300):
            meter.slot((200, 50), [(100, 100)] * SITES, True)
        load, other, beams = meter.live[0].seen[2]
        self.assertEqual(beams, 1)
        self.assertAlmostEqual(load, 127 / 200)
        self.assertAlmostEqual(other, 27 / 127)
        for _ in range(300):
            meter.slot((200, 50), [(0, 0)] * SITES, False)
        self.assertLess(meter.live[0].seen[2][0], 1e-3)

    def test_border_limits(self):
        """No split may cross the border, and without a border nothing changes."""
        cfg, rng = Config(), random.Random(4)
        for _ in range(500):
            need = [rng.randint(0, 400) for _ in (0, 1)]
            plain, limited = mrss_sim.Limits(cfg), BorderLimits(cfg)
            self.assertEqual(arbitrate(need, (0, 0), plain), arbitrate(need, (0, 0), limited))
            border, margin = rng.randint(SMALLEST, CARRIER_RB - SMALLEST), rng.choice((0, 20))
            limited.set_border(border, margin)
            rb = arbitrate(need, (0, 0), limited)
            self.assertLessEqual(rb[0], border + margin)
            self.assertLessEqual(rb[1], CARRIER_RB - border + margin)
            if min(need) >= 300:                       # the border must not waste blocks
                self.assertEqual(sum(rb), CARRIER_RB)

    def test_border_of_each_direction(self):
        """Downlink and uplink have separate borders, and an S slot keeps their relative place."""
        cfg = Config(tdd="DDDSU")
        limits = BorderLimits(cfg)
        limits.set_border(182, 0)
        limits.set_border(91, 0, True)
        want = ((Slot(), [182, 91]), (Slot(carrier=117), [78, 39]), (Slot(uplink=True), [91, 182]))
        for slot, split in want:
            self.assertEqual(arbitrate((999, 999), (0, 0), limits, 0, slot), split)

    def test_overlap_in_a_short_slot(self):
        """The RATs meet earlier in an S slot, because its carrier is smaller."""
        self.assertEqual(overlap((60, 40), (50, 60), 117), ((50, 3), (40, 0)))

    def test_meter_counts_devices_per_block(self):
        """Neighbors with two devices on each block must be seen with two beams."""
        meter = Meter(SHORT)
        for _ in range(200):
            meter.slot((100, 100), [(100, 100)] * SITES, True, [(200, 200)] * SITES)
        self.assertAlmostEqual(meter.live[1].seen[0][2], 2)

    def test_more_beams_next_door_disturb_more(self):
        """In both directions, no device gets less interference, and on average it is doubled."""
        args = dict(load=0, radius_m=300, beam_db=25, ports=64, same_db=3)
        one, two = (LiveNeighbors(seen=[(0.6, 0.25, n)] * SITES, **args) for n in (1.0, 2.0))
        radio = Uplink(23, 300, 0.25)
        for draw in (lambda cell, rng: cell.downlink(rng, 10),
                     lambda cell, rng: cell.uplink(rng, radio)):
            a, b = random.Random(5), random.Random(5)
            first = [draw(one, a) for _ in range(6000)]
            second = [draw(two, b) for _ in range(6000)]
            self.assertTrue(all(x <= y for x, y in zip(first, second)))
            self.assertAlmostEqual(sum(second) / sum(first), 2, delta=0.25)

    def test_new_border(self):
        """The carrier follows the traffic, and each RAT keeps a minimum."""
        self.assertEqual(new_border((0, 0), (0, 0), 10, 99), 99)
        self.assertEqual(new_border((100, 200), (0, 0), 10, 0), 91)
        self.assertEqual(new_border((100, 100), (100, 0), 10, 0), 182)
        self.assertEqual(new_border((100, 0), (0, 0), 10, 0), CARRIER_RB - SMALLEST)
        self.assertEqual(new_border((0, 100), (0, 0), 10, 0), SMALLEST)

    def test_csv_with_different_columns(self):
        """Runs with and without uplink must fit into the same file."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "out.csv"
            save_csv(path, [{"load": 1}, {"load": 2, "busy_ul": 3}])
            self.assertEqual(path.read_text().split(), ["load,busy_ul", "1,", "2,3"])

    def test_bad_settings(self):
        """Settings that make no sense must be refused."""
        for change in ({"border": "none"}, {"margin": -1}, {"update_ms": 0.0}, {"load": -0.1},
                       {"spread": 0.4, "swing": 0.2}, {"share6": 1.2}, {"swing_ms": 0.0},
                       {"tdd": "DDD"}, {"tdd": "DXU"}, {"tdd": "DDDSU", "ul_load": -0.1},
                       {"tdd": "DDDSU", "ul_power": 0.0}, {"beams": 3}):
            with self.assertRaises(ValueError):
                simulate(replace(SHORT, **change))


class NetworkTest(unittest.TestCase):
    """Complete runs with all seven cells."""

    def test_repeatable_and_complete(self):
        """The same seed gives the same result, no data disappears, and no core is late."""
        net = replace(SHORT, border="common", spread=0.2, swing=0.1, margin=20)
        first = simulate(net)
        self.assertEqual(first, simulate(net))
        self.assertNotEqual(first["p99_5g_ms"], simulate(replace(net, seed=2))["p99_5g_ms"])
        self.assertEqual((first["balance_5g"], first["balance_6g"], first["late"]), (0, 0, 0))

    def test_same_traffic_for_every_border(self):
        """Only then does a comparison show the effect of the border."""
        runs = [simulate(replace(SHORT, border=b)) for b in ("free", "fixed", "common")]
        self.assertEqual(len({(r["offered_5g_gbps"], r["offered_6g_gbps"]) for r in runs}), 1)

    def test_strict_border_never_mixes_the_rats(self):
        """With a common border, blocks of 5G and 6G only meet inside the margin.

        In the two slots after a border moved, old splits are still sent. They are left out.
        """
        for border, margin in (("fixed", 0), ("common", 0), ("common", 25)):
            timeline = []
            result = simulate(replace(SHORT, border=border, margin=margin, spread=0.3), timeline)
            steady = [now for before, now in zip(timeline, timeline[2:])
                      if before["border"] == now["border"]]
            self.assertGreater(len(steady), 1000)
            for now in steady:
                for used5, used6 in now["blocks"]:
                    self.assertLessEqual(used5, now["border"] + margin)
                    self.assertLessEqual(used6, CARRIER_RB - now["border"] + margin)
            if border == "fixed":
                self.assertEqual(result["met_other"], 0)
        self.assertGreater(simulate(replace(SHORT, spread=0.3))["met_other"], 0.05)

    def test_border_follows_the_traffic(self):
        """When the 6G traffic swings, a common border moves with it. A fixed one does not."""
        net = replace(SHORT, border="common", swing=0.3, update_ms=20.0, slots=2200)
        timeline = []
        simulate(net, timeline)
        high = [t["border"] for t in timeline if t["slot"] % 2000 in range(400, 700)]
        low = [t["border"] for t in timeline if t["slot"] % 2000 in range(1400, 1700)]
        self.assertLess(sum(high) / len(high) + 80, sum(low) / len(low))

    def test_cells_disturb_each_other(self):
        """Four times the traffic needs more than four times the blocks, without fixed signals."""
        low, high = (simulate(replace(SHORT, load=x)) for x in (0.1, 0.4))
        self.assertGreater(low["quality_5g"], high["quality_5g"] + 0.1)
        fixed = 12 / CARRIER_RB
        self.assertGreater(high["busy"] - fixed, 4.5 * (low["busy"] - fixed))

    def test_agrees_with_the_single_cell_model(self):
        """A cell with fixed neighbors of the measured load must have a similar quality."""
        net = simulate(replace(SHORT, slots=3000, border="fixed"))
        single = mrss_sim.simulate(Config(slots=6000, load5=0.2, load6=0.2,
                                          nb_load=net["met_same"]))
        self.assertAlmostEqual(net["quality_5g"], single["quality_5g"], delta=0.04)

    def test_tdd_is_repeatable_and_complete(self):
        """No data disappears in any direction, no core is late, and slots never mix."""
        timeline = []
        net = replace(TDD, border="common", spread=0.2, margin=10)
        first = simulate(net, timeline)
        self.assertEqual(first, simulate(net))
        for name in ("5g", "6g", "ul_5g", "ul_6g"):
            self.assertEqual(first[f"balance_{name}"], 0)
            self.assertGreater(first[f"offered_{name}_gbps"], 0)
        self.assertEqual(first["late"], 0)
        self.assertEqual([t["uplink"] for t in timeline[:5]], [False] * 4 + [True])
        for now in timeline:
            self.assertTrue(all(sum(used) <= now["carrier"] for used in now["blocks"]))

    def test_border_in_both_directions(self):
        """With a fixed border, 5G and 6G of different cells never meet, also not in S and U."""
        result = simulate(replace(TDD, border="fixed", spread=0.3))
        self.assertEqual((result["met_other"], result["met_other_ul"]), (0, 0))
        free = simulate(replace(TDD, spread=0.3))
        self.assertGreater(free["met_other"], 0.05)
        self.assertGreater(free["met_other_ul"], 0.02)

    def test_uplink_disturbs_uplink_only(self):
        """More uplink next door costs uplink data per block, but hardly any in downlink."""
        low, high = (simulate(replace(TDD, ul_load=x, cell_m=150.0)) for x in (0.05, 0.3))
        self.assertGreater(low["quality_ul_5g"], high["quality_ul_5g"] + 0.05)
        self.assertAlmostEqual(low["quality_5g"], high["quality_5g"], delta=0.03)

    def test_tdd_agrees_with_the_single_cell_model(self):
        """Fixed neighbors with the measured load must give a similar uplink quality."""
        net = simulate(replace(TDD, border="fixed", slots=4000))
        single = mrss_sim.simulate(Config(slots=8000, tdd="DDDSU", load5=0.15, load6=0.15,
                                          ul5=0.1, ul6=0.1, ul_power=23.0,
                                          nb_load=net["met_same_ul"]))
        self.assertAlmostEqual(net["quality_ul_5g"], single["quality_ul_5g"], delta=0.05)

    def test_beams(self):
        """Blocks on the carrier are counted once, streams once per device. No data is lost."""
        timeline = []
        result = simulate(replace(BEAMS, load=0.5), timeline)
        self.assertGreater(result["devices"], 1.1)
        self.assertEqual((result["balance_5g"], result["balance_6g"], result["late"]), (0, 0, 0))
        for now in timeline:
            for used, streams in zip(now["blocks"], now["streams"]):
                self.assertLessEqual(sum(used), CARRIER_RB)
                self.assertTrue(all(u <= n <= 2 * u for u, n in zip(used, streams)))

    def test_beams_with_tdd(self):
        """Both options together: complete in all four flows."""
        result = simulate(replace(BEAMS, tdd="DDDSU", border="common", spread=0.1))
        for name in ("5g", "6g", "ul_5g", "ul_6g"):
            self.assertEqual(result[f"balance_{name}"], 0)
        self.assertEqual(result["late"], 0)

    def test_idle_network(self):
        """Without traffic, only the fixed signals are sent."""
        result = simulate(replace(SHORT, load=0.0, border="common", slots=300, warmup=50))
        self.assertAlmostEqual(result["busy"], 12 / CARRIER_RB)
        self.assertEqual(result["overloaded"], 0)

    def test_experiments_have_valid_settings(self):
        """Every experiment of the README must be able to start."""
        for _, keys, configs in experiments(Network()).values():
            for net in configs:
                net.check()
            self.assertEqual(len({tuple(getattr(c, k) for k in keys) for c in configs}),
                             len(configs))


if __name__ == "__main__":
    unittest.main()
