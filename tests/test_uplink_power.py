"""Tests for the uplink power model, alone and in both simulators.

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
from mrss_sim import Config, DeviceFlow
from models.uplink_power import STEP, Device, Uplink, path_loss_db, quality

BASE = Config(slots=6000, warmup=200, tdd="DDDSU", ul5=0.15, ul6=0.15)
SITE = multi_carrier.Site(time_ms=300, warmup_ms=50, tdd_mid="DDDDDDDSUU", tdd_new="DDDSU",
                          piece_us=2.0, cores=40, headroom=0.0625, mid5_ul=0.15, mid6_ul=0.15,
                          new_ul=0.3)
STRONG = 1e12                  # signal of a device that never reaches its limit


class Fixed:
    """Takes the place of Uplink and returns prepared devices instead of random ones."""

    def __init__(self, *devices):
        """devices are handed out in this order, one per burst."""
        self.devices = list(devices)

    def drop(self, rng):
        """Return the next device."""
        return self.devices.pop(0)


class RadioTest(unittest.TestCase):
    """Path loss, noise and quality."""

    def test_path_loss(self):
        """At 100 m and 1 GHz: 13.54 + 39.08 * log10(102.7) = 92.2 dB. 10 times the
        frequency adds 20 dB."""
        self.assertAlmostEqual(path_loss_db(100, 1), 92.2, delta=0.1)
        self.assertAlmostEqual(path_loss_db(100, 10) - path_loss_db(100, 1), 20)

    def test_quality(self):
        """A ratio of 1023 (30 dB) gives the full 6 bits. Half of them need a ratio of 31."""
        self.assertAlmostEqual(quality(1023), 1)
        self.assertAlmostEqual(quality(31), 0.5)
        self.assertEqual(quality(1e9), 1)

    def test_signal_budget(self):
        """23 dBm with 23.06 dB antenna gain, 120 dB loss and -113.4 dBm noise is 39.5 dB.
        Four layers take 6 dB of it."""
        sinr = 10 * math.log10(Uplink(23, 300, 0.25).sinr_one_block(120))
        self.assertAlmostEqual(sinr, 23 + 23.06 - 120 + 113.44 - 6.02, delta=0.02)

    def test_new_band_is_weaker(self):
        """At the same loss, 4 times wider blocks and 4 times more antennas cancel out."""
        mid = Uplink(23, 300, 0.25)
        new = Uplink(23, 300, 0.25, 7, 120, 256)
        self.assertAlmostEqual(mid.sinr_one_block(120), new.sinr_one_block(120))
        self.assertGreater(path_loss_db(200, 7), path_loss_db(200, 3.5) + 6)

    def test_bad_settings(self):
        """Settings that make no sense are refused, also by the simulators."""
        for change in ({"cell_m": 10}, {"ul_quality": 0.0}, {"ul_quality": 1.5}, {"tdd": ""}):
            with self.assertRaises(ValueError, msg=str(change)):
                mrss_sim.simulate(replace(BASE, ul_power=23.0, **change))
        with self.assertRaises(ValueError):
            multi_carrier.simulate(replace(SITE, ul_power=23.0, tdd_mid="", tdd_new=""))


class DeviceTest(unittest.TestCase):
    """What one device can send."""

    def test_limit(self):
        """A quality of 0.5 needs a ratio of 31 per block, so a ratio of 310 allows 10."""
        device = Device(310.001, 0.5)
        self.assertEqual(device.cap, 10)
        self.assertAlmostEqual(device.full, 5, delta=STEP)

    def test_blocks_for(self):
        """The number of blocks is the smallest one that carries the data."""
        for sinr in (5.0, 100.0, 3000.0):
            device = Device(sinr, 0.1)
            for data in (0.25, 1, 3, 10):
                blocks = device.blocks_for(data, 200)
                if blocks < 200:
                    self.assertGreaterEqual(device.data(blocks), data)
                if blocks > 1:
                    self.assertLess(device.data(blocks - 1), data)

    def test_more_blocks_carry_more_data(self):
        """More blocks always help a little, but less than in proportion."""
        device = Device(1000.0, 0.01)
        sent = [device.data(n) for n in (10, 20, 40, 80)]
        self.assertEqual(sent, sorted(sent))
        self.assertLess(sent[-1], 8 * sent[0])

    def test_very_weak_device(self):
        """A device far outside the normal range still makes progress."""
        device = Device(1e-6, 0.25)
        self.assertEqual((device.cap, device.full), (1, STEP))


class DeviceFlowTest(unittest.TestCase):
    """The uplink queue with devices."""

    def flow(self, *devices, burst=20):
        """A flow with one reported burst per device, all arrived in slot 0."""
        flow = DeviceFlow(0, Fixed(*devices), None)
        for _ in devices:
            flow.add(0, burst)
        flow.report(0)
        return flow

    def test_weak_device_leaves_room(self):
        """The weak device gets its 10 blocks, and the strong one the blocks it needs."""
        weak, strong = Device(310.001, 0.5), Device(STRONG, 0.5)
        flow = self.flow(weak, strong)
        self.assertEqual(flow.demand([], True), (30, 0))
        sent = flow.send(30, 32)
        self.assertEqual([(b.device, b.rb) for b in sent], [(weak, 10), (strong, 20)])
        self.assertAlmostEqual(flow.queued, 15, delta=STEP)
        self.assertEqual(sum(b.data for b in sent) + flow.queued, 40)

    def test_demand_counts_earlier_grants(self):
        """The weak device needs 4 slots of 10 blocks, so two granted slots do not end it."""
        flow = self.flow(Device(310.001, 0.5))
        self.assertEqual(flow.demand([10, 10], True), (10, 0))
        self.assertEqual(self.flow(Device(STRONG, 0.5)).demand([20], True), (0, 0))

    def test_unreported_data_is_unknown(self):
        """A burst counts only after the next buffer report."""
        flow = self.flow(Device(STRONG, 0.5), Device(STRONG, 0.5))
        flow.uplink.devices.append(Device(STRONG, 0.5))
        flow.add(1, 50)
        self.assertEqual(flow.demand([], True), (40, 0))
        flow.report(1)
        self.assertEqual(flow.demand([], True), (90, 0))

    def test_retransmission_keeps_the_limit(self):
        """Blocks sent again use the power first, so no new data fits next to them."""
        flow = self.flow(Device(310.001, 0.5))
        failed = flow.send(10, 32)
        flow.retx.extend(failed)
        self.assertEqual(flow.demand([], True)[1], 10)
        again = flow.send(20, 32)
        self.assertEqual(sum(b.rb for b in again), 10)
        self.assertFalse(flow.retx)

    def test_packing(self):
        """Data and blocks of a large grant are fully divided over the transport blocks."""
        sent = self.flow(Device(5000.0, 0.1), burst=60).send(100, 32)
        self.assertEqual([b.rb for b in sent][:-1], [32] * (len(sent) - 1))
        self.assertTrue(all(0 < b.data <= b.rb for b in sent))


class SimulatorTest(unittest.TestCase):
    """The power limit in complete runs of both simulators."""

    def test_unlimited_power_changes_nothing(self):
        """With huge power, the device queue gives the same results as the simple queue."""
        for module, base in ((mrss_sim, replace(BASE, bler=0.0)),
                             (multi_carrier, replace(SITE, bler=0.0))):
            normal, strong = (module.simulate(replace(base, ul_power=p)) for p in (0.0, 300.0))
            for key, value in normal.items():
                if key != "ul_power":
                    self.assertEqual(value, strong[key], key)

    def test_no_data_disappears(self):
        """All data is delivered, lost, waiting or in the air, also with overload."""
        for change in ({}, {"ul5": 0.5, "cell_m": 500.0}, {"bler": 0.4, "max_tx": 2},
                       {"policy": "P2"}):
            result = mrss_sim.simulate(replace(BASE, ul_power=23.0, **change))
            for name in ("5g", "6g", "ul_5g", "ul_6g"):
                self.assertEqual(result[f"balance_{name}"], 0, change)
                self.assertEqual(result[f"late_{name}"], 0, change)
        result = multi_carrier.simulate(replace(SITE, ul_power=23.0))
        for name in ("mid_5g", "mid_ul_5g", "mid_ul_6g", "new_ul_6g"):
            self.assertEqual(result[f"balance_{name}"], 0)
            self.assertEqual(result[f"late_{name}"], 0)

    def test_distance_and_power(self):
        """Larger cells lower the quality and raise the delay, more power does the opposite."""
        runs = [mrss_sim.simulate(replace(BASE, slots=12000, ul_power=p, cell_m=m))
                for p, m in ((23.0, 150.0), (26.0, 300.0), (23.0, 300.0), (23.0, 500.0))]
        good = [run["quality_ul_5g"] for run in runs]
        delay = [run["mean_ul_5g_ms"] for run in runs]
        self.assertEqual(good, sorted(good, reverse=True))
        self.assertEqual(delay, sorted(delay))

    def test_more_cores_for_the_same_data(self):
        """Weak blocks need more blocks, and so more DSP cores, for the same data."""
        normal, weak = (mrss_sim.simulate(replace(BASE, ul_power=p)) for p in (0.0, 23.0))
        self.assertAlmostEqual(weak["goodput_ul_5g_gbps"], normal["goodput_ul_5g_gbps"],
                               delta=0.02 * normal["goodput_ul_5g_gbps"])
        self.assertGreater(weak["avg_cores"], normal["avg_cores"] + 0.2)

    def test_same_devices_for_every_policy(self):
        """The random places depend on the seed only, so that settings can be compared."""
        uplink = Uplink(23, 300, 0.25)
        first, second = ([uplink.drop(rng).sinr for _ in range(5)]
                         for rng in (random.Random("a"), random.Random("a")))
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
