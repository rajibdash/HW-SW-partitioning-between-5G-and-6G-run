"""Tests for the C++ arbitrator. Run: python3 -m unittest discover -s tests

Author: Rajib Dash

They need a C++17 compiler and are skipped without one.
"""
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))

from cpp_arbitrator import (BUDGET_US, RUNS, Decision, build, compiler,  # noqa: E402
                            differences, random_decisions, recorded_decisions, replay, run,
                            time_cpp)
from mrss_sim import Config, Slot  # noqa: E402

# Checks of one split: 1 for the fixed signals, then three times 1 for the target, 9 for the
# common steps and 30 for each RAT with the largest demand that is accepted. A wider 6G carrier
# has one more step for 6G alone
MOST_CHECKS = 1 + 3 * (1 + 9 + 2 * 30) + (1 + 9 + 30)
PLAIN = Decision(Config(), Slot(), (6, 5), (300, 300), (0, 0), 0)


@unittest.skipUnless(compiler(), "no C++ compiler")
class CppArbitrator(unittest.TestCase):
    """Same decisions as Python, safe with any input, and fast enough."""

    @classmethod
    def setUpClass(cls):
        """Compile once for all tests, in a folder that is removed afterwards."""
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.program = build(cls.folder.name)

    def assert_same(self, decisions, program=None):
        """Both versions must return exactly the same blocks, cores, banks and owners."""
        wrong, checks = differences(program or self.program, decisions)
        self.assertEqual(wrong[:3], [])
        self.assertLessEqual(checks, MOST_CHECKS)

    def test_readme_cases(self):
        """The case table of README section 8.6."""
        cases = {((260, 0), (0, 0)): (268, 4), ((300, 300), (0, 0)): (139, 134),
                 ((40, 400), (0, 0)): (48, 225), ((200, 300), (150, 0)): (208, 65),
                 ((20, 10), (0, 0)): (28, 14)}
        results = replay(self.program, [replace(PLAIN, need=n, prio=p) for n, p in cases])
        self.assertEqual([r[:2] for r, _ in results], list(cases.values()))

    def test_wider_6g_carrier(self):
        """The same rule with 273 more blocks for 6G, as in README section 11.14."""
        decisions = [replace(PLAIN, slot=Slot(carrier=273 + own, only6=own), need=need, prio=prio,
                             cfg=Config(cores=c, banks=c, weight6=w))
                     for own in (1, 137, 273, 819) for c in (3, 11, 20, 60) for w in (0.0, 0.5, 1.0)
                     for need in ((0, 900), (900, 0), (900, 900), (200, 400))
                     for prio in ((0, 0), (100, 100))]
        self.assert_same(decisions)

    def test_random_settings(self):
        """Random settings find combinations that no simulator run contains."""
        decisions = random_decisions(6000, seed=11)
        self.assert_same(decisions)
        refused = sum(d.decide() is None for d in decisions)
        self.assertTrue(0 < refused < len(decisions) / 2)      # both outcomes are covered

    def test_simulator_runs(self):
        """Every decision of real runs, with HARQ, TDD, moving cores and beams."""
        for name, cfg in RUNS.items():
            with self.subTest(name):
                decisions = recorded_decisions(replace(cfg, slots=1500))
                self.assertGreater(len(decisions), 1000)
                self.assert_same(decisions)

    def test_whole_numbers_of_cores_and_banks(self):
        """Work of exactly n cores must not become n + 1 through a rounding error."""
        decisions = []
        for n in range(1, 41):
            for name, full in (("cost5", 9.5), ("cm5", 9.26), ("cost6", 9.5), ("cm6", 9.26)):
                cfg = Config(cores=n, banks=n, fixed5=0, fixed6=0, policy="P3",
                             **({"cost5": 0.01, "cost6": 0.01, "cm5": 0.01, "cm6": 0.01}
                                | {name: n / full}))
                need = (273, 0) if name.endswith("5") else (0, 273)
                decisions.append(replace(PLAIN, cfg=cfg, owned=(n - n // 2, n // 2), need=need))
        self.assertTrue(all(sum(d.decide()[:2]) == 273 for d in decisions))
        self.assert_same(decisions)

    def test_all_combinations(self):
        """Every combination of policy, TDD, beams, moving cores, 6G cost and headroom."""
        decisions = []
        for policy, tdd, beams, switch, cost6, headroom in product(
                ("P1", "P2", "P3"), ("", "DDDSU"), (1, 2, 4), (0.0, 25.0), (1.0, 1.5),
                (0.0, 0.1)):
            decisions += recorded_decisions(Config(
                policy=policy, tdd=tdd, beams=beams, switch_us=switch, cost6=cost6,
                headroom=headroom, cores=16, banks=16, slots=60, warmup=10))
        self.assertGreater(len(decisions), 144 * 50)
        self.assert_same(decisions)

    def test_largest_demand(self):
        """Even the largest accepted demand needs a limited number of checks."""
        self.assert_same([replace(PLAIN, need=need, prio=prio, first=first)
                          for need in ((10 ** 9, 10 ** 9), (10 ** 9, 0), (0, 10 ** 9))
                          for prio in ((0, 0), need) for first in (0, 1)])

    def test_bad_input_is_refused(self):
        """Faulty reports or settings must give an error status, not a wrong split."""
        nan = float("nan")
        bad = [replace(PLAIN, need=(-1, 0)), replace(PLAIN, prio=(0, -1)),
               replace(PLAIN, need=(10 ** 9 + 1, 0)), replace(PLAIN, first=2),
               replace(PLAIN, slot=Slot(only6=-1)), replace(PLAIN, slot=Slot(only6=274)),
               replace(PLAIN, slot=Slot(carrier=-1)), replace(PLAIN, slot=Slot(core=nan))]
        bad += [replace(PLAIN, cfg=Config(**change)) for change in (
            {"weight6": 1.5}, {"weight6": nan}, {"cores": -1}, {"fixed5": -1}, {"cost6": nan},
            {"switch_us": 128.0}, {"headroom": -0.1}, {"cm5": float("inf")})]
        done = run(self.program, "replay", bad)
        self.assertEqual(done.stdout.split(), ["2"] * len(bad))

    def test_broken_lines_are_refused(self):
        """Input with missing or extra numbers must stop the program with a message."""
        good = PLAIN.line()
        for text in ("", good.rsplit(" ", 1)[0], good + " 1", "9" + good[1:], "x" + good):
            done = subprocess.run([str(self.program), "replay"], input=text + "\n" * bool(text),
                                  text=True, capture_output=True)
            self.assertEqual(done.returncode, 2, text)
            self.assertTrue(done.stderr)

    def test_no_memory_or_overflow_errors(self):
        """The compiler's own checks stop the program at any invalid memory access or overflow."""
        with tempfile.TemporaryDirectory() as folder:
            try:
                program = build(folder, ["-fsanitize=address,undefined",
                                         "-fno-sanitize-recover=all"])
            except subprocess.CalledProcessError:
                self.skipTest("the compiler has no sanitizers")
            self.assert_same(random_decisions(3000, seed=12), program)
            extreme = Config(cores=100000, banks=100000, cost5=100.0, cost6=100.0, cm5=100.0,
                             cm6=100.0, headroom=100.0, switch_us=127.9)
            slot = Slot(carrier=100000, core=100.0, bank=100.0)
            done = run(program, "replay", [
                Decision(extreme, replace(slot, only6=own), (50000, 50000), (10 ** 9,) * 2, prio,
                         first)
                for prio in ((0, 0), (10 ** 9,) * 2) for first in (0, 1)
                for own in (0, 50000, 100000)])
            self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_hardest_decision_meets_the_budget(self):
        """A short version of the timing test. The full one is tools/cpp_arbitrator.py.

        Only the fastest of 20 repetitions counts. Other programs on the computer therefore
        cannot make this test fail by accident.
        """
        times = time_cpp(self.program, random_decisions(1000, seed=13), 20)
        self.assertEqual((times["decisions"], times["rounds"]), (1000, 20))
        self.assertGreater(times["slowest_ns"], 0)
        self.assertLessEqual(times["slowest_ns"], BUDGET_US * 1000)


if __name__ == "__main__":
    unittest.main()
