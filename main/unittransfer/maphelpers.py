"""Work on the campaign map that is tedious with a brush (139).

* :func:`unreachable` - land of a province its own town cannot walk to, and
  :func:`give_away` - that land to the province on the other side of the wall.
* :func:`carve` - the new-region wizard's province grown out of its neighbours
  to a fair size, its town and its port placed.
* :func:`smooth_coast` - a blocky coast drawn again at the heights layer's
  resolution, twice the tiles'.

Each is one stroke of the paint session (:func:`campaint.patch`): on the screen
at once, undone with Ctrl+Z, written by *Save the map*.

The ideas are M2EX Total Mod's (``fix_mountain_splits.py``,
``carve_regions.py``, ``smooth_coast.py``, MIT), written again for any mod's
map and without scipy. Different here: which ground stops an army, and that a
coast keeps its shape by never flipping a pixel that would join or cut land or
water, where the original mends that afterwards.
"""
from __future__ import annotations

import heapq
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from . import campaint, campmap, campstrat, mapcheck, mapsnap, mapvocab
from . import i18n as _i18n
from .campmap import CampaignMap, MapError
from .mapvocab import key

#: Ground an army cannot enter. Of the 911 characters, forts and watchtowers of
#: SSHIM, Divide and Conquer and the Teutonic campaign not one stands on any of
#: these (measured 2026-12-23). Rivers are not here: fords and bridges cross them.
WALLS = ("impassable_land", "mountains_high", "mountains_low", "forest_dense")
#: a smaller piece than this is a corner nobody misses
MIN_PIECE = 4
#: tiles round a town and round a port that never change hands: the game finds
#: a port's province by looking around it
TOWN_APRON, PORT_APRON = 1, 2

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
NB8 = NB4 + ((1, 1), (1, -1), (-1, 1), (-1, -1))
Tile = Tuple[int, int]                                     # row, column


def _packed(img) -> np.ndarray:
    a = np.asarray(img.convert("RGB")).astype("i4")
    return a[..., 0] << 16 | a[..., 1] << 8 | a[..., 2]


def _tiles(cm: CampaignMap, code: str) -> np.ndarray:
    return _packed(cm.tiles(code))


def _ground(*codes: str) -> List[int]:
    return [key(g["rgb"]) for g in mapvocab.GROUND_TYPES if g["code"] in codes]


def _flood(mask: np.ndarray, starts: Sequence[Tile], near=NB8) -> np.ndarray:
    h, w = mask.shape
    seen = np.zeros(mask.shape, bool)
    todo = [s for s in starts if mask[s]]
    for s in todo:
        seen[s] = True
    while todo:
        y, x = todo.pop()
        for dy, dx in near:
            a, b = y + dy, x + dx
            if 0 <= a < h and 0 <= b < w and mask[a, b] and not seen[a, b]:
                seen[a, b] = True
                todo.append((a, b))
    return seen


def _pieces(mask: np.ndarray, near=NB8) -> List[np.ndarray]:
    left, out = mask.copy(), []
    for at in zip(*np.nonzero(mask)):
        if left[at]:
            p = _flood(left, [at], near)
            left &= ~p
            out.append(p)
    return out


def _grow(mask: np.ndarray, n: int) -> np.ndarray:
    """``mask`` and every cell within ``n`` steps, diagonals too."""
    out = mask.copy()
    for _ in range(n):
        for axis in (0, 1):
            a = np.swapaxes(out, 0, axis)
            b = a.copy()
            b[1:] |= a[:-1]
            b[:-1] |= a[1:]
            out = np.swapaxes(b, 0, axis)
    return out


class _Map:
    """The region layer as numbers, and who owns what on it."""

    def __init__(self, cm: CampaignMap):
        cm.require_grid("regions", "ground_types", "features", "heights")
        self.cm = cm
        self.key = _tiles(cm, "regions")
        self.shape = self.key.shape
        self.ground = _tiles(cm, "ground_types")
        self.sea = np.frombuffer(cm.sea, "u1").reshape(self.shape).astype(bool)
        self.regions = {key(tuple(r.rgb)): r for r in cm.index.regions if r.name}
        self.towns: Dict[int, Tile] = {k: (r.settlement[1], r.settlement[0]) for k, r in self.regions.items() if r.settlement}
        self.ports: Dict[int, Tile] = {k: (r.port[1], r.port[0]) for k, r in self.regions.items() if r.port}
        self.land = np.isin(self.key, list(self.regions))

    def name(self, k: int) -> str:
        return self.regions[k].name

    def around(self, tiles: Sequence[Tile], n: int) -> np.ndarray:
        out = np.zeros(self.shape, bool)
        for t in tiles:
            out[t] = True
        return _grow(out, n)

    def fixed(self) -> np.ndarray:
        return self.around(list(self.towns.values()), TOWN_APRON) | self.around(list(self.ports.values()), PORT_APRON)

    def touching(self, piece: np.ndarray, own: int, within: np.ndarray) -> Optional[int]:
        """The other province whose ``within`` land the piece shares most edges with."""
        count: Dict[int, int] = {}
        h, w = self.shape
        for y, x in zip(*np.nonzero(piece)):
            for dy, dx in NB4:
                a, b = y + dy, x + dx
                if 0 <= a < h and 0 <= b < w and within[a, b] and self.key[a, b] != own and self.land[a, b]:
                    k = int(self.key[a, b])
                    count[k] = count.get(k, 0) + 1
        return max(count, key=lambda k: (count[k], -k)) if count else None


# ---------------------------------------------------------------------------
# land a town cannot reach


def _reach(m: _Map) -> Tuple[np.ndarray, List[dict]]:
    """Every tile some town reaches inside its own province, and the pieces
    that are joined to a province by land but walled off from its town."""
    wall = np.isin(m.ground, _ground(*WALLS))
    reached = np.zeros(m.shape, bool)
    lost = []
    for k, (sy, sx) in m.towns.items():
        own = m.key == k
        own[sy, sx] = True
        ys, xs = np.nonzero(own)
        box = np.s_[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        at = (sy - int(ys.min()), sx - int(xs.min()))
        body = _flood(own[box], [at])                      # an island is no fault: it is reached by sea
        walk = own[box] & ~wall[box]
        walk[at] = True
        got = _flood(walk, [at])
        reached[box] |= got
        for p in _pieces(body & walk & ~got):
            if int(p.sum()) >= MIN_PIECE:
                whole = np.zeros(m.shape, bool)
                whole[box] = p
                lost.append({"own": k, "mask": whole, "tiles": int(p.sum())})
    return reached, lost


def _at(mask: np.ndarray) -> List[int]:
    """A tile of the piece near its middle, as ``[x, y]``."""
    ys, xs = np.nonzero(mask)
    i = int(np.argmin((ys - ys.mean()) ** 2 + (xs - xs.mean()) ** 2))
    return [int(xs[i]), int(ys[i])]


def _lost(m: _Map) -> List[dict]:
    reached, lost = _reach(m)
    fixed = m.fixed()
    for p in lost:
        p["at"] = _at(p["mask"])
        p["to"] = m.touching(p["mask"], p["own"], reached)
        p["why"] = ""
        if p["to"] is None:
            p["why"] = _i18n.msg("eng.maphelpers.no_way_in", "no town of any province can walk there")
        elif not (p["mask"] & ~fixed).any():
            p["to"], p["why"] = None, _i18n.msg("eng.maphelpers.at_a_port", "it stands at a port, whose land stays its own")
    lost.sort(key=lambda p: (p["to"] is None, -p["tiles"]))
    return lost


def unreachable(sess) -> dict:
    """The pieces, those a neighbour could have first, then by size: whose, how big, where, and who could have each."""
    m = _Map(sess.cm)
    return {"ok": True, "state": sess.state(), "pieces": [
        {"region": m.name(p["own"]), "tiles": p["tiles"], "at": p["at"], "why": p["why"],
         "to": m.name(p["to"]) if p["to"] is not None else "",
         "cells": np.argwhere(p["mask"])[:, ::-1].ravel().tolist()} for p in _lost(m)]}


def give_away(sess, body: dict) -> dict:
    """The pieces named by a tile of theirs (``pieces``; all of them without
    it), each to the province it lies open to."""
    m = _Map(sess.cm)
    want = body.get("pieces")
    fixed, new, done = m.fixed(), m.key.copy(), []
    for p in _lost(m):
        if p["to"] is None or (want is not None and not any(p["mask"][int(y), int(x)] for x, y in want)):
            continue
        own = m.key == p["own"]
        own[m.towns[p["own"]]] = True
        new[p["mask"] & ~fixed] = p["to"]
        # the wall behind it, now cut off from the rest of its province
        left = own & (new == p["own"])
        left[m.towns[p["own"]]] = True
        off = _flood(own, [m.towns[p["own"]]]) & left & ~_flood(left, [m.towns[p["own"]]]) & ~fixed
        new[off] = p["to"]
        done.append(p)
    if not done:
        raise MapError(_i18n.msg("eng.maphelpers.nothing_to_give", "there is no such piece of land to give away; look for it again"))
    label = _i18n.msgN("eng.maphelpers.gave", len(done), "{count} piece of land its town could not reach, given to a neighbour",
                       "{count} pieces of land their towns could not reach, given to neighbours")
    return campaint.patch(sess, {"regions": new}, label)


# ---------------------------------------------------------------------------
# a province out of its neighbours

#: how much of its neighbours' mean size a new province gets, and never more
#: than an equal share with them
SHARE = 0.85
#: tiles between two towns
TOWN_GAP = 5
SEED_REACH, PORT_REACH = 12, 10


def _cost(m: _Map) -> np.ndarray:
    """What a step costs a border: rivers and mountains stop it, and a little
    noise, the same every time, keeps it from running straight."""
    noise = _blur(np.random.default_rng(139).random(m.shape), 3.0)
    noise = (noise - noise.min()) / max(1e-9, float(np.ptp(noise)))
    wall = np.isin(m.ground, _ground(*WALLS))
    return 1.0 + 4.0 * noise + 30.0 * (_tiles(m.cm, "features") != 0) + 12.0 * wall


def _distance(cost: np.ndarray, start: Tile, allowed: np.ndarray) -> Tuple[np.ndarray, Dict[Tile, Tile]]:
    h, w = cost.shape
    dist = np.full(cost.shape, np.inf)
    dist[start] = 0.0
    back: Dict[Tile, Tile] = {}
    todo = [(0.0, start)]
    while todo:
        d, (y, x) = heapq.heappop(todo)
        if d > dist[y, x]:
            continue
        for dy, dx in NB8:
            a, b = y + dy, x + dx
            if 0 <= a < h and 0 <= b < w and allowed[a, b]:
                n = d + (1.414 if dy and dx else 1.0) * cost[a, b]
                if n < dist[a, b]:
                    dist[a, b] = n
                    back[a, b] = (y, x)
                    heapq.heappush(todo, (n, (a, b)))
    return dist, back


def carve(sess, body: dict) -> dict:
    """The wizard's open province painted from ``at`` (``[x, y]``): grown over
    its neighbours until it has a fair size (``share`` times it), every
    neighbour left whole with its town and its port; the town, and the port
    when the record wants one and the coast is near."""
    spec = sess.new_region
    if not spec:
        raise MapError(_i18n.msg("eng.maphelpers.open_the_record", "open the new region's record first: the land needs a colour to be painted in"))
    m = _Map(sess.cm)
    h, w = m.shape
    mine = int(spec["key"])
    if (m.key == mine).any():
        raise MapError(_i18n.msg("eng.maphelpers.painted_already", "{name} has land already: undo that first, or go on with the brush", name=spec["name"]))
    ground, feats, sea = (mapcheck._triples(sess.cm.tiles("ground_types")), mapcheck._triples(sess.cm.tiles("features")), sess.cm.sea)

    def seat(x: int, y: int) -> bool:
        k = m.key[y, x]
        if not (1 <= x < w - 1 and 1 <= y < h - 1) or k not in m.towns or (m.key[y - 1:y + 2, x - 1:x + 2] != k).any():
            return False
        if any(max(abs(y - a), abs(x - b)) < TOWN_GAP for a, b in m.towns.values()) or m.ground[y, x] in _ground(*WALLS):
            return False
        return not mapcheck.marker_faults(sess.cm, (x, y), "settlement", ground, feats, sea)
    try:
        x0, y0 = int(body["at"][0]), int(body["at"][1])
        size = min(2.0, max(0.25, float(body.get("share") or 1.0)))
    except (KeyError, TypeError, ValueError, IndexError):
        raise MapError(_i18n.msg("eng.maphelpers.click_the_town", "click the tile where its town should stand")) from None
    found = mapsnap.nearest(w, h, x0, y0, seat, SEED_REACH)
    if found is None:
        raise MapError(_i18n.msg("eng.maphelpers.no_seat", "no tile near {x},{y} can hold a town: it needs open land inside a province, {gap} tiles from the next town", x=x0, y=y0, gap=TOWN_GAP))
    seed = (found[1], found[0])

    # who gives land: the province it stands in and those near enough to it
    home = int(m.key[seed])
    near = max(6.0, float(np.sqrt((m.key == home).sum() / np.pi)))
    yy, xx = np.ogrid[:h, :w]
    circle = (yy - seed[0]) ** 2 + (xx - seed[1]) ** 2 <= near ** 2
    donors = [k for k in m.towns if k == home or ((m.key == k) & circle).sum() >= 9]
    cost = _cost(m)
    body_of, theirs, keep = {}, np.full(m.shape, np.inf), np.zeros(m.shape, bool)
    for k in donors:
        own = m.key == k
        own[m.towns[k]] = True
        d, back = _distance(cost, m.towns[k], own)
        body_of[k] = np.isfinite(d)
        theirs[body_of[k]] = d[body_of[k]]
        if k in m.ports:                                   # its way to its own port, three tiles wide
            shore = [t for t in zip(*np.nonzero(m.around([m.ports[k]], 1) & body_of[k]))]
            at = min(shore, key=lambda t: d[t], default=None)
            while at is not None:
                keep |= m.around([at], 1)
                at = back.get(at)
    keep |= m.fixed()
    land = np.isin(m.key, donors) & np.isfinite(theirs)
    ours, _b = _distance(cost, seed, land)
    sizes = [int((m.key == k).sum()) for k in donors]
    target = size * min(SHARE * sum(sizes) / len(sizes), sum(sizes) / (len(sizes) + 1))
    # a tile goes over when the way to the new town is so many times shorter
    # than to its own: a ratio closes round the town, a difference runs away
    # from it in arms
    lo, hi = 0.0, 50.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if (land & ~keep & (ours < mid * theirs)).sum() > target:
            hi = mid
        else:
            lo = mid
    take = land & ~keep & (ours < lo * theirs)
    take[seed] = True
    for _ in range(3):                                     # no strips a tile wide
        a = np.pad(take, 1)
        near8 = sum(a[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx].astype("i4") for dy, dx in NB8)
        take &= near8 >= 3
    take[seed[0] - 1:seed[0] + 2, seed[1] - 1:seed[1] + 2] |= land[seed[0] - 1:seed[0] + 2, seed[1] - 1:seed[1] + 2]
    take = _flood(take, [seed], NB4)
    # what that cut off from a neighbour's town comes along
    for k in donors:
        rest = body_of[k] & ~take
        rest[m.towns[k]] = True
        cut = rest & ~_flood(rest, [m.towns[k]], NB4) & (m.key == k)
        for p in _pieces(cut, NB4):
            if (_grow(p, 1) & take).any() and not (p & keep).any():
                take |= p
    tiles = int(take.sum())
    if tiles < 9:
        raise MapError(_i18n.msg("eng.maphelpers.no_land", "there is no room for a province there: the towns and ports around it keep their own land"))
    new = m.key.copy()
    new[take] = mine
    new[seed] = key(mapvocab.SETTLEMENT_RGB)
    note = ""
    if spec.get("port"):
        port = _port_tile(sess.cm, m, take, seed)
        if port:
            new[port] = key(mapvocab.PORT_RGB)
        else:
            note = _i18n.msg("eng.maphelpers.no_port", "no coast near its town can hold a port: place one by hand, or do without")
    out = campaint.patch(sess, {"regions": new}, _i18n.msg("eng.maphelpers.carved", "{name} carved out of {donors}", name=spec["name"],
                                                           donors=", ".join(m.name(k) for k in donors if ((m.key == k) & take).any())), note)
    out["carved"] = {"tiles": tiles, "town": [seed[1], seed[0]],
                     "from": [{"region": m.name(k), "was": n, "now": int((new == k).sum())} for k, n in zip(donors, sizes)]}
    return out


def _port_tile(cm: CampaignMap, m: _Map, take: np.ndarray, seed: Tile) -> Optional[Tile]:
    ground, feats, sea = mapcheck._triples(cm.tiles("ground_types")), mapcheck._triples(cm.tiles("features")), cm.sea
    others = m.around(list(m.ports.values()), PORT_APRON + 1)
    ys, xs = np.nonzero(take)
    for y, x in sorted(zip(ys.tolist(), xs.tolist()), key=lambda t: (t[0] - seed[0]) ** 2 + (t[1] - seed[1]) ** 2):
        if max(abs(y - seed[0]), abs(x - seed[1])) > PORT_REACH:
            continue
        around = np.s_[max(0, y - PORT_APRON):y + PORT_APRON + 1, max(0, x - PORT_APRON):x + PORT_APRON + 1]
        if (y, x) == seed or others[y, x] or (m.land[around] & ~take[around]).any():
            continue
        if not mapcheck.marker_faults(cm, (x, y), "port", ground, feats, sea):
            return y, x
    return None


# ---------------------------------------------------------------------------
# a coast

#: strength -> (blur, how far a bay or a cape may go), in pixels of the heights
#: layer, two to a tile
STRENGTHS = {"light": (2.0, 0.8), "medium": (3.5, 1.4), "strong": (5.0, 2.2)}
FEATHER, FAR = 8, 14


def _blur(a: np.ndarray, sigma: float) -> np.ndarray:
    r = max(1, int(sigma * 3))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    out = np.pad(a, r, mode="edge")
    out = sum(k[i] * out[i:i + a.shape[0]] for i in range(2 * r + 1))
    return sum(k[i] * out[:, i:i + a.shape[1]] for i in range(2 * r + 1))


def _how_far(mask: np.ndarray, far: int = FAR) -> np.ndarray:
    """The distance to the nearest cell of ``mask``, up to ``far``."""
    out = np.full(mask.shape, float(far))
    h, w = mask.shape
    for dy in range(-far, far + 1):
        for dx in range(-far, far + 1):
            d = (dy * dy + dx * dx) ** 0.5
            if d >= far or abs(dy) >= h or abs(dx) >= w:
                continue
            here = np.s_[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)]
            there = np.s_[max(0, -dy):h + min(0, -dy), max(0, -dx):w + min(0, -dx)]
            np.minimum(out[here], np.where(mask[there], d, far), out=out[here])
    return out


def _nearest(mask: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """For every cell the row and column of a cell of ``mask`` next to it."""
    h, w = mask.shape
    ry, rx = np.where(mask, np.arange(h)[:, None], -1), np.where(mask, np.arange(w)[None, :], -1)
    while (ry < 0).any() and mask.any():
        for dy, dx in NB4 + NB8[4:]:
            here = np.s_[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)]
            there = np.s_[max(0, -dy):h + min(0, -dy), max(0, -dx):w + min(0, -dx)]
            empty = (ry[here] < 0) & (ry[there] >= 0)
            ry[here], rx[here] = np.where(empty, ry[there], ry[here]), np.where(empty, rx[there], rx[here])
    return ry, rx


#: the eight cells round one, in order round it
RING = ((-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1))


def _simple() -> List[bool]:
    """Whether the middle of a 3 x 3 may change sides and join or cut nothing:
    one piece of land around it (corners count), and one of the water it
    touches (they do not). By the ring as bits, land set."""
    out = []
    for bits in range(256):
        land = [bool(bits >> i & 1) for i in range(8)]
        grid = {RING[i]: land[i] for i in range(8)}

        def parts(want: bool, near, starts) -> int:
            left, n = {c for c, v in grid.items() if v == want}, 0
            for s in starts:
                if s in left:
                    n += 1
                    todo = [s]
                    left.discard(s)
                    while todo:
                        y, x = todo.pop()
                        for dy, dx in near:
                            c = (y + dy, x + dx)
                            if c in left:
                                left.discard(c)
                                todo.append(c)
            return n
        out.append(parts(True, NB8, RING) == 1 and parts(False, NB4, [c for c in RING if 0 in c]) == 1)
    return out


_SIMPLE = _simple()


def _is_simple(land: np.ndarray, y: int, x: int) -> bool:
    h, w = land.shape
    bits = 0
    for i, (dy, dx) in enumerate(RING):
        a, b = min(max(y + dy, 0), h - 1), min(max(x + dx, 0), w - 1)
        bits |= int(land[a, b]) << i
    return _SIMPLE[bits]


def _standing(sess) -> Set[Tile]:
    """Every tile a campaign on this map puts something on: characters, forts,
    towers, resources. As ``(row, column)``."""
    from . import keyblock as kb, regiondel
    from pathlib import Path
    out: Set[Tile] = set()
    for c in regiondel.campaigns_reading(sess.mod, sess.cm):
        try:
            sf = campstrat.parse_strat(kb.read_text(Path(sess.mod.data) / c["strat"], campmap.ENCODING))
        except (OSError, ValueError):
            continue
        for n in sf.nodes:
            if n.fields.get("x") is not None and n.fields.get("y") is not None:
                x, y = sess.cm.image_xy(int(n.fields["x"]), int(n.fields["y"]))
                if sess.cm.terrain.in_bounds(x, y):
                    out.add((y, x))
    return out


def smooth_coast(sess, body: dict) -> dict:
    """The coast inside ``box`` (``[x0, y0, x1, y1]``, tiles) without its steps.

    How far each pixel is from the shore is blurred, and a little smooth noise
    makes bays and capes (``ragged``). Land comes and goes only where that joins
    and cuts nothing, on the pixels and on the tiles the game samples from them.
    Towns, ports, rivers and everything a campaign places stay on their ground.
    """
    cm = sess.cm
    m = _Map(cm)
    cm.require_grid("climates")
    h, w = m.shape
    try:
        x0, y0, x1, y1 = (int(v) for v in body["box"])
    except (KeyError, TypeError, ValueError):
        raise MapError(_i18n.msg("eng.maphelpers.no_box", "choose the part of the map to smooth")) from None
    x0, x1, y0, y1 = max(0, min(x0, x1)), min(w - 1, max(x0, x1)), max(0, min(y0, y1)), min(h - 1, max(y0, y1))
    if x1 - x0 < 4 or y1 - y0 < 4:
        raise MapError(_i18n.msg("eng.maphelpers.box_too_small", "that part of the map is too small: at least 5 by 5 tiles"))
    blur, wiggle = STRENGTHS.get(str(body.get("strength") or "medium"), STRENGTHS["medium"])

    # the part, with a margin that is read and never written
    pad = 8
    ty, tx = max(0, y0 - pad), max(0, x0 - pad)
    tb = np.s_[ty:min(h, y1 + pad + 1), tx:min(w, x1 + pad + 1)]
    vb = np.s_[2 * ty:2 * min(h, y1 + pad + 1) + 1, 2 * tx:2 * min(w, x1 + pad + 1) + 1]
    full = {c: _packed(cm.layer(c)) for c in ("heights", "ground_types", "climates")}
    hei, gro, cli = (full[c][vb].copy() for c in ("heights", "ground_types", "climates"))
    r, g, b = hei >> 16, hei >> 8 & 255, hei & 255
    land0 = (r == g) & (g == b) & (r > 0)

    still = m.around(list(m.towns.values()), 2) | m.around(list(m.ports.values()), 3) | m.around(list(_standing(sess)), 1)
    still |= _grow(_tiles(cm, "features") != 0, 1)
    held = np.repeat(np.repeat(still[tb], 2, 0), 2, 1)
    held = np.pad(held, ((0, 1), (0, 1)), mode="edge")
    held = _grow(held, 1)
    inside = np.zeros(land0.shape, bool)
    inside[2 * (y0 - ty):2 * (y1 - ty) + 3, 2 * (x0 - tx):2 * (x1 - tx) + 3] = True
    weight = np.clip(_how_far(~inside, FEATHER + 1) / FEATHER, 0, 1)
    weight[held] = 0

    signed = _how_far(~land0) - _how_far(land0)
    want = _blur(signed, blur)
    if body.get("ragged", True):
        rng = np.random.default_rng(139)
        n = _blur(rng.standard_normal(land0.shape), 6.0)
        want = want + wiggle * n / max(1e-9, float(n.std()))
    want = weight * want + (1 - weight) * signed
    land = land0.copy()
    centre = land[1::2, 1::2].copy()                       # what the game reads each tile from
    H, W = land.shape
    todo = [(abs(float(want[y, x])), int(y), int(x)) for y, x in zip(*np.nonzero(((want > 0) != land0) & (weight > 0)))]
    todo.sort()
    while todo:
        later, moved = [], False
        for d, y, x in todo:
            mid = y % 2 == 1 and x % 2 == 1
            if _is_simple(land, y, x) and (not mid or _is_simple(centre, y // 2, x // 2)):
                land[y, x] = not land[y, x]
                if mid:
                    centre[y // 2, x // 2] = land[y, x]
                moved = True
            else:
                later.append((d, y, x))
        todo = later if moved else []

    up, down = land & ~land0, land0 & ~land
    if not up.any() and not down.any():
        return {"ok": True, "changed": {}, "tiles": 0, "state": sess.state(),
                "note": _i18n.msg("eng.maphelpers.smooth_already", "nothing to smooth there: the coast is even already, or all of it is held by towns, ports, rivers and armies")}
    h0, g0, c0 = hei.copy(), gro.copy(), cli.copy()
    sands = _ground("beach")
    dry = _nearest(land0 & ~np.isin(g0, sands)) if (land0 & ~np.isin(g0, sands)).any() else _nearest(land0)
    wet = _nearest(~land0)
    for a, old in ((hei, h0), (gro, g0), (cli, c0)):
        a[up] = old[dry[0][up], dry[1][up]]
        a[down] = old[wet[0][down], wet[1][down]]
    # the shore beside what moved: no cliff where there was a step, a beach where there was one
    shore = _how_far(~land, 8)
    by = _how_far(up | down, 6) < 6
    lit = land & by & (weight > 0)
    cap = np.floor(1 + 1.5 * shore + 0.6 * shore ** 2)
    grey = np.minimum(hei >> 16, cap.astype("i4")).clip(1, 255)
    hei[lit] = (grey << 16 | grey << 8 | grey)[lit]
    gro[lit & (shore <= 2) & np.isin(gro, _ground("mountains_high", "mountains_low"))] = _ground("hills")[0]
    sandy = _how_far(np.isin(g0, sands) & land0, 7) < 6
    inland = lit & (shore > 1.5) & np.isin(gro, sands)
    gro[inland] = g0[dry[0][inland], dry[1][inland]]
    gro[lit & (shore <= 1.5) & sandy] = sands[0]

    out = {}
    for c, a in (("heights", hei), ("ground_types", gro), ("climates", cli)):
        out[c] = full[c]
        out[c][vb] = np.where(weight > 0, a, full[c][vb])
    # the tiles whose middle changed sides, on the region layer
    water = campaint.water_palette(cm)["layers"].get("regions")
    was, now = land0[1::2, 1::2], land[1::2, 1::2]
    reg = m.key[tb].copy()
    part = m.land[tb]
    if water is not None:
        gone = was & ~now & part
        reg[gone] = water["key"]
        new = now & ~was & (reg == water["key"])
        if new.any() and part.any():
            ry, rx = _nearest(part & was)
            reg[new] = m.key[tb][ry[new], rx[new]]
    out["regions"] = m.key.copy()
    out["regions"][tb] = reg
    res = campaint.patch(sess, out, _i18n.msg("eng.maphelpers.smoothed", "coast smoothed, {land} tiles made land and {sea} made sea",
                                              land=int((now & ~was).sum()), sea=int((was & ~now).sum())))
    res["coast"] = {"land": int((now & ~was).sum()), "sea": int((was & ~now).sum())}
    return res
