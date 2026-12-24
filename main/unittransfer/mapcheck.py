"""The validator: everything that stops a campaign map loading. Phase 16f.

16a to 16e read the map, drew it, made one region editable and let a brush
change the pixels. This is the part that says whether what came out of all that
will start. It is the union of four reference tools' rule sets - Demir's
editor, Mylae's eight checks, TWMapReader's twenty-three and Geomod's debugger
- with the duplicates folded together and every rule carrying the source that
says it is a rule at all.

**A rule with no evidence reports nothing.** This is the load-bearing decision
of the phase and it is the one a validator gets wrong. The game's own ``data/``
is packed: ``descr_climates.txt`` is not on disk, ``descr_sm_resources.txt`` is
not on disk, and the region and settlement name file is not on disk. A checker
that reads "no climate is declared" as "every climate colour is undeclared"
reports 11 faults, 55,755 tiles and 112 missing name keys against a map that
ships with the game and works. So every rule that needs a vocabulary asks for
it first, and a missing one puts a line in :attr:`Report.skipped` saying which
file would have to exist - never a finding. Absence of the evidence is not the
finding.

**A finding is identified by what it is about, not by where it is written.**
:attr:`Finding.key` is a hash of the rule, the file and the thing - a region's
name, a tile's coordinates, a resource's name and position - so it survives
every edit that shifts a line number. That is what makes the baseline work:
:func:`take_baseline` stamps the keys a mod already had when it was untouched,
and from then on those findings are still shown and still counted but they no
longer block a save. A mod is somebody else's work with somebody else's bugs in
it, and a tool that refuses to save until the user has fixed 40 faults they did
not create is a tool nobody uses twice.

**Every fatal here is a crash somebody has had.** The three severities are
``fatal`` (the map will not load, or loads and crashes), ``warn`` (wrong, and
the game runs) and ``note`` (worth knowing, not wrong). Only ``fatal`` blocks,
and only when it is not in the baseline.

Two of Geomod's debugger's three auto-fixes, and a move for a resource in
the sea::

    heights_black       ambiguous (0,0,0) altitudes on land -> (1,1,1)
    resource_position   a resource that is off the grid or in the sea, deleted
    resource_move       a resource in the sea -> its calculated nearest land

The third, deleting a second identical resource line on one tile, is not here.
The engine loads every copy onto the tile and into its province's resources,
so a stacked resource is one the province trades, and mods stack them on
purpose. There is nothing to report and nothing to delete.

Two more are ours. ``ford_none`` clears a river crossing standing in open
water, and ``crossing_smooth`` levels the ground around a crossing a battle
would build a bridge in mid-air at (a modder's report: the battle map averages
the 5x5 tiles around the fight). Smoothing is offered one crossing at a time.

Vanilla is the measurement for the first one, and it is a better example than
the one this phase was scoped with. ``map_heights.tga`` has 55 tiles painted
pure black on land that ``map_ground_types.tga`` calls land, and
:func:`mapvocab.is_sea_height` has to read black as sea because that is what the
engine does. Two of those 55 have a port standing on them - Nottingham's, and
**Ragusa's**, which is the port bug Geomod's manual names its debugger action
after. The fix is the one Geomod makes: black is ambiguous, ``(1,1,1)`` is not,
and the picture is identical.

Everything a fix writes goes through one backup set and one log entry, so the
Log's Undo puts it back byte-exact - the same route :func:`campaint.apply_paint`
takes, for the same reason.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple, Union

from PIL import Image, ImageChops

from . import campmap, campstrat, mapvocab
from .campaint import block
from .campmap import (ENCODING, LAYER_BY_CODE, RWM_REL,
                      CampaignMap, MapError, Rgb, key)
from .maptga import encode
from .mapvocab import PORT_RGB, SETTLEMENT_RGB
from . import i18n as _i18n

#: How many findings one rule may list individually before the rest are folded
#: into a single row with a count. Each listed finding carries a tile or a line,
#: which is what the jump button needs; a folded row carries the first one.
ROW_MAX = 60

#: The three severities, worst first. Only ``fatal`` blocks a save, and only
#: when the untouched mod did not already have it.
SEVERITIES = ("fatal", "warn", "note")

#: The three features that make up a river network on ``map_features.tga``. A
#: cliff or a land bridge is not part of it.
#:
#: :mod:`unittransfer.mapvocab` owns the tuple as of 20a, because the map
#: screen's river overlay draws exactly the tiles these rules walk, and a second
#: list of what a river is made of is how a picture and its validator come to
#: disagree. Kept re-exported under this name: the rules below read better for
#: it, and it was already the name in use here.
RIVER_CODES = mapvocab.RIVER_CODES


# ---------------------------------------------------------------------------
# a finding


@dataclass
class Finding:
    """One thing that is wrong, and enough to go and look at it.

    ``what`` is the identity the fingerprint is built from and it never
    contains a line number: a region's name, a tile's coordinates, a resource's
    name and position. Adding a line to a file must not turn every finding
    below it into a new one, or the baseline would be worthless after the first
    edit.
    """

    code: str
    severity: str
    message: str
    #: relative to the mod's ``data/``, so the UI can name the file
    file: str = ""
    #: 1-based, or 0 for a finding that is about pixels rather than text
    line: int = 0
    #: image coordinates of the tile to jump to, or ``None``
    tile: Optional[Tuple[int, int]] = None
    what: str = ""
    #: the auto-fix that would clear this, or ``""``
    fix: str = ""
    #: for a resource in the sea, the nearest land in game coordinates - which
    #: is what offers Move - or None. The tile a move writes is chosen when it
    #: is planned (:func:`_plan_resource_moves`), and the plan shows it.
    move: Optional[Tuple[int, int]] = None
    #: how many identical faults this row stands for, when a rule folded them
    count: int = 1
    #: filled in by :func:`run` from the mod's stamped baseline
    baseline: bool = False

    @property
    def key(self) -> str:
        raw = f"{self.code}|{self.file}|{self.what}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]

    def payload(self, cm: Optional[CampaignMap] = None) -> dict:
        out = {"code": self.code, "severity": self.severity,
               "message": self.message, "file": self.file, "line": self.line,
               "tile": list(self.tile) if self.tile else None,
               "game": None, "fix": self.fix,
               "move": list(self.move) if self.move else None, "count": self.count,
               "baseline": self.baseline, "key": self.key}
        if self.tile and cm is not None:
            out["game"] = list(cm.game_xy(*self.tile))
        return out


@dataclass
class Rule:
    """One rule, and who says it is one.

    ``source`` is not decoration. Every rule here came from a tool, a manual or
    a measurement, and a validator whose rules have no provenance is a list of
    somebody's opinions that nobody can argue with later.
    """

    code: str
    label: str
    #: what a finding of this rule usually is. A rule may still raise the
    #: severity of one finding - a stray altitude is a warning until a port is
    #: standing on it.
    severity: str
    source: str
    fn: Callable[["Check"], Iterable[Finding]] = None  # type: ignore[assignment]


RULES: List[Rule] = []


def rule(code: str, label: str, severity: str, source: str):
    def wrap(fn):
        RULES.append(Rule(code, label, severity, source, fn))
        return fn
    return wrap


RULE_BY_CODE: Dict[str, Rule] = {}


# ---------------------------------------------------------------------------
# the context every rule reads


def _triples(img: Image.Image) -> bytes:
    return img.convert("RGB").tobytes()


def _at(data: bytes, width: int, x: int, y: int) -> Rgb:
    i = (y * width + x) * 3
    return data[i], data[i + 1], data[i + 2]


def _find(data: bytes, width: int, rgb: Rgb, limit: int = 0
          ) -> List[Tuple[int, int]]:
    """Every tile carrying ``rgb``, in image coordinates.

    ``bytes.find`` in a loop rather than a scan over every pixel: the hits are
    what costs, not the misses, and on a 510x487 map the difference between the
    two is the difference between the whole run fitting in a second and not.
    The offset has to land on a pixel boundary - a colour's three bytes can
    match across two pixels - so a hit at an unaligned offset is stepped over
    rather than reported.
    """
    want = bytes(rgb)
    out: List[Tuple[int, int]] = []
    at = data.find(want)
    while at >= 0:
        if at % 3 == 0:
            px = at // 3
            out.append((px % width, px // width))
            if limit and len(out) >= limit:
                return out
            at = data.find(want, at + 3)
        else:
            at = data.find(want, at + 1)
    return out


def _colours(img: Image.Image, cap: int = 1 << 16) -> List[Tuple[int, Rgb]]:
    """``[(count, rgb)]`` for every distinct colour, or ``[]`` past ``cap``."""
    got = img.convert("RGB").getcolors(cap)
    return list(got or [])


class Check:
    """Everything the rules read, gathered once and shared by all of them.

    A layer is decoded through :class:`~unittransfer.campmap.CampaignMap`, which
    the caller may already be holding with unsaved paint in it - and that is
    deliberate. The validator has to be able to answer "would this save load?"
    about the map on the screen, not about the one still on disk.

    Anything that cannot be read is recorded in :attr:`skipped` and the rules
    that needed it yield nothing. A rule that cannot run is not a rule that
    passed, and the report says which is which.
    """

    def __init__(self, mod, cm: CampaignMap, campaign: str = ""):
        self.mod = mod
        self.cm = cm
        self.width = cm.terrain.width
        self.height = cm.terrain.height
        self.skipped: List[dict] = []
        self._px: Dict[str, Optional[bytes]] = {}
        self._rivers: Optional[Set[Tuple[int, int]]] = None

        # `campaign_rel` and not the raw word: 20b's browser is the first
        # thing that lets a campaign name come off the page, and the label
        # two lines down is what a backup is filed under.
        self.campaign = campstrat.campaign_rel(campaign)
        self.strat: Optional[campstrat.StratFile] = None
        self.strat_rel = (f"{campstrat.CAMPAIGN_DIR_REL}/{self.campaign}/"
                          f"{campstrat.STRAT_NAME}")
        try:
            self.strat = campstrat.read_strat(mod, self.campaign)
        except (OSError, ValueError) as exc:
            self.skip("descr_strat.txt", f"{self.strat_rel} could not be read "
                                         f"({exc}), so nothing in the campaign "
                                         f"itself is checked")

        # Both of these are allowed to come back empty, and an empty one turns
        # its rules off rather than making everything a fault. See the module
        # docstring: the game's own data is packed, and neither file is on disk.
        self.vocab = campmap.region_vocab(mod)
        self.names = campmap.shown_names(mod)

    # -- the pieces ----------------------------------------------------------

    def skip(self, what: str, why: str) -> None:
        self.skipped.append({"what": what, "why": why})

    def px(self, code: str) -> Optional[bytes]:
        """One layer at one pixel per tile, as raw RGB bytes, or ``None``.

        ``None`` means the layer is missing or the wrong shape, and the reason
        is already in :attr:`skipped` by the time it is returned.
        """
        if code not in self._px:
            try:
                self.cm.require_grid(code)
                self._px[code] = _triples(self.cm.tiles(code))
            except (MapError, OSError) as exc:
                self._px[code] = None
                self.skip(LAYER_BY_CODE[code]["file"], str(exc))
        return self._px[code]

    @property
    def index(self) -> Optional[campmap.RegionIndex]:
        try:
            return self.cm.index
        except MapError as exc:
            self.skip("map_regions.tga", str(exc))
            return None

    @property
    def sea(self) -> Optional[bytes]:
        try:
            return self.cm.sea
        except MapError as exc:
            self.skip("the sea mask", str(exc))
            return None

    @property
    def rivers(self) -> Set[Tuple[int, int]]:
        """Every tile that is part of a river, by the three feature colours."""
        if self._rivers is None:
            data = self.px("features")
            out: Set[Tuple[int, int]] = set()
            if data:
                for code in RIVER_CODES:
                    f = mapvocab.feature(code)
                    if f:
                        out.update(_find(data, self.width, f["rgb"]))
            self._rivers = out
        return self._rivers

    def is_sea(self, x: int, y: int) -> bool:
        sea = self.sea
        return bool(sea and sea[y * self.width + x])

    def in_grid(self, x: int, y: int) -> bool:
        return self.cm.terrain.in_bounds(x, y)

    def rel(self, name: str) -> str:
        """The file a finding about ``name`` names: the copy this map read.

        A campaign that ships its own ``map_heights.tga`` is judged on it, so a
        finding about its heights names that file and a fix writes it, rather
        than world/maps/base's, which the campaign never reads.
        """
        return campmap.rel_of(self.cm, name)


# ---------------------------------------------------------------------------
# 1) the layers themselves


@rule("layer.size", "Layer shapes", "fatal",
      "The arbiter's size table; every reference tool checks it first")
def _r_layer_size(ck: Check) -> Iterable[Finding]:
    """A layer whose size does not follow from ``descr_terrain.txt``.

    The classic map crash, and the one worth catching before anything else:
    every rule below reads two layers against each other by tile index, so a
    layer one pixel out is not a finding, it is an ``IndexError`` in some rule
    that had nothing to do with it.
    """
    for line in ck.cm.check_layers():
        name = line.split(":", 1)[0]
        yield Finding("layer.size", "fatal", line,
                      file=ck.rel(name) if name.endswith((".tga", ".txt")) else "",
                      what=line)


@rule("layer.colour_cap", "Region cap", "fatal",
      "The arbiter: 200 regions, and the engine numbers no more than that")
def _r_colour_cap(ck: Check) -> Iterable[Finding]:
    idx = ck.index
    if idx is None:
        return
    # An engine ceiling, and M2EX replaces the table it is baked into, so on a
    # mod marked for it this is not a finding. Dropped here rather than through
    # `modflags.uncapped`, which filters by finding kind over a list of the
    # record caps; this one is a map rule and has the mod in hand already.
    if ck.cm.uncapped:
        return
    # Declared regions, not colours in the file. The arbiter words the cap as
    # "200 colours in map_regions.tga, markers included", and counting it that
    # way calls Divide and Conquer over at 202 on a map that plays - it declares
    # 199. `by_key` is no better: it drops the two markers and then carries
    # every UNdeclared colour, which is 3 on DaC, 1 on Reforged and 4 shades of
    # sea on Vanilla Redux. The three installed maps read 199 / 199 / 252
    # records against 202 / 200 / 256 in `by_key`, and it is the first set that
    # matches which of them the engine actually runs.
    used = sum(1 for r in idx.regions if r.record is not None)
    if used > mapvocab.MAX_REGION_COLOURS:
        yield Finding(
            "layer.colour_cap", "fatal",
            _i18n.msg("eng.mapcheck.descr_regions_txt_declares_regions_and", "descr_regions.txt declares {used} regions and the engine's cap is {MAX_REGION_COLOURS}. Everything past the cap is a province the game never sees.", used=used, MAX_REGION_COLOURS=mapvocab.MAX_REGION_COLOURS),
            file=ck.rel("map_regions.tga"), what="cap")


# ---------------------------------------------------------------------------
# 2) descr_regions.txt against the pixels


@rule("region.duplicate_colour", "Duplicate region colours", "fatal",
      "Mylae's check 2; Demir refuses the same colour twice on a save")
def _r_duplicate_colour(ck: Check) -> Iterable[Finding]:
    """Two records with one colour. The second province owns no tiles at all.

    Not "the map has two regions painted the same" - the map cannot tell them
    apart, so there is one region on it and one record pointing at somebody
    else's land.
    """
    seen: Dict[int, campmap.RegionRecord] = {}
    for rec in ck.cm.regions.records:
        first = seen.get(rec.rgb_key)
        if first is None:
            seen[rec.rgb_key] = rec
            continue
        yield Finding(
            "region.duplicate_colour", "fatal",
            _i18n.msg("eng.mapcheck.is_declared_rgb_which_already_has", "{name} is declared rgb({rgb}, {rgb2}, {rgb3}), which {name2} already has. The map cannot tell them apart, so one of the two owns every tile and the other owns none.", name=rec.name, rgb=rec.rgb[0], rgb2=rec.rgb[1], rgb3=rec.rgb[2], name2=first.name),
            file=ck.rel("descr_regions.txt"), line=rec.rgb_line + 1, what=f"{rec.name}|{first.name}")


@rule("region.reserved_colour", "Reserved colours", "fatal",
      "The marker colours: black is a settlement, white is a port")
def _r_reserved_colour(ck: Check) -> Iterable[Finding]:
    for rec in ck.cm.regions.records:
        for rgb, what in ((SETTLEMENT_RGB, "the settlement marker"),
                          (PORT_RGB, "the port marker")):
            if rec.rgb == rgb:
                yield Finding(
                    "region.reserved_colour", "fatal",
                    _i18n.msg("eng.mapcheck.claims_rgb_which_is_rather_than", "{name} claims rgb({rgb}, {rgb2}, {rgb3}), which is {what} rather than a province colour. The region scan skips it, so the province does not exist.", name=rec.name, rgb=rgb[0], rgb2=rgb[1], rgb3=rgb[2], what=what),
                    file=ck.rel("descr_regions.txt"), line=rec.rgb_line + 1, what=rec.name)


@rule("region.no_pixels", "Regions with no tiles", "fatal",
      "Mylae's check 3; the arbiter calls it a load crash")
def _r_no_pixels(ck: Check) -> Iterable[Finding]:
    idx = ck.index
    if idx is None:
        return
    for rec in idx.empty_records:
        yield Finding(
            "region.no_pixels", "fatal",
            _i18n.msg("eng.mapcheck.is_declared_rgb_and_not_one", "{name} is declared rgb({rgb}, {rgb2}, {rgb3}) and not one pixel of map_regions.tga is that colour. A region with no tiles is legal to write and fatal to play.", name=rec.name, rgb=rec.rgb[0], rgb2=rec.rgb[1], rgb3=rec.rgb[2]),
            file=ck.rel("descr_regions.txt"), line=rec.rgb_line + 1, what=rec.name)


@rule("region.undeclared", "Provinces nobody declared", "fatal",
      "TWMapReader's unmapped-colour pass, with 16c's sea heuristic")
def _r_undeclared(ck: Check) -> Iterable[Finding]:
    """A colour on the map that no record claims, and that is not the ocean.

    The heuristic is 16c's and the measurements say it decides nothing on a
    knife edge: vanilla's four undeclared colours are 100% sea, DaC's ocean is
    99.94% and DaC's one undeclared province is 0%. Half is the line, with
    three orders of magnitude of daylight either side of it.
    """
    idx = ck.index
    if idx is None:
        return
    painted = _undeclared(ck)
    pairs = {r.rgb: rec for r, rec, _ in pair_colours(painted, idx.empty_records)}
    for r in painted:
        own = pairs.get(r.rgb)
        said = dict(pixels=r.pixels, rgb=r.rgb[0], rgb2=r.rgb[1], rgb3=r.rgb[2])
        yield Finding(
            "region.undeclared", "fatal",
            _i18n.msg("eng.mapcheck.pixels_painted_closest", "{pixels:,} tiles are painted rgb({rgb}, {rgb2}, {rgb3}) and descr_regions.txt declares no region with that colour. {name} has no tiles, and its own colour is the closest to it.", name=own.name, **said) if own else
            _i18n.msg("eng.mapcheck.pixels_tiles_are_painted_rgb_and", "{pixels:,} tiles are painted rgb({rgb}, {rgb2}, {rgb3}) and descr_regions.txt declares no region with that colour. None of it is sea, so it is land the game has no province for.", **said),
            file=ck.rel("map_regions.tga"), tile=r.anchor,
            what=f"{r.rgb[0]},{r.rgb[1]},{r.rgb[2]}", fix="region_colour" if own else "")


def _undeclared(ck: Check) -> List[campmap.Region]:
    """The land colours no record claims, each with the settlement standing on
    it: the index gives one to declared provinces only."""
    sea, idx = campmap.sea_pixels(ck.cm), ck.index
    out = {key(r.rgb): replace(r) for r in idx.regions if r.record is None and r.pixels
           and sea.get(key(r.rgb), 0) * 2 < r.pixels}
    for x, y in idx.orphan_settlements + idx.extra_settlements if out else ():
        owner = campmap._owner_of_marker(idx.labels, idx.colours, idx.width, idx.height, x, y, set(out))
        if owner is not None and key(owner) in out:
            out[key(owner)].settlement = (x, y)
    return list(out.values())


def pair_colours(painted: Sequence[campmap.Region], records: Sequence[campmap.RegionRecord]
                 ) -> List[Tuple[campmap.Region, campmap.RegionRecord, int]]:
    """Which painted colour nobody declared belongs to which province with no
    tiles: each to one, the closest first, and none further apart than 80 over
    the three channels. From Mylae's M2TW Editor (RegionColorDetector.jsx),
    which takes them in map order; here land with a settlement goes to the
    provinces that need one before a stray tile can take their place."""
    near = sorted(((bool(r.settlement) == rec.wasteland, gap, -r.pixels, i, j)
                   for i, r in enumerate(painted) for j, rec in enumerate(records)
                   for gap in [sum(abs(a - b) for a, b in zip(r.rgb, rec.rgb))] if gap < 80))
    out, had, given = [], set(), set()
    for _, gap, _, i, j in near:
        if i not in had and j not in given:
            had.add(i)
            given.add(j)
            out.append((painted[i], records[j], gap))
    return out


@rule("region.record", "Region record fields", "warn",
      "16d's check_record: the religion total is the arbiter's load crash")
def _r_record_fields(ck: Check) -> Iterable[Finding]:
    """Everything 16d already says about one record, as findings.

    The rules live in :func:`campmap.check_record` because the region panel
    enforces them as somebody types, and running a second copy of them here is
    how the two would come to disagree. This is the same call the panel makes.
    """
    shape = campmap.file_shape(ck.cm.regions)
    for rec in ck.cm.regions.records:
        for f in campmap.check_record(rec, ck.vocab, shape):
            yield Finding("region.record", "fatal" if f["fatal"] else "warn",
                          f"{rec.name}: {f['message']}",
                          file=ck.rel("descr_regions.txt"), line=f["line"],
                          what=f"{rec.name}|{f['field']}|{f['message'][:60]}")


@rule("region.wasteland_last", "A settlement-less region must be last", "warn",
      "The arbiter: a record with no settlement has to be the final entry")
def _r_wasteland_last(ck: Check) -> Iterable[Finding]:
    recs = ck.cm.regions.records
    for i, rec in enumerate(recs):
        if rec.wasteland and i != len(recs) - 1:
            yield Finding(
                "region.wasteland_last", "warn",
                _i18n.msg("eng.mapcheck.has_no_settlement_line_and_the", "{name} has no settlement line, and the arbiter says such a record must be the last one in the file. It is entry {x} of {recs_n}.", name=rec.name, x=i + 1, recs_n=len(recs)),
                file=ck.rel("descr_regions.txt"), line=rec.span[0] + 1, what=rec.name)


# ---------------------------------------------------------------------------
# 3) the markers


@rule("marker.no_settlement", "Regions with no settlement pixel", "fatal",
      "Gigantus: every province needs exactly one black pixel")
def _r_no_settlement(ck: Check) -> Iterable[Finding]:
    idx = ck.index
    if idx is None:
        return
    for r in idx.regions:
        if r.record is None or not r.pixels or r.settlement:
            continue
        yield Finding(
            "marker.no_settlement", "fatal",
            _i18n.msg("eng.mapcheck.owns_pixels_tiles_and_has_no", "{name} owns {pixels:,} tiles and has no settlement pixel on any of them. The engine has nowhere to put the city.", name=r.name, pixels=r.pixels),
            file=ck.rel("map_regions.tga"), tile=r.anchor, what=r.name)


@rule("marker.extra", "More than one marker in a region", "fatal",
      "Mylae's check 5; Gigantus's cardinal rule decides which region owns one")
def _r_extra_markers(ck: Check) -> Iterable[Finding]:
    idx = ck.index
    if idx is None:
        return
    for at in idx.extra_settlements[:ROW_MAX]:
        owner = _marker_owner(idx, at, "settlement")
        yield Finding(
            "marker.extra", "fatal",
            _i18n.msg("eng.mapcheck.second_settlement_pixel_in_owner", "a second settlement pixel at {x},{y}, in {owner}. A region gets one city, and the engine takes the first it scans and leaves the other standing in nothing.", x=at[0], y=at[1], owner=owner)
            if owner else
            _i18n.msg("eng.mapcheck.second_settlement_pixel", "a second settlement pixel at {x},{y}. A region gets one city, and the engine takes the first it scans and leaves the other standing in nothing.", x=at[0], y=at[1]),
            file=ck.rel("map_regions.tga"), tile=at,
            what=f"settlement|{at[0]},{at[1]}")
    for at in idx.extra_ports[:ROW_MAX]:
        owner = _marker_owner(idx, at, "port")
        yield Finding(
            "marker.extra", "warn",
            _i18n.msg("eng.mapcheck.second_port_pixel_for_owner", "a second port pixel at {x},{y}, for {owner}. Only one of them will ever be a port.", x=at[0], y=at[1], owner=owner)
            if owner else
            _i18n.msg("eng.mapcheck.second_port_pixel", "a second port pixel at {x},{y}. Only one of them will ever be a port.", x=at[0], y=at[1]),
            file=ck.rel("map_regions.tga"), tile=at,
            what=f"port|{at[0]},{at[1]}")


def _marker_owner(idx: campmap.RegionIndex, at: Tuple[int, int],
                  kind: str) -> str:
    """Which region already has the marker this one is a second of."""
    for r in idx.regions:
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            if (at[0] + dx, at[1] + dy) == (r.settlement if kind == "settlement"
                                            else r.port):
                return r.name
    return ""


@rule("marker.orphan", "Markers standing in no region", "fatal",
      "16a found DaC's, at image (339,65), inside a colour nobody declares")
def _r_orphan_markers(ck: Check) -> Iterable[Finding]:
    idx = ck.index
    if idx is None:
        return
    for at in idx.orphan_settlements[:ROW_MAX]:
        yield Finding(
            "marker.orphan", "fatal",
            _i18n.msg("eng.mapcheck.the_settlement_pixel_at_has_no", "The settlement pixel at {at},{at2} has no region on any cardinal side, so no province owns it. Usually a city painted on the map and never written into descr_regions.txt.", at=at[0], at2=at[1]),
            file=ck.rel("map_regions.tga"), tile=at,
            what=f"settlement|{at[0]},{at[1]}")
    # A port with no sea at all beside it is also undecidable - the dock rule
    # needs water on one side - but "nobody owns it" is the vaguer half of that
    # and `port.inland` says the sharper half. Reported once, by the rule that
    # names the actual fault. With no sea mask neither half can be told apart,
    # and the sea mask's absence is already reported as a skip.
    sea = ck.sea
    if sea is None:
        return
    for at in idx.undecided_ports[:ROW_MAX]:
        if not _has_sea_beside(ck.cm, sea, at):
            continue
        yield Finding(
            "marker.orphan", "warn",
            _i18n.msg("eng.mapcheck.the_port_pixel_at_touches_no", "The port pixel at {at},{at2} touches no single region the cardinal rule can give it to, so which province gets the port is whatever the engine decides.", at=at[0], at2=at[1]),
            file=ck.rel("map_regions.tga"), tile=at,
            what=f"port|{at[0]},{at[1]}")


def _has_sea_beside(cm: CampaignMap, sea: bytes, at: Tuple[int, int]) -> bool:
    x, y = at
    w, h = cm.terrain.width, cm.terrain.height
    return any(0 <= x + dx < w and 0 <= y + dy < h
               and sea[(y + dy) * w + x + dx]
               for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)))


#: What the four marker rules are about, in the order they are reported. The
#: file each names is the layer the fault is IN, which is where somebody has to
#: go and paint to clear it - not ``map_regions.tga``, where the marker is.
MARKER_LAYER = {
    "marker.ground": "map_ground_types.tga",
    "marker.feature": "map_features.tga",
    "marker.sea": "map_heights.tga",
    "port.inland": "map_regions.tga",
}


def marker_faults(cm: CampaignMap, at: Sequence[int], kind: str,
                  ground: Optional[bytes] = None, feats: Optional[bytes] = None,
                  sea: Optional[bytes] = None) -> List[dict]:
    """What is wrong with the tile a settlement or a port is standing on.

    **The one copy of these four rules.** The paint tool's new-province wizard
    asks the same question about a marker it is about to place that the
    validator asks about every marker already on the map, and 16f's brief was
    explicit that those must not become two rule sets that drift apart. So the
    predicate lives here, the wizard calls it through
    :func:`campaint._marker_problems`, and the four rules below are this
    function filtered by code.

    Each entry is ``{code, fatal, tail}``: the tail is the clause after "X's
    settlement pixel at 4,5", so a caller can put its own subject in front of
    it. The layer bytes may be passed in already fetched - a rule that scans two
    hundred markers must not copy a 745 KB layer two hundred times.
    """
    x, y = int(at[0]), int(at[1])
    w = cm.terrain.width
    i = y * w + x
    out: List[dict] = []
    try:
        ground = _triples(cm.tiles("ground_types")) if ground is None else ground
        feats = _triples(cm.tiles("features")) if feats is None else feats
        sea = cm.sea if sea is None else sea
    except MapError as exc:
        return [{"code": "layer.size", "fatal": False, "tail": str(exc)}]

    # A port is the exception to the ground rule: it stands on the coast with
    # its dock in the water. Only impassable land is a crash under one. Sea
    # ground under a port is still worth saying - 142 of the 142 port pixels on
    # the two shipped maps measured are on land ground, so it is an anomaly -
    # but DaC ships five of them and runs, so it is not a fatal.
    g = mapvocab.ground_at(_at(ground, w, x, y))
    if g is not None:
        if g["code"] in (mapvocab.BLOCKING_GROUND if kind == "settlement"
                         else ("impassable_land",)):
            out.append({"code": "marker.ground", "fatal": True,
                        "tail": f"is standing on {g['name']}, which nothing can "
                                f"stand on."})
        elif kind == "settlement" and g["code"] == "forest_dense":
            # A modder's report, and it fits the maps: not one settlement on
            # the two installed here stands on dense forest.
            out.append({"code": "marker.ground", "fatal": True,
                        "tail": f"is standing on {g['name']}. A battle at "
                                f"this settlement can crash building its "
                                f"battle map; sparse forest or open ground "
                                f"under the settlement is safe."})
        elif kind == "port" and g["code"] in mapvocab.SEA_GROUND:
            out.append({"code": "marker.ground", "fatal": False,
                        "tail": f"is standing on {g['name']}. A port pixel goes "
                                f"on the coastal land tile, not in the water: "
                                f"every one of the 142 on the maps measured is "
                                f"on land ground."})

    f = mapvocab.feature_at(_at(feats, w, x, y))
    if f is not None and f["code"] in mapvocab.FATAL_UNDER_SETTLEMENT:
        out.append({"code": "marker.feature", "fatal": True,
                    "tail": f"is on a {f['name'].lower()} in map_features.tga. "
                            f"The engine crashes to the menu on that one."})

    if sea[i]:
        black = _at(_triples(cm.tiles("heights")), w, x, y) == (0, 0, 0)
        out.append({
            "code": "marker.sea", "fatal": True, "ambiguous": black,
            "tail": "is on a tile the engine reads as sea"
                    + (". Its altitude is pure black, which map_heights.tga "
                       "cannot tell from sea level. Geomod's fix applies: black "
                       "becomes (1,1,1), and the picture does not change."
                       if black else ".")})

    if kind == "port" and not _has_sea_beside(cm, sea, (x, y)):
        out.append({"code": "port.inland", "fatal": True,
                    "tail": "has no sea tile on any of its four sides, so "
                            "nothing can ever dock there and no province can be "
                            "given the port."})
    return out


def _marker_rule(ck: Check, code: str) -> Iterable[Finding]:
    """One of the four marker rules: :func:`marker_faults`, filtered by code."""
    idx = ck.index
    ground, feats, sea = ck.px("ground_types"), ck.px("features"), ck.sea
    if idx is None or ground is None or feats is None or sea is None:
        return
    for r in idx.regions:
        for at, kind in ((r.settlement, "settlement"), (r.port, "port")):
            if at is None:
                continue
            for f in marker_faults(ck.cm, at, kind, ground, feats, sea):
                if f["code"] != code:
                    continue
                yield Finding(
                    code, "fatal" if f["fatal"] else "warn",
                    _i18n.msg("eng.mapcheck.s_pixel_at", "{x}'s {kind} pixel at {at},{at2} {tail}", x=r.name or 'An undeclared region', kind=kind, at=at[0], at2=at[1], tail=f['tail']),
                    file=ck.rel(MARKER_LAYER[code]) if code in MARKER_LAYER
                    else "", tile=at,
                    fix="heights_black" if f.get("ambiguous") else "",
                    what=f"{kind}|{at[0]},{at[1]}")


@rule("marker.ground", "A marker on ground nothing can stand on", "fatal",
      "The TWCenter index: a settlement on sea or impassable land is the "
      "back-to-menu crash")
def _r_marker_ground(ck: Check) -> Iterable[Finding]:
    return _marker_rule(ck, "marker.ground")


@rule("marker.feature", "A marker on a river or a volcano", "fatal",
      "The arbiter's four fatal features under a settlement")
def _r_marker_feature(ck: Check) -> Iterable[Finding]:
    return _marker_rule(ck, "marker.feature")


@rule("marker.sea", "A marker on a sea tile", "fatal",
      "The height rule (TWMapReader): a tile is sea by its altitude, not by "
      "its ground type")
def _r_marker_sea(ck: Check) -> Iterable[Finding]:
    """A settlement or port on a tile the engine calls sea.

    Worth having as well as the ground-type rule, because the two read different
    layers and disagree exactly where it matters. Vanilla's two hits are both
    ports on perfectly good land ground standing on a pure-black altitude -
    Nottingham's and Ragusa's - and only this rule sees them.
    ``heights_black`` is the fix.
    """
    return _marker_rule(ck, "marker.sea")


@rule("port.inland", "Ports with no sea beside them", "fatal",
      "Mylae's check 6; a port with nothing to sail out of is a dead province")
def _r_port_inland(ck: Check) -> Iterable[Finding]:
    """A white pixel with no water beside it.

    Every port pixel on the layer, not only the ones a region owns, and that is
    the whole reason this rule exists separately from :func:`_r_orphan_markers`:
    the dock rule needs sea on one side to decide an owner at all, so an inland
    port is by construction a port nobody owns - and "nobody owns it" is the
    symptom while "there is no water" is the fault.
    """
    idx, sea = ck.index, ck.sea
    if idx is None or sea is None:
        return
    owner = {r.port: r.name for r in idx.regions if r.port}
    for x, y in idx.ports[:ROW_MAX]:
        if _has_sea_beside(ck.cm, sea, (x, y)):
            continue
        who = owner.get((x, y)) or "an undeclared region"
        yield Finding(
            "port.inland", "fatal",
            _i18n.msg("eng.mapcheck.the_port_pixel_at_has_no", "The port pixel at {x},{y} ({who}) has no sea tile on any of its four sides, so nothing can ever dock there and no province can be given the port.", x=x, y=y, who=who),
            file=MARKER_LAYER["port.inland"], tile=(x, y), what=f"{x},{y}")


# ---------------------------------------------------------------------------
# 4) colours no table names


def _unknown_colours(ck: Check, code: str, namer, label: str, rule_code: str,
                     severity: str) -> Iterable[Finding]:
    data = ck.px(code)
    if data is None:
        return
    img = ck.cm.tiles(code)
    got = _colours(img)
    if not got:
        ck.skip(LAYER_BY_CODE[code]["file"],
                "more than 65,536 distinct colours, which is a picture rather "
                "than a layer of values - not censused")
        return
    for count, rgb in sorted(got, key=lambda c: -c[0]):
        if namer(rgb) is not None:
            continue
        where = _find(data, ck.width, rgb, limit=1)
        yield Finding(
            rule_code, severity,
            _i18n.msgN("eng.mapcheck.rgb_is_on_tiles_of_file", count, "rgb({red}, {green}, {blue}) is on {count:,} tile of {file} and {label}. The engine reads it as whatever it happens to fall nearest to, which is not a decision anybody made.", "rgb({red}, {green}, {blue}) is on {count:,} tiles of {file} and {label}. The engine reads it as whatever it happens to fall nearest to, which is not a decision anybody made.", red=rgb[0], green=rgb[1], blue=rgb[2], file=LAYER_BY_CODE[code]['file'], label=label),
            file=ck.rel(LAYER_BY_CODE[code]['file']),
            tile=where[0] if where else None, count=count,
            what=f"{rgb[0]},{rgb[1]},{rgb[2]}")


@rule("feature.unknown", "Feature colours nothing names", "fatal",
      "16a found DaC's stray (1,1,1); the table is the arbiter's seven")
def _r_feature_colours(ck: Check) -> Iterable[Finding]:
    """A colour in ``map_features.tga`` that is none of the seven features.

    The headline finding of this phase. DaC ships a single ``(1,1,1)`` pixel
    here, one value away from the black that means "no feature", and no tool
    before this one says so - Geomod rounds to the nearest known colour, which
    is precisely how a pixel like that survives for years.
    """
    return _unknown_colours(ck, "features", mapvocab.feature_at,
                            "no feature in the table is that colour",
                            "feature.unknown", "fatal")


@rule("ground.unknown", "Ground colours nothing names", "fatal",
      "The sixteen ground types; Mylae's table and every mod's "
      "descr_aerial_map_ground_types.txt agree on them")
def _r_ground_colours(ck: Check) -> Iterable[Finding]:
    return _unknown_colours(ck, "ground_types", mapvocab.ground_at,
                            "no ground type is that colour",
                            "ground.unknown", "fatal")


@rule("climate.unknown", "Climate colours nothing declares", "fatal",
      "Descr_climates.txt, which every mod renames - so it is read, never "
      "hardcoded")
def _r_climate_colours(ck: Check) -> Iterable[Finding]:
    """Climate colours are the mod's own, so an absent file turns this off.

    This is the rule the "no evidence, no finding" ruling was written for. The
    game's ``descr_climates.txt`` is inside a ``.pack``; reading its absence as
    "all 11 colours are undeclared" would report the stock map as broken in
    55,755 tiles.
    """
    declared = mapvocab.climate_index(ck.mod)
    if not declared:
        ck.skip("descr_climates.txt",
                "no climate is declared on disk, so no colour in "
                "map_climates.tga can be called undeclared. Every mod renames "
                "its climates, so this table is never assumed.")
        return
    return _unknown_colours(ck, "climates", lambda rgb: declared.get(key(rgb)),
                            "descr_climates.txt declares no climate with it",
                            "climate.unknown", "fatal")


@rule("terrain.texture", "Tiles the terrain cannot be drawn on", "warn",
      "TWMapReader draws a texture it cannot find pink and reports it, rather "
      "than skipping the tile; 23a took the rule as it stands")
def _r_terrain_textures(ck: Check) -> Iterable[Finding]:
    """A tile the aerial-map terrain has no picture for, in either season.

    Three ways that happens and the module names all three: the file has no
    entry for this climate and ground type, the entry names a texture the
    folder does not hold, or it holds one that will not read. Each comes out
    :data:`~unittransfer.mapterrain.MISSING_RGB` on the terrain backdrop, so
    the finding and the pink are the same measurement rather than two.

    **Both seasons, merged** (23b), which is TWMapReader's rule: he gathers a
    tile's summer texture and its winter one before loading any of them, and a
    winter texture that is not on disk is missing whether or not winter is what
    is on the screen. The second season costs the index pass again and nothing
    else, because the layers are decoded once and kept.

    The plan is kept per map, so this is about forty milliseconds on a screen
    that has already drawn the terrain and about three hundred on one that has
    not - which is why it is a plan and not a composite: the picture is a
    second of work a season and no rule here needs it.

    A mod with no ``descr_aerial_map_ground_types.txt`` turns the rule off by
    name. The game's own copy is inside a ``.pack``, so a mod that changed
    nothing about its terrain does not ship one, and reading that as "every
    tile is undrawable" would report the stock map as 250,000 faults.
    """
    from . import mapterrain
    try:
        gaps = mapterrain.season_gaps(ck.mod, ck.cm, ck.campaign)
    except mapterrain.TerrainError as exc:
        ck.skip(mapterrain.AERIAL_REL, str(exc))
        return
    except (MapError, OSError) as exc:
        ck.skip(mapterrain.AERIAL_REL, str(exc))
        return
    for gap in gaps:
        what = gap["file"] or f"{gap['climate']}/{gap['ground']}"
        # which season, said only when it is not both - "in winter" is worth a
        # reader's attention and "in summer and winter" is noise on every row
        when = ("" if len(gap["seasons"]) == len(mapterrain.SEASONS)
                else f" This is the {gap['seasons'][0]} set only.")
        # the file somebody would go and fix, which is not always the aerial
        # one: a tile whose ground type is sea and whose height is land is a
        # quarrel between two layers and the texture table is a bystander
        if gap["file"]:
            where = f"{mapterrain.TEXTURE_DIR_REL}/{gap['file']}"
        elif gap["ground"] in mapterrain.SEA_GROUND:
            where = ck.rel(LAYER_BY_CODE["ground_types"]["file"])
        else:
            where = mapterrain.AERIAL_REL
        yield Finding(
            "terrain.texture", "warn",
            _i18n.msg("eng.mapcheck.the_tiles_are_drawn_rgb_on", "{why} The tiles are drawn rgb({x}) on the terrain backdrop rather than left out, so they can be found.{when}", why=gap['why'], x=', '.join(str(v) for v in mapterrain.MISSING_RGB), when=when),
            file=where, tile=tuple(gap["tile"]) if gap["tile"] else None,
            count=gap["tiles"], what=what)


# ---------------------------------------------------------------------------
# 5) rivers


@rule("river.diagonal", "Rivers joined only at a corner", "warn",
      "TWMapReader: the river mesh is built along cardinal steps")
def _r_river_diagonal(ck: Check) -> Iterable[Finding]:
    """A river tile whose only neighbour is diagonal.

    The engine walks a river cardinally. A tile that touches the rest of the
    network only at a corner is a river that stops there and starts again, and
    what the player sees is a gap. Vanilla has none of these; that zero is the
    baseline the rule was checked against.
    """
    riv = ck.rivers
    if not riv:
        return
    card = ((0, -1), (0, 1), (-1, 0), (1, 0))
    diag = ((-1, -1), (1, -1), (-1, 1), (1, 1))
    n = 0
    for x, y in sorted(riv):
        if any((x + dx, y + dy) in riv for dx, dy in card):
            continue
        if not any((x + dx, y + dy) in riv for dx, dy in diag):
            continue                       # an isolated tile, the rule below
        n += 1
        if n > ROW_MAX:
            continue
        yield Finding(
            "river.diagonal", "warn",
            _i18n.msg("eng.mapcheck.the_river_tile_at_touches_the", "The river tile at {x},{y} touches the rest of the river only at a corner. The engine steps a river north, south, east and west, so the water stops here and starts again on the far side.", x=x, y=y),
            file=ck.rel("map_features.tga"), tile=(x, y), what=f"{x},{y}",
            fix="river_repair")


@rule("river.isolated", "A river tile on its own", "warn",
      "Mylae's check 7; vanilla ships exactly one, at image (175,14)")
def _r_river_isolated(ck: Check) -> Iterable[Finding]:
    riv = ck.rivers
    if not riv:
        return
    around = ((0, -1), (0, 1), (-1, 0), (1, 0),
              (-1, -1), (1, -1), (-1, 1), (1, 1))
    for x, y in sorted(riv):
        if any((x + dx, y + dy) in riv for dx, dy in around):
            continue
        yield Finding(
            "river.isolated", "warn",
            _i18n.msg("eng.mapcheck.the_river_tile_at_touches_no", "The river tile at {x},{y} touches no other river tile at all. One tile of water with no course through it.", x=x, y=y),
            file=ck.rel("map_features.tga"), tile=(x, y), what=f"{x},{y}",
            fix="river_repair")


@rule("river.rejoin", "A river that splits and rejoins", "warn",
      "TWMapReader: the river mesh is a tree, and a loop has no mouth")
def _r_river_rejoin(ck: Check) -> Iterable[Finding]:
    """A cycle in the river network, found as the edge that closes it.

    Not "a tile with three neighbours" - vanilla has 26 of those and every one
    is an ordinary tributary joining the trunk. A rejoin is a *loop*: follow the
    water and come back to where you started. That is one union-find pass over
    the four-connected river graph, and the edge that finds both ends already
    joined is the edge that closes the loop. Vanilla has none.
    """
    riv = ck.rivers
    if not riv:
        return
    parent: Dict[Tuple[int, int], Tuple[int, int]] = {p: p for p in riv}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    n = 0
    for p in sorted(riv):
        for dx, dy in ((1, 0), (0, 1)):
            q = (p[0] + dx, p[1] + dy)
            if q not in riv:
                continue
            ra, rb = find(p), find(q)
            if ra != rb:
                parent[ra] = rb
                continue
            n += 1
            if n > ROW_MAX:
                continue
            yield Finding(
                "river.rejoin", "warn",
                _i18n.msg("eng.mapcheck.the_river_closes_a_loop_at", "The river closes a loop at {p},{p2}: the water leaves here and comes back to the same tile. A river the engine can build is a tree, and a loop has no mouth.", p=p[0], p2=p[1]),
                file=ck.rel("map_features.tga"), tile=p,
                what=f"{p[0]},{p[1]}|{q[0]},{q[1]}", fix="river_repair")


@rule("river.fourway", "A river crossing four ways", "warn",
      "Mylae's check 3; the engine steps a river mesh north, south, east, west")
def _r_river_fourway(ck: Check) -> Iterable[Finding]:
    """A river tile with river on all four sides.

    Not the same question as :func:`_r_river_rejoin`, and neither one implies
    the other: a plus of five tiles is a four-way crossing with no cycle in it,
    and a 2x2 block is a cycle with no tile that has four neighbours. The
    engine builds one course through a tile, so a tile the water arrives at
    from four directions has no course it can build.

    Zero on all five maps installed here, vanilla included. This is a rule for
    a map being drawn, not a fault anything ships.
    """
    riv = ck.rivers
    if not riv:
        return
    card = ((0, -1), (0, 1), (-1, 0), (1, 0))
    n = 0
    for x, y in sorted(riv):
        if sum(1 for dx, dy in card if (x + dx, y + dy) in riv) < 4:
            continue
        n += 1
        if n > ROW_MAX:
            continue
        yield Finding(
            "river.fourway", "warn",
            _i18n.msg("eng.mapcheck.the_river_tile_at_has_river", "The river tile at {x},{y} has river on all four sides. The engine steps one course through a tile, so water arriving from north, south, east and west at once has no course to take.", x=x, y=y),
            file=ck.rel("map_features.tga"), tile=(x, y), what=f"{x},{y}")


@rule("river.no_source", "A river that starts nowhere", "warn",
      "Mylae's check 5; a course the engine can build begins at a white source")
def _r_river_no_source(ck: Check) -> Iterable[Finding]:
    """A four-connected river component with no source pixel anywhere on it.

    The component and not the tile, which is the whole of the rule: a course
    of forty tiles needs **one** white pixel somewhere along it, and asking the
    question per tile would report all forty. :func:`_r_river_isolated` is the
    other half and a different question - it is a source, or any river tile,
    touching nothing at all.

    Measured over Divide and Conquer's 95 components, Third Age Reforged's 86,
    vanilla_kingdoms_uncompromised's 73 and vanilla's own 46: every one of them
    has a source. Another rule for a map being drawn.
    """
    riv = ck.rivers
    data = ck.px("features")
    if not riv or not data:
        return
    f = mapvocab.feature("river_source")
    src = set(_find(data, ck.width, f["rgb"])) if f else set()
    card = ((0, -1), (0, 1), (-1, 0), (1, 0))

    seen: Set[Tuple[int, int]] = set()
    n = 0
    for start in sorted(riv):
        if start in seen:
            continue
        stack, comp = [start], []
        seen.add(start)
        while stack:                       # iterative: a trunk can be long
            p = stack.pop()
            comp.append(p)
            for dx, dy in card:
                q = (p[0] + dx, p[1] + dy)
                if q in riv and q not in seen:
                    seen.add(q)
                    stack.append(q)
        if any(p in src for p in comp):
            continue
        n += 1
        if n > ROW_MAX:
            continue
        yield Finding(
            "river.no_source", "warn",
            _i18n.msg("eng.mapcheck.the_river_running_through_has_no", "The river running through {start},{start2} has no source pixel anywhere along its {comp_n:,} tile(s). A course the engine can build starts at one white tile and runs to its mouth.", start=start[0], start2=start[1], comp_n=len(comp)),
            file=ck.rel("map_features.tga"), tile=start,
            count=len(comp), what=f"{start[0]},{start[1]}", fix="river_repair")


#: A land bridge is a run of touching green pixels, end to end over the water.
#: Three is the least that is one; M2EX takes no more than this many.
BRIDGE_MIN, BRIDGE_MAX = 3, 256


@rule("feature.land_bridge", "A land bridge the game leaves out", "warn",
      "measured on M2EX: its log names each group of green pixels it passes over")
def _r_land_bridge(ck: Check) -> Iterable[Finding]:
    """Green pixels of ``map_features.tga`` that make no crossing.

    Touching pixels, corners too, are one group. Under three there is no tile
    between two ends, in either game. M2EX draws bends and long ones where the
    original game takes three in a line, and leaves out a group of more than
    256 and a crossing that runs along the map's own edge.
    """
    data = ck.px("features")
    f = mapvocab.feature("land_bridge")
    if not data or not f:
        return
    w, h = ck.width, ck.height
    want = bytes(f["rgb"])
    green: Set[Tuple[int, int]] = set()
    at = data.find(want)
    while at >= 0:
        if at % 3 == 0:
            green.add((at // 3 % w, at // 3 // w))
        at = data.find(want, at + 1)
    around = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    m2ex = bool(getattr(ck.mod, "m2ex", False))
    left = set(green)
    for start in sorted(green, key=lambda p: (p[1], p[0])):
        if start not in left:
            continue
        left.discard(start)
        group = [start]
        for x, y in group:                      # grows as it is walked
            for dx, dy in around:
                q = (x + dx, y + dy)
                if q in left:
                    left.discard(q)
                    group.append(q)
        n = len(group)
        said = ""
        if n < BRIDGE_MIN:
            said = _i18n.msgN(
                "eng.mapcheck.land_bridge_short", n,
                "The land bridge at {x},{y} is {count} pixel. A crossing needs {least} touching green pixels at least: "
                "one on each shore and one between them, so the game leaves this one out.",
                "The land bridge at {x},{y} is {count} pixels. A crossing needs {least} touching green pixels at least: "
                "one on each shore and one between them, so the game leaves this one out.",
                x=start[0], y=start[1], least=BRIDGE_MIN)
        elif m2ex and n > BRIDGE_MAX:
            said = _i18n.msg(
                "eng.mapcheck.land_bridge_long",
                "The land bridge at {x},{y} is {n:,} touching green pixels, and M2EX leaves out one of more than {most}.",
                x=start[0], y=start[1], n=n, most=BRIDGE_MAX)
        elif m2ex:
            # a crossing's ends may stand on the edge; what is between them may not
            hit = next(((x, y) for x, y in group if (x in (0, w - 1) or y in (0, h - 1))
                        and sum((x + dx, y + dy) in green for dx, dy in around) > 1), None)
            if hit:
                said = _i18n.msg(
                    "eng.mapcheck.land_bridge_edge",
                    "The land bridge at {x},{y} runs along the map's edge, where M2EX leaves it out. "
                    "Move it a tile in.", x=hit[0], y=hit[1])
                start = hit
        if said:
            yield Finding("feature.land_bridge", "warn", said, file=ck.rel("map_features.tga"),
                          tile=start, count=n, what=f"{start[0]},{start[1]}")


@rule("feature.ford_in_sea", "A ford standing in open water", "warn",
      "920841a, corrected: a river may run into the sea, a ford may not sit in it")
def _r_ford_in_sea(ck: Check) -> Iterable[Finding]:
    """A river crossing whose own altitude is sea and whose four neighbours are.

    **This one is ours rather than upstream's, and the difference is the bug he
    fixed.** His old check called any river on a sea height wrong, which a
    river running into the sea is not; ``920841a`` narrowed it to the ford. We
    already have the right model a level down - :func:`mapvocab.is_sea_height`
    says a tile whose feature is a river crossing is never sea, whatever its
    height says - but :func:`campmap.sea_mask` applies that exclusion to
    **every** cyan pixel unconditionally. That is correct at a coastline, where
    the ford is the crossing point, and wrong in open water, where it turns a
    tile of ocean into land and nothing anywhere reports it.

    **Both halves are needed and neither is enough.** The tile's own height has
    to read sea, or there is no hole: a ford on a land tile is a ford, however
    much water is around it. And the four neighbours have to be sea, or this
    fires on every legitimate coastal crossing on the map - which is the whole
    reason the rule exists rather than reusing ``is_sea_height`` directly. They
    also have to be on the grid: a ford against the edge of the map is a
    different question and this one does not answer it.

    Zero on all five maps installed here, vanilla included.
    """
    data = ck.px("features")
    high = ck.px("heights")
    f = mapvocab.feature("river_crossing")
    if not data or not high or not f or ck.sea is None:
        return
    card = ((0, -1), (0, 1), (-1, 0), (1, 0))

    def height_says_sea(x: int, y: int) -> bool:
        i = (y * ck.width + x) * 3
        return mapvocab.is_sea_height((high[i], high[i + 1], high[i + 2]))

    n = 0
    for x, y in _find(data, ck.width, f["rgb"]):
        around = [(x + dx, y + dy) for dx, dy in card]
        if not all(ck.in_grid(*q) for q in around):
            continue
        if not height_says_sea(x, y):
            continue                       # a ford on land is simply a ford
        if not all(ck.is_sea(*q) for q in around):
            continue                       # a coastline crossing, which is right
        n += 1
        if n > ROW_MAX:
            continue
        yield Finding(
            "feature.ford_in_sea", "warn",
            _i18n.msg("eng.mapcheck.the_river_crossing_at_has_sea", "The river crossing at {x},{y} has sea on all four sides and an altitude that reads sea itself. A ford is where a course is crossed on foot, so one in open water crosses nothing - and because a crossing is never sea whatever its height says, this tile is a hole of land in the ocean that nothing else reports.", x=x, y=y),
            file=ck.rel("map_features.tga"), tile=(x, y), fix="ford_none",
            what=f"{x},{y}")


#: How far, in grey levels of ``map_heights.tga``, a river crossing may sit
#: from the average of the land around it. Measured, not given: on the two maps
#: installed here the middle crossing is 1.5 off, 95 in 100 are under 11, and
#: then there is a gap to the handful between 15 and 33 - the mountain passes.
CROSSING_LIMIT = 15

#: The battle map's reach around a crossing, in tiles each way: a 5x5 block.
_CROSSING_REACH = 2


def _land_heights(img: Image.Image) -> bytes:
    """``map_heights.tga`` as one byte per corner: its height, 0 for sea.

    The same reading as :func:`mapvocab.is_sea_height` - grey is land, and
    anything not grey, or pure black, is water - for the whole layer at once in
    Pillow's C, because the rule reads 121 corners around each crossing.
    """
    r, g, b = img.convert("RGB").split()
    flat = ImageChops.lighter(ImageChops.difference(r, g),
                              ImageChops.difference(g, b))
    grey = flat.point([255 if v == 0 else 0 for v in range(256)])
    return ImageChops.multiply(r, grey).tobytes()


def crossing_offset(land: bytes, size: Tuple[int, int], x: int, y: int
                    ) -> Optional[Tuple[int, float]]:
    """``(height, average around it)`` for the crossing on tile ``x, y``.

    A battle builds its ground out of the campaign heights of the 5x5 tiles
    around it, and a crossing's bridge is placed against that ground. The
    corners of those 25 tiles are the 11x11 pixels of ``map_heights.tga``
    around the tile's own centre pixel; sea corners are left out, since a
    bridge joins land. ``land`` is :func:`_land_heights`. None when the
    crossing's own corner is sea.
    """
    vw, vh = size
    h = land[(2 * y + 1) * vw + 2 * x + 1]
    if not h:
        return None
    x0 = max(0, 2 * x - 2 * _CROSSING_REACH)
    x1 = min(vw, 2 * x + 2 * _CROSSING_REACH + 3)
    total = count = 0
    for vy in range(max(0, 2 * y - 2 * _CROSSING_REACH),
                    min(vh, 2 * y + 2 * _CROSSING_REACH + 3)):
        row = land[vy * vw + x0:vy * vw + x1]
        total += sum(row)
        count += len(row) - row.count(0)
    return h, total / count


@rule("feature.crossing_uneven", "A river crossing on uneven ground", "warn",
      "A modder's report: the battle map averages the 5x5 tiles around a "
      "bridge, so a crossing under a mountain gets a bridge in mid-air")
def _r_crossing_uneven(ck: Check) -> Iterable[Finding]:
    """A crossing well below, or above, the ground a battle there is built on.

    Reported by a modder who fixes these by hand: the battle map is the average
    of the 5x5 tiles around the fight, so a bridge at height 0 beside a
    mountain at 100 is set against ground at 50, and neither bank meets it.
    The campaign map shows nothing wrong at all.
    """
    data = ck.px("features")
    f = mapvocab.feature("river_crossing")
    if not data or not f:
        return
    try:
        img = ck.cm.layer("heights")
    except MapError:
        return
    land = _land_heights(img)
    n = 0
    for x, y in _find(data, ck.width, f["rgb"]):
        got = crossing_offset(land, img.size, x, y)
        if got is None:
            continue
        h, mean = got
        if abs(mean - h) <= CROSSING_LIMIT:
            continue
        n += 1
        if n > ROW_MAX:
            continue
        side = "above" if mean > h else "below"
        yield Finding(
            "feature.crossing_uneven", "warn",
            _i18n.msg("eng.mapcheck.the_river_crossing_at_is_at", "The river crossing at {x},{y} is at height {h}, and the land in the 5x5 tiles around it averages {mean:.0f}, {x2:.0f} {side} it. A battle here is built on that average, so the bridge does not meet its banks and the battle map can be unplayable. Smooth levels the ground around the crossing and eases it back into the hills.", x=x, y=y, h=h, mean=mean, x2=abs(mean - h), side=side),
            file=ck.rel("map_heights.tga"), tile=(x, y),
            fix="crossing_smooth", what=f"{x},{y}")


def smooth_crossing(px, land: bytearray, size: Tuple[int, int], x: int, y: int
                    ) -> int:
    """Level the ground around one crossing until the rule is satisfied.

    Every land corner is pulled toward the crossing's own height by how close
    it is: fully inside a flat core of ``r`` corners, not at all from ``r + 4``
    out, and in a straight line between. The core grows a corner at a time
    until the 5x5 average is within half the limit, so a slight fault moves a
    little ground and a mountain pass moves more, and the hills beyond keep
    their shape. The crossing's height never moves - it is where the river is.
    Sea corners are left alone, and land never goes below 1, which would read
    as sea. ``land`` is :func:`_land_heights`, kept in step with ``px``.
    Returns how many pixels changed.
    """
    vw, vh = size
    got = crossing_offset(land, size, x, y)
    if got is None:
        return 0
    h = got[0]
    cx, cy = 2 * x + 1, 2 * y + 1
    was: Dict[Tuple[int, int], int] = {}
    for r in range(1, 4 * _CROSSING_REACH + 3):
        reach = r + 4
        for vy in range(max(0, cy - reach), min(vh, cy + reach + 1)):
            for vx in range(max(0, cx - reach), min(vw, cx + reach + 1)):
                old = was.get((vx, vy))
                if old is None:
                    old = land[vy * vw + vx]
                    if not old:
                        continue
                    was[(vx, vy)] = old
                d = max(abs(vx - cx), abs(vy - cy))
                t = min(1.0, max(0.0, (d - r) / (reach - r)))
                v = max(1, round(h + (old - h) * t))
                px[vx, vy] = (v, v, v)
                land[vy * vw + vx] = v
        _, mean = crossing_offset(land, size, x, y)
        if abs(mean - h) <= CROSSING_LIMIT / 2:
            break
    return sum(1 for (vx, vy), old in was.items() if px[vx, vy][0] != old)


# ---------------------------------------------------------------------------
# 6) heights - the ambiguous altitude, and Geomod's fix for it


def _ambiguous_tiles(ck: Check) -> List[Tuple[int, int]]:
    """Land tiles whose altitude pixel is pure black.

    ``is_sea_height`` reads black as sea because the engine does, and the
    ground-type layer is the independent witness that says the tile is land.
    Where the two disagree the altitude is the one that is wrong, because a
    coastline painted in a tool that wrote 0 for "no data" is how they get
    there in the first place.
    """
    heights, ground = ck.px("heights"), ck.px("ground_types")
    if heights is None or ground is None:
        return []
    out = []
    for at in _find(heights, ck.width, (0, 0, 0)):
        g = mapvocab.ground_at(_at(ground, ck.width, *at))
        if g is not None and g["code"] not in mapvocab.SEA_GROUND:
            out.append(at)
    return out


@rule("height.ambiguous", "Ambiguous altitudes", "warn",
      "Geomod's debugger action, and vanilla's Ragusa port is one of them")
def _r_height_black(ck: Check) -> Iterable[Finding]:
    """Pure black on ``map_heights.tga`` where the ground says land.

    Black is the one altitude the engine cannot read: ``is_sea_height`` calls a
    pixel sea if it is not greyscale **or** if it is black, so ``(0,0,0)`` is
    both a valid grey and the sea case. A tile like that is land in every layer
    but the one the engine believes.

    Vanilla has 55, and two of them have a port standing on them - which is
    what the ``marker.sea`` rule reports as fatal, and what this one offers to
    fix. Geomod's action is the fix: ``(1,1,1)``, one step off black, land
    beyond argument, and no visible change to the picture.
    """
    tiles = _ambiguous_tiles(ck)
    if not tiles:
        return
    for i, at in enumerate(tiles):
        if i >= ROW_MAX:
            break
        yield Finding(
            "height.ambiguous", "warn",
            _i18n.msg("eng.mapcheck.the_tile_at_is_land_in", "The tile at {at},{at2} is land in map_ground_types.tga and pure black in map_heights.tga, which the engine reads as sea.", at=at[0], at2=at[1]),
            file=ck.rel("map_heights.tga"), tile=at, fix="heights_black",
            what=f"{at[0]},{at[1]}")
    if len(tiles) > ROW_MAX:
        yield Finding(
            "height.ambiguous", "warn",
            _i18n.msg("eng.mapcheck.another_x_tiles_carry_the_same", "Another {x:,} tiles carry the same pure-black altitude on land.", x=len(tiles) - ROW_MAX),
            file=ck.rel("map_heights.tga"), tile=tiles[ROW_MAX],
            fix="heights_black", count=len(tiles) - ROW_MAX, what="rest")


# ---------------------------------------------------------------------------
# 7) descr_strat.txt


@rule("strat.parse", "Lines descr_strat.txt does not read as anything", "warn",
      "16b: DaC has nine, and every one is a real defect in the mod")
def _r_strat_parse(ck: Check) -> Iterable[Finding]:
    if ck.strat is None:
        return
    for i, (line, kind, message) in enumerate(ck.strat.problems):
        if i >= ROW_MAX:
            break
        yield Finding("strat.parse", "warn", message,
                      file=ck.strat_rel, line=line + 1,
                      what=f"{kind}|{message[:70]}")


@rule("strat.faction_after_diplomacy", "A faction block after the diplomacy "
      "section", "fatal",
      "The file's own order: every faction block precedes faction_standings")
def _r_faction_order(ck: Check) -> Iterable[Finding]:
    if ck.strat is None:
        return
    dip = [n for n in ck.strat.nodes
           if n.kind in ("faction_standings", "faction_relationships")]
    if not dip:
        return
    first = min(n.start for n in dip)
    for n in ck.strat.of_kind("faction"):
        if n.start <= first:
            continue
        yield Finding(
            "strat.faction_after_diplomacy", "fatal",
            _i18n.msg("eng.mapcheck.the_faction_block_for_starts_on", "The faction block for {name} starts on line {x}, after the diplomacy section opens on line {x2}. The engine has stopped reading faction blocks by then, so this faction has no settlements, no characters and no army.", name=n.name, x=n.start + 1, x2=first + 1),
            file=ck.strat_rel, line=n.start + 1, what=n.name)


def _diplomacy(ck: Check, code: str) -> Iterable[Finding]:
    """One code's share of :func:`diplocheck.check`, run once per Check."""
    from . import diplocheck, factions as facfile, modflags
    if ck.strat is None:
        return
    got = getattr(ck, "_diplomacy_issues", None)
    if got is None:
        try:
            rf = facfile.parse_file(facfile.path_for(ck.mod))
            known = {r.name.split(",")[0].strip().lower() for r in rf.records} or None
        except (OSError, ValueError):
            known = None    # the names go unchecked, as an empty vocab does
        got = diplocheck.check(ck.strat, known, modflags.is_m2ex(ck.mod),
                               diplocheck.clients_enabled(ck.mod))
        ck._diplomacy_issues = got
    for i in got:
        if i.code == code:
            yield Finding(code, i.severity, i.message, file=ck.strat_rel,
                          line=i.line, what=i.what)


_MYLAE_DIPLO = "Mylae's validateCampaignDiplomacy and diplomacyRelationRules"


@rule("strat.diplomacy_faction", "A diplomacy line naming a faction the game "
      "does not know", "warn", _MYLAE_DIPLO + ", asked of descr_sm_factions.txt")
def _r_diplomacy_faction(ck: Check) -> Iterable[Finding]:
    return _diplomacy(ck, "strat.diplomacy_faction")


@rule("strat.diplomacy_word", "A relation the game cannot read", "fatal",
      "descr_strat.txt reads allied_to and at_war_with; M2EX adds "
      "protectorate_of and client_of")
def _r_diplomacy_word(ck: Check) -> Iterable[Finding]:
    return _diplomacy(ck, "strat.diplomacy_word")


@rule("strat.diplomacy_contradiction", "Diplomacy that says two things at once",
      "warn", _MYLAE_DIPLO)
def _r_diplomacy_contradiction(ck: Check) -> Iterable[Finding]:
    return _diplomacy(ck, "strat.diplomacy_contradiction")


@rule("strat.standing_range", "A standing outside -1 to 1", "warn", _MYLAE_DIPLO)
def _r_standing_range(ck: Check) -> Iterable[Finding]:
    return _diplomacy(ck, "strat.standing_range")


@rule("strat.subject_chain", "A protectorate or client M2EX cannot have",
      "warn", "Mylae's diplomacyRelationRules and clientStateRules")
def _r_subject_chain(ck: Check) -> Iterable[Finding]:
    return _diplomacy(ck, "strat.subject_chain")


def _resource_rows(ck: Check) -> List[Tuple[campstrat.Node, int, int]]:
    """``(node, x, image_y)`` for every resource line that has coordinates."""
    if ck.strat is None:
        return []
    out = []
    for n in ck.strat.of_kind("resource"):
        x, y = n.get("x"), n.get("y")
        if isinstance(x, int) and isinstance(y, int):
            out.append((n, x, ck.cm.terrain.image_y(y)))
    return out


def position_faults(cm: CampaignMap, x: int, gy: int,
                    sea: Optional[bytes] = None) -> List[dict]:
    """What is wrong with the tile a resource, an event or a disaster is on.

    **The one copy of Geomod's two position checks.** The validator asks it of
    every resource and every 18b position in the file; :mod:`stratobj` asks it
    of the one resource a save is about to write. Off the grid is fatal and sea
    is a warning. Each entry is ``{code, fatal, tail, near}``: the tail is the
    clause after "`timber` is", and ``near`` is D10's answer for a sea tile -
    the nearest land, in game coordinates - or None when there is none within
    :data:`mapsnap.RADIUS`.
    """
    from . import mapsnap
    w, h = cm.terrain.width, cm.terrain.height
    iy = cm.terrain.image_y(gy)
    if not (0 <= x < w and 0 <= iy < h):
        return [{"code": "off", "fatal": True, "near": None,
                 "tail": _i18n.msg("eng.mapcheck.tail_off_the_map", "at {x},{y}, which is off a {w}x{h} map altogether.", x=x, y=gy, w=w, h=h)}]
    try:
        sea = cm.sea if sea is None else sea
    except MapError:
        return []
    if not sea[iy * w + x]:
        return []
    at = mapsnap.nearest(w, h, x, iy, lambda tx, ty: not sea[ty * w + tx])
    near = cm.game_xy(*at) if at is not None else None
    return [{"code": "sea", "fatal": False, "near": near,
             "tail": _i18n.msg("eng.mapcheck.tail_on_a_sea_tile", "at {x},{y}, on a tile the engine reads as sea.", x=x, y=gy)}]


def _land_clause(f: dict, start: Tuple[int, int]) -> str:
    """D10's clause for a sea finding: where the nearest land is."""
    from . import mapsnap
    if f["code"] != "sea":
        return ""
    return mapsnap.sentence(f["near"], start, noun="land")


@rule("strat.resource_position", "A resource off the map or in the sea", "warn",
      "Geomod's debugger action: invalid positions")
def _r_resource_position(ck: Check) -> Iterable[Finding]:
    """A resource nobody can ever trade.

    Vanilla has one - a ``timber`` at game 199,57 sitting on a sea tile - which
    is exactly the sort of finding the baseline exists for: it is real, it is
    somebody else's, and refusing to save a mod until it is gone would be
    absurd. :func:`position_faults` decides; this reports.
    """
    sea = ck.sea
    for n, x, iy in _resource_rows(ck):
        gy = ck.cm.terrain.game_y(iy)
        for f in position_faults(ck.cm, x, gy, sea):
            off = f["code"] == "off"
            yield Finding(
                "strat.resource_position", "fatal" if f["fatal"] else "warn",
                _i18n.msg("eng.mapcheck.resource_is_tail", "`{name}` is {tail}", name=n.name, tail=f['tail'])
                if off else
                _i18n.msg("eng.mapcheck.resource_is_tail_unreachable", "`{name}` is {tail} Nothing on land can reach it.{land}", name=n.name, tail=f['tail'], land=_land_clause(f, (x, gy))),
                file=ck.strat_rel, line=n.start + 1,
                tile=None if off else (x, iy), fix="resource_position",
                move=f["near"] if f["code"] == "sea" else None,
                what=f"{n.name.lower()}|{x},{gy}|{f['code']}")


@rule("strat.settlement_region", "A settlement in a region nobody declares",
      "fatal", "Descr_regions.txt is the region vocabulary for the campaign")
def _r_settlement_region(ck: Check) -> Iterable[Finding]:
    if ck.strat is None:
        return
    known = {r.name.lower() for r in ck.cm.regions.records}
    for n in ck.strat.of_kind("settlement"):
        reg = str(n.get("region") or "")
        if not reg:
            yield Finding(
                "strat.settlement_region", "fatal",
                _i18n.msg("eng.mapcheck.the_settlement_block_opening_on_line", "The settlement block opening on line {x} names no region at all.", x=n.start + 1),
                file=ck.strat_rel, line=n.start + 1, what=f"line|{n.start}")
        elif reg.lower() not in known:
            yield Finding(
                "strat.settlement_region", "fatal",
                _i18n.msg("eng.mapcheck.a_settlement_is_placed_in_and", "a settlement is placed in `{reg}`, and descr_regions.txt declares no region with that name.", reg=reg),
                file=ck.strat_rel, line=n.field_lines.get("region", n.start) + 1,
                what=reg)


@rule("strat.region_unowned", "A region no settlement block claims", "note",
      "Vanilla ships one - Durazzo_Province - so it is a note, not a fault")
def _r_region_unowned(ck: Check) -> Iterable[Finding]:
    if ck.strat is None:
        return
    owned = {str(n.get("region") or "").lower()
             for n in ck.strat.of_kind("settlement")}
    for rec in ck.cm.regions.records:
        if rec.wasteland or rec.name.lower() in owned:
            continue
        yield Finding(
            "strat.region_unowned", "note",
            _i18n.msg("eng.mapcheck.is_declared_with_a_settlement_and", "{name} is declared with a settlement ({settlement}) and no faction's settlement block in {campaign} claims it, so nobody starts there.", name=rec.name, settlement=rec.settlement, campaign=ck.campaign),
            file=ck.strat_rel, what=rec.name)


@rule("strat.port_building", "A port building where there is no port pixel",
      "fatal", "Mylae's check 8; the building has nowhere to be built")
def _r_port_building(ck: Check) -> Iterable[Finding]:
    idx = ck.index
    if ck.strat is None or idx is None:
        return
    with_pixel = {r.name.lower() for r in idx.regions if r.port and r.record}
    for n in ck.strat.of_kind("settlement"):
        reg = str(n.get("region") or "")
        if not reg or reg.lower() in with_pixel:
            continue
        ports = [b for b in ck.strat.children_of(n, "building")
                 if "port" in (b.name or "").lower()]
        if not ports:
            continue
        yield Finding(
            "strat.port_building", "fatal",
            _i18n.msg("eng.mapcheck.starts_with_a_and_map_regions", "{reg} starts with a `{name}` and map_regions.tga has no white port pixel anywhere in it. The building has nowhere to stand.", reg=reg, name=ports[0].name),
            file=ck.strat_rel, line=ports[0].start + 1, what=reg)


# ---------------------------------------------------------------------------
# 8) localisation


@rule("loc.missing", "Names the player never sees", "warn",
      "The region and settlement name file; absent means unchecked, never "
      "missing")
def _r_localisation(ck: Check) -> Iterable[Finding]:
    """Region and settlement keys with no line in the names file.

    Off entirely when the file is not on disk. Vanilla keeps it inside a
    ``.pack``, so the choice here is between reporting 224 missing keys against
    the stock game and saying "there is nothing to check against" - and only one
    of those is true.
    """
    if not ck.names:
        ck.skip(campmap.REGION_NAMES_REL,
                "The region and settlement name file is not on disk, so no "
                "name can be called missing from it. Most mods ship it; the "
                "stock game keeps it inside a .pack.")
        return
    n = 0
    for rec in ck.cm.regions.records:
        for value, what in ((rec.name, "region"),
                            (rec.settlement, "settlement")):
            if not value or value in ck.names:
                continue
            n += 1
            if n > ROW_MAX:
                continue
            yield Finding(
                "loc.missing", "warn",
                _i18n.msg("eng.mapcheck.the_has_no_line_in_so", "The {what} `{value}` has no line in {name}, so the player reads the code name on the campaign map.", what=what, value=value, name=Path(campmap.REGION_NAMES_REL).name),
                file=campmap.REGION_NAMES_REL,
                line=(rec.name_line if what == "region"
                      else rec.settlement_line) + 1,
                what=f"{what}|{value}")


# ---------------------------------------------------------------------------
# 18b) the two files that put something on a tile without a character on it


def _event_blocks(ck: "Check") -> List[Tuple[str, str, object]]:
    """``(file, label, block)`` for every block in the two 18b files.

    Both files are read here rather than in :class:`Check`'s constructor,
    because both are optional and neither is read by any other rule: a mod with
    no ``descr_disasters.txt`` is the normal case - both installed mods ship an
    empty one - and a rule that cannot run has to be silent rather than absent.
    """
    from . import campevents
    out: List[Tuple[str, str, object]] = []
    try:
        bf, _ = campevents.read_events(ck.mod, ck.campaign)
        rel = f"{campstrat.CAMPAIGN_DIR_REL}/{ck.campaign}/{campevents.EVENTS_NAME}"
        out += [(rel, b.name or b.kind, b) for b in bf.blocks]
    except (campevents.CampEventError, OSError, ValueError):
        pass
    try:
        df, _ = campevents.read_disasters(ck.mod)
        out += [(campevents.DISASTERS_REL, b.kind, b) for b in df.blocks]
    except (campevents.CampEventError, OSError, ValueError):
        pass
    return out


@rule("event.position", "An event or disaster placed off the map or in the sea",
      "warn", "descr_events.txt's own header: a volcano fires at the position "
              "specified, a plague in the settlements at them")
def _r_event_position(ck: Check) -> Iterable[Finding]:
    """The rule 18b was told to teach this validator.

    The resource rule's shape exactly - off the grid is fatal, sea is a warning
    - because it is the same fault about the same kind of number, and a second
    wording for it would only make the two harder to compare. What is different
    is that these two files are optional and usually empty, so this yields
    nothing at all far more often than it yields anything.
    """
    sea = ck.sea
    for rel, label, b in _event_blocks(ck):
        for p in b.positions:
            for f in position_faults(ck.cm, p.x, p.y, sea):
                off = f["code"] == "off"
                yield Finding(
                    "event.position", "fatal" if f["fatal"] else "warn",
                    _i18n.msg("eng.mapcheck.label_is_placed_tail", "`{label}` is placed {tail}", label=label, tail=f['tail'])
                    if off else
                    _i18n.msg("eng.mapcheck.label_is_placed_tail_unreached", "`{label}` is placed {tail} A settlement event there reaches nobody.{land}", label=label, tail=f['tail'], land=_land_clause(f, (p.x, p.y))),
                    file=rel, line=p.line + 1,
                    tile=None if off else (p.x, ck.cm.terrain.image_y(p.y)),
                    what=f"{label.lower()}|{p.x},{p.y}|{f['code']}")


# ---------------------------------------------------------------------------
# 32c) the mercenary pools
#
# Six rules over descr_mercenaries.txt, every one of them a warning: the file
# is somebody else's mod with somebody else's faults in it, Fellowship alone
# names 28 units its EDU does not have, and a validator that blocks on
# inherited faults is one nobody opens twice. The baseline is what quietens
# them, the same as every other rule here.
#
# Only one has a repair, and it is not an auto-fix: which of two pools a
# province should stay in is a choice, so the Mercenaries panel offers both
# and the move goes through mercpools' own `region_move`. The rest name the
# line, and the line is what the Raw text screen opens.


def _merc_file(ck: Check):
    """``(file, rel)`` for this campaign's pools, or ``(None, rel)``."""
    from . import mercpools
    rel = f"{campstrat.CAMPAIGN_DIR_REL}/{ck.campaign}/{mercpools.MERCS_NAME}"
    if not hasattr(ck, "_mercs"):
        try:
            ck._mercs = mercpools.read(ck.mod, ck.campaign)[0]
        except (mercpools.MercError, OSError, ValueError):
            ck._mercs = None
    return ck._mercs, rel


def _merc_lines(ck: Check):
    mf, rel = _merc_file(ck)
    if mf is None:
        return
    for p in mf.pools:
        for u in p.units:
            yield rel, p, u


@rule("merc.unit_unknown", "A mercenary naming no unit in the EDU", "warn",
      "Phase 32 measurement: the engine looks the name up in "
      "export_descr_unit.txt and a line whose unit is not there sells nothing")
def _r_merc_unit_unknown(ck: Check) -> Iterable[Finding]:
    lines = list(_merc_lines(ck))
    if not lines:
        return
    try:
        types = {u.type for u in ck.mod.edu.units}
    except (OSError, AttributeError, ValueError) as exc:
        ck.skip("export_descr_unit.txt", f"the EDU could not be read ({exc}), so "
                                         "no mercenary's unit is checked")
        return
    for rel, p, u in lines:
        if u.name and u.name not in types:
            yield Finding(
                "merc.unit_unknown", "warn",
                _i18n.msg("eng.mapcheck.pool_sells_which_is_not_a", "pool `{name}` sells `{name2}`, which is not a unit in this mod's EDU, so nobody can ever hire it", name=p.name, name2=u.name),
                file=rel, line=u.line + 1, what=f"{p.name}|{u.name}")


@rule("merc.region_twice", "A province in more than one mercenary pool", "warn",
      "descr_mercenaries.txt's own header: each region can only be present once "
      "in the whole file")
def _r_merc_region_twice(ck: Check) -> Iterable[Finding]:
    mf, rel = _merc_file(ck)
    if mf is None:
        return
    where: Dict[str, List] = {}
    for p in mf.pools:
        for r in p.regions:
            where.setdefault(r.lower(), []).append((r, p))
    for low, hits in where.items():
        if len({p.name for _, p in hits}) < 2:
            continue
        name = hits[0][0]
        pools = [p.name for _, p in hits]
        yield Finding(
            "merc.region_twice", "warn",
            _i18n.msg("eng.mapcheck.is_in_pools_the_file_says", "`{name}` is in {pools_n} pools ({pools}). The file says a province may be in one; the Mercenaries panel keeps it in the pool you pick", name=name, pools_n=len(pools), pools=', '.join(pools)),
            file=rel, line=(hits[1][1].regions_lines[0] + 1
                            if hits[1][1].regions_lines else 0),
            what=f"{low}")


@rule("merc.region_unknown", "A mercenary pool naming no province", "warn",
      "Phase 32: a regions line is matched against descr_regions.txt by name")
def _r_merc_region_unknown(ck: Check) -> Iterable[Finding]:
    mf, rel = _merc_file(ck)
    if mf is None or not mf.pools:
        return
    try:
        known = {r.name.lower() for r in ck.cm.regions.records}
    except (MapError, OSError, AttributeError) as exc:
        ck.skip("descr_regions.txt", f"{exc}, so no pool's provinces are checked")
        return
    for p in mf.pools:
        for r in p.regions:
            if r.lower() not in known:
                yield Finding(
                    "merc.region_unknown", "warn",
                    _i18n.msg("eng.mapcheck.pool_names_which_is_not_a", "pool `{name}` names `{r}`, which is not a province in descr_regions.txt, so nothing is sold there", name=p.name, r=r),
                    file=rel, line=(p.regions_lines[0] + 1 if p.regions_lines else 0),
                    what=f"{p.name}|{r.lower()}")


@rule("merc.religion_unknown",
      "A mercenary gated on a religion or faction nothing declares", "warn",
      "descr_mercenaries.txt's header: religions are faction religions; "
      "descr_religions.txt and descr_sm_factions.txt declare them")
def _r_merc_religion_unknown(ck: Check) -> Iterable[Finding]:
    from . import factions as facfile, minorfiles
    lines = list(_merc_lines(ck))
    if not any(u.religions or u.factions for _, _, u in lines):
        return
    try:
        religions = set(minorfiles.religion_names(ck.mod))
    except (OSError, ValueError):
        religions = set()
    try:
        rf = facfile.parse_file(facfile.path_for(ck.mod))
        factions = {r.name.split(",")[0].strip().lower() for r in rf.records}
    except (OSError, ValueError):
        factions = set()
    if not religions and not factions:
        ck.skip("descr_religions.txt", "neither the religions nor the factions "
                                       "could be read, so no mercenary gate is checked")
        return
    for rel, p, u in lines:
        for r in (u.religions or []) if religions else []:
            if r not in religions:
                yield Finding(
                    "merc.religion_unknown", "warn",
                    _i18n.msg("eng.mapcheck.in_pool_sells_to_the_religion", "`{name}` in pool `{name2}` sells to the religion `{r}`, which descr_religions.txt does not declare, so that half of its list reaches nobody", name=u.name, name2=p.name, r=r),
                    file=rel, line=u.line + 1, what=f"{p.name}|{u.name}|religion|{r}")
        for f in (u.factions or []) if factions else []:
            if f.lower() != "all" and f.lower() not in factions:
                yield Finding(
                    "merc.religion_unknown", "warn",
                    _i18n.msg("eng.mapcheck.in_pool_sells_to_the_faction", "`{name}` in pool `{name2}` sells to the faction `{f}`, which descr_sm_factions.txt does not declare", name=u.name, name2=p.name, f=f),
                    file=rel, line=u.line + 1, what=f"{p.name}|{u.name}|faction|{f}")


@rule("merc.event_unknown", "A mercenary waiting on an event nothing sets", "warn",
      "descr_mercenaries.txt's header: an event is a string from "
      "descr_events.txt; scripts set the rest with set_event_counter")
def _r_merc_event_unknown(ck: Check) -> Iterable[Finding]:
    from . import mercpools
    lines = list(_merc_lines(ck))
    if not any(u.events for _, _, u in lines):
        return
    sources = mercpools.event_sources(ck.mod, ck.campaign)
    for rel, p, u in lines:
        for ev in u.events or []:
            if ev.lower() not in sources:
                yield Finding(
                    "merc.event_unknown", "warn",
                    _i18n.msg("eng.mapcheck.in_pool_waits_on_which_neither", "`{name}` in pool `{name2}` waits on `{ev}`, which neither this campaign's descr_events.txt nor its scripts set. A script outside the campaign folder may; if nothing does, the unit is never sold", name=u.name, name2=p.name, ev=ev),
                    file=rel, line=u.line + 1, what=f"{p.name}|{u.name}|{ev.lower()}")


@rule("merc.year_outside", "A mercenary whose years fall outside the campaign",
      "warn", "Phase 32 measurement: two of Reforged's lines start in 2986 in a "
              "campaign that ends in 2984")
def _r_merc_year_outside(ck: Check) -> Iterable[Finding]:
    from . import mercpools
    lines = list(_merc_lines(ck))
    if not any(u.start_year or u.end_year for _, _, u in lines):
        return
    years = mercpools.campaign_years(ck.mod, ck.campaign)
    start, end = years["start"], years["end"]
    for rel, p, u in lines:
        if u.start_year and end is not None and u.start_year > end:
            yield Finding(
                "merc.year_outside", "warn",
                _i18n.msg("eng.mapcheck.in_pool_is_sold_from_and", "`{name}` in pool `{name2}` is sold from {start_year}, and the campaign ends in {end}, so it never is", name=u.name, name2=p.name, start_year=u.start_year, end=end),
                file=rel, line=u.line + 1, what=f"{p.name}|{u.name}|start")
        if u.end_year and start is not None and u.end_year < start:
            yield Finding(
                "merc.year_outside", "warn",
                _i18n.msg("eng.mapcheck.in_pool_is_sold_until_and", "`{name}` in pool `{name2}` is sold until {end_year}, and the campaign starts in {start}, so it never is", name=u.name, name2=p.name, end_year=u.end_year, start=start),
                file=rel, line=u.line + 1, what=f"{p.name}|{u.name}|end")


# ---------------------------------------------------------------------------
# running the lot


@dataclass
class Report:
    """One run of every rule over one map."""

    mod: str = ""
    campaign: str = ""
    findings: List[Finding] = field(default_factory=list)
    #: rules that could not run, and the file that would let them
    skipped: List[dict] = field(default_factory=list)
    #: rules that raised. A broken rule is a finding about the tool, not a
    #: reason to lose the other twenty-four.
    failed: List[dict] = field(default_factory=list)
    ms: int = 0
    baseline_at: str = ""
    baseline_keys: int = 0

    def counts(self) -> Dict[str, int]:
        out = {s: 0 for s in SEVERITIES}
        for f in self.findings:
            out[f.severity] = out.get(f.severity, 0) + 1
        return out

    @property
    def blocking(self) -> List[Finding]:
        """The fatals this user is responsible for: not in the baseline."""
        return [f for f in self.findings
                if f.severity == "fatal" and not f.baseline]

    def payload(self, cm: Optional[CampaignMap] = None) -> dict:
        return {
            "mod": self.mod, "campaign": self.campaign, "ms": self.ms,
            "findings": [f.payload(cm) for f in self.findings],
            "counts": self.counts(),
            "blocking": len(self.blocking),
            "skipped": list(self.skipped), "failed": list(self.failed),
            "baseline_at": self.baseline_at,
            "baseline_keys": self.baseline_keys,
            "rules": [{"code": r.code, "label": r.label,
                       "severity": r.severity, "source": r.source}
                      for r in RULES],
            "fixes": [dict(f, code=c) for c, f in FIXES.items()],
        }


def run(mod, cm: Optional[CampaignMap] = None, campaign: str = "",
        use_baseline: bool = True) -> Report:
    """Every rule, over one map, in one pass.

    ``cm`` is passed in rather than made here so that the validator can be run
    against the map **as it is on the screen**, unsaved strokes and all. That is
    the whole point of it existing beside a paint tool: "would what I am about
    to save load?" is a different question from "does what is on disk load?".

    Nothing raises. A rule that throws is recorded in :attr:`Report.failed` with
    its code, because losing twenty-four working rules to one broken one is the
    failure mode that makes a validator untrustworthy.
    """
    t0 = time.perf_counter()
    cm = cm or CampaignMap(mod)
    ck = Check(mod, cm, campaign)
    out = Report(mod=getattr(mod, "name", ""), campaign=ck.campaign)

    for r in RULES:
        try:
            got = list(r.fn(ck) or ())
        except Exception as exc:                       # noqa: BLE001
            out.failed.append({"code": r.code, "error": f"{type(exc).__name__}: {exc}"})
            continue
        out.findings.extend(got)

    out.skipped = ck.skipped
    order = {s: i for i, s in enumerate(SEVERITIES)}
    out.findings.sort(key=lambda f: (order.get(f.severity, 9), f.code,
                                     f.file, f.line, f.tile or (0, 0)))

    if use_baseline:
        base = read_baseline(mod)
        stamped = set(base.get("keys") or ())
        for f in out.findings:
            f.baseline = f.key in stamped
        out.baseline_at = base.get("taken", "")
        out.baseline_keys = len(stamped)
    out.ms = int((time.perf_counter() - t0) * 1000)
    return out


# ---------------------------------------------------------------------------
# the baseline
#
# What was already wrong before this user touched anything. Stored in the cache
# folder rather than in the mod: it is derived data about somebody else's files,
# and config.cache_dir() is where derived data goes (a mod folder can be inside
# OneDrive, and this must never be a file that syncs).


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(name)) or "mod"


def baseline_path(mod) -> Path:
    from . import config
    return config.cache_dir("mapcheck") / f"{_slug(getattr(mod, 'name', ''))}.json"


def read_baseline(mod) -> dict:
    try:
        return json.loads(baseline_path(mod).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def take_baseline(mod, report: Optional[Report] = None) -> dict:
    """Stamp what is wrong now as "not this user's problem".

    Every finding goes in, not only the fatals, so that a warning already in the
    mod reads as an inherited one afterwards too. The stamp is keys and a date;
    it holds no message, because the wording of a rule may improve and the
    baseline must not go stale when it does.
    """
    rep = report or run(mod, use_baseline=False)
    out = {"mod": getattr(mod, "name", ""), "taken": time.strftime("%Y-%m-%d %H:%M:%S"),
           "keys": sorted({f.key for f in rep.findings})}
    p = baseline_path(mod)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def clear_baseline(mod) -> bool:
    try:
        baseline_path(mod).unlink()
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
# the auto-fixes
#
# Two of Geomod's debugger actions and three of ours. Each one is derived from
# the findings of exactly one rule, so a fix can never act on something the
# report did not show the user first. A resource in the sea is the one finding
# with two: Delete, Geomod's, and Move, which used to be left out because any
# target would have been a guess. It is not one any more: the move takes the
# tile the strat-objects panel would (:meth:`stratobj.Vocabulary.snap` - land
# an army can walk onto, inside a province, nothing of the same name on it),
# and the plan names that tile before anything is written.

FIXES: Dict[str, dict] = {
    "heights_black": {
        "label": "Set ambiguous altitudes to (1,1,1)",
        "rule": "height.ambiguous",
        "file": "map_heights.tga",
        "what": "Every pure-black altitude pixel on a tile the ground layer "
                "calls land becomes (1,1,1). That is one step off black, land "
                "beyond argument, and no visible change to the map.",
    },
    # Of Phase 31's three rules this is the only one with a safe answer, and
    # the other two are worth saying why. A four-way crossing is repaired by
    # removing one arm, and which arm is the map author's intent rather than
    # ours. A river with no source is repaired by painting one at the head of
    # the course, and which end is the head needs map_heights.tga - the same
    # second layer that put Geomod's "two pixels past the coastline" rule out
    # of this phase's scope. A ford with sea on all four sides has one thing it
    # can be, because the heights already say so and only the crossing colour
    # was overriding them.
    "ford_none": {
        "label": "Clear fords that stand in open water",
        "rule": "feature.ford_in_sea",
        "file": "map_features.tga",
        "what": "A river crossing with sea on all four sides becomes no "
                "feature at all. The tile goes back to being the sea its "
                "altitude already says it is; nothing else on the layer moves.",
    },
    "region_colour": {
        "label": "Give provinces with no tiles the colour the map paints them in",
        "rule": "region.undeclared",
        "file": "descr_regions.txt",
        "what": "Each painted colour nobody declares goes to the province with "
                "no tiles whose own colour is closest (Mylae's colour match). "
                "Only that province's colour line changes; the picture does "
                "not. The plan names every province and both colours, so read "
                "it before writing.",
    },
    "crossing_smooth": {
        "label": "Smooth the ground around uneven river crossings",
        "button": "Smooth",
        "rule": "feature.crossing_uneven",
        "file": "map_heights.tga",
        "what": "The land around the crossing is pulled toward the crossing's "
                "own height: flat right beside it, easing back into the hills "
                "further out, and only as far as it takes. The crossing and "
                "the sea do not move.",
    },
    # Mylae's river Auto-Fix (riverfix.py). One fix for four rules, because a
    # loop, a corner join and a missing source are one network's repair and
    # are best done in one pass in his order. It does not touch a four-way
    # crossing, for the reason above; it does choose a source's end, inland
    # where the sea mask can say which end that is, and the plan names every
    # change before anything is written.
    "river_repair": {
        "label": "Repair rivers (Mylae's river Auto-Fix)",
        "rule": "river.rejoin",
        "also": ("river.diagonal", "river.isolated", "river.no_source"),
        "file": "map_features.tga",
        "what": "Joins a river tile that touches the rest only at a corner, "
                "opens every loop and thins solid blocks to one tile wide "
                "without moving a course's ends or its fords, clears a river "
                "tile on its own, and puts a source at the inland end of a "
                "course that has none. Only river tiles change.",
    },
    "resource_position": {
        "label": "Delete resources that are off the map or in the sea",
        "rule": "strat.resource_position",
        "file": "",
        "what": "A resource nothing on land can reach is removed. One in the "
                "sea can be moved to its nearest land instead.",
    },
    "resource_move": {
        "label": "Move resources in the sea to the nearest land they can be traded from",
        "rule": "strat.resource_position",
        "file": "",
        "what": "Each resource in the sea moves to the nearest tile it can be "
                "traded from: land an army can walk onto, inside a province, "
                "in its own province when one is close, and not beside another "
                "resource of the same name. The plan names every tile before "
                "anything is written. A resource off the map can only be "
                "deleted.",
    },
}


@dataclass
class FixPlan:
    """What one round of auto-fixes would write, worked out without writing."""

    mod: object = None
    codes: List[str] = field(default_factory=list)
    #: rel path -> the whole file as it would go to disk
    data: Dict[str, bytes] = field(default_factory=dict)
    text: Dict[str, str] = field(default_factory=dict)
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    #: the findings this plan would clear, for the answer and the log
    cleared: List[Finding] = field(default_factory=list)
    #: a layer one fix has already changed, for the next fix of the same file
    images: Dict[str, Image.Image] = field(default_factory=dict)
    #: fix code -> how many findings it acts on, for the log
    counts: Dict[str, int] = field(default_factory=dict)

    def summary(self) -> str:
        head = (f"fix {getattr(self.mod, 'name', '?')}'s campaign map "
                f"({len(self.codes)} fix(es), {len(self.cleared)} finding(s))")
        return "\n".join([head] + [f"  {c}" for c in self.changes])

    def digest(self) -> str:
        """A fingerprint of exactly what the plan would write.

        The browser shows a plan and sends this back with Write; the apply
        re-plans against the map as it is then, and refuses when the two
        differ - a move target nobody saw is never written.
        """
        h = hashlib.sha1()
        for rel in sorted(self.data):
            h.update(rel.encode("utf-8") + b"\0" + self.data[rel] + b"\0")
        for rel in sorted(self.text):
            h.update(rel.encode("utf-8") + b"\0"
                     + self.text[rel].encode("utf-8", "surrogatepass") + b"\0")
        return h.hexdigest()[:16]

    def payload(self) -> dict:
        return {"codes": list(self.codes), "changes": list(self.changes),
                "warnings": list(self.warnings), "errors": list(self.errors),
                "cleared": len(self.cleared),
                "files": sorted(list(self.data) + list(self.text)),
                "digest": self.digest() if self.data or self.text else "",
                "ok": not self.errors and bool(self.data or self.text)}


def _finding_keys(keys) -> Tuple[Optional[Set[str]], Optional[Dict[str, Set[str]]]]:
    """``keys`` as the browser sent it, checked: ``(one set, None)`` for a list,
    ``(None, {fix: set})`` for a mapping, ``(None, None)`` for every finding.
    Anything else is refused rather than read as characters or as "all"."""
    def names(v, where: str) -> Set[str]:
        if isinstance(v, (str, bytes)) or not isinstance(v, (list, tuple, set)) \
                or not all(isinstance(k, str) for k in v):
            raise ValueError(_i18n.msg(
                "eng.mapcheck.keys_must_be_a_list", "keys{where} must be a list of finding keys",
                where=where))
        return set(v)
    if keys is None:
        return None, None
    if isinstance(keys, Mapping):
        return None, {str(c): names(v, f" for {c}") for c, v in keys.items()}
    return names(keys, ""), None


def plan_fix(mod, codes: Sequence[str], cm: Optional[CampaignMap] = None,
             campaign: str = "",
             keys: Optional[Union[Sequence[str], Mapping[str, Sequence[str]]]] = None
             ) -> FixPlan:
    """What the chosen fixes would write.

    The rules are re-run here rather than trusting a report the browser sent
    back: a fix acts on the map as it is at the moment of the fix, and a stale
    finding list is how a tool ends up deleting the wrong line. ``keys`` narrows
    it to particular findings; a mapping gives each action its own finding keys,
    so one plan can move some resources and delete others. Without it, a fix
    takes every finding its rule produces. A resource chosen for both Move
    and Delete is refused: there is no order of the two that means anything.
    Malformed ``keys`` raise ValueError.
    """
    want, wants = _finding_keys(keys)
    cm = cm or CampaignMap(mod)
    p = FixPlan(mod=mod, codes=[c for c in codes if c in FIXES])
    unknown = [str(c) for c in codes if c not in FIXES]
    if unknown:
        p.errors.append(_i18n.msg("eng.mapcheck.no_such_fix_the_fixes_are", "no such fix: {unknown}. The fixes are {fixes}.", unknown=", ".join(unknown), fixes=", ".join(sorted(FIXES))))
        return p
    if not p.codes:
        p.errors.append(_i18n.msg("eng.mapcheck.no_fix_was_chosen", "no fix was chosen"))
        return p
    ck = Check(mod, cm, campaign)

    # Each rule runs once, however many of the chosen fixes read it: Move and
    # Delete both read strat.resource_position, and its nearest-land search
    # is the expensive part.
    ran: Dict[str, List[Finding]] = {}
    found: Dict[str, List[Finding]] = {}
    for code in p.codes:
        got = []
        for rc in (FIXES[code]["rule"],) + tuple(FIXES[code].get("also", ())):
            r = RULE_BY_CODE[rc]
            if r.code not in ran:
                try:
                    ran[r.code] = list(r.fn(ck) or ())
                except Exception as exc:                   # noqa: BLE001
                    p.errors.append(_i18n.msg("eng.mapcheck.could_not_be_re_checked", "{code} could not be re-checked: {exc}", code=r.code, exc=exc))
                    ran[r.code] = []
            if code == "resource_move":
                got += [f for f in ran[r.code] if f.move is not None]
            else:
                got += [f for f in ran[r.code] if f.fix == code]
        chosen = wants.get(code, set()) if wants is not None else want
        if chosen is not None:
            got = [f for f in got if f.key in chosen]
        found[code] = got
    if p.errors:
        return p
    both = ({f.key for f in found.get("resource_move", ())}
            & {f.key for f in found.get("resource_position", ())})
    if both:
        p.errors.append(_i18n.msg(
            "eng.mapcheck.resource_chosen_move_and_delete",
            "{n} resource(s) chosen to be both moved and deleted; choose one for each",
            n=len(both)))
        return p
    p.codes = [c for c in p.codes if found.get(c)]
    if not p.codes:
        p.errors.append(_i18n.msg("eng.mapcheck.nothing_left_to_fix_the_findings", "nothing left to fix - the findings are already gone"))
        return p

    if "heights_black" in found and found["heights_black"]:
        _plan_heights(ck, p)
    if found.get("ford_none"):
        _plan_fords(ck, p, [f.tile for f in found["ford_none"] if f.tile])
    if found.get("region_colour"):
        _plan_colours(ck, p, {f.what for f in found["region_colour"]})
    if found.get("crossing_smooth"):
        _plan_smooth(ck, p, [f.tile for f in found["crossing_smooth"] if f.tile])
    if found.get("river_repair"):
        _plan_rivers(ck, p)
    _plan_exact_heights(ck, p)
    if found.get("resource_move") or found.get("resource_position"):
        found["resource_move"] = _plan_strat(
            ck, p, found.get("resource_move", ()),
            sorted({f.line - 1 for f in found.get("resource_position", ())
                    if f.line > 0}))
    for code in list(p.codes):
        if not found.get(code):
            p.codes.remove(code)
            continue
        p.counts[code] = len(found[code])
        p.cleared.extend(found[code])
    if not p.data and not p.text and not p.errors:
        p.errors.append(_i18n.msg("eng.mapcheck.nothing_left_to_fix_the_findings", "nothing left to fix - the findings are already gone"))
    return p


def _plan_heights(ck: Check, p: FixPlan) -> None:
    """Rewrite every pure-black land pixel of ``map_heights.tga``.

    The whole tile's block, not the sampled pixel alone. ``map_heights.tga`` is
    a ``2W+1`` layer whose pixels are the *corners* the terrain mesh is
    interpolated across, so leaving three black corners around one corrected
    centre would leave the tile at sea level anyway. :func:`campaint.block` is
    the same partition the brush paints through, which is what keeps the two
    from disagreeing about which pixels a tile owns.
    """
    tiles = _ambiguous_tiles(ck)
    if not tiles:
        return
    cm = ck.cm
    try:
        img = cm.layer("heights").convert("RGB")
        info = cm.info("heights")
    except MapError as exc:
        p.errors.append(_i18n.msg("eng.mapcheck.map_heights_tga_could_not_be", "map_heights.tga could not be read: {exc}", exc=exc))
        return
    px = img.load()
    rule = LAYER_BY_CODE["heights"]["size"]
    moved = 0
    for tx, ty in tiles:
        x0, y0, x1, y1 = block(rule, tx, ty)
        for y in range(y0, min(y1 + 1, img.height)):
            for x in range(x0, min(x1 + 1, img.width)):
                if px[x, y] == (0, 0, 0):
                    px[x, y] = (1, 1, 1)
                    moved += 1
    if not moved:
        return
    try:
        p.data[ck.rel("map_heights.tga")] = encode(img, info)
    except Exception as exc:                           # noqa: BLE001
        p.errors.append(_i18n.msg("eng.mapcheck.map_heights_tga_could_not_be_2", "map_heights.tga could not be re-encoded: {exc}", exc=exc))
        return
    p.images[ck.rel("map_heights.tga")] = img
    p.changes.append(f"map_heights.tga: {moved:,} pixel(s) over {len(tiles):,} "
                     f"tile(s) from (0,0,0) to (1,1,1)")


def _plan_fords(ck: Check, p: FixPlan, tiles: Sequence[Tuple[int, int]]) -> None:
    """Clear a ford that stands in open water, one pixel per tile.

    ``map_features.tga`` is a ``W x H`` layer - one pixel *is* one tile - so
    unlike :func:`_plan_heights` there is no block to fill and no corner to
    keep consistent with its neighbours. The tile becomes ``none``, which is
    what every other water tile on the layer already is, and the sea mask stops
    subtracting it: the hole of land in the ocean closes.
    """
    if not tiles:
        return
    cm = ck.cm
    try:
        img = cm.layer("features").convert("RGB")
        info = cm.info("features")
    except MapError as exc:
        p.errors.append(_i18n.msg("eng.mapcheck.map_features_tga_could_not_be", "map_features.tga could not be read: {exc}", exc=exc))
        return
    none_rgb = mapvocab.feature("none")["rgb"]
    px = img.load()
    moved = 0
    for tx, ty in tiles:
        if 0 <= tx < img.width and 0 <= ty < img.height:
            px[tx, ty] = none_rgb
            moved += 1
    if not moved:
        return
    try:
        p.data[ck.rel("map_features.tga")] = encode(img, info)
    except Exception as exc:                           # noqa: BLE001
        p.errors.append(_i18n.msg("eng.mapcheck.map_features_tga_could_not_be_2", "map_features.tga could not be re-encoded: {exc}", exc=exc))
        return
    p.images[ck.rel("map_features.tga")] = img
    p.changes.append(f"map_features.tga: {moved:,} river crossing(s) standing "
                     f"in open water cleared to no feature")


def _plan_colours(ck: Check, p: FixPlan, chosen: Set[str]) -> None:
    """The colour line of each province :func:`pair_colours` found the land of."""
    rf = ck.cm.regions
    lines = list(rf.lines)
    for r, rec, _ in pair_colours(_undeclared(ck), ck.index.empty_records):
        if ",".join(map(str, r.rgb)) not in chosen:
            continue
        new = " ".join(map(str, r.rgb))
        campmap._set_line(lines, rec.rgb_line, new)
        p.changes.append(f"descr_regions.txt: {rec.name}'s colour {' '.join(map(str, rec.rgb))} -> {new}, "
                         f"{r.pixels:,} tile(s){'' if r.settlement else ', no settlement on them'}")
    p.text[ck.rel("descr_regions.txt")] = rf.newline.join(lines) + (rf.newline if rf.trailing_newline else "")


def _plan_smooth(ck: Check, p: FixPlan, tiles: Sequence[Tuple[int, int]]) -> None:
    """Level the ground around each uneven crossing - :func:`smooth_crossing`."""
    cm = ck.cm
    try:
        # after the black-land fix, when both were chosen, so neither undoes the other
        img = p.images.get(ck.rel("map_heights.tga")) or cm.layer("heights").convert("RGB")
        info = cm.info("heights")
    except MapError as exc:
        p.errors.append(_i18n.msg("eng.mapcheck.map_heights_tga_could_not_be", "map_heights.tga could not be read: {exc}", exc=exc))
        return
    px = img.load()
    land = bytearray(_land_heights(img))
    moved = sum(smooth_crossing(px, land, img.size, x, y) for x, y in tiles)
    if not moved:
        return
    try:
        p.data[ck.rel("map_heights.tga")] = encode(img, info)
    except Exception as exc:                           # noqa: BLE001
        p.errors.append(_i18n.msg("eng.mapcheck.map_heights_tga_could_not_be_2", "map_heights.tga could not be re-encoded: {exc}", exc=exc))
        return
    p.images[ck.rel("map_heights.tga")] = img
    p.changes.append(f"map_heights.tga: {moved:,} pixel(s) levelled around "
                     f"{len(tiles):,} river crossing(s)")


def _plan_exact_heights(ck: Check, p: FixPlan) -> None:
    """M2EX's exact heights, kept beside a fixed layer - :mod:`heightsex`."""
    from . import heightsex
    rel = ck.rel(heightsex.TGA)
    if rel not in p.data:
        return
    got = heightsex.beside(ck.mod, rel, p.images[rel], ck.cm.terrain)
    if got:
        p.data[got[0]] = got[1]
        p.changes.append(got[2])


def _plan_rivers(ck: Check, p: FixPlan) -> None:
    """Mylae's river Auto-Fix over the whole features layer - :mod:`riverfix`.

    The whole network rather than the findings' tiles: a loop is opened where
    its cheapest arm is, which need not be the tile the rule happened to name.
    """
    from . import riverfix
    cm = ck.cm
    rel = ck.rel("map_features.tga")
    try:
        # after the ford fix, when both were chosen, so neither undoes the other
        img = p.images.get(rel) or cm.layer("features").convert("RGB")
        info = cm.info("features")
    except MapError as exc:
        p.errors.append(_i18n.msg("eng.mapcheck.map_features_tga_could_not_be", "map_features.tga could not be read: {exc}", exc=exc))
        return
    out, n = riverfix.repair(img.tobytes(), img.width, img.height, ck.sea)
    if out == img.tobytes():
        return
    new = Image.frombytes("RGB", img.size, out)
    try:
        p.data[rel] = encode(new, info)
    except Exception as exc:                           # noqa: BLE001
        p.errors.append(_i18n.msg("eng.mapcheck.map_features_tga_could_not_be_2", "map_features.tga could not be re-encoded: {exc}", exc=exc))
        return
    said = [f"{n[k]} {label}" for k, label in (
        ("joined", "corner join(s) bridged"), ("thinned", "block tile(s) thinned"),
        ("opened", "loop tile(s) removed"), ("lone", "lone tile(s) cleared"),
        ("sources", "source(s) added"), ("fords_moved", "ford(s) moved along their course"),
        ("fords_lost", "ford(s) with no course left")) if n[k]]
    p.changes.append("map_features.tga, rivers: " + ", ".join(said))


def _plan_strat(ck: Check, p: FixPlan, moves: Sequence[Finding],
                drop: Sequence[int]) -> List[Finding]:
    """Move resource lines and delete whole lines in ``descr_strat.txt``.

    One list of lines, edited in place, serialised once. Moves first: they
    rewrite a line's numbers and never change how many lines there are. Then
    deletions, bottom up, because every index above a deleted line would
    otherwise be one out - the bug every "delete these rows" routine is born
    with. The rest of the file is untouched: this is 16b's model, lines plus
    an index, and an edit is a slice rather than a re-serialisation.

    A move's tile is :meth:`stratobj.Vocabulary.snap`'s, the strat-objects
    panel's own search, never the bare "not sea" the validator's message
    quotes. Each tile a move takes is marked taken before the next resource
    looks, so a batch never stacks two of the same name on one tile. A
    resource with no tile in reach stays where it is, and the plan says so.
    Returns the move findings that really move.
    """
    if ck.strat is None:
        p.errors.append(_i18n.msg("eng.mapcheck.descr_strat_txt_could_not_be", "descr_strat.txt could not be read, so nothing in it can be fixed"))
        return []
    from . import stratobj
    sf = ck.strat
    lines = list(sf.lines)
    moved: List[Finding] = []
    said: List[Tuple[str, int, int, int, int]] = []
    if moves:
        voc = stratobj.Vocabulary(ck.mod, sf, ck.cm)
        at = stratobj.standing(sf)
        taken = stratobj.taken_tiles(at)
        for f in sorted(moves, key=lambda f: f.line):
            node = sf.node_at(f.line - 1) if f.line > 0 else None
            if node is None or node.kind != "resource":
                p.errors.append(_i18n.msg("eng.mapcheck.resource_to_move_unreadable", "a resource to move no longer has a readable line"))
                return []
            x, y = node.get("x"), node.get("y")
            if (x, y) in at:        # the tile it leaves is free of it
                taken[(x, y)] = stratobj.taken_tiles({(x, y): at[(x, y)]},
                                                     node)[(x, y)]
            sec = stratobj.section_of(sf, node)
            got = voc.snap("resource", x, y, taken, node.name,
                           sec.name if sec is not None else "")
            if got is None:
                p.warnings.append(_i18n.msg(
                    "eng.mapcheck.resource_no_tile_to_move",
                    "`{name}` at {x},{y} has no tile within reach it could be traded from, so it stays where it is",
                    name=node.name, x=x, y=y))
                continue
            (nx, ny), _where = got
            taken.setdefault((nx, ny), set()).update(
                {"resource", "res:" + node.name.lower()})
            before = stratobj.read_spec(node)
            after = stratobj.Spec(**before.payload())
            after.x, after.y = nx, ny
            lines[node.start] = stratobj.render_line(lines[node.start], before, after)
            moved.append(f)
            said.append((node.name, x, y, nx, ny))
    gone = []
    for i in sorted(set(drop), reverse=True):
        if 0 <= i < len(lines):
            gone.append(lines[i].strip())
            del lines[i]
    if said:
        p.changes.append(
            f"{campstrat.STRAT_NAME}: {len(said)} resource(s) moved to land "
            + ", ".join(f"`{name}` {x},{y} -> {nx},{ny}"
                        for name, x, y, nx, ny in said[:4])
            + ("…" if len(said) > 4 else ""))
    if gone:
        p.changes.append(f"{campstrat.STRAT_NAME}: {len(gone)} line(s) deleted "
                         + ", ".join(f"`{g}`" for g in gone[:4])
                         + ("…" if len(gone) > 4 else ""))
    if said or gone:
        p.text[ck.strat_rel] = (sf.newline.join(lines)
                                + (sf.newline if sf.trailing_newline else ""))
    return moved


def apply_fix(p: FixPlan, expect: Optional[str] = None) -> dict:
    """Write the fixes, with the backups and the log entry every job gets.

    Same route as :func:`campaint.apply_paint`, deliberately: one backup set,
    one log record, ``map.rwm`` deleted when a layer moved, and therefore one
    Undo in the Log that puts every fixed file back byte for byte. "Every
    auto-fix is undoable" is this function and nothing else. ``expect`` is the
    :meth:`FixPlan.digest` the user was shown; a plan that no longer matches
    it is refused rather than written.
    """
    import shutil

    from . import config
    from .keyblock import write_text
    from .logutil import file_op, log

    if p.errors:
        raise ValueError(_i18n.msg("eng.mapcheck.cannot_apply", "cannot apply: {why}", why="; ".join(p.errors)))
    if not p.data and not p.text:
        raise ValueError(_i18n.msg("eng.mapcheck.nothing_to_fix", "nothing to fix"))
    if expect is not None and expect != p.digest():
        raise ValueError(_i18n.msg(
            "eng.mapcheck.plan_changed_since_shown",
            "the map changed since this plan was shown, so it would now write something else; plan it again"))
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

    for rel, data in p.data.items():
        target = keep(rel)
        target.write_bytes(data)
        file_op("WRITE", target, f"{len(data)} bytes")
    for rel, text in p.text.items():
        target = keep(rel)
        write_text(target, text, ENCODING)
        file_op("WRITE", target, f"{len(text)} bytes")

    # Only a layer changing invalidates the compiled map; a descr_strat.txt edit
    # does not. It is deleted whenever one did, for the same reason a paint save
    # deletes it: the game reads the binary in preference to the text. The one
    # beside the layer that changed - a campaign that ships its own heights
    # ships its own map.rwm, and that is the one it would load.
    # Every one compiled from a changed descr_regions.txt goes as well.
    stale = {r for rel in p.text if rel.endswith("descr_regions.txt") for r in campmap.stale_rwm(mod, rel)}
    for rw in sorted(stale | {str(Path(rel).parent.as_posix() + "/" + Path(RWM_REL).name)
                              for rel in p.data}):
        rwm = Path(mod.data) / rw
        if rwm.exists():
            keep(rw)
            rwm.unlink()
            manifest["deleted"].append(rw)
            file_op("DELETE", rwm, "stale compiled map - the game would load it "
                                   "instead")

    # each fix with how many findings it acted on: a Move of one resource
    # beside a Delete of another must not read as both done to every one
    what = ", ".join(f"{FIXES[c]['label']} ({p.counts.get(c, 0)})"
                     for c in p.codes)
    rec = {
        "id": tid,
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "campmap", "action": "mapfix",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": what, "resolved_type": what,
        "options": {"fixes": list(p.codes), "counts": dict(p.counts)}, "applied": True, "undone": False,
        "note": "", "summary": p.summary(), "warnings": list(p.warnings),
        "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("MAPFIX %s - %s, %d finding(s), id=%s", mod.name, what,
             len(p.cleared), tid)
    return {"id": tid, "codes": list(p.codes), "cleared": len(p.cleared),
            "files": sorted(list(p.data) + list(p.text)), "record": rec}


RULE_BY_CODE = {r.code: r for r in RULES}
