"""Tests for sensing and edge AI on the radio's cores. Run: python3 -m unittest discover -s tests

Three kinds of checks: a pool with a few jobs that can be followed by hand, comparison with
multi_carrier.py, and rules that must always hold for the guests.

Author: Rajib Dash
"""
import sys
import unittest
from dataclasses import fields, replace
from pathlib import Path

# The simulators are in another folder, so Python needs to know where to find them
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))

import multi_carrier
from edge_ai import SENSE_WORK_US, Edge, SharedPool, simulate
from multi_carrier import Frame, Job, Site

# Short run without channel errors, so that results are easy to predict
QUICK = Edge(time_ms=150, warmup_ms=50, bler=0.0)
TDD = replace(QUICK, tdd_mid="DDDDDDDSUU", tdd_new="DDDSU", cores=43, headroom=0.0625)


class Pattern:
    """The two things the pool needs from a planner: the slot patterns and their period."""

    def __init__(self):
        """One new-band carrier with downlink in every slot."""
        self.frames = {"new": Frame(QUICK, "new")}
        self.cycle = 125


class GuestPoolTest(unittest.TestCase):
    """The pool alone, with AI jobs and one radio job that can be followed by hand."""

    def pool(self, **settings):
        """A pool of two cores with pieces of 5 us, for the new band and AI."""
        site = replace(QUICK, piece_us=5.0, warmup_ms=0, slack_us=0.0, **settings)
        pool = SharedPool(site, [(2, {"new"})], Pattern())
        pool.add(0, Job(125, "a", "new", 0))       # an empty slot, so that something happens at 0
        return pool

    def test_ai_uses_all_free_cores(self):
        """Without radio work, two cores finish 2 x 10 jobs of 50 us in 500 us."""
        pool = self.pool(ai="wait", ai_us=50.0)
        pool.run(500)
        self.assertAlmostEqual(pool.done_us, 1000)

    def test_ai_limit(self):
        """With a limit of one core, AI gets half of that."""
        pool = self.pool(ai="wait", ai_us=50.0, ai_cores=1)
        pool.run(500)
        self.assertAlmostEqual(pool.done_us, 500)

    def test_radio_waits_for_a_job_that_runs_to_the_end(self):
        """AI runs until 50 us. Radio work of 10 us per core from 10 us on is ready at 60 us."""
        for deadline, late in ((60, False), (59, True)):
            pool, job = self.pool(ai="wait", ai_us=50.0), Job(deadline, "a", "new", 4)
            pool.add(10, job)
            pool.run(200)
            self.assertEqual(bool(job.missed()), late)

    def test_radio_stops_ai(self):
        """AI leaves within 5 us, so the same work is ready at 25 us. Both jobs are lost."""
        for deadline, late in ((25, False), (24, True)):
            pool = self.pool(ai="evict", ai_us=50.0, evict_us=5.0)
            job = Job(deadline, "a", "new", 4)
            pool.add(10, job)
            pool.run(30)
            self.assertEqual(bool(job.missed()), late)
            if not late:
                self.assertAlmostEqual(pool.lost_us, 2 * 15)      # 10 us of work, 5 us to leave

    def test_only_needed_cores_are_taken(self):
        """If one core is enough for the radio, the other AI job goes on."""
        pool, job = self.pool(ai="evict", ai_us=50.0, evict_us=5.0), Job(40, "a", "new", 4)
        pool.add(10, job)
        pool.run(45)
        self.assertFalse(job.missed())
        self.assertAlmostEqual(pool.lost_us, 15)


class RadioTest(unittest.TestCase):
    """Whole runs: what the guests do to the radio."""

    def test_same_as_multi_carrier_without_guests(self):
        """Without guests and slack, the results are those of multi_carrier.py."""
        for site in (QUICK, TDD):
            site = replace(site, slack_us=0.0)
            plain = Site(**{f.name: getattr(site, f.name) for f in fields(Site)})
            expected, result = multi_carrier.simulate(plain), simulate(site)
            self.assertEqual({k: result[k] for k in expected}, expected)
            self.assertEqual(result["ai_use"], 0)

    def test_polite_ai_does_not_change_the_radio(self):
        """With evict and fit, no slot is late and the radio delay stays the same."""
        for site in (replace(QUICK, new=0.8), TDD):
            alone = simulate(site)
            for rule in ("evict", "fit"):
                shared = simulate(replace(site, ai=rule))
                self.assertEqual(shared["late"], 0)
                self.assertGreater(shared["ai_use"], 5)
                for key in (k for k in alone if k.startswith("p99_")):
                    self.assertEqual(shared[key], alone[key], key)

    def test_limit_of_case_6(self):
        """Jobs up to the slack of 26.8 us do no harm. Jobs of 50 us make slots late."""
        busy = replace(QUICK, new=0.8, cores=40, ai="wait")
        self.assertEqual(simulate(replace(busy, ai_us=26.0))["late"], 0)
        self.assertGreater(simulate(replace(busy, ai_us=50.0))["late"], 0.01)

    def test_fit_loses_nothing(self):
        """Such jobs are never stopped, and a job that is longer than a slot never starts."""
        self.assertEqual(simulate(replace(QUICK, ai="fit"))["ai_lost"], 0)
        self.assertEqual(simulate(replace(QUICK, ai="fit", ai_us=130.0))["ai_use"], 0)


class SensingTest(unittest.TestCase):
    """Sensing with own cores and in the common pool."""

    def test_own_cores(self):
        """43.5 us are 21 pieces of 2 us per core, so 1,375 pieces need 66 cores, not 65."""
        self.assertAlmostEqual(SENSE_WORK_US, 2750)
        site = replace(QUICK, sense=1, sectors=1)
        self.assertEqual(simulate(replace(site, sense_cores=66))["sense_late"], 0)
        self.assertEqual(simulate(replace(site, sense_cores=65))["sense_late"], 1)

    def test_radio_goes_first(self):
        """Sensing in a pool that is too small is late, but the radio is not."""
        result = simulate(replace(QUICK, sense=1, cores=48))
        self.assertGreater(result["sense_late"], 0.5)
        self.assertEqual(result["late"], 0)

    def test_more_time_needs_fewer_cores(self):
        """With one slot of time, sensing fits into the cores that the radio has anyway."""
        result = simulate(replace(QUICK, sense=1, cores=48, sense_us=125.0))
        self.assertEqual((result["sense_late"], result["late"]), (0, 0))


class SettingsTest(unittest.TestCase):
    """Settings that make no sense are refused."""

    def test_bad_settings(self):
        """Every one of these must raise an error, not give a wrong result."""
        for bad in ({"ai": "maybe"}, {"ai_us": 0.0}, {"evict_us": -1.0}, {"ai_cores": -1},
                    {"slack_us": 61.0}, {"sense_us": 0.0}, {"sense_cores": 8},
                    {"sense": 1, "carriers": "mid"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                simulate(replace(QUICK, **bad))


if __name__ == "__main__":
    unittest.main()
