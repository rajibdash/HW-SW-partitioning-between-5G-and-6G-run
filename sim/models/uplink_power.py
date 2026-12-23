"""Uplink power model: how much data a device can send, depending on where it is.

Why: a base station sends with a lot of power, a phone with only about 0.2 W. A phone far away
must spread this power over all blocks it uses, so each block carries less data. The DSP
work per block stays the same, which matters for the hardware partition.
How: path loss and noise give the signal quality of a device. It is turned into data per
block with a simple capacity formula. mrss_sim.py and multi_carrier.py use this module.
See README.md, section 11.6.

Author: Rajib Dash
"""
import math
from dataclasses import dataclass
from functools import lru_cache

LAYERS = 4                     # layers of a block. The device divides its power between them
FULL_RATE = 6.0                # bits per symbol and layer of a full block: 256-QAM, rate 0.75
RATE_FACTOR = 0.6              # part of the Shannon capacity that a real link reaches
NOISE_DBM_HZ = -174            # thermal noise
NOISE_FIGURE_DB = 5            # added by the base station receiver
PORT_GAIN_DB = 5               # antenna gain of one port
SHADOW_DB = 6                  # spread of the path loss at the same distance
HEIGHT_M = 23.5                # base station at 25 m, device at 1.5 m
MIN_DISTANCE_M = 35
UNLIMITED = 1e12               # SINR of a device without a power limit
STEP = 1 / 64                  # smallest amount of data. A power of 2 keeps all sums exact


def path_loss_db(distance_m, freq_ghz):
    """Path loss in a city without line of sight: 3GPP TR 38.901, UMa NLOS, device at 1.5 m."""
    return (13.54 + 39.08 * math.log10(math.hypot(distance_m, HEIGHT_M))
            + 20 * math.log10(freq_ghz))


def quality(sinr):
    """Data in a block, as a share of a full block.

    sinr is the signal-to-interference-plus-noise ratio as a plain number, not in dB.
    Better signals allow more bits per symbol. Above about 30 dB there is no further gain,
    because 256-QAM is the highest modulation in this study.
    """
    return min(1.0, RATE_FACTOR * math.log2(1 + sinr) / FULL_RATE)


@lru_cache(maxsize=65536)
def best_quality(interference):
    """Quality for a device without a power limit. Only the interference is left."""
    return quality(1 / interference) if interference else 1.0


@dataclass(frozen=True)
class Uplink:
    """Everything that is the same for all devices of a carrier.

    Why: the new band differs from mid-band in three ways. The higher frequency has more path
    loss, the wider blocks collect more noise, and the larger antenna array gives more gain.
    """

    power_dbm: float           # highest power of a device: 23 (standard) or 26 (power class 2)
    radius_m: float            # cell radius
    min_quality: float         # a device gets no more blocks if quality would fall below this
    freq_ghz: float = 3.5
    spacing_khz: float = 30
    ports: int = 64

    def __post_init__(self):
        """Refuse settings that make no sense."""
        if self.radius_m < MIN_DISTANCE_M or not 0 < self.min_quality <= 1:
            raise ValueError(f"cell_m must be at least {MIN_DISTANCE_M}, and ul_quality above 0 "
                             "and at most 1")

    def sinr_one_block(self, loss_db):
        """SINR of each layer if all power goes into one block.

        This value has no interference yet, only noise. Device.data() adds the interference
        of other beams, and neighbors.py the one from neighbor cells.
        """
        noise = NOISE_DBM_HZ + 10 * math.log10(12 * self.spacing_khz * 1000) + NOISE_FIGURE_DB
        gain = 10 * math.log10(self.ports) + PORT_GAIN_DB
        return 10 ** ((self.power_dbm + gain - loss_db - noise) / 10) / LAYERS

    def drop(self, rng):
        """Create a device at a random place in the cell.

        The area grows with the square of the distance, so most devices are far from the center.
        """
        distance = max(MIN_DISTANCE_M, self.radius_m * math.sqrt(rng.random()))
        loss = path_loss_db(distance, self.freq_ghz) + rng.gauss(0, SHADOW_DB)
        return Device(self.sinr_one_block(loss), self.min_quality)


class Device:
    """One device with a limited transmit power.

    sinr is the SINR if all power goes into one block and no other device disturbs. With n
    blocks, each one gets 1/n of it. cap is the largest number of blocks that the scheduler
    gives to the device in one slot, and full the data that these blocks carry. angle is its
    direction in degrees, which is only used with beams. floor is the downlink power from
    neighbor cells, relative to the signal of the device. It is the same for every number of
    blocks, because the base station sends each block with the same power.
    """

    __slots__ = ("sinr", "cap", "full", "angle", "floor")

    def __init__(self, sinr, min_quality, angle=0.0, floor=0.0):
        """Find the largest useful number of blocks. Every device gets at least one."""
        self.sinr, self.angle, self.floor = sinr, angle, floor
        self.cap = max(1, int(sinr / (2 ** (min_quality * FULL_RATE / RATE_FACTOR) - 1)))
        self.full = self.data(self.cap)

    def data(self, blocks, used=0, interference=0.0):
        """Data in a number of blocks, if the device sends "used" more in the same slot.

        interference is the power from other beams, relative to the signal of the device.
        Data is counted in full blocks. A very weak device repeats its signal until at least
        one step of data gets through.
        """
        if not blocks:
            return 0
        interference += self.floor
        if self.sinr >= UNLIMITED:
            return max(STEP, int(blocks * best_quality(interference) / STEP) * STEP)
        sinr = self.sinr / (blocks + used)
        if interference:
            sinr = 1 / (1 / sinr + interference)
        return max(STEP, int(blocks * quality(sinr) / STEP) * STEP)

    def blocks_for(self, data, most, used=0, interference=0.0):
        """Smallest number of blocks that carry the data, but not more than "most"."""
        if self.sinr >= UNLIMITED:
            return min(most, max(1, math.ceil(
                data / best_quality(interference + self.floor))))
        if self.data(most, used, interference) <= data:
            return most
        low, high = 1, most
        while low < high:
            mid = (low + high) // 2
            if self.data(mid, used, interference) >= data:
                high = mid
            else:
                low = mid + 1
        return low

    def total_blocks(self, data):
        """Blocks to send the data in as many slots as needed."""
        slots = int(data // self.full)
        rest = data - slots * self.full
        return slots * self.cap + (self.blocks_for(rest, self.cap) if rest else 0)
