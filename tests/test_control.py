"""Tests for the control regions, alone and in both simulators.

Run with:  python3 -m unittest discover -s tests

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
from models.control import Control, used_symbols
from mrss_sim import CARRIER_RB, BeamFlow, Config, DeviceFlow, frame
from models.uplink_power import UNLIMITED, Device

BASE = Config(slots=2500, warmup=250, tdd="DDDSU", load5=0.25, load6=0.25, ul5=0.15, ul6=0.15,
              ctrl5=2, ctrl6=2)
SITE = multi_carrier.Site(time_ms=300, warmup_ms=40, tdd_mid="DDDDDDDSUU", tdd_new="DDDSU",
                          piece_us=2.0, cores=40, headroom=0.0625, mid5=0.25, mid6=0.25,
                          new=0.5, mid5_ul=0.2, mid6_ul=0.2, new_ul=0.4, ctrl5=2, ctrl6=2)
FLOWS = ("5g", "6g", "ul_5g", "ul_6g")
MULTI = ("mid_5g", "mid_6g", "mid_ul_5g", "mid_ul_6g", "new_6g", "new_ul_6g")


def nobody(uplink):
    """No devices wait in the other slots."""
    return 0, 0


class RegionTest(unittest.TestCase):
    """Space for data, and the division of the control messages."""

    def control(self, symbols=(2, 2), overlap=0.0, tdd="DDDSU", cce=4.0):
        """The control regions of a mid-band carrier."""
        return Control(*frame(Config(tdd=tdd)), CARRIER_RB, symbols, overlap, cce)

    def test_symbols(self):
        """Overlap saves the symbols that both regions share."""
        self.assertEqual(used_symbols((2, 2), 0), 4)
        self.assertEqual(used_symbols((2, 2), 0.5), 3)
        self.assertEqual(used_symbols((3, 1), 1), 3)

    def test_share_of_the_downlink(self):
        """Two symbols cost 8 of 48 downlink symbols in DDDSU. README section 2.3 says 16.48%."""
        full, less = (sum(s.carrier for s in frame(BASE, control=n)[0] if not s.uplink)
                      for n in (0, 2))
        self.assertAlmostEqual(1 - less / full, 0.1648, delta=0.005)

    def test_uplink_keeps_its_size(self):
        """Control regions are only in downlink slots."""
        self.assertEqual([s.carrier for s in frame(BASE, control=4)[0]], [195, 195, 195, 39, 273])

    def test_number_of_messages(self):
        """Two symbols of 273 blocks hold 91 elements, so 22 messages of 4 elements."""
        self.assertEqual(self.control().size, [22, 22, 0])
        self.assertEqual(self.control(overlap=1.0).size, [0, 0, 22])
        self.assertEqual(self.control(overlap=0.5).size, [11, 11, 11])
        self.assertEqual(self.control(cce=8.0).size, [11, 11, 0])

    def test_uplink_grant_is_sent_before(self):
        """In DDDSU, the grant for slot 4 is decided in slot 1 and sent in slot 2."""
        self.assertEqual([sorted(x) for x in self.control().carried],
                         [[(0, False)], [(0, False)], [(0, False), (2, True)], [(0, False)], []])

    def test_overlap_is_shared_fairly(self):
        """Both RATs get half of the common messages, and lend what they do not need."""
        self.assertEqual(self.control(overlap=1.0).assign(5, False, 2, (50, 50), nobody), [11, 11])
        self.assertEqual(self.control(overlap=1.0).assign(5, False, 2, (3, 50), nobody), [3, 19])
        self.assertEqual(self.control().assign(5, False, 2, (3, 50), nobody), [3, 22])
        self.assertEqual(self.control(overlap=0.5).assign(5, False, 2, (50, 2), nobody), [22, 2])

    def test_uplink_keeps_its_part(self):
        """Downlink is decided first, but leaves half of the region for waiting uplink."""
        control = self.control()
        self.assertEqual(control.assign(7, False, 2, (50, 50), lambda up: (50, 50)), [11, 11])
        self.assertEqual(control.assign(9, True, 3, (50, 50), nobody), [11, 11])
        self.assertEqual(control.left[7], [0, 0, 0])

    def test_uplink_gets_what_downlink_leaves(self):
        """Without waiting uplink, downlink may use everything. What it leaves is not lost."""
        control = self.control()
        self.assertEqual(control.assign(7, False, 2, (4, 50), nobody), [4, 22])
        self.assertEqual(control.assign(9, True, 3, (50, 50), nobody), [18, 0])

    def test_never_more_than_the_region(self):
        """Random needs never take more messages than a region has."""
        rng = random.Random(1)
        for overlap in (0.0, 0.5, 1.0):
            control = self.control(overlap=overlap, tdd="DDDDDDDSUU")
            slots, plan = frame(Config(tdd="DDDDDDDSUU"))
            taken = {}
            for slot in range(400):
                for ahead in plan[slot % 10]:
                    target = slot + ahead
                    up = slots[target % 10].uplink
                    need = rng.randrange(40), rng.randrange(40)
                    got = control.assign(target, up, ahead, need,
                                         lambda up: (rng.randrange(40), rng.randrange(40)))
                    self.assertTrue(all(0 <= g <= n for g, n in zip(got, need)))
                    region = slot + 1 if up else target
                    self.assertFalse(slots[region % 10].uplink)
                    taken[region] = taken.get(region, 0) + sum(got)
            self.assertLessEqual(max(taken.values()), sum(control.size))

    def test_only_one_region(self):
        """If the region of 6G is not modelled, 6G has no limit."""
        self.assertEqual(self.control((2, 0)).assign(5, False, 2, (50, 50), nobody), [22, 50])


class FlowTest(unittest.TestCase):
    """Devices that cannot be served without a message."""

    def fill(self, flow):
        """Ten bursts of 5 blocks, each from another device."""
        for _ in range(10):
            flow.add(0, 5)
        flow.report(0)
        return flow

    def test_demand_and_send(self):
        """With 4 messages, 4 devices get their blocks. The others wait in the same order."""
        flow = self.fill(DeviceFlow(0, None, random.Random(1)))
        self.assertEqual(flow.demand([], False), (50, 0))
        self.assertEqual(flow.asked, 10)
        self.assertEqual(flow.demand([], False, 4), (20, 0))
        first = [burst[2] for burst in flow.queue]
        flow.messages = 4
        self.assertEqual(sum(b.rb for b in flow.send(100, 32)), 20)
        self.assertEqual((flow.served, flow.queued), (4, 30))
        self.assertEqual([burst[2] for burst in flow.queue], first[4:])

    def test_one_message_for_large_bursts(self):
        """Several transport blocks of one device need one message, also when sent again."""
        flow = DeviceFlow(0, None, random.Random(1))
        flow.add(0, 100)
        flow.messages = 1
        sent = flow.send(100, 32)
        self.assertEqual(sum(b.rb for b in sent), 100)
        flow.retx.extend(sent)
        self.assertEqual(flow.demand([], False, 1), (100, 100))
        self.assertEqual(len(flow.send(100, 32)), len(sent))

    def test_no_message(self):
        """Without a message nothing is sent and nothing is lost."""
        for flow in (DeviceFlow(0, None, random.Random(1)),
                     BeamFlow(0, None, random.Random(1), 25, 64)):
            self.fill(flow).messages = 0
            self.assertEqual((flow.send(100, 32), flow.queued, len(flow.queue)), ([], 50, 10))

    def test_beams_need_more_messages(self):
        """Every device in a group needs its own message."""
        for messages, blocks in ((None, 50), (4, 20), (3, 15)):
            flow = self.fill(BeamFlow(0, None, random.Random(1), 400, 64))
            for i, burst in enumerate(flow.queue):         # two directions, one after the other
                burst[2] = Device(UNLIMITED, 0.25, 40 * (-1) ** i)
            flow.sharing, flow.messages = (2, 1.0), messages
            self.assertEqual(sum(b.rb for b in flow.send(100, 32)), blocks)
            self.assertEqual(flow.served, blocks // 5)


class SimulatorTest(unittest.TestCase):
    """Control regions in complete runs."""

    def check(self, result, names=FLOWS):
        """No data disappears, and the reserved cores are always enough."""
        for name in names:
            self.assertEqual(result[f"balance_{name}"], 0, name)
            self.assertEqual(result[f"late_{name}"], 0, name)

    def test_same_traffic_in_less_space(self):
        """Regions do not change the traffic. A full overlap leaves more space than none."""
        apart, both = (mrss_sim.simulate(replace(BASE, load5=0.35, load6=0.35, ctrl_overlap=o))
                       for o in (0.0, 1.0))
        off = mrss_sim.simulate(replace(BASE, load5=0.35, load6=0.35, ctrl5=0, ctrl6=0))
        for run in (apart, both):
            self.check(run)
            self.assertEqual(run["offered_5g_gbps"], off["offered_5g_gbps"])
        self.assertGreater(both["goodput_5g_gbps"], 1.1 * apart["goodput_5g_gbps"])
        self.assertGreater(off["goodput_5g_gbps"], 0.98 * both["goodput_5g_gbps"])

    def test_small_bursts_need_messages(self):
        """With many small bursts, the overlap runs out of messages before the blocks."""
        few, many = (mrss_sim.simulate(replace(BASE, ctrl_overlap=1.0, burst=b))
                     for b in (40.0, 5.0))
        self.check(few)
        self.check(many)
        self.assertGreater(many["ctrl_use"], 2 * few["ctrl_use"])
        self.assertLess(many["goodput_5g_gbps"], 0.8 * few["goodput_5g_gbps"])

    def test_limit_in_every_slot(self):
        """No slot serves more devices than its region has messages."""
        seen, send = [], DeviceFlow.send

        def watch(flow, grant, tb_rb):
            """Send as usual, and note the devices and the limit."""
            out = send(flow, grant, tb_rb)
            seen.append((flow.served, flow.messages))
            return out
        DeviceFlow.send = watch
        try:
            mrss_sim.simulate(replace(BASE, slots=600, warmup=50, burst=5.0, ctrl_overlap=1.0))
        finally:
            DeviceFlow.send = send
        self.assertTrue(all(served <= limit for served, limit in seen))
        self.assertTrue(any(served == limit > 5 for served, limit in seen))
        self.assertLessEqual(max(limit for _, limit in seen), 22)

    def test_with_everything(self):
        """Together with power limits, beams, neighbors, switching time and many errors."""
        self.check(mrss_sim.simulate(replace(
            BASE, slots=1200, warmup=100, burst=10.0, ctrl_overlap=0.5, ul_power=23.0, beams=4,
            nb_load=0.5, cores=60, banks=40, bler=0.3, max_tx=2, switch_us=10.0)))

    def test_multi_carrier(self):
        """Both carriers have regions. The new band only has one of 6G, and LTE has none."""
        site = replace(SITE, carriers="mid,new,lte")
        self.check(multi_carrier.simulate(site), (*MULTI, "lte_lte"))
        for name, regions in (("mid", (2, 2)), ("new", (0, 2)), ("lte", (0, 0))):
            self.assertEqual(multi_carrier.Frame(site, name).regions, regions)
        self.assertEqual(multi_carrier.Frame(site, "new").slots[0].carrier, 264 * 12 // 14)
        self.check(multi_carrier.simulate(replace(SITE, beams=2, cores=100, burst=10.0,
                                                  ctrl_overlap=1.0, nb_load=0.3)), MULTI)

    def test_bad_settings(self):
        """Impossible regions are refused by both simulators."""
        for bad in (dict(ctrl5=4), dict(ctrl6=-1), dict(ctrl_overlap=1.5), dict(ctrl_cce=0.5),
                    dict(ctrl5=3, ctrl6=3)):               # the last one leaves an S slot empty
            with self.assertRaises(ValueError):
                mrss_sim.simulate(replace(BASE, **bad))
            with self.assertRaises(ValueError):
                multi_carrier.simulate(replace(SITE, **bad))


if __name__ == "__main__":
    unittest.main()
