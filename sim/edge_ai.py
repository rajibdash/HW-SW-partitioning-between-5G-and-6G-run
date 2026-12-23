#!/usr/bin/env python3
"""Simulator for sensing and edge AI on the same accelerator as the radio.

multi_carrier.py shows how 5G and 6G share a pool of cores. This program adds two guests to that
pool: sensing, which processes the radio samples of every new-band slot, and edge AI, which
fills the cores that the radio does not need. The radio always goes first. If a guest still
delays it too long, the slot is late, its blocks fail, and HARQ sends them again.
Needs only standard Python (3.11 or later). See README.md, section 11.13.

  python3 sim/edge_ai.py                                  # radio only
  python3 sim/edge_ai.py --ai evict                       # AI is stopped when the radio needs cores
  python3 sim/edge_ai.py --ai fit --ai_us 50              # AI only starts if it fits before a slot
  python3 sim/edge_ai.py --sense 1 --sense_us 125 --cores 64 --ai fit     # sensing and AI
  python3 sim/edge_ai.py --experiment all                 # all experiments

Author: Rajib Dash
"""
import argparse
import csv
import math
import os
import sys
from bisect import bisect_left
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, fields, replace

import multi_carrier
from multi_carrier import CARRIERS, Job, Pool, Site

SENSE_MFLOP = 27.5             # range-Doppler FFT of one slot and 8 streams, README case 5
CORE_MFLOP_PER_US = 0.01       # one core does 10 GFLOPS, as in README section 7.3
SENSE_WORK_US = SENSE_MFLOP / CORE_MFLOP_PER_US            # core time of sensing in one slot
RULES = ("", "wait", "evict", "fit")
AI, SENSE = "ai", "sense"      # names of the guests' programs


@dataclass(frozen=True)
class Edge(Site):
    """Settings of multi_carrier.py, and those of the guests.

    A "core" is a small part of the accelerator with 10 GFLOPS here, so that all numbers can be
    compared with the DSP pool.
    """

    piece_us: float = 2.0      # shorter than in multi_carrier.py: a guest waits for few pieces
    new: float = 0.5
    ai: str = ""               # wait: AI jobs run to the end. evict: they are stopped if the radio
                               # needs cores. fit: they start only if they end before a slot does
    ai_us: float = 50.0        # length of one AI job on one core
    ai_cores: int = 0          # most cores that AI may use at the same time. 0: no limit
    evict_us: float = 5.0      # time until a stopped AI job has left its core
    sense: int = 0             # 1: process the samples of every new-band slot for sensing
    sense_cores: int = 0       # own cores for sensing. 0: it uses the common pool
    sense_us: float = 43.5     # time for sensing after the slot: the receiver and decoder time
    slack_us: float = 26.8     # delay the radio can take in a 125 us slot, README case 6


class SharedPool(Pool):
    """The pool of multi_carrier.py with sensing and AI as guests.

    Why: a guest that holds a core cannot always leave it at once. The average load does not show
    this, so every core has to be followed in time.
    How: radio jobs are placed first, then sensing, and AI gets what is left. AI always has
    more work waiting, which is the hardest case for the radio. All AI jobs have the same length,
    so they end in the order in which they started, and a simple queue is enough.
    """

    def __init__(self, site, groups, planner):
        """Add the cores for sensing, and find the times at which radio work can start."""
        if site.sense_cores:
            groups.append((site.sense_cores, {SENSE}))
        elif site.sense:
            groups[-1] = (groups[-1][0], groups[-1][1] | {SENSE})
        super().__init__(groups, site.piece_us, site.switch_us)
        self.site = site
        self.slack = site.slack_us / CARRIERS["new"].slot_us
        self.start_us = site.warmup_ms * 1000              # guests are counted from here on
        self.limit = site.ai_cores or math.inf
        self.running = deque()                 # AI jobs: (end, group, cores), oldest first
        self.leaving = deque()                 # stopped AI jobs: (free again at, group, cores)
        self.done_us = self.lost_us = 0.0      # core time of finished and of stopped AI jobs
        self.sensed = []                       # all sensing jobs, as (release, job)
        self.cycle = planner.cycle
        self.starts = sorted(self._radio_starts(planner))
        if site.sense:
            length = CARRIERS["new"].slot_us
            pieces = math.ceil(SENSE_WORK_US / site.piece_us)
            for sector in range(site.sectors):
                for end in range(length, int(site.time_ms * 1000) - length, length):
                    job = Job(end + site.sense_us, (SENSE,), SENSE, pieces)
                    self.sensed.append((end, job))
                    self.add(end, job)

    def _radio_starts(self, planner):
        """Times inside one period of all patterns at which radio work can arrive."""
        for name, frame in planner.frames.items():
            length = CARRIERS[name].slot_us
            for slot in range(self.cycle // length):
                early = self.slack * length if frame.before(slot) else 0
                yield (frame.window(slot)[0] - early) % self.cycle

    def next_start(self):
        """Time of the next slot whose radio work could arrive, also if it stays empty."""
        base = self.now // self.cycle * self.cycle
        place = bisect_left(self.starts, self.now - base + 1e-9)
        if place == len(self.starts):
            return base + self.cycle + self.starts[0]
        return base + self.starts[place]

    def _events(self):
        """Also stop when an AI job ends, or has left its core."""
        return super()._events() + [q[0][0] for q in (self.running, self.leaving) if q]

    def _finish(self):
        """Free the cores of radio pieces, finished AI jobs and stopped AI jobs."""
        super()._finish()
        for queue in (self.running, self.leaving):
            while queue and queue[0][0] <= self.now + 1e-9:
                end, group, count = queue.popleft()
                self.free[group][AI] = self.free[group].get(AI, 0) + count
                if queue is self.running and end - self.site.ai_us >= self.start_us:
                    self.done_us += count * self.site.ai_us

    def _rank(self, job):
        """All radio work goes before sensing, whatever the deadlines are."""
        return job.deadline + 1e12 * (job.carrier == SENSE)

    def _start(self):
        """Radio and sensing first. Then stop AI jobs if needed, or start new ones."""
        super()._start()
        if self.site.ai == "evict" and self.running:
            self._evict()
        if self.site.ai:
            self._fill()

    def _evict(self):
        """Stop as many AI jobs as the waiting work needs to be ready in time.

        A core can do several pieces before the deadline, so fewer cores than pieces are enough.
        Radio work should be ready at its normal deadline. The slack is kept for surprises and is
        only used if the normal deadline cannot be met any more. The youngest AI jobs are stopped,
        because they lose the least work.
        """
        coming = sum(count for _, _, count in self.leaving)
        for _, _, job in sorted(self.ready):
            spare = 0 if job.carrier == SENSE else self.slack * CARRIERS[job.carrier].slot_us
            left = job.deadline - self.now - self.site.evict_us
            each = int((left - spare) / self.piece + 1e-9) or int(left / self.piece + 1e-9)
            if job.late or not job.waiting or each < 1:
                continue
            need = max(0, math.ceil(job.waiting / each) - job.running)
            used = min(need, coming)
            need, coming = need - used, coming - used
            kept = []
            while need and self.running:
                end, group, count = self.running.pop()
                stop = min(count, need) if job.carrier in self.serves[group] else 0
                if stop:
                    need -= stop
                    started = end - self.site.ai_us
                    if started >= self.start_us:
                        self.lost_us += stop * (self.now - started + self.site.evict_us)
                    self.leaving.append((self.now + self.site.evict_us, group, stop))
                if count > stop:
                    kept.append((end, group, count - stop))
            self.running.extend(reversed(kept))

    def _fill(self):
        """Give free cores to AI, unless other work waits for them."""
        if (self.site.ai == "fit"
                and self.now + self.site.ai_us > self.next_start() + 1e-9):
            return
        busy = sum(count for queue in (self.running, self.leaving) for _, _, count in queue)
        for group, free in enumerate(self.free):
            if any(job.waiting and not job.late and job.carrier in self.serves[group]
                   for _, _, job in self.ready):
                continue
            count = min(sum(free.values()), self.limit - busy)
            if count <= 0:
                continue
            self.running.append((self.now + self.site.ai_us, group, count))
            busy += count
            for program in sorted(free, key=lambda p: p != AI):      # keep radio programs loaded
                taken = min(free[program], count)
                free[program] -= taken
                count -= taken


def simulate(site):
    """One run. Returns the results of multi_carrier.py, and those of the guests.

    ai_use is the number of cores whose work ended up in finished AI jobs, on average. ai_lost is
    the same for jobs that were stopped, and all_use is the part of the pool that did any work.
    """
    if site.ai not in RULES:
        raise ValueError("ai must be wait, evict, fit or empty")
    if site.ai_us <= 0 or site.evict_us < 0 or site.ai_cores < 0:
        raise ValueError("ai_us must be above 0, evict_us and ai_cores at least 0")
    if not 0 <= site.slack_us <= 60 or site.sense_us <= 0 or site.sense_cores < 0:
        raise ValueError("slack_us must be 0 to 60, sense_us above 0, sense_cores at least 0")
    if site.sense and "new" not in site.carriers.split(","):
        raise ValueError("sense needs the carrier new")
    if site.sense_cores and not site.sense:
        raise ValueError("sense_cores needs --sense 1")
    pools = []

    def make_pool(*args):
        """Create the shared pool, and keep it to read its counters later."""
        pools.append(SharedPool(*args))
        return pools[0]
    result = multi_carrier.simulate(site, make_pool=make_pool)
    pool, time_us = pools[0], (site.time_ms - site.warmup_ms) * 1000
    counted = [job for release, job in pool.sensed if release >= pool.start_us]
    result["ai_use"] = pool.done_us / time_us
    result["ai_lost"] = pool.lost_us / time_us
    result["sense_late"] = sum(job.missed() for job in counted) / max(1, len(counted))
    result["late"] = max(v for k, v in result.items() if k.startswith("late_"))
    result["all_use"] = result["core_use"] + result["ai_use"] / result["total_cores"]
    return result


# --- Experiments ---------------------------------------------------------------

def experiments(base):
    """Experiments of README section 11.13: {name: (title, columns that vary, runs)}."""
    busy = replace(base, new=0.8)              # 80% new traffic on both carriers
    tight = replace(busy, cores=40)            # just enough cores for the radio
    tdd = replace(busy, tdd_mid="DDDDDDDSUU", tdd_new="DDDSU", cores=43, headroom=0.0625)
    night = replace(base, mid5=0.1, mid6=0.1, new=0.1)
    return {
        "ai-rule": ("AI rules and the length of AI jobs, 48 cores", ("ai", "ai_us"),
                    [busy] + [replace(busy, ai=rule, ai_us=u) for u in (25.0, 50.0, 100.0)
                              for rule in ("wait", "evict", "fit")]),
        "ai-limit": ("Longest delay by AI: jobs that run to the end, 40 cores", ("ai", "ai_us"),
                     [replace(tight, ai="wait", ai_us=u) for u in (20.0, 26.0, 28.0, 32.0, 40.0)]),
        "ai-evict": ("Longest delay by AI: time to stop a job of 50 us, 40 cores",
                     ("ai", "evict_us", "slack_us"),
                     [replace(tight, ai="evict", evict_us=u)
                      for u in (0.0, 5.0, 15.0, 25.0, 30.0)]
                     + [replace(tight, ai="evict", slack_us=0.0)]),
        "ai-load": ("Cores that AI gets for different radio loads, 48 cores, jobs of 50 us",
                    ("mid5", "mid6", "new", "ai"),
                    [replace(site, ai=rule) for site in (night, base, busy)
                     for rule in ("evict", "fit")]),
        "ai-tdd": ("AI rules with TDD, 43 cores", ("ai", "ai_us"),
                   [tdd] + [replace(tdd, ai=rule, ai_us=u) for u in (25.0, 50.0)
                            for rule in ("wait", "evict", "fit")]),
        "sense": ("Cores for radio and sensing, with own or shared cores",
                  ("sense_us", "sense_cores", "total_cores"),
                  [replace(busy, sense=1, sense_us=u, cores=c, sense_cores=own)
                   for u, c, own in ((43.5, 48, 66), (43.5, 114, 0), (43.5, 124, 0),
                                     (93.75, 48, 30), (93.75, 48, 0), (93.75, 56, 0),
                                     (125.0, 48, 23), (125.0, 40, 0), (125.0, 44, 0))]),
        "guests": ("Radio, sensing (125 us) and AI jobs of 50 us together", ("cores", "ai"),
                   [replace(busy, sense=1, sense_us=125.0, cores=c, ai=rule) for c in (48, 64)
                    for rule in ("wait", "evict", "fit")]),
    }


def run_many(sites, seeds):
    """Run every site with several seeds and average the results, on all CPU cores but one."""
    jobs = [replace(s, seed=s.seed + i) for s in sites for i in range(seeds)]
    with ProcessPoolExecutor(max(1, min(len(jobs), (os.cpu_count() or 2) - 1))) as pool:
        done = list(pool.map(simulate, jobs))
    rows = []
    for i, site in enumerate(sites):
        group = done[i * seeds:(i + 1) * seeds]
        row = {k: v if isinstance(v, str) else sum(g[k] for g in group) / seeds
               for k, v in group[0].items()}
        row.update({f.name: getattr(site, f.name) for f in fields(site)},
                   total_cores=group[0]["total_cores"])
        row["overload"] = any(row[k.replace("offered", "goodput")] < 0.98 * v
                              for k, v in row.items() if k.startswith("offered"))
        rows.append(row)
    return rows


def print_table(title, keys, rows):
    """Print results as a Markdown table."""
    show = (("p99_mid_5g_ms", "5G p99 ms", ".2f"), ("p99_mid_6g_ms", "6G mid p99 ms", ".2f"),
            ("p99_new_6g_ms", "6G new p99 ms", ".2f"), ("late", "late radio slots", ".2%"),
            ("sense_late", "late sensing", ".1%"), ("core_use", "radio and sensing use", ".0%"),
            ("ai_use", "AI cores", ".1f"), ("ai_lost", "AI cores lost", ".1f"),
            ("all_use", "all use", ".0%"))
    print(f"\n{title}\n")
    print("| " + " | ".join([*keys, *(label for _, label, _ in show), "overload"]) + " |")
    print("|" + " ---: |" * (len(keys) + len(show) + 1))
    for row in rows:
        cells = [str(row[k]) or "off" for k in keys] + [format(row[k], f) for k, _, f in show]
        print("| " + " | ".join([*cells, "yes" if row["overload"] else "no"]) + " |")


def main():
    """Command line: read the settings, run one site or experiments, show the results."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for f in fields(Edge):
        parser.add_argument(f"--{f.name}", type=type(f.default), default=f.default)
    parser.add_argument("--experiment", choices=[*experiments(Edge()), "all"])
    parser.add_argument("--seeds", type=int, default=3, help="runs to average")
    parser.add_argument("--csv", help="write all results to this file")
    args = parser.parse_args()
    base = Edge(**{f.name: getattr(args, f.name) for f in fields(Edge)})
    plans = experiments(base)
    if args.experiment is None:
        plans = {"single": ("Single configuration", ("ai", "sense", "total_cores"), [base])}
    elif args.experiment != "all":
        plans = {args.experiment: plans[args.experiment]}
    saved = []
    for name, (title, keys, sites) in plans.items():
        rows = run_many(sites, args.seeds)
        print_table(title, keys, rows)
        saved += [{"experiment": name, **row} for row in rows]
    if args.csv:
        with open(args.csv, "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(saved[0]))
            writer.writeheader()
            writer.writerows(saved)


if __name__ == "__main__":
    sys.exit(main())
