"""Tests for beams: cost, groups of devices, the arbitrator, and both simulators.

Run with:  python3 -m unittest discover -s tests

Author: Rajib Dash
"""
import random
import sys
import unittest
from collections import deque
from dataclasses import replace
from pathlib import Path
from unittest import mock

# The simulators are in another folder, so Python needs to know where to find them
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))

import mrss_sim
import multi_carrier
from models.beams import beam_width_deg, dsp_cost, interference, memory_cost, mixed, sharing_levels
from mrss_sim import BeamFlow, Block, Config, Limits, Slot, arbitrate_beams
from models.uplink_power import UNLIMITED, Device, best_quality

# Enough CM, so that only the DSP cores are the limit
BASE = Config(slots=1000, warmup=100, banks=60, load5=0.6, load6=0.6, beams=2, cores=42)
SITE = multi_carrier.Site(time_ms=200, warmup_ms=30, tdd_mid="DDDDDDDSUU", tdd_new="DDDSU",
                          piece_us=2.0, cores=120, headroom=0.0625, beams=2, mid5=0.6, mid6=0.6,
                          new=1.2, mid5_ul=0.3, mid6_ul=0.3, new_ul=0.6)
FLOWS = ("5g", "6g", "ul_5g", "ul_6g")


def flow_with(*angles, burst=20, cap=None):
    """A flow with one burst per angle. cap limits the blocks of all devices."""
    flow = BeamFlow(0, None, random.Random(1), 25, 64)
    for angle in angles:
        flow.add(0, burst)
        flow.queue[-1][2] = Device(UNLIMITED, 0.25, angle)
        if cap:
            flow.queue[-1][2].cap = cap
    flow.report(0)
    return flow


class CostTest(unittest.TestCase):
    """Cost of a shared block, calculated by hand."""

    def test_dsp_cost(self):
        """One device: 1344 * 8 * 4 + 8 * (8 * 16 + 64) = 44544 operations per block.
        Two devices: 1344 * 16 * 8 + 8 * (16 * 64 + 512) = 184320."""
        self.assertEqual(dsp_cost(1), 1)
        self.assertAlmostEqual(dsp_cost(2), 184320 / 44544)
        self.assertGreater(dsp_cost(4), 16)

    def test_memory_cost(self):
        """Two devices: (2 * 4.29 + 4 * 0.45) / 4.74 = 2.19."""
        self.assertAlmostEqual(memory_cost(2), 2.19, delta=0.005)

    def test_geometry(self):
        """8 columns give beams of about 13 degrees, 16 columns half of it."""
        self.assertAlmostEqual(beam_width_deg(64), 12.75)
        self.assertAlmostEqual(beam_width_deg(256), 6.375)

    def test_interference(self):
        """One other beam at 20 dB adds 1%, three add 3%."""
        self.assertAlmostEqual(interference(2, 20), 0.01)
        self.assertAlmostEqual(interference(4, 20), 0.03)
        self.assertEqual(interference(1, 20), 0)

    def test_levels(self):
        """Each level costs more than the one before."""
        self.assertEqual(sharing_levels(1), [(1, 1.0)])
        costs = [mixed(dsp_cost, level) for level in sharing_levels(4)]
        self.assertEqual(costs, sorted(costs))
        self.assertAlmostEqual(mixed(dsp_cost, (2, 0.5)), (1 + dsp_cost(2)) / 2)

    def test_slot_load(self):
        """Fixed signals keep their normal cost: 10 + 90 * 4.14."""
        slot = Slot(sharing=(2, 1.0))
        self.assertAlmostEqual(slot.load(100, 10), 10 + 90 * dsp_cost(2))
        self.assertEqual(Slot().load(100, 10), 100)


class GroupTest(unittest.TestCase):
    """How devices are put on the same blocks."""

    def send(self, flow, grant, sharing=(2, 1.0)):
        """Send one slot and return {angle: blocks}."""
        flow.sharing = sharing
        result = {}
        for block in flow.send(grant, 32):
            result[block.device.angle] = result.get(block.device.angle, 0) + block.rb
        return result

    def test_different_directions_share(self):
        """Two devices far apart use the same 30 blocks, at the quality for two beams."""
        flow = flow_with(-40, 40, burst=100)
        self.assertEqual(self.send(flow, 30), {-40: 30, 40: 30})
        self.assertEqual(flow.width, 30)
        self.assertAlmostEqual(flow.dsp, 30 * dsp_cost(2))
        self.assertAlmostEqual(200 - flow.queued, 60 * best_quality(interference(2, 25)), delta=0.1)

    def test_same_direction_does_not_share(self):
        """10 degrees are less than one beam width, so the second device has to wait."""
        flow = flow_with(0, 10, burst=100)
        self.assertEqual(self.send(flow, 30), {0: 30})
        self.assertEqual(flow.dsp, 30)

    def test_partner_from_further_back(self):
        """The next device in another direction joins, not simply the next one."""
        self.assertEqual(self.send(flow_with(0, 5, 50, burst=100), 30), {0: 30, 50: 30})

    def test_part_of_the_blocks(self):
        """With (2, 0.25), at most a quarter of the blocks is shared."""
        flow = flow_with(-40, 40, burst=100)
        self.send(flow, 40, (2, 0.25))
        self.assertEqual(flow.width, 40)
        self.assertAlmostEqual(flow.dsp, 10 * dsp_cost(2) + 30)

    def test_retransmission_first(self):
        """A failed block is sent again as a whole, and a new burst can share its blocks."""
        flow = flow_with(40, burst=100)
        failed = Block([(0, 12)], 15, Device(UNLIMITED, 0.25, -40))
        flow.retx = deque([failed])
        flow.sharing = (2, 1.0)
        sent = flow.send(15, 32)
        self.assertIs(sent[0], failed)
        self.assertEqual([b.rb for b in sent], [15, 15])
        self.assertFalse(flow.retx)

    def test_limited_device(self):
        """A device with little power stays within its limit in every group."""
        self.assertEqual(self.send(flow_with(-40, 40, burst=100, cap=10), 30), {-40: 10, 40: 10})

    def test_plan_changes_nothing(self):
        """Trying out a slot leaves the queue as it was."""
        flow = flow_with(-40, 40, burst=50)
        left = flow.after([(10, (1, 1.0))], False)
        groups = flow.try_out(left, 100, (2, 1.0))
        self.assertEqual((flow.queued, [b[1] for b in flow.queue]), (100, [50, 50]))
        self.assertAlmostEqual(sum(g.data() for g in groups), 90)


class ArbitratorTest(unittest.TestCase):
    """The decision how many devices share the blocks."""

    def decide(self, burst, cores, beams=2):
        """Decide one slot for two RATs with four devices each."""
        cfg = replace(BASE, cores=cores, beams=beams)
        flows = [flow_with(-50, -20, 20, 50, burst=burst) for _ in range(2)]
        return arbitrate_beams(flows, [[], []], Limits(cfg), 0, Slot(), sharing_levels(beams))

    def test_no_sharing_if_everything_fits(self):
        """160 blocks fit without sharing, which needs the least DSP work."""
        rb, slot = self.decide(20, 100)
        self.assertEqual((rb, slot.sharing), ([88, 84], (1, 1.0)))

    def test_sharing_with_enough_cores(self):
        """800 blocks do not fit, so all blocks are shared if the cores allow it."""
        self.assertEqual(self.decide(100, 100)[1].sharing, (2, 1.0))

    def test_few_cores(self):
        """With 11 cores sharing brings no more data. With 20 cores, only a part is shared."""
        self.assertEqual(self.decide(100, 11)[1].sharing, (1, 1.0))
        devices, part = self.decide(100, 20)[1].sharing
        self.assertEqual(devices, 2)
        self.assertLess(part, 1)

    def test_split_fits_the_hardware(self):
        """The chosen split never needs more cores than the pool has."""
        for cores in (12, 20, 33, 60, 150):
            rb, slot = self.decide(200, cores, beams=4)
            limits = Limits(replace(BASE, cores=cores, beams=4))
            self.assertTrue(limits.fit(rb, slot))


class SimulatorTest(unittest.TestCase):
    """Beams in complete runs of both simulators."""

    def check(self, result, names=FLOWS):
        """No data disappears, and the reserved cores are always enough."""
        for name in names:
            self.assertEqual(result[f"balance_{name}"], 0, name)
            self.assertEqual(result[f"late_{name}"], 0, name)

    def served(self, result):
        """Delivered downlink data of both RATs."""
        return result["goodput_5g_gbps"] + result["goodput_6g_gbps"]

    def test_one_direction_changes_nothing(self):
        """If all devices are in the same direction, beams give the same results as before."""
        base = replace(BASE, load5=0.4, load6=0.4, bler=0.0)
        normal = mrss_sim.simulate(replace(base, beams=1))
        with mock.patch.object(mrss_sim, "SECTOR_DEG", 1):
            same = mrss_sim.simulate(replace(base, beams=4))
        for key, value in normal.items():
            if key != "beams":
                self.assertEqual(value, same[key], key)

    def test_more_cores_more_data(self):
        """Beams need a larger pool to bring more data."""
        runs = [mrss_sim.simulate(replace(BASE, cores=c)) for c in (11, 20, 42)]
        for run in runs:
            self.check(run)
        data = [self.served(run) for run in runs]
        self.assertGreater(data[1], 1.05 * data[0])
        self.assertGreater(data[2], 1.1 * data[1])

    def test_memory_can_be_the_limit(self):
        """With the CM for one device per block, most of the gain is lost."""
        small, large = (mrss_sim.simulate(replace(BASE, banks=n)) for n in (11, 22))
        self.check(small)
        self.assertLess(self.served(small), 0.9 * self.served(large))

    def test_shared_pool_is_not_worse_than_static(self):
        """P1 can do everything that P2 can."""
        shared, static = (mrss_sim.simulate(replace(BASE, cores=20, policy=p, load5=0.8, load6=0.4))
                          for p in ("P1", "P2"))
        self.assertGreaterEqual(self.served(shared), 0.98 * self.served(static))

    def test_sharing_always_wastes_work(self):
        """At low load, sharing all blocks needs more cores for the same data."""
        base = replace(BASE, load5=0.3, load6=0.3)
        needed, always = (mrss_sim.simulate(replace(base, beam_always=w)) for w in (0, 1))
        self.assertAlmostEqual(self.served(needed), self.served(always), delta=0.02)
        self.assertGreater(always["avg_cores"], 1.4 * needed["avg_cores"])

    def test_with_tdd_power_and_errors(self):
        """All features together keep the rules."""
        self.check(mrss_sim.simulate(replace(BASE, tdd="DDDSU", ul_power=23.0, bler=0.3, max_tx=2,
                                             ul5=0.4, ul6=0.4, beams=4, switch_us=10.0)))

    def test_multi_carrier(self):
        """Both carriers share blocks, and LTE does not."""
        result = multi_carrier.simulate(replace(SITE, carriers="mid,new,lte", ul_power=23.0))
        names = ("mid_5g", "mid_6g", "mid_ul_5g", "mid_ul_6g", "new_6g", "new_ul_6g", "lte_lte")
        self.check(result, names)
        self.assertLessEqual(result["peak_cores"], result["total_cores"])
        self.assertGreater(result["devices_mid_5g"], 1.2)
        self.assertGreater(result["devices_new_6g"], 1.2)
        self.assertEqual(result["devices_lte_lte"], 1)

    def test_bad_settings(self):
        """Only 1, 2 and 4 devices per block are allowed."""
        for beams in (0, 3, 8):
            with self.assertRaises(ValueError):
                mrss_sim.simulate(replace(BASE, beams=beams))
            with self.assertRaises(ValueError):
                multi_carrier.simulate(replace(SITE, beams=beams))


if __name__ == "__main__":
    unittest.main()
