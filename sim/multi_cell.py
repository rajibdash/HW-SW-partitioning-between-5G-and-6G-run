"""Simulator for seven neighbor cells that each run their own MRSS arbitrator.

Why: in mrss_sim.py, the neighbors have a fixed load and a fixed border between 5G and 6G. In a
real network, every cell moves its border all the time. A block can then have 5G in one cell and
6G in the next, and a receiver suppresses this interference less well. This program shows
whether cells should agree on a common border or each choose freely.
How: seven cells run side by side, slot by slot. Each has its own traffic, DSP pool, memory and
arbitrator, all from mrss_sim.py. The blocks that a cell sends become interference in the others.
With --tdd, this is done for downlink and uplink, and with --beams, devices share blocks.

Examples:
  python3 sim/multi_cell.py                                         # every cell decides freely
  python3 sim/multi_cell.py --border common --margin 27             # a common border
  python3 sim/multi_cell.py --tdd DDDSU --load 0.3 --ul_load 0.2    # downlink and uplink
  python3 sim/multi_cell.py --beams 2 --cores 30 --banks 40         # two devices per block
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

from models.beams import sharing_levels
from models.neighbors import SITES, LiveNeighbors
from mrss_sim import CARRIER_RB, SLOT_MS, Config, Limits, frame, percentile, run_cell

CELLS = 7
# Neighbor in direction k (30, 90, ... 330 degrees) of cell c is cell (c + NEXT[k]) % 7. The
# pattern of seven cells is repeated in all directions, so no cell is at the edge of the network.
NEXT = (1, 3, 2, 6, 4, 5)
WINDOW = 20                    # slots over which a base station averages the interference
SMALLEST = 27                  # a common border leaves each RAT at least 10% of the carrier
BORDERS = ("free", "fixed", "common")
DOWN, UP = ("5g", "6g"), ("ul_5g", "ul_6g")     # names of the flows in the results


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
    tdd: str = ""              # slot pattern of all cells such as DDDSU, empty for downlink only
    ul_load: float = 0.2       # new uplink traffic, as a share of the uplink slots (with tdd)
    ul_power: float = 23.0     # transmit power of a device in dBm (with tdd)
    beams: int = 1             # devices that can share a block in every cell: 1, 2 or 4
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
        if self.tdd and (self.ul_load < 0 or self.ul_power <= 0):
            raise ValueError("ul_load must be at least 0, and ul_power positive")
        sharing_levels(self.beams)                         # these two refuse wrong values
        frame(self.config())

    def config(self):
        """The settings of a single cell for mrss_sim.py, without its seed."""
        up = {"tdd": self.tdd, "ul5": self.ul_load * (1 - self.share6),
              "ul6": self.ul_load * self.share6, "ul_power": self.ul_power} if self.tdd else {}
        return Config(slots=self.slots, warmup=self.warmup, weight6=self.weight6,
                      cost6=self.cost6, cores=self.cores, banks=self.banks, burst=self.burst,
                      load5=self.load * (1 - self.share6), load6=self.load * self.share6,
                      cell_m=self.cell_m, beam_db=self.beam_db, beams=self.beams, **up)

    def loads(self, cell):
        """The function slot -> loads of one cell, for run_cell(): (load5, load6), and with TDD
        also the two for uplink. Both directions have the same 6G share.

        The 6G shares of the cells are spread evenly. All cells swing at the same time, as
        when users of a whole area change their behavior.
        """
        middle = self.share6 + self.spread * (2 * cell / (CELLS - 1) - 1)

        def at(slot):
            """Loads of one slot."""
            share = middle + self.swing * math.sin(2 * math.pi * slot * SLOT_MS / self.swing_ms)
            share = min(1.0, max(0.0, share))
            down = self.load * (1 - share), self.load * share
            return (*down, self.ul_load * (1 - share), self.ul_load * share) if self.tdd else down
        return at


class BorderLimits(Limits):
    """The hardware limits of a cell, and a border that its RATs may not cross.

    Why here: the arbitrator only asks whether a split fits. A border is therefore one more limit,
    and the decision rule itself does not change. Downlink and uplink have separate borders,
    because their traffic can differ. In the short S slot, a border keeps its relative place.
    """

    def __init__(self, cfg):
        """Start without a border."""
        super().__init__(cfg)
        self.most = [(CARRIER_RB, CARRIER_RB)] * 2         # downlink, uplink

    def set_border(self, border, margin, uplink=False):
        """Allow 5G the first "border" blocks and 6G the rest, both plus the margin."""
        self.most[uplink] = (border + margin, CARRIER_RB - border + margin)

    def fit(self, rb, slot):
        """True if the split respects the border and fits the hardware."""
        most = self.most[slot.uplink]
        return all(rb[r] <= most[r] * slot.carrier // CARRIER_RB
                   for r in (0, 1)) and super().fit(rb, slot)


def overlap(own, other, carrier=CARRIER_RB, fixed=(0, 0)):
    """Data blocks of one cell that a neighbor also uses, as ((same RAT, other RAT) per own RAT).

    own and other are the blocks of (5G, 6G). In every cell, 5G fills the carrier from the lower
    end and 6G from the upper end. Example with 273 blocks: 5G on 200 blocks here and 6G on 100
    blocks next door meet on 27 blocks. carrier is the size of the slot, which is smaller for S.
    fixed are the first blocks of each RAT, which carry fixed signals in all cells. They always
    meet each other, but they do not disturb data, so they are not counted.
    """
    return tuple((max(0, min(own[r], other[r]) - fixed[r]), max(0, own[r] + other[1 - r] - carrier))
                 for r in (0, 1))


class Meter:
    """Measures how much one cell is disturbed by its six neighbors, in one direction.

    All cells use the same TDD pattern, so downlink only meets downlink, and uplink only uplink.

    Why an average: a base station chooses the data rate of a device from measurements of the
    last milliseconds. It cannot know what its neighbors will send in the next slot.
    How: exponential averages of the own data blocks and of the common ones. Their ratio is
    the part of the own data blocks on which a neighbor is active. Without own data, the last
    ratio stays valid, because both averages shrink in the same way.
    """

    def __init__(self, net, fixed=(0, 0)):
        """Create the LiveNeighbors of both RATs, which the devices of the cell will use."""
        self.live = [LiveNeighbors(0.0, net.cell_m, net.beam_db, 64, net.same_db)
                     for _ in (0, 1)]
        self.fixed = fixed                                 # blocks with fixed signals
        self.own = [0.0, 0.0]
        self.hits = [[[0.0, 0.0] for _ in range(SITES)] for _ in (0, 1)]
        self.shared = [[0.0, 0.0] for _ in range(SITES)]   # blocks and streams of a neighbor
        self.total = [0, 0, 0, 0, 0]   # own data, same RAT, other RAT, all own blocks, carrier

    def slot(self, own, others, counted, streams=None, carrier=CARRIER_RB):
        """Take one slot into account. others are the blocks of the six neighbors.

        streams are the blocks of the neighbors, counted once for each device on them.
        """
        keep = 1 - 1 / WINDOW
        for r in (0, 1):
            self.own[r] = self.own[r] * keep + own[r] - self.fixed[r]
        for site, other in enumerate(others):
            beams = 1.0
            if streams:
                use = self.shared[site]
                use[0] = use[0] * keep + sum(other)
                use[1] = use[1] * keep + sum(streams[site])
                beams = use[1] / use[0]
            for r, both in enumerate(overlap(own, other, carrier, self.fixed)):
                hit = self.hits[r][site]
                hit[0] = hit[0] * keep + both[0]
                hit[1] = hit[1] * keep + both[1]
                busy = hit[0] + hit[1]
                self.live[r].seen[site] = ((min(1.0, busy / self.own[r]), hit[1] / busy, beams)
                                           if busy else (0.0, 0.0, beams))
                if counted:
                    self.total[1] += both[0]
                    self.total[2] += both[1]
        self.total[0] += (sum(own) - sum(self.fixed)) * SITES * counted
        self.total[3] += sum(own) * SITES * counted
        self.total[4] += carrier * SITES * counted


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

    timeline: optional list that receives one dict per slot, with the direction, the border for
    it, the blocks of all cells, and the traffic.
    """
    net.check()
    cfg = net.config()
    pattern = frame(cfg)[0]
    directions = (False, True) if net.tdd else (False,)
    limits, meters, cells = [], [], []
    loads = [net.loads(c) for c in range(CELLS)]
    for c in range(CELLS):
        # Every cell has other random numbers, and the same ones for each kind of border
        own = replace(cfg, seed=f"{net.seed}-cell-{c}")
        limits.append(BorderLimits(own))
        meters.append([Meter(net, (cfg.fixed5, cfg.fixed6)) for _ in directions])
        live = [neighbors for meter in meters[c] for neighbors in meter.live]
        cells.append(run_cell(own, limits=limits[c], live=live, loads=loads[c]))
    borders = [None for _ in directions]

    def move(up, border):
        """Give all cells the same border for one direction."""
        borders[up] = border
        for limit in limits:
            limit.set_border(border, net.margin, up)
    if net.border != "free":
        border = round(CARRIER_RB * (1 - net.weight6))
        for up in directions:
            move(up, min(CARRIER_RB - SMALLEST, max(SMALLEST, border)))
    period = max(1, round(net.update_ms / SLOT_MS))
    before, path = [0, 0, 0, 0], 0
    for slot in range(net.slots):
        blocks, streams, flows = zip(*(next(cell) for cell in cells))
        now = pattern[slot % len(pattern)]
        for c, meter in enumerate(meters):
            near = [(c + k) % CELLS for k in NEXT]
            meter[now.uplink].slot(blocks[c], [blocks[n] for n in near], slot >= net.warmup,
                                   [streams[n] for n in near] if net.beams > 1 else None,
                                   now.carrier)
        if timeline is not None:
            timeline.append(dict(slot=slot, uplink=now.uplink, border=borders[now.uplink],
                                 carrier=now.carrier, blocks=blocks, streams=streams,
                                 loads=[load(slot) for load in loads]))
        if net.border == "common" and (slot + 1) % period == 0:
            for up in directions:
                pair = (2 * up, 2 * up + 1)
                total = [sum(cell[f].offered for cell in flows) for f in pair]
                waiting = [sum(cell[f].backlog() for cell in flows) for f in pair]
                target = new_border([total[r] - before[pair[r]] for r in (0, 1)], waiting,
                                    period, borders[up])
                before[2 * up:2 * up + 2] = total
                path += abs(target - borders[up])
                move(up, target)
    return summary(net, cells, meters, path)


def summary(net, cells, meters, path):
    """Finish all cells and combine their results.

    The latency of a RAT covers the data of all cells together. The worst cell is shown too,
    because a good average can hide a cell that suffers. Uplink results have "ul" in their name.
    """
    done = []
    for cell in cells:
        try:
            next(cell)
        except StopIteration as end:
            done.append(end.value)
    results = [result for result, _ in done]
    out = {f.name: getattr(net, f.name) for f in fields(net)}
    for f, name in enumerate(DOWN + UP if net.tdd else DOWN):
        together = {}
        for _, flows in done:
            for delay, n in flows[f].latency.items():
                together[delay] = together.get(delay, 0) + n
        stats = [flows[f].stat for _, flows in done]
        out[f"p99_{name}_ms"] = SLOT_MS * percentile(together, 0.99) if together else 0.0
        out[f"quality_{name}"] = sum(s["data"] for s in stats) / max(1, sum(
            s["first"] for s in stats))
        out[f"offered_{name}_gbps"] = sum(x[f"offered_{name}_gbps"] for x in results) / CELLS
        out[f"goodput_{name}_gbps"] = sum(x[f"goodput_{name}_gbps"] for x in results) / CELLS
        out[f"balance_{name}"] = max((abs(x[f"balance_{name}"]) for x in results))
    for up, names in enumerate((DOWN, UP) if net.tdd else (DOWN,)):
        end = "_ul" if up else ""
        # A cell is overloaded if one of its RATs delivers less than 98% of its traffic
        out["overloaded" + end] = sum(any(
            x[f"goodput_{n}_gbps"] < 0.98 * x[f"offered_{n}_gbps"] for n in names) for x in results)
        out["worst_ms" + end] = max((x[f"p99_{n}_ms"] for x in results for n in names
                                     if x[f"offered_{n}_gbps"]), default=0.0)
        own, same, other, used, space = (sum(m[up].total[i] for m in meters) for i in range(5))
        out["busy" + end] = used / space
        out["met_same" + end], out["met_other" + end] = same / max(1, own), other / max(1, own)
        sent, width = (sum(flows[2 * up + r].stat[k] for _, flows in done for r in (0, 1))
                       for k in ("sent", "blocks"))
        out["devices" + end] = sent / width if width else 1.0
    out["avg_cores"] = sum(x["avg_cores"] for x in results) / CELLS
    late = DOWN + UP if net.tdd else DOWN
    out["late"] = sum(x[f"late_{n}"] for x in results for n in late) / CELLS / len(late)
    out["border_path"] = path / (net.slots * SLOT_MS / 1000)       # blocks per second
    return out


# --- Experiments ---------------------------------------------------------------


def experiments(base):
    """The experiments of the README, as {name: (title, columns that vary, configurations)}."""
    kinds = [replace(base, border="free"), replace(base, border="fixed"),
             replace(base, border="common"), replace(base, border="common", margin=27)]
    keys = ("load", "border", "margin")
    tdd = replace(base, tdd="DDDSU", load=0.3)
    # Shorter runs for beams, because they need more computing time
    wide = replace(base, slots=min(base.slots, 3000), warmup=min(base.warmup, 300))
    pools = ((1, 11, 11), (2, 11, 11), (2, 30, 40))        # beams, DSP cores, CM banks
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
        "uplink": ("Downlink and uplink with DDDSU and 23 dBm devices, at 30% downlink load",
                   ("same_db", "spread", "ul_load", "border"),
                   [replace(tdd, same_db=d, spread=s, ul_load=u, border=b)
                    for d, loads in ((3.0, (0.2, 0.3)), (10.0, (0.3,))) for s in (0.0, 0.3)
                    for u in loads for b in ("free", "common")]),
        "beams": ("Two devices per block in all cells, for different DSP pools",
                  ("load", "beams", "cores", "spread", "border"),
                  [replace(wide, load=x, beams=n, cores=c, banks=m)
                   for x in (0.4, 0.5, 0.6) for n, c, m in pools]
                  + [replace(wide, load=0.5, beams=2, cores=30, banks=40, spread=0.3, border=b)
                     for b in ("free", "common")]),
        "tdd-beams": ("Beams with DDDSU, 23 dBm devices and 20% uplink load",
                      ("load", "beams", "cores"),
                      [replace(wide, tdd="DDDSU", load=x, beams=n, cores=c, banks=m)
                       for x in (0.4, 0.5) for n, c, m in (pools[0], pools[2])]),
    }


SHOW = (("p99_5g_ms", "5G p99 ms", ".1f"), ("p99_6g_ms", "6G p99 ms", ".1f"),
        ("worst_ms", "worst cell ms", ".1f"), ("overloaded", "overloaded cells", ".1f"),
        ("quality_5g", "5G quality", ".0%"), ("quality_6g", "6G quality", ".0%"),
        ("busy", "blocks used", ".0%"), ("met_same", "meets same RAT", ".1%"),
        ("met_other", "meets other RAT", ".1%"), ("avg_cores", "used cores", ".1f"))


SHOW_UL = (("p99_ul_5g_ms", "5G UL p99 ms", ".1f"), ("p99_ul_6g_ms", "6G UL p99 ms", ".1f"),
           ("worst_ms_ul", "worst cell UL ms", ".1f"),
           ("overloaded_ul", "overloaded cells UL", ".1f"),
           ("quality_ul_5g", "5G UL quality", ".0%"), ("quality_ul_6g", "6G UL quality", ".0%"),
           ("busy_ul", "UL blocks used", ".0%"), ("met_other_ul", "UL meets other RAT", ".1%"))
SHOW_BEAMS = (("devices", "devices/block", ".2f"),)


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
    show = SHOW + SHOW_BEAMS * any(row["beams"] > 1 for row in rows)
    show += SHOW_UL * bool(rows[0]["tdd"])
    print(f"\n{title}\n")
    print("| " + " | ".join([*keys, *(name for _, name, _ in show)]) + " |")
    print("|" + " ---: |" * (len(keys) + len(show)))
    for row in rows:
        print("| " + " | ".join([str(row[k]) for k in keys]
                                + [format(row[k], f) for k, _, f in show]) + " |", flush=True)


def save_csv(path, rows):
    """Write all rows to one file. Runs without TDD have empty cells in the uplink columns."""
    names = list(dict.fromkeys(name for row in rows for name in row))
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=names)
        writer.writeheader()
        writer.writerows(rows)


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
        save_csv(args.csv, saved)


if __name__ == "__main__":
    sys.exit(main())
