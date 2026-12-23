"""Tests for all combinations of options. Run: python3 -m unittest discover -s tests

Author: Rajib Dash

Why: the other tests check what each option does. An error can also hide where two or more
options meet, for example beams together with control regions and moving cores.
How: every option has a few typical values, such as off and on. All combinations of them run for
a short time, and each run must follow the rules that hold for any setting. Settings with a
number, such as a load, cannot be tested with all values. They get one value here.
"""
import math
import os
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

# The simulators are in another folder, so Python needs to know where to find them
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))

import edge_ai
import mrss_sim
import multi_carrier
import multi_cell

FLOWS = ("5g", "6g", "ul_5g", "ul_6g")
CONTROL = ({}, {"ctrl5": 2, "ctrl6": 2}, {"ctrl5": 2, "ctrl6": 1, "ctrl_overlap": 1.0})


def combine(**options):
    """All combinations as dicts. A value can also be a dict that sets several options."""
    for values in product(*options.values()):
        out = {}
        for name, value in zip(options, values):
            out.update(value if isinstance(value, dict) else {name: value})
        yield out


def cell_options():
    """Combinations for mrss_sim.py. Leaves out what the simulator refuses or ignores."""
    for o in combine(policy=("P1", "P2", "P3"), tdd=("", "DDDSU", "DDDDDDDSUU"),
                     ul_power=(0.0, 23.0), beams=(1, 2, 4), nb_load=(0.0, 0.5),
                     control=CONTROL, switch_us=(0.0, 25.0), cost6=(1.0, 1.5)):
        if (o["tdd"] or not o["ul_power"]) and (o["policy"] == "P1" or not o["switch_us"]):
            yield o


def wide_options():
    """Combinations for mrss_sim.py with a 6G carrier of 200 MHz."""
    for o in combine(mhz6=(200,), policy=("P1", "P2", "P3"), tdd=("", "DDDSU", "DDDDDDDSUU"),
                     ul_power=(0.0, 23.0), beams=(1, 2), nb_load=(0.0, 0.5), control=CONTROL):
        if o["tdd"] or not o["ul_power"]:
            yield o


def wide_carrier_options():
    """Combinations for multi_carrier.py with a mid-band of 200 MHz for 6G."""
    for o in combine(mhz6=(200,), ca=("", "overflow", "fast"),
                     tdd=({}, {"tdd_mid": "DDDDDDDSUU", "tdd_new": "DDDSU"}), ul_power=(0.0, 23.0),
                     beams=(1, 2), nb_load=(0.0, 0.5), control=CONTROL, pool=({}, {"pinned": 4})):
        if "tdd_mid" in o or not o["ul_power"]:
            yield o


def carrier_options():
    """Combinations for multi_carrier.py."""
    for o in combine(carriers=("mid", "new", "mid,new", "mid,new,lte"),
                     tdd=({}, {"tdd_mid": "DDDSU", "tdd_new": "DDDSU"}), ul_power=(0.0, 23.0),
                     beams=(1, 2), nb_load=(0.0, 0.5), control=CONTROL,
                     pool=({}, {"pinned": 4}, {"switch_us": 2.0, "dir_switch": 1})):
        if "tdd_mid" in o or not o["ul_power"]:
            yield o


def aggregation_options():
    """Combinations for multi_carrier.py with Carrier Aggregation of the two 6G carriers."""
    for o in combine(ca=("overflow", "fast"), ca_feedback=("new", "mid"), ca_reach=(0.5,),
                     tdd=({}, {"tdd_mid": "DDDDDDDSUU", "tdd_new": "DDDSU"}), ul_power=(0.0, 23.0),
                     beams=(1, 2), nb_load=(0.0, 0.5), control=CONTROL,
                     pool=({}, {"pinned": 4}, {"split": "20+40"})):
        if "tdd_mid" in o or not o["ul_power"]:
            yield o


def guest_options():
    """Combinations for edge_ai.py: every AI rule and way of sensing, with the radio's options."""
    for o in combine(ai=("", "wait", "evict", "fit"),
                     sense=({}, {"sense": 1}, {"sense": 1, "sense_cores": 70}),
                     tdd=({}, {"tdd_mid": "DDDSU", "tdd_new": "DDDSU"}), slack_us=(0.0, 26.8),
                     ai_cores=(0, 10), control=CONTROL[:2], ca=("", "fast"),
                     pool=({}, {"pinned": 4}, {"switch_us": 2.0, "dir_switch": 1})):
        if o["ai"] or not o["ai_cores"]:
            yield o


def network_options():
    """Combinations for multi_cell.py."""
    yield from combine(border=("free", "fixed", "common"), margin=(0, 27), tdd=("", "DDDSU"),
                       beams=(1, 2), mix=({}, {"spread": 0.3}, {"swing": 0.3}))


def common_rules(result, names):
    """Rules for every simulator: numbers are valid, and no data appears or disappears."""
    wrong = [k for k, v in result.items() if isinstance(v, float) and math.isinf(v)]
    wrong += [f"balance_{n}" for n in names if result[f"balance_{n}"]]
    wrong += [f"quality_{n}" for n in names if not 0 <= result[f"quality_{n}"] <= 1]
    return wrong


def run_cell(options):
    """One short run of mrss_sim.py. Returns the options and the rules that were broken."""
    trace = []
    cfg = mrss_sim.Config(slots=150, warmup=30, cores=16, banks=16, load5=0.35, load6=0.35,
                          ul5=0.2, ul6=0.2, **options)
    result = mrss_sim.simulate(cfg, trace=trace)
    wrong = common_rules(result, FLOWS)
    wrong += [f"late_{n}" for n in FLOWS if result[f"late_{n}"]]
    for now in trace:
        pools = 2 if cfg.policy == "P3" else 1
        width = mrss_sim.CARRIER_RB + mrss_sim.own_blocks(cfg.mhz6)
        if (sum(now["rb"]) > width or min(now["rb"]) < 4
                or now["rb"][0] > mrss_sim.CARRIER_RB):
            wrong.append("blocks")
        if sum(now["cores"]) > cfg.cores * pools or sum(now["banks"]) > cfg.banks * pools:
            wrong.append("hardware")
    return options, sorted(set(wrong))


def run_carriers(options):
    """One short run of multi_carrier.py."""
    result = multi_carrier.simulate(multi_carrier.Site(
        time_ms=40, warmup_ms=8, cores=60, piece_us=4.0, mid5=0.25, mid6=0.25, new=0.4,
        mid5_ul=0.15, mid6_ul=0.15, new_ul=0.2, **options))
    wrong = [k for k, v in result.items() if k.startswith("balance_") and v]
    wrong += [k for k, v in result.items() if isinstance(v, float) and math.isinf(v)]
    return options, wrong + ["core_use"] * (not 0 < result["core_use"] <= 1)


def run_guests(options):
    """One short run of edge_ai.py. Guests may be late, but never use more than the pool."""
    site = edge_ai.Edge(time_ms=30, warmup_ms=8, cores=60, piece_us=4.0, mid5=0.25, mid6=0.25,
                        new=0.4, mid5_ul=0.15, mid6_ul=0.15, new_ul=0.2, **options)
    result = edge_ai.simulate(site)
    wrong = [k for k, v in result.items() if k.startswith("balance_") and v]
    wrong += [k for k, v in result.items() if isinstance(v, float) and math.isinf(v)]
    used = result["ai_use"] + result["ai_lost"]
    if result["core_use"] * result["total_cores"] + used > result["total_cores"] * 1.02:
        wrong.append("hardware")
    if site.ai_cores and used > site.ai_cores * 1.02:
        wrong.append("ai_cores")
    if site.ai != "evict" and result["ai_lost"]:
        wrong.append("ai_lost")
    return options, wrong


def run_network(options):
    """One short run of multi_cell.py."""
    net = multi_cell.Network(slots=200, warmup=40, cores=20, banks=26, load=0.35, ul_load=0.2,
                             update_ms=20.0, **options)
    result = multi_cell.simulate(net)
    wrong = common_rules(result, FLOWS if net.tdd else FLOWS[:2])
    wrong += ["late"] * bool(result["late"])
    if net.border == "fixed" and not net.margin and result["met_other"]:
        wrong.append("met_other")
    return options, wrong


class CombinationTest(unittest.TestCase):
    """Every combination runs, and follows the rules."""

    def check(self, run, options, count):
        """Run all combinations on half of the CPU cores. count protects against lost ones."""
        options = list(options)
        self.assertEqual(len(options), count)
        self.assertEqual(len({str(sorted(o.items())) for o in options}), count)
        with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
            broken = [(o, wrong) for o, wrong in pool.map(run, options, chunksize=4) if wrong]
        self.assertEqual(broken[:5], [], f"{len(broken)} of {count} combinations")

    def test_single_cell(self):
        """Policy, TDD, uplink power, beams, neighbors, control regions, moves and 6G cost."""
        self.check(run_cell, cell_options(), 720)

    def test_several_carriers(self):
        """Carriers, TDD, uplink power, beams, neighbors, control regions and pool rules."""
        self.check(run_carriers, carrier_options(), 432)

    def test_carrier_aggregation(self):
        """CA rule, feedback, TDD, uplink power, beams, neighbors, control regions and pools."""
        self.check(run_carriers, aggregation_options(), 432)

    def test_wide_cell(self):
        """200 MHz for 6G: policy, TDD, uplink power, beams, neighbors and control regions."""
        self.check(run_cell, wide_options(), 180)

    def test_wide_carriers(self):
        """200 MHz for 6G: CA, TDD, uplink power, beams, neighbors, control regions, pools."""
        self.check(run_carriers, wide_carrier_options(), 216)

    def test_guests(self):
        """AI rule, sensing, TDD, slack, AI limit, control regions, CA and pool rules."""
        self.check(run_guests, guest_options(), 1008)

    def test_several_cells(self):
        """Border rule, margin, TDD, beams and traffic mix."""
        self.check(run_network, network_options(), 72)


if __name__ == "__main__":
    unittest.main()
