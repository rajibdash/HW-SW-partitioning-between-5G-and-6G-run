"""Beam model: when devices can share the same blocks, and what this costs.

Why: a base station with many antennas can serve several devices on the same blocks, each in
its own beam. This gives more data, but the work to separate the devices grows faster than
the data. Beams are therefore a question of hardware, not only of radio.
How: this module holds the geometry and the cost. mrss_sim.py puts devices into groups and
decides how many of them share a block. See README.md, section 11.7.

Author: Rajib Dash
"""
import math

SECTOR_DEG = 120               # directions that one sector covers
STREAMS, LAYERS = 8, 4         # radio streams and layers of a block with one device
SYMBOLS = 14
IQ_MB, CHANNEL_MB, SOFT_MB = 1.65, 0.45, 2.64   # CM of one NR FR1 sector, README section 7.4


def beam_width_deg(ports):
    """Width of a beam at half power, for an array with half a wavelength between columns.

    An array with 64 ports has 8 columns, 4 rows and 2 polarizations. With 256 ports it has 16
    columns. More columns give narrower beams: about 102 degrees divided by the columns.
    """
    return 102 / math.sqrt(ports)


def dsp_cost(devices):
    """DSP work of a block that several devices share, relative to a block with one device.

    This is the workload model of README section 5: channel estimation and equalization grow
    with streams x layers, the weights with streams x layers^2 + layers^3. Both the streams and
    the layers grow with the number of devices.
    """
    def work(n):
        """Operations for one block with n devices."""
        s, l = STREAMS * n, LAYERS * n
        return 8 * 12 * SYMBOLS * s * l + 8 * (s * l ** 2 + l ** 3)
    return work(devices) / work(1)


def memory_cost(devices):
    """CM of a shared block, relative to a block with one device.

    Radio samples and soft values grow with the number of devices, channel estimates with its
    square, because there is one estimate for each pair of stream and layer.
    """
    return ((IQ_MB + SOFT_MB) * devices + CHANNEL_MB * devices ** 2) / (
        IQ_MB + SOFT_MB + CHANNEL_MB)


def sharing_levels(beams, always=False):
    """Ways to share the blocks, as (devices, part), from the cheapest to the most expensive.

    (2, 0.25) means: two devices on a quarter of the blocks, and one on the rest. (4, 0.25)
    means: four devices on a quarter of the blocks, and two on the rest. The steps let the
    arbitrator share only as many blocks as the hardware can process.
    """
    if beams not in (1, 2, 4):
        raise ValueError("beams must be 1, 2 or 4")
    if always:
        return [(beams, 1.0)]
    return [(1, 1.0)] + [(n, part) for n in (2, 4) if n <= beams for part in (0.25, 0.5, 0.75, 1.0)]


def mixed(cost, level):
    """Average cost of a block for a level, with cost = dsp_cost or memory_cost."""
    devices, part = level
    return part * cost(devices) + (1 - part) * cost(max(1, devices // 2))


def interference(devices, isolation_db):
    """Power that reaches a device from the beams of the others, relative to its own signal."""
    return (devices - 1) * 10 ** (-isolation_db / 10)
