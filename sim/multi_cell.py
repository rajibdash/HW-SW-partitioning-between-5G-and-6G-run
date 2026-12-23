"""Simulator for seven neighbor cells that each run their own MRSS arbitrator.

Why: in mrss_sim.py, the neighbors have a fixed load and a fixed border between 5G and 6G. In a
real network, every cell moves its border all the time. A block can then have 5G in one cell and
6G in the next, and a receiver suppresses this interference less well. This program shows
whether cells should agree on a common border or each choose freely.
How: seven cells run side by side, slot by slot. Each has its own traffic, DSP pool, memory and
arbitrator, all from mrss_sim.py. The blocks that a cell sends become interference in the others.

Examples:
  python3 sim/multi_cell.py                                         # every cell decides freely
  python3 sim/multi_cell.py --border common --margin 27             # a common border
  python3 sim/multi_cell.py --experiment all                        # all tables of the README

Author: Rajib Dash
"""
import argparse
import csv
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, fields, replace

if sys.version_info < (3, 11):
    sys.exit("This simulator needs Python 3.11 or later.")

from models.neighbors import SITES, LiveNeighbors
from mrss_sim import CARRIER_RB, SLOT_MS, Config, Limits, percentile, run_cell

CELLS = 7
# Neighbor in direction k (30, 90, ... 330 degrees) of cell c is cell (c + NEXT[k]) % 7. The
# pattern of seven cells is repeated in all directions, so no cell is at the edge of the network.
NEXT = (1, 3, 2, 6, 4, 5)
WINDOW = 20                    # slots over which a base station averages the interference
SMALLEST = 27                  # a common border leaves each RAT at least 10% of the carrier
BORDERS = ("free", "fixed", "common")


@dataclass(frozen=True)
class Network:
    """All settings of one run. Each one is also a command line option.

    The loads are the same in all cells. Only the mix of 5G and 6G can differ.
    """

    border: str = "free"       # free: each cell decides alone, fixed: same border at weight6,
                               # common: same border, moved with the traffic of all cells
    margin: int = 0            # blocks by which a cell may cross a fixed or common border
    update_ms: float = 100.0   # time between two updates of a common border
    load: float = 0.4          # new traffic of both RATs, as a share of the carrier
    share6: float = 0.5        # 6G part of the traffic, on average
    spread: float = 0.0        # difference between cells: from share6 - spread to share6 + spread
    swing: float = 0.0         # change over time: share6 moves up and down by this much
    swing_ms: float = 1000.0   # length of one such cycle
    same_db: float = 3.0       # suppression of interference from the same RAT
    beam_db: float = 25.0      # how much weaker a beam is outside of its own direction
    cell_m: float = 300.0      # cell radius in meters
    weight6: float = 0.5       # guaranteed 6G share of the shared blocks in each cell
    cost6: float = 1.0         # DSP cost of a 6G block, relative to 5G
    cores: int = 11            # DSP pool of each cell
    banks: int = 11            # CM banks per buffer half of each cell
    burst: float = 40          # mean size of one arrival, in resource blocks
    slots: int = 6000
    warmup: int = 600          # slots left out of the statistics
    seed: int = 1

    def check(self):
        """Refuse settings that make no sense."""
        if self.border not in BORDERS:
            raise ValueError(f"border must be one of {', '.join(BORDERS)}")
        if self.margin < 0 or self.update_ms < SLOT_MS or self.swing_ms <= 0 or self.load < 0:
            raise ValueError("margin and load must be at least 0, update_ms at least one slot, "
                             "and swing_ms positive")
        if self.spread < 0 or self.swing < 0 or not (
                self.spread + self.swing <= self.share6 <= 1 - self.spread - self.swing):
            raise ValueError("share6 with spread and swing must stay between 0 and 1")

    def loads(self, cell):
        """The function slot -> (load5, load6) of one cell, for run_cell().

        The 6G shares of the cells are spread evenly. All cells swing at the same time, as
        when users of a whole area change their behavior.
        """
        middle = self.share6 + self.spread * (2 * cell / (CELLS - 1) - 1)

        def at(slot):
            """Loads of one slot."""
            share = middle + self.swing * math.sin(2 * math.pi * slot * SLOT_MS / self.swing_ms)
            share = min(1.0, max(0.0, share))
            return self.load * (1 - share), self.load * share
        return at


class BorderLimits(Limits):
    """The hardware limits of a cell, and a border that its RATs may not cross.

    Why here: the arbitrator only asks whether a split fits. A border is therefore one more limit,
    and the decision rule itself does not change.
    """

    def __init__(self, cfg):
        """Start without a border."""
        super().__init__(cfg)
        self.most = (CARRIER_RB, CARRIER_RB)

    def set_border(self, border, margin):
        """Allow 5G the first "border" blocks and 6G the rest, both plus the margin."""
        self.most = (border + margin, CARRIER_RB - border + margin)

    def fit(self, rb, slot):
        """True if the split respects the border and fits the hardware."""
        return rb[0] <= self.most[0] and rb[1] <= self.most[1] and super().fit(rb, slot)


def overlap(own, other):
    """Blocks of one cell that a neighbor also uses, as ((same RAT, other RAT) per own RAT).

    own and other are the blocks of (5G, 6G). In every cell, 5G fills the carrier from the lower
    end and 6G from the upper end. Example with 273 blocks: 5G on 200 blocks here and 6G on 100
    blocks next door meet on 27 blocks.
    """
    return tuple((min(own[r], other[r]), max(0, own[r] + other[1 - r] - CARRIER_RB))
                 for r in (0, 1))


class Meter:
    """Measures how much one cell is disturbed by its six neighbors.

    Why an average: a base station chooses the data rate of a device from measurements of the
    last milliseconds. It cannot know what its neighbors will send in the next slot.
    How: exponential averages of the own blocks and of the common blocks. Their ratio is
    the part of the own blocks on which a neighbor is active.
    """

    def __init__(self, net):
        """Create the LiveNeighbors of both RATs, which the devices of the cell will use."""
        self.live = [LiveNeighbors(0.0, net.cell_m, net.beam_db, 64, net.same_db)
                     for _ in (0, 1)]
        self.own = [0.0, 0.0]
        self.hits = [[[0.0, 0.0] for _ in range(SITES)] for _ in (0, 1)]
        self.total = [0, 0, 0]                             # own blocks, same RAT, other RAT

    def slot(self, own, others, counted):
        """Take one slot into account. others are the blocks of the six neighbors."""
        keep = 1 - 1 / WINDOW
        for r in (0, 1):
            self.own[r] = self.own[r] * keep + own[r]
        for site, other in enumerate(others):
            for r, both in enumerate(overlap(own, other)):
                hit = self.hits[r][site]
                hit[0] = hit[0] * keep + both[0]
                hit[1] = hit[1] * keep + both[1]
                busy = hit[0] + hit[1]
                self.live[r].seen[site] = ((min(1.0, busy / self.own[r]), hit[1] / busy)
                                           if busy else (0.0, 0.0))
                if counted:
                    self.total[1] += both[0]
                    self.total[2] += both[1]
        self.total[0] += sum(own) * SITES * counted


def new_border(arrived, waiting, slots, old):
    """Position of a common border, from the traffic of all cells as (5G, 6G) sums.

    arrived is the new data since the last update, waiting the data in the queues now, and
    slots the length of the period. old is kept if there is no traffic at all.

    Why not the demand reports: they count waiting data again in every slot. A RAT with a queue
    would get far too much, the other one would build a queue, and the border would swing back
    and forth.
    How: each RAT needs a rate that serves its new traffic and also clears its queue within one
    period. The carrier is divided in proportion to these rates.
    """
    rate = [(arrived[r] + waiting[r]) / slots for r in (0, 1)]
    if not sum(rate):
        return old
    return min(CARRIER_RB - SMALLEST, max(SMALLEST, round(CARRIER_RB * rate[0] / sum(rate))))


def simulate(net, timeline=None):
    """Run all cells and return a dict of results.

    How: in each slot, all cells send with the splits that their arbitrators decided two slots
    earlier. Then the interference between them is measured and used for the next devices. A
    common border is updated from the traffic of all cells, and reaches every arbitrator
    before its next decision.

    timeline: optional list that receives one dict per slot, with the border, the blocks of all
    cells, and the traffic.
    """
    net.check()
    cfg = Config(slots=net.slots, warmup=net.warmup, weight6=net.weight6, cost6=net.cost6,
                 cores=net.cores, banks=net.banks, burst=net.burst,
                 load5=net.load * (1 - net.share6), load6=net.load * net.share6)
    limits, meters, cells = [], [], []
    loads = [net.loads(c) for c in range(CELLS)]
    for c in range(CELLS):
        # Every cell has other random numbers, and the same ones for each kind of border
        own = replace(cfg, seed=f"{net.seed}-cell-{c}")
        limits.append(BorderLimits(own))
        meters.append(Meter(net))
        cells.append(run_cell(own, limits=limits[c], live=meters[c].live, loads=loads[c]))
    border = None
    if net.border != "free":
        border = round(CARRIER_RB * (1 - net.weight6))
        border = min(CARRIER_RB - SMALLEST, max(SMALLEST, border))
        for limit in limits:
            limit.set_border(border, net.margin)
    period = max(1, round(net.update_ms / SLOT_MS))
    before, path = [0, 0], 0
    for slot in range(net.slots):
        steps = [next(cell) for cell in cells]
        blocks = [on_air for on_air, _ in steps]
        flows = [pair for _, pair in steps]
        for c, meter in enumerate(meters):
            meter.slot(blocks[c], [blocks[(c + k) % CELLS] for k in NEXT], slot >= net.warmup)
        if timeline is not None:
            timeline.append(dict(slot=slot, border=border, blocks=blocks,
                                 loads=[load(slot) for load in loads]))
        if net.border == "common" and (slot + 1) % period == 0:
            total = [sum(pair[r].offered for pair in flows) for r in (0, 1)]
            waiting = [sum(pair[r].backlog() for pair in flows) for r in (0, 1)]
            target = new_border([total[r] - before[r] for r in (0, 1)], waiting, period, border)
            before, path, border = total, path + abs(target - border), target
            for limit in limits:
                limit.set_border(border, net.margin)
    return summary(net, cells, meters, path)


def summary(net, cells, meters, path):
    """Finish all cells and combine their results.

    The latency of a RAT covers the data of all cells together. The worst cell is shown too,
    because a good average can hide a cell that suffers.
    """
    done = []
    for cell in cells:
        try:
            next(cell)
        except StopIteration as end:
            done.append(end.value)
    results = [result for result, _ in done]
    out = {f.name: getattr(net, f.name) for f in fields(net)}
    for r, name in enumerate(("5g", "6g")):
        together = {}
        for _, flows in done:
            for delay, n in flows[r].latency.items():
                together[delay] = together.get(delay, 0) + n
        stats = [flows[r].stat for _, flows in done]
        out[f"p99_{name}_ms"] = SLOT_MS * percentile(together, 0.99) if together else 0.0
        out[f"quality_{name}"] = sum(s["data"] for s in stats) / max(1, sum(
            s["first"] for s in stats))
        out[f"offered_{name}_gbps"] = sum(x[f"offered_{name}_gbps"] for x in results) / CELLS
        out[f"goodput_{name}_gbps"] = sum(x[f"goodput_{name}_gbps"] for x in results) / CELLS
        out[f"balance_{name}"] = max((abs(x[f"balance_{name}"]) for x in results))
    # A cell is overloaded if one of its RATs delivers less than 98% of its traffic
    out["overloaded"] = sum(any(x[f"goodput_{n}_gbps"] < 0.98 * x[f"offered_{n}_gbps"]
                                for n in ("5g", "6g")) for x in results)
    out["worst_ms"] = max(x[f"p99_{n}_ms"] for x in results for n in ("5g", "6g")
                          if x[f"offered_{n}_gbps"]) if net.load else 0.0
    out["avg_cores"] = sum(x["avg_cores"] for x in results) / CELLS
    out["late"] = sum(x[f"late_{n}"] for x in results for n in ("5g", "6g")) / CELLS / 2
    own, same, other = (sum(m.total[i] for m in meters) for i in range(3))
    out["busy"] = own / SITES / CELLS / CARRIER_RB / (net.slots - net.warmup)
    out["met_same"], out["met_other"] = same / own, other / own
    out["border_path"] = path / (net.slots * SLOT_MS / 1000)       # blocks per second
    return out


# --- Experiments ---------------------------------------------------------------


def experiments(base):
    """The experiments of the README, as {name: (title, columns that vary, configurations)}."""
    kinds = [replace(base, border="free"), replace(base, border="fixed"),
             replace(base, border="common"), replace(base, border="common", margin=27)]
    keys = ("load", "border", "margin")
    return {
        "border": ("Border rules, with the same traffic mix in all cells", keys,
                   [replace(k, load=x) for x in (0.4, 0.45, 0.5) for k in kinds]),
        "mix": ("Border rules, with 20% to 80% 6G traffic in different cells", keys,
                [replace(k, load=x, spread=0.3) for x in (0.3, 0.35, 0.4) for k in kinds]),
        "margin": ("Blocks by which a cell may cross the common border, with 20% to 80% 6G",
                   ("margin",),
                   [replace(base, border="common", load=0.4, spread=0.3, margin=m)
                    for m in (0, 27, 55, 82, 137, 273)]),
        "change": ("Traffic in all cells that swings between 20% and 80% 6G every second",
                   ("border", "margin", "update_ms"),
                   [replace(k, load=0.4, swing=0.3) for k in kinds[:2]]
                   + [replace(base, border="common", load=0.4, swing=0.3, margin=m, update_ms=u)
                      for m in (0, 27) for u in (10.0, 50.0, 100.0, 500.0)]),
        "receiver": ("Better receivers: the same RAT is suppressed by 10 dB", ("spread", *keys),
                     [replace(k, same_db=10.0, load=x, spread=s)
                      for s, x in ((0.0, 0.6), (0.3, 0.4), (0.3, 0.5)) for k in kinds]),
    }


SHOW = (("p99_5g_ms", "5G p99 ms", ".1f"), ("p99_6g_ms", "6G p99 ms", ".1f"),
        ("worst_ms", "worst cell ms", ".1f"), ("overloaded", "overloaded cells", ".1f"),
        ("quality_5g", "5G quality", ".0%"), ("quality_6g", "6G quality", ".0%"),
        ("busy", "blocks used", ".0%"), ("met_same", "meets same RAT", ".1%"),
        ("met_other", "meets other RAT", ".1%"), ("avg_cores", "used cores", ".1f"))


def run_many(configs, seeds):
    """Run every configuration with several seeds, spread over the CPU cores, and average.

    All configurations use the same seeds, so they see the same traffic.
    """
    jobs = [replace(c, seed=c.seed + i) for c in configs for i in range(seeds)]
    workers = max(1, min(len(jobs), (os.cpu_count() or 2) - 1))    # leave one CPU free
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(simulate, jobs))
    rows = []
    for i, net in enumerate(configs):
        group = done[i * seeds:(i + 1) * seeds]
        row = {k: v if isinstance(v, str) else sum(g[k] for g in group) / seeds
               for k, v in group[0].items()}
        row.update({f.name: getattr(net, f.name) for f in fields(net)})    # exact settings
        rows.append(row)
    return rows


def print_table(title, keys, rows):
    """Print results as a Markdown table. keys are the settings that vary."""
    print(f"\n{title}\n")
    print("| " + " | ".join([*keys, *(name for _, name, _ in SHOW)]) + " |")
    print("|" + " ---: |" * (len(keys) + len(SHOW)))
    for row in rows:
        print("| " + " | ".join([str(row[k]) for k in keys]
                                + [format(row[k], f) for k, _, f in SHOW]) + " |", flush=True)


def main():
    """Command line: read the settings, run one configuration or experiments, show results."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for f in fields(Network):
        parser.add_argument(f"--{f.name}", type=type(f.default), default=f.default,
                            choices=BORDERS if f.name == "border" else None)
    parser.add_argument("--experiment", choices=[*experiments(Network()), "all"])
    parser.add_argument("--seeds", type=int, default=3, help="runs to average")
    parser.add_argument("--csv", help="write all results to this file")
    args = parser.parse_args()
    base = Network(**{f.name: getattr(args, f.name) for f in fields(Network)})
    try:
        base.check()
    except ValueError as error:
        parser.error(str(error))
    plans = experiments(base)
    if args.experiment is None:
        plans = {"single": ("Single configuration", ("border", "margin"), [base])}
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
