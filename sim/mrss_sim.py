#!/usr/bin/env python3
"""Slot-by-slot simulator for 5G/6G spectrum sharing (MRSS) on one baseband.

Models one shared carrier, a two-slot arbitration delay, HARQ retransmissions,
separate DSP and common memory (CM) costs for 5G and 6G, the time lost when a DSP core
moves from one RAT to the other, a TDD pattern with separate downlink and uplink, and the
limited transmit power of devices, beams that let several devices share a block, and
interference from neighbor cells, and the control regions of both RATs. The 6G carrier can be
wider than the 5G carrier. Its extra blocks then only serve 6G.
Needs only standard Python (3.11 or later). See README.md, sections 11.3, 11.6 to 11.9 and 11.14.

Author: Rajib Dash

  python3 sim/mrss_sim.py                          # one run with default settings
  python3 sim/mrss_sim.py --load6 0.6 --cost6 1.5  # change settings
  python3 sim/mrss_sim.py --tdd DDDSU --ul6 0.3    # downlink and uplink slots
  python3 sim/mrss_sim.py --tdd DDDSU --ul_power 23    # limited power of devices
  python3 sim/mrss_sim.py --beams 2 --cores 22 --banks 24 --load5 0.7 --load6 0.7
  python3 sim/mrss_sim.py --nb_load 0.5 --load5 0.3 --load6 0.3    # neighbor cells
  python3 sim/mrss_sim.py --ctrl5 2 --ctrl6 2 --ctrl_overlap 1     # control regions
  python3 sim/mrss_sim.py --mhz6 200 --cores 20 --banks 20 --load6 1.2    # wider 6G carrier
  python3 sim/mrss_sim.py --experiment all         # all experiments
"""
import argparse
import csv
import math
import os
import random
import sys
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, fields, replace
from itertools import chain

if sys.version_info < (3, 11):
    sys.exit(f"This needs Python 3.11 or later, but this is Python {sys.version.split()[0]}.")

from models.beams import (SECTOR_DEG, beam_width_deg, dsp_cost, interference, memory_cost, mixed,
                          sharing_levels)
from models.control import SYMBOLS, Control, used_symbols
from models.control import check as check_control
from models.neighbors import Neighbors, other_rat
from models.uplink_power import STEP, UNLIMITED, Device, Uplink

SLOT_MS = 0.5                  # 30 kHz subcarrier spacing
CARRIER_RB = 273               # 100 MHz at 30 kHz, the widest 5G carrier below 7 GHz
CORES_PER_RB = 9.5 / 273       # DSP cores per resource block at cost 1.0
BANKS_PER_RB = 9.26 / 273      # 256 KB CM banks per buffer half at cost 1.0
INFO_BITS_PER_RB = 12 * 12 * 4 * 8 * 0.75   # 4 layers, 256-QAM, code rate 0.75
SOFT_BYTES_PER_RB = 12 * 12 * 4 * 8         # 8-bit soft values
GRANT_DELAY = 2                # demand reported in slot t is served in slot t + 2
WINDOW_US = SLOT_MS * 1000 * 32 / 125       # time the DSP stage has in each slot
FEEDBACK_DELAY = 2             # result of slot t is known at the start of slot t + 2
RATS = ("5G", "6G")
SPECIAL_SYMBOLS = 6            # downlink symbols of an S slot, out of 14


@dataclass(frozen=True)
class Config:
    """All settings of one simulation run.

    Why: every result must be reproducible, so everything that influences a run is here.
    The class is frozen (read-only). Experiments make changed copies with replace(), and a
    run can never alter the settings of another one.
    How: main() creates one command line option per field, for example --cores 12. Names that
    end in 5 belong to 5G, names that end in 6 to 6G. Costs are factors: 1.0 means the value
    of the README model, 1.5 means 50% more work per block.
    """

    policy: str = "P1"         # P1 shared pool, P2 static core split, P3 separate pools
    slots: int = 10000
    warmup: int = 500          # slots left out of the statistics
    seed: int = 1
    load5: float = 0.4         # new traffic, as a share of the carrier
    load6: float = 0.4
    burst: float = 40          # mean size of one arrival, in resource blocks
    weight6: float = 0.5       # guaranteed 6G share of the shared blocks
    cost5: float = 1.0         # DSP cost per block, relative to the README model
    cost6: float = 1.0
    cm5: float = 1.0           # CM cost per block, relative to the README model
    cm6: float = 1.0
    cores: int = 11            # DSP pool (P3: size of each pool)
    banks: int = 11            # CM banks per buffer half (P3: for each RAT)
    fixed5: int = 8            # blocks always reserved for fixed signals
    fixed6: int = 4
    bler: float = 0.1          # error rate of the first transmission
    harq_gain: float = 0.1     # error rate multiplier for each retransmission
    max_tx: int = 4            # transmissions before a block is lost
    tb_rb: int = 32            # largest transport block, in resource blocks
    jitter: float = 0.0        # standard deviation of the real DSP load
    headroom: float = 0.0      # extra DSP load the arbitrator plans for
    switch_us: float = 0.0     # time a core loses when it moves to the other RAT (P1)
    tdd: str = ""              # slot pattern such as DDDSU, empty for one direction only
    ul5: float = 0.4           # new uplink traffic, as a share of the uplink slots
    ul6: float = 0.4           # (with a pattern, load5 and load6 are shares of the downlink)
    ul_prep: int = 2           # slots a device needs between the grant and sending
    dl_cost: float = 1.0       # DSP cost of a downlink block, relative to uplink
    dl_cm: float = 0.5         # CM cost of a downlink block: no soft values are stored
    ul_power: float = 0.0      # transmit power of a device in dBm, such as 23. 0: no limit
    cell_m: float = 300        # cell radius in meters, only used with ul_power or nb_load
    ul_quality: float = 0.25   # a device gets no more blocks if they carry less than this
    beams: int = 1             # devices that can share a block: 1, 2 or 4
    beam_db: float = 25        # how much weaker a device receives the beam of another one
    beam_always: int = 0       # 1: always share as much as possible, even if not needed
    nb_load: float = 0.0       # load of the neighbor cells, 0 to 1. 0: no interference
    nb_share6: float = 0.5     # 6G share of the carrier in the neighbor cells
    nb_same_db: float = 3.0    # suppression of interference from the same RAT
    ctrl5: int = 0             # control symbols of 5G in each downlink slot, 0 to 3
    ctrl6: int = 0             # control symbols of 6G. 0: this region is not modelled
    ctrl_overlap: float = 0.0  # part of the shorter region that both RATs use, 0 to 1
    ctrl_cce: float = 4.0      # mean size of a control message, in elements (CCE)
    mhz6: float = 100          # width of the 6G carrier. 5G shares 100 MHz of it. Loads stay
                               # shares of 100 MHz, so load6 can be above 1 on a wider carrier


def own_blocks(mhz6):
    """Blocks that only 6G can use, for a 6G carrier of this width in MHz.

    Why: a 5G carrier below 7 GHz ends at 100 MHz, while 6G is planned with up to 400 MHz. Only
    the first 100 MHz can then be shared.
    Example: 200 MHz have 546 blocks. 273 of them are shared, and 273 belong to 6G.
    """
    if not 100 <= mhz6 <= 400:
        raise ValueError("mhz6 must be 100 to 400")
    return round(CARRIER_RB * (mhz6 - 100) / 100)


@dataclass(frozen=True)
class Slot:
    """Direction and size of one slot.

    Why: with TDD, slots are not all the same. An S slot has room for less data, and downlink
    needs different DSP work and memory than uplink.
    How: blocks are counted as full-slot blocks. An S slot therefore has a smaller carrier
    instead of shorter blocks. The default is one full slot at normal cost, which is also
    used when no TDD pattern is set.
    """

    uplink: bool = False
    carrier: int = CARRIER_RB
    core: float = 1.0          # cost factors on top of the cost of each RAT
    bank: float = 1.0
    sharing: tuple = (1, 1.0)  # with beams: devices per block, and part of the blocks
    only6: int = 0             # part of the carrier that 5G cannot use, because 6G is wider

    def holds(self, rb):
        """True if the split rb = (5G, 6G) has room on the carrier."""
        return rb[0] + rb[1] <= self.carrier and rb[0] <= self.carrier - self.only6

    def load(self, rb, fixed, cost=dsp_cost):
        """Size of rb blocks for the hardware, counted in blocks with one device.

        Fixed signals are never shared. Data blocks cost more if several devices share them.
        """
        if self.sharing[0] == 1:
            return rb
        return fixed + (rb - fixed) * mixed(cost, self.sharing)


def _slot(rb, symbols, only6, symbols6):
    """A slot with room for data in some of its symbols, counted in full-slot blocks.

    symbols is their number on the shared part, and symbols6 the one on the part of 6G only.
    """
    own = int(only6 * symbols6 / SYMBOLS)
    return Slot(carrier=int(rb * symbols / SYMBOLS) + own, only6=own)


def frame(cfg, rb=CARRIER_RB, control=0, only6=0, control6=0):
    """Slot types of one TDD period, and which slots are decided at each position.

    rb is the width of the carrier. control is the number of symbols that both control regions
    take from each downlink slot. Without a pattern, all slots are downlink in this respect.
    only6 are the extra blocks of a wider 6G carrier, and control6 the control symbols there.

    Why: downlink can be decided shortly before it is sent. For uplink, the device must first
    receive the grant in a downlink slot and then needs time to prepare its data.
    How: downlink is decided two slots ahead. For uplink, the search goes back from the
    uplink slot to the last downlink slot that leaves ul_prep slots for the device. The
    grant is sent there, and it is decided one slot before that.

    Returns (slots, plan). plan[i] lists how many slots ahead a decision made at position i
    applies. Example: in DDDSU, position 1 decides 2 slots ahead (S) and 3 slots ahead (U).
    """
    if not cfg.tdd:
        return [_slot(rb, SYMBOLS - control, only6, SYMBOLS - control6)], [[GRANT_DELAY]]
    if set(cfg.tdd) - set("DSU") or "U" not in cfg.tdd or not set(cfg.tdd) & set("DS"):
        raise ValueError("tdd needs downlink (D or S) and uplink (U) slots, for example DDDSU")
    if cfg.ul_prep < 1:
        raise ValueError("ul_prep must be at least 1")
    types = {kind: replace(_slot(rb, symbols - control, only6, symbols - control6),
                           core=cfg.dl_cost, bank=cfg.dl_cm)
             for kind, symbols in (("D", SYMBOLS), ("S", SPECIAL_SYMBOLS))}
    types["U"] = Slot(True, rb + only6, only6=only6)
    n = len(cfg.tdd)
    leads = []
    for i, kind in enumerate(cfg.tdd):
        lead = GRANT_DELAY
        if kind == "U":
            lead = cfg.ul_prep + 1
            while cfg.tdd[(i - lead + 1) % n] == "U":
                lead += 1
        leads.append(lead)
    # Switching time depends on the slot before, which must therefore be decided first
    if cfg.switch_us and cfg.policy == "P1" and any(
            leads[i] > leads[i - 1] + 1 for i in range(n)):
        raise ValueError(f"switch_us does not work with tdd {cfg.tdd} and ul_prep {cfg.ul_prep}, "
                         "because uplink would be decided before earlier slots")
    plan = [[] for _ in range(n)]
    for i, lead in enumerate(leads):
        plan[(i - lead) % n].append(lead)
    return [types[kind] for kind in cfg.tdd], [sorted(x) for x in plan]


class Limits:
    """The hardware limits, and the state of the DSP pool.

    Why: a split of the radio blocks is only useful if the DSP cores and the common memory can
    process it. This class is the link between the radio split and the hardware split.
    How: it converts blocks into whole cores and memory banks, and says whether they fit the
    policy: P1 one shared pool, P2 one pool cut in two fixed parts, P3 one pool per RAT.
    """

    def __init__(self, cfg):
        """Prepare the cost per block and the first owner of each core.

        The headroom is added to the planned core cost only. The real work in simulate() does not
        include it, so it works as a safety margin against jitter.
        """
        self.cfg = cfg
        self.fixed = (cfg.fixed5, cfg.fixed6)
        plan = 1 + cfg.headroom
        self.core_cost = (CORES_PER_RB * cfg.cost5 * plan, CORES_PER_RB * cfg.cost6 * plan)
        self.bank_cost = (BANKS_PER_RB * cfg.cm5, BANKS_PER_RB * cfg.cm6)
        # Share of its window that a core loses when it moves. Only P1 moves cores.
        self.loss = cfg.switch_us / WINDOW_US if cfg.policy == "P1" else 0.0
        # Cores that hold the program of each RAT. A core stays until the other RAT needs it.
        self.owned = [cfg.cores - cfg.cores // 2, cfg.cores // 2]

    def cores(self, rat, rb, slot=Slot()):
        """Whole DSP cores that one RAT needs for rb blocks.

        Why: a core that comes from the other RAT must first load a new program and loses part of
        its time. More cores are then needed for the same work.
        How: with w = work, o = cores already owned and l = lost share, c cores deliver
        o + (c - o) * (1 - l). Solving this for c gives the formula below. The tiny 1e-9 keeps
        rounding errors from adding a whole core.
        """
        blocks, owned = slot.load(rb, self.fixed[rat]), self.owned[rat]
        work = blocks * self.core_cost[rat] * slot.core
        if self.loss and work > owned:
            work = (work - owned * self.loss) / (1 - self.loss)
        return math.ceil(work - 1e-9)

    def commit(self, rb, slot=Slot()):
        """Assign cores for a decided split, and remember their new owners.

        Why: whether a core has to move depends on the slot before. Splits must therefore be
        committed in the order of the slots.
        How: a RAT keeps its cores until the other one needs them. This avoids useless moves when
        the load goes down for a short time.

        Returns (cores per RAT, useful capacity per RAT, number of moved cores). The capacity is
        lower than the number of cores if some of them lose time by moving.
        """
        cores = [self.cores(r, rb[r], slot) for r in (0, 1)]
        if self.cfg.policy != "P1":
            return cores, cores, 0
        moved = [max(0, cores[r] - self.owned[r]) for r in (0, 1)]
        capacity = [cores[r] - moved[r] * self.loss for r in (0, 1)]
        for r in (0, 1):
            self.owned[r] += moved[r] - moved[1 - r]
        return cores, capacity, sum(moved)

    def banks(self, rat, rb, slot=Slot()):
        """Whole CM banks that one RAT needs in one buffer half for rb blocks.

        A bank belongs to one RAT at a time, so that 5G and 6G never compete for the same bank.
        That is why the result is rounded up for each RAT.
        """
        blocks = slot.load(rb, self.fixed[rat], memory_cost)
        return math.ceil(blocks * self.bank_cost[rat] * slot.bank - 1e-9)

    def fit(self, rb, slot=Slot()):
        """True if the split rb = (5G, 6G) fits the carrier, the cores and the CM banks.

        This is the only place where the three policies differ in what they allow. The arbitrator
        just asks this question and needs no knowledge about the hardware.
        """
        if not slot.holds(rb):
            return False
        for use, size in ((self.cores, self.cfg.cores), (self.banks, self.cfg.banks)):
            a, b = use(0, rb[0], slot), use(1, rb[1], slot)
            if self.cfg.policy == "P1" and a + b > size:
                return False
            if self.cfg.policy == "P2" and (a > size - size // 2 or b > size // 2):
                return False
            if self.cfg.policy == "P3" and (a > size or b > size):
                return False
        return True


def _largest(high, ok):
    """Largest n in 0..high for which ok(n) is true.

    Why: the arbitrator often needs the largest grant that still fits. Trying every value
    would be too slow for thousands of slots.
    How: binary search. It needs ok(0) to be true, and once ok fails it must fail for all
    larger n. This holds here because more blocks never need less hardware.
    """
    low = 0
    while low < high:
        mid = (low + high + 1) // 2
        if ok(mid):
            low = mid
        else:
            high = mid - 1
    return low


def _raise_to(rb, target, limits, first, slot):
    """Raise the split rb toward target as far as the hardware allows.

    Why: if not everything fits, both RATs should be cut back in the same proportion.
    How: first both grow together in 256 small steps. Then each RAT may use what is left,
    because whole cores and banks leave small gaps. The caller changes "first" from slot to
    slot, so that the gaps do not always go to the same RAT.
    """
    if limits.fit(target, slot):
        return list(target)

    def mix(n):
        """The split after n of 256 equal steps from rb to target."""
        return [rb[r] + (target[r] - rb[r]) * n // 256 for r in (0, 1)]
    rb = mix(_largest(256, lambda n: limits.fit(mix(n), slot)))
    for r in (first, 1 - first):
        def with_extra(n, r=r):
            """The split with n more blocks for RAT r only."""
            return [rb[0] + n, rb[1]] if r == 0 else [rb[0], rb[1] + n]
        rb = with_extra(_largest(target[r] - rb[r], lambda n: limits.fit(with_extra(n), slot)))
    return rb


def arbitrate(need, prio, limits, first=0, slot=Slot()):
    """Split one slot between 5G and 6G. This is the MRSS arbitrator.

    Why: both RATs want the same blocks. The rule must serve urgent data first, protect a
    minimum share for each RAT, and still leave nothing unused.
    How, as in README section 8.6: start with the fixed signals, then
    1. serve priority traffic (retransmissions),
    2. give each RAT up to its guaranteed share of the rest (weight6),
    3. lend what one RAT does not need to the other.
    Each step only raises the split and stops at the hardware limits.
    If the 6G carrier is wider, 6G uses its own blocks before the shared ones. They are filled
    after step 2, so that they cannot take the cores that the guaranteed share of 5G needs.

    need and prio are (5G, 6G) blocks, and prio is part of need. Returns the blocks per RAT,
    including the fixed blocks.
    """
    cfg = limits.cfg
    fixed = [cfg.fixed5, cfg.fixed6]
    if not limits.fit(fixed, slot):
        raise ValueError("fixed signals do not fit the hardware")
    full = [fixed[r] + need[r] for r in (0, 1)]
    rb = _raise_to(fixed, [fixed[r] + min(prio[r], need[r]) for r in (0, 1)], limits, first,
                   slot)
    own = max(0, slot.only6 - rb[1])                       # free blocks that only 6G can use
    left = slot.carrier - sum(rb) - own
    share6 = int(left * cfg.weight6)
    share = (left - share6, share6)
    most6 = min(full[1], rb[1] + share6 + own)
    rb = _raise_to(rb, [min(full[r], rb[r] + share[r]) for r in (0, 1)], limits, first,
                   slot)
    if slot.only6:
        rb = _raise_to(rb, [rb[0], most6], limits, first, slot)
    return _raise_to(rb, full, limits, first, slot)


class Block:
    """One HARQ transport block, the unit that is sent, checked and repeated.

    parts lists (arrival slot, resource blocks), because one block can carry data that arrived
    at different times. This is needed for the latency of each part. data is the sum of the
    parts and tx counts the transmissions. rb is the size on the radio. It is larger than data
    if a device has too little power for full quality. device is only set in this case.
    __slots__ saves memory, as a run creates many blocks.
    """

    __slots__ = ("parts", "data", "rb", "tx", "device")

    def __init__(self, parts, rb=None, device=None):
        """Create a block that has not been sent yet."""
        self.parts, self.data, self.tx = parts, sum(n for _, n in parts), 0
        self.rb, self.device = self.data if rb is None else rb, device


class Flow:
    """Traffic of one RAT in one direction: queue, HARQ state and statistics.

    Why: downlink and uplink of a RAT share the hardware but have separate data, feedback and
    timing. With TDD there are four flows, otherwise two.
    How: new data waits in queue, failed blocks wait in retx. offered, delivered and lost
    count all slots and are used to check that no data disappears. stat counts only the slots
    after the warm-up and is used for the results.
    """

    widest = CARRIER_RB        # blocks of the largest slot, where the search for demand can stop

    def __init__(self, load):
        """Create an empty flow. load is the new traffic as a share of the full carrier."""
        self.load = load
        self.queue, self.queued = deque(), 0
        self.known = 0                                     # uplink blocks reported so far
        self.retx = deque()
        self.offered = self.delivered = self.lost = 0      # resource blocks, all slots
        self.stat = dict(offered=0, delivered=0, lost=0, first=0, data=0, sent=0, blocks=0, late=0)
        self.latency = {}                                  # slots -> resource blocks

    def arrive(self, slot, rng, burst, counted):
        """Add the random new traffic of one slot.

        Why: real traffic comes in bursts, and bursts cause the queues that sharing has to solve.
        How: the number of bursts is Poisson distributed, made by multiplying random numbers until
        they fall below the limit (Knuth's method). The size of each burst is exponential with
        the mean "burst". On average this gives load * CARRIER_RB blocks per slot.
        """
        # Poisson number of arrivals, each with an exponential size
        limit, count, p = math.exp(-self.load * CARRIER_RB / burst), 0, rng.random()
        while p > limit:
            count, p = count + 1, p * rng.random()
        for _ in range(count):
            self.add(slot, max(1, round(rng.expovariate(1 / burst))), counted)

    def add(self, slot, rb, counted=True):
        """Put rb blocks that arrived in this slot at the end of the queue."""
        self.queue.append([slot, rb])
        self.queued += rb
        self.offered += rb
        self.stat["offered"] += rb * counted

    def retx_rb(self):
        """Blocks that wait for a retransmission. They are priority demand."""
        return sum(b.rb for b in self.retx)

    def backlog(self):
        """All data that still has to be sent, new or again."""
        return self.queued + sum(b.data for b in self.retx)

    def report(self, slot):
        """Uplink: the base station learns about the data that arrived up to this slot."""
        self.known = self.queued

    def demand(self, coming, uplink):
        """Blocks that the flow needs in one more slot, as (all, retransmissions only).

        coming lists the blocks that were already granted in other slots. For uplink, only
        the data from the last buffer report is known.
        """
        again, granted = self.retx_rb(), sum(coming)
        waiting = self.known if uplink else self.queued
        return max(0, again + waiting - granted), max(0, again - granted)

    def dsp_blocks(self, sent):
        """Blocks that the DSP cores must process for the data that was just sent."""
        return sum(b.rb for b in sent)

    def send(self, grant, tb_rb):
        """Fill the grant and return the blocks that are sent in this slot.

        Why retransmissions go first: they are the oldest data, and they hold soft values in memory
        until they succeed. A retransmission is never cut. If it does not fit, it waits.
        How: the rest of the grant is filled with new data in the order of arrival, packed into
        transport blocks of at most tb_rb resource blocks.
        """
        out, waiting = [], deque()
        for block in self.retx:
            if block.rb <= grant:
                grant -= block.rb
                out.append(block)
            else:
                waiting.append(block)
        self.retx = waiting
        while grant and self.queued:
            room, parts = min(grant, tb_rb), []
            while room and self.queue:
                head = self.queue[0]
                n = min(room, head[1])
                parts.append((head[0], n))
                head[1] -= n
                room -= n
                if not head[1]:
                    self.queue.popleft()
            block = Block(parts)
            self.queued -= block.rb
            self.known = max(0, self.known - block.rb)
            grant -= block.rb
            out.append(block)
        return out


class DeviceFlow(Flow):
    """Traffic of one RAT in one direction, where the place of each device matters.

    Why: a weak device cannot fill an uplink slot alone, and its blocks carry less data. In
    downlink, neighbor cells have the same effect on devices at the cell edge. This changes
    how many blocks, and so how many DSP cores, the same traffic needs.
    How: every burst belongs to a new device at a random place. A device gets at most "cap"
    blocks per slot, and the rest of the slot goes to the next devices in the queue. Data is
    counted in full blocks as before, but a block on the radio can now carry less.
    """

    def __init__(self, load, uplink, rng, neighbors=None, neighbor_rng=None):
        """uplink describes the carrier, rng places the devices.

        uplink is None if device power is not limited, which is always so for downlink.
        neighbors is None without interference from other cells. It has its own random stream,
        so that the traffic and the devices are the same with and without neighbors.
        """
        super().__init__(load)
        self.uplink, self.rng = uplink, rng
        self.neighbors, self.neighbor_rng = neighbors, neighbor_rng
        self.reported = -1                                 # last slot of the buffer report
        self.asked = 0                                     # devices in the last demand
        self.messages = None                               # control messages for the next send
        self.served = 0                                    # devices in the last slot

    def waiting_devices(self, uplink):
        """Devices that wait for a control message, as far as the base station knows."""
        known = (sum(1 for burst in self.queue if burst[0] <= self.reported) if uplink
                 else len(self.queue))
        return len({block.device for block in self.retx}) + known

    def device(self, angle=None):
        """Create the device of a new burst. angle is its direction if beams are used.

        In uplink, the neighbors act like more noise at the base station. A device that spreads
        its power over more blocks suffers more. In downlink, the ratio between the own cell
        and the neighbors is the same for every number of blocks.
        """
        device = self.uplink.drop(self.rng) if self.uplink else Device(UNLIMITED, 0.25)
        if self.neighbors and self.uplink:
            rise = 1 + self.neighbors.uplink(self.neighbor_rng, self.uplink)
            device = Device(device.sinr / rise, self.uplink.min_quality)
        elif self.neighbors:
            if angle is None:
                angle = self.neighbor_rng.uniform(-SECTOR_DEG / 2, SECTOR_DEG / 2)
            device = Device(UNLIMITED, 0.25,
                            floor=self.neighbors.downlink(self.neighbor_rng, angle))
        return device

    def add(self, slot, rb, counted=True):
        """Put a burst in the queue, as [arrival slot, data, device]."""
        super().add(slot, rb, counted)
        self.queue[-1].append(self.device())

    def report(self, slot):
        """The base station learns about all bursts that arrived up to this slot."""
        self.reported = slot

    def demand(self, coming, uplink, messages=None):
        """Blocks needed in one more slot. See Flow.demand().

        Each device can use only cap blocks in a slot. Slots that are already granted are
        therefore first filled with the devices at the front of the queue. If messages is given,
        only this number of devices can be served.
        """
        again, granted = self.retx_rb(), sum(coming)
        need = prio = max(0, again - granted)
        self.asked = 0
        if prio:
            blocks = {}
            for block in self.retx:
                blocks[block.device] = blocks.get(block.device, 0) + block.rb
            self.asked = len(blocks)
            if messages is not None and self.asked > messages:
                self.asked = messages
                need = prio = min(prio, sum(list(blocks.values())[:messages]))
        granted, slots = max(0, granted - again), sum(1 for n in coming if n)
        for arrived, data, device in self.queue:
            if uplink and arrived > self.reported or need >= self.widest:
                break                                      # unknown, or more than a slot
            if messages is not None and self.asked >= messages:
                break
            total = device.total_blocks(data)
            taken = min(total, device.cap * slots, granted)
            granted -= taken
            need += min(total - taken, device.cap)
            self.asked += total > taken
        return need, prio

    def send(self, grant, tb_rb):
        """Fill the grant, retransmissions first, and return the blocks that are sent.

        Each device stays within its cap. All its blocks in a slot have the same quality,
        because it spreads its power evenly.
        """
        out, waiting, used = [], deque(), {}
        for block in self.retx:
            before = used.get(block.device, 0)
            if not before and self.messages is not None and len(used) >= self.messages:
                waiting.append(block)
            elif block.rb <= grant and (not before or before + block.rb <= block.device.cap):
                grant -= block.rb
                used[block.device] = before + block.rb
                out.append(block)
            else:
                waiting.append(block)
        self.retx = waiting
        later = []                                         # bursts that are not finished
        while grant and self.queue:
            burst = self.queue.popleft()
            arrived, data, device = burst
            before = used.get(device, 0)
            if not before and self.messages is not None and len(used) >= self.messages:
                later.append(burst)                        # no control message is left
                break
            most = min(grant, device.cap - before)
            if most > 0:
                used[device] = before + 1                  # counts the message
                blocks = device.blocks_for(data, most, before)
                data = min(data, device.data(blocks, before))
                grant -= blocks
                self.queued -= data
                burst[1] -= data
                out += self._pack(arrived, data, blocks, device, tb_rb)
            if burst[1]:
                later.append(burst)
        self.queue.extendleft(reversed(later))
        self.served = len(used)
        return out

    @staticmethod
    def _pack(arrived, data, blocks, device, tb_rb):
        """Divide the data of a device over transport blocks of at most tb_rb blocks."""
        out, sizes = [], [tb_rb] * (blocks // tb_rb)
        if blocks % tb_rb:
            sizes.append(blocks % tb_rb)
        share = data / blocks
        for i, size in enumerate(sizes):
            last = i == len(sizes) - 1
            part = data if last else int(size * share / STEP) * STEP
            out.append(Block([(arrived, part)], size, device))
            data -= part
        return out


class Group:
    """Devices that share the same blocks in one slot, each with its own beam.

    width is the number of blocks on the carrier. members lists (item, data, blocks), where an
    item is a failed Block or a burst [arrival slot, data, device].
    """

    __slots__ = ("width", "members", "urgent")

    def __init__(self, width, members, urgent):
        """urgent is True if the group was formed for a retransmission."""
        self.width, self.members, self.urgent = width, members, urgent

    def data(self):
        """Data of all devices in the group."""
        return sum(data for _, data, _ in self.members)


class BeamFlow(DeviceFlow):
    """Traffic of one RAT in one direction, with several devices on the same blocks.

    Why: with many antennas, devices in different directions can use the same blocks.
    How: _fill() goes through the queue and forms groups. The first waiting device leads the
    group, and the next ones that are at least one beam width away from all members join it.
    The same method is used to send, and to try out what a grant would bring.
    """

    LOOK = 120                 # bursts at the front of the queue that are considered
    PARTNERS = 30              # items that are checked to find partners for a group

    def __init__(self, load, uplink, rng, isolation_db, ports, neighbors=None,
                 neighbor_rng=None):
        """isolation_db and ports describe the beams, the rest is as in DeviceFlow."""
        super().__init__(load, uplink, rng, neighbors, neighbor_rng)
        self.isolation_db, self.width_deg = isolation_db, beam_width_deg(ports)
        self.sharing = (1, 1.0)                            # sharing in the slot to be sent
        self.dsp = 0.0                                     # its DSP work, in blocks
        self.width = 0                                     # blocks used on the carrier

    def add(self, slot, rb, counted=True):
        """Put a burst in the queue. Its device gets a random direction in the sector."""
        Flow.add(self, slot, rb, counted)
        if self.uplink:
            device = self.device()
            device.angle = self.rng.uniform(-SECTOR_DEG / 2, SECTOR_DEG / 2)
        else:
            angle = self.rng.uniform(-SECTOR_DEG / 2, SECTOR_DEG / 2)
            device = self.device(angle)
            device.angle = angle
        self.queue[-1].append(device)

    def _waiting(self, known_only):
        """Copies of the waiting items, so that a plan does not change the real queue."""
        bursts = []
        for burst in self.queue:
            if len(bursts) == self.LOOK or known_only and burst[0] > self.reported:
                break
            bursts.append(burst[:])
        return list(self.retx), bursts

    def _fill(self, retx, bursts, grant, sharing, messages=None):
        """Fill a grant with groups of devices. Served data is taken from the lists.

        sharing is (devices, part): groups of this size on a part of the blocks, and of half
        the size on the rest. Both kinds take turns, so that this is also true if only the
        first blocks of the plan are used later. The part is never exceeded, because the DSP
        cores are reserved for it.
        A retransmission keeps its size, so it sets the width of its group. Otherwise the
        smallest need in the group does. No beam is then left empty, and the others continue
        in the next group.
        messages is the number of devices that can get a control message, None for no limit.
        """
        groups, used = [], {}
        devices, part = sharing
        budget, total = int(grant * part + 1e-9), grant    # blocks for the larger groups

        def owner(item):
            """The device of a failed block or of a burst."""
            return item.device if isinstance(item, Block) else item[2]

        def room(device):
            """Blocks that a device can still use in this slot."""
            return device.cap - used.get(device, 0)

        while grant:
            large = budget > 0 and (int(total * part + 1e-9) - budget <= part * (total - grant)
                                    or grant <= budget)
            most = devices if large else max(1, devices // 2)
            space = grant if not large else min(grant, budget)
            members, urgent = [], False
            for i, item in enumerate(chain(retx, bursts)):
                again = i < len(retx)
                if members and i > self.PARTNERS or len(members) == most:
                    break
                limit = min(space, room(item.device if again else item[2]))
                if members and again:                      # must fit next to the first one
                    limit = min(limit, members[0].rb if urgent else 0)
                if limit < (item.rb if again else 1):
                    continue
                if messages is not None:                   # new devices need a message
                    new = {d for d in (*map(owner, members), owner(item)) if d not in used}
                    if len(used) + len(new) > messages:
                        continue
                angle = (item.device if again else item[2]).angle
                if all(abs(angle - (m.device if isinstance(m, Block) else m[2]).angle)
                       >= self.width_deg for m in members):
                    urgent = urgent or again
                    members.append(item)
            if not members:
                if large and space < grant:
                    budget = 0                             # nothing fits, so try small groups
                    continue
                break
            noise = interference(len(members), self.isolation_db)
            if urgent:
                width = members[0].rb
            else:
                width = min(m[2].blocks_for(m[1], min(space, room(m[2])), used.get(m[2], 0),
                                            noise) for m in members)
            served = []
            for item in members:
                if isinstance(item, Block):
                    used[item.device] = used.get(item.device, 0) + item.rb
                    retx.remove(item)
                    served.append((item, item.data, item.rb))
                    continue
                device, before = item[2], used.get(item[2], 0)
                blocks = min(width, room(device))
                data = min(item[1], device.data(blocks, before, noise))
                used[device] = before + blocks
                served.append((item, data, blocks))
                item[1] -= data
            bursts[:] = [b for b in bursts if b[1]]
            grant -= width
            budget -= width * large
            groups.append(Group(width, served, urgent))
        return groups

    def after(self, coming, uplink):
        """What is left in the queue after the slots that are already granted.

        coming lists (blocks, sharing) of these slots, or (blocks, sharing, messages).
        """
        retx, bursts = self._waiting(uplink)
        for blocks, sharing, *messages in coming:
            self._fill(retx, bursts, blocks, sharing, *messages)
        return retx, bursts

    def try_out(self, left, blocks, sharing, messages=None):
        """Groups for one more slot of the given size, without changing anything."""
        retx, bursts = left
        return self._fill(list(retx), [b[:] for b in bursts], blocks, sharing, messages)

    def dsp_blocks(self, sent):
        """Blocks for the DSP cores: a shared block counts with its higher cost."""
        return self.dsp

    def send(self, grant, tb_rb):
        """Fill the grant, with the sharing that was decided for this slot."""
        retx, bursts = self._waiting(False)
        looked = len(bursts)
        groups = self._fill(retx, bursts, grant, self.sharing, self.messages)
        out, self.dsp = [], 0.0
        for group in groups:
            self.dsp += group.width * dsp_cost(len(group.members))
            for item, data, blocks in group.members:
                if isinstance(item, Block):
                    out.append(item)
                else:
                    out += self._pack(item[0], data, blocks, item[2], tb_rb)
                    self.queued -= data
        self.retx = deque(retx)
        for _ in range(looked):
            self.queue.popleft()
        self.queue.extendleft(reversed(bursts))
        self.width = sum(group.width for group in groups)
        self.served = len({item.device if isinstance(item, Block) else item[2]
                           for group in groups for item, _, _ in group.members})
        return out


def arbitrate_beams(flows, coming, limits, first, slot, levels, messages=None):
    """Split a slot between 5G and 6G, and decide how many devices share the blocks.

    Why: sharing brings more data per block but costs much more DSP work and memory per block.
    If the hardware is the limit, sharing too much even reduces the data.
    How: the levels are tried from the cheapest to the most expensive one, each time with the
    normal arbitrator. The search ends as soon as all data fits, because less sharing needs
    less work for the same data. It also ends when three levels in a row bring no gain, as the
    hardware is then the limit. The level with the most data wins. Both RATs use the same
    level, so sharing never favors one of them.

    flows are the BeamFlows of the two RATs, coming their granted slots, and levels comes from
    sharing_levels(). messages is a function that turns the numbers of waiting devices into the
    control messages of each RAT, or None. Returns (blocks per RAT, slot with the chosen level).
    """
    fixed = limits.fixed
    left = [flow.after(granted, slot.uplink) for flow, granted in zip(flows, coming)]
    waiting = sum(sum(b.data for b in retx) + sum(b[1] for b in bursts) for retx, bursts in left)
    room = [slot.carrier - sum(fixed)] * 2
    room[0] = min(room[0], slot.carrier - slot.only6 - fixed[0])
    most, best, worse = -1, None, 0
    allowed = (None, None) if messages is None else messages(
        [len({b.device for b in retx}) + len(bursts) for retx, bursts in left])
    for level in levels:
        plan = [flow.try_out(rest, room[r], level, allowed[r])
                for r, (flow, rest) in enumerate(zip(flows, left))]
        need = [sum(g.width for g in groups) for groups in plan]
        prio = [sum(g.width for g in groups if g.urgent) for groups in plan]
        shared = replace(slot, sharing=level)
        rb = arbitrate(need, prio, limits, first, shared)
        data = 0.0
        for r in (0, 1):
            blocks = rb[r] - fixed[r]
            for group in plan[r]:
                part = min(blocks, group.width)
                data += group.data() * part / group.width
                blocks -= part
        worse += 1
        if data > most:
            most, best, worse = data, (rb, shared), 0
        if data >= waiting - STEP or worse == 3:
            break
    return best


def device_flows(flows, cfg, loads, uplink, tag="", freq_ghz=3.5, ports=64, live=None):
    """Replace flows by the kind that power limits, beams, neighbors and control regions need.

    Why: all of them look at single devices, and both simulators need the same rules.
    How: flows without any of them stay as they are. Neighbors disturb uplink only if ul_power
    is set, because a device without a power limit would drown any interference.

    cfg is a Config, or a Site of multi_carrier.py, which has the same settings. loads are the
    loads of the flows, and give the border between 5G and 6G in the own cell. uplink is None
    without a power limit. tag separates the random streams of different carriers. live holds
    the LiveNeighbors of each flow, if the neighbor cells are simulated as well.
    """
    result = []
    for f, flow in enumerate(flows):
        limited = uplink if f >= 2 else None
        neighbors = live[f] if live and (f < 2 or limited) else None
        if cfg.nb_load and (f < 2 or limited):
            first = f - f % 2
            both = loads[first] + loads[first + 1]
            own6 = loads[first + 1] / both if both else 0.5
            # A carrier with a single RAT here has the same single RAT next door
            theirs = cfg.nb_share6 if 0 < own6 < 1 else own6
            if 0 < own6 < 1:                               # 6G always has its own blocks
                extra = own_blocks(cfg.mhz6)
                least = extra / (CARRIER_RB + extra)
                own6, theirs = max(own6, least), max(theirs, least)
            neighbors = Neighbors(cfg.nb_load, cfg.cell_m, cfg.beam_db, ports, cfg.nb_same_db,
                                  other_rat(own6, theirs)[f % 2], freq_ghz)
        near = random.Random(f"{cfg.seed}-{tag}neighbors-{f}")
        if cfg.beams > 1:
            flow = BeamFlow(flow.load, limited, random.Random(f"{cfg.seed}-{tag}devices-{f}"),
                            cfg.beam_db, ports, neighbors, near)
        elif limited or neighbors or cfg.ctrl5 or cfg.ctrl6:
            place = random.Random(f"{cfg.seed}-{tag}devices-{RATS[f % 2]}")
            flow = DeviceFlow(flow.load, limited, place, neighbors, near)
        result.append(flow)
    return result


def percentile(hist, q):
    """Smallest value that covers the share q of a histogram {value: count}.

    A histogram is used instead of a list of all values, because a run has millions of blocks
    but only a few different delays. Returns "not a number" if the histogram is empty.
    """
    total, seen = sum(hist.values()), 0
    for value in sorted(hist):
        seen += hist[value]
        if seen >= q * total:
            return value
    return float("nan")


def simulate(cfg, arrivals=None, trace=None):
    """Run one simulation of a single cell and return a dict of results. See run_cell()."""
    steps = run_cell(cfg, arrivals, trace)
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value[0]


def run_cell(cfg, arrivals=None, trace=None, limits=None, live=None, loads=None):
    """Simulate one cell, and pause after every slot.

    Why it pauses: multi_cell.py runs several cells side by side. They must all finish a slot
    before the next one starts, because they disturb each other. simulate() does not need the
    pauses and simply continues.

    Why slot by slot: average load hides the real problems. Late grants, bursts and
    retransmissions only show up when every slot is followed.
    How: each slot runs the same four steps, marked in the code below:
    1. HARQ results of an earlier slot arrive. Failed blocks wait to be sent again.
    2. New traffic joins the queues.
    3. The slot is sent with the split decided earlier. If the DSP work is larger than the
       capacity of the assigned cores, all blocks of that RAT in this slot fail.
    4. The arbitrator decides later slots from the demand that is known now.

    arrivals: optional {slot: (5G blocks, 6G blocks)} that replaces random traffic. With a
    TDD pattern, two more numbers can follow for the uplink of 5G and 6G.
    trace: optional list that receives one dict per slot.
    limits: optional Limits with extra rules, such as a border between 5G and 6G.
    live: optional LiveNeighbors for each flow, instead of nb_load.
    loads: optional function that returns (load5, load6) for a slot, if the traffic changes.
    With a TDD pattern, it also returns ul5 and ul6.

    This is a generator. After each slot it gives (blocks, streams, flows). blocks are the blocks
    on the air as (5G, 6G), and streams counts a block once for each device that shares it. At
    the end it returns (dict of results, flows).
    """
    if cfg.policy not in ("P1", "P2", "P3"):
        raise ValueError("policy must be P1, P2 or P3")
    if not 0 <= cfg.switch_us < WINDOW_US:
        raise ValueError(f"switch_us must be at least 0 and below {WINDOW_US:g}")
    if not 0 <= cfg.warmup < cfg.slots:
        raise ValueError("warmup must be shorter than the run")
    regions = (cfg.ctrl5, cfg.ctrl6)
    check_control(regions, cfg.ctrl_overlap, cfg.ctrl_cce)
    only6 = own_blocks(cfg.mhz6)
    period, plan = frame(cfg, control=used_symbols(regions, cfg.ctrl_overlap), only6=only6,
                         control6=cfg.ctrl6)
    control = Control(period, plan, CARRIER_RB, regions, cfg.ctrl_overlap,
                      cfg.ctrl_cce, only6) if any(regions) else None

    def kind(slot):
        """The Slot (direction, size, cost) of a slot number. The pattern repeats."""
        return period[slot % len(period)]

    # Separate random streams, so that policies see the same traffic
    traffic = [random.Random(f"{cfg.seed}-traffic-{r}") for r in (*RATS, "5G-UL", "6G-UL")]
    channel = random.Random(f"{cfg.seed}-channel")
    load_rng = random.Random(f"{cfg.seed}-load")
    limits = limits or Limits(cfg)
    fixed = (cfg.fixed5, cfg.fixed6)
    if not all(limits.fit(fixed, slot) for slot in period):
        raise ValueError("fixed signals do not fit the hardware")
    # Traffic is a share of the blocks that its direction has in an average slot. Control regions
    # do not change the traffic, only the space for it.
    share = [sum(s.carrier for s in frame(cfg)[0] if s.uplink == up) / len(period) / CARRIER_RB
             for up in (False, True)]
    flows = [Flow(cfg.load5 * share[0]), Flow(cfg.load6 * share[0])]
    if cfg.tdd:
        flows += [Flow(cfg.ul5 * share[1]), Flow(cfg.ul6 * share[1])]
    if cfg.ul_power and not cfg.tdd:
        raise ValueError("ul_power needs a tdd pattern, because only uplink is limited")
    if not 0 <= cfg.nb_load <= 1 or not 0 <= cfg.nb_share6 <= 1:
        raise ValueError("nb_load and nb_share6 must be 0 to 1")
    levels = sharing_levels(cfg.beams, cfg.beam_always)
    uplink = Uplink(cfg.ul_power, cfg.cell_m, cfg.ul_quality) if cfg.ul_power else None
    flows = device_flows(flows, cfg, (cfg.load5, cfg.load6, cfg.ul5, cfg.ul6), uplink,
                         live=live)
    for flow in flows:
        flow.widest = CARRIER_RB + only6
    shared = {}                                            # slots with their sharing
    messages = {}                                          # slot -> control messages per RAT
    # Blocks per slot, and (cores, useful capacity, moved cores), which are assigned slot by slot
    decided = {slot + lead for slot in range(2 * len(plan)) for lead in plan[slot % len(plan)]}
    grants = {slot: list(fixed) for slot in range(max(map(max, filter(None, plan))))
              if slot not in decided}                      # the first slots come too early
    assigned, next_slot = {}, 0
    while next_slot in grants:
        assigned[next_slot] = limits.commit(grants[next_slot], kind(next_slot))
        next_slot += 1
    in_air = {}
    slots_of = [0, 0]                                      # counted slots per direction
    used_cores = used_banks = peak_soft = moves = 0

    for slot in range(cfg.slots):
        counted = slot >= cfg.warmup
        now = shared.pop(slot, kind(slot))
        # 1. HARQ results of an earlier slot
        for f, block, late, sent_in in in_air.pop(slot, ()):
            flow = flows[f]
            error = late or channel.random() < cfg.bler * cfg.harq_gain ** (block.tx - 1)
            if error and block.tx < cfg.max_tx:
                flow.retx.append(block)
            elif error:
                flow.lost += block.data
                flow.stat["lost"] += block.data * counted
            else:
                flow.delivered += block.data
                flow.stat["delivered"] += block.data * counted
                if counted:
                    for arrived, n in block.parts:
                        # The data is decoded here, even if the feedback comes later
                        delay = sent_in + FEEDBACK_DELAY - arrived
                        flow.latency[delay] = flow.latency.get(delay, 0) + n
        # The buffer reports sent in an uplink slot are known in the next slot
        if slot and kind(slot - 1).uplink:
            for flow in flows[2:]:
                flow.report(slot - 1)
        # 2. New traffic
        if loads:
            for f, load in enumerate(loads(slot)):
                flows[f].load = load * share[f >= 2]
        for f, flow in enumerate(flows):
            if arrivals is None:
                flow.arrive(slot, traffic[f], cfg.burst, counted)
            elif sum(arrivals.get(slot, ())[f:f + 1]):
                flow.add(slot, arrivals[slot][f], counted)
        # 3. Send this slot, using the split decided earlier
        rb, (cores, capacity, moved) = grants.pop(slot), assigned.pop(slot)
        messages.pop(slot - 1, None)
        banks = [limits.banks(r, rb[r], now) for r in (0, 1)]
        first_flow = 2 if now.uplink else 0
        # Downlink feedback needs an uplink slot. Uplink is decoded in the base station.
        known_at = slot + FEEDBACK_DELAY
        if cfg.tdd and not now.uplink:
            while not kind(known_at - 1).uplink:
                known_at += 1
        slots_of[now.uplink] += counted
        on_air, streams = list(fixed), list(fixed)
        for r in (0, 1):
            f = first_flow + r
            flow = flows[f]
            flow.sharing = now.sharing
            if control:
                flow.messages = messages.get(slot, (0, 0))[r]
            sent = flow.send(rb[r] - fixed[r], cfg.tb_rb)
            if control:
                flow.stat["served"] = flow.stat.get("served", 0) + flow.served * counted
            sent_rb = sum(b.rb for b in sent)
            on_air[r] += flow.width if cfg.beams > 1 else sent_rb
            streams[r] += sent_rb
            work = ((flow.dsp_blocks(sent) + fixed[r]) * CORES_PER_RB
                    * (cfg.cost5, cfg.cost6)[r] * now.core)
            noise = max(0.0, 1 + load_rng.gauss(0, 1) * cfg.jitter)
            late = work * noise > capacity[r] + 1e-9       # the DSP work misses its deadline
            for block in sent:
                block.tx += 1
                flow.stat["first"] += block.rb * counted * (block.tx == 1)
                flow.stat["data"] += block.data * counted * (block.tx == 1)
                in_air.setdefault(known_at, []).append((f, block, late, slot))
            flow.stat["sent"] += sent_rb * counted
            if cfg.beams > 1:
                flow.stat["blocks"] += flow.width * counted
            flow.stat["late"] += late * counted
        if counted:
            used_cores += sum(cores)
            moves += moved
            used_banks += sum(banks)
            # Soft values are kept from the first failure until the block is decoded.
            # With TDD, only uplink blocks are decoded in the base station.
            first_ul = 2 if cfg.tdd else 0
            peak_soft = max(peak_soft, sum(flow.retx_rb() for flow in flows[first_ul:]) + sum(
                b.rb for items in in_air.values() for f, b, *_ in items
                if b.tx > 1 and f >= first_ul))
        # 4. Decide the split of later slots from the demand known now
        for ahead in plan[slot % len(plan)]:
            target = kind(slot + ahead)
            need, prio = [], []

            def allow(devices, slot=slot, ahead=ahead, target=target):
                """Take control messages for the slot, and remember them until it is sent."""
                messages[slot + ahead] = control.assign(
                    slot + ahead, target.uplink, ahead, devices,
                    lambda up: [f.waiting_devices(up) for f in flows[2 * up:2 * up + 2]])
                return messages[slot + ahead]
            if cfg.beams > 1:
                coming = [[(g[r] - fixed[r], shared[t].sharing if t in shared else (1, 1.0),
                            messages[t][r] if t in messages else None)
                           for t, g in sorted(grants.items())
                           if kind(t).uplink == target.uplink] for r in (0, 1)]
                first_flow = 2 * target.uplink
                grants[slot + ahead], shared[slot + ahead] = arbitrate_beams(
                    flows[first_flow:first_flow + 2], coming, limits, slot % 2, target, levels,
                    allow if control else None)
            else:
                pair = flows[2 * target.uplink:2 * target.uplink + 2]
                # Blocks already granted for earlier slots of the same direction
                coming = [[g[r] - fixed[r] for t, g in grants.items()
                           if kind(t).uplink == target.uplink] for r in (0, 1)]
                wanted = [flow.demand(coming[r], target.uplink) for r, flow in enumerate(pair)]
                if control:
                    allowed = allow([flow.asked for flow in pair])
                    wanted = [flow.demand(coming[r], target.uplink, allowed[r])
                              for r, flow in enumerate(pair)]
                need, prio = [w[0] for w in wanted], [w[1] for w in wanted]
                grants[slot + ahead] = arbitrate(need, prio, limits, slot % 2, target)
            while next_slot in grants:
                assigned[next_slot] = limits.commit(
                    grants[next_slot], shared.get(next_slot, kind(next_slot)))
                next_slot += 1
        if trace is not None:
            trace.append(dict(slot=slot, uplink=now.uplink, rb=tuple(rb), cores=tuple(cores),
                              banks=tuple(banks), capacity=tuple(capacity), moved=moved,
                              need=tuple(need), prio=tuple(prio)))
        yield on_air, streams, flows

    n = cfg.slots - cfg.warmup
    result = {f.name: getattr(cfg, f.name) for f in fields(cfg)}
    for f, name in enumerate(("5g", "6g", "ul_5g", "ul_6g")):
        flow = flows[f] if f < len(flows) else Flow(0)     # no uplink without a pattern
        s = flow.stat
        in_flight = sum(b.data for items in in_air.values() for g, b, *_ in items if g == f)
        result.update({
            f"offered_{name}_gbps": s["offered"] * INFO_BITS_PER_RB / (n * SLOT_MS * 1e6),
            f"goodput_{name}_gbps": s["delivered"] * INFO_BITS_PER_RB / (n * SLOT_MS * 1e6),
            f"mean_{name}_ms": SLOT_MS * sum(k * v for k, v in flow.latency.items())
                               / max(1, sum(flow.latency.values())),
            f"p99_{name}_ms": SLOT_MS * percentile(flow.latency, 0.99)
                              if f < len(flows) else 0.0,
            f"retx_{name}": 1 - s["first"] / s["sent"] if s["sent"] else 0.0,
            f"loss_{name}": s["lost"] / max(1, s["lost"] + s["delivered"]),
            f"late_{name}": s["late"] / max(1, slots_of[f >= 2]),
            f"quality_{name}": s["data"] / s["first"] if s["first"] else 0.0,
            f"devices_{name}": s["sent"] / s["blocks"] if s["blocks"] else 1.0,
            f"queue_{name}_rb": flow.backlog(),
            f"balance_{name}": flow.offered - flow.delivered - flow.lost - flow.backlog()
                               - in_flight,
        })
    # Control messages that were used, as a share of what the regions can hold
    sent = sum(flow.stat.get("served", 0) for flow in flows)
    result["ctrl_use"] = (sent / (sum(control.size) * slots_of[0])
                          if control and all(regions) else 0.0)
    pools = 2 if cfg.policy == "P3" else 1
    result["avg_cores"] = used_cores / n
    result["core_use"] = used_cores / n / (cfg.cores * pools)
    result["moves_per_slot"] = moves / n
    result["avg_banks"] = used_banks / n
    result["peak_harq_mb"] = peak_soft * SOFT_BYTES_PER_RB / 1e6
    return result, flows


# --- Experiments ---------------------------------------------------------------

def experiments(base):
    """The experiments of the README, as {name: (title, columns that vary, configurations)}.

    Why: the README tables can be repeated with one command and always use the same settings.
    How: each configuration is a copy of base with a few changes. Options from the command line
    are part of base, so an experiment can also be run with, for example, another --burst.
    """
    # Shorter runs for beams, because they need more computing time. CM is not the limit
    wide = replace(base, slots=min(base.slots, 3000), warmup=min(base.warmup, 300), banks=60)
    # Control symbols of 5G and 6G, and their overlap
    regions = ((2, 2, 0.0), (2, 2, 0.5), (2, 2, 1.0))
    tdd = replace(base, tdd="DDDSU", load5=0.25, load6=0.25, ul5=0.15, ul6=0.15)
    return {
        "share": ("6G share of the traffic, at 80% total load", ("load6", "policy"),
                  [replace(base, policy=p, cores=10 if p == "P3" else 11,
                           load5=round(0.8 * (1 - s), 2), load6=round(0.8 * s, 2))
                   for s in (0.1, 0.5, 0.9) for p in ("P1", "P2", "P3")]),
        "cost": ("DSP cost of a 6G block, with 5G at 1.0", ("cost6",),
                 [replace(base, cost6=c) for c in (1.0, 1.25, 1.5, 1.75, 2.0)]),
        "pool": ("DSP pool size, with a 6G cost of 1.5", ("cores",),
                 [replace(base, cost6=1.5, cores=c) for c in (9, 10, 11, 12, 13, 14)]),
        "harq": ("First transmission error rate", ("bler",),
                 [replace(base, bler=b) for b in (0.0, 0.05, 0.1, 0.2, 0.3)]),
        "jitter": ("DSP load variation of 5%, with different headroom", ("headroom",),
                   [replace(base, jitter=0.05, headroom=h, cores=13)
                    for h in (0.0, 0.05, 0.1, 0.15)]),
        "switch": ("Time lost when a core moves, with P3 as the reference",
                   ("policy", "cores", "switch_us"),
                   [replace(base, policy="P3", cores=10)]
                   + [replace(base, cores=c, switch_us=u)
                      for c in (11, 12) for u in (0.0, 10.0, 25.0, 50.0, 75.0, 100.0)]),
        "switch-stress": ("Time lost when a core moves, at 86% load with large bursts",
                          ("policy", "cores", "switch_us"),
                          [replace(base, policy=p, cores=c, switch_us=u,
                                   load5=0.43, load6=0.43, burst=160.0)
                           for p, c, u in (("P3", 10, 0.0), ("P1", 11, 0.0), ("P1", 11, 50.0),
                                           ("P1", 11, 100.0), ("P1", 12, 100.0))]),
        "tdd": ("TDD pattern, at 80% load in each direction", ("tdd",),
                [replace(base, tdd=t) for t in ("DDDSU", "DDSUU", "DDDDDDDSUU")]),
        "uplink": ("Uplink load with DDDSU, equal for 5G and 6G", ("ul5", "ul6"),
                   [replace(base, tdd="DDDSU", ul5=u, ul6=u) for u in (0.2, 0.3, 0.4, 0.45)]),
        "tdd-share": ("Downlink mostly 5G, uplink mostly 6G, with DDDSU", ("policy", "cores"),
                      [replace(base, tdd="DDDSU", policy=p, cores=c, load5=0.72, load6=0.08,
                               ul5=0.08, ul6=0.72)
                       for p, c in (("P1", 11), ("P2", 11), ("P3", 10))]),
        "tdd-switch": ("The same traffic, when cores lose time as they move",
                       ("cores", "switch_us"),
                       [replace(base, tdd="DDDSU", cores=c, switch_us=u, load5=0.72, load6=0.08,
                                ul5=0.08, ul6=0.72)
                        for c, u in ((11, 0.0), (11, 10.0), (11, 25.0), (11, 50.0), (11, 100.0),
                                     (12, 50.0), (14, 50.0), (14, 100.0))]),
        "power": ("Limited device power in cells of different size, with 30% uplink load",
                  ("ul_power", "cell_m"),
                  [replace(base, tdd="DDDSU", ul5=0.15, ul6=0.15, ul_power=p, cell_m=m)
                   for p, m in ((0.0, 300.0), (23.0, 150.0), (23.0, 300.0), (26.0, 300.0),
                                (23.0, 500.0), (26.0, 500.0))]),
        "power-load": ("Uplink load with limited device power",
                       ("ul_power", "cell_m", "ul5", "ul6"),
                       [replace(base, tdd="DDDSU", ul5=u, ul6=u, ul_power=23.0, cell_m=m)
                        for m, u in ((150.0, 0.3), (150.0, 0.4), (300.0, 0.2), (300.0, 0.25),
                                     (300.0, 0.3), (500.0, 0.1), (500.0, 0.15), (500.0, 0.2))]),
        "power-quality": ("Lowest quality that the scheduler accepts, at 23 dBm and 300 m",
                          ("ul_quality",),
                          [replace(base, tdd="DDDSU", ul5=0.15, ul6=0.15, ul_power=23.0,
                                   ul_quality=q) for q in (0.05, 0.1, 0.25, 0.4, 0.6)]),
        "beams": ("DSP cores with beams, at 120% and 180% load",
                  ("load5", "load6", "beams", "cores"),
                  [replace(wide, load5=a, load6=a, beams=b, cores=c) for a, b, c in (
                      (0.6, 1, 11), (0.6, 2, 11), (0.6, 2, 20), (0.6, 2, 30), (0.6, 2, 42),
                      (0.9, 2, 42), (0.9, 4, 42), (0.9, 4, 80), (0.9, 4, 120), (0.9, 4, 170))]),
        "beams-memory": ("CM banks with beams, at 120% load and 42 cores", ("banks",),
                         [replace(wide, load5=0.6, load6=0.6, beams=2, cores=42, banks=n)
                          for n in (11, 16, 22)]),
        "beams-always": ("Sharing only when needed, or always, with 42 cores",
                         ("load5", "load6", "beams", "beam_always"),
                         [replace(wide, load5=a, load6=a, beams=b, beam_always=w, cores=42)
                          for a in (0.2, 0.4) for b, w in ((1, 0), (2, 0), (2, 1))]),
        "beams-isolation": ("Isolation between beams, at 160% load and 42 cores", ("beam_db",),
                            [replace(wide, load5=0.8, load6=0.8, beams=2, cores=42, beam_db=d)
                             for d in (15.0, 20.0, 25.0, 30.0)]),
        "neighbors": ("Load of the neighbor cells", ("load5", "load6", "nb_load"),
                      [replace(base, load5=a, load6=a, nb_load=n)
                       for a in (0.25, 0.3, 0.35) for n in (0.0, 0.2, 0.5, 0.8)]),
        "neighbors-border": ("Border between 5G and 6G in the neighbor cells, at 60% load",
                             ("nb_same_db", "nb_share6"),
                             [replace(base, load5=0.3, load6=0.3, nb_load=0.5, nb_same_db=d,
                                      nb_share6=x)
                              for d in (0.0, 3.0, 10.0) for x in (0.5, 0.65, 0.8, 1.0)]),
        "neighbors-uplink": ("Neighbor cells with DDDSU and 23 dBm devices",
                             ("cell_m", "nb_load"),
                             [replace(base, tdd="DDDSU", load5=0.25, load6=0.25, ul5=0.15,
                                      ul6=0.15, ul_power=23.0, cell_m=m, nb_load=n)
                              for m in (150.0, 300.0, 500.0) for n in (0.0, 0.5, 0.8)]),
        "neighbors-beams": ("Neighbor cells at 50% load, with beams in the own cell",
                            ("load5", "load6", "nb_load", "beams", "cores"),
                            [replace(wide, load5=0.4, load6=0.4, nb_load=n, beams=b, cores=c)
                             for n, b, c in ((0.0, 1, 11), (0.5, 1, 11), (0.5, 1, 42),
                                             (0.5, 2, 11), (0.5, 2, 20), (0.5, 2, 30),
                                             (0.5, 2, 42))]),
        "control": ("Control regions with DDDSU",
                    ("load5", "load6", "ctrl5", "ctrl6", "ctrl_overlap"),
                    [replace(tdd, load5=x, load6=x, ctrl5=a, ctrl6=b, ctrl_overlap=o)
                     for x in (0.25, 0.3, 0.35)
                     for a, b, o in ((0, 0, 0.0), (2, 0, 0.0), *regions)]),
        "control-burst": ("Size of a burst with control regions, at 50% downlink load",
                          ("burst", "ctrl5", "ctrl6", "ctrl_overlap"),
                          [replace(tdd, burst=n, ctrl5=a, ctrl6=b, ctrl_overlap=o)
                           for n in (40.0, 20.0, 10.0, 5.0) for a, b, o in regions]),
        "control-size": ("Size of a control message, at 50% downlink load",
                         ("ctrl_cce", "ctrl5", "ctrl6", "ctrl_overlap"),
                         [replace(tdd, ctrl_cce=n, ctrl5=a, ctrl6=b, ctrl_overlap=o)
                          for n in (2.0, 4.0, 8.0, 16.0) for a, b, o in regions]),
        "control-beams": ("Control regions with beams, at 100% load and 42 cores",
                          ("beams", "ctrl_cce", "ctrl5", "ctrl6", "ctrl_overlap"),
                          [replace(wide, load5=0.5, load6=0.5, beams=2, cores=42, ctrl_cce=n,
                                   ctrl5=a, ctrl6=b, ctrl_overlap=o)
                           for n, a, b, o in ((4.0, 0, 0, 0.0), (4.0, 2, 2, 0.0), (4.0, 2, 2, 1.0),
                                              (8.0, 2, 2, 0.0), (8.0, 2, 2, 1.0))]),
        "wide": ("6G carrier of 100 or 200 MHz, for different loads and pools",
                 ("load5", "load6", "mhz6", "cores"),
                 [replace(base, load5=a, load6=b, mhz6=w, cores=c, banks=c)
                  for a, b in ((0.4, 0.4), (0.6, 0.6), (0.4, 1.4))
                  for w, c in ((100, 11), (200, 11), (200, 14), (200, 17), (200, 20))]),
        "wide-weight": ("Guaranteed 6G share of the shared part, 200 MHz and 20 cores",
                        ("load5", "load6", "weight6"),
                        [replace(base, load5=a, load6=b, mhz6=200, cores=20, banks=20, weight6=w)
                         for a, b in ((0.75, 1.0), (0.85, 1.2)) for w in (0.0, 0.1, 0.25, 0.5)]),
        "wide-share": ("Users move from 5G to 6G, 200 MHz and 20 cores", ("load5", "load6"),
                       [replace(base, load5=a, load6=round(1.6 - a, 1), mhz6=200, cores=20,
                                banks=20, weight6=0.1) for a in (0.8, 0.6, 0.4, 0.2)]),
        "wide-tdd": ("6G carrier of 100 or 200 MHz with DDDSU", ("mhz6", "cores"),
                     [replace(base, tdd="DDDSU", load5=0.6, load6=1.0, ul5=0.4, ul6=1.0, mhz6=w,
                              cores=c, banks=c)
                      for w, c in ((100, 11), (200, 11), (200, 16), (200, 20))]),
    }


SHOW = (("goodput_5g_gbps", "5G Gbps", ".2f"), ("goodput_6g_gbps", "6G Gbps", ".2f"),
        ("p99_5g_ms", "5G p99 ms", ".1f"), ("p99_6g_ms", "6G p99 ms", ".1f"),
        ("retx_6g", "6G retx", ".1%"), ("late_5g", "5G late", ".2%"),
        ("late_6g", "6G late", ".2%"), ("avg_cores", "used cores", ".1f"),
        ("moves_per_slot", "moves/slot", ".2f"),
        ("peak_harq_mb", "HARQ MB", ".2f"))
SHOW_UL = (("goodput_ul_5g_gbps", "5G UL Gbps", ".2f"), ("goodput_ul_6g_gbps", "6G UL Gbps", ".2f"),
           ("p99_ul_5g_ms", "5G UL p99 ms", ".1f"), ("p99_ul_6g_ms", "6G UL p99 ms", ".1f"))
SHOW_BEAMS = (("offered_5g_gbps", "5G offered", ".2f"), ("offered_6g_gbps", "6G offered", ".2f"),
              ("devices_5g", "devices/block", ".2f"), ("quality_5g", "quality", ".0%"),
              ("avg_banks", "used banks", ".1f"))
SHOW_NEIGHBORS = (("quality_5g", "5G quality", ".0%"), ("quality_6g", "6G quality", ".0%"))
SHOW_POWER = (("quality_ul_5g", "5G UL quality", ".0%"), ("quality_ul_6g", "6G UL quality", ".0%"))


def run_many(configs, seeds):
    """Run every configuration with several seeds and average the numeric results.

    Why several seeds: one random run can be lucky. All configurations use the same seeds and
    so see the same traffic, which makes their differences meaningful.
    How: the runs are independent and are spread over the CPU cores. A row is marked as
    overload if a flow delivers less than 98% of its traffic. Its queue then keeps growing, and
    the latency depends on the length of the run.
    """
    jobs = [replace(c, seed=c.seed + i) for c in configs for i in range(seeds)]
    workers = max(1, min(len(jobs), (os.cpu_count() or 2) - 1))    # leave one CPU free
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(simulate, jobs))
    rows = []
    for i, cfg in enumerate(configs):
        group = done[i * seeds:(i + 1) * seeds]
        row = {k: sum(g[k] for g in group) / seeds if isinstance(group[0][k], (int, float))
               else group[0][k] for k in group[0]}
        row.update({f.name: getattr(cfg, f.name) for f in fields(cfg)})    # exact settings
        # Mark runs that cannot carry the traffic: latency then depends on run length
        row["overload"] = any(
            row[f"goodput_{r}_gbps"] < 0.98 * row[f"offered_{r}_gbps"]
            for r in ("5g", "6g", "ul_5g", "ul_6g"))
        rows.append(row)
    return rows


def print_table(title, keys, rows):
    """Print results as a Markdown table, ready to be copied into the README.

    keys are the settings that vary in this experiment. The uplink columns only appear if a
    TDD pattern is used.
    """
    show = SHOW + SHOW_UL if rows[0]["tdd"] else SHOW     # with TDD, the first ones are downlink
    if any(row["beams"] > 1 for row in rows):
        show += SHOW_BEAMS
    if any(row["ctrl5"] and row["ctrl6"] for row in rows):
        show += (("ctrl_use", "used control", ".0%"),)
    if any(row["nb_load"] for row in rows):
        show += SHOW_NEIGHBORS
    if any(row["ul_power"] for row in rows):
        show += SHOW_POWER
    print(f"\n{title}\n")
    print("| " + " | ".join([*keys, *(name for _, name, _ in show), "overload"]) + " |")
    print("|" + " ---: |" * (len(keys) + len(show) + 1))
    for row in rows:
        cells = [str(row[k]) for k in keys] + [format(row[k], f) for k, _, f in show]
        print("| " + " | ".join([*cells, "yes" if row["overload"] else "no"]) + " |")


def main():
    """Command line: read the settings, run one configuration or experiments, show results.

    The options are created from the fields of Config, so a new setting needs no extra code
    here.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for f in fields(Config):
        parser.add_argument(f"--{f.name}", type=type(f.default), default=f.default)
    parser.add_argument("--experiment", choices=[*experiments(Config()), "all"])
    parser.add_argument("--seeds", type=int, default=5, help="runs to average")
    parser.add_argument("--csv", help="write all results to this file")
    args = parser.parse_args()
    base = Config(**{f.name: getattr(args, f.name) for f in fields(Config)})
    plans = experiments(base)
    if args.experiment is None:
        plans = {"single": ("Single configuration", ("policy",), [base])}
    elif args.experiment != "all":
        plans = {args.experiment: plans[args.experiment]}
    saved = []
    for name, (title, keys, configs) in plans.items():
        rows = run_many(configs, args.seeds)
        print_table(title, keys, rows)
        saved += [{"experiment": name, **row} for row in rows]
    if args.csv:
        with open(args.csv, "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(saved[0]))
            writer.writeheader()
            writer.writerows(saved)


if __name__ == "__main__":
    sys.exit(main())
