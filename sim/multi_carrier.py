#!/usr/bin/env python3
"""Simulator for several carriers with different slot lengths on one DSP pool.

mrss_sim.py follows one carrier and counts whole cores per slot. This module adds the
question of time: a 125 us slot and a 500 us slot need the same cores at different moments.
It follows every piece of DSP work in microseconds and reuses the arbitrator, the queues,
HARQ and the TDD rules from mrss_sim.py. Each carrier can have its own TDD pattern.
Needs only standard Python (3.11 or later). See README.md, sections 11.4 to 11.9, 11.12
and 11.14.

  python3 sim/multi_carrier.py                               # mid-band and new 6G band
  python3 sim/multi_carrier.py --cores 40 --piece_us 16      # change settings
  python3 sim/multi_carrier.py --carriers mid,new,lte --sectors 3 --cores 130
  python3 sim/multi_carrier.py --split 11+37                 # a separate pool per carrier
  python3 sim/multi_carrier.py --tdd_mid DDDSU --tdd_new DDDSU   # downlink and uplink
  python3 sim/multi_carrier.py --ca fast --mid5 0.7 --mid6 0.5 --new 0.5   # carrier aggregation
  python3 sim/multi_carrier.py --mhz6 200 --mid5 0.6 --mid6 0.9     # 6G on 200 MHz mid-band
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
from functools import partial
from types import SimpleNamespace

from mrss_sim import (CARRIER_RB, CORES_PER_RB, FEEDBACK_DELAY, INFO_BITS_PER_RB, WINDOW_US,
                      Config, Flow, arbitrate, arbitrate_beams, device_flows,
                      frame, own_blocks, percentile)
from mrss_sim import _largest as largest
from models.beams import sharing_levels
from models.control import Control, used_symbols
from models.control import check as check_control
from models.uplink_power import Uplink

TICK_US = 125                                  # shortest slot, all others are multiples of it
WINDOW_SHARE = 32 / 125                        # part of a slot in which its DSP work must be done
CA_WAIT = 4                                    # mid-band slots that 6G data waits for the new band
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
    freq_ghz: float = 3.5      # only used for the uplink power limit
    ports: int = 64            # antenna ports, for the uplink power limit and beams

    @property
    def window_us(self):
        """Time in which the DSP work of one slot must be finished."""
        return self.slot_us * WINDOW_SHARE


# LTE has 4 streams and 2 layers instead of 8 and 4: 1.094 MFLOP for 100 blocks (section 5)
CARRIERS = {
    "mid": Carrier(500, CARRIER_RB, ("5G", "6G"), (8, 4), 0.5),
    "new": Carrier(125, 264, (None, "6G"), (0, 4), 1.0, freq_ghz=7.0, ports=256),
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
    tdd_mid: str = ""          # slot pattern of mid-band such as DDDSU, empty for one direction
    tdd_new: str = ""          # slot pattern of the new band, in its own shorter slots
    mid5_ul: float = 0.4       # uplink loads, as a share of the uplink slots. With a pattern,
    mid6_ul: float = 0.4       # the loads above are shares of the downlink
    new_ul: float = 0.8
    ul_prep: int = 2           # slots a device needs between the grant and sending
    dl_cost: float = 1.0       # DSP work of a downlink block, relative to uplink
    ul_power: float = 0.0      # transmit power of a device in dBm, such as 23. 0: no limit
    cell_m: float = 300        # cell radius in meters, only used with ul_power or nb_load
    ul_quality: float = 0.25   # a device gets no more blocks if they carry less than this
    beams: int = 1             # devices that can share a block: 1, 2 or 4. Not for LTE
    beam_db: float = 25        # how much weaker a device receives the beam of another one
    nb_load: float = 0.0       # load of the neighbor cells, 0 to 1. Not for LTE
    nb_share6: float = 0.5     # 6G share of the carrier in the neighbor cells
    nb_same_db: float = 3.0    # suppression of interference from the same RAT
    ctrl5: int = 0             # control symbols of 5G in each downlink slot, 0 to 3
    ctrl6: int = 0             # control symbols of 6G. 0: not modelled. Not for LTE
    ctrl_overlap: float = 0.0  # part of the shorter region that both RATs use, 0 to 1
    ctrl_cce: float = 4.0      # mean size of a control message, in elements (CCE)
    ca: str = ""               # Carrier Aggregation of 6G: overflow or fast, empty for none
    ca_reach: float = 1.0      # part of the mid-band 6G traffic that can use the new band too
    ca_feedback: str = "new"   # carrier of the HARQ feedback for moved data: new or mid
    mhz6: float = 100          # width of the 6G carrier on the mid-band. 5G shares 100 MHz of it
    dir_switch: int = 0        # 1: a core also loses switch_us between downlink and uplink
    burst: float = 40          # mean size of one arrival, in resource blocks
    bler: float = 0.1          # error rate of the first transmission
    harq_gain: float = 0.1     # error rate multiplier for each retransmission
    max_tx: int = 4            # transmissions before a block is lost
    tb_rb: int = 32            # largest transport block, in resource blocks
    time_ms: float = 2000      # simulated time
    warmup_ms: float = 100     # time left out of the statistics
    seed: int = 1

    def loads(self, name):
        """Loads of a carrier type: the two RAT places, then the same for uplink."""
        return {"mid": (self.mid5, self.mid6, self.mid5_ul, self.mid6_ul),
                "new": (0.0, self.new, 0.0, self.new_ul), "lte": (self.lte, 0.0, 0.0, 0.0)}[name]

    def tdd(self, name):
        """TDD pattern of a carrier type. LTE uses separate frequencies and has none."""
        return {"mid": self.tdd_mid, "new": self.tdd_new, "lte": ""}[name]


class Frame:
    """Slot types and DSP time windows of one carrier.

    Why: with TDD, the DSP work of a slot has a different place in time. Downlink signals must
    be ready before the slot starts. Uplink signals can only be processed after they have been
    received. A carrier without a pattern has one direction and is treated like uplink.
    How: frame() of mrss_sim.py gives the slot types and says when each slot is decided. Here
    only the size of the carrier is adapted and the time windows are added.
    """

    def __init__(self, site, name):
        """Read the pattern of a carrier type."""
        self.radio, self.tdd = CARRIERS[name], site.tdd(name)
        # Control symbols of the two RAT places. A place that is not used has none.
        self.regions = tuple(n if rat and name != "lte" else 0
                             for n, rat in zip((site.ctrl5, site.ctrl6), self.radio.rats))
        cfg, rb = Config(tdd=self.tdd, ul_prep=site.ul_prep, dl_cost=site.dl_cost), self.radio.rb
        self.only6 = own_blocks(site.mhz6) if name == "mid" else 0   # blocks without 5G
        self.empty, self.plan = frame(cfg, rb)             # slots without control regions
        self.slots, _ = frame(cfg, rb, used_symbols(self.regions, site.ctrl_overlap), self.only6,
                              self.regions[1])
        self.length_us = len(self.slots) * self.radio.slot_us

    def kind(self, slot):
        """Direction and size of a slot. The pattern repeats."""
        return self.slots[slot % len(self.slots)]

    def before(self, slot):
        """True if the DSP work comes before the slot, which is the case for downlink."""
        return bool(self.tdd) and not self.kind(slot).uplink

    def window(self, slot):
        """Start and deadline of the DSP work of a slot, in microseconds."""
        c = self.radio
        if self.before(slot):
            return slot * c.slot_us - c.window_us, slot * c.slot_us
        return (slot + 1) * c.slot_us, (slot + 1) * c.slot_us + c.window_us


class Linked(int):
    """Arrival slot of data whose device can use both 6G carriers.

    It works like any other slot number. The type is the mark that stays with the data in the
    queues and HARQ blocks, so that moved data still counts for its mid-band device at the end.
    """

    __slots__ = ()


class Job:
    """DSP work of one RAT in one slot of one carrier, cut into equal pieces.

    Why pieces: a job uses many cores at once, and a core can only take urgent work of
    another carrier after it has finished its current piece.
    waiting counts pieces that have not started, running those that are on a core.
    """
    __slots__ = ("deadline", "program", "carrier", "waiting", "running", "late")

    def __init__(self, deadline, program, carrier, pieces):
        """Create a job. program says which code a core needs: carrier, RAT and direction."""
        self.deadline, self.program, self.carrier = deadline, program, carrier
        self.waiting, self.running, self.late = pieces, 0, False

    def missed(self):
        """True if the work was not finished. Valid after the deadline."""
        return bool(self.late or self.waiting or self.running)


class Pool:
    """DSP cores that work on jobs, the one with the earliest deadline first.

    Why earliest deadline first: a 125 us slot must be done after 32 us, a 500 us slot has
    128 us. The short job goes first, and the long one uses the time in between.
    How: equal cores are not followed one by one. The pool only counts free cores per group
    and per loaded program, which makes the simulation fast. A group is a number of cores
    together with the carriers they may serve.
    """

    slack = 0.0                # extra time for radio work, as a part of the slot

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
            times = self._events()
            if not times or min(times) > until:
                break
            self.now = min(times)
            self._finish()
            while self.coming and self.coming[0][0] <= self.now + 1e-9:
                _, order, job = heapq.heappop(self.coming)
                heapq.heappush(self.ready, (self._rank(job), order, job))
            self._start()
        self.now = until

    def _events(self):
        """Times of the next events, one for each kind."""
        return [heap[0][0] for heap in (self.coming, self.busy) if heap]

    def _finish(self):
        """Free the cores whose piece ends now."""
        while self.busy and self.busy[0][0] <= self.now + 1e-9:
            _, _, group, count, job = heapq.heappop(self.busy)
            self.free[group][job.program] = self.free[group].get(job.program, 0) + count
            self.used -= count
            job.running -= count

    def _rank(self, job):
        """Place of a job in the queue. The smallest value goes first."""
        return job.deadline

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
    later can therefore use what the others left free. With TDD, the periods and guarantees
    follow the slot types, and the plan repeats when all patterns start again together.
    """

    def __init__(self, site, names, groups):
        """Prepare the periods for each carrier, then find the guarantees."""
        self.site, self.names = site, names
        self.groups = groups
        self.frames = {n: Frame(site, n) for n in names}
        self.short = min(names, key=lambda n: CARRIERS[n].slot_us)
        self.planned = {}                      # (carrier, sector, slot) -> pieces
        self.reach = max(CARRIERS[n].slot_us for n in names)     # how far periods look around
        self.cycle = math.lcm(*(f.length_us for f in self.frames.values()))
        self.periods = {(n, k): self._periods(n, k) for n in names
                        for k in range(self.cycle // CARRIERS[n].slot_us)}
        # The largest equal share of a full slot that all carriers can have at the same time
        self.guarantee = {}
        self._share_fits(largest(100, self._share_fits))
        for n in names:
            for kind, pieces in self.guarantee[n].items():
                if pieces < sum(self.pieces(n, b, kind) for b in CARRIERS[n].fixed):
                    raise ValueError("fixed signals do not fit the DSP pool")

    def _share_fits(self, percent):
        """Set the guarantees to a percentage of full slots, and test whether all slots fit."""
        self.guarantee = {n: {t: self.pieces(n, t.carrier * percent / 100, t) for t in f.slots}
                          for n, f in self.frames.items()}
        return all(self.budget(n, 0, k) >= self.guarantee[n][self.frames[n].kind(k)]
                   for n, k in self.periods)

    def pieces(self, name, blocks, kind):
        """Pieces of work for a number of blocks in a slot of the given type."""
        return math.ceil(blocks * WORK_US * CARRIERS[name].cost * kind.core / self.site.piece_us
                         - 1e-9)

    def _periods(self, name, slot):
        """Periods that limit the job of a slot.

        Each period begins with the release of a job and ends with a deadline, and contains
        the whole new job. Returns a list of (pieces that fit, jobs inside), where a job is
        (carrier, slot number relative to the other carrier's slot at the same time).
        """
        begin, end = self.frames[name].window(slot)
        # Pinned cores come first in the list and are counted in budget()
        cores, served = next(g for g in reversed(self.groups) if name in g[1])
        jobs = []                              # (release, deadline, carrier, relative slot)
        for other in served:
            length = CARRIERS[other].slot_us
            first, around = slot * CARRIERS[name].slot_us // length, self.reach // length + 3
            jobs += [(*self.frames[other].window(first + k), other, k)
                     for k in range(-around, 2 * around)]
        result = []
        for a in {j[0] for j in jobs if begin - self.reach < j[0] <= begin}:
            for b in {j[1] for j in jobs if end <= j[1] < end + self.reach}:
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
        the common cores. Pinned cores that are idle do not help the other carriers. They
        need the headroom only if they lose time between downlink and uplink.
        """
        c = CARRIERS[name]
        pinned = self._room(self.site.pinned, CARRIERS[self.short].window_us)
        if self.site.dir_switch and self.frames[self.short].tdd:
            pinned = int(pinned * (1 - self.site.headroom) + 1e-9)
        needs = {}                             # (carrier, relative slot) -> common pieces
        own_pinned = 0                         # pinned pieces left for the slot itself

        def need(other, k):
            """Pieces that all sectors need from the common cores in one slot of a carrier."""
            nonlocal own_pinned
            number = slot * c.slot_us // CARRIERS[other].slot_us + k
            unknown = self.guarantee[other][self.frames[other].kind(number)]
            work = sum(self.planned.get((other, s, number), unknown)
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
    """One carrier in one sector: its flows, its grants and its blocks in the air.

    The methods are the steps of a slot, in the same order as in mrss_sim.py.
    """

    def __init__(self, site, name, sector, planner, pool):
        """Create the flows of a carrier: two RAT places, and two more for uplink with TDD.

        An unused place gets a flow without traffic. The first slots come too early for a
        decision and only carry the fixed signals.
        """
        self.site, self.name, self.sector = site, name, sector
        self.planner, self.pool = planner, pool
        self.radio, self.frame = CARRIERS[name], planner.frames[name]
        slots, plan = self.frame.slots, self.frame.plan
        # Traffic is a share of the blocks that its direction has in an average slot.
        # Flow counts the load as a share of the mid-band carrier.
        empty = self.frame.empty
        share = [sum(t.carrier for t in empty if t.uplink == up) / len(empty) / CARRIER_RB
                 for up in (False, True)]
        self.flows = [Flow(load * share[i // 2]) for i, load in enumerate(site.loads(name))]
        if not self.frame.tdd:
            del self.flows[2:]
        # In sector 0, mid-band uses the same random traffic as mrss_sim.py
        tag = "" if (name, sector) == ("mid", 0) else f"{name}-{sector}-"
        uplink = None
        if site.ul_power:
            uplink = Uplink(site.ul_power, site.cell_m, site.ul_quality, self.radio.freq_ghz,
                            15000 / self.radio.slot_us, self.radio.ports)
        if name != "lte":
            self.flows = device_flows(self.flows, site, site.loads(name), uplink, tag,
                                      self.radio.freq_ghz, self.radio.ports)
        for flow in self.flows:
            flow.widest += self.frame.only6
        self.levels = sharing_levels(site.beams if name != "lte" else 1)
        self.shared = {}                       # slots with their sharing of blocks
        self.control = Control(slots, plan, self.radio.rb, self.frame.regions, site.ctrl_overlap,
                               site.ctrl_cce, self.frame.only6
                               ) if any(self.frame.regions) else None
        self.messages = {}                     # slot -> control messages per RAT
        self.traffic = [random.Random(f"{site.seed}-{tag}traffic-{r}")
                        for r in ("5G", "6G", "5G-UL", "6G-UL")]
        self.channel = random.Random(f"{site.seed}-{tag}channel")
        # What arbitrate() needs: the policy and a test whether a split fits
        self.policy = SimpleNamespace(fixed5=self.radio.fixed[0], fixed6=self.radio.fixed[1],
                                      weight6=self.radio.weight6)
        self.in_air = {}                       # slot of the feedback -> (flow, block, job, sent in)
        self.done = {}                         # slot after the work -> (flow, job)
        self.ready = {}                        # downlink slot -> jobs that prepare it
        self.partner = None                    # the other 6G carrier of this sector, with CA
        self.reach = random.Random(f"{site.seed}-{tag}reach")
        self.moved = [0, 0]                    # 6G data moved to the new band: all, counted
        self.counted = [0, 0]                  # counted slots per direction
        self.grants = {}
        decided = {i + lead for i in range(2 * len(plan)) for lead in plan[i % len(plan)]}
        for slot in range(max(map(max, filter(None, plan)))):
            if slot not in decided:
                self._grant(slot, list(self.radio.fixed))

    def feedback(self, slot, counted):
        """Step 1: read HARQ results, and the buffer reports of an uplink slot."""
        for f, block, job, sent_in in self.in_air.pop(slot, ()):
            flow = self.flows[f]
            error = job.missed() or self.channel.random() < (
                self.site.bler * self.site.harq_gain ** (block.tx - 1))
            if error and block.tx < self.site.max_tx:
                flow.retx.append(block)
            elif error:
                flow.lost += block.data
            else:
                flow.delivered += block.data
                for arrived, n in block.parts if counted else ():
                    # The data is decoded here, even if the feedback comes later
                    delay, owner = sent_in + FEEDBACK_DELAY - arrived, flow
                    if self.takes_over and isinstance(arrived, Linked):
                        # Moved data counts for its mid-band device, in mid-band slots
                        owner = self.partner.flows[1]
                        delay *= self.radio.slot_us / self.partner.radio.slot_us
                    owner.stat["delivered"] += n
                    owner.latency[delay] = owner.latency.get(delay, 0) + n
        for f, job in self.done.pop(slot, ()):
            self.flows[f].stat["late"] += job.missed() * counted
        if slot and self.frame.kind(slot - 1).uplink:
            for flow in self.flows[2:]:
                flow.report(slot - 1)

    def arrive(self, slot, counted, arrivals):
        """Step 2: add new traffic, random or from the given arrivals."""
        for f, flow in enumerate(self.flows):
            if arrivals is None:
                if flow.load:
                    flow.arrive(slot, self.traffic[f], self.site.burst, counted)
            elif sum(arrivals.get((self.name, slot), ())[f:f + 1]):
                flow.add(slot, arrivals[self.name, slot][f], counted)
        if self.partner and not self.takes_over:           # which new data can be moved?
            for burst in reversed(self.flows[1].queue):
                if burst[0] != slot:
                    break
                if self.reach.random() < self.site.ca_reach:
                    burst[0] = Linked(slot)

    @property
    def takes_over(self):
        """True for the new band if it takes data from the mid-band."""
        return self.partner is not None and self.name == "new"

    def move(self, slot, counted):
        """Carrier Aggregation: take waiting 6G downlink data from the mid-band.

        Why: the scheduler of a 6G device can choose the carrier for each part of its data. Once
        a part is sent, its retransmissions stay on the same carrier, as in 5G.
        How: this runs before the new band decides a slot. The room is what the slot and the
        DSP plan allow, without the data that waits here already. So devices that only have the
        new band go first. Data comes from the end of the mid-band queue, because the front is
        already granted there. With "fast", all data that is not granted may move. With
        "overflow", only what the mid-band cannot send in one more slot.
        """
        home, here, plan = self.partner, self.flows[1], self.frame.plan
        room = -max(0, here.backlog() - self._granted(1))
        for ahead in plan[slot % len(plan)]:
            kind = self.frame.kind(slot + ahead)
            if not kind.uplink:
                per_block = WORK_US * self.radio.cost * kind.core / self.site.piece_us
                budget = self.planner.budget(self.name, self.sector, slot + ahead)
                room += min(kind.carrier - sum(self.radio.fixed), int(budget / per_block))
        source = home.flows[1]
        waiting = source.backlog() - home._granted(1)
        room = min(room, waiting, source.queued)
        if self.site.ca == "overflow":
            others = max(0, home.flows[0].backlog() - home._granted(0))
            shared = max(0, home.radio.rb - sum(home.radio.fixed) - others)
            room = min(room, waiting - home.frame.only6 - shared)
        scale = home.radio.slot_us // self.radio.slot_us
        kept = []
        while room > 0 and source.queue:
            burst = source.queue.pop()
            if isinstance(burst[0], Linked):
                n = min(room, burst[1])
                burst[1] -= n
                room -= n
                source.queued -= n
                home.moved[0] += n
                home.moved[1] += n * counted
                here.add(slot, n, False)
                here.queue[-1][0] = Linked(burst[0] * scale)
            if burst[1]:
                kept.append(burst)
        source.queue.extend(reversed(kept))

    def _yield(self, slot, need, prio, kind):
        """6G blocks that the mid-band does not ask for, because the data can still move.

        Why: the arbitrator would otherwise keep the guaranteed 6G share for data that the new
        band can take, while 5G has to wait.
        How: only if both RATs need more than the slot has. New 6G data that can use both
        carriers then gives way to 5G for CA_WAIT slots. If the new band has not taken it by
        then, it asks for its share like all other data.
        """
        more = max(0, need[1] - kind.only6)                # 6G data for the shared blocks
        lack = need[0] + more - (kind.carrier - kind.only6 - sum(self.radio.fixed))
        if lack <= 0:
            return 0
        young = 0
        for burst in reversed(self.flows[1].queue):
            if burst[0] <= slot - CA_WAIT:
                break
            young += burst[1] * isinstance(burst[0], Linked)
        # Weak devices have parts of blocks waiting, but the arbitrator splits whole blocks
        return min(int(young), lack, more, need[1] - prio[1])

    def _granted(self, r):
        """Downlink data blocks of a RAT in all slots that are decided but not sent yet."""
        return sum(g[r] - self.radio.fixed[r] for t, g in self.grants.items()
                   if not self.frame.kind(t).uplink)

    def _mid_feedback(self, slot):
        """Slot in which the result of a downlink slot is known if it is sent on the mid-band.

        The device sends it in the first mid-band slot that starts after the data was received,
        and with TDD this must be an uplink slot. One such slot then reports many short slots.
        """
        home = self.partner.frame
        length = home.radio.slot_us // self.radio.slot_us
        report = -(-(slot + 1) // length)                  # rounded up
        while home.tdd and not home.kind(report).uplink:
            report += 1
        return (report + 1) * length

    def send(self, slot, counted):
        """Step 3: send the slot with the split that was decided earlier.

        The DSP work of downlink was already done before the slot. Uplink work is given to
        the pool here, and starts when the slot has been received.
        """
        rb, before = self.grants.pop(slot), self.frame.before(slot)
        kind = self.shared.pop(slot, self.frame.kind(slot))
        jobs = self.ready.pop(slot, {})
        self.messages.pop(slot - 1, None)
        known_at = slot + FEEDBACK_DELAY
        while before and not self.frame.kind(known_at - 1).uplink:
            known_at += 1                      # the device reports in the next uplink slot
        self.counted[kind.uplink] += counted
        late_feedback = self.takes_over and self.site.ca_feedback == "mid"
        for r in (0, 1):
            f = 2 * kind.uplink + r
            flow = self.flows[f]
            flow.sharing = kind.sharing
            if self.control:
                flow.messages = self.messages.get(slot, (0, 0))[r]
            sent = flow.send(rb[r] - self.radio.fixed[r], self.site.tb_rb)
            blocks = flow.dsp_blocks(sent) + self.radio.fixed[r]
            flow.stat["sent"] += sum(b.rb for b in sent) * counted
            if len(self.levels) > 1:
                flow.stat["blocks"] += flow.width * counted
            if not blocks:
                continue
            job = jobs[r] if before else self._work(slot, r, blocks)
            self.done.setdefault(slot + FEEDBACK_DELAY, []).append((f, job))
            for block in sent:
                block.tx += 1
                flow.stat["first"] += block.rb * counted * (block.tx == 1)
                flow.stat["data"] += block.data * counted * (block.tx == 1)
                known = known_at
                if (late_feedback and f == 1
                        and any(isinstance(arrived, Linked) for arrived, _ in block.parts)):
                    known = max(known_at, self._mid_feedback(slot))
                self.in_air.setdefault(known, []).append((f, block, job, slot))

    def _allow(self, target, uplink, ahead, devices):
        """Take control messages for a slot, and remember them until it is sent."""
        self.messages[target] = self.control.assign(
            target, uplink, ahead, devices,
            lambda up: [f.waiting_devices(up) for f in self.flows[2 * up:2 * up + 2]])
        return self.messages[target]

    def decide(self, slot):
        """Step 4: decide later slots from the demand that is known now."""
        plan = self.frame.plan
        for ahead in plan[slot % len(plan)]:
            target, kind = slot + ahead, self.frame.kind(slot + ahead)
            budget = Budget(self, self.planner.budget(self.name, self.sector, target))
            if len(self.levels) > 1:
                coming = [[(g[r] - self.radio.fixed[r],
                            self.shared[t].sharing if t in self.shared else (1, 1.0),
                            self.messages[t][r] if t in self.messages else None)
                           for t, g in sorted(self.grants.items())
                           if self.frame.kind(t).uplink == kind.uplink] for r in (0, 1)]
                flows = self.flows[2 * kind.uplink:2 * kind.uplink + 2]
                allow = None
                if self.control:
                    allow = partial(self._allow, target, kind.uplink, ahead)
                split, kind = arbitrate_beams(flows, coming, budget, slot % 2, kind, self.levels,
                                              allow)
                self.shared[target] = kind
                self._plan(target, split, budget, kind)
                continue
            pair = self.flows[2 * kind.uplink:2 * kind.uplink + 2]
            # Blocks already granted for earlier slots of the same direction
            coming = [[g[r] - self.radio.fixed[r] for t, g in self.grants.items()
                       if self.frame.kind(t).uplink == kind.uplink] for r in (0, 1)]
            wanted = [flow.demand(coming[r], kind.uplink) for r, flow in enumerate(pair)]
            if self.control:
                allowed = self._allow(target, kind.uplink, ahead, [flow.asked for flow in pair])
                wanted = [flow.demand(coming[r], kind.uplink, allowed[r])
                          for r, flow in enumerate(pair)]
            need, prio = [w[0] for w in wanted], [w[1] for w in wanted]
            if self.partner and not self.takes_over and not kind.uplink:
                need[1] -= self._yield(slot, need, prio, kind)
            self._plan(target, arbitrate(need, prio, budget, slot % 2, kind), budget, kind)
        old = slot - 2 * self.planner.reach // self.radio.slot_us - 8
        self.planner.planned.pop((self.name, self.sector, old), None)     # not needed any more

    def _plan(self, slot, rb, budget, kind):
        """Store a decided split, and tell the planner how much of the pool it uses."""
        self._grant(slot, rb)
        self.planner.planned[self.name, self.sector, slot] = budget.work(rb, kind)

    def _grant(self, slot, rb):
        """Store a split. For downlink, also order the DSP work that prepares the slot.

        This work covers the whole grant, because the signals are prepared before the slot.
        Slot 0 has no time before it, so its work is taken as done.
        """
        self.grants[slot] = rb
        if self.frame.before(slot):
            kind = self.shared.get(slot, self.frame.kind(slot))
            self.ready[slot] = {r: self._work(slot, r, kind.load(rb[r], self.radio.fixed[r]))
                                for r in (0, 1) if rb[r]}

    def _work(self, slot, r, blocks):
        """Create the DSP job for the blocks of one RAT and give it to the pool."""
        kind = self.frame.kind(slot)
        release, deadline = self.frame.window(slot)
        # The plan uses the normal window. Extra time only helps if something delays the work.
        if self.frame.before(slot):
            release -= self.pool.slack * self.radio.slot_us
        else:
            deadline += self.pool.slack * self.radio.slot_us
        program = (self.name, r, kind.uplink and bool(self.site.dir_switch))
        job = Job(deadline, program, self.name,
                  self.planner.pieces(self.name, blocks, kind) if release >= 0 else 0)
        self.pool.add(max(0, release), job)
        return job


class Budget:
    """Tells arbitrate() whether a split fits the budget from the planner.

    It takes the place of the class Limits in mrss_sim.py, so that both simulators use the
    same arbitrator.
    """

    def __init__(self, cell, pieces):
        """pieces is the largest amount of work for this carrier in this slot."""
        self.cfg, self.cell, self.pieces = cell.policy, cell, pieces
        self.fixed = cell.radio.fixed

    def work(self, rb, slot):
        """Pieces for a split. Each RAT is rounded up, as a piece serves one RAT only."""
        return sum(self.cell.planner.pieces(
            self.cell.name, slot.load(rb[r], self.fixed[r]), slot) for r in (0, 1))

    def fit(self, rb, slot):
        """True if the split fits the carrier and the budget."""
        return slot.holds(rb) and self.work(rb, slot) <= self.pieces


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


def simulate(site, arrivals=None, make_pool=None):
    """Run one simulation and return a dict of results.

    Why ticks of 125 us: this is the shortest slot, so every slot of every carrier starts at
    a tick. The DSP pool works with exact times in between.
    How: at each tick, the pool first finishes its work up to this time. Then each carrier
    whose slot starts here does the same steps as in mrss_sim.py: read HARQ results, add
    traffic, send, and decide later slots. The DSP work of a slot comes before the slot for
    downlink, and after it for uplink or without a TDD pattern.

    arrivals: optional {(carrier, slot): (blocks, blocks)} that replaces random traffic. With a
    TDD pattern, two more numbers can follow for uplink.
    make_pool: optional function (site, groups, planner) that returns another kind of pool, which
    edge_ai.py uses to run sensing and AI on the same hardware.
    """
    names = site.carriers.split(",")
    if not names[0] or set(names) - set(CARRIERS) or len(set(names)) != len(names):
        raise ValueError(f"carriers must be a list of {', '.join(CARRIERS)}")
    if site.sectors < 1 or not 0 <= site.warmup_ms < site.time_ms:
        raise ValueError("sectors must be at least 1, and warmup_ms shorter than time_ms")
    if site.piece_us <= 0 or site.switch_us < 0 or not 0 <= site.headroom < 1:
        raise ValueError("piece_us must be above 0, switch_us at least 0, headroom 0 to 1")
    if site.ul_power and not (site.tdd_mid or site.tdd_new):
        raise ValueError("ul_power needs a tdd pattern, because only uplink is limited")
    if not 0 <= site.nb_load <= 1 or not 0 <= site.nb_share6 <= 1:
        raise ValueError("nb_load and nb_share6 must be 0 to 1")
    if site.ca not in ("", "overflow", "fast") or site.ca_feedback not in ("new", "mid"):
        raise ValueError("ca must be overflow, fast or empty, and ca_feedback new or mid")
    if site.ca and not {"mid", "new"} <= set(names):
        raise ValueError("ca needs the carriers mid and new")
    if not 0 <= site.ca_reach <= 1:
        raise ValueError("ca_reach must be 0 to 1")
    check_control((site.ctrl5, site.ctrl6), site.ctrl_overlap, site.ctrl_cce)
    groups = groups_of(site, names)
    planner = Planner(site, names, groups)
    pool = (make_pool(site, groups, planner) if make_pool else
            Pool(groups, site.piece_us, site.switch_us))
    cells = [Cell(site, name, sector, planner, pool)
             for name in names for sector in range(site.sectors)]
    if site.ca:
        for sector in range(site.sectors):
            mid, new = (next(c for c in cells if (c.name, c.sector) == (n, sector))
                        for n in ("mid", "new"))
            mid.partner, new.partner = new, mid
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
        due = [c for c in cells[turn:] + cells[:turn] if not now % c.radio.slot_us]
        for cell in due:
            slot = now // cell.radio.slot_us
            cell.feedback(slot, counted)
            cell.arrive(slot, counted, arrivals)
            cell.send(slot, counted)
        if site.ca:                            # data moves before the mid-band grants it
            due.sort(key=lambda c: not c.takes_over)
        for cell in due:
            slot = now // cell.radio.slot_us
            if cell.takes_over:
                cell.move(slot, counted)
            cell.decide(slot)
    pool.run(ticks * TICK_US)
    return summary(site, cells, pool, groups, before, ticks * TICK_US - start_us)


def flows_of(name):
    """Flows of a carrier type, as (number, name in the results).

    Downlink (or the only direction) is named mid_5g, uplink mid_ul_5g. LTE has no uplink here.
    """
    return [(2 * up + r, f"{name}_{'ul_' * up}{rat.lower()}") for up in (0, 1)
            for r, rat in enumerate(CARRIERS[name].rats) if rat and not (up and name == "lte")]


def summary(site, cells, pool, groups, before, time_us):
    """Turn the counters of a run into results, added up over the sectors.

    Results are named after the carrier and the RAT, for example p99_mid_5g_ms. All carrier
    types are always present, so that every row of a CSV file has the same columns.
    """
    result = {f.name: getattr(site, f.name) for f in fields(site)}
    for name, radio in CARRIERS.items():
        mine = [cell for cell in cells if cell.name == name]
        for f, key in flows_of(name):
            flows = [cell.flows[f] for cell in mine if f < len(cell.flows)]
            slots = sum(cell.counted[f // 2] for cell in mine)
            latency = {}
            for flow in flows:
                for delay, n in flow.latency.items():
                    latency[delay] = latency.get(delay, 0) + n
            gbps = INFO_BITS_PER_RB * radio.bits / (time_us * 1000)
            in_flight = sum(b.data for cell in mine for items in cell.in_air.values()
                            for g, b, *_ in items if g == f)
            result.update({
                f"offered_{key}_gbps": sum(x.stat["offered"] for x in flows) * gbps,
                f"goodput_{key}_gbps": sum(x.stat["delivered"] for x in flows) * gbps,
                f"mean_{key}_ms": radio.slot_us / 1000 * sum(k * n for k, n in latency.items())
                                  / max(1, sum(latency.values())),
                f"p99_{key}_ms": radio.slot_us / 1000 * percentile(latency, 0.99)
                                 if latency else 0.0,
                f"late_{key}": sum(x.stat["late"] for x in flows) / max(1, slots),
                f"quality_{key}": sum(x.stat["data"] for x in flows)
                                  / max(1, sum(x.stat["first"] for x in flows)),
                f"devices_{key}": (sum(x.stat["sent"] for x in flows)
                                   / max(1, sum(x.stat["blocks"] for x in flows))
                                   if site.beams > 1 and name != "lte" else 1.0),
                f"balance_{key}": sum(x.offered - x.delivered - x.lost - x.backlog()
                                      for x in flows) - in_flight
                                  - (sum(c.moved[0] for c in mine) if key == "mid_6g" else 0),
            })
    offered = sum(c.flows[1].stat["offered"] for c in cells if c.name == "mid")
    result["moved_6g"] = sum(c.moved[1] for c in cells) / max(1, offered)
    cores = sum(count for count, _ in groups)
    result["total_cores"] = cores
    result["core_use"] = (pool.busy_us - before[0]) / (cores * time_us)
    result["peak_cores"] = pool.peak
    result["switches_per_ms"] = (pool.switches - before[1]) / (time_us / 1000)
    return result


# --- Experiments ---------------------------------------------------------------

def experiments(base):
    """Experiments of README sections 11.4 to 11.9, 11.12 and 11.14.

    Returns {name: (title, columns that vary, runs)}.
    """
    def pools(sizes, split, site, headroom=0.0):
        """The same site with separate pools first, then with shared pools of several sizes.

        Only shared pools need headroom here, as separate pools have no other carrier.
        """
        return [replace(site, split=split)] + [
            replace(site, cores=n, headroom=headroom) for n in sizes]

    # Common patterns for 30 kHz and 120 kHz
    tdd = replace(base, tdd_mid="DDDDDDDSUU", tdd_new="DDDSU", piece_us=2.0)
    # Mid-band with 20% too much traffic, and a new band that is half empty
    busy = replace(base, split="11+37", piece_us=2.0, mid5=0.7, mid6=0.5, new=0.5)
    busy_tdd = replace(busy, tdd_mid=tdd.tdd_mid, tdd_new=tdd.tdd_new, mid5_ul=0.3, mid6_ul=0.3,
                       new_ul=0.4)
    full = replace(base, carriers="mid,new,lte", sectors=3, time_ms=base.time_ms / 2)
    # More traffic on the mid-band than 100 MHz can carry
    wide = replace(base, mid5=0.6, mid6=0.9, piece_us=2.0, mhz6=200)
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
        "tdd-pattern": ("TDD patterns and the length of a piece, without switching time",
                        ("tdd_mid", "tdd_new", "piece_us", "cores"),
                        [replace(base, cores=40, piece_us=p, tdd_mid=a, tdd_new=b)
                         for p in (4.0, 2.0) for a, b in (
                             ("DDDSU", "DDDSU"), ("DDDDDDDSUU", "DDDSU"), ("DDSUU", "DDSUU"))]),
        "tdd": ("Separate or shared pool with TDD, one sector", ("split", "total_cores"),
                pools((48, 43, 40, 36, 32), "11+37", tdd, 0.0625)),
        "tdd-switch": ("Switching time with TDD",
                       ("switch_us", "dir_switch", "split", "total_cores", "pinned", "headroom"),
                       [replace(tdd, switch_us=u, dir_switch=d, split=x, cores=c, pinned=n,
                                headroom=h) for u, d, x, c, n, h in (
                           (2.0, 0, "11+37", 48, 0, 0.0), (2.0, 1, "11+37", 48, 0, 0.0),
                           (2.0, 1, "11+40", 51, 0, 0.0625), (2.0, 1, "", 43, 0, 0.125),
                           (5.0, 1, "12+46", 58, 0, 0.1875), (5.0, 1, "", 50, 0, 0.25),
                           (5.0, 1, "", 54, 0, 0.3125), (5.0, 1, "", 50, 25, 0.25))]),
        "tdd-load": ("Equal and opposite traffic of 5G and 6G, 2 us lost per switch",
                     ("mid5", "mid6", "mid5_ul", "mid6_ul", "split", "total_cores"),
                     [replace(tdd, switch_us=2.0, dir_switch=1, split=x, cores=43, headroom=h,
                              mid5=a, mid6=b, mid5_ul=b, mid6_ul=a)
                      for a, b in ((0.4, 0.4), (0.72, 0.08))
                      for x, h in (("11+40", 0.0625), ("", 0.125))]),
        "power": ("Limited device power on both carriers, 40 shared cores",
                  ("ul_power", "cell_m", "new_ul"),
                  [replace(tdd, cores=40, headroom=0.0625, mid5_ul=0.15, mid6_ul=0.15, new_ul=n,
                           ul_power=p, cell_m=m)
                   for n in (0.2, 0.4) for p, m in ((0.0, 300.0), (23.0, 150.0), (23.0, 300.0),
                                                    (26.0, 300.0), (23.0, 500.0))]),
        "beams": ("Beams on both carriers, at 120% load in downlink and 60% in uplink",
                  ("beams", "cores"),
                  [replace(tdd, time_ms=min(base.time_ms, 600), headroom=0.0625, beams=b, cores=c,
                           mid5=0.6, mid6=0.6, new=1.2, mid5_ul=0.3, mid6_ul=0.3, new_ul=0.6)
                   for b, c in ((1, 40), (2, 40), (2, 80), (2, 120), (2, 160))]),
        "neighbors": ("Load of the neighbor cells, with 23 dBm devices and 40 shared cores",
                      ("nb_load",),
                      [replace(tdd, cores=40, headroom=0.0625, mid5=0.25, mid6=0.25, new=0.5,
                               mid5_ul=0.15, mid6_ul=0.15, new_ul=0.2, ul_power=23.0,
                               nb_load=n) for n in (0.0, 0.2, 0.5, 0.8)]),
        "control": ("Control regions on both carriers, 40 shared cores",
                    ("ctrl5", "ctrl6", "ctrl_overlap"),
                    [replace(tdd, cores=40, headroom=0.0625, mid5=0.3, mid6=0.3, new=0.6,
                             mid5_ul=0.3, mid6_ul=0.3, new_ul=0.6, ctrl5=a, ctrl6=b,
                             ctrl_overlap=o)
                     for a, b, o in ((0, 0, 0.0), (2, 0, 0.0), (2, 2, 0.0), (2, 2, 1.0),
                                     (2, 1, 1.0))]),
        "ca": ("Carrier Aggregation of 6G for different loads, 11 + 37 cores",
               ("mid5", "mid6", "new", "ca"),
               [replace(busy, mid5=a, mid6=b, new=n, ca=rule)
                for a, b, n in ((0.4, 0.4, 0.5), (0.7, 0.5, 0.5), (0.7, 0.5, 0.8))
                for rule in ("", "overflow", "fast")]),
        "ca-reach": ("Part of the mid-band 6G traffic that can use the new band",
                     ("ca", "ca_reach"),
                     [replace(busy, ca="fast", ca_reach=x) for x in (0.2, 0.4, 0.6, 0.8, 1.0)]),
        "ca-pool": ("Carrier Aggregation with a separate or shared pool", ("split", "total_cores"),
                    pools((48, 40, 36, 32, 28), "11+37", replace(busy, ca="fast", split=""))),
        "wide-pool": ("Mid-band with 200 MHz for 6G, separate or shared pool",
                      ("mhz6", "split", "total_cores", "switch_us"),
                      [replace(wide, split="11+37", mhz6=100), replace(wide, split="20+37")]
                      + [replace(wide, cores=c) for c in (44, 40, 36, 32)]
                      + [replace(wide, cores=c, switch_us=2.0, headroom=0.0625)
                         for c in (48, 44, 40)]),
        "wide-ca": ("A wider carrier or Carrier Aggregation", ("new", "mhz6", "ca"),
                    [replace(wide, new=n, mhz6=w, ca=rule, split=s) for n in (0.5, 0.8)
                     for w, s in ((100, "11+37"), (200, "20+37")) for rule in ("", "fast")]),
        "ca-tdd": ("Carrier Aggregation with TDD, and feedback on the new band or mid-band",
                   ("ca", "ca_feedback"),
                   [replace(busy_tdd, ca=rule, ca_feedback=f) for rule, f in (
                       ("", "new"), ("overflow", "new"), ("overflow", "mid"), ("fast", "new"),
                       ("fast", "mid"))]),
        "tdd-site": ("Three sectors with TDD, and LTE without", ("split", "total_cores"),
                     pools((142, 125, 119, 110), "29+111+2",
                           replace(full, tdd_mid=tdd.tdd_mid, tdd_new=tdd.tdd_new, piece_us=2.0),
                           0.0625)),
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
        for _, key in flows_of(name):
            if any(row[f"offered_{key}_gbps"] for row in rows):
                show.append((f"p99_{key}_ms", key.replace("_", " ") + " p99 ms", ".2f"))
            if any(row["beams"] > 1 for row in rows):
                show.append((f"devices_{key}", key.replace("_", " ") + " devices/block", ".2f"))
            if any(row["ul_power" if "_ul_" in key else "nb_load"] for row in rows):
                show.append((f"quality_{key}", key.replace("_", " ") + " quality", ".0%"))
    if any(row["ca"] for row in rows):
        show.append(("moved_6g", "6G moved", ".0%"))
    for row in rows:
        row["late"] = max(v for k, v in row.items() if k.startswith("late_"))
    show += [("late", "late slots", ".2%"), ("core_use", "core use", ".1%"),
             ("switches_per_ms", "switches/ms", ".0f")]
    print(f"\n{title}\n")
    print("| " + " | ".join([*keys, *(label for _, label, _ in show), "overload"]) + " |")
    print("|" + " ---: |" * (len(keys) + len(show) + 1))
    for row in rows:
        cells = [str(row[k]) or ("off" if k == "ca" else "shared") for k in keys]
        cells += [format(row[k], f) for k, _, f in show]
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
