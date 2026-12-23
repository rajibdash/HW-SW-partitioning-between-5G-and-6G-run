"""Tests for the MRSS simulator. Run: python3 -m unittest discover -s tests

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

from mrss_sim import (CARRIER_RB, CORES_PER_RB, INFO_BITS_PER_RB, SLOT_MS, Config, Limits,
                      Slot, arbitrate, frame, simulate)

CARRIER_GBPS = CARRIER_RB * INFO_BITS_PER_RB / (SLOT_MS * 1e6)

SHORT = Config(slots=3000, warmup=200)


class Arbitration(unittest.TestCase):
    """Tests of single decisions: is each split fair, complete and possible?"""

    def test_matches_readme_cases(self):
        """The simulator and the short script in the README must agree on the case table."""
        limits = Limits(Config())
        for need, prio, expected in (((260, 0), (0, 0), [268, 4]),
                                     ((300, 300), (0, 0), [139, 134]),
                                     ((40, 400), (0, 0), [48, 225]),
                                     ((200, 300), (150, 0), [208, 65]),
                                     ((20, 10), (0, 0), [28, 14])):
            self.assertEqual(arbitrate(need, prio, limits), expected)

    def test_random_inputs_keep_all_rules(self):
        """No setting may break a limit or leave a usable block free.

        Random settings and demands find combinations that nobody would think of. The seed is
        fixed, so a failure can be repeated.
        """
        rng = random.Random(7)
        for _ in range(4000):
            cfg = Config(policy=rng.choice(("P1", "P2", "P3")), cores=rng.randint(4, 16),
                         banks=rng.randint(4, 16),
                         cost5=rng.uniform(0.5, 2), cost6=rng.uniform(0.5, 2),
                         cm5=rng.uniform(0.5, 2), cm6=rng.uniform(0.5, 2), weight6=rng.random())
            limits = Limits(cfg)
            need = [rng.randint(0, 400) for _ in range(2)]
            prio = [rng.randint(0, n) for n in need]
            rb = arbitrate(need, prio, limits, rng.randint(0, 1))
            full = [cfg.fixed5 + need[0], cfg.fixed6 + need[1]]
            self.assertTrue(limits.fit(rb))
            for r in (0, 1):
                self.assertGreaterEqual(rb[r], (cfg.fixed5, cfg.fixed6)[r])
                self.assertLessEqual(rb[r], full[r])
                if rb[r] < full[r]:        # no block is left free that could be used
                    more = list(rb)
                    more[r] += 1
                    self.assertFalse(limits.fit(more))

    def test_guaranteed_share_under_full_load(self):
        """If both RATs want everything, weight6 alone decides the split."""
        rb = arbitrate((999, 999), (0, 0), Limits(Config(weight6=0.25)))
        self.assertEqual(sum(rb), CARRIER_RB)
        self.assertEqual(rb[1] - 4, int((CARRIER_RB - 12) * 0.25))

    def test_higher_6g_cost_reduces_blocks(self):
        """With costly 6G blocks the DSP pool limits the carrier, not the spectrum."""
        rb = arbitrate((999, 999), (0, 0), Limits(Config(cost6=2.0)))
        self.assertLess(sum(rb), CARRIER_RB)


class Simulation(unittest.TestCase):
    """Tests of complete runs: timing, HARQ, switching cost, TDD and uplink.

    Most tests use fixed arrivals and compare with a result worked out by hand.
    """

    def test_no_traffic_is_lost_or_created(self):
        """Every block must be delivered, lost, waiting or in the air, even with many errors."""
        for policy in ("P1", "P2", "P3"):
            out = simulate(replace(SHORT, policy=policy, bler=0.4, harq_gain=0.8, jitter=0.1))
            self.assertEqual((out["balance_5g"], out["balance_6g"]), (0, 0))
            self.assertGreater(out["loss_5g"], 0)

    def test_every_slot_stays_inside_limits(self):
        """Under high load, each single slot must fit the carrier, the cores and the banks."""
        trace, cfg = [], replace(SHORT, load5=0.7, load6=0.7, cost6=1.6, cm6=1.3)
        simulate(cfg, trace=trace)
        for row in trace:
            self.assertLessEqual(sum(row["rb"]), CARRIER_RB)
            self.assertLessEqual(sum(row["cores"]), cfg.cores)
            self.assertLessEqual(sum(row["banks"]), cfg.banks)

    def test_same_seed_gives_same_result(self):
        """Results must be repeatable, and another seed must really change the traffic."""
        self.assertEqual(simulate(SHORT), simulate(SHORT))
        self.assertNotEqual(simulate(SHORT), simulate(replace(SHORT, seed=2)))

    def test_single_packet_timing(self):
        """The shortest latency: two slots for the grant and two for decoding."""
        # Reported in slot 10, sent in slot 12, result known in slot 14: 4 slots = 2 ms
        cfg = Config(slots=60, warmup=0, bler=0.0)
        out = simulate(cfg, arrivals={10: (20, 0)})
        self.assertEqual(out["mean_5g_ms"], 2.0)

    def test_harq_round_trip(self):
        """One retransmission must add exactly one more round of four slots."""
        # Every first transmission fails, every second succeeds: 4 more slots
        cfg = Config(slots=60, warmup=0, bler=1.0, harq_gain=0.0)
        out = simulate(cfg, arrivals={10: (20, 0)})
        self.assertEqual(out["mean_5g_ms"], 4.0)
        self.assertEqual(out["retx_5g"], 0.5)

    def test_block_is_lost_after_last_attempt(self):
        """A block that never succeeds must be given up after max_tx and leave the queue."""
        cfg = Config(slots=60, warmup=0, bler=1.0, harq_gain=1.0, max_tx=3)
        out = simulate(cfg, arrivals={10: (20, 0)})
        self.assertEqual(out["loss_5g"], 1.0)
        self.assertEqual(out["queue_5g_rb"], 0)

    def test_harq_memory_holds_failed_blocks(self):
        """HARQ memory must be the size of the soft values of the one failed block."""
        cfg = Config(slots=60, warmup=0, bler=1.0, harq_gain=0.0)
        out = simulate(cfg, arrivals={10: (20, 0)})
        self.assertAlmostEqual(out["peak_harq_mb"], 20 * 4608 / 1e6)

    def test_retransmission_share_matches_theory(self):
        """A long run must match the share calculated from the error rates."""
        out = simulate(replace(SHORT, slots=20000, bler=0.2, harq_gain=0.1))
        sends = 1 + 0.2 + 0.2 * 0.02 + 0.2 * 0.02 * 0.002
        self.assertAlmostEqual(out["retx_5g"], 1 - 1 / sends, delta=0.01)

    def test_goodput_matches_offered_load(self):
        """Without overload, everything that arrives must also be delivered."""
        out = simulate(replace(SHORT, slots=20000))
        self.assertAlmostEqual(out["goodput_5g_gbps"] / out["offered_5g_gbps"], 1, delta=0.01)

    def test_jitter_causes_late_slots_and_headroom_reduces_them(self):
        """Headroom must do its job: fewer late slots when the DSP load varies."""
        cfg = replace(SHORT, load5=0.6, load6=0.6, jitter=0.05, cores=13)
        self.assertEqual(simulate(replace(cfg, jitter=0.0))["late_5g"], 0)
        plain, safe = simulate(cfg), simulate(replace(cfg, headroom=0.15))
        self.assertGreater(plain["late_5g"], safe["late_5g"])

    def test_switching_cost_by_hand(self):
        """Check the formula for moved cores with numbers that are easy to follow."""
        # Half of the window is lost (64 of 128 us), and each RAT starts with 6 + 5 cores
        limits = Limits(Config(switch_us=64))
        rb = math.ceil(7 / CORES_PER_RB) - 1          # a little less than 7 cores of work
        # 6 owned cores give 6. The missing 1 needs two moved cores at half capacity.
        self.assertEqual(limits.commit([rb, 4]), ([8, 1], [7.0, 1.0], 2))
        self.assertEqual(limits.owned, [8, 3])
        # The same split again needs no move, so 7 cores are enough
        self.assertEqual(limits.commit([rb, 4]), ([7, 1], [7.0, 1.0], 0))
        self.assertEqual(limits.owned, [8, 3])

    def test_switching_keeps_limits_and_causes_no_late_work(self):
        """The arbitrator plans for the lost time, so moves must never cause late work."""
        for switch in (10, 50, 100, 120):
            trace, cfg = [], replace(SHORT, load5=0.6, load6=0.6, switch_us=switch)
            out = simulate(cfg, trace=trace)
            self.assertEqual((out["late_5g"], out["late_6g"]), (0, 0))
            self.assertEqual((out["balance_5g"], out["balance_6g"]), (0, 0))
            for row in trace:
                self.assertLessEqual(sum(row["cores"]), cfg.cores)

    def test_switching_does_not_starve_a_rat(self):
        """A RAT without cores must still get its share back when its traffic returns."""
        # 5G holds almost all cores, then both RATs have full queues
        cfg = Config(slots=1500, warmup=500, bler=0.0, switch_us=100)
        out = simulate(cfg, arrivals={s: (500, 0 if s < 400 else 500) for s in range(1500)})
        self.assertGreater(out["goodput_6g_gbps"], 0.35 * CARRIER_GBPS)

    def test_switching_cost_only_affects_shared_pool(self):
        """P2 and P3 never move cores, so the switching time must not change their results."""
        for policy in ("P2", "P3"):
            a = simulate(replace(SHORT, policy=policy))
            b = simulate(replace(SHORT, policy=policy, switch_us=100))
            self.assertEqual({**a, "switch_us": 0}, {**b, "switch_us": 0})
            self.assertEqual(b["moves_per_slot"], 0)

    def mean_ms(self, arrivals, name, **settings):
        """Mean latency of one flow with DDDSU and fixed arrivals.

        Slot numbers that end in 0 or 5 are the first D of the pattern, those that end in 4 or 9 are
        U. That makes the timing easy to follow by hand.
        """
        cfg = Config(slots=60, warmup=0, tdd="DDDSU", **{"bler": 0.0, **settings})
        return simulate(cfg, arrivals=arrivals)[f"mean_{name}_ms"]

    def test_tdd_downlink_timing_by_hand(self):
        """Downlink data must wait if the next possible slot is uplink."""
        # Slot 10 is the first D of DDDSU: decided at once, sent in slot 12, decoded in slot 14
        self.assertEqual(self.mean_ms({10: (20, 0)}, "5g"), 2.0)
        # Slot 12 decides nothing, because slot 14 is uplink. Slot 13 decides slot 15.
        self.assertEqual(self.mean_ms({12: (20, 0)}, "5g"), 2.5)

    def test_tdd_uplink_timing_by_hand(self):
        """Uplink data must wait for the buffer report, the grant and the next U slot."""
        # Reported in slot 14 (U), decided in slot 16, sent in slot 19 (U), decoded in slot 21
        self.assertEqual(self.mean_ms({10: (0, 0, 20, 0)}, "ul_5g"), 5.5)
        self.assertEqual(self.mean_ms({14: (0, 0, 0, 20)}, "ul_6g"), 3.5)

    def test_tdd_harq_timing_by_hand(self):
        """Downlink feedback needs a U slot. Uplink is decoded in the base station."""
        # Downlink: sent in 12, feedback in slot 14 (U), sent again in 17, decoded in 19
        fail_once = dict(bler=1.0, harq_gain=0.0)
        self.assertEqual(self.mean_ms({10: (20, 0)}, "5g", **fail_once), 4.5)
        # Uplink: sent in 19, decoded in 21, which decides slot 24. Decoded again in 26
        self.assertEqual(self.mean_ms({14: (0, 0, 20, 0)}, "ul_5g", **fail_once), 6.0)

    def test_longer_device_preparation_delays_uplink(self):
        """Slower devices need earlier grants. If the report comes too late, a period is lost."""
        # The grant for slot 19 must now be sent in slot 16, so it is decided in slot 15
        self.assertEqual(self.mean_ms({14: (0, 0, 20, 0)}, "ul_5g", ul_prep=3), 3.5)
        # With 4 slots it is decided in slot 14, before the report arrives: one period later
        self.assertEqual(self.mean_ms({14: (0, 0, 20, 0)}, "ul_5g", ul_prep=4), 6.0)

    def test_tdd_keeps_all_rules(self):
        """Limits, direction and data balance must hold for many patterns and policies."""
        for tdd in ("DDDSU", "DDSUU", "DDDDDDDSUU", "DSUUU", "DDDSUDDSUU"):
            for extra in (dict(), dict(switch_us=100), dict(policy="P2"), dict(cost6=1.6)):
                trace, cfg = [], replace(SHORT, slots=1500, tdd=tdd, ul6=0.7, **extra)
                out = simulate(cfg, trace=trace)
                for name in ("5g", "6g", "ul_5g", "ul_6g"):
                    self.assertEqual((out[f"balance_{name}"], out[f"late_{name}"]), (0, 0))
                types, _ = frame(cfg)
                for row in trace:
                    slot = types[row["slot"] % len(tdd)]
                    self.assertEqual(row["uplink"], tdd[row["slot"] % len(tdd)] == "U")
                    self.assertLessEqual(sum(row["rb"]), slot.carrier)
                    self.assertLessEqual(sum(row["cores"]), cfg.cores)
                    self.assertLessEqual(sum(row["banks"]), cfg.banks)

    def test_tdd_plan_decides_every_slot_once_in_time(self):
        """Each slot needs exactly one decision, and devices must get enough time."""
        for tdd in ("DDDSU", "DDSUU", "DDDDDDDSUU", "DSUUU", "DDDSUDDSUU", "DU"):
            for prep in (1, 2, 3, 4):
                _, plan = frame(Config(tdd=tdd, ul_prep=prep))
                found = {}
                for slot in range(30 * len(tdd)):
                    for lead in plan[slot % len(tdd)]:
                        self.assertNotIn(slot + lead, found)
                        found[slot + lead] = slot
                for target in range(10 * len(tdd), 20 * len(tdd)):
                    decided = found[target]
                    if tdd[target % len(tdd)] == "U":      # grant sent in a downlink slot
                        self.assertNotEqual(tdd[(decided + 1) % len(tdd)], "U")
                        self.assertGreaterEqual(target - (decided + 1), prep)
                    else:
                        self.assertEqual(target - decided, 2)

    def test_long_device_preparation_keeps_all_rules(self):
        """Uplink may be decided before earlier downlink slots. Cores must still fit."""
        for tdd in ("DDDSU", "DU", "DDDDDDDSUU"):
            trace, cfg = [], replace(SHORT, tdd=tdd, ul_prep=4)
            out = simulate(cfg, trace=trace)
            for name in ("5g", "6g", "ul_5g", "ul_6g"):
                self.assertEqual((out[f"balance_{name}"], out[f"late_{name}"]), (0, 0))
            self.assertLessEqual(max(sum(row["cores"]) for row in trace), cfg.cores)

    def test_tdd_goodput_matches_offered_load(self):
        """All four flows deliver their traffic, and uplink loads are shares of the uplink slots."""
        out = simulate(replace(SHORT, slots=20000, tdd="DDDSU", ul5=0.3, ul6=0.3))
        for name in ("5g", "6g", "ul_5g", "ul_6g"):
            self.assertAlmostEqual(out[f"goodput_{name}_gbps"] / out[f"offered_{name}_gbps"], 1,
                                   delta=0.02)
        # One of five slots is uplink, and each RAT fills 30% of it
        self.assertAlmostEqual(out["offered_ul_5g_gbps"], 0.3 * 0.2 * CARRIER_GBPS, delta=0.02)

    def test_uplink_share_is_guaranteed_when_overloaded(self):
        """Overload in uplink must follow weight6 and must not harm the downlink."""
        out = simulate(replace(SHORT, tdd="DDDSU", ul5=3.0, ul6=3.0, weight6=0.25, bler=0.0))
        ratio = out["goodput_ul_6g_gbps"] / out["goodput_ul_5g_gbps"]
        self.assertAlmostEqual(ratio, 65 / 196, delta=0.02)
        self.assertGreater(out["goodput_5g_gbps"], 0.98 * out["offered_5g_gbps"])

    def test_downlink_cost_only_affects_downlink_slots(self):
        """The cost factor of a slot must scale the cores, and the default must not."""
        limits = Limits(Config())
        self.assertEqual(limits.cores(0, 200), 7)
        self.assertEqual(limits.cores(0, 200, Slot(core=2.0)), 14)

    def test_uplink_settings_do_nothing_without_a_pattern(self):
        """Without a TDD pattern, the older results must stay exactly the same."""
        changed = dict(ul5=0.9, ul_prep=5, dl_cost=3.0, dl_cm=2.0)
        a, b = simulate(SHORT), simulate(replace(SHORT, **changed))
        self.assertEqual({**a, **changed}, b)

    def test_bad_settings_are_rejected(self):
        """Impossible settings must stop with an error instead of giving wrong results."""
        for tdd in ("DDD", "UU", "DDXU", "ddsu"):
            with self.assertRaises(ValueError):
                simulate(replace(SHORT, tdd=tdd))
        with self.assertRaises(ValueError):
            simulate(replace(SHORT, tdd="DDDSU", ul_prep=0))
        with self.assertRaises(ValueError):
            simulate(replace(SHORT, tdd="DDDSU", ul_prep=3, switch_us=10))
        with self.assertRaises(ValueError):
            simulate(replace(SHORT, switch_us=128))
        with self.assertRaises(ValueError):
            simulate(replace(SHORT, policy="P9"))
        with self.assertRaises(ValueError):
            simulate(replace(SHORT, cores=1))


if __name__ == "__main__":
    unittest.main()
