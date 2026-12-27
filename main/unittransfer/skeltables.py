"""What a packed skeleton keeps behind its slots, made anew (Phase 149m).

After the 687 slots a skeleton stores what the game worked out from them when
the pack was built, and in a battle the game reads that and not the slots::

    3 float32     walk, run and charge speed
    2 bool        it can shoot; it can turn on the spot
    bool, table   its attacks: which strikes it has for each direction,
                  height and distance, and where to look when it has none
    bool, table   its defends: the block for each height and kind of strike
    the rest      its variant's name and how far it reaches, not the slots'

So a slot emptied without this is an attack the men still try, or a block they
still reach for: M2TWEOP goes down on it (four of five stripped skeletons,
2026-12-27), and M2EX leaves it out. An attack put into an empty slot was never
struck at all, for the table did not know it.

:func:`rebuild` works all of it out again from the slots. Held to: made from
its own slots, it gives back every byte of every skeleton of vanilla and Divide
and Conquer (``tests/test_skeltables.py``).
"""
from __future__ import annotations

import re
import struct
from functools import lru_cache
from typing import Callable, Dict, List, Optional, Tuple

from . import skelslots

DIRECTIONS = ("centre", "left", "right")
HEIGHTS = ("overhead", "hi", "mid", "lo")
DISTANCES = ("a", "b", "c", "d", "e")
STYLES = ("stab", "slashrl", "slashlr", "punch", "push")
RESULTS = ("success", "fail", "fatality", "victim")
WEIGHTS = ("light", "med")
_NONE = 687                                                         # "no animation" in the table of defends
_PARRY = 2                                                          # a slot's evade_parry: a parry stands in for nothing
_FOV = 12288                                                        # 67.5 degrees of 65536

_STRIKE = re.compile(r"eager_attack_(%s)_(%s)_([a-e])_(%s)(?:_v(\d))?(?:_s(\d)(?:_(%s))?)?_(%s)$" % tuple(
    "|".join(x) for x in (DIRECTIONS, HEIGHTS, STYLES, STYLES, RESULTS)))
_BLOCK = re.compile(r"eager_defend_(%s)_(%s)(?:_(light|med))?$" % ("|".join(HEIGHTS), "|".join(STYLES)))


@lru_cache(None)
def strikes() -> List[tuple]:
    """``(slot, direction, height, distance, style, variant, link, its own style, result)``
    of every attack slot, in the order the game goes through them."""
    out = []
    for i in range(len(skelslots._load())):
        for n in skelslots.names(i):
            m = _STRIKE.match(n.replace("_slashb_", "_slashrl_"))      # the game's own slip in one name
            if m:
                d, h, dist, st, v, link, own, res = m.groups()
                st = STYLES.index(st)
                out.append((i, DIRECTIONS.index(d), HEIGHTS.index(h), DISTANCES.index(dist), st, int(v or 0),
                            int(link or 0), STYLES.index(own) if own else st, RESULTS.index(res)))
                break
    return sorted(out, key=lambda r: (r[1:7], r[8]))


@lru_cache(None)
def blocks() -> List[Tuple[int, int, int, Optional[int]]]:
    """``(slot, height, style, weight)`` of every defend slot; weight None where it has but one."""
    out = []
    for i in range(len(skelslots._load())):
        for n in skelslots.names(i):
            m = _BLOCK.match(n)
            if m:
                out.append((i, HEIGHTS.index(m[1]), STYLES.index(m[2]), WEIGHTS.index(m[3]) if m[3] else None))
                break
    return sorted(out, key=lambda r: (r[1], r[2], r[3] or 0))


class _Read:
    """The old tail, walked only to find where the tables end."""

    def __init__(self, b: bytes):
        self.b, self.p = b, 0

    def f(self, fmt: str):
        v = struct.unpack_from("<" + fmt, self.b, self.p)
        self.p += struct.calcsize("<" + fmt)
        return v

    def handles(self) -> tuple:
        return self.f("%dh" % self.f("I")[0])


_BLOCK_BYTES = struct.calcsize("<%dI" % (len(HEIGHTS) * len(STYLES) * len(WEIGHTS) + 1))


def split(tail: bytes) -> Tuple[tuple, bytes, bytes, bytes]:
    """``((walk, run, charge, shoots, turns), attacks, defends, rest)``; a table it has not got is empty."""
    r = _Read(tail)
    head = r.f("3f??")
    attacks = defends = b""
    if r.f("?")[0]:
        at = r.p
        r.f("%dx" % (48 * r.f("I")[0]))
        for _ in range(2):                         # the chains of strikes, then the styles
            for _ in range(r.f("I")[0]):
                r.f("h"), r.handles(), r.f("f")
        for _ in range(r.f("I")[0]):
            r.f("6b"), r.handles(), r.f("2f")
        r.f("%dh" % (len(DIRECTIONS) * len(HEIGHTS) * len(DISTANCES)))
        r.f("fhi")
        attacks = tail[at:r.p]
    if r.f("?")[0]:
        defends = tail[r.p:r.p + _BLOCK_BYTES]
        r.p += _BLOCK_BYTES
    return head, attacks, defends, tail[r.p:]


def _f32(v: float) -> float:
    return struct.unpack("<f", struct.pack("<f", v))[0]


def attacks_of(slots) -> bytes:
    """The table of attacks for these slots, b"" when there is none."""
    pool: List[dict] = []                          # the strikes
    chains: List[list] = []                        # [style, [strikes], likelihood]
    styles: List[list] = []                        # [zone, [chains], likelihood]
    zones: List[dict] = []
    at: Dict[tuple, int] = {}                      # (direction, height, distance) -> zone
    last: tuple = ()
    counted, frames, reach, n = 0, 0, 0.0, 0
    for slot, d, h, dist, st, var, link, own, res in strikes():
        s = slots[slot]
        if s is None:
            continue
        key = (d, h, dist)
        if key not in at:
            if zones:
                zones[-1]["mean"] = _f32(zones[-1]["sum"] / counted) if counted else 0.0
            at[key] = len(zones)
            zones.append({"spec": key, "alt": None, "styles": [], "mean": 1.0, "sum": 0.0})
            counted = 0
        zone = zones[at[key]]
        if last[:4] != key + (st,):
            zone["styles"].append(len(styles))
            styles.append([at[key], [], 0.0])
        if last[:5] != key + (st, var):
            styles[-1][1].append(len(chains))
            chains.append([len(styles) - 1, [], 0.0])
        if last[:6] != key + (st, var, link):
            chains[-1][1].append(len(pool))
            pool.append({"chain": len(chains) - 1, "style": own, "distance": dist, "anims": [-1] * 4, "p": 1.0})
        last = key + (st, var, link)
        pool[-1]["anims"][res] = slot
        if res == 0:
            frames += s.impact_frame
            reach = _f32(reach + s.delta_length)
            pool[-1]["p"] = _f32(_f32(0.01) * s.probability)
            if len(chains[-1][1]) == 1:
                chains[-1][2] = pool[-1]["p"]
                styles[-1][2] = _f32(styles[-1][2] + pool[-1]["p"])
                zone["sum"] = _f32(zone["sum"] + pool[-1]["p"])
                counted += 1
            n += 1
    if not zones:
        return b""
    zones[-1]["mean"] = _f32(zones[-1]["sum"] / counted) if counted else 0.0
    part = _f32(1.0 / n) if n else 0.0
    typical = (_f32(part * reach), _FOV, _round(_f32(part * frames))) if n else (2.0, _FOV, 10)
    _stand_ins(zones, at)
    out = [struct.pack("<I", len(pool))]
    for p in pool:
        pairs = [v for r, a in enumerate(p["anims"]) for v in ((r, a) if a >= 0 else (4, -1))]
        out.append(struct.pack("<hhii8if", p["chain"], 0, p["style"], p["distance"], *pairs, p["p"]))
    for rows in (chains, styles):
        out.append(struct.pack("<I", len(rows)))
        out += [struct.pack("<hI%dhf" % len(r[1]), r[0], len(r[1]), *r[1], r[2]) for r in rows]
    out.append(struct.pack("<I", len(zones)))
    for z in zones:
        out.append(struct.pack("<6bI%dh2f" % len(z["styles"]), *z["spec"], *(z["alt"] or (-1, -1, -1)),
                               len(z["styles"]), *z["styles"], z["mean"], z["sum"]))
    out.append(struct.pack("<60h", *(at.get((d, h, x), -1) for d in range(3) for h in range(4) for x in range(5))))
    return b"".join(out) + struct.pack("<fhi", *typical)


def _round(v: float) -> int:
    return int(round(v))


def _stand_ins(zones: List[dict], at: Dict[tuple, int]) -> None:
    """A place no strike is made for looks further off, and one to the side to the middle."""
    def add(key, alt):
        at[key] = len(zones)
        zones.append({"spec": key, "alt": alt, "styles": [], "mean": 1.0, "sum": 1.0})

    for d in range(3):
        for h in range(4):
            for x in range(5):
                if (d, h, x) not in at:
                    far = next((y for y in range(x + 1, 5) if (d, h, y) in at), None)
                    if far is not None:
                        add((d, h, x), (d, h, far))
    for d in (1, 2):
        for h in range(4):
            for x in range(4):
                key = (d, h, x)
                if key not in at:
                    y = x if x == 0 else x + 1
                    if (0, h, y) in at:
                        add(key, zones[at[0, h, y]]["alt"] or (0, h, y))
                elif x == 0 and zones[at[key]]["alt"] and (0, h, 0) in at and zones[at[0, h, 0]]["styles"]:
                    zones[at[key]]["alt"] = (0, h, 0)


def defends_of(slots) -> bytes:
    """The table of defends for these slots, b"" when there is none."""
    wide = len(STYLES) * len(WEIGHTS)
    grid = [_NONE] * (len(HEIGHTS) * wide + 1)
    frames = n = 0
    for slot, h, st, w in blocks():
        s = slots[slot]
        if s is None:
            continue
        # one kept in a single weight is written behind its own two, which is the next style's light one
        grid[h * wide + st * 2 + (2 if w is None else w)] = slot
        frames, n = frames + s.impact_frame, n + 1
    if not n:
        return b""
    grid.pop()

    def fits(a):
        return a != _NONE and slots[a].evade_parry != _PARRY

    for i in range(0, len(grid), 2):
        if grid[i] == _NONE:
            grid[i] = grid[i + 1]
    for h in range(4):                             # another kind of strike at the same height
        for st in range(5):
            for w in range(2):
                i = h * wide + st * 2 + w
                if grid[i] == _NONE:
                    for o in [*range(st - 1, -1, -1), *range(st + 1, 5)]:
                        if fits(grid[h * wide + o * 2 + w]):
                            grid[i] = grid[h * wide + o * 2 + w]
                            break
    for h in range(4):                             # the same kind at another height
        for st in range(5):
            for w in range(2):
                i = h * wide + st * 2 + w
                if grid[i] == _NONE:
                    for o in [*range(h - 1, -1, -1), *range(h + 1, 4)]:
                        if fits(grid[o * wide + st * 2 + w]):
                            grid[i] = grid[o * wide + st * 2 + w]
                            break
    return struct.pack("<%di" % len(grid), *grid) + struct.pack("<i", _round(_f32(_f32(frames) / n)))


def _speed(sk, name: str, packs, made: Dict[str, bytes]) -> Optional[float]:
    """How fast the action's animation covers the ground; 0 without one, None when it cannot be read."""
    slot = sk.slots[skelslots.slots_of(name)[0]]
    if slot is None:
        return 0.0
    data = made.get(slot.path)
    if data is None:
        got = packs.animation_for(slot.path, sk.scale) if packs is not None else None
        data = got[0] if got else None
    if data is None:
        return None
    length, distance = struct.unpack_from("<2f", data, len(data) - 40)
    return _f32(distance / length) if length else 0.0


def rebuild(sk, packs=None, made: Optional[Dict[str, bytes]] = None) -> bool:
    """Everything ``sk`` keeps about its slots, made from them again; True when that changed it.
    ``made`` holds the animations not in ``packs`` yet, by path. Rome's keep no tables."""
    if sk.rome:
        return False
    head, attacks, defends, rest = split(sk.tail)
    has = lambda *names: all(sk.slots[skelslots.slots_of(n)[0]] is not None for n in names)
    speeds = [_speed(sk, n, packs, made or {}) for n in ("walk", "run", "charge")]
    speeds = [old if new is None else new for old, new in zip(head, speeds)]
    shoots = has("attack_missile_ready", "attack_missile_hold", "attack_missile_release")
    turns = has("stand_a_turn_90_cw_1", "stand_a_turn_90_ccw_1") and (
        not has("ready") or has("ready_turn_cw_90", "ready_turn_ccw_90"))
    new = attacks_of(sk.slots)
    if new == _wiped(attacks):
        new = attacks                              # the same table: its unused bytes too
    guard = defends_of(sk.slots)
    tail = struct.pack("<3f3?", *speeds, shoots, turns, bool(new)) + new + struct.pack("<?", bool(guard)) + guard + rest
    changed, sk.tail = tail != sk.tail, tail
    return changed


def knows(sk) -> bool:
    """Whether the tables name the attacks and defends the slots fill. True for a weapon's or a
    banner's skeleton, which follows its man's and has none."""
    if sk.rome or not any(sk.slots[skelslots.slots_of(n)[0]] for n in ("walk", "stand_a_to_walk")):
        return True
    _head, attacks, defends, _rest = split(sk.tail)
    return _wiped(attacks) == attacks_of(sk.slots) and defends == defends_of(sk.slots)


def _wiped(attacks: bytes) -> bytes:
    """The table with the two bytes of each strike nobody uses at 0: the game leaves there what was in memory."""
    out = bytearray(attacks)
    for i in range(struct.unpack_from("<I", out)[0] if out else 0):
        out[4 + 48 * i + 2:4 + 48 * i + 4] = b"\0\0"
    return bytes(out)
