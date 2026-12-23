"""Tests for the multi-carrier simulator.

Run with:  python3 -m unittest discover -s sim

Three kinds of checks: results that can be calculated by hand, comparison with the
single-carrier simulator, and rules that must always hold (no lost blocks, no late work).

Author: Rajib Dash
"""
import unittest
from dataclasses import replace

import mrss_sim
from multi_carrier import CARRIERS, Job, Planner, Pool, Site, groups_of, simulate

# Short run without channel errors, so that results are easy to predict
QUICK = Site(time_ms=300, warmup_ms=50, bler=0.0)
KEYS = ("mid_5g", "mid_6g", "new_6g", "lte_lte")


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
        return plan.pieces(name, CARRIERS[name].rb)

    def test_full_guarantee(self):
        """With 48 cores, both carriers can always use their whole bandwidth."""
        plan = self.plan(cores=48)
        for name in ("mid", "new"):
            self.assertEqual(plan.guarantee[name], self.full(plan, name))

    def test_smaller_guarantee(self):
        """With 32 cores there is less for everyone, but always the same share."""
        plan = self.plan(cores=32)
        shares = [plan.guarantee[n] / self.full(plan, n) for n in ("mid", "new")]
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
        for key in KEYS:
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
                       {"warmup_ms": 300}):
            with self.assertRaises(ValueError, msg=str(change)):
                simulate(replace(QUICK, **change))


if __name__ == "__main__":
    unittest.main()
