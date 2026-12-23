"""Control regions: the symbols that tell devices which blocks are theirs.

Why: every downlink slot starts with a few symbols for control messages. They cost space for
data, and every device that is scheduled needs a message. If 5G and 6G each have their own
region, the space is lost twice. If both use the same symbols, they compete for the messages.
How: this module calculates the space that is left for data, and divides the messages of each
region between 5G and 6G, and between downlink and the uplink grants that are sent in the same
region. mrss_sim.py and multi_carrier.py use it. See README.md, section 11.9.

Author: Rajib Dash
"""
SYMBOLS = 14                   # symbols of a slot
MOST_SYMBOLS = 3               # longest control region of one RAT in 5G
BLOCKS_PER_CCE = 6             # a control channel element: 6 blocks wide, one symbol long


def used_symbols(symbols, overlap):
    """Symbols that both regions take together.

    symbols are those of (5G, 6G). overlap is the part of the shorter region that both use.
    Example: with 2 symbols each, separate regions take 4 symbols, and a full overlap takes 2.
    """
    return sum(symbols) - overlap * min(symbols)


def check(symbols, overlap, cce):
    """Refuse settings that make no sense."""
    if not all(0 <= s <= MOST_SYMBOLS for s in symbols) or not 0 <= overlap <= 1:
        raise ValueError(f"ctrl5 and ctrl6 must be 0 to {MOST_SYMBOLS}, and ctrl_overlap 0 to 1")
    if not 1 <= cce <= 16:
        raise ValueError("ctrl_cce must be 1 to 16")


class Control:
    """The messages of all control regions of one carrier.

    Why: without a limit, a slot could serve any number of devices. In fact, many small bursts
    can fill the control region while blocks for data are still free.
    How: a region has messages that only 5G can use, messages that only 6G can use, and common
    ones in the overlap. assign() is called once for each decided slot. A downlink slot uses its
    own region. An uplink slot uses the region of the downlink slot in which its grant is sent,
    one slot after the decision.
    """

    def __init__(self, slots, plan, rb, symbols, overlap, cce, only6=0):
        """slots and plan come from frame(). rb is the width of the carrier.
        only6 are the extra blocks of a wider 6G carrier, whose region is longer in frequency.

        cce is the mean number of control channel elements per message. A device with a weak
        signal needs more of them.
        """
        common = overlap * min(symbols)
        self.limited = [s > 0 for s in symbols]            # 0 symbols: region is not modelled
        self.size = [int(rb * s / BLOCKS_PER_CCE / cce + 1e-9)
                     for s in (symbols[0] - common, symbols[1] - common, common)]
        self.size[1] = int((rb * (symbols[1] - common) + only6 * symbols[1])
                           / BLOCKS_PER_CCE / cce + 1e-9)
        self.left = {}                                     # region -> free messages
        self.open = {}                                     # region -> slots not decided yet
        n = len(slots)
        self.carried = [[] for _ in range(n)]              # slots whose messages a region holds
        for i, ahead in ((i, a) for i in range(n) for a in plan[i]):
            uplink = slots[(i + ahead) % n].uplink
            region = i + 1 if uplink else i + ahead
            self.carried[region % n].append((i + ahead - region, uplink))

    def assign(self, target, uplink, ahead, need, waiting):
        """Messages of (5G, 6G) for a slot that is decided now.

        Why: downlink is decided before the uplink grants in the same region. It must not take
        everything.
        How: all slots that still need this region take part, and get one message in turn until
        nobody needs more or nothing is left. A RAT uses its own messages first, then the common
        ones. The slots that are decided later get their messages then, so what they do not
        need by that time is not lost.

        need are the devices that want to be served in this slot. waiting(uplink) returns the
        devices of (5G, 6G) that wait in one direction, and is only used for the later slots.
        """
        region = target - ahead + 1 if uplink else target
        if region not in self.left:
            self.left[region] = list(self.size)
            self.open[region] = {region + k: up
                                 for k, up in self.carried[region % len(self.carried)]}
            for old in [r for r in self.left if r < region - 40]:
                del self.left[old], self.open[old]
        left, others = self.left[region], self.open[region]
        others.pop(target, None)
        claims = [[r, need[r]] for r in (0, 1)]
        for up in others.values():
            claims += [[r, n] for r, n in enumerate(waiting(up))]
        got = [0] * len(claims)
        trial, active = list(left), [i for i, c in enumerate(claims) if self.limited[c[0]]]
        if target % 2:                                     # the last message changes sides
            active.reverse()
        while active:
            going = []
            for i in active:
                rat, wanted = claims[i]
                place = rat if trial[rat] else 2
                if got[i] < wanted and trial[place]:
                    trial[place] -= 1
                    got[i] += 1
                    going.append(i)
            active = going
        for r in (0, 1):                                   # only this slot takes them for good
            own = min(got[r], left[r])
            left[r] -= own
            left[2] -= got[r] - own
        return [got[r] if self.limited[r] else need[r] for r in (0, 1)]
