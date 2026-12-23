"""Builds the C++ arbitrator, compares it with the Python version and times both.

Author: Rajib Dash

Run: python3 tools/cpp_arbitrator.py

Why: the C++ version is only useful if it makes the same decisions as the simulators, and its
time is only meaningful if both versions get the same inputs.
How: decisions come from random settings and from real simulator runs. Both versions decide all
of them, and every result must be equal. Then each decision is timed on its own.

Needs Python 3.11+ and a C++17 compiler (g++ or clang++). The program goes to build/, which is
not part of the repository.
"""
import argparse
import os
import random
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("This script needs Python 3.11 or later.")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sim"))

import mrss_sim  # noqa: E402
from models.beams import dsp_cost, memory_cost, mixed, sharing_levels  # noqa: E402
from mrss_sim import Config, Limits, Slot  # noqa: E402

BUDGET_US = 30                 # README section 8.5
PYTHON_SAMPLE = 2000           # decisions of each kind that are also timed in Python
PARTS = 4                      # simulator runs per kind, each with its own random numbers
# -ffp-contract=off: a combined multiply-add rounds differently from Python
FLAGS = ["-std=c++17", "-O2", "-ffp-contract=off", "-Wall", "-Wextra", "-Wpedantic"]
# Simulator runs that lead to different kinds of decisions
RUNS = {
    "normal load": Config(),
    "overload": Config(load5=0.7, load6=0.7),
    "TDD, moving cores": Config(tdd="DDDSU", switch_us=25, cost6=1.3),
    "6G on 200 MHz": Config(tdd="DDDSU", mhz6=200, load5=0.6, load6=1.4, ul6=1.2, cores=16,
                            banks=16),
    "beams": Config(tdd="DDDSU", beams=4, load5=0.8, load6=0.8, cores=22, banks=22),
}


@dataclass(frozen=True)
class Decision:
    """All inputs of one decision, so that it can be repeated in both languages."""

    cfg: Config
    slot: Slot
    owned: tuple
    need: tuple
    prio: tuple
    first: int

    def line(self):
        """The decision as one input line of cpp/main.cpp.

        Real numbers are written in hexadecimal form, because decimal text could change the last
        digit and with it a result.
        """
        c, s = self.cfg, self.slot
        sharing = [1.0, 1.0] if s.sharing[0] == 1 else [mixed(dsp_cost, s.sharing),
                                                        mixed(memory_cost, s.sharing)]
        values = [int(c.policy[1]), c.cores, c.banks, c.fixed5, c.fixed6, float(c.weight6),
                  float(c.cost5), float(c.cost6), float(c.cm5), float(c.cm6), float(c.headroom),
                  float(c.switch_us), s.carrier, s.only6, float(s.core), float(s.bank), *sharing,
                  *self.owned, *self.need, *self.prio, self.first]
        return " ".join(v.hex() if isinstance(v, float) else str(v) for v in values)

    def limits(self):
        """The hardware limits with the core owners of this decision."""
        limits = Limits(self.cfg)
        limits.owned = list(self.owned)
        return limits

    def decide(self):
        """The Python result in the order of the C++ output. None if the fixed signals do not fit."""
        limits = self.limits()
        try:
            rb = mrss_sim.arbitrate(self.need, self.prio, limits, self.first, self.slot)
        except ValueError:
            return None
        banks = [limits.banks(r, rb[r], self.slot) for r in (0, 1)]
        cores, capacity, moved = limits.commit(rb, self.slot)
        return (*rb, *cores, *banks, *capacity, moved, *limits.owned)


def compiler():
    """Path of the C++ compiler, or None. The environment variable CXX has priority."""
    names = [os.environ["CXX"]] if os.environ.get("CXX") else ["c++", "g++", "clang++"]
    return next((path for path in map(shutil.which, names) if path), None)


def build(folder=ROOT / "build", extra=()):
    """Compile the program and return its path. extra adds compiler options."""
    cxx = compiler()
    if not cxx:
        raise RuntimeError("no C++ compiler found. Install g++ or clang++, or set CXX")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    program = folder / "arbitrator"
    subprocess.run([cxx, *FLAGS, *extra, str(ROOT / "cpp" / "arbitrator.cpp"),
                    str(ROOT / "cpp" / "main.cpp"), "-o", str(program)], check=True)
    return program


def random_decisions(count, seed=1):
    """Decisions with random settings, to find combinations that no simulator run contains."""
    rng = random.Random(seed)
    levels = sharing_levels(4)
    out = []
    for _ in range(count):
        cores = rng.randint(1, 40)
        policy = rng.choice(("P1", "P2", "P3"))
        cfg = Config(policy=policy, cores=cores, banks=rng.randint(1, 40),
                     fixed5=rng.randint(0, 20), fixed6=rng.randint(0, 20),
                     weight6=rng.choice((0.0, 0.5, 1.0, rng.random())),
                     cost5=rng.uniform(0.3, 3), cost6=rng.uniform(0.3, 3),
                     cm5=rng.uniform(0.3, 3), cm6=rng.uniform(0.3, 3),
                     headroom=rng.choice((0.0, rng.random())),
                     switch_us=rng.choice((0.0, rng.uniform(0, 120))))
        width = rng.choice((273, 117, rng.randint(20, 600)))
        own = rng.choice((0, 0, 273, rng.randint(1, 900)))
        slot = Slot(carrier=width + own, only6=own,
                    core=rng.uniform(0.3, 1.5), bank=rng.uniform(0.3, 1.5),
                    sharing=rng.choice(levels))
        own5 = rng.randint(0, cores)
        top = rng.choice((30, 300, 3000, 1000000))
        need = tuple(rng.randint(0, top) for _ in (0, 1))
        # Sometimes more urgent traffic than traffic: the arbitrator must cope with it
        prio = tuple(rng.randint(0, rng.choice((0, n, n + 10))) for n in need)
        out.append(Decision(cfg, slot, (own5, cores - own5), need, prio, rng.randint(0, 1)))
    return out


def recorded_decisions(cfg):
    """Every decision that a simulator run makes.

    How: arbitrate() of the simulator is replaced for one run by a function that writes down its
    inputs and then calls the original.
    """
    out, original = [], mrss_sim.arbitrate

    def record(need, prio, limits, first=0, slot=Slot()):
        """Remember the inputs, then decide as usual."""
        out.append(Decision(limits.cfg, slot, tuple(limits.owned), tuple(need), tuple(prio), first))
        return original(need, prio, limits, first, slot)
    mrss_sim.arbitrate = record
    try:
        mrss_sim.simulate(cfg)
    finally:
        mrss_sim.arbitrate = original
    return out


def run(program, mode, decisions, *args):
    """Start the C++ program with these decisions as input."""
    return subprocess.run([str(program), mode, *map(str, args)], text=True, capture_output=True,
                          input="".join(d.line() + "\n" for d in decisions))


def replay(program, decisions):
    """C++ results as a list of (result, checks). result has the form of Decision.decide()."""
    done = run(program, "replay", decisions)
    if done.returncode:
        raise RuntimeError(done.stderr.strip() or f"the program stopped with {done.returncode}")
    out = []
    for line in done.stdout.splitlines():
        status, *v = line.split()
        if status == "2":
            raise RuntimeError("the C++ version rejected an input")
        out.append((None, 1) if status == "1" else (
            (*map(int, v[:6]), *map(float.fromhex, v[6:8]), *map(int, v[8:11])), int(v[11])))
    return out


def differences(program, decisions):
    """Decisions with different results, and the largest number of fit() checks."""
    results = replay(program, decisions)
    if len(results) != len(decisions):
        raise RuntimeError(f"{len(decisions)} decisions, but {len(results)} results")
    wrong = [(d, py, cpp) for d, (cpp, _) in zip(decisions, results) if (py := d.decide()) != cpp]
    return wrong, max(checks for _, checks in results)


def time_cpp(program, decisions, rounds):
    """Times from the C++ program as a dict, in nanoseconds."""
    done = run(program, "time", decisions, rounds)
    if done.returncode not in (0, 1):      # 1 means: measured, but over the budget
        raise RuntimeError(done.stderr.strip() or f"the program stopped with {done.returncode}")
    return {k: int(v) for k, v in (line.split() for line in done.stdout.splitlines())}


def time_python(decisions, rounds=3):
    """(median, slowest) time of the same decisions in Python, in microseconds.

    As in the C++ program, the fastest of several rounds counts for each decision.
    """
    best = []
    for d in decisions:
        times = []
        for _ in range(rounds):
            limits = d.limits()
            start = time.perf_counter()
            try:
                rb = mrss_sim.arbitrate(d.need, d.prio, limits, d.first, d.slot)
                for r in (0, 1):
                    limits.banks(r, rb[r], d.slot)
                limits.commit(rb, d.slot)
            except ValueError:
                pass
            times.append(time.perf_counter() - start)
        best.append(min(times) * 1e6)
    best.sort()
    return best[len(best) // 2], best[-1]


def prepare(job):
    """Create a part of the decisions of one kind and compare both versions.

    Each part runs in its own process and has its own seed. Returns (decisions, differences,
    most checks).
    """
    name, count, seed, program = job
    decisions = (random_decisions(count, seed) if name not in RUNS else
                 recorded_decisions(replace(RUNS[name], slots=count + 100, seed=seed))[:count])
    return decisions, *differences(program, decisions)


def main():
    """Build, compare and time, then print one table row per kind of input."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--decisions", type=int, default=20000, help="decisions of each kind")
    parser.add_argument("--rounds", type=int, default=50, help="how often C++ repeats each one")
    parser.add_argument("--build", action="store_true", help="only compile the program")
    args = parser.parse_args()
    if args.decisions < 1 or not 1 <= args.rounds <= 100000:
        parser.error("decisions must be at least 1, rounds 1 to 100000")
    try:
        program = build()
    except (RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"Build failed: {error}")
    if args.build:
        print(f"Build successful: {program.relative_to(ROOT)}")
        return
    # The comparison may use several processes. The timing below runs alone, because other work
    # would slow it down.
    names = ("random settings", *RUNS)
    size = -(-args.decisions // PARTS)       # rounded up
    jobs = [(name, max(size, 500), seed, program) for name in names
            for seed in range(1, PARTS + 1)]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        done = list(pool.map(prepare, jobs))
    print(f"Times in microseconds, budget {BUDGET_US}. Slowest: hardest decision without "
          "interruptions.\nCold: other data in the caches. Longest: with all interruptions.\n")
    print("| Decisions | Count | Different | Most checks | Python median / slowest | C++ median / "
          "slowest | C++ cold median / longest | C++ longest | Over budget |")
    print("| :--- |" + " ---: |" * 8)
    failed = False
    for i, name in enumerate(names):
        parts = done[i * PARTS:(i + 1) * PARTS]
        decisions = [d for part in parts for d in part[0]]
        wrong = [w for part in parts for w in part[1]]
        checks = max(part[2] for part in parts)
        t = time_cpp(program, decisions, args.rounds)
        py = time_python(decisions[::max(1, len(decisions) // PYTHON_SAMPLE)])
        us = {k: f"{v / 1000:.2f}" for k, v in t.items() if k.endswith("_ns")}
        print(f"| {name} | {len(decisions):,} | {len(wrong)} | {checks} | {py[0]:.0f} / {py[1]:.0f} "
              f"| {us['median_ns']} / {us['slowest_ns']} | {us['cold_median_ns']} / "
              f"{us['cold_max_ns']} | {us['all_max_ns']} | {t['all_late']} of "
              f"{t['decisions'] * t['rounds']:,} |", flush=True)
        failed |= bool(wrong) or t["slowest_ns"] > BUDGET_US * 1000
        for decision, python, cpp in wrong[:3]:
            print("Different:", decision, python, cpp, file=sys.stderr)
    print(f"\nReading the clock takes about {t['clock_ns']} ns, which is part of every C++ time.")
    if failed:
        sys.exit("FAILED: results differ, or a decision needs more than the budget.")


if __name__ == "__main__":
    main()
