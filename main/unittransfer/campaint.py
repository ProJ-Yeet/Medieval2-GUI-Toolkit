"""The paint tool: strokes, unlimited undo, and the write. Phase 16e.

:mod:`unittransfer.campmap` reads the map and owns the region record. This is
the other half - the one that changes pixels - and the split is deliberate:
everything here mutates, and a module that mutates should not also be the one
everything else reads through.

**Python owns the bytes.** The browser draws a provisional trail under the
cursor and posts the pointer samples; this module expands them, snaps the
colour, refuses what must not be written, applies it to the layer image the
whole server is already reading, and answers with the tiles that actually
changed. The browser replaces its trail with that answer. So there is one brush
that decides pixels, one undo stack, one backup and one file writer, and a
disagreement between the preview and the file cannot outlive a pointer-up.

Five tools, from the two reference editors that have any::

    pencil   one tile
    brush    a disc or square of tiles, interpolated along the drag
    bucket   four-connected flood fill of one colour on one layer
    pipette  reads - it never writes, and is answered by /api/map/probe
    water    Demir's water brush: regions, heights and ground types together

**Region-colour snapping** is the rule that makes the first four safe. Painting
``map_regions.tga`` never writes a colour picked off the screen: it writes the
selected region's canonical RGB out of ``descr_regions.txt``, or the sea colour
measured off this mod's own map. Drift is therefore impossible - a province
painted one channel off is a province the engine cannot see, and DaC ships
exactly that mistake in a 517-tile hole at (318,54) - and the two marker colours
can never be produced by accident, because they are not in the palette at all.
They are placed by the wizard, one tile at a time, and a stroke that would cover
one skips it and says how many it protected.

**One colour per layer per stroke.** Every tool here writes a single value, so a
stroke is a tile list plus one RGB rather than a bitmap. That is what makes the
undo stack cheap enough to be unlimited: Geomod has one level, Mylae keeps one
snapshot of the whole layer and Demir has no undo at all, and all three are
paying for a model where a stroke could have been anything.

**The tile is the unit, and the block is what a tile owns.** Three of the ten
layers are one pixel per tile; the others are 2W x 2H or 2W+1 x 2H+1, and a
tile there is a block of pixels rather than one. :func:`block` is that rule,
and it partitions the layer exactly - every pixel of an aligned layer belongs
to exactly one tile, the ``2W+1`` layers' leading row and column included, so
painting cannot leave a stale seam between two tiles that were both painted.
The block always contains the pixel the engine samples, which is the invariant
the tests hold it to: paint a tile, and :meth:`CampaignMap.centres` at that
tile is the colour that was painted.

Nothing here writes to disk until :func:`apply_paint`. Until then the strokes
live in the layer images the server is already serving from, so the probe, the
legend and the layer PNGs all show the unsaved state - there is no second copy
of the pixels to disagree with the first. What that costs is stated in
:class:`PaintSession`: a map re-read from disk underneath an unsaved session
drops it, and says so rather than saving over what changed.
"""
from __future__ import annotations

import time
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from . import campmap, mapvocab
from .campmap import (BASE_REL, ENCODING, LAYER_BY_CODE, REGIONS_REL, RWM_REL,
                      CampaignMap, MapError, key)
from .maptga import encode
from .mapvocab import PORT_RGB, SETTLEMENT_RGB, unkey
from . import i18n as _i18n

#: The layers a brush may touch: the eight with a fixed relationship to the tile
#: grid. ``water_surface`` and ``map_FE`` are pictures - they are stretched over
#: the map for looks and a tile means nothing in them - so they are not offered.
PAINTABLE: Tuple[str, ...] = ("regions", "heights", "ground_types", "climates",
                              "features", "trade_routes", "roughness", "fog")

#: ``pipette`` is not here because it does not write; it is one probe request.
TOOLS: Tuple[str, ...] = ("pencil", "brush", "bucket", "water")

#: The three layers Demir's water brush writes together. A tile that is sea on
#: one and land on another is the mismatch that puts a ship on a hill.
WATER_LAYERS: Tuple[str, ...] = ("regions", "heights", "ground_types")

#: The widest brush, in tiles across. **Size is the width, not the radius**,
#: and only odd widths exist - a brush is a disc or a square centred on the tile
#: under the cursor, and an even one has no centre tile to be under it. 33 is a
#: sixteenth of DaC's map in one stroke, which is as coarse as a tool whose
#: whole point is placing single pixels has any business being; a bucket does
#: the big areas.
BRUSH_MAX = 33

#: How many pixel deltas the undo stack holds before the oldest stroke is let
#: go. Unlimited in the sense that matters - there is no level count - with the
#: one bound being memory, and the answer says when it bites. Three ints per
#: delta, so this is about 48 MB in the worst case anyone can reach by hand.
UNDO_BUDGET = 4_000_000

#: A tile whose region pixel is one of these is skipped by every stroke and
#: counted. Painting over a settlement marker deletes a city.
PROTECTED: Tuple[int, ...] = (key(SETTLEMENT_RGB), key(PORT_RGB))


# ---------------------------------------------------------------------------
# the tile -> pixel rule


def block(size_rule: str, x: int, y: int) -> Tuple[int, int, int, int]:
    """The inclusive pixel rectangle tile ``(x, y)`` owns on a layer.

    ``tile``    the pixel itself.
    ``double``  ``(2x, 2y)`` to ``(2x+1, 2y+1)`` - an exact 2x2 partition.
    ``centre``  ``(2x+1, 2y+1)`` to ``(2x+2, 2y+2)``, and tile 0 takes the
                leading row and column as well, because otherwise nothing owns
                them and a painted coastline keeps a one-pixel seam of the old
                map along two edges.

    The engine's own sample point - ``(2x+1, 2y+1)`` on a ``centre`` layer,
    ``(2x, 2y)`` on a ``double`` one - is inside the rectangle in every case,
    which is the whole point: what the tile view shows after a stroke is what
    was painted.
    """
    if size_rule == "tile":
        return x, y, x, y
    if size_rule == "double":
        return 2 * x, 2 * y, 2 * x + 1, 2 * y + 1
    if size_rule == "centre":
        return (2 * x if x == 0 else 2 * x + 1,
                2 * y if y == 0 else 2 * y + 1,
                2 * x + 2, 2 * y + 2)
    raise MapError(_i18n.msg("eng.campaint.a_layer_has_no_relationship_to", "a {size_rule} layer has no relationship to the tile grid, so a tile cannot be painted on it", size_rule=repr(size_rule)))


# ---------------------------------------------------------------------------
# palettes - what a layer is allowed to be painted


def _census(cm: CampaignMap, code: str, cap: int) -> List[dict]:
    """The colours a layer actually uses, biggest first. The fallback palette.

    Heights, roughness, fog and trade routes have a rule or a magnitude rather
    than a vocabulary, so the only honest palette for them is the map's own
    colours - which is also the palette somebody wants, because matching the
    height of the tile next door is the whole job.
    """
    # the same ceiling layer_legend counts to, and for the same reason: a
    # bigger one allocates a table sixteen times the size for no more answers
    got = cm.tiles(code).getcolors(1 << 20) or []
    got.sort(key=lambda c: -c[0])
    climates = mapvocab.climate_index(cm.mod) if code == "climates" else {}
    out = []
    for count, rgb in got[:cap]:
        name, code_name = campmap._colour_name(cm, code, rgb, climates)
        out.append({"rgb": list(rgb), "key": key(rgb), "count": count,
                    "name": name, "code_name": code_name})
    return out


def palette(cm: CampaignMap, code: str) -> dict:
    """What may be written to one layer, and where the list came from.

    Four layers have a real vocabulary and their palette is that table, so a
    colour outside it is refused rather than written - an unknown colour on
    ``map_ground_types.tga`` is precisely what 16f exists to report, and a paint
    tool that can create one is a tool that manufactures its own bug reports.
    The other four get the map's own colours and are open, with the rule that
    governs them said on the screen.
    """
    ly = LAYER_BY_CODE[code]
    out = {"code": code, "label": ly["label"], "file": ly["file"],
           "size": ly["size"], "closed": True, "note": "", "problem": "",
           "colours": []}
    if code == "regions":
        # the region list IS the palette, and every entry is a canonical RGB out
        # of descr_regions.txt rather than a colour read off the picture
        out["note"] = ("Every colour here is a region's own, out of "
                       "descr_regions.txt. The brush writes that number and "
                       "nothing else, so a province cannot drift a channel.")
        out["colours"] = [{"rgb": list(r.rgb), "key": r.rgb_key,
                           "name": r.settlement or r.name, "code_name": r.name,
                           "region": r.name} for r in cm.regions.records]
        return out
    if code == "ground_types":
        out["note"] = ("The engine's sixteen, cross-checked between "
                       "TWMapReader's enum and Mylae's table.")
        out["colours"] = [{"rgb": list(g["rgb"]), "key": key(g["rgb"]),
                           "name": g["name"], "code_name": g["code"]}
                          for g in mapvocab.GROUND_TYPES]
        return out
    if code == "features":
        out["note"] = ("The arbiter's own table. Black is `none`, and a "
                       "settlement or port standing on a river, ford, source or "
                       "volcano is the back-to-menu crash, so a marker is "
                       "refused over those four.")
        out["colours"] = [{"rgb": list(f["rgb"]), "key": key(f["rgb"]),
                           "name": f["name"], "code_name": f["code"]}
                          for f in mapvocab.FEATURES]
        return out
    if code == "climates":
        climates = mapvocab.climates(cm.mod)
        out["note"] = (f"{len(climates)} climates, read out of this mod's own "
                       f"descr_climates.txt - every mod renames them.")
        out["colours"] = [{"rgb": list(c["rgb"]), "key": key(c["rgb"]),
                           "name": c["name"], "code_name": c["code"]}
                          for c in climates if c["rgb"]]
        if not out["colours"]:
            out["closed"] = False
            out["note"] = ("This mod declares no climate colours, so there is "
                           "no table to hold a stroke to - the palette is the "
                           "colours already on the map.")
            out["colours"] = _census(cm, code, campmap.LEGEND_MAX)
        return out
    out["closed"] = False
    out["colours"] = _census(cm, code, campmap.LEGEND_MAX)
    out["note"] = ("Heights is a rule, not a table: a tile is sea when its "
                   "pixel is not greyscale, or is pure black. These are the "
                   "colours already on this map, biggest first."
                   if code == "heights" else
                   "This layer is a magnitude rather than a vocabulary, so the "
                   "palette is the colours already on this map.")
    return out


def water_palette(cm: CampaignMap) -> dict:
    """The three colours this mod paints its own sea, measured off the map.

    Demir's water brush writes a hard-coded triple per layer. That is right for
    one mod and wrong for the next, because the region layer's sea colour is
    declared nowhere - ``descr_regions.txt`` has no ocean record - so it is
    whatever the mod's author happened to use, and vanilla and DaC do not agree.

    So it is measured: the commonest colour on each of the three layers among
    the tiles the engine treats as sea, with the count beside it, so the number
    is a measurement on the screen rather than a constant in the source.
    """
    sea = cm.sea
    idx = [i for i, s in enumerate(sea) if s]
    out: Dict[str, dict] = {}
    for code in WATER_LAYERS:
        data = cm.tiles(code).tobytes()
        counts: Dict[int, int] = {}
        for i in idx:
            p = i * 3
            k = (data[p] << 16) | (data[p + 1] << 8) | data[p + 2]
            counts[k] = counts.get(k, 0) + 1
        # the markers are never the sea, whatever a census says: a port pixel
        # stands in the water by definition
        for k in PROTECTED:
            counts.pop(k, None)
        if not counts:
            continue
        k, n = max(counts.items(), key=lambda kv: kv[1])
        out[code] = {"rgb": list(unkey(k)), "key": k, "tiles": n,
                     "share": round(n * 100.0 / max(1, len(idx)), 1)}
    return {"sea_tiles": len(idx), "layers": out,
            "ok": len(out) == len(WATER_LAYERS)}


def palettes(cm: CampaignMap) -> dict:
    """Every paintable layer's palette and the water brush's, in one call.

    All of it is small and all of it is wanted before the first stroke, so it is
    one request rather than nine - the same trade :func:`campmap.view` makes.
    """
    out: dict = {"layers": [], "tools": list(TOOLS), "brush_max": BRUSH_MAX,
                 "markers": {"settlement": list(SETTLEMENT_RGB),
                             "port": list(PORT_RGB)}}
    for code in PAINTABLE:
        try:
            cm.require_grid(code)
            cm.layer(code)
            out["layers"].append(palette(cm, code))
        except MapError as exc:
            ly = LAYER_BY_CODE[code]
            out["layers"].append({"code": code, "label": ly["label"],
                                  "file": ly["file"], "size": ly["size"],
                                  "closed": True, "colours": [], "note": "",
                                  "problem": str(exc)})
    try:
        out["water"] = water_palette(cm)
    except MapError as exc:
        out["water"] = {"sea_tiles": 0, "layers": {}, "ok": False,
                        "problem": str(exc)}
    return out


# ---------------------------------------------------------------------------
# the brush geometry
#
# The browser draws a provisional trail with the same two shapes, so the cursor
# tells the truth while the drag is happening; it then throws that away for what
# comes back from here. This is the copy that decides pixels.


def _stamp(out: Set[Tuple[int, int]], cx: int, cy: int, radius: int,
           round_: bool, w: int, h: int) -> None:
    r2 = radius * radius
    for y in range(max(0, cy - radius), min(h, cy + radius + 1)):
        for x in range(max(0, cx - radius), min(w, cx + radius + 1)):
            if round_ and (x - cx) ** 2 + (y - cy) ** 2 > r2:
                continue
            out.add((x, y))


def _line(x0: int, y0: int, x1: int, y1: int) -> Iterable[Tuple[int, int]]:
    """Bresenham, integers only. A drag samples at 60 Hz and moves faster."""
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        yield x0, y0
        if x0 == x1 and y0 == y1:
            return
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def expand(points: Sequence[Sequence[int]], size: int, shape: str,
           w: int, h: int) -> List[Tuple[int, int]]:
    """The tiles a drag covers: every sample stamped, and the gaps joined.

    A pointer at 60 Hz over a map moving 40 tiles a second leaves gaps, and a
    brush that paints only where an event happened writes a dotted line. So
    consecutive samples are joined with a straight line of tiles before
    stamping.
    """
    size = max(1, min(BRUSH_MAX, int(size or 1)))
    radius = (size - 1) // 2                  # width in tiles -> tiles either side
    round_ = shape != "square"
    out: Set[Tuple[int, int]] = set()
    prev: Optional[Tuple[int, int]] = None
    for p in points:
        try:
            x, y = int(p[0]), int(p[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if prev is None:
            _stamp(out, x, y, radius, round_, w, h)
        else:
            for lx, ly in _line(prev[0], prev[1], x, y):
                _stamp(out, lx, ly, radius, round_, w, h)
        prev = (x, y)
    return sorted(out)


def flood(cm: CampaignMap, code: str, sx: int, sy: int) -> List[Tuple[int, int]]:
    """Every tile four-connected to ``(sx, sy)`` and the same colour as it.

    Four-connected rather than eight, and that is the same ruling
    :attr:`CampaignMap.neighbours` makes for the same reason: the engine moves
    cardinally, so two areas that meet only at a corner are two areas.

    On the tile view, never on the native pixels. A bucket on a ``2W+1`` layer
    that flooded native pixels would run through the seams between tiles and
    fill by a rule nobody can see on the screen.
    """
    w, h = cm.terrain.width, cm.terrain.height
    if not (0 <= sx < w and 0 <= sy < h):
        raise MapError(_i18n.msg("eng.campaint.is_off_the_x_tile_grid", "{sx},{sy} is off the {w}x{h} tile grid", sx=sx, sy=sy, w=w, h=h))
    data = cm.tiles(code).tobytes()

    def at(i: int) -> int:
        p = i * 3
        return (data[p] << 16) | (data[p + 1] << 8) | data[p + 2]

    want = at(sy * w + sx)
    seen = bytearray(w * h)
    start = sy * w + sx
    seen[start] = 1
    stack = [start]
    out: List[Tuple[int, int]] = []
    while stack:
        i = stack.pop()
        if at(i) != want:
            continue
        x, y = i % w, i // w
        out.append((x, y))
        if x > 0 and not seen[i - 1]:
            seen[i - 1] = 1
            stack.append(i - 1)
        if x < w - 1 and not seen[i + 1]:
            seen[i + 1] = 1
            stack.append(i + 1)
        if y > 0 and not seen[i - w]:
            seen[i - w] = 1
            stack.append(i - w)
        if y < h - 1 and not seen[i + w]:
            seen[i + w] = 1
            stack.append(i + w)
    out.sort()
    return out


# ---------------------------------------------------------------------------
# a stroke, and the session that holds them


@dataclass
class Stroke:
    """One tool, one press, one entry on the undo stack.

    ``px`` is the whole of what undo needs: for each layer, a flat
    ``[x, y, before, x, y, before, …]`` of the pixels this stroke changed, in
    that layer's own native coordinates. The colour written is uniform per
    layer, so the forward direction needs no list at all - that is the model,
    and it is why the stack can be unlimited.

    ``tiles`` and ``was`` are the same thing said in tile space, which is what
    the browser draws and what its own copy of the layer is indexed by.
    """

    label: str = ""
    tool: str = ""
    #: code -> packed RGB written
    rgb: Dict[str, int] = field(default_factory=dict)
    #: code -> array("i") of x, y, before-packed triples, native coordinates
    px: Dict[str, array] = field(default_factory=dict)
    #: code -> array("i") of x, y, before-packed triples, tile coordinates
    tiles: Dict[str, array] = field(default_factory=dict)
    #: 139: the colour each of those became, where one stroke writes several
    #: (:func:`patch`): one value per triple of ``px`` and of ``tiles``
    px_to: Dict[str, array] = field(default_factory=dict)
    tiles_to: Dict[str, array] = field(default_factory=dict)
    protected: int = 0
    when: float = field(default_factory=time.time)

    @property
    def deltas(self) -> int:
        return sum(len(a) // 3 for a in self.px.values())

    @property
    def tile_count(self) -> int:
        return max((len(a) // 3 for a in self.tiles.values()), default=0)

def _xy(a: array) -> List[int]:
    """``[x, y, x, y, …]`` out of an ``[x, y, before, …]`` array."""
    out: List[int] = []
    for i in range(0, len(a), 3):
        out.append(a[i])
        out.append(a[i + 1])
    return out


def _painted(stroke: Stroke) -> dict:
    """The stroke as the browser applies it: one colour and a tile list, or
    for a :func:`patch` one list for each colour."""
    out: Dict[str, dict] = {}
    for c, a in stroke.tiles.items():
        if c not in stroke.tiles_to:
            out[c] = {"rgb": stroke.rgb[c], "xy": _xy(a)}
            continue
        by: Dict[int, List[int]] = {}
        for i, k in enumerate(stroke.tiles_to[c]):
            by.setdefault(k, []).extend((a[i * 3], a[i * 3 + 1]))
        out[c] = {"runs": [{"rgb": k, "xy": v} for k, v in by.items()]}
    return out


def _reverted(stroke: Stroke) -> dict:
    """And backwards: every tile with the colour it had, which may differ."""
    out: Dict[str, dict] = {}
    for c, a in stroke.tiles.items():
        by: Dict[int, List[int]] = {}
        for i in range(0, len(a), 3):
            by.setdefault(a[i + 2], []).extend((a[i], a[i + 1]))
        out[c] = {"runs": [{"rgb": k, "xy": v} for k, v in by.items()]}
    return out


class PaintSession:
    """Every unsaved stroke on one mod's map, and the pixels they made.

    The strokes are applied to the very layer images
    :class:`~unittransfer.server.Registry` hands every other route, so the
    probe, the legend and the layer PNGs all show the unsaved state. There is
    no second copy of the pixels, which is the only way the picture on screen
    and the file that would be written can be guaranteed to agree.

    The cost of that is stated rather than hidden: the session holds the
    :class:`~unittransfer.campmap.CampaignMap` it painted, and the registry
    drops that object whenever a file the map was read from changes on disk. So
    a layer edited in Photoshop under an unsaved session ends the session - the
    next request is told the map was re-read and the strokes are gone, which is
    a sentence somebody can act on, and better than writing a mixture of the two.

    89d: but a save elsewhere on the map screen - a settlement made its
    faction's capital, a character moved - invalidates the whole mod too, and
    that used to end the session the same way, with a province half painted.
    :meth:`rebase` carries the session onto the map read again whenever every
    layer it painted is still, on disk, the file it read.
    """

    def __init__(self, mod, cm: CampaignMap):
        self.mod = mod
        self.cm = cm
        self.undo: List[Stroke] = []
        self.redo: List[Stroke] = []
        self.dirty: Set[str] = set()
        self.dropped = 0
        #: the wizard's pending region, or None - see :func:`start_region`
        self.new_region: Optional[dict] = None
        #: 36. The province whose colour this session has repainted,
        #: and the colour it is now - the record half, saved with it.
        self.recolour: Optional[dict] = None
        #: :func:`region_vocab`, read when a wizard first asks for it
        self.vocab: Optional[dict] = None
        self._bufs: Dict[str, bytearray] = {}
        #: 89d: (size, mtime_ns) of each layer file when its buffer was taken
        self._disk: Dict[str, Tuple[int, int]] = {}

    # -- pixels --------------------------------------------------------------

    def buffer(self, code: str) -> Tuple[bytearray, int, int]:
        """``(bytes, stride, width)`` of one layer, held for the session.

        A ``bytearray`` rather than Pillow's pixel access: a bucket fill of an
        ocean is a million scattered writes, and ``PixelAccess.__setitem__``
        costs about a microsecond each. Pushed back into the image after every
        stroke by :meth:`flush`, so nothing else ever sees a half-written layer.
        """
        if code not in self._bufs:
            img = self.cm.layer(code)
            self._bufs[code] = bytearray(img.tobytes())
            self._disk[code] = _disk_sig(self.cm.path(code))
        img = self.cm.layer(code)
        return self._bufs[code], len(img.mode), img.width

    def flush(self, codes: Iterable[str]) -> None:
        for code in codes:
            img = self.cm.layer(code)
            img.frombytes(bytes(self._bufs[code]))
            self.dirty.add(code)
        self.cm.repixel(*codes)

    def has_work(self) -> bool:
        """Is there anything here a reset would lose?"""
        return bool(self.undo or self.redo or self.dropped or self.new_region
                    or self.recolour)

    def rebase(self, mod, cm: CampaignMap) -> bool:
        """Move onto ``cm``, the same map read again, keeping every stroke (89d).

        Only when each layer this session holds pixels for is, on disk, the
        file it read, and the same size in ``cm``: then ``cm``'s copy is the
        read this session started from, and writing the session's pixels over
        it is exactly the picture before the re-read. A layer changed on disk
        (a Photoshop save) is refused, and the caller resets as before.
        Everything else the session holds is pixels and records not yet on
        disk, so none of it depends on the object it came from.
        """
        if cm is self.cm:
            return True
        try:
            for code in self._bufs:
                if _disk_sig(cm.path(code)) != self._disk.get(code):
                    return False
                old, new = self.cm.layer(code), cm.layer(code)
                if old.size != new.size or old.mode != new.mode:
                    return False
        except (MapError, OSError):
            return False
        for code, buf in self._bufs.items():
            cm.layer(code).frombytes(bytes(buf))
        if self._bufs:
            cm.repixel(*self._bufs)
        self.mod, self.cm, self.vocab = mod, cm, None
        return True

    # -- the stack -----------------------------------------------------------

    def push(self, stroke: Stroke) -> None:
        self.undo.append(stroke)
        self.redo.clear()
        held = sum(s.deltas for s in self.undo)
        while len(self.undo) > 1 and held > UNDO_BUDGET:
            held -= self.undo.pop(0).deltas
            self.dropped += 1

    def apply_px(self, stroke: Stroke, forward: bool) -> None:
        """Write one stroke's pixels, or put back what they covered.

        Backwards is not "paint the old colour over it": the pixels a stroke
        covered were not all one colour, so the old value is stored per pixel
        and put back per pixel. That is what makes an undo byte-exact rather
        than merely plausible.
        """
        for code, a in stroke.px.items():
            buf, stride, width = self.buffer(code)
            if forward and code in stroke.px_to:
                for i, rgb in enumerate(stroke.px_to[code]):
                    p = (a[i * 3 + 1] * width + a[i * 3]) * stride
                    buf[p] = (rgb >> 16) & 255
                    buf[p + 1] = (rgb >> 8) & 255
                    buf[p + 2] = rgb & 255
            elif forward:
                rgb = stroke.rgb[code]
                r, g, b = (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255
                for i in range(0, len(a), 3):
                    p = (a[i + 1] * width + a[i]) * stride
                    buf[p] = r
                    buf[p + 1] = g
                    buf[p + 2] = b
            else:
                for i in range(0, len(a), 3):
                    was = a[i + 2]
                    p = (a[i + 1] * width + a[i]) * stride
                    buf[p] = (was >> 16) & 255
                    buf[p + 1] = (was >> 8) & 255
                    buf[p + 2] = was & 255
        self.flush(stroke.px)

    @property
    def unsaved(self) -> List[str]:
        """The layers that differ from disk, said without re-encoding them.

        ``dirty`` is every layer a stroke has ever touched, and after enough
        Undos that is a list of layers which are now byte for byte what was
        read. An empty undo stack means every stroke has been reversed, so
        nothing differs - unless the budget let an old one go, and then the
        stack being empty proves nothing and the honest answer is the long one.
        """
        return sorted(self.dirty) if (self.undo or self.dropped) else []

    def state(self) -> dict:
        return {
            "dirty": self.unsaved,
            "files": [LAYER_BY_CODE[c]["file"] for c in self.unsaved],
            "undo": len(self.undo), "redo": len(self.redo),
            "dropped": self.dropped,
            "deltas": sum(s.deltas for s in self.undo),
            "last": self.undo[-1].label if self.undo else "",
            "next": self.redo[-1].label if self.redo else "",
            "new_region": dict(self.new_region) if self.new_region else None,
            "recolour": dict(self.recolour) if self.recolour else None,
        }


#: One session per mod, held until it is saved, discarded, or the map under it
#: is re-read. Module level for the same reason the icon cache is: the server
#: builds a new handler per request and a session that lived on one would last
#: exactly one stroke.
_SESSIONS: Dict[str, PaintSession] = {}


def _disk_sig(path: Path) -> Tuple[int, int]:
    st = path.stat()
    return st.st_size, st.st_mtime_ns


def session(name: str, mod, cm: CampaignMap) -> Tuple[PaintSession, bool]:
    """``(session, was_reset)`` for one mod, made if there is not one.

    ``was_reset`` is true when a session holding work was thrown away because a
    layer it painted had changed on disk underneath it. The caller says so out
    loud; silently starting a fresh one would lose work without a word. A map
    re-read for any other reason keeps the session (:meth:`PaintSession.rebase`).
    """
    held = _SESSIONS.get(name)
    if held is not None and held.rebase(mod, cm):
        return held, False
    reset = held is not None and held.has_work()
    _SESSIONS[name] = PaintSession(mod, cm)
    return _SESSIONS[name], reset


def peek(name: str) -> Optional[PaintSession]:
    return _SESSIONS.get(name)


def drop(name: str) -> None:
    _SESSIONS.pop(name, None)


# ---------------------------------------------------------------------------
# one stroke


def _own_key(cm: CampaignMap, sess: PaintSession, name: str) -> int:
    """The canonical colour of the region a stroke belongs to. The snapping.

    Out of ``descr_regions.txt``, or out of the wizard's pending record when the
    region does not exist yet - never out of a pixel somebody clicked. That is
    the whole of the rule, and it is one function so there is one place it can
    be got wrong.
    """
    if not name:
        raise MapError(_i18n.msg("eng.campaint.pick_the_region_to_paint_first", "pick the region to paint first - the brush writes its colour out of descr_regions.txt, never one read off the screen"))
    pending = sess.new_region
    if pending and pending["name"].lower() == name.lower():
        return key(tuple(pending["rgb"]))
    rec = cm.regions.by_name(name)
    if rec is None:
        raise MapError(_i18n.msg("eng.campaint.no_region_called_in_descr_regions", "no region called {name} in descr_regions.txt", name=repr(name)))
    if rec.rgb_key in PROTECTED:
        raise MapError(_i18n.msg("eng.campaint.is_declared_as_which_is_a", "{name} is declared as {rgb} {rgb2} {rgb3}, which is a marker colour, not a province colour", name=rec.name, rgb=rec.rgb[0], rgb2=rec.rgb[1], rgb3=rec.rgb[2]))
    return rec.rgb_key


def _resolve(cm: CampaignMap, sess: PaintSession, body: dict) -> Dict[str, int]:
    """``{layer code: packed RGB}`` this stroke will write. The snapping rule.

    Three ways a colour is decided, and none of them is "the number the browser
    sent for the region layer":

      * ``regions``  by region NAME, out of ``descr_regions.txt``, or the sea
        colour measured off the map, or the wizard's pending region. A marker
        colour is refused by name here rather than protected against later.
      * a closed layer  the colour must be in that layer's table.
      * an open layer  any triple, because the layer is a magnitude.
    """
    tool = body.get("tool")
    if tool == "water":
        w = water_palette(cm)
        if not w["ok"]:
            raise MapError(_i18n.msg("eng.campaint.sea_colours_cannot_be_measured",
                                     "this map's sea colours cannot be measured - {why}",
                                     why=w.get("problem") or _i18n.msg("eng.campaint.no_tile_reads_as_sea",
                                                                       "no tile on it reads as sea")))
        return {c: w["layers"][c]["key"] for c in WATER_LAYERS}

    code = body.get("target") or ""
    if code not in PAINTABLE:
        raise MapError(_i18n.msg("eng.campaint.is_not_a_layer_this_tool", "{code} is not a layer this tool paints - it is one of {PAINTABLE}", code=repr(code), PAINTABLE=', '.join(PAINTABLE)))
    cm.require_grid(code)

    if code == "regions":
        if body.get("sea"):
            w = water_palette(cm)
            if "regions" not in w["layers"]:
                raise MapError(_i18n.msg("eng.campaint.no_tile_of_this_map_reads", "no tile of this map reads as sea, so there is no sea colour to snap to"))
            return {code: w["layers"]["regions"]["key"]}
        marker = str(body.get("marker") or "")
        if marker:
            if marker not in ("settlement", "port"):
                raise MapError(_i18n.msg("eng.campaint.is_not_a_marker_map_regions", "{marker} is not a marker - map_regions.tga has two, the settlement and the port", marker=repr(marker)))
            return {code: key(SETTLEMENT_RGB if marker == "settlement"
                              else PORT_RGB)}
        return {code: _own_key(cm, sess, str(body.get("region") or "").strip())}

    rgb = body.get("rgb")
    try:
        k = key((int(rgb[0]), int(rgb[1]), int(rgb[2])))
    except (TypeError, ValueError, IndexError, KeyError):
        raise MapError(_i18n.msg("eng.campaint.a_colour_is_three_numbers_0", "a colour is three numbers 0-255")) from None
    pal = palette(cm, code)
    if pal["closed"] and k not in {c["key"] for c in pal["colours"]}:
        r, g, b = unkey(k)
        raise MapError(_i18n.msg("eng.campaint.is_not_a_colour_has_a", "{r} {g} {b} is not a colour {file} has a meaning for. Painting it would put a pixel on the map that no table names - which is the fault 16f exists to report, so it is refused here instead", r=r, g=g, b=b, file=pal['file']))
    return {code: k}


def _check_marker(cm: CampaignMap, sess: PaintSession, body: dict,
                  tiles: Sequence[Tuple[int, int]]) -> None:
    """A settlement or port pixel is one tile, and it has rules of its own.

    The one that matters most is not a game rule, it is an arithmetic one: the
    tile has to already be painted the region's own colour. That single check
    does the work of three - a marker cannot land in the sea outside the
    province, it cannot land in the province next door, and it cannot overwrite
    another region's marker, because none of those tiles is this colour.

    The rest are the crash the TWCenter index describes: a marker on impassable
    or sea ground, or on a river, ford, source or volcano. Refused here rather
    than reported at the save, because the pixel is placed by clicking a tile
    and the click is where the answer belongs.
    """
    kind = str(body.get("marker"))
    if len(tiles) != 1:
        raise MapError(_i18n.msg("eng.campaint.a_pixel_is_one_tile_place", "a {kind} pixel is one tile - place it with the pencil", kind=kind))
    home = _own_key(cm, sess, str(body.get("region") or "").strip())
    tx, ty = tiles[0]
    data = cm.tiles("regions").tobytes()
    p = (ty * cm.terrain.width + tx) * 3
    now = (data[p] << 16) | (data[p + 1] << 8) | data[p + 2]
    if now != home:
        r, g, b = unkey(home)
        raise MapError(_i18n.msg("eng.campaint.is_not_painted_so_it_is", "{tx},{ty} is not painted {r} {g} {b}, so it is not inside this region. A {kind} marker stands on one of its own region's tiles - paint the tile first.", tx=tx, ty=ty, r=r, g=g, b=b, kind=kind))
    for fatal, message in _marker_problems(cm, (tx, ty), kind):
        if fatal:
            raise MapError(message + _marker_near(cm, data, home, (tx, ty), kind))


def _marker_near(cm: CampaignMap, data: bytes, home: int,
                 at: Tuple[int, int], kind: str) -> str:
    """D10 (22b): "no, but here" - the nearest tile of this region's own colour
    the same four rules would take a marker on.

    :func:`mapcheck.marker_faults` is the predicate, unchanged, and
    :func:`mapsnap.nearest` the search; image coordinates, as the rest of the
    paint tool's sentences are.
    """
    from . import mapcheck, mapsnap
    w, h = cm.terrain.width, cm.terrain.height
    try:
        ground = mapcheck._triples(cm.tiles("ground_types"))
        feats = mapcheck._triples(cm.tiles("features"))
        sea = cm.sea
    except MapError:
        return ""

    def ok(x: int, y: int) -> bool:
        p = (y * w + x) * 3
        if (data[p] << 16) | (data[p + 1] << 8) | data[p + 2] != home:
            return False
        return not any(f["fatal"] for f in mapcheck.marker_faults(
            cm, (x, y), kind, ground, feats, sea))

    got = mapsnap.nearest(w, h, at[0], at[1], ok)
    return mapsnap.sentence(got, at, noun=f"tile in this region that takes "
                                         f"a {kind}")


def _label(tool: str, codes: Iterable[str], tiles: int, body: dict) -> str:
    marker = str(body.get("marker") or "")
    if marker:
        return f"place the {marker} pixel"
    what = ", ".join(LAYER_BY_CODE[c]["label"].lower() for c in codes)
    return _i18n.msgN("eng.campaint.on_tiles", tiles, "{tool} on {what}, {count} tile",
                      "{tool} on {what}, {count} tiles", tool=tool, what=what)


def paint(sess: PaintSession, body: dict) -> dict:
    """One press of one tool. The whole of what a stroke is.

    Answers with the tiles that changed and the colour they changed to, which
    is what the browser writes into its own copy. Tiles that were already the
    colour being painted are not in it - a stroke over ground that is already
    right is not a change, and undoing it should not repaint anything.
    """
    cm = sess.cm
    w, h = cm.terrain.width, cm.terrain.height
    tool = str(body.get("tool") or "")
    if tool not in TOOLS:
        raise MapError(_i18n.msg("eng.campaint.is_not_a_tool_it_is", "{tool} is not a tool - it is one of {TOOLS} (the pipette reads, it never writes)", tool=repr(tool), TOOLS=', '.join(TOOLS)))
    erase = str(body.get("erase_marker") or "")
    if erase:
        return _erase_marker(sess, body, erase)
    colours = _resolve(cm, sess, body)

    if tool == "bucket":
        pt = body.get("points") or []
        if not pt:
            raise MapError(_i18n.msg("eng.campaint.a_bucket_needs_the_tile_it", "a bucket needs the tile it was clicked on"))
        seed = (int(pt[-1][0]), int(pt[-1][1]))
        tiles = flood(cm, body.get("target") or "regions", seed[0], seed[1])
    elif tool == "pencil":
        tiles = expand(body.get("points") or [], 1, "square", w, h)
    else:
        tiles = expand(body.get("points") or [], body.get("size") or 1,
                       str(body.get("shape") or "round"), w, h)
    if not tiles:
        raise MapError(_i18n.msg("eng.campaint.that_stroke_covered_no_tile_of", "that stroke covered no tile of the map"))

    marker = str(body.get("marker") or "")
    if marker:
        _check_marker(cm, sess, body, tiles)

    return _stroke_over(sess, tiles, colours, tool, body)


def _erase_marker(sess: PaintSession, body: dict, kind: str) -> dict:
    """96c: one settlement or port pixel given back to its own region's colour.

    Until this, nothing took a marker off the map: every stroke protects them
    (:func:`_stroke_over`'s guard) and "move" in the toolbar placed a second
    one beside the first. This is the one writer that removes, and it is the
    same undoable stroke the brush makes, with the guard lifted for this one
    tile only because the tile is the thing being changed.

    Refused unless the tile really is that marker and sits against the region
    it is said to belong to: a marker is placed on one of its region's own
    tiles (:func:`_check_marker`), so at least one of its four neighbours is
    that colour, and a click that would hand another region's marker to this
    one is the mistake this exists to stop. The region gets its colour back
    rather than a guess at what was under the marker - that is what was under
    it, since a marker can only be placed on its own region.
    """
    cm = sess.cm
    w, h = cm.terrain.width, cm.terrain.height
    if kind not in ("settlement", "port"):
        raise MapError(_i18n.msg("eng.campaint.is_not_a_marker_map_regions", "{marker} is not a marker - map_regions.tga has two, the settlement and the port", marker=repr(kind)))
    pts = body.get("points") or []
    if len(pts) != 1:
        raise MapError(_i18n.msg("eng.campaint.a_pixel_is_one_tile_place", "a {kind} pixel is one tile - place it with the pencil", kind=kind))
    tx, ty = int(pts[0][0]), int(pts[0][1])
    if not (0 <= tx < w and 0 <= ty < h):
        raise MapError(_i18n.msg("eng.campaint.that_stroke_covered_no_tile_of", "that stroke covered no tile of the map"))
    region = str(body.get("region") or "").strip()
    home = _own_key(cm, sess, region)
    data = cm.tiles("regions").tobytes()

    def at(x: int, y: int) -> int:
        p = (y * w + x) * 3
        return (data[p] << 16) | (data[p + 1] << 8) | data[p + 2]

    want = key(SETTLEMENT_RGB if kind == "settlement" else PORT_RGB)
    if at(tx, ty) != want:
        raise MapError(_i18n.msg("eng.campaint.is_not_a_pixel_so_there", "{tx},{ty} is not a {kind} pixel, so there is no {kind} there to take off", tx=tx, ty=ty, kind=kind))
    if not any(0 <= x < w and 0 <= y < h and at(x, y) == home
               for x, y in ((tx - 1, ty), (tx + 1, ty), (tx, ty - 1), (tx, ty + 1))):
        raise MapError(_i18n.msg("eng.campaint.the_pixel_at_does_not_stand", "the {kind} pixel at {tx},{ty} does not stand against {region}, so it is not that region's to take off", kind=kind, tx=tx, ty=ty, region=region))
    return _stroke_over(sess, [(tx, ty)], {"regions": home}, "pencil",
                        {"marker": kind},
                        label=_i18n.msg("eng.campaint.take_off_the_pixel", "take off the {kind} pixel", kind=kind))


def _stroke_over(sess: PaintSession, tiles, colours: Dict[str, int],
                 tool: str, body: dict, label: str = "") -> dict:
    """Write one uniform colour over ``tiles`` as a single undoable stroke.

    Lifted out of :func:`paint` whole in 36, with no change to what it does, so
    that the recolour is the same stroke the brush makes rather than a second
    writer with its own opinion about markers and its own undo. What a tool
    decides is WHICH tiles; everything after that is this.
    """
    cm = sess.cm
    w = cm.terrain.width
    # Markers are protected on every stroke that is not itself placing one: a
    # brush that ran over a settlement pixel would delete a city, and a bucket
    # that flooded a sea would delete every port on its coast.
    guard = not body.get("marker") and not body.get("overwrite_markers")
    reg = cm.tiles("regions").tobytes() if guard else b""
    protected = 0

    stroke = Stroke(tool=tool, rgb=dict(colours))
    for code, k in colours.items():
        stroke.px[code] = array("i")
        stroke.tiles[code] = array("i")
    rule = {c: LAYER_BY_CODE[c]["size"] for c in colours}
    views = {c: cm.tiles(c).tobytes() for c in colours}

    for (tx, ty) in tiles:
        i = ty * w + tx
        if guard:
            p = i * 3
            if ((reg[p] << 16) | (reg[p + 1] << 8) | reg[p + 2]) in PROTECTED:
                protected += 1
                continue
        for code, k in colours.items():
            data = views[code]
            p = i * 3
            was = (data[p] << 16) | (data[p + 1] << 8) | data[p + 2]
            if was == k:
                continue                   # already right: not a change
            stroke.tiles[code].extend((tx, ty, was))
            buf, stride, width = sess.buffer(code)
            x0, y0, x1, y1 = block(rule[code], tx, ty)
            for py in range(y0, y1 + 1):
                base = py * width
                for px in range(x0, x1 + 1):
                    q = (base + px) * stride
                    stroke.px[code].extend(
                        (px, py, (buf[q] << 16) | (buf[q + 1] << 8) | buf[q + 2]))

    stroke.protected = protected
    stroke.px = {c: a for c, a in stroke.px.items() if a}
    stroke.tiles = {c: a for c, a in stroke.tiles.items() if a}
    if not stroke.px:
        return {"ok": True, "changed": {}, "tiles": 0, "protected": protected,
                "note": (_i18n.msg("eng.campaint.every_tile_in_that_stroke_was_already_this",
                                   "every tile in that stroke was already this colour")
                         if not protected else
                         _i18n.msgN("eng.campaint.marker_pixels_protected_and_every_other_tile",
                                    protected,
                                    "{count} marker pixel protected, and every other tile was already this colour",
                                    "{count} marker pixels protected, and every other tile was already this colour")),
                "state": sess.state()}
    stroke.rgb = {c: colours[c] for c in stroke.px}
    stroke.label = label or _label(tool, stroke.px, stroke.tile_count, body)
    sess.apply_px(stroke, True)
    sess.push(stroke)
    return {"ok": True, "changed": _painted(stroke), "tiles": stroke.tile_count,
            "protected": protected, "label": stroke.label,
            "note": (_i18n.msgN("eng.campaint.settlement_or_port_pixels_left_alone", protected,
                                "{count} settlement or port pixel left alone",
                                "{count} settlement or port pixels left alone")
                     if protected else ""),
            "state": sess.state()}


def patch(sess: PaintSession, layers: Dict[str, "object"], label: str, note: str = "") -> dict:
    """139: whole layers as somebody worked them out, as one undoable stroke.

    ``layers`` is ``{code: packed colours}``, a numpy array of the layer's own
    size; only the pixels that differ go into the stroke. What a map helper
    (:mod:`maphelpers`) decides is what the pixels become; the undo, the save
    and what the page is told are the brush's own.
    """
    import numpy as np
    stroke = Stroke(tool="patch", label=label)
    for code, new in layers.items():
        buf, stride, width = sess.buffer(code)
        old = np.frombuffer(bytes(buf), "u1").reshape(-1, width, stride)[..., :3].astype("i4")
        old = old[..., 0] << 16 | old[..., 1] << 8 | old[..., 2]
        ys, xs = np.nonzero(old != new)
        if not len(ys):
            continue
        # a centre layer's tile is what the engine samples: the odd, odd pixel
        step = 2 if LAYER_BY_CODE[code]["size"] == "centre" else 1
        on = (ys % 2 == 1) & (xs % 2 == 1) if step == 2 else np.ones(len(ys), bool)
        for x, y, was, to, a, b in ((xs, ys, old[ys, xs], new[ys, xs], stroke.px, stroke.px_to),
                                    (xs[on] // step, ys[on] // step, old[ys[on], xs[on]], new[ys[on], xs[on]],
                                     stroke.tiles, stroke.tiles_to)):
            a[code] = array("i", np.stack([x, y, was], 1).astype("i4").tobytes())
            b[code] = array("i", np.asarray(to).astype("i4").tobytes())
    if not stroke.px:
        return {"ok": True, "changed": {}, "tiles": 0, "note": note, "state": sess.state()}
    sess.apply_px(stroke, True)
    sess.push(stroke)
    return {"ok": True, "changed": _painted(stroke), "tiles": stroke.tile_count,
            "label": label, "note": note, "state": sess.state()}


def undo_stroke(sess: PaintSession) -> dict:
    if not sess.undo:
        raise MapError(_i18n.msg("eng.campaint.there_is_nothing_to_undo", "there is nothing to undo"))
    s = sess.undo.pop()
    sess.apply_px(s, False)
    sess.redo.append(s)
    return {"ok": True, "restored": _reverted(s), "label": s.label,
            "state": sess.state()}


def redo_stroke(sess: PaintSession) -> dict:
    if not sess.redo:
        raise MapError(_i18n.msg("eng.campaint.there_is_nothing_to_redo", "there is nothing to redo"))
    s = sess.redo.pop()
    sess.apply_px(s, True)
    sess.undo.append(s)
    return {"ok": True, "changed": _painted(s), "label": s.label,
            "state": sess.state()}


# ---------------------------------------------------------------------------
# the new-region wizard
#
# Mylae's three steps - paint the province, place its settlement, place its port
# or skip - with the rule Mylae states and the four the two file formats state.
# It is a wizard rather than a form because the order matters: a settlement
# cannot be checked against a province that has no pixels yet.

#: A new record is written in the shape the rest of the file is in, and these
#: are the defaults, each with the source that fixes it.
NEW_REGION_DEFAULTS = {
    "triumph": campmap.TRIUMPH_USUAL,     # Geomod: "leave it at 5"
    "farming": 4,                         # Geomod: "4 is approximately average"
}

#: Who starts holding a new province when nobody is picked. The rebels, because
#: every campaign on this machine has a ``slave`` block - 59 of vanilla's 111
#: settlements are in it - and a province that opens under the rebels changes
#: nobody's capital and nobody's balance.
OWNER_DEFAULT = "slave"

#: The campaign-folder files B1 has to reach, each one read by the engine from
#: the campaign's own folder when it is there and from ``world/maps/base`` when
#: it is not. Measured rather than assumed: vanilla's ``norman_prologue`` ships
#: its own ``map_regions.tga`` and reads the base ``descr_regions.txt``.
REGIONS_NAME = REGIONS_REL.rsplit("/", 1)[-1]
REGIONS_TGA = LAYER_BY_CODE["regions"]["file"]
MUSIC_NAME = "descr_sounds_music_types.txt"
LOOKUP_NAME = "descr_regions_and_settlement_name_lookup.txt"
RWM_NAME = RWM_REL.rsplit("/", 1)[-1]


def map_campaigns(mod) -> List[dict]:
    """Every campaign in the mod, and which of the base map's files it reads.

    **This is the list a new province has to reach, and before B1 it was one
    entry long.** The paint tool paints ``world/maps/base``; a campaign that
    ships its own ``map_regions.tga`` never sees those pixels and is left alone.
    Every other campaign does see them, and each one needs the record in
    whichever ``descr_regions.txt`` IT reads, a settlement in its own
    ``descr_strat.txt``, the province in its music types and in its name lookup
    when it ships one, and its own compiled ``map.rwm`` gone. A beta user's log
    is what that looks like when only the base copies are written: the game
    found the new pixel colour and ``cannot find this pixel colour(8,8,8) in the
    region_db``, and 8 8 8 is the first colour the wizard suggests.
    """
    from . import campstrat, mapquery
    data = Path(mod.data)
    out: List[dict] = []
    for rel in campstrat.campaign_paths(mod):
        home = f"{campstrat.CAMPAIGN_DIR_REL}/{rel}"
        own = lambda name: (data / home / name).is_file()   # noqa: E731
        out.append({
            "campaign": rel,
            "reads_base": not own(REGIONS_TGA),
            "regions": f"{home}/{REGIONS_NAME}" if own(REGIONS_NAME) else REGIONS_REL,
            "music": f"{home}/{MUSIC_NAME}" if own(MUSIC_NAME) else mapquery.MUSIC_REL,
            "lookup": f"{home}/{LOOKUP_NAME}" if own(LOOKUP_NAME) else "",
            "rwm": f"{home}/{RWM_NAME}" if own(RWM_NAME) else "",
            "strat": f"{home}/{campstrat.STRAT_NAME}",
        })
    return out


#: what puts pixels on the map on the screen. A session holding strokes on one
#: campaign's map refuses these from a campaign showing another map (server
#: ``_paint``); undo, redo, save and discard act on the map that was painted.
PAINTS = ("paint", "region_start", "paint_give", "paint_carve", "paint_coast")


def paints_for(mod, campaign: str, action: str = "paint") -> str:
    """Why the brush may not paint while ``campaign`` is on the screen, or "".

    Since R-20261205-7BF35F the brush paints the map on the screen: a campaign
    that ships its own copy of a layer has that copy painted and saved
    (:func:`apply_paint` writes :func:`campmap.rel_of`), so a stroke is
    refused nowhere. A mod whose only campaign ships its own map could not be
    painted at all before. What stays refused is starting a new province
    there: :func:`map_campaigns` and the wizard write the record into the
    campaigns that read ``world/maps/base``, not into one with its own
    ``map_regions.tga``. Refused with the files, and with the campaigns that
    do read the base, so the sentence says where to go instead.
    """
    from .campmap import MAP_FILES, base_readers, shipped
    from .campstrat import DEFAULT_CAMPAIGN
    if action != "region_start":
        return ""
    campaign = campaign or DEFAULT_CAMPAIGN
    own = [n for n in shipped(mod, campaign) if n in MAP_FILES]
    if not own:
        return ""
    readers = base_readers(mod)
    return (f"{campaign} reads its own " + ", ".join(own) + " from its campaign "
            f"folder. The brush paints that copy, but a new province is made "
            f"on world/maps/base only, which {campaign} does not show and "
            + (", ".join(readers) if readers else "no campaign") + " does. "
            + ("Pick " + ("that campaign" if len(readers) == 1 else
                          "one of those campaigns") + " to add a province."
               if readers else "Nothing in this mod reads the base map."))


def region_vocab(mod) -> dict:
    """What the wizard's three pickers offer, and where each list came from. B1.

    ``creators``  every faction slot ``descr_sm_factions.txt`` defines, or - on
                  a mod that keeps that file packed, which is what B4 is about -
                  every faction block the campaigns declare. Either is a list of
                  factions the engine loads, so either is evidence.
    ``owners``    the faction blocks of the campaigns that read this map, since
                  a settlement can only start inside a block that is there.
    ``music``     the music types in ``descr_sounds_music_types.txt``.
    """
    from . import campstrat, factions, mapquery
    from .keyblock import read_text

    camps = map_campaigns(mod)
    problems: List[str] = []
    owners: Dict[str, List[str]] = {}
    for c in camps:
        if not c["reads_base"]:
            continue
        try:
            sf = campstrat.read_strat(mod, c["campaign"])
        except (OSError, ValueError) as exc:
            problems.append(_i18n.msg("eng.campaint.could_not_be_read", "{strat} could not be read ({exc})", strat=c['strat'], exc=exc))
            continue
        for n in sf.of_kind("faction"):
            owners.setdefault(str(n.get("name") or n.name), []).append(c["campaign"])
    try:
        slots = factions.faction_slots(mod)
    except (OSError, ValueError):
        slots = []
    creators = slots or list(owners)
    music: Dict[str, int] = {}
    path = Path(mod.data) / mapquery.MUSIC_REL
    if path.is_file():
        for name, regions in mapquery.parse_music_types(
                read_text(path, ENCODING)).items():
            music[name] = len(regions)
    # "Gondor (sicily)", the localised-names-first rule; a name that will not
    # read is not worth losing the wizard over, so it falls back to the slot
    labels: Dict[str, str] = {}
    for f in list(creators) + list(owners):
        try:
            labels[f] = mod.faction_label(f)
        except Exception:                                  # noqa: BLE001
            labels[f] = f
    return {
        "creators": creators,
        "labels": labels,
        "creators_from": (factions.REL if slots else
                          "the faction blocks in descr_strat.txt, because "
                          f"{factions.REL} is not on disk"),
        "owners": [{"name": k, "campaigns": v} for k, v in owners.items()],
        "owner_default": OWNER_DEFAULT if OWNER_DEFAULT in owners else
                         (next(iter(owners), "")),
        "music": [{"name": k, "regions": v} for k, v in music.items()],
        "music_file": mapquery.MUSIC_REL if path.is_file() else "",
        "campaigns": camps,
        "problems": problems,
    }


def _vocab(sess: "PaintSession") -> dict:
    """The session's copy of :func:`region_vocab`, read once per wizard."""
    if sess.vocab is None:
        sess.vocab = region_vocab(sess.mod)
    return sess.vocab


def _whole(body: dict, slot: str) -> int:
    """96e4: one of the record's two numbers, from the wizard's form.

    Its usual value when the box is left empty, and a sentence naming the box
    rather than a ``ValueError`` when what is in it is not a whole number of
    nought or more - the record writes it bare, and the game reads it as one.
    """
    raw = body.get(slot)
    if raw is None or str(raw).strip() == "":
        return NEW_REGION_DEFAULTS[slot]
    try:
        n = int(str(raw).strip())
    except ValueError:
        n = -1
    if n < 0:
        raise MapError(_i18n.msg("eng.campaint.the_is_a_whole_number_of", "the {slot} value is a whole number of 0 or more, not {raw}", slot=slot, raw=repr(raw)))
    return n


def start_region(sess: PaintSession, body: dict) -> dict:
    """Open the wizard: the record the painting is going to be for.

    Everything about the record is decided before a pixel is painted, and that
    is the point of doing it first: the colour has to exist before the brush can
    snap to it, and it has to be checked for being free before anyone spends ten
    minutes painting with it.
    """
    cm = sess.cm
    name = str(body.get("name") or "").strip()
    settlement = str(body.get("settlement") or "").strip()
    if not name or " " in name:
        raise MapError(_i18n.msg("eng.campaint.a_region_needs_a_name_with", "a region needs a name with no spaces in it - it is a key descr_strat.txt and the campaign script point at"))
    if not settlement or " " in settlement:
        raise MapError(_i18n.msg("eng.campaint.a_settlement_needs_a_name_with", "a settlement needs a name with no spaces in it, for the same reason the region does"))
    if cm.regions.by_name(name):
        raise MapError(_i18n.msg("eng.campaint.descr_regions_txt_already_has_a", "descr_regions.txt already has a region called {name}", name=name))
    if any(r.settlement.lower() == settlement.lower() for r in cm.regions.records):
        raise MapError(_i18n.msg("eng.campaint.descr_regions_txt_already_has_a_2", "descr_regions.txt already has a settlement called {settlement}", settlement=settlement))
    try:
        rgb = (int(body["rgb"][0]), int(body["rgb"][1]), int(body["rgb"][2]))
    except (TypeError, ValueError, IndexError, KeyError):
        raise MapError(_i18n.msg("eng.campaint.a_region_colour_is_three_numbers", "a region colour is three numbers 0-255")) from None
    k = key(rgb)
    if k in PROTECTED:
        raise MapError(_i18n.msg("eng.campaint.is_a_marker_colour_black_is", "{rgb} {rgb2} {rgb3} is a marker colour - black is where a settlement stands and white is where a port does, so neither can be a province", rgb=rgb[0], rgb2=rgb[1], rgb3=rgb[2]))
    taken = cm.regions.by_rgb(rgb)
    if taken is not None:
        raise MapError(_i18n.msg("eng.campaint.is_already_s_colour", "{rgb} {rgb2} {rgb3} is already {name}'s colour", rgb=rgb[0], rgb2=rgb[1], rgb3=rgb[2], name=taken.name))
    if k in cm.index.by_key:
        raise MapError(_i18n.msg("eng.campaint.is_already_painted_on_map_regions", "{rgb} {rgb2} {rgb3} is already painted on map_regions.tga, on {pixels} tile(s), and no record declares it - fix that hole before adding to it", rgb=rgb[0], rgb2=rgb[1], rgb3=rgb[2], pixels=cm.index.by_key[k].pixels))
    sess.new_region = {
        "name": name, "settlement": settlement, "rgb": list(rgb), "key": k,
        # 19a, D4. The two words the player reads, decided here with everything
        # else about the record: a province created without them shows its code
        # name on the campaign map, which is the finding 16f already reports
        # against this wizard's own output.
        "shown": str(body.get("shown") or "").strip(),
        "settlement_shown": str(body.get("settlement_shown") or "").strip(),
        "legion": str(body.get("legion") or ""),
        "faction": str(body.get("faction") or "").strip(),
        "rebels": str(body.get("rebels") or "").strip(),
        "resources": [r.strip() for r in (body.get("resources") or []) if str(r).strip()],
        "triumph": _whole(body, "triumph"),
        "farming": _whole(body, "farming"),
        "religions": {str(a): int(b) for a, b in (body.get("religions") or {}).items()},
        "port": bool(body.get("port")),
        # B1. Who starts holding it, and what plays over it. Both are decided
        # here with everything else, and both are checked here, because the
        # alternative is ten minutes of painting and then a refusal.
        "owner": str(body.get("owner") or "").strip(),
        "music": str(body.get("music") or "").strip(),
    }
    spec = sess.new_region
    voc = _vocab(sess)
    refused = ([m for fatal, m in creator_problems(spec["faction"], voc) if fatal]
               if spec["faction"] else
               ["pick the creator faction - it is the third line of the record, "
                "the faction whose architecture the settlement is built in"])
    owners = {o["name"].lower() for o in voc["owners"]}
    if not spec["owner"]:
        spec["owner"] = voc["owner_default"]
    elif owners and spec["owner"].lower() not in owners:
        refused.append(_i18n.msg("eng.campaint.has_no_faction_block_in_any", "{owner} has no faction block in any campaign that reads this map, so it cannot start holding a province", owner=spec['owner']))
    kinds = {m["name"] for m in voc["music"]}
    if spec["music"] and voc["music_file"] and spec["music"] not in kinds:
        refused.append(_i18n.msg("eng.campaint.there_is_no_music_type_in", "there is no music_type {music} in {music_file}", music=spec['music'], music_file=voc['music_file']))
    if refused:
        sess.new_region = None
        raise MapError("; ".join(refused))
    return {"ok": True, "state": sess.state()}


def wizard_vocab(sess: "PaintSession") -> dict:
    """The pickers, for the browser: :func:`region_vocab` minus the file list."""
    voc = _vocab(sess)
    return {"ok": True, "vocab": {k: v for k, v in voc.items()
                                  if k not in ("campaigns",)},
            "campaigns": [{"campaign": c["campaign"],
                           "reads_base": c["reads_base"]}
                          for c in voc["campaigns"]]}


def cancel_region(sess: PaintSession) -> dict:
    sess.new_region = None
    return {"ok": True, "state": sess.state()}


# ---------------------------------------------------------------------------
# 36, D1 - a province's colour, changed
#
# **A recolour does not renumber, and the write-up that scoped this said it
# would.** A region ID is the order a colour is FIRST MET in a row-major scan of
# map_regions.tga, so it is a fact about where a region's pixels are, not about
# what colour they carry. A recolour moves no pixel. Measured by renumbering
# both installed maps with one region recoloured, the first in the scan and one
# in the middle: **not one ID moved, on either mod, in either case.**
#
# The renumbering warning that 16e gives on a create and 24 gives on a delete is
# right for those two, because both of them do move pixels between colours. It
# does not apply here and the plan says so out loud, because "will this break my
# scripts" is the only question anybody asks before changing a colour.
#
# **The one case that does renumber is a collision**, and it renumbers because it
# is a merge: painting one province in another's colour destroys a province.
# Measured on DaC, that moves 51 IDs and takes Celebrant_Province off the map
# entirely. So a colour already in use is refused rather than warned about.
#
# **And it is every pixel of the colour, not a bucket fill.** 8 of DaC's 200
# regions and 10 of Reforged's 199 are not one connected blob: a bucket from
# Forodwaith's anchor reaches 27,083 of its 40,995 tiles and would leave 13,912
# behind in the old colour, which is then a colour no record declares - Phase
# 40's fault, manufactured on purpose.


def region_tiles(cm: CampaignMap, want: int) -> List[Tuple[int, int]]:
    """Every tile of the regions layer carrying the packed colour ``want``.

    The whole colour, wherever it is, which is what separates this from
    :func:`flood`: a province is not always one connected blob and recolouring
    only the piece under the pointer would leave the rest declared by nothing.
    """
    w, h = cm.terrain.width, cm.terrain.height
    data = cm.tiles("regions").tobytes()
    out: List[Tuple[int, int]] = []
    for i in range(w * h):
        p = i * 3
        if ((data[p] << 16) | (data[p + 1] << 8) | data[p + 2]) == want:
            out.append((i % w, i // w))
    return out


def recolour_faults(cm: CampaignMap, name: str, rgb: Tuple[int, int, int]
                    ) -> List[str]:
    """Why this province may not become this colour, or an empty list.

    Every one of them is a refusal rather than a warning, and each is the same
    check :func:`start_region` already makes for a new province - a colour is a
    key, and the ways a key can be wrong do not depend on whether the record
    holding it is new.
    """
    out: List[str] = []
    rec = cm.regions.by_name(name)
    if rec is None:
        return ["no region called " + repr(name) + " in descr_regions.txt"]
    if rec.rgb_line < 0:
        return [name + " has no colour line to change"]
    k = key(rgb)
    if k == rec.rgb_key:
        return [f"{name} is already {rgb[0]} {rgb[1]} {rgb[2]}"]
    if k in PROTECTED:
        out.append(f"{rgb[0]} {rgb[1]} {rgb[2]} is a marker colour - black is "
                   f"where a settlement stands and white is where a port does, "
                   f"so neither can be a province")
    taken = cm.regions.by_rgb(rgb)
    if taken is not None:
        out.append(f"{rgb[0]} {rgb[1]} {rgb[2]} is already {taken.name}'s "
                   f"colour. Painting this province in it would merge the two "
                   f"and take one off the map, which IS a renumber - measured "
                   f"on DaC, 51 region IDs move. Pick a colour nothing uses")
    elif k in cm.index.by_key:
        out.append(f"{rgb[0]} {rgb[1]} {rgb[2]} is already painted on "
                   f"map_regions.tga, on {cm.index.by_key[k].pixels} tile(s), "
                   f"and no record declares it - fix that hole before painting "
                   f"into it")
    return out


def recolour(sess: PaintSession, body: dict) -> dict:
    """Repaint every tile of one province in a new colour, as one stroke.

    The pixels go down here and the record's colour line is written by the save
    (:func:`plan_paint`), which is the same two-halves-one-save shape a new
    province has. They cannot be allowed to disagree: a record naming a colour
    nothing carries is a province with no tiles, which is legal to write and
    fatal to play.
    """
    cm = sess.cm
    name = str(body.get("region") or "").strip()
    try:
        rgb = (int(body["rgb"][0]), int(body["rgb"][1]), int(body["rgb"][2]))
    except (TypeError, ValueError, IndexError, KeyError):
        raise MapError(_i18n.msg("eng.campaint.a_region_colour_is_three_numbers", "a region colour is three numbers 0-255")) from None
    if any(v < 0 or v > 255 for v in rgb):
        raise MapError(_i18n.msg("eng.campaint.a_region_colour_is_three_numbers", "a region colour is three numbers 0-255"))
    faults = recolour_faults(cm, name, rgb)
    if faults:
        raise MapError("; ".join(faults))

    rec = cm.regions.by_name(name)
    tiles = region_tiles(cm, rec.rgb_key)
    if not tiles:
        raise MapError(
            _i18n.msg("eng.campaint.is_declared_and_not_one_tile", "{name} is declared {rgb} {rgb2} {rgb3} and not one tile of map_regions.tga carries that colour, so there is nothing to repaint. That is a province with no tiles and the Check panel already reports it", name=name, rgb=rec.rgb[0], rgb2=rec.rgb[1], rgb3=rec.rgb[2]))
    out = _stroke_over(
        sess, tiles, {"regions": key(rgb)}, "recolour", body,
        label=f"{name} recoloured to {rgb[0]} {rgb[1]} {rgb[2]}")
    sess.recolour = {"name": name, "rgb": list(rgb), "key": key(rgb),
                     "was": list(rec.rgb), "was_key": rec.rgb_key,
                     "tiles": len(tiles),
                     "protected": out.get("protected", 0)}
    out["state"] = sess.state()
    return out


def cancel_recolour(sess: PaintSession) -> dict:
    """Forget the pending recolour. The pixels are the undo stack's business.

    Deliberately not an undo: the stroke is on the stack like any other and the
    Undo button is what takes it back. Clearing the spec without touching the
    pixels is what lets somebody undo the stroke by hand and have the record
    left alone, which is the state a save must refuse rather than guess at.
    """
    sess.recolour = None
    return {"ok": True, "state": sess.state()}


def region_progress(cm: CampaignMap, spec: dict) -> dict:
    """Where the wizard has got to, measured off the painted pixels.

    Not remembered - counted. The wizard's three steps are three questions about
    the map as it stands, and a step counter that could disagree with the pixels
    is a step counter that will.
    """
    w, h = cm.terrain.width, cm.terrain.height
    data = cm.tiles("regions").tobytes()
    want = spec["key"]
    own = [i for i in range(w * h)
           if ((data[i * 3] << 16) | (data[i * 3 + 1] << 8) | data[i * 3 + 2]) == want]
    seat = _marker_in(cm, data, want, key(SETTLEMENT_RGB))
    port = _marker_in(cm, data, want, key(PORT_RGB))
    return {"tiles": len(own), "settlement": seat, "port": port,
            "step": 1 if not own else 2 if seat is None else 3}


def _marker_in(cm: CampaignMap, data: bytes, want: int, marker: int):
    """The marker pixel this region owns, by the engine's own rule, or None.

    **Gigantus's cardinal rule, not "a marker somewhere near my tiles".** The
    engine gives a settlement pixel to the first of N, W, E, S that is a region,
    which is what :func:`campmap._owner_of_marker` already implements for the
    index - and on a real map that distinction is the whole answer, because
    every province borders another and a marker one tile the wrong side of a
    border belongs to the neighbour. A wizard that counted proximity would
    cheerfully report the city next door as this region's.

    The pending region counts as a region here, which the index cannot do: the
    index only knows colours ``descr_regions.txt`` declares, and this one is not
    declared until the save. Everything else is the same rule, so what the panel
    says now is what the index will say once the record is written.
    """
    w, h = cm.terrain.width, cm.terrain.height
    known = {r.rgb_key for r in cm.regions.records if r.rgb_line >= 0}
    known.discard(key(SETTLEMENT_RGB))
    known.discard(key(PORT_RGB))
    known.add(want)

    def at(i):
        p = i * 3
        return (data[p] << 16) | (data[p + 1] << 8) | data[p + 2]

    for i in range(w * h):
        if at(i) != marker:
            continue
        x, y = i % w, i // w
        for dx, dy, _ in campmap._CARDINALS:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            k = at(ny * w + nx)
            if k not in known:
                continue
            if k == want:
                return [x, y]
            break                  # this one is the neighbour's; try the next
    return None


def check_new_region(cm: CampaignMap, spec: dict,
                     vocab: Optional[dict] = None) -> List[dict]:
    """Every rule a new province has to pass, with what said so.

    ``fatal`` refuses the save; the rest are warnings with their source, in the
    shape :func:`campmap.check_record` already uses. ``vocab`` is
    :func:`region_vocab`, and without it the creator faction is only checked
    for being there.
    """
    out: List[dict] = []

    def add(fatal: bool, message: str) -> None:
        out.append({"fatal": fatal, "field": "region", "message": message})

    w, h = cm.terrain.width, cm.terrain.height
    data = cm.tiles("regions").tobytes()
    want = spec["key"]
    own = [i for i in range(w * h)
           if ((data[i * 3] << 16) | (data[i * 3 + 1] << 8) | data[i * 3 + 2]) == want]
    if not own:
        add(True, f"not one tile of map_regions.tga is painted "
                  f"{spec['rgb'][0]} {spec['rgb'][1]} {spec['rgb'][2]}, so "
                  f"{spec['name']} would be a region with no land")
        return out

    # contiguous, four-connected. A province in two pieces is two provinces as
    # far as movement is concerned, and the engine numbers it as one.
    ours = set(own)
    stack = [own[0]]
    seen = {own[0]}
    while stack:
        i = stack.pop()
        x = i % w
        for j, ok in ((i - 1, x > 0), (i + 1, x < w - 1),
                      (i - w, i >= w), (i + w, i + w < w * h)):
            if ok and j in ours and j not in seen:
                seen.add(j)
                stack.append(j)
    if len(seen) != len(ours):
        add(False, f"{spec['name']} is painted in more than one piece "
                   f"({len(ours) - len(seen)} tile(s) are not joined to the "
                   f"rest). The engine will treat it as one region, and an army "
                   f"cannot walk between the pieces.")

    # Mylae's rule: a new region has to touch an existing one, or nothing can
    # ever reach it. Sea does not count - a province whose only neighbour is
    # the ocean needs a port, and the port is step three.
    if not neighbours(cm, want):
        add(True, f"{spec['name']} does not share an edge with any declared "
                  f"region. A province nothing borders is a province no army "
                  f"can walk into, and only a port would ever reach it.")

    seat = _marker_in(cm, data, want, key(SETTLEMENT_RGB))
    if seat is None:
        add(True, f"{spec['settlement']} has nowhere to stand - place the "
                  f"settlement pixel inside {spec['name']} before saving")
    else:
        for fatal, message in _marker_problems(cm, seat, "settlement"):
            add(fatal, message)
    port = _marker_in(cm, data, want, key(PORT_RGB))
    if spec.get("port") and port is None:
        add(False, "no port pixel was placed, so this province has no harbour. "
                   "That is legal; the wizard's third step is a skip.")
    if port is not None:
        for fatal, message in _marker_problems(cm, port, "port"):
            add(fatal, message)

    total = sum(spec.get("religions", {}).values())
    if spec.get("religions") and total != 100:
        add(True, f"the religion percentages total {total}, and the game "
                  f"crashes on load unless they total 100 ({total - 100:+d})")
    if not spec.get("faction"):
        add(True, "a region needs a creator faction - it is the third line of "
                  "the record and the engine reads it positionally")
    else:
        for fatal, message in creator_problems(spec["faction"], vocab):
            add(fatal, message)
    return out


def neighbours(cm: CampaignMap, want: int) -> Dict[str, int]:
    """``{region name: edges shared}`` for every declared region touching ``want``.

    Four-connected, markers and sea skipped, which is Mylae's touching rule
    counted rather than asked. The count is what B1 needs it for: a new
    province takes the music type of the neighbour it shares the most border
    with, which is the one it most looks like it belongs to.
    """
    w, h = cm.terrain.width, cm.terrain.height
    data = cm.tiles("regions").tobytes()
    out: Dict[str, int] = {}
    for i in range(w * h):
        p = i * 3
        if ((data[p] << 16) | (data[p + 1] << 8) | data[p + 2]) != want:
            continue
        x = i % w
        for j, ok in ((i - 1, x > 0), (i + 1, x < w - 1),
                      (i - w, i >= w), (i + w, i + w < w * h)):
            if not ok:
                continue
            q = j * 3
            k = (data[q] << 16) | (data[q + 1] << 8) | data[q + 2]
            if k == want or k in PROTECTED:
                continue
            reg = cm.index.by_key.get(k)
            if reg is not None and reg.record is not None:
                out[reg.record.name] = out.get(reg.record.name, 0) + 1
    return out


def creator_problems(creator: str, vocab: Optional[dict]) -> List[Tuple[bool, str]]:
    """What is wrong with a creator faction, measured against this mod. B1.

    Fatal only when there is a list to hold it to - ``descr_sm_factions.txt``,
    or failing that the faction blocks the campaigns declare - and the name is
    in neither: a creator nobody defines is a province whose culture the engine
    has no answer for. With no list at all the rule reports nothing, which is
    the locked rule about a rule with no evidence.

    ``slave`` is the exception with a number beside it rather than a verdict.
    It IS a faction, so it passes the list; but the wizard offered it as the
    placeholder, and not one of the 509 records across the three installed maps
    uses it. The field decides whose architecture the settlement is built in.
    """
    out: List[Tuple[bool, str]] = []
    names = [n.lower() for n in (vocab or {}).get("creators", [])]
    if names and creator.lower() not in names:
        out.append((True, f"{creator} is not a faction this mod defines "
                          f"({(vocab or {}).get('creators_from', '')}), so the "
                          f"engine has no culture to build {creator}'s "
                          f"settlement in"))
    if creator.lower() == "slave":
        out.append((False, "slave is the rebels, and no province on the three "
                           "installed maps names it as its creator - this is the "
                           "faction whose architecture the settlement is built "
                           "in, so a real culture reads better"))
    return out


def _marker_problems(cm: CampaignMap, at: Sequence[int], kind: str):
    """What is wrong with the tile a settlement or a port is standing on.

    **The rule is not here.** It is :func:`mapcheck.marker_faults`, and this is
    the wizard's view of it: the same four checks the validator runs over every
    marker already on the map, asked about one that is about to be placed. Two
    copies of "a settlement may not stand on a river" would be two copies that
    drift, and 16f's brief said so before either was written.

    The import is deferred because :mod:`mapcheck` imports :func:`block` from
    here. Same shape as ``config`` and ``logutil`` in :func:`apply_paint`.
    """
    from . import mapcheck
    x, y = int(at[0]), int(at[1])
    out = []
    for f in mapcheck.marker_faults(cm, (x, y), kind):
        if f["code"] == "layer.size":                  # a layer would not read
            return [(False, f["tail"])]
        # An inland port is a warning at placement time and a fatal in the
        # report, and that difference is deliberate: the wizard is standing at
        # the moment somebody can still put it somewhere else, and a refusal
        # there would stop a province being made over a pixel they can move.
        fatal = f["fatal"] and f["code"] != "port.inland"
        out.append((fatal, f"the {kind} pixel at {x},{y} {f['tail'].rstrip('.')}"))
    return out


def new_record_lines(rf: campmap.RegionsFile, spec: dict) -> List[str]:
    """The new record, in the shape the rest of the file is written in.

    The indent and whether a ``legion:`` line is written are read off the file
    rather than chosen: DaC writes the legion form on 197 of its 198 records and
    vanilla writes none at all, and a new record that does not match its
    neighbours is a new record somebody has to tidy up after the tool.

    ``rf`` rather than the map, since B1: a campaign may read its own
    ``descr_regions.txt`` over the base map's pixels, and the record goes into
    that copy as well, in that copy's own shape.
    """
    recs = rf.records
    lines = rf.lines
    indent = "\t"
    for r in recs:
        if r.settlement_line >= 0:
            got = lines[r.settlement_line]
            indent = got[:len(got) - len(got.lstrip())] or "\t"
            break
    legion = spec.get("legion")
    if legion is None or legion == "":
        # match the file: write one when most records have one
        if recs and sum(1 for r in recs if r.legion_line >= 0) * 2 > len(recs):
            legion = spec["name"]
        else:
            legion = ""
    out = [spec["name"]]
    if legion:
        out.append(f"{indent}legion: {legion}")
    out.append(f"{indent}{spec['settlement']}")
    out.append(f"{indent}{spec['faction']}")
    out.append(f"{indent}{spec['rebels'] or 'brigands'}")
    out.append(f"{indent}{spec['rgb'][0]} {spec['rgb'][1]} {spec['rgb'][2]}")
    # Always a line, `none` when there is nothing to put on it. The record is
    # positional, so a province created without resources used to reach the
    # file one line short of its neighbours and every field below it read as
    # the wrong one. `none` is not a stand-in either: vanilla writes it on 18
    # of its 112 records, Vanilla Redux on 78 of 252 and
    # vanilla_kingdoms_uncompromised on all 853, so it is what the empty case
    # already looks like in the files this writes beside.
    out.append(indent + (", ".join(spec["resources"])
                         if spec.get("resources") else "none"))
    out.append(f"{indent}{spec['triumph']}")
    out.append(f"{indent}{spec['farming']}")
    rel = spec.get("religions") or {}
    body = " ".join(f"{n} {v}" for n, v in rel.items())
    out.append(f"{indent}religions {{ {body} }}" if body
               else f"{indent}religions {{ }}")
    return out


def regions_with_record(rf: campmap.RegionsFile, spec: dict) -> str:
    """``descr_regions.txt`` with the new record spliced in.

    Appended, with one exception that is the arbiter's: a record with no
    settlement is a wasteland and **must be the last entry in the file**, so a
    new province goes in front of it rather than after it.
    """
    lines = list(rf.lines)
    at = len(lines)
    waste = next((r for r in rf.records if r.wasteland), None)
    if waste is not None and waste.span[0] >= 0:
        at = waste.span[0]
    # a blank line between records, the way the file already separates them
    body = new_record_lines(rf, spec)
    while at > 0 and not lines[at - 1].strip():
        at -= 1
    return rf.newline.join(lines[:at] + [""] + body + lines[at:]) + (
        rf.newline if rf.trailing_newline else "")


# ---------------------------------------------------------------------------
# the save


@dataclass
class PaintPlan:
    """Everything one save would write, worked out without touching the disk."""

    mod: object = None
    session: Optional[PaintSession] = None
    layers: List[dict] = field(default_factory=list)
    region: Optional[dict] = None
    region_text: str = ""
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    findings: List[dict] = field(default_factory=list)
    #: code -> the whole file as it would be written
    data: Dict[str, bytes] = field(default_factory=dict)
    #: 19a, D4. ``{key: what the player reads}`` for the new province and its
    #: settlement. It rides in this save rather than in one of its own, and that
    #: is not a departure from 17f's two-files-two-saves rule: creating a
    #: province is one act, and an undo of it has to take back the name as well
    #: as the record, or the mod keeps a key pointing at a region that is gone.
    loc_writes: Dict[str, str] = field(default_factory=dict)
    #: B1. ``{rel under data/: whole new text}`` - every campaign-side file a
    #: new province has to reach: the settlement in each ``descr_strat.txt``,
    #: a campaign's own ``descr_regions.txt``, the music types and the name
    #: lookup. In this save for the reason ``loc_writes`` is: one act, one undo.
    texts: Dict[str, str] = field(default_factory=dict)
    #: M2EX's exact heights beside a painted heights layer - :mod:`heightsex`.
    exact: Dict[str, bytes] = field(default_factory=dict)
    #: B1. A campaign's own compiled ``map.rwm``, stale for the reason the base
    #: one is. ``map.rwm`` in ``world/maps/base`` is always deleted anyway.
    deletes: List[str] = field(default_factory=list)

    def summary(self) -> str:
        head = (f"paint {getattr(self.mod, 'name', '?')}'s campaign map "
                f"({len(self.layers)} layer(s)"
                + (f", + region {self.region['name']}" if self.region else "")
                + ")")
        return "\n".join([head] + [f"  {c}" for c in self.changes])

    def payload(self) -> dict:
        return {"layers": list(self.layers), "changes": list(self.changes),
                "warnings": list(self.warnings), "errors": list(self.errors),
                "findings": list(self.findings),
                "region": dict(self.region) if self.region else None,
                "loc_writes": dict(self.loc_writes),
                "texts": sorted(self.texts), "deletes": list(self.deletes),
                "ok": not self.errors and bool(self.data or self.region_text)}


def plan_paint(sess: PaintSession) -> PaintPlan:
    """What a save would write, and everything that would refuse it.

    The bytes are built here rather than at apply time, and that is the same
    ruling :func:`campmap.plan_region` makes: a layer that will not encode is a
    layer that must fail before the backup is taken, not half way through
    writing the third of eight files.
    """
    cm = sess.cm
    p = PaintPlan(mod=sess.mod, session=sess)
    if not sess.unsaved and not sess.new_region and not sess.recolour:
        p.errors.append(_i18n.msg("eng.campaint.nothing_has_been_painted", "nothing has been painted"))
        return p

    for code in sess.unsaved:
        info = cm.info(code)
        img = cm.layer(code)
        try:
            data = encode(img, info)
        except Exception as exc:                        # noqa: BLE001
            p.errors.append(_i18n.msg("eng.campaint.could_not_be_re_encoded", "{x} could not be re-encoded: {exc}", x=info.path.name if info.path else code, exc=exc))
            continue
        # A layer that has been painted and then undone back to where it started
        # is not a change, and writing it would put a file in the backup set and
        # a line in the log for nothing. The comparison is the bytes, not the
        # stroke count: two strokes that cancel each other out are also nothing.
        try:
            if info.path and info.path.read_bytes() == data:
                continue
        except OSError:
            pass
        p.data[code] = data
        p.layers.append({"code": code, "file": LAYER_BY_CODE[code]["file"],
                         "shape": info.describe(),
                         "was": info.size_bytes, "now": len(data)})
        p.changes.append(f"{LAYER_BY_CODE[code]['file']}: "
                         f"{info.size_bytes:,} -> {len(data):,} bytes, "
                         f"{info.describe()}")
        if code == "heights":
            from . import heightsex
            from .campmap import rel_of
            got = heightsex.beside(sess.mod, rel_of(cm, heightsex.TGA), img, cm.terrain)
            if got:
                p.exact[got[0]] = got[1]
                p.changes.append(got[2])

    # A region left with no pixels is legal to write and fatal to play, and it
    # is the one thing painting the region layer can do by accident, so it is
    # counted rather than trusted to the validator that comes after this phase.
    if "regions" in p.data:
        gone = _emptied(cm, sess.recolour)
        if gone:
            p.errors.append(_i18n.msg(
                "eng.campaint.region_s_would_be_left_with_no_tiles",
                "{gone_n} region(s) would be left with no tiles at all: {names}. That is legal to write and fatal to play.",
                gone_n=len(gone), names=", ".join(gone[:6]) + ("…" if len(gone) > 6 else "")))
        colours = len(cm.index.by_key)
        if colours > mapvocab.MAX_REGION_COLOURS and not cm.uncapped:
            p.warnings.append(
                _i18n.msg("eng.campaint.map_regions_tga_now_has_colours", "map_regions.tga now has {colours} colours and the engine's cap is {MAX_REGION_COLOURS}, markers included", colours=colours, MAX_REGION_COLOURS=mapvocab.MAX_REGION_COLOURS))

    if sess.recolour:
        _plan_recolour(p, sess)
    if sess.new_region:
        spec = sess.new_region
        voc = _vocab(sess)
        p.findings = check_new_region(cm, spec, voc)
        p.errors += [f["message"] for f in p.findings if f["fatal"]]
        p.warnings += [f["message"] for f in p.findings if not f["fatal"]]
        p.region = dict(spec)
        prog = region_progress(cm, spec)
        p.region["progress"] = prog
        if not p.errors:
            p.region_text = regions_with_record(cm.regions, spec)
            p.changes.append(
                f"descr_regions.txt: a new record for {spec['name']} "
                f"({prog['tiles']:,} tiles, settlement at "
                f"{prog['settlement'][0]},{prog['settlement'][1]})")
            _plan_region_names(p, spec)
            _plan_region_campaigns(p, spec, voc)
            # A region ID is the engine's scan order over map_regions.tga, not a
            # number written in any file, so a new province quietly renumbers
            # every one the scan reaches after it. Nothing in the mod has to be
            # edited for that - names are the keys - but a script that hard-codes
            # a region number is now pointing somewhere else, and this is the one
            # moment anybody could be told.
            mine = cm.index.by_key.get(spec["key"])
            after = sum(1 for r in cm.index.regions
                        if r.region_id > (mine.region_id if mine else -1))
            if after:
                p.warnings.append(
                    _i18n.msg("eng.campaint.takes_region_id_and_the_region", "{name} takes region ID {x}, and the {after} region(s) the engine scans after it each move up by one. A region ID is the scan order of map_regions.tga rather than anything written down, so no file needs editing - but a script that names a region by number now names a different one.", name=spec['name'], x=mine.region_id if mine else '?', after=after))
    if not p.data and not p.region_text and not p.errors:
        p.errors.append(_i18n.msg("eng.campaint.nothing_has_been_painted", "nothing has been painted"))
    return p


def _plan_recolour(p: "PaintPlan", sess: PaintSession) -> None:
    """36. The record half of a recolour, and the three things it has to say.

    **The pixels and the colour line are one save or they are a broken mod.**
    A record naming a colour nothing carries is a province with no tiles, which
    the engine will not play; tiles carrying a colour no record names is Phase
    40's undeclared province. So the stroke having been undone is a refusal
    rather than a silent half-write.

    **And it says that nothing renumbers**, which is the question anybody
    changing a colour is really asking. It is not a reassurance made up to be
    kind: a region ID is the first-appearance order of pixels in a row-major
    scan and a recolour moves no pixel, measured at zero IDs moved on both
    installed maps.
    """
    spec = sess.recolour
    cm = sess.cm
    rec = cm.regions.by_name(spec["name"])
    if rec is None:
        p.errors.append(_i18n.msg("eng.campaint.is_no_longer_in_descr_regions", "{name} is no longer in descr_regions.txt", name=spec['name']))
        return
    # the pixels have to still be down. An Undo that took the stroke back leaves
    # the record half pending over a map that no longer agrees with it.
    still = len(region_tiles(cm, spec["key"]))
    if not still:
        p.errors.append(
            _i18n.msg("eng.campaint.the_repaint_of_has_been_undone", "the repaint of {name} has been undone, so nothing on map_regions.tga is {rgb} {rgb2} {rgb3} any more. Writing the record alone would leave the province with no tiles at all - recolour it again, or use Cancel to forget it", name=spec['name'], rgb=spec['rgb'][0], rgb2=spec['rgb'][1], rgb3=spec['rgb'][2]))
        return
    base = campmap.record_text(cm.regions, rec)
    try:
        block = campmap.render_block(base, {"rgb": list(spec["rgb"])})
    except MapError as exc:
        p.errors.append(str(exc))
        return
    text = campmap.replace_record(cm.regions, rec, block)
    if text == cm.regions.serialise():
        p.errors.append(_i18n.msg("eng.campaint.already_reads", "{name} already reads {rgb} {rgb2} {rgb3}", name=spec['name'], rgb=spec['rgb'][0], rgb2=spec['rgb'][1], rgb3=spec['rgb'][2]))
        return
    p.region_text = text
    p.changes.append(
        f"descr_regions.txt: {spec['name']} is "
        f"{spec['rgb'][0]} {spec['rgb'][1]} {spec['rgb'][2]}, was "
        f"{spec['was'][0]} {spec['was'][1]} {spec['was'][2]}")
    # No marker count here, and that is not an omission. Every stroke carries a
    # guard that steps over settlement and port pixels, but it cannot fire on a
    # recolour: the tiles are chosen BY carrying the region's colour, and a
    # marker pixel is black or white. The settlement inside a province survives
    # because it was never in the list.
    p.changes.append(f"{REGIONS_TGA}: {still:,} tile(s) repainted")
    # 36's finding, said where it is asked. The create and the delete both warn
    # that they renumber; this one has to say that it does not, or somebody who
    # has read those two will assume it does.
    p.changes.append(
        "no region ID moves: an ID is the scan order of map_regions.tga and a "
        "recolour moves no tile, so every script that names a region by number "
        "still names the same one")


def _plan_region_names(p: PaintPlan, spec: dict) -> None:
    """19a, D4. The two lines that stop a new province showing its code name.

    **Required since B1, where 19a made them a warning.** The engine does not
    fall back to the code name the way the map screen here does: a beta user's
    log opens with ``Couldn't find region name … in stringtable`` once for the
    province and once for the settlement, and then asserts. So a blank box is a
    refusal unless the key is already in the names file - which it can be, for a
    province somebody is re-creating - and the refusal says which box.

    A mod with neither the ``.txt`` nor the archive beside it is the stock game,
    which the wizard cannot write a province into in the first place.
    """
    from . import namekeys
    name_file = Path(namekeys.REGION_NAMES_REL).name
    state = namekeys.loc_state(p.mod, namekeys.REGION_NAMES_REL)
    if not (state["txt"] or state["bin"]):
        p.errors.append(
            _i18n.msg("eng.campaint.has_neither_nor_the_compiled_archive", "{getattr} has neither {REGION_NAMES_REL} nor the compiled archive beside it, so there is nothing to write the province's two names into - and the engine will not start a province that has none", getattr=getattr(p.mod, 'name', '?'), REGION_NAMES_REL=namekeys.REGION_NAMES_REL))
        return
    have = {k.lower() for k in namekeys.loc_pairs(p.mod, namekeys.REGION_NAMES_REL)}
    writes = {}
    for key, value, box in ((spec["name"], spec.get("shown"), "Shown on the map"),
                            (spec["settlement"], spec.get("settlement_shown"),
                             "Settlement, shown")):
        if not str(value or "").strip():
            if key.lower() not in have:
                p.errors.append(
                    _i18n.msg("eng.campaint.has_no_line_in_and_the", "{key} has no line in {name_file}, and the engine asserts on a name it cannot find rather than showing the key - fill in '{box}'", key=key, name_file=name_file, box=box))
            continue
        try:
            writes[key] = namekeys.clean_value(value, "name")
        except namekeys.NameKeyError as exc:
            p.errors.append(str(exc))
            return
    p.loc_writes = writes
    for key, value in writes.items():
        p.changes.append(f"{state['file']}: + {key}: {value}")


def _plan_region_campaigns(p: PaintPlan, spec: dict, voc: dict) -> None:
    """B1. Everything outside ``world/maps/base`` a new province has to reach.

    For every campaign that reads the base ``map_regions.tga`` - which is every
    campaign that will see the pixels just painted - four files, each the one
    THAT campaign reads (see :func:`map_campaigns`):

      * ``descr_strat.txt``      a settlement block, in the owner's faction
      * ``descr_regions.txt``    the record, when the campaign ships its own
      * music types              the province, under one music type
      * the name lookup          the pair, when the campaign ships one

    and its own ``map.rwm`` deleted. Each distinct file is planned once: two
    campaigns reading the base music types get one edit to it.

    **A map no campaign reads is not refused.** It is a warning, because a
    mod being built can have its map before its campaign, and there is then
    nothing here that could be written.
    """
    from . import campstrat, mapquery, stratedit
    from .keyblock import newline_of, read_text

    data = Path(p.mod.data)
    camps = [c for c in voc["campaigns"] if c["reads_base"]]
    skipped = [c["campaign"] for c in voc["campaigns"] if not c["reads_base"]]
    if skipped:
        p.warnings.append(
            _i18n.msgN("eng.campaint.ships_own_so_it_does_not_see", len(skipped),
                       "{skipped} ships its own {REGIONS_TGA}, so it does not see these pixels and {name} does not exist there",
                       "{skipped} ship their own {REGIONS_TGA}, so they do not see these pixels and {name} does not exist there",
                       skipped=', '.join(skipped), REGIONS_TGA=REGIONS_TGA, name=spec['name']))
    if not camps:
        p.warnings.append(
            _i18n.msg("eng.campaint.no_campaign_in_reads_this_map", "no campaign in {getattr} reads this map, so no faction starts in {name} yet - there is no descr_strat.txt to give it a settlement in", getattr=getattr(p.mod, 'name', '?'), name=spec['name']))
        return

    name, town = spec["name"], spec["settlement"]
    music = spec.get("music") or ""
    if not music:
        # the neighbour with the longest shared border, and its music type
        near = neighbours(p.session.cm, spec["key"]) if p.session else {}
        path = data / mapquery.MUSIC_REL
        if path.is_file() and near:
            of = {r.lower(): t for t, rs in mapquery.parse_music_types(
                read_text(path, ENCODING)).items() for r in rs}
            for n in sorted(near, key=lambda r: (-near[r], r.lower())):
                if n.lower() in of:
                    music = of[n.lower()]
                    p.warnings.append(
                        _i18n.msg("eng.campaint.plays_the_music_type_of_which", "{name} plays {music}, the music type of {n}, which it shares the longest border with", name=name, music=music, n=n))
                    break
    p.region["music_chosen"] = music

    def text_of(rel: str) -> str:
        return p.texts[rel] if rel in p.texts else read_text(data / rel, ENCODING)

    for c in camps:
        # -- the settlement, in this campaign's own start position
        try:
            sf = campstrat.parse_strat(text_of(c["strat"]))
        except (OSError, ValueError) as exc:
            p.errors.append(_i18n.msg("eng.campaint.could_not_be_read", "{strat} could not be read ({exc})", strat=c['strat'], exc=exc))
            continue
        owner = spec.get("owner") or OWNER_DEFAULT
        if sf.faction(owner) is None:
            if sf.faction(OWNER_DEFAULT) is None:
                p.errors.append(_i18n.msg("eng.campaint.has_no_block_and_no_block", "{campaign} has no {owner} block and no {OWNER_DEFAULT} block either, so nobody could start holding {name} in it", campaign=c['campaign'], owner=owner, OWNER_DEFAULT=OWNER_DEFAULT, name=name))
                continue
            p.warnings.append(_i18n.msg("eng.campaint.is_not_in_so_starts_under", "{owner} is not in {campaign}, so {name} starts under the rebels there", owner=owner, campaign=c['campaign'], name=name))
            owner = OWNER_DEFAULT
        text, errs = stratedit.plan_new_settlement(sf, name, owner, spec["faction"])
        if errs:
            p.errors += [f"{c['strat']}: {e}" for e in errs]
            continue
        p.texts[c["strat"]] = text
        p.changes.append(f"{c['strat']}: a {stratedit.NEW_LEVEL} in {name}, "
                         f"held by {owner}")

        # -- the record, when this campaign reads a copy of its own
        if c["regions"] != REGIONS_REL:
            rf = campmap.parse_regions(text_of(c["regions"]))
            if rf.by_name(name) is None:
                p.texts[c["regions"]] = regions_with_record(rf, spec)
                p.changes.append(f"{c['regions']}: the same record, because "
                                 f"{c['campaign']} reads this copy")

        # -- the music type
        rel = c["music"]
        if (data / rel).is_file():
            mt = text_of(rel)
            types = mapquery.parse_music_types(mt)
            if any(name.lower() == r.lower() for rs in types.values() for r in rs):
                pass
            elif not music:
                p.errors.append(_i18n.msg("eng.campaint.needs_a_music_type_in_the", "{name} needs a music type in {rel} - the engine logs `music_type not found` for a province with none. Pick one in the wizard", name=name, rel=rel))
            elif music not in types:
                p.errors.append(_i18n.msg("eng.campaint.there_is_no_music_type_in_2", "there is no music_type {music} in {rel}", music=music, rel=rel))
            else:
                p.texts[rel] = mapquery.add_music_region(mt, music, name)
                p.changes.append(f"{rel}: + {name} under {music}")
        elif rel == mapquery.MUSIC_REL and not any(
                "descr_sounds_music_types" in w for w in p.warnings):
            p.warnings.append(_i18n.msg("eng.campaint.is_not_on_disk_so_there", "{rel} is not on disk, so there is no music type to give {name} (the stock game keeps it packed)", rel=rel, name=name))

        # -- the name lookup, when the campaign ships one
        if c["lookup"]:
            lk = text_of(c["lookup"])
            if name.lower() not in {s.strip().lower() for s in lk.splitlines()}:
                nl = newline_of(lk) if lk else "\r\n"
                if lk and not lk.endswith(("\n", "\r")):
                    lk += nl
                p.texts[c["lookup"]] = f"{lk}{name}{nl}{town}{nl}"
                p.changes.append(f"{c['lookup']}: + {name} / {town}")

        # -- a compiled map of its own is as stale as the base one
        if c["rwm"] and c["rwm"] not in p.deletes:
            p.deletes.append(c["rwm"])
            p.changes.append(f"{c['rwm']}: deleted, or {c['campaign']} loads the "
                             f"old compiled map")


def _emptied(cm: CampaignMap, recolour: Optional[dict] = None) -> List[str]:
    """Declared regions whose colour is no longer on the map at all.

    ``recolour`` is 36's pending record change, and it has to be read here or
    the check fires on its own save: the pixels are already the new colour while
    ``descr_regions.txt`` on disk still names the old one, which is exactly the
    shape of the fault this looks for and exactly what the same save is about to
    put right. So that one region is judged against the colour it is BECOMING.
    Every other region is judged as before, which is the point - a recolour that
    painted over a neighbour still empties the neighbour, and still refuses.
    """
    present = {k for k in cm.index.by_key}
    want = ((recolour or {}).get("name") or "").lower()
    out: List[str] = []
    for r in cm.regions.records:
        k = recolour["key"] if (want and r.name.lower() == want) else r.rgb_key
        if k not in present:
            out.append(r.name)
    return out


def apply_paint(p: PaintPlan) -> dict:
    """Write the painted layers, with the same backups and undo as any job.

    Every layer that changed, plus ``descr_regions.txt`` when a province was
    added, plus ``map.rwm`` deleted - all of it in one backup set and one log
    entry, so the Log's Undo puts the whole save back byte-exact in one go
    rather than leaving a mod half-painted. Since B1 a new province also
    writes every campaign-side file :func:`_plan_region_campaigns` planned,
    into the same set: an undo that took back the record and left the
    settlement would leave a campaign naming a province that is not there.
    """
    import shutil

    from . import config
    from .keyblock import write_text
    from .logutil import file_op, log

    if p.errors:
        raise ValueError(_i18n.msg("eng.campaint.cannot_apply", "cannot apply: {why}", why="; ".join(p.errors)))
    if not p.data and not p.region_text:
        raise ValueError(_i18n.msg("eng.campaint.nothing_has_been_painted", "nothing has been painted"))
    mod = p.mod
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": [], "deleted": []}

    def keep(rel: str) -> Path:
        target = Path(mod.data) / rel
        bpath = backup_root / "data" / rel
        bpath.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.copy2(target, bpath)
            manifest["backed_up"].append(rel)
            file_op("BACKUP", target, f"-> {bpath}")
        else:
            manifest["created"].append(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    # each layer goes back to the file it was read from: a campaign's own copy
    # when the painted map reads one (R-20261205-7BF35F), the base's otherwise
    from .campmap import rel_of
    cm = p.session.cm if p.session is not None else None
    for code, data in p.data.items():
        name = LAYER_BY_CODE[code]["file"]
        rel = rel_of(cm, name) if cm is not None else f"{BASE_REL}/{name}"
        target = keep(rel)
        target.write_bytes(data)
        file_op("WRITE", target, f"{len(data)} bytes")
    for rel, data in p.exact.items():       # after the TGA, to be the newer
        target = keep(rel)
        target.write_bytes(data)
        file_op("WRITE", target, f"{len(data)} bytes")

    if p.region_text:
        target = keep(rel_of(cm, REGIONS_NAME) if cm is not None else REGIONS_REL)
        write_text(target, p.region_text, ENCODING)
        file_op("WRITE", target, f"{len(p.region_text)} bytes")

    if p.loc_writes:
        from . import namekeys
        namekeys._write_loc(mod, namekeys.REGION_NAMES_REL, p.loc_writes,
                            keep, p.warnings)

    for rel, text in sorted(p.texts.items()):
        target = keep(rel)
        write_text(target, text, ENCODING)
        file_op("WRITE", target, f"{len(text)} bytes")

    # the painted campaign's own compiled map is as stale as the base one
    if cm is not None and cm.home is not None and (cm.home / RWM_NAME).is_file():
        own_rwm = (cm.home / RWM_NAME).relative_to(Path(mod.data)).as_posix()
        if own_rwm not in p.deletes:
            p.deletes.append(own_rwm)
    for rel in [RWM_REL] + list(p.deletes):
        rwm = Path(mod.data) / rel
        if rwm.exists():
            keep(rel)
            rwm.unlink()
            manifest["deleted"].append(rel)
            file_op("DELETE", rwm,
                    "stale compiled map - the game would load it instead")

    what = p.region["name"] if p.region else ", ".join(
        LAYER_BY_CODE[c]["label"] for c in sorted(p.data))
    rec = {
        "id": tid,
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "campmap", "action": "paint",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": what, "resolved_type": what,
        "options": {}, "applied": True, "undone": False, "note": "",
        "summary": p.summary(), "warnings": list(p.warnings),
        "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("PAINT  %s - %d layer(s)%s, id=%s", mod.name, len(p.data),
             f", + region {p.region['name']}" if p.region else "", tid)
    return {"id": tid, "layers": sorted(p.data),
            "region": p.region["name"] if p.region else "", "record": rec}
