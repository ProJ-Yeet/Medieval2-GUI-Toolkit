r"""Which bone of one skeleton is which of another's, and an action carried across (Phase 149i).

Two skeletons made by different hands name the same thigh ``bone_RThigh``,
``bone_rightupleg`` or ``bone_E_right back thigh``, and one has a collarbone, a
second spine bone or a toe the other has not. :func:`match` pairs them:

* **by name** where both have it, whatever its case, spaces and underscores;
* **by the body** for the rest. At rest every packed skeleton stands with its
  bones unturned, so the offsets alone say what is what: the chains that leave
  the middle are the limbs, the ones that reach the ground are legs (the ones
  further forward the forelegs), the others arms; what is between the root and
  the arms is the back, then the neck, the head and a tail. A limb of three
  bones is laid along one of four by how far down the limb each joint sits.

A weapon, a bow string, a cloak or an ear is only ever paired by name.

:func:`carry` moves the turns across. A bone takes the turn its pair has **in
the world**, not its turn from the bone above it: so a bone only the source has
is not lost, its turn comes out in the next one below, and a bone only this
skeleton has rests in line with the one it hangs off. The root goes as far as
this body's legs allow, against the source's, and each limb is aimed
as the source aims it when the two stand differently at rest
(:func:`animslot.fit_rest`).
"""
from __future__ import annotations

import math
import re
from array import array
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import casanim

_PROP = re.compile(r"weapon|shield|(?<!el)bow|string|sling|bolt|cloak|cape|pole|banner|axle|trunk|\bear\b|teen|quiver|prop", re.I)
_HEAD = re.compile(r"head|helmet|skull", re.I)
_FACE = (("jaw", re.compile(r"jaw|mouth", re.I)), ("brow", re.compile(r"brow", re.I)))
_TOE = re.compile(r"toe|finger|thumb|ball", re.I)
_TAIL = re.compile(r"tail", re.I)
#: a bone this far from the middle, against the body's height, is off it
_OFF = 0.02


def _key(name: str) -> str:
    return re.sub(r"[\s_\-.:]+", "", name.lower())


def _words(name: str) -> str:
    return re.sub(r"[_\-.:]+", " ", name)


class _Body:
    """A skeleton's bones sorted into limbs, back, neck, head and tail."""

    def __init__(self, sk, count: int):
        s = sk.scale or 1.0
        self.names = [b.name for b in sk.bones[:count]]
        self.parent = [b.parent if 0 <= b.parent < i else -1 for i, b in enumerate(sk.bones[:count])]
        self.at: List[Tuple[float, float, float]] = []
        for i, b in enumerate(sk.bones[:count]):
            base = self.at[self.parent[i]] if self.parent[i] >= 0 else (0.0, 0.0, 0.0)
            self.at.append(tuple(base[k] + b.pos[k] / s for k in range(3)))
        ys = [p[1] for p in self.at]
        self.low, self.tall = min(ys), max(max(ys) - min(ys), 1e-6)
        words = [_words(n) for n in self.names]
        self.prop = [bool(_PROP.search(w)) for w in words]
        self.head = next((i for i, w in enumerate(words) if _HEAD.search(w) and not self.prop[i]), -1)
        self.chains: Dict[tuple, List[int]] = {}
        named = set()
        for role, rx in _FACE:
            i = next((i for i, w in enumerate(words) if rx.search(w)), -1)
            if i > 0:
                self.chains[(role,)] = [i]
                named.add(i)
        tail = [i for i, w in enumerate(words) if _TAIL.search(w)]
        if tail:
            self.chains[("tail",)] = tail
        named |= set(tail) | {self.head}
        self._limbs(named)
        self._middle()

    def off(self, i: int) -> bool:
        return abs(self.at[i][0] - self.at[0][0]) > _OFF * self.tall

    def up(self, i: int) -> List[int]:
        out = []
        while i > 0:
            out.append(i)
            i = self.parent[i]
        return out

    def _limbs(self, named) -> None:
        above_head = set(self.up(self.head)) if self.head > 0 else set()
        limb = [i for i in range(1, len(self.names))
                if not self.prop[i] and i not in named and i not in above_head and self.off(i)]
        kids = {self.parent[i] for i in limb}
        found: Dict[int, List[List[int]]] = {1: [], -1: []}
        taken = set()
        for leaf in (i for i in limb if i not in kids):
            chain = []
            i = leaf
            while i in limb and i not in taken:
                chain.insert(0, i)
                taken.add(i)
                i = self.parent[i]
            if chain:
                found[1 if self.at[leaf][0] > self.at[0][0] else -1].append(chain)
        self.fore_tops: List[int] = []
        self.upright = True                   # on two legs
        for side, chains in found.items():
            legs = [c for c in chains if self.at[c[-1]][1] < self.low + 0.2 * self.tall]
            arms = [c for c in chains if c not in legs]
            legs.sort(key=lambda c: -self.at[c[0]][2])
            fore = legs[0] if len(legs) > 1 else max(arms, key=len) if arms else None
            hind = legs[-1] if legs else None
            self.upright = self.upright and len(legs) < 2
            for role, c in (("fore", fore), ("hind", hind)):
                if c is None:
                    continue
                self.chains[(role, side)] = c
                if role == "fore":
                    top = self.parent[c[0]]
                    # a collarbone: next to the middle, holding this limb and nothing else
                    if (top > 0 and top not in above_head and self.parent[top] > 0
                            and [i for i in range(len(self.names)) if self.parent[i] == top and not self.prop[i]] == [c[0]]):
                        self.chains[("collar", side)] = [top]
                        top = self.parent[top]
                    self.fore_tops.append(top)

    def _middle(self) -> None:
        """The back, from under the root to where the arms leave it, and the neck."""
        chest = self.fore_tops[0] if self.fore_tops else -1
        line = list(reversed(self.up(self.head))) if self.head > 0 else []
        if chest > 0:
            back = list(reversed(self.up(chest)))
        else:
            back = []
        self.chains[("back",)] = back
        neck = [i for i in line if i not in back and i != self.head]
        if neck:
            self.chains[("neck",)] = neck
        if self.head > 0:
            self.chains[("head",)] = [self.head]

    def short(self, chain: List[int]) -> List[int]:
        """A man's limb without its toes or fingers: a foot goes with a foot,
        and not with the end of a longer one."""
        toe = lambda i: (_TOE.search(self.names[i]) or len(chain) > 3 and abs(self.at[i][1] - self.low) < 0.05 * self.tall
                         and abs(self.at[i][2] - self.at[self.parent[i]][2]) > abs(self.at[i][1] - self.at[self.parent[i]][1]))
        return [i for i in chain if not toe(i)] or chain

    def along(self, chain: Sequence[int]) -> List[float]:
        """How far down its chain each joint sits, 0 for the first, 1 for the last."""
        d = [0.0]
        for a, b in zip(chain, chain[1:]):
            d.append(d[-1] + math.dist(self.at[a], self.at[b]))
        return [v / (d[-1] or 1.0) for v in d]


def _lay(a: List[float], b: List[float]) -> List[Tuple[int, int]]:
    """The joints of the shorter chain on those of the longer, in order, the ends
    on the ends, each as near its own place down the limb as can be."""
    if len(a) > len(b):
        return [(i, j) for j, i in _lay(b, a)]
    if len(a) == 1:
        return [(0, 0)]
    best: Dict[Tuple[int, int], Tuple[float, List[Tuple[int, int]]]] = {(0, 0): (0.0, [(0, 0)])}
    for i in range(1, len(a)):
        for j in range(i, len(b)):
            if i == len(a) - 1 and j != len(b) - 1:
                continue
            tries = [best[i - 1, k] for k in range(i - 1, j) if (i - 1, k) in best]
            if tries:
                cost, way = min(tries, key=lambda t: t[0])
                best[i, j] = (cost + abs(a[i] - b[j]), way + [(i, j)])
    return best[len(a) - 1, len(b) - 1][1]


def match(src, dst, src_count: int = 0, dst_count: int = 0) -> Dict[int, int]:
    """``{bone of dst: bone of src}`` for every bone of ``dst`` that has a pair
    in ``src``, by name first and by the body for what is left. The roots are
    each other's."""
    n, m = src_count or len(src.bones), dst_count or len(dst.bones)
    keys = {_key(b.name): i for i, b in reversed(list(enumerate(src.bones[:n])))}
    out = {i: keys[_key(b.name)] for i, b in enumerate(dst.bones[:m]) if _key(b.name) in keys}
    out[0] = 0
    if len(out) >= m:
        return out
    a, b = _Body(src, n), _Body(dst, m)
    for role, mine in b.chains.items():
        theirs = a.chains.get(role)
        if not theirs or not mine:
            continue
        used = set(out.values())
        if a.upright and b.upright and role[0] in ("fore", "hind"):
            theirs, mine = a.short(theirs), b.short(mine)
        if len(mine) == 1:
            theirs = theirs[-1:]              # one bone for several: where the last of them points
        for i, j in _lay(a.along(theirs), b.along(mine)):
            if mine[j] not in out and theirs[i] not in used:
                out[mine[j]] = theirs[i]
    return out


# ---------------------------------------------------------------------------
# the turns

def _mul(a, b):
    ax, ay, az, aw = (a[..., k] for k in range(4))
    bx, by, bz, bw = (b[..., k] for k in range(4))
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def carry(anim: casanim.Animation, src, dst, count: int, pairs: Dict[int, int]) -> Tuple[casanim.Animation, List[str]]:
    """``anim``, on ``src``'s bones, on ``dst``'s first ``count``, by ``pairs``
    (:func:`match`). Returns it and the bones that hold their rest pose."""
    from . import animslot
    n = len(anim.key_times)
    still = np.tile(np.array([0.0, 0.0, 0.0, 1.0]), (n, 1))
    tracks = anim.tracks[1:]
    flip = np.array([-1.0, -1.0, -1.0, 1.0])
    world: List[np.ndarray] = []
    for t in tracks:
        q = np.array(t.rot, float).reshape(-1, 4) if t.rot_keys else still
        if len(q) != n:
            q = np.tile(q[:1], (n, 1))
        world.append(_mul(world[t.parent - 1], q) if t.parent and t.parent > 0 else q)
    s = dst.scale or 1.0
    out = casanim.Animation(source=anim.source, version=anim.version, length=anim.length,
                            key_times=array("f", anim.key_times), layout=anim.layout, head=anim.head, tail=None)
    out.tracks.append(casanim.Track("Scene Root", -1, (0.0, 0.0, 0.0)))
    made: List[np.ndarray] = []
    missing: List[str] = []
    for i, bone in enumerate(dst.bones[:count]):
        par = bone.parent if 0 <= bone.parent < i else -1
        above = made[par] if par >= 0 else still
        t = casanim.Track(bone.name, par + 1, tuple(float(v) / s for v in bone.pos))
        k = pairs.get(i)
        if k is None or k >= len(tracks):
            missing.append(bone.name)
            made.append(above)
        else:
            q = _mul(above * flip, world[k])
            q /= np.linalg.norm(q, axis=1, keepdims=True)
            # the short way from one key to the next
            turn = np.where((q[1:] * q[:-1]).sum(1) < 0, -1.0, 1.0)
            q[1:] *= np.cumprod(turn)[:, None]
            t.rot = array("f", q.ravel().tolist())
            made.append(world[k])
            if i == 0 or _key(tracks[k].name) == _key(bone.name):
                t.pos = animslot.own_place(tracks[k].pos, tracks[k].pivot, t.pivot) if i else array("f", tracks[k].pos)
        out.tracks.append(t)
    # where the source points each limb: from a pair to the pair of the bone below
    at, here = _Body(src, len(tracks)).at, _Body(dst, count).at
    # the root as far as the legs are long, by the lowest joint both have
    a, b = at[0][1] - min(at[k][1] for k in pairs.values() if k < len(at)), here[0][1] - min(here[i][1] for i in pairs if i < count)
    if 0 in pairs:
        root = out.tracks[1]
        if root.pos_keys != n:                # a place that never changes, on every key
            root.pos = array("f", (list(root.pos[:3]) or [0.0, 0.0, 0.0]) * n)
        animslot._move_root(root, at[0], b / a if a >= 0.1 and b >= 0.1 else 1.0)
    rest: Dict[str, Tuple[float, float, float]] = {}
    for i, bone in enumerate(dst.bones[:count]):
        if i in pairs and pairs.get(bone.parent, -1) >= 0 and i:
            a, b = at[pairs[bone.parent]], at[pairs[i]]
            rest[bone.name.lower()] = tuple(b[k] - a[k] for k in range(3))
    animslot.fit_rest(out, rest, 100)
    return out, missing
