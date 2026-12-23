"""Shows how the Layer 1 (L1) work of one sector is divided between 5G and 6G.

Author: Rajib Dash

Why: the arbitrator divides resource blocks. This program shows what a split of blocks means for
every L1 step, and what changes when 6G devices use both carriers (Carrier Aggregation, CA).
How: the formulas of README section 5 give the work of a full carrier. Each RAT gets the part that
belongs to its blocks. CA does not change the work per block. It only moves 6G data from the
shared mid-band carrier to the new band.

Examples:
  python3 tools/l1_distribution.py                             # equal split, then the CA example
  python3 tools/l1_distribution.py --share6 0.1                # only few 6G users
  python3 tools/l1_distribution.py --mid5 0.9 --mid6 0.4 --new 0.7   # another traffic mix

Needs Python 3.11+ and no other packages. This is a calculation for average load, not a simulation.
"""
import argparse
import sys
from dataclasses import dataclass
from math import log2

if sys.version_info < (3, 11):
    sys.exit("This script needs Python 3.11 or later.")

SYMBOLS, PILOTS, STREAMS, LAYERS = 14, 2, 8, 4
QAM_BITS, CODE_RATE, IQ_BITS = 8, 0.75, 9
DSP_SHARE = 32 / 125           # part of a slot for the DSP work, README section 9.3
CORE_GFLOPS = 10               # assumed sustained rate of one DSP core
GUARANTEE = 0.5                # part of the mid-band that each RAT gets if it needs it


@dataclass(frozen=True)
class Carrier:
    """One radio carrier with the values of README section 4."""

    name: str
    slot_us: float
    blocks: int
    fft_size: int
    ports: int

    def work(self):
        """L1 work of the full carrier as {step: value}.

        DSP steps are in cores, the FFT in GFLOPS and data rates in Gbps. The memory is in MB and
        holds samples and soft values twice, because one slot arrives while another is processed.
        """
        tones = 12 * self.blocks
        window = DSP_SHARE * self.slot_us * 1e3 * CORE_GFLOPS      # operations of one core
        coded = tones * (SYMBOLS - PILOTS) * LAYERS * QAM_BITS
        samples = tones * SYMBOLS * STREAMS * 2 * IQ_BITS
        channel = 4 * (tones + self.blocks) * STREAMS * LAYERS     # bytes
        return {
            "fft": 5 * self.fft_size * log2(self.fft_size) * SYMBOLS * self.ports
            / self.slot_us / 1e3,
            "fronthaul": samples / self.slot_us / 1e3,
            "memory": (2 * samples / 8 + channel + 2 * coded + coded * CODE_RATE / 8) / 1e6,
            "estimation": 8 * tones * PILOTS * STREAMS * LAYERS / window,
            "weights": 8 * self.blocks * (STREAMS * LAYERS**2 + LAYERS**3) / window,
            "equalization": 8 * tones * (SYMBOLS - PILOTS) * STREAMS * LAYERS / window,
            "decoding": coded * CODE_RATE / self.slot_us / 1e3,
        }

    def cores(self):
        """DSP cores of the full carrier, not rounded."""
        work = self.work()
        return work["estimation"] + work["weights"] + work["equalization"]

    def rate(self):
        """User data of the full carrier in Gbps."""
        return self.work()["decoding"]


MID = Carrier("mid-band", 500, 273, 4096, 64)
NEW = Carrier("new band", 125, 264, 4096, 256)


def distribution(share6):
    """L1 work at full load as {step: (5G mid-band, 6G mid-band, 6G new band)}.

    The FFT is not divided: it transforms the whole carrier, whoever uses the blocks.
    """
    mid, new = MID.work(), NEW.work()
    return {step: ((mid[step], None, new[step]) if step == "fft" else
                   (mid[step] * (1 - share6), mid[step] * share6, new[step])) for step in mid}


@dataclass(frozen=True)
class Served:
    """Traffic that is carried, as parts of the full carrier."""

    mid5: float
    mid6: float
    new: float
    moved: float               # 6G traffic moved away, as part of the mid-band

    def cores(self):
        """DSP cores in use for 5G mid-band, 6G mid-band and 6G new band."""
        return self.mid5 * MID.cores(), self.mid6 * MID.cores(), self.new * NEW.cores()

    def rates(self):
        """User data in Gbps for 5G, and for 6G on both carriers together."""
        return self.mid5 * MID.rate(), self.mid6 * MID.rate() + self.new * NEW.rate()


def serve(need5, need6, new, ca=False, reach=1.0):
    """Divide the traffic over the carriers. Loads are parts of the full carrier.

    Without CA, a mid-band 6G device can only use the mid-band. If both RATs need more than there
    is, each gets its guarantee and what the other one leaves free.
    With CA, 6G data moves to the new band, but only as much as the mid-band lacks. The free part
    of the new band and the 6G devices in its reach set the limit.
    """
    moved = 0.0
    if ca:
        free = (1 - new) * NEW.rate() / MID.rate()       # counted in mid-band carriers
        moved = min(max(0.0, need5 + need6 - 1), need6 * reach, free)
    need6 -= moved
    mid5 = min(need5, max(GUARANTEE, 1 - need6))
    mid6 = min(need6, max(GUARANTEE, 1 - need5))
    return Served(mid5, mid6, new + moved * MID.rate() / NEW.rate(), moved)


ROWS = {"fft": ("FFT and beamforming", "GFLOPS", 0), "fronthaul": ("Fronthaul", "Gbps", 1),
        "memory": ("Common memory", "MB", 2), "estimation": ("Channel estimation", "cores", 1),
        "weights": ("MMSE weights", "cores", 1), "equalization": ("Equalization", "cores", 1),
        "decoding": ("LDPC decoding", "Gbps", 2)}


def main():
    """Print the distribution at full load, then the traffic example without and with CA."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--share6", type=float, default=0.5, help="6G part of the mid-band blocks")
    parser.add_argument("--mid5", type=float, default=0.7, help="5G traffic, part of the mid-band")
    parser.add_argument("--mid6", type=float, default=0.5, help="6G traffic, part of the mid-band")
    parser.add_argument("--new", type=float, default=0.5, help="other traffic on the new band")
    parser.add_argument("--reach", type=float, default=0.6,
                        help="part of the mid-band 6G traffic that can also use the new band")
    args = parser.parse_args()
    if not all(0 <= v <= 1 for v in vars(args).values()):
        parser.error("all values must be between 0 and 1")

    print(f"L1 work of one sector at full load, {args.share6:.0%} of the mid-band for 6G\n")
    print("| L1 step | Unit | 5G mid-band | 6G mid-band | 6G new band |")
    print("| :--- | :--- | ---: | ---: | ---: |")
    table = distribution(args.share6)
    for step, (name, unit, digits) in ROWS.items():
        cells = ["common" if v is None else f"{v:,.{digits}f}" for v in table[step]]
        print(f"| {name} | {unit} | " + " | ".join(cells) + " |")
    dsp = [sum(table[s][i] for s in ("estimation", "weights", "equalization")) for i in range(3)]
    print("| All DSP steps | cores | " + " | ".join(f"{v:.1f}" for v in dsp) + " |")

    print(f"\nTraffic: 5G {args.mid5:.0%} and 6G {args.mid6:.0%} of the mid-band, "
          f"other 6G {args.new:.0%} of the new band\n")
    print("| CA for 6G | Mid-band blocks, 5G / 6G | New band used | Cores, 5G mid / 6G mid / new "
          "| User data, 5G / 6G | Not carried |")
    print("| :--- | ---: | ---: | ---: | ---: | ---: |")
    for ca in (False, True):
        s = serve(args.mid5, args.mid6, args.new, ca, args.reach)
        lost = (args.mid5 + args.mid6 - s.mid5 - s.mid6 - s.moved) * MID.rate()
        print(f"| {'On' if ca else 'Off'} | {s.mid5:.0%} / {s.mid6:.0%} | {s.new:.0%} | "
              + " / ".join(f"{c:.1f}" for c in s.cores()) + " | "
              + " / ".join(f"{r:.2f}" for r in s.rates()) + f" Gbps | {lost:.2f} Gbps |")
    print(f"\nHighest rate of one 6G device: {NEW.rate():.1f} Gbps without CA, "
          f"{NEW.rate() + args.share6 * MID.rate():.1f} Gbps with CA.")


if __name__ == "__main__":
    main()
