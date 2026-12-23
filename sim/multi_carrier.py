#!/usr/bin/env python3
"""Simulator for several carriers with different slot lengths on one DSP pool.

mrss_sim.py follows one carrier and counts whole cores per slot. This module adds the
question of time: a 125 us slot and a 500 us slot need the same cores at different moments.
It follows every piece of DSP work in microseconds and reuses the arbitrator, the queues
and HARQ from mrss_sim.py. One direction only, without TDD.
Needs only standard Python (3.9 or later). See README.md, section 11.4.

  python3 sim/multi_carrier.py                               # mid-band and new 6G band
  python3 sim/multi_carrier.py --cores 40 --piece_us 16      # change settings
  python3 sim/multi_carrier.py --carriers mid,new,lte --sectors 3 --cores 130
  python3 sim/multi_carrier.py --split 11+37                 # a separate pool per carrier
  python3 sim/multi_carrier.py --experiment all              # all experiments

Author: Rajib Dash
"""
import argparse
import csv
import heapq
import math
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, fields, replace
from types import SimpleNamespace

from mrss_sim import (CARRIER_RB, CORES_PER_RB, FEEDBACK_DELAY, GRANT_DELAY, INFO_BITS_PER_RB,
                      WINDOW_US, Flow, Slot, arbitrate, percentile)

TICK_US = 125                                  # shortest slot, all others are multiples of it
WINDOW_SHARE = 32 / 125                        # part of a slot in which its DSP work must be done
WORK_US = CORES_PER_RB * WINDOW_US             # core time of one NR block: 4.45 us


@dataclass(frozen=True)
class Carrier:
    """Radio profile of one carrier type, from README section 4.

    Why: slot length, size and cost per block decide how a carrier loads the DSP pool.
    How: each carrier has two places for a RAT, because the arbitrator splits between two.
    A place without a name stays empty, so the same code also serves a carrier with one RAT.
    """

    slot_us: int
    rb: int
    rats: tuple                # names of the two places, None if a place is not used
    fixed: tuple               # blocks reserved for fixed signals of each RAT
    weight6: float             # guaranteed share of the second RAT
    cost: float = 1.0          # DSP work per block, relative to NR
    bits: float = 1.0          # information bits per block, relative to NR

    @property
    def window_us(self):
        """Time in which the DSP work of one slot must be finished."""
        return self.slot_us * WINDOW_SHARE


# LTE has 4 streams and 2 layers instead of 8 and 4: 1.094 MFLOP for 100 blocks (section 5)
CARRIERS = {
    "mid": Carrier(500, CARRIER_RB, ("5G", "6G"), (8, 4), 0.5),
    "new": Carrier(125, 264, (None, "6G"), (0, 4), 1.0),
    "lte": Carrier(1000, 100, ("LTE", None), (4, 0), 0.0, cost=0.2456, bits=0.5),
}


@dataclass(frozen=True)
class Site:
    """All settings of one run. main() creates one command line option per field.

    Loads are new traffic as a share of the carrier. They are the same in every sector, but
    each sector has its own random traffic.
    """

    carriers: str = "mid,new"  # any of mid, new and lte
    sectors: int = 1
    cores: int = 48            # DSP cores of the whole site
    split: str = ""            # own pool per carrier, such as 11+37 (then cores is not used)
    pinned: int = 0            # cores that only serve the carrier with the shortest slot
    piece_us: float = 8.0      # longest piece of work that runs without a break
    switch_us: float = 0.0     # time a core loses when it changes the RAT or the carrier type
    headroom: float = 0.0      # part of the common cores that the plan leaves free
    mid5: float = 0.4          # load of 5G on the shared mid-band carrier
    mid6: float = 0.4          # load of 6G on the shared mid-band carrier
    new: float = 0.8           # load of the new 6G carrier
    lte: float = 0.4           # load of the LTE carrier
    burst: float = 40          # mean size of one arrival, in resource blocks
    bler: float = 0.1          # error rate of the first transmission
    harq_gain: float = 0.1     # error rate multiplier for each retransmission
    max_tx: int = 4            # transmissions before a block is lost
    tb_rb: int = 32            # largest transport block, in resource blocks
    time_ms: float = 2000      # simulated time
    warmup_ms: float = 100     # time left out of the statistics
    seed: int = 1

    def loads(self, name):
        """Load of the two RAT places of a carrier type."""
        return {"mid": (self.mid5, self.mid6), "new": (0.0, self.new), "lte": (self.lte, 0.0)}[name]


class Job:
    """DSP work of one RAT in one slot of one carrier, cut into equal pieces.

    Why pieces: a job uses many cores at once, and a core can only take urgent work of
    another carrier after it has finished its current piece.
    waiting counts pieces that have not started, running those that are on a core.
    """
    __slots__ = ("deadline", "program", "carrier", "waiting", "running", "late")

    def __init__(self, deadline, program, carrier, pieces):
        """Create a job. program says which code a core needs, for example ("mid", "5G")."""
        self.deadline, self.program, self.carrier = deadline, program, carrier
        self.waiting, self.running, self.late = pieces, 0, False


class Pool:
    """DSP cores that work on jobs, the one with the earliest deadline first.

    Why earliest deadline first: a 125 us slot must be done after 32 us, a 500 us slot has
    128 us. The short job goes first, and the long one uses the time in between.
    How: equal cores are not followed one by one. The pool only counts free cores per group
    and per loaded program, which makes the simulation fast. A group is a number of cores
    together with the carriers they may serve.
    """

    def __init__(self, groups, piece_us, switch_us):
        """groups: list of (number of cores, set of carrier names)."""
        self.free = [{None: count} for count, _ in groups]     # program -> free cores
        self.serves = [names for _, names in groups]
        self.piece, self.switch = piece_us, switch_us
        self.now = 0.0
        self.order = 0                         # makes every heap entry unique
        self.coming, self.ready, self.busy = [], [], []
        self.busy_us = 0.0                     # core time used, including switching
        self.switches = 0
        self.used = self.peak = 0              # cores in use now, and the maximum

    def add(self, release, job):
        """Announce a job that can start at the time release."""
        self.order += 1
        heapq.heappush(self.coming, (release, self.order, job))

    def run(self, until):
        """Let the cores work until the given time.

        How: jump from event to event. An event is a new job or a finished piece. At each
        event, first free the cores, then start as many pieces as possible.
        """
        while True:
            times = [heap[0][0] for heap in (self.coming, self.busy) if heap]
            if not times or min(times) > until:
                break
            self.now = min(times)
            while self.busy and self.busy[0][0] <= self.now + 1e-9:
                _, _, group, count, job = heapq.heappop(self.busy)
                self.free[group][job.program] = self.free[group].get(job.program, 0) + count
                self.used -= count
                job.running -= count
            while self.coming and self.coming[0][0] <= self.now + 1e-9:
                _, order, job = heapq.heappop(self.coming)
                heapq.heappush(self.ready, (job.deadline, order, job))
            self._start()
        self.now = until

    def _start(self):
        """Start waiting pieces on free cores, in the order of the deadlines.

        A job that has pinned cores leaves the common cores to the other carriers, as long as
        its pinned cores can finish it in time. Only the rest goes to the common cores.
        """
        kept = []
        promised = 0                           # pinned pieces that earlier jobs will need
        while self.ready:
            entry = heapq.heappop(self.ready)
            job = entry[2]
            keep = 0                           # pieces that wait for a pinned core
            for group, free in enumerate(self.free):
                if job.carrier in self.serves[group] and job.waiting > keep:
                    self._place(job, group, free, job.waiting - keep)
                    if group == 0 and len(self.free) > 1:
                        keep = min(job.waiting, max(0, self._later(job, group) - promised))
            promised += keep
            if job.waiting and not job.late:
                kept.append(entry)
            if not any(any(free.values()) for free in self.free):
                break
        for entry in kept:
            heapq.heappush(self.ready, entry)

    def _later(self, job, group):
        """Pieces that the busy cores of a group can still do before the job's deadline."""
        return sum(count * max(0, int((job.deadline - end) / self.piece + 1e-9))
                   for end, _, where, count, _ in self.busy if where == group)

    def _place(self, job, group, free, most):
        """Start up to `most` pieces of one job on the free cores of one group.

        Cores that already hold the right program go first. The others need switch_us more.
        A piece that cannot end before the deadline is useless, so the job is given up. Its
        blocks then fail and are sent again by HARQ.
        """
        for program in sorted(free, key=lambda p: p != job.program):
            count = min(free[program], most)
            if not count:
                continue
            time = self.piece + (0 if program == job.program else self.switch)
            if self.now + time > job.deadline + 1e-9:
                job.late, job.waiting = True, 0
                return
            free[program] -= count
            job.waiting -= count
            most -= count
            job.running += count
            self.switches += count * (program != job.program)
            self.busy_us += count * time
            self.used += count
            self.peak = max(self.peak, self.used)
            self.order += 1
            heapq.heappush(self.busy, (self.now + time, self.order, group, count, job))


class Planner:
    """Divides the pool between the carriers before the blocks are split between the RATs.

    Why: each carrier decides alone and at another time. Without a plan, their work could be
    larger than the pool, and many slots would be late.
    How: all jobs that must run inside a period of time may not need more than the cores can do
    in this time. This is checked for every period around a new job. Each carrier has a
    guaranteed number of pieces per slot. Slots that are not decided yet count with this
    guarantee, slots that are decided count with their real size. A carrier that decides
    later can therefore use what the others left free.
    """

    def __init__(self, site, names, groups):
        """Prepare the periods for each carrier, then find the guarantees."""
        self.site, self.names = site, names
        self.groups = groups
        self.short = min(names, key=lambda n: CARRIERS[n].slot_us)
        self.planned = {}                      # (carrier, sector, slot) -> pieces
        self.cycle = max(CARRIERS[n].slot_us for n in names)
        self.periods = {(n, k): self._periods(n, k * CARRIERS[n].slot_us) for n in names
                        for k in range(self.cycle // CARRIERS[n].slot_us)}
        # The largest equal share of a full slot that all carriers can have at the same time
        self.guarantee = {n: 0 for n in names}
        for percent in range(100, 0, -1):
            self.guarantee = {n: self.pieces(n, CARRIERS[n].rb * percent / 100) for n in names}
            if all(self.budget(n, 0, k) >= self.guarantee[n] for n, k in self.periods):
                break
        for n in names:
            if self.guarantee[n] < sum(self.pieces(n, b) for b in CARRIERS[n].fixed):
                raise ValueError("fixed signals do not fit the DSP pool")

    def pieces(self, name, blocks):
        """Pieces of work for a number of blocks."""
        return math.ceil(blocks * WORK_US * CARRIERS[name].cost / self.site.piece_us - 1e-9)

    def _periods(self, name, start):
        """Periods that limit the job of a slot which starts at the given time.

        Each period begins with the release of a job and ends with a deadline, and contains
        the whole new job. Returns a list of (pieces that fit, jobs inside), where a job is
        (carrier, slots relative to the carrier's slot at the start time).
        """
        def near(others):
            """Jobs around the new one: (release, deadline, carrier, relative slot)."""
            for other in others:
                c = CARRIERS[other]
                first = start // c.slot_us
                for k in range(-2, 2 * self.cycle // c.slot_us + 2):
                    release = (first + k + 1) * c.slot_us
                    yield release, release + c.window_us, other, k

        own = CARRIERS[name]
        begin, end = start + own.slot_us, start + own.slot_us + own.window_us
        # Pinned cores come first in the list and are counted in budget()
        cores, served = next(g for g in reversed(self.groups) if name in g[1])
        jobs = list(near(served))
        result = []
        for a in {j[0] for j in jobs if begin - self.cycle < j[0] <= begin}:
            for b in {j[1] for j in jobs if end <= j[1] < end + self.cycle}:
                inside = [(n, k) for r, d, n, k in jobs if r >= a and d <= b]
                result.append((int(self._room(cores, b - a) * (1 - self.site.headroom) + 1e-9),
                               inside))
        return result

    def _room(self, cores, time_us):
        """Pieces that a number of cores can do in a time."""
        return cores * int(time_us / self.site.piece_us + 1e-9)

    def budget(self, name, sector, slot):
        """Pieces that a carrier may use in this slot, after all others got their part.

        Pinned cores do the work of the short slots first. Only the rest of this work needs
        the common cores. Pinned cores that are idle do not help the other carriers.
        """
        c = CARRIERS[name]
        pinned = self._room(self.site.pinned, CARRIERS[self.short].window_us)
        needs = {}                             # (carrier, relative slot) -> common pieces
        own_pinned = 0                         # pinned pieces left for the slot itself

        def need(other, k):
            """Pieces that all sectors need from the common cores in one slot of a carrier."""
            nonlocal own_pinned
            number = slot * c.slot_us // CARRIERS[other].slot_us + k
            work = sum(self.planned.get((other, s, number), self.guarantee[other])
                       for s in range(self.site.sectors)
                       if (other, s, number) != (name, sector, slot))
            free = pinned if other == self.short else 0
            if (other, number) == (name, slot):
                own_pinned = max(0, free - work)
            return max(0, work - free)

        best = math.inf
        for size, inside in self.periods[name, slot % (self.cycle // c.slot_us)]:
            for job in inside:
                if job not in needs:           # the same job is part of many periods
                    needs[job] = need(*job)
                size -= needs[job]
            best = min(best, size)
        return max(0, best) + own_pinned


class Cell:
    """One carrier in one sector: its flows, its grants and its blocks in the air."""

    def __init__(self, site, name, sector):
        """Create the two flows of a carrier. An unused place gets a flow without traffic."""
        self.name, self.sector, self.radio = name, sector, CARRIERS[name]
        # Flow counts load as a share of the mid-band carrier
        self.flows = [Flow(load * self.radio.rb / CARRIER_RB) for load in site.loads(name)]
        # In sector 0, mid-band uses the same random traffic as mrss_sim.py
        tag = "" if (name, sector) == ("mid", 0) else f"{name}-{sector}-"
        self.traffic = [random.Random(f"{site.seed}-{tag}traffic-{r}") for r in ("5G", "6G")]
        self.channel = random.Random(f"{site.seed}-{tag}channel")
        self.grants = {s: list(self.radio.fixed) for s in range(GRANT_DELAY)}
        self.in_air = {}
        # What arbitrate() needs: the policy and a test whether a split fits
        self.policy = SimpleNamespace(fixed5=self.radio.fixed[0], fixed6=self.radio.fixed[1],
                                      weight6=self.radio.weight6)
        self.slot_type = Slot(carrier=self.radio.rb)
        self.slots = 0


class Budget:
    """Tells arbitrate() whether a split fits the budget from the planner.

    It takes the place of the class Limits in mrss_sim.py, so that both simulators use the
    same arbitrator.
    """

    def __init__(self, cell, planner, pieces):
        """pieces is the largest amount of work for this carrier in this slot."""
        self.cfg, self.cell, self.planner, self.pieces = cell.policy, cell, planner, pieces

    def work(self, rb):
        """Pieces for a split. Each RAT is rounded up, as a piece serves one RAT only."""
        return sum(self.planner.pieces(self.cell.name, n) for n in rb)

    def fit(self, rb, slot):
        """True if the split fits the carrier and the budget."""
        return sum(rb) <= slot.carrier and self.work(rb) <= self.pieces


def groups_of(site, names):
    """Core groups of a site, as (number of cores, set of carriers).

    One shared pool, one pool per carrier, or a shared pool with some cores pinned to the
    carrier with the shortest slot. Pinned cores come first, so that they are used first.
    """
    if site.split:
        counts = [int(n) for n in site.split.split("+")]
        if len(counts) != len(names) or site.pinned:
            raise ValueError("split needs one number per carrier, and no pinned cores")
        return [(count, {name}) for count, name in zip(counts, names)]
    if not 0 <= site.pinned < site.cores:
        raise ValueError("pinned must be at least 0 and below cores")
    everyone = (site.cores - site.pinned, set(names))
    if not site.pinned:
        return [everyone]
    return [(site.pinned, {min(names, key=lambda n: CARRIERS[n].slot_us)}), everyone]


def simulate(site, arrivals=None):
    """Run one simulation and return a dict of results.

    Why ticks of 125 us: this is the shortest slot, so every slot of every carrier starts at
    a tick. The DSP pool works with exact times in between.
    How: at each tick, the pool first finishes its work up to this time. Then each carrier
    whose slot starts here does the same steps as in mrss_sim.py: read HARQ results, add
    traffic, send, and decide the slot after the next one. The DSP work of a slot starts
    when the slot has been received completely.

    arrivals: optional {(carrier, slot): (blocks, blocks)} that replaces random traffic.
    """
    names = site.carriers.split(",")
    if not names[0] or set(names) - set(CARRIERS) or len(set(names)) != len(names):
        raise ValueError(f"carriers must be a list of {', '.join(CARRIERS)}")
    if site.sectors < 1 or not 0 <= site.warmup_ms < site.time_ms:
        raise ValueError("sectors must be at least 1, and warmup_ms shorter than time_ms")
    if site.piece_us <= 0 or site.switch_us < 0 or not 0 <= site.headroom < 1:
        raise ValueError("piece_us must be above 0, switch_us at least 0, headroom 0 to 1")
    groups = groups_of(site, names)
    planner = Planner(site, names, groups)
    pool = Pool(groups, site.piece_us, site.switch_us)
    cells = [Cell(site, name, sector) for name in names for sector in range(site.sectors)]
    ticks, start_us = int(site.time_ms * 1000 / TICK_US), site.warmup_ms * 1000
    before = None                              # pool counters at the end of the warm-up

    for tick in range(ticks):
        now = tick * TICK_US
        counted = now >= start_us
        pool.run(now)
        if counted and before is None:
            before = pool.busy_us, pool.switches
        # The first sector gets the best choice of free capacity, so the order changes
        turn = tick % len(cells)
        for cell in cells[turn:] + cells[:turn]:
            c = cell.radio
            if now % c.slot_us:
                continue
            slot = now // c.slot_us
            # 1. HARQ results
            for f, block, job in cell.in_air.pop(slot, ()):
                flow = cell.flows[f]
                missed = job.late or job.waiting or job.running
                error = missed or cell.channel.random() < (
                    site.bler * site.harq_gain ** (block.tx - 1))
                if error and block.tx < site.max_tx:
                    flow.retx.append(block)
                elif error:
                    flow.lost += block.rb
                else:
                    flow.delivered += block.rb
                    flow.stat["delivered"] += block.rb * counted
                    if counted:
                        for arrived, n in block.parts:
                            flow.latency[slot - arrived] = flow.latency.get(slot - arrived, 0) + n
            # The jobs of slot - 2 are finished or given up, so they can be counted now
            for f, job in cell.in_air.pop(("jobs", slot), ()):
                cell.flows[f].stat["late"] += bool(job.late or job.waiting or job.running) * counted
            cell.slots += counted
            # 2. New traffic
            for f, flow in enumerate(cell.flows):
                if arrivals is not None:
                    n = arrivals.get((cell.name, slot), (0, 0))[f]
                    if n:
                        flow.add(slot, n, counted)
                elif flow.load:
                    flow.arrive(slot, cell.traffic[f], site.burst, counted)
            # 3. Send, and give the work to the DSP pool at the end of the slot
            rb, release = cell.grants.pop(slot), now + c.slot_us
            for f, flow in enumerate(cell.flows):
                sent = flow.send(rb[f] - c.fixed[f], site.tb_rb)
                blocks = sum(b.rb for b in sent) + c.fixed[f]
                if not blocks:
                    continue
                job = Job(release + c.window_us, (cell.name, c.rats[f]), cell.name,
                          planner.pieces(cell.name, blocks))
                pool.add(release, job)
                cell.in_air.setdefault(("jobs", slot + FEEDBACK_DELAY), []).append((f, job))
                for block in sent:
                    block.tx += 1
                    cell.in_air.setdefault(slot + FEEDBACK_DELAY, []).append((f, block, job))
            # 4. Decide a later slot from the demand known now
            target = slot + GRANT_DELAY
            need, prio = [], []
            for f, flow in enumerate(cell.flows):
                coming = sum(g[f] - c.fixed[f] for g in cell.grants.values())
                need.append(max(0, flow.retx_rb() + flow.queued - coming))
                prio.append(max(0, flow.retx_rb() - coming))
            budget = Budget(cell, planner, planner.budget(cell.name, cell.sector, target))
            split = arbitrate(need, prio, budget, slot % 2, cell.slot_type)
            cell.grants[target] = split
            planner.planned[cell.name, cell.sector, target] = budget.work(split)
            planner.planned.pop((cell.name, cell.sector, slot - 2 * planner.cycle // c.slot_us
                                 - 4), None)     # old entries are not needed any more
    pool.run(ticks * TICK_US)
    return summary(site, cells, pool, groups, before, ticks * TICK_US - start_us)


def summary(site, cells, pool, groups, before, time_us):
    """Turn the counters of a run into results, added up over the sectors.

    Results are named after the carrier and the RAT, for example p99_mid_5g_ms. All carrier
    types are always present, so that every row of a CSV file has the same columns.
    """
    result = {f.name: getattr(site, f.name) for f in fields(site)}
    for name, radio in CARRIERS.items():
        for f, rat in enumerate(radio.rats):
            if rat is None:
                continue
            flows = [cell.flows[f] for cell in cells if cell.name == name]
            slots = sum(cell.slots for cell in cells if cell.name == name)
            latency = {}
            for flow in flows:
                for delay, n in flow.latency.items():
                    latency[delay] = latency.get(delay, 0) + n
            gbps = INFO_BITS_PER_RB * radio.bits / (time_us * 1000)
            key = f"{name}_{rat.lower()}"
            result.update({
                f"offered_{key}_gbps": sum(x.stat["offered"] for x in flows) * gbps,
                f"goodput_{key}_gbps": sum(x.stat["delivered"] for x in flows) * gbps,
                f"mean_{key}_ms": radio.slot_us / 1000 * sum(k * n for k, n in latency.items())
                                  / max(1, sum(latency.values())),
                f"p99_{key}_ms": radio.slot_us / 1000 * percentile(latency, 0.99)
                                 if latency else 0.0,
                f"late_{key}": sum(x.stat["late"] for x in flows) / max(1, slots),
                f"balance_{key}": sum(
                    x.offered - x.delivered - x.lost - x.queued - x.retx_rb() for x in flows)
                    - sum(b.rb for cell in cells if cell.name == name
                          for when, items in cell.in_air.items() if not isinstance(when, tuple)
                          for g, b, _ in items if g == f),
            })
    cores = sum(count for count, _ in groups)
    result["total_cores"] = cores
    result["core_use"] = (pool.busy_us - before[0]) / (cores * time_us)
    result["peak_cores"] = pool.peak
    result["switches_per_ms"] = (pool.switches - before[1]) / (time_us / 1000)
    return result


# --- Experiments ---------------------------------------------------------------

def experiments(base):
    """The experiments of README section 11.4, as {name: (title, columns that vary, runs)}."""
    def pools(sizes, split, site):
        """The same site with separate pools first, then with shared pools of several sizes."""
        return [replace(site, split=split)] + [replace(site, cores=n) for n in sizes]

    full = replace(base, carriers="mid,new,lte", sectors=3, time_ms=base.time_ms / 2)
    return {
        "pool": ("Separate or shared pool for mid-band and the new band, one sector",
                 ("split", "total_cores"), pools((48, 44, 40, 38, 36, 32), "11+37", base)),
        "piece": ("Longest piece of work, with 2 us lost per switch",
                  ("piece_us", "headroom", "cores"),
                  [replace(base, switch_us=2.0, piece_us=p, headroom=h, cores=c)
                   for p, h, c in ((2.0, 0.0625, 40), (4.0, 0.125, 43), (8.0, 0.25, 50),
                                   (16.0, 0.5, 50), (16.0, 0.5, 74))]),
        "switch": ("Time lost when a core changes its program", ("cores", "headroom", "switch_us"),
                   [replace(base, piece_us=4.0, cores=c, headroom=h, switch_us=u)
                    for c, h, u in ((40, 0.0, 0.0), (40, 0.0, 2.0), (43, 0.125, 2.0),
                                    (50, 0.25, 5.0), (60, 0.375, 10.0))]),
        "pinned": ("Cores pinned to the new band, 5 us lost per switch",
                   ("cores", "pinned", "headroom"),
                   [replace(base, piece_us=4.0, switch_us=5.0, cores=c, pinned=n, headroom=0.25)
                    for c, n in ((50, 0), (44, 0), (44, 15), (44, 25), (44, 30))]),
        "site": ("Three sectors with LTE, mid-band and the new band", ("split", "total_cores"),
                 pools((142, 125, 115, 110, 100), "29+111+2", full)),
    }


def run_many(sites, seeds):
    """Run every site with several seeds and average the numeric results.

    A row is marked as overload if a RAT delivers less than 98% of its traffic.
    """
    jobs = [replace(s, seed=s.seed + i) for s in sites for i in range(seeds)]
    workers = max(1, min(len(jobs), (os.cpu_count() or 2) - 1))    # leave one CPU free
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(simulate, jobs))
    rows = []
    for i, site in enumerate(sites):
        group = done[i * seeds:(i + 1) * seeds]
        row = {k: sum(g[k] for g in group) / seeds if isinstance(v, (int, float)) else v
               for k, v in group[0].items()}
        row.update({f.name: getattr(site, f.name) for f in fields(site)},
                   total_cores=group[0]["total_cores"])            # exact settings
        row["overload"] = any(row[k.replace("offered", "goodput")] < 0.98 * v
                              for k, v in row.items() if k.startswith("offered"))
        rows.append(row)
    return rows


def print_table(title, keys, rows):
    """Print results as a Markdown table, with columns for the carriers that are used."""
    show = []
    for name in rows[0]["carriers"].split(","):
        for rat in filter(None, CARRIERS[name].rats):
            key, label = f"{name}_{rat.lower()}", rat if name == rat.lower() else f"{name} {rat}"
            show += [(f"p99_{key}_ms", f"{label} p99 ms", ".2f"),
                     (f"late_{key}", f"{label} late", ".2%")]
    show += [("core_use", "core use", ".1%"), ("switches_per_ms", "switches/ms", ".0f")]
    print(f"\n{title}\n")
    print("| " + " | ".join([*keys, *(label for _, label, _ in show), "overload"]) + " |")
    print("|" + " ---: |" * (len(keys) + len(show) + 1))
    for row in rows:
        cells = [str(row[k]) or "shared" for k in keys] + [format(row[k], f) for k, _, f in show]
        print("| " + " | ".join([*cells, "yes" if row["overload"] else "no"]) + " |")


def main():
    """Command line: read the settings, run one site or experiments, show the results."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for f in fields(Site):
        parser.add_argument(f"--{f.name}", type=type(f.default), default=f.default)
    parser.add_argument("--experiment", choices=[*experiments(Site()), "all"])
    parser.add_argument("--seeds", type=int, default=3, help="runs to average")
    parser.add_argument("--csv", help="write all results to this file")
    args = parser.parse_args()
    base = Site(**{f.name: getattr(args, f.name) for f in fields(Site)})
    plans = experiments(base)
    if args.experiment is None:
        plans = {"single": ("Single configuration", ("carriers", "sectors", "total_cores"), [base])}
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
