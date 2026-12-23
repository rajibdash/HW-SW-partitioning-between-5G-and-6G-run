"""Tests for the MRSS simulator. Run: python3 -m unittest discover -s sim"""
import math
import random
import unittest
from dataclasses import replace

from mrss_sim import (CARRIER_RB, CORES_PER_RB, INFO_BITS_PER_RB, SLOT_MS, Config, Limits,
                      arbitrate, simulate)

CARRIER_GBPS = CARRIER_RB * INFO_BITS_PER_RB / (SLOT_MS * 1e6)

SHORT = Config(slots=3000, warmup=200)


class Arbitration(unittest.TestCase):
    def test_matches_readme_cases(self):
        limits = Limits(Config())
        for need, prio, expected in (((260, 0), (0, 0), [268, 4]),
                                     ((300, 300), (0, 0), [139, 134]),
                                     ((40, 400), (0, 0), [48, 225]),
                                     ((200, 300), (150, 0), [208, 65]),
                                     ((20, 10), (0, 0), [28, 14])):
            self.assertEqual(arbitrate(need, prio, limits), expected)

    def test_random_inputs_keep_all_rules(self):
        rng = random.Random(7)
        for _ in range(4000):
            cfg = Config(policy=rng.choice(("P1", "P2", "P3")), cores=rng.randint(4, 16),
                         banks=rng.randint(4, 16), cost5=rng.uniform(0.5, 2), cost6=rng.uniform(0.5, 2),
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
        rb = arbitrate((999, 999), (0, 0), Limits(Config(weight6=0.25)))
        self.assertEqual(sum(rb), CARRIER_RB)
        self.assertEqual(rb[1] - 4, int((CARRIER_RB - 12) * 0.25))

    def test_higher_6g_cost_reduces_blocks(self):
        rb = arbitrate((999, 999), (0, 0), Limits(Config(cost6=2.0)))
        self.assertLess(sum(rb), CARRIER_RB)


class Simulation(unittest.TestCase):
    def test_no_traffic_is_lost_or_created(self):
        for policy in ("P1", "P2", "P3"):
            out = simulate(replace(SHORT, policy=policy, bler=0.4, harq_gain=0.8, jitter=0.1))
            self.assertEqual((out["balance_5g"], out["balance_6g"]), (0, 0))
            self.assertGreater(out["loss_5g"], 0)

    def test_every_slot_stays_inside_limits(self):
        trace, cfg = [], replace(SHORT, load5=0.7, load6=0.7, cost6=1.6, cm6=1.3)
        simulate(cfg, trace=trace)
        for row in trace:
            self.assertLessEqual(sum(row["rb"]), CARRIER_RB)
            self.assertLessEqual(sum(row["cores"]), cfg.cores)
            self.assertLessEqual(sum(row["banks"]), cfg.banks)

    def test_same_seed_gives_same_result(self):
        self.assertEqual(simulate(SHORT), simulate(SHORT))
        self.assertNotEqual(simulate(SHORT), simulate(replace(SHORT, seed=2)))

    def test_single_packet_timing(self):
        # Reported in slot 10, sent in slot 12, result known in slot 14: 4 slots = 2 ms
        cfg = Config(slots=60, warmup=0, bler=0.0)
        out = simulate(cfg, arrivals={10: (20, 0)})
        self.assertEqual(out["mean_5g_ms"], 2.0)

    def test_harq_round_trip(self):
        # Every first transmission fails, every second succeeds: 4 more slots
        cfg = Config(slots=60, warmup=0, bler=1.0, harq_gain=0.0)
        out = simulate(cfg, arrivals={10: (20, 0)})
        self.assertEqual(out["mean_5g_ms"], 4.0)
        self.assertEqual(out["retx_5g"], 0.5)

    def test_block_is_lost_after_last_attempt(self):
        cfg = Config(slots=60, warmup=0, bler=1.0, harq_gain=1.0, max_tx=3)
        out = simulate(cfg, arrivals={10: (20, 0)})
        self.assertEqual(out["loss_5g"], 1.0)
        self.assertEqual(out["queue_5g_rb"], 0)

    def test_harq_memory_holds_failed_blocks(self):
        cfg = Config(slots=60, warmup=0, bler=1.0, harq_gain=0.0)
        out = simulate(cfg, arrivals={10: (20, 0)})
        self.assertAlmostEqual(out["peak_harq_mb"], 20 * 4608 / 1e6)

    def test_retransmission_share_matches_theory(self):
        out = simulate(replace(SHORT, slots=20000, bler=0.2, harq_gain=0.1))
        sends = 1 + 0.2 + 0.2 * 0.02 + 0.2 * 0.02 * 0.002
        self.assertAlmostEqual(out["retx_5g"], 1 - 1 / sends, delta=0.01)

    def test_goodput_matches_offered_load(self):
        out = simulate(replace(SHORT, slots=20000))
        self.assertAlmostEqual(out["goodput_5g_gbps"] / out["offered_5g_gbps"], 1, delta=0.01)

    def test_jitter_causes_late_slots_and_headroom_reduces_them(self):
        cfg = replace(SHORT, load5=0.6, load6=0.6, jitter=0.05, cores=13)
        self.assertEqual(simulate(replace(cfg, jitter=0.0))["late_5g"], 0)
        plain, safe = simulate(cfg), simulate(replace(cfg, headroom=0.15))
        self.assertGreater(plain["late_5g"], safe["late_5g"])

    def test_switching_cost_by_hand(self):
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
        for switch in (10, 50, 100, 120):
            trace, cfg = [], replace(SHORT, load5=0.6, load6=0.6, switch_us=switch)
            out = simulate(cfg, trace=trace)
            self.assertEqual((out["late_5g"], out["late_6g"]), (0, 0))
            self.assertEqual((out["balance_5g"], out["balance_6g"]), (0, 0))
            for row in trace:
                self.assertLessEqual(sum(row["cores"]), cfg.cores)

    def test_switching_does_not_starve_a_rat(self):
        # 5G holds almost all cores, then both RATs have full queues
        cfg = Config(slots=1500, warmup=500, bler=0.0, switch_us=100)
        out = simulate(cfg, arrivals={s: (500, 0 if s < 400 else 500) for s in range(1500)})
        self.assertGreater(out["goodput_6g_gbps"], 0.35 * CARRIER_GBPS)

    def test_switching_cost_only_affects_shared_pool(self):
        for policy in ("P2", "P3"):
            a = simulate(replace(SHORT, policy=policy))
            b = simulate(replace(SHORT, policy=policy, switch_us=100))
            self.assertEqual({**a, "switch_us": 0}, {**b, "switch_us": 0})
            self.assertEqual(b["moves_per_slot"], 0)

    def test_bad_settings_are_rejected(self):
        with self.assertRaises(ValueError):
            simulate(replace(SHORT, switch_us=128))
        with self.assertRaises(ValueError):
            simulate(replace(SHORT, policy="P9"))
        with self.assertRaises(ValueError):
            simulate(replace(SHORT, cores=1))


if __name__ == "__main__":
    unittest.main()
