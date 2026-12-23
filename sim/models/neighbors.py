"""Interference from neighbor cells: how much weaker the blocks of a device become.

Why: neighbor cells use the same spectrum. A device at the cell edge receives them almost as
strong as its own cell, so its blocks carry less data. The same traffic then needs more blocks,
and so more DSP work and memory. It also matters where a neighbor puts the border between 5G and
6G, because a receiver can suppress the signals of its own RAT better than those of the other.
How: six neighbor sites stand around the cell. For every burst, this module draws which of them
send, whether their beams hit, and where their devices are. mrss_sim.py and multi_carrier.py
use the result as part of the SINR. See README.md, section 11.8.

Author: Rajib Dash
"""
import math
from dataclasses import dataclass, field

from models.beams import SECTOR_DEG, beam_width_deg
from models.uplink_power import MIN_DISTANCE_M, SHADOW_DB, Device, path_loss_db

SITES = 6                      # neighbor sites in the first ring
NEIGHBOR_BLOCKS = 40           # most blocks that an uplink device next door uses in a slot


def other_rat(own6, neighbor6):
    """Part of the blocks of (5G, 6G) on which a neighbor uses the other RAT.

    own6 and neighbor6 are the 6G shares of the carrier in both cells. Both cells put 5G at the
    lower end and 6G at the upper end, so the RATs only differ between the two borders.
    Example: with 50% and 80%, 6G next door covers 0.3 of the 0.5 that 5G uses here, so 60%.
    """
    for5 = max(0.0, neighbor6 - own6) / (1 - own6) if own6 < 1 else 0.0
    for6 = max(0.0, own6 - neighbor6) / own6 if own6 else 0.0
    return for5, for6


@dataclass(frozen=True)
class Neighbors:
    """The neighbor cells, as seen by one RAT of one carrier.

    Why: the interference of a burst depends on chance. A mean value would hide that most
    devices hardly notice the neighbors, while a few lose most of their data rate.
    How: downlink() and uplink() draw the situation for one burst. It stays the same until the
    burst is finished. The number of random values does not depend on the settings, so runs with
    different settings compare the same devices.
    """

    load: float                # part of the time in which a neighbor uses a block
    radius_m: float            # cell radius. The sites are sqrt(3) times as far apart
    beam_db: float             # how much weaker a beam is outside of its own direction
    ports: int                 # antenna ports, which set the width of a beam
    same_db: float             # suppression of interference from the same RAT
    other: float = 0.0         # part of the blocks with the other RAT next door
    freq_ghz: float = 3.5

    def __post_init__(self):
        """Refuse settings that make no sense."""
        if not 0 <= self.load <= 1 or not 0 <= self.other <= 1 or self.same_db < 0:
            raise ValueError("nb_load and nb_share6 must be 0 to 1, and nb_same_db at least 0")
        if self.radius_m < MIN_DISTANCE_M:
            raise ValueError(f"cell_m must be at least {MIN_DISTANCE_M}")

    def state(self, site):
        """(load, part with the other RAT, devices per block) of one site.

        Here, all sites are the same and send to one device per block.
        """
        return self.load, self.other, 1.0

    def _factor(self, rng, site):
        """Strength of one neighbor, relative to an active one whose beam hits.

        A beam hits with the chance beam width / sector width. Otherwise only its side lobes
        arrive, which are beam_db weaker. If a neighbor has several devices on a block, it has as
        many beams. One of them then hits more often, and the side lobes of the others add up.
        """
        active, hit, other = (rng.random() for _ in range(3))
        load, different, beams = self.state(site)
        if active >= load:
            return 0.0
        suppressed = self.same_db if other >= different else 0.0
        loss = 0.0 if hit < beams * beam_width_deg(self.ports) / SECTOR_DEG else self.beam_db
        strength = 10 ** (-(loss + suppressed) / 10)
        return strength + (beams - 1) * 10 ** (-(self.beam_db + suppressed) / 10)

    def _place(self, rng):
        """Random distance from the center of a cell. Most devices are far from it."""
        return max(MIN_DISTANCE_M, self.radius_m * math.sqrt(rng.random()))

    def _loss(self, distance, rng):
        """Path loss with random shadowing."""
        return path_loss_db(distance, self.freq_ghz) + rng.gauss(0, SHADOW_DB)

    def _sites(self):
        """Positions of the neighbor sites in meters, with the own site at (0, 0)."""
        apart = math.sqrt(3) * self.radius_m
        for k in range(SITES):
            angle = math.radians(30 + 60 * k)
            yield apart * math.cos(angle), apart * math.sin(angle)

    def downlink(self, rng, angle):
        """Power of all neighbors at a random device, relative to the signal of its own cell.

        angle is the direction of the device in degrees. All base stations send with the same
        power per block, so only the path losses count. A device moves to a neighbor cell that
        it receives better than its own, so no neighbor is stronger than the own cell.
        """
        distance, angle = self._place(rng), math.radians(angle)
        x, y = distance * math.cos(angle), distance * math.sin(angle)
        own, total = self._loss(distance, rng), 0.0
        for site, (a, b) in enumerate(self._sites()):
            loss = self._loss(math.hypot(a - x, b - y), rng)
            total += self._factor(rng, site) * 10 ** (min(0.0, own - loss) / 10)
        return total

    def uplink(self, rng, radio):
        """Power from devices next door at the own base station, relative to the noise.

        radio is the Uplink of the carrier. Each neighbor site has one random device per block.
        It sends at full power and spreads it over the blocks it uses. It belongs to its own
        site, so it is not received better here than there.
        """
        total = 0.0
        for site, (a, b) in enumerate(self._sites()):
            distance, angle = self._place(rng), rng.uniform(0, 2 * math.pi)
            x, y = a + distance * math.cos(angle), b + distance * math.sin(angle)
            home = self._loss(distance, rng)
            here = max(home, self._loss(max(MIN_DISTANCE_M, math.hypot(x, y)), rng))
            blocks = min(NEIGHBOR_BLOCKS,
                         Device(radio.sinr_one_block(home), radio.min_quality).cap)
            total += self._factor(rng, site) * radio.sinr_one_block(here) / blocks
        return total


@dataclass(frozen=True)
class LiveNeighbors(Neighbors):
    """Neighbor cells that are simulated too, so their load changes all the time.

    Why: with an arbitrator of its own, each neighbor moves its border between 5G and 6G. The
    interference then follows from what the cells really send, and not from a setting.
    How: multi_cell.py measures the blocks of every cell and writes the result to seen, as one
    (load, part with the other RAT, devices per block) for each site. The rest is the same as
    in Neighbors.
    """

    seen: list = field(default_factory=lambda: [(0.0, 0.0, 1.0)] * SITES)

    def state(self, site):
        """What was measured for this site."""
        return self.seen[site]
