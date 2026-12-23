#!/usr/bin/env python3
"""Slot-by-slot simulator for 5G/6G spectrum sharing (MRSS) on one baseband.

Models one shared carrier, a two-slot arbitration delay, HARQ retransmissions,
separate DSP and common memory (CM) costs for 5G and 6G, and the time lost when a
DSP core moves from one RAT to the other.
Needs only standard Python (3.9 or later). See README.md, section 11.3.

  python3 sim/mrss_sim.py                          # one run with default settings
  python3 sim/mrss_sim.py --load6 0.6 --cost6 1.5  # change settings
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

SLOT_MS = 0.5                  # 30 kHz subcarrier spacing
CARRIER_RB = 273               # 100 MHz at 30 kHz
CORES_PER_RB = 9.5 / 273       # DSP cores per resource block at cost 1.0
BANKS_PER_RB = 9.26 / 273      # 256 KB CM banks per buffer half at cost 1.0
INFO_BITS_PER_RB = 12 * 12 * 4 * 8 * 0.75   # 4 layers, 256-QAM, code rate 0.75
SOFT_BYTES_PER_RB = 12 * 12 * 4 * 8         # 8-bit soft values
GRANT_DELAY = 2                # demand reported in slot t is served in slot t + 2
WINDOW_US = SLOT_MS * 1000 * 32 / 125       # time the DSP stage has in each slot
FEEDBACK_DELAY = 2             # result of slot t is known at the start of slot t + 2
RATS = ("5G", "6G")


@dataclass(frozen=True)
class Config:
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


class Limits:
    """Tells whether a split of resource blocks fits the hardware."""

    def __init__(self, cfg):
        self.cfg = cfg
        plan = 1 + cfg.headroom
        self.core_cost = (CORES_PER_RB * cfg.cost5 * plan, CORES_PER_RB * cfg.cost6 * plan)
        self.bank_cost = (BANKS_PER_RB * cfg.cm5, BANKS_PER_RB * cfg.cm6)
        # Share of its window that a core loses when it moves. Only P1 moves cores.
        self.loss = cfg.switch_us / WINDOW_US if cfg.policy == "P1" else 0.0
        # Cores that hold the program of each RAT. A core stays until the other RAT needs it.
        self.owned = [cfg.cores - cfg.cores // 2, cfg.cores // 2]

    def cores(self, rat, rb):
        """Cores needed, including extra ones that make up for switching time."""
        work, owned = rb * self.core_cost[rat], self.owned[rat]
        if self.loss and work > owned:
            work = (work - owned * self.loss) / (1 - self.loss)
        return math.ceil(work - 1e-9)

    def commit(self, rb):
        """Assign cores for a decided split. Returns cores, useful capacity and moves."""
        cores = [self.cores(r, rb[r]) for r in (0, 1)]
        if self.cfg.policy != "P1":
            return cores, cores, 0
        moved = [max(0, cores[r] - self.owned[r]) for r in (0, 1)]
        capacity = [cores[r] - moved[r] * self.loss for r in (0, 1)]
        for r in (0, 1):
            self.owned[r] += moved[r] - moved[1 - r]
        return cores, capacity, sum(moved)

    def banks(self, rat, rb):
        return math.ceil(rb * self.bank_cost[rat] - 1e-9)

    def fit(self, rb):
        if rb[0] + rb[1] > CARRIER_RB:
            return False
        for use, size in ((self.cores, self.cfg.cores), (self.banks, self.cfg.banks)):
            a, b = use(0, rb[0]), use(1, rb[1])
            if self.cfg.policy == "P1" and a + b > size:
                return False
            if self.cfg.policy == "P2" and (a > size - size // 2 or b > size // 2):
                return False
            if self.cfg.policy == "P3" and (a > size or b > size):
                return False
        return True


def _largest(high, ok):
    """Largest n in 0..high with ok(n) true. ok must be monotonic and true for 0."""
    low = 0
    while low < high:
        mid = (low + high + 1) // 2
        if ok(mid):
            low = mid
        else:
            high = mid - 1
    return low


def _raise_to(rb, target, limits, first):
    """Raise both RATs toward target together, then one by one."""
    if limits.fit(target):
        return list(target)

    def mix(n):
        return [rb[r] + (target[r] - rb[r]) * n // 256 for r in (0, 1)]
    rb = mix(_largest(256, lambda n: limits.fit(mix(n))))
    for r in (first, 1 - first):
        def with_extra(n, r=r):
            return [rb[0] + n, rb[1]] if r == 0 else [rb[0], rb[1] + n]
        rb = with_extra(_largest(target[r] - rb[r], lambda n: limits.fit(with_extra(n))))
    return rb


def arbitrate(need, prio, limits, first=0):
    """Split one slot. need and prio are (5G, 6G) blocks, prio is part of need.

    Returns the blocks per RAT, including the fixed blocks. The rule is the one in
    README section 8.6: priority traffic, guaranteed shares, then lending.
    """
    cfg = limits.cfg
    fixed = [cfg.fixed5, cfg.fixed6]
    if not limits.fit(fixed):
        raise ValueError("fixed signals do not fit the hardware")
    full = [fixed[r] + need[r] for r in (0, 1)]
    rb = _raise_to(fixed, [fixed[r] + min(prio[r], need[r]) for r in (0, 1)], limits, first)
    left = CARRIER_RB - sum(rb)
    share6 = int(left * cfg.weight6)
    share = (left - share6, share6)
    rb = _raise_to(rb, [min(full[r], rb[r] + share[r]) for r in (0, 1)], limits, first)
    return _raise_to(rb, full, limits, first)


class Block:
    """One HARQ transport block: a list of (arrival slot, resource blocks)."""
    __slots__ = ("parts", "rb", "tx")

    def __init__(self, parts):
        self.parts, self.rb, self.tx = parts, sum(n for _, n in parts), 0


class Rat:
    """Traffic queue, HARQ state and statistics of one RAT."""

    def __init__(self, load):
        self.load = load
        self.queue, self.queued = deque(), 0
        self.retx = deque()
        self.offered = self.delivered = self.lost = 0      # resource blocks, all slots
        self.stat = dict(offered=0, delivered=0, lost=0, first=0, sent=0, late=0, active=0)
        self.latency = {}                                  # slots -> resource blocks

    def arrive(self, slot, rng, burst, counted):
        # Poisson number of arrivals, each with an exponential size
        limit, count, p = math.exp(-self.load * CARRIER_RB / burst), 0, rng.random()
        while p > limit:
            count, p = count + 1, p * rng.random()
        for _ in range(count):
            self.add(slot, max(1, round(rng.expovariate(1 / burst))), counted)

    def add(self, slot, rb, counted=True):
        self.queue.append([slot, rb])
        self.queued += rb
        self.offered += rb
        self.stat["offered"] += rb * counted

    def retx_rb(self):
        return sum(b.rb for b in self.retx)

    def send(self, grant, tb_rb):
        """Fill the grant: retransmissions first, then new data."""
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
            grant -= block.rb
            out.append(block)
        return out


def percentile(hist, q):
    total, seen = sum(hist.values()), 0
    for value in sorted(hist):
        seen += hist[value]
        if seen >= q * total:
            return value
    return float("nan")


def simulate(cfg, arrivals=None, trace=None):
    """Run one simulation and return a dict of results.

    arrivals: optional {slot: (5G blocks, 6G blocks)} that replaces random traffic.
    trace: optional list that receives one dict per slot.
    """
    if cfg.policy not in ("P1", "P2", "P3"):
        raise ValueError("policy must be P1, P2 or P3")
    if not 0 <= cfg.switch_us < WINDOW_US:
        raise ValueError(f"switch_us must be at least 0 and below {WINDOW_US:g}")
    if not 0 <= cfg.warmup < cfg.slots:
        raise ValueError("warmup must be shorter than the run")
    # Separate random streams, so that policies see the same traffic
    traffic = [random.Random(f"{cfg.seed}-traffic-{r}") for r in RATS]
    channel = random.Random(f"{cfg.seed}-channel")
    load_rng = random.Random(f"{cfg.seed}-load")
    limits = Limits(cfg)
    fixed = (cfg.fixed5, cfg.fixed6)
    rats = [Rat(cfg.load5), Rat(cfg.load6)]
    if not limits.fit(fixed):
        raise ValueError("fixed signals do not fit the hardware")
    # Each entry: blocks, cores, useful core capacity, cores that move
    grants = deque((list(fixed), *limits.commit(fixed)) for _ in range(GRANT_DELAY))
    in_air = {}
    used_cores = used_banks = peak_soft = moves = 0

    for slot in range(cfg.slots):
        counted = slot >= cfg.warmup
        # 1. HARQ results of an earlier slot
        for r, block, late in in_air.pop(slot, ()):
            rat = rats[r]
            error = late or channel.random() < cfg.bler * cfg.harq_gain ** (block.tx - 1)
            if error and block.tx < cfg.max_tx:
                rat.retx.append(block)
            elif error:
                rat.lost += block.rb
                rat.stat["lost"] += block.rb * counted
            else:
                rat.delivered += block.rb
                rat.stat["delivered"] += block.rb * counted
                if counted:
                    for arrived, n in block.parts:
                        delay = slot - arrived
                        rat.latency[delay] = rat.latency.get(delay, 0) + n
        # 2. New traffic
        for r, rat in enumerate(rats):
            if arrivals is None:
                rat.arrive(slot, traffic[r], cfg.burst, counted)
            elif arrivals.get(slot, (0, 0))[r]:
                rat.add(slot, arrivals[slot][r], counted)
        # 3. Send this slot, using the split decided two slots ago
        rb, cores, capacity, moved = grants.popleft()
        banks = [limits.banks(r, rb[r]) for r in (0, 1)]
        for r, rat in enumerate(rats):
            sent = rat.send(rb[r] - fixed[r], cfg.tb_rb)
            sent_rb = sum(b.rb for b in sent)
            work = (sent_rb + fixed[r]) * CORES_PER_RB * (cfg.cost5, cfg.cost6)[r]
            noise = max(0.0, 1 + load_rng.gauss(0, 1) * cfg.jitter)
            late = work * noise > capacity[r] + 1e-9       # the DSP work misses its deadline
            for block in sent:
                block.tx += 1
                rat.stat["first"] += block.rb * counted * (block.tx == 1)
                in_air.setdefault(slot + FEEDBACK_DELAY, []).append((r, block, late))
            rat.stat["sent"] += sent_rb * counted
            rat.stat["late"] += late * counted
        if counted:
            used_cores += sum(cores)
            moves += moved
            used_banks += sum(banks)
            # Soft values are kept from the first failure until the block is decoded
            peak_soft = max(peak_soft, sum(rat.retx_rb() for rat in rats) + sum(
                b.rb for items in in_air.values() for _, b, _ in items if b.tx > 1))
        # 4. Report demand and decide the split for slot + 2
        need, prio = [], []
        for r, rat in enumerate(rats):
            coming = grants[0][0][r] - fixed[r]            # already granted for the next slot
            again = rat.retx_rb()
            need.append(max(0, again + rat.queued - coming))
            prio.append(max(0, again - coming))
        split = arbitrate(need, prio, limits, first=slot % 2)
        grants.append((split, *limits.commit(split)))
        if trace is not None:
            trace.append(dict(slot=slot, rb=tuple(rb), cores=tuple(cores), banks=tuple(banks),
                              capacity=tuple(capacity), moved=moved,
                              need=tuple(need), prio=tuple(prio)))

    n = cfg.slots - cfg.warmup
    result = {f.name: getattr(cfg, f.name) for f in fields(cfg)}
    for name, rat in zip(("5g", "6g"), rats):
        s = rat.stat
        in_flight = sum(b.rb for items in in_air.values() for r, b, _ in items if rats[r] is rat)
        result.update({
            f"offered_{name}_gbps": s["offered"] * INFO_BITS_PER_RB / (n * SLOT_MS * 1e6),
            f"goodput_{name}_gbps": s["delivered"] * INFO_BITS_PER_RB / (n * SLOT_MS * 1e6),
            f"mean_{name}_ms": SLOT_MS * sum(k * v for k, v in rat.latency.items())
                               / max(1, sum(rat.latency.values())),
            f"p99_{name}_ms": SLOT_MS * percentile(rat.latency, 0.99),
            f"retx_{name}": 1 - s["first"] / s["sent"] if s["sent"] else 0.0,
            f"loss_{name}": s["lost"] / max(1, s["lost"] + s["delivered"]),
            f"late_{name}": s["late"] / n,
            f"queue_{name}_rb": rat.queued + rat.retx_rb(),
            f"balance_{name}": rat.offered - rat.delivered - rat.lost - rat.queued
                               - rat.retx_rb() - in_flight,
        })
    pools = 2 if cfg.policy == "P3" else 1
    result["avg_cores"] = used_cores / n
    result["core_use"] = used_cores / n / (cfg.cores * pools)
    result["moves_per_slot"] = moves / n
    result["avg_banks"] = used_banks / n
    result["peak_harq_mb"] = peak_soft * SOFT_BYTES_PER_RB / 1e6
    return result


# --- Experiments ---------------------------------------------------------------

def experiments(base):
    """Each experiment: (title, columns that vary, list of configurations)."""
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
    }


SHOW = (("goodput_5g_gbps", "5G Gbps", ".2f"), ("goodput_6g_gbps", "6G Gbps", ".2f"),
        ("p99_5g_ms", "5G p99 ms", ".1f"), ("p99_6g_ms", "6G p99 ms", ".1f"),
        ("retx_6g", "6G retx", ".1%"), ("late_5g", "5G late", ".2%"),
        ("late_6g", "6G late", ".2%"), ("avg_cores", "used cores", ".1f"),
        ("moves_per_slot", "moves/slot", ".2f"),
        ("peak_harq_mb", "HARQ MB", ".2f"))


def run_many(configs, seeds):
    """Run every configuration with several seeds and average the numeric results."""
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
            row[f"goodput_{r}_gbps"] < 0.98 * row[f"offered_{r}_gbps"] for r in ("5g", "6g"))
        rows.append(row)
    return rows


def print_table(title, keys, rows):
    print(f"\n{title}\n")
    print("| " + " | ".join([*keys, *(name for _, name, _ in SHOW), "overload"]) + " |")
    print("|" + " ---: |" * (len(keys) + len(SHOW) + 1))
    for row in rows:
        cells = [str(row[k]) for k in keys] + [format(row[k], f) for k, _, f in SHOW]
        print("| " + " | ".join([*cells, "yes" if row["overload"] else "no"]) + " |")


def main():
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
