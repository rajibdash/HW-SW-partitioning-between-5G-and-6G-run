"""Tests for the multi-carrier simulator.

Run with:  python3 -m unittest discover -s tests

Three kinds of checks: results that can be calculated by hand, comparison with the
single-carrier simulator, and rules that must always hold (no lost blocks, no late work).

Author: Rajib Dash
"""
import sys
import unittest
from dataclasses import replace
from pathlib import Path

# The simulators are in another folder, so Python needs to know where to find them
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))

import mrss_sim
from multi_carrier import CARRIERS, Cell, Frame, Job, Planner, Pool, Site, groups_of, simulate

# Short run without channel errors, so that results are easy to predict
QUICK = Site(time_ms=300, warmup_ms=50, bler=0.0)
KEYS = ("mid_5g", "mid_6g", "new_6g", "lte_lte")
UL_KEYS = ("mid_ul_5g", "mid_ul_6g", "new_ul_6g")
# TDD on both carriers, with program changes between downlink and uplink
TDD = replace(QUICK, tdd_mid="DDDDDDDSUU", tdd_new="DDDSU", piece_us=2.0, dir_switch=1, bler=0.1)


class PoolTest(unittest.TestCase):
    """The DSP pool alone, with a few jobs that can be followed by hand."""

    def run_jobs(self, groups, jobs, piece=8.0, switch=0.0, until=1000):
        """Give (release, job) pairs to a new pool, let it work, and return the pool."""
        pool = Pool(groups, piece, switch)
        for release, job in jobs:
            pool.add(release, job)
        pool.run(until)
        return pool

    def test_exact_fit(self):
        """Two cores do 8 pieces of 8 us in exactly 32 us, but not 9 pieces."""
        for pieces, late in ((8, False), (9, True)):
            job = Job(32, "a", "new", pieces)
            pool = self.run_jobs([(2, {"new"})], [(0, job)])
            self.assertEqual(job.late, late)
            self.assertEqual(pool.busy_us, 64)

    def test_urgent_job_goes_first(self):
        """A short job that arrives later is served between the pieces of a long job."""
        long, short = Job(128, "a", "mid", 12), Job(72, "b", "new", 4)
        self.run_jobs([(1, {"mid", "new"})], [(0, long), (40, short)])
        self.assertFalse(long.late or short.late)

    def test_long_pieces_block_the_urgent_job(self):
        """The same work in one piece of 96 us keeps the core too long for the short job."""
        pool = Pool([(1, {"mid", "new"})], 96.0, 0.0)
        long, short = Job(128, "a", "mid", 1), Job(72, "b", "new", 1)
        pool.add(0, long)
        pool.add(40, short)
        pool.run(1000)
        self.assertFalse(long.late)
        self.assertTrue(short.late)

    def test_switch_time(self):
        """With 2 us per switch, a core does only three pieces of 8 us in 32 us."""
        for pieces, late in ((3, False), (4, True)):
            job = Job(32, "a", "new", pieces)
            pool = self.run_jobs([(1, {"new"})], [(0, job)], switch=2.0)
            self.assertEqual((job.late, pool.switches), (late, 1))
            self.assertEqual(pool.busy_us, 26)

    def test_loaded_program_is_reused(self):
        """A core that already holds the program does not switch again."""
        jobs = [(0, Job(32, "a", "new", 1)), (125, Job(157, "a", "new", 1))]
        self.assertEqual(self.run_jobs([(5, {"new"})], jobs, switch=2.0).switches, 1)

    def test_pinned_cores_first(self):
        """A short job leaves the common core free if its pinned core can do all the work."""
        short, long = Job(32, "b", "new", 4), Job(32, "a", "mid", 4)
        self.run_jobs([(1, {"new"}), (1, {"new", "mid"})], [(0, short), (0, long)])
        self.assertFalse(short.late or long.late)

    def test_pinned_cores_overflow(self):
        """Work that the pinned core cannot finish goes to the common core."""
        short = Job(32, "b", "new", 8)
        self.run_jobs([(1, {"new"}), (1, {"new", "mid"})], [(0, short)])
        self.assertFalse(short.late)


class PlannerTest(unittest.TestCase):
    """Guarantees and lending between the carriers."""

    def plan(self, **changes):
        """Create a planner for mid-band and the new band."""
        site = replace(QUICK, **changes)
        names = site.carriers.split(",")
        return Planner(site, names, groups_of(site, names))

    def full(self, plan, name):
        """Pieces of a completely used slot."""
        return plan.pieces(name, CARRIERS[name].rb, mrss_sim.Slot())

    def test_full_guarantee(self):
        """With 48 cores, both carriers can always use their whole bandwidth."""
        plan = self.plan(cores=48)
        for name in ("mid", "new"):
            self.assertEqual(list(plan.guarantee[name].values()), [self.full(plan, name)])

    def test_smaller_guarantee(self):
        """With 32 cores there is less for everyone, but always the same share."""
        plan = self.plan(cores=32)
        shares = [max(plan.guarantee[n].values()) / self.full(plan, n) for n in ("mid", "new")]
        self.assertLess(max(shares), 1)
        self.assertAlmostEqual(shares[0], shares[1], delta=0.02)

    def test_lending(self):
        """If the new band plans no work in a slot, mid-band may use more."""
        plan = self.plan(cores=32)
        before = plan.budget("mid", 0, 4)
        for slot in range(0, 40):
            plan.planned["new", 0, slot] = 0
        self.assertGreater(plan.budget("mid", 0, 4), before)

    def test_pinned_cores_do_not_help_others(self):
        """Mid-band only gets the common cores: 11 x 16 pieces if 37 cores are pinned."""
        plan = self.plan(cores=48, pinned=37)
        self.assertEqual(plan.budget("mid", 0, 4), 11 * 16)


class SimulationTest(unittest.TestCase):
    """Complete runs."""

    def check(self, result):
        """Rules for every run: no block is lost from the books, cores stay in the pool."""
        for key in KEYS + UL_KEYS:
            self.assertEqual(result[f"balance_{key}"], 0)
        self.assertLessEqual(result["peak_cores"], result["total_cores"])

    def test_same_as_single_carrier(self):
        """One mid-band carrier gives the same numbers as mrss_sim.py."""
        ours = simulate(replace(QUICK, carriers="mid", cores=20))
        other = mrss_sim.simulate(mrss_sim.Config(cores=20, banks=20, bler=0.0, slots=600,
                                                  warmup=100))
        for rat in ("5g", "6g"):
            for name, unit in (("mean", "ms"), ("p99", "ms"), ("goodput", "gbps")):
                self.assertAlmostEqual(ours[f"{name}_mid_{rat}_{unit}"],
                                       other[f"{name}_{rat}_{unit}"])

    def test_delay_in_slots(self):
        """A single block needs 4 slots: 2 for the grant and 2 for the feedback."""
        site = replace(QUICK, carriers="mid,new,lte", cores=60)
        arrivals = {("new", 1000): (0, 10), ("mid", 250): (10, 0), ("lte", 125): (10, 0)}
        result = simulate(site, arrivals)
        self.assertEqual(result["mean_new_6g_ms"], 0.5)
        self.assertEqual(result["mean_mid_5g_ms"], 2.0)
        self.assertEqual(result["mean_lte_lte_ms"], 4.0)

    def test_separate_pools_are_independent(self):
        """With separate pools, a carrier behaves as if it were alone."""
        both = simulate(replace(QUICK, split="11+37", bler=0.1))
        for name, cores, keys in (("mid", 11, KEYS[:2]), ("new", 37, KEYS[2:3])):
            alone = simulate(replace(QUICK, carriers=name, cores=cores, bler=0.1))
            for key in keys:
                self.assertEqual(both[f"mean_{key}_ms"], alone[f"mean_{key}_ms"])
                self.assertEqual(both[f"goodput_{key}_gbps"], alone[f"goodput_{key}_gbps"])
        self.check(both)

    def test_smaller_shared_pool(self):
        """40 shared cores give the same delay as 11 + 37 separate cores."""
        separate = simulate(replace(QUICK, split="11+37"))
        shared = simulate(replace(QUICK, cores=40))
        for key in KEYS[:3]:
            self.assertEqual(shared[f"mean_{key}_ms"], separate[f"mean_{key}_ms"])
            self.assertEqual(shared[f"late_{key}"], 0)
        self.check(shared)

    def test_plan_is_kept(self):
        """The plan never promises more than the cores can do, also with too much traffic."""
        for change in ({"cores": 30}, {"cores": 40, "pinned": 30}, {"cores": 36, "pinned": 10},
                       {"cores": 32, "piece_us": 4.0}):
            result = simulate(replace(QUICK, mid5=0.6, mid6=0.6, new=1.1, bler=0.1, **change))
            for key in KEYS[:3]:
                self.assertEqual(result[f"late_{key}"], 0, change)
            self.check(result)

    def test_switch_time_needs_headroom(self):
        """Switching time makes slots late, unless the plan leaves some cores free."""
        site = replace(QUICK, piece_us=4.0, switch_us=2.0, bler=0.1)
        tight = simulate(replace(site, cores=40))
        planned = simulate(replace(site, cores=43, headroom=0.125))
        self.assertGreater(tight["late_new_6g"], 0.01)
        self.assertEqual(planned["late_new_6g"], 0)
        self.check(tight)
        self.check(planned)

    def test_three_sectors_with_lte(self):
        """A site with three sectors keeps all rules and is not late."""
        result = simulate(replace(QUICK, carriers="mid,new,lte", sectors=3, cores=115, bler=0.1,
                                  time_ms=200))
        for key in KEYS:
            self.assertEqual(result[f"late_{key}"], 0)
            self.assertGreater(result[f"goodput_{key}_gbps"], 0)
        self.check(result)

    def test_bad_settings(self):
        """Settings that make no sense are refused."""
        for change in ({"carriers": "mid,mid"}, {"carriers": "wifi"}, {"carriers": ""},
                       {"split": "48"}, {"split": "11+37", "pinned": 5}, {"pinned": 48},
                       {"piece_us": 0.0}, {"headroom": 1.0}, {"sectors": 0}, {"cores": 1},
                       {"warmup_ms": 300}, {"tdd_mid": "DDX"}, {"tdd_new": "DDD"},
                       {"tdd_mid": "DU", "ul_prep": 0}):
            with self.assertRaises(ValueError, msg=str(change)):
                simulate(replace(QUICK, **change))


class FrameTest(unittest.TestCase):
    """Slot types and time windows with TDD."""

    def test_windows(self):
        """Downlink work ends when the slot starts, uplink work starts when the slot ends."""
        frame = Frame(replace(QUICK, tdd_new="DDDSU"), "new")
        self.assertEqual(frame.window(3), (375 - 32, 375))
        self.assertEqual(frame.window(4), (625, 625 + 32))
        self.assertEqual(Frame(QUICK, "new").window(3), (500, 532))

    def test_sizes(self):
        """An S slot has room for 6 of 14 symbols of downlink data."""
        frame = Frame(replace(QUICK, tdd_new="DDDSU"), "new")
        self.assertEqual([frame.kind(i).carrier for i in range(5)], [264, 264, 264, 113, 264])
        self.assertEqual(frame.length_us, 625)


class TddTest(unittest.TestCase):
    """Complete runs with TDD."""

    def late(self, result):
        """Highest share of late slots of all flows."""
        return max(result[f"late_{key}"] for key in KEYS + UL_KEYS)

    def check(self, result):
        """No block is lost from the books, and cores stay in the pool."""
        SimulationTest.check(self, result)

    def test_same_as_single_carrier(self):
        """One mid-band carrier with TDD gives the same numbers as mrss_sim.py."""
        for tdd, prep in (("DDDSU", 2), ("DDDDDDDSUU", 4), ("DU", 1)):
            ours = simulate(replace(QUICK, carriers="mid", cores=20, tdd_mid=tdd, ul_prep=prep))
            other = mrss_sim.simulate(mrss_sim.Config(
                cores=20, banks=20, bler=0.0, slots=600, warmup=100, tdd=tdd, ul_prep=prep))
            for flow in ("5g", "6g", "ul_5g", "ul_6g"):
                for name, unit in (("mean", "ms"), ("p99", "ms"), ("goodput", "gbps")):
                    self.assertAlmostEqual(ours[f"{name}_mid_{flow}_{unit}"],
                                           other[f"{name}_{flow}_{unit}"], msg=(tdd, flow))

    def test_uplink_delay(self):
        """An uplink block waits for the report and the grant, which follow the pattern.

        In DDDSU, slot 1004 is U and carries the report. The next U slot is 1009, and its
        result is known 2 slots later: 11 - 4 = 7 slots of 125 us.
        """
        site = replace(QUICK, cores=60, tdd_new="DDDSU")
        result = simulate(site, {("new", 1004): (0, 0, 0, 10)})
        self.assertEqual(result["mean_new_ul_6g_ms"], 0.875)

    def test_separate_pools_are_independent(self):
        """With separate pools, a TDD carrier behaves as if it were alone."""
        both = simulate(replace(TDD, split="11+37"))
        for name, cores, keys in (("mid", 11, ("mid_5g", "mid_ul_6g")),
                                  ("new", 37, ("new_6g", "new_ul_6g"))):
            alone = simulate(replace(TDD, carriers=name, cores=cores))
            for key in keys:
                self.assertEqual(both[f"mean_{key}_ms"], alone[f"mean_{key}_ms"])
        self.check(both)

    def test_long_pieces_block_the_new_band(self):
        """Mid-band work starts 3 us before new-band work, and long pieces then block it."""
        site = replace(TDD, cores=40, tdd_mid="DDSUU", tdd_new="DDSUU")
        self.assertGreater(self.late(simulate(replace(site, piece_us=8.0))), 0.1)
        self.assertEqual(self.late(simulate(site)), 0)

    def test_reserve_rule(self):
        """The reserve from README section 11.5 is enough, and one step less is not.

        A core can lose two switches and a running piece, minus the 3 us head start. The new
        band has more traffic than it can carry, so that full slots are common.
        """
        for switch, piece, cores, less in ((0.0, 2.0, 40, 37), (2.0, 2.0, 43, 40),
                                           (3.0, 4.0, 50, 43), (5.0, 2.0, 54, 50)):
            blocked = max(1, piece + switch - 3)
            fit, total = int((32 - blocked - switch) / piece), int(32 / piece)
            for size, pieces, enough in ((cores, fit, True), (less, fit + 1, False)):
                result = simulate(replace(TDD, tdd_mid="DDSUU", tdd_new="DDSUU",
                                          new=1.1, new_ul=1.1, cores=size,
                                          switch_us=switch, piece_us=piece,
                                          headroom=1 - pieces / total))
                self.assertEqual(self.late(result) == 0, enough, (switch, piece, size))
                self.check(result)

    def test_plan_is_kept(self):
        """The plan never promises more than the cores can do, also with too much traffic."""
        full = replace(TDD, headroom=0.0625, mid5=0.6, mid6=0.6, mid5_ul=0.7, new=1.1, new_ul=1.1)
        for change in ({"cores": 30}, {"cores": 40, "pinned": 25}, {"tdd_mid": "DU"},
                       {"tdd_mid": "", "cores": 36}, {"tdd_new": "", "cores": 36},
                       {"tdd_mid": "DDDSU", "tdd_new": "DDSUU", "ul_prep": 4, "cores": 36}):
            result = simulate(replace(full, **change))
            self.assertEqual(self.late(result), 0, change)
            self.check(result)

    def test_three_sectors_with_lte(self):
        """A site with TDD next to LTE without TDD keeps all rules."""
        result = simulate(replace(TDD, carriers="mid,new,lte", sectors=3, cores=119,
                                  headroom=0.0625, time_ms=200))
        self.assertEqual(self.late(result), 0)
        for key in KEYS + UL_KEYS:
            self.assertGreater(result[f"goodput_{key}_gbps"], 0)
        self.check(result)

    def test_cheaper_downlink(self):
        """Downlink that costs half the work uses fewer core hours."""
        normal, cheap = (simulate(replace(TDD, dl_cost=cost)) for cost in (1.0, 0.5))
        self.assertLess(cheap["core_use"], 0.75 * normal["core_use"])


class AggregationTest(unittest.TestCase):
    """Carrier Aggregation of the two 6G carriers."""

    BUSY = replace(QUICK, split="11+37", piece_us=2.0, mid5=0.7, mid6=0.5, new=0.5, bler=0.1)

    def test_one_burst(self):
        """A single 6G burst is done after 0.25 + 0.25 ms on the new band, instead of 2 ms."""
        for ca, latency, moved in (("", 2.0, 0.0), ("fast", 0.5, 1.0), ("overflow", 2.0, 0.0)):
            with self.subTest(ca=ca):
                r = simulate(replace(QUICK, ca=ca), {("mid", 200): (0, 100)})
                self.assertAlmostEqual(r["mean_mid_6g_ms"], latency)
                self.assertEqual((r["moved_6g"], r["balance_mid_6g"], r["balance_new_6g"]),
                                 (moved, 0, 0))
                self.assertAlmostEqual(r["goodput_mid_6g_gbps"], r["offered_mid_6g_gbps"])
                self.assertEqual(r["goodput_new_6g_gbps"], 0)

    def test_reach_zero_is_off(self):
        """Without devices that reach the new band, CA changes nothing."""
        off, none = simulate(self.BUSY), simulate(replace(self.BUSY, ca="fast", ca_reach=0.0))
        settings = ("ca", "ca_reach", "core_use")
        self.assertEqual({k: v for k, v in off.items() if k not in settings},
                         {k: v for k, v in none.items() if k not in settings})
        self.assertAlmostEqual(off["core_use"], none["core_use"])

    def test_helps_5g(self):
        """With too much traffic on the mid-band, CA carries more 5G and does not lose 6G."""
        off = simulate(self.BUSY)
        for rule in ("overflow", "fast"):
            on = simulate(replace(self.BUSY, ca=rule))
            self.assertGreater(on["goodput_mid_5g_gbps"], 1.2 * off["goodput_mid_5g_gbps"])
            self.assertGreaterEqual(on["goodput_mid_6g_gbps"], off["goodput_mid_6g_gbps"])
            self.assertLess(on["p99_mid_5g_ms"], off["p99_mid_5g_ms"] / 5)

    def test_overflow_moves_less(self):
        """If the mid-band has room, overflow leaves more data there than fast."""
        site = replace(self.BUSY, mid5=0.3, mid6=0.3)
        some, most = (simulate(replace(site, ca=c))["moved_6g"] for c in ("overflow", "fast"))
        self.assertLess(some, most)

    def test_feedback_time(self):
        """Feedback on the mid-band waits for its next slot, or its next uplink slot."""
        for pattern, known in (("", {0: 8, 3: 8, 4: 12}),
                               ("DDDSU", {0: 20, 15: 20, 16: 40})):
            site = replace(QUICK, tdd_mid=pattern)
            names = ["mid", "new"]
            groups = groups_of(site, names)
            plan, pool = Planner(site, names, groups), Pool(groups, 8.0, 0.0)
            mid, new = (Cell(site, n, 0, plan, pool) for n in names)
            mid.partner, new.partner = new, mid
            self.assertEqual({k: new._mid_feedback(k) for k in known}, known)

    def test_late_feedback_costs_time(self):
        """Later feedback delays retransmissions, but no data is lost."""
        site = replace(self.BUSY, tdd_mid="DDDSU", tdd_new="DDDSU", ca="fast", mid5=0.4, mid6=0.4)
        soon, late = (simulate(replace(site, ca_feedback=c)) for c in ("new", "mid"))
        self.assertGreater(late["mean_mid_6g_ms"], soon["mean_mid_6g_ms"])
        self.assertEqual(late["balance_mid_6g"], 0)

    def test_bad_settings(self):
        """Unknown rules and missing carriers are refused."""
        for bad in ({"ca": "yes"}, {"ca_feedback": "lte"}, {"ca_reach": 1.5},
                    {"ca": "fast", "carriers": "mid"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                simulate(replace(QUICK, **bad))


if __name__ == "__main__":
    unittest.main()
