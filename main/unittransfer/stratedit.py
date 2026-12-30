"""``descr_strat.txt``, write: settlements and buildings.

16b read the file as lines plus an index over them and promised that 16h to 16j
would write into it without disturbing a byte they did not mean to change. This
is the first of the three, and it owns one record: the settlement block, which
is a province's level, its size, the plan its streets are drawn from, who built
it, what is standing in it, and - by where the block sits - who starts holding
it and whether it is that faction's capital.

**Three rulings carry in from 16g, and all three are load-bearing here.**

*One fact table, read by everything.* :func:`settlement_detail` builds its whole
form out of :class:`~unittransfer.mapquery.Facts`, which has already joined
every province to its owner, its buildings and the ``export_descr_buildings.txt``
line each building belongs to. Nothing here opens ``descr_strat.txt`` to draw a
picker. The write half is the deliberate exception and is stated where it is
made: :func:`plan_settlement` re-reads the file, because a writer that writes
out of a cache is how somebody else's edit disappears.

*A rule with no evidence reports nothing.* The stock game keeps its EDB and its
settlement plans inside the packed data, so on vanilla there is no list of
building levels and no list of plan sets to check a value against. The pickers
then offer what the campaign file itself already writes - 315 ``default_set``
and one ``osgiliath_east_a`` across the three campaigns measured - and the
compatibility rules do not run at all rather than reporting everything as
unknown.

*Python owns the bytes.* The browser posts the words somebody typed and the
list of buildings they are looking at. It never posts a line number, a splice or
a file.

**What the file actually says, measured rather than assumed.**

The settlement ladder is one ladder and both kinds of settlement climb it.
``level`` on a ``settlement castle`` is written with the same six city words -
vanilla has 14 castles at ``level village`` and 21 at ``level town`` - and the
castle's own tier is the level of its ``core_castle_building``, not the word on
the ``level`` line. A picker that offered ``motte_and_bailey`` here would be
offering a word the engine does not read in this place.

**The first settlement in a faction block is that faction's capital.** Nineteen
of vanilla's nineteen landed factions have theirs first and nothing before it:
London, Paris, Frankfurt, Leon, Venice, Palermo, Milan, Edinburgh,
Constantinople, Novgorod, Cordoba, Iconium, Cairo, Arhus, Lisbon, Cracow,
Budapest, Rome, Tenochtitlan. So changing the owner of a capital moves the
capital, and that is said in the plan rather than discovered in game.

**The EDB's settlement rules gate building, not starting.** Third Age Reforged
ships 432 of its 1,518 starting buildings below the ``settlement_min`` its own
EDB declares for them, and 248 in the wrong kind of settlement altogether - 27
merchant vaults, 25 conservatoriums and 24 docklands standing in castles - and
the mod loads and plays. So ``settlement_min``, ``settlement_max`` and the
``city``/``castle`` pin are reported here as warnings with the number beside
them, never as a refusal. Four of its settlements carry two or three levels of
one building line at once, so that is a warning too. What *is* fatal is a
``type`` line naming a level the EDB does not declare at all, and only when
there is an EDB on disk to say so.

**Every edit is a line rewrite.** A field edit rewrites the one line the field
came from and keeps its indent and its trailing comment. A building added is
four lines inserted in the shape of the building above it; a building removed is
its own span deleted. An owner change is one slice of lines moved from between
two lines to between two others, which is what 16b's spans exist for. Nothing
else in the file is touched, and the suite checks that by re-rendering every
settlement of every installed campaign with no edits at all and demanding the
file back byte for byte.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import campstrat
from .campstrat import Node, StratFile
from . import i18n as _i18n

#: The settlement ladder, smallest first. One ladder, both kinds - see the
#: module docstring. The same six words as
#: :data:`unittransfer.buildings.SETTLEMENT_LEVELS`, held separately because
#: that one is the EDB's vocabulary for ``settlement_min`` and this one is the
#: campaign file's for ``level``; nothing says they must stay the same.
LADDER = ("village", "town", "large_town", "city", "large_city", "huge_city")

#: What the header line may say. ``settlement`` alone is a city.
SETTLEMENT_TYPES = ("city", "castle")

#: The castle tier each rung shows as in game, for the label beside the picker.
#: Not vocabulary - nothing is ever written from this - but a castle modder
#: thinks in these words and the ladder does not use them.
CASTLE_TIER = {"village": "(no keep)", "town": "motte and bailey",
               "large_town": "wooden castle", "city": "castle",
               "large_city": "fortress", "huge_city": "citadel"}

#: The settlement's own scalar fields, in the order the file writes them. The
#: header is separate and ``region`` is the identity, so neither is here.
FIELDS = ("level", "year_founded", "population", "plan_set", "faction_creator")

#: Which of those must read as a whole number.
NUMERIC = ("year_founded", "population")

_INT = re.compile(r"-?\d+")


# The helpers below this line are public because 16i reuses every one of them.
# A settlement block and a character block are different records with the same
# discipline - rewrite the line the field came from, keep its indent and its
# comment, move the span rather than rebuild it - and a second copy of that
# discipline is a second chance for one of them to drift.


def _clean(line: str) -> str:
    return line.split(";", 1)[0].strip()


def indent_of(line: str) -> str:
    return line[:len(line) - len(line.lstrip("\t "))]


def comment_of(line: str) -> str:
    """The ``;`` comment on a line, with the space before it, or ``""``."""
    at = line.find(";")
    if at < 0:
        return ""
    before = line[:at]
    keep = len(before) - len(before.rstrip("\t "))
    return line[at - keep:]


def rewrite_line(line: str, body: str) -> str:
    """``body`` put back on this line with its indent and its comment kept.

    And its trailing whitespace, when there is no comment to hold the end of
    the line. 16i found that one: 215 of vanilla's 216 character lines end in a
    space, and a rewrite that quietly trimmed it would change a byte on a line
    nobody asked about.
    """
    got = comment_of(line)
    return indent_of(line) + body + (got or line[len(line.rstrip()):])


def is_int(value) -> bool:
    return bool(_INT.fullmatch(str(value).strip())) if value is not None else False


# ---------------------------------------------------------------------------
# finding things in the tree


def find_settlement(sf: StratFile, region: str) -> Optional[Node]:
    """The settlement block whose ``region`` line names ``region``."""
    low = region.strip().lower()
    for n in sf.of_kind("settlement"):
        if str(n.get("region") or "").strip().lower() == low:
            return n
    return None


def faction_of(sf: StratFile, node: Node) -> Optional[Node]:
    """The faction block ``node`` sits inside, walked up rather than guessed."""
    at = node.parent
    while at >= 0:
        p = sf.nodes[at]
        if p.kind == "faction":
            return p
        at = p.parent
    return None


def settlements_of(sf: StratFile, faction: Node) -> List[Node]:
    """That faction's settlement blocks, in the order the file writes them."""
    return sf.children_of(faction, "settlement")


def capital_of(sf: StratFile, faction: Node) -> str:
    """The region the faction's capital is in, or ``""`` when it holds nothing.

    The first settlement in the block, which is what the campaign opens with -
    see the module docstring for the nineteen that say so.
    """
    ss = settlements_of(sf, faction)
    return str(ss[0].get("region") or "") if ss else ""


def detach_span(sf: StratFile, node: Node, faction: Node) -> Tuple[int, int]:
    """The block's own lines, plus the blank ones that follow it.

    A settlement block ends on its closing brace and every real file puts a
    blank line after it. That blank is the block's separator rather than the
    next block's, so it travels with the block: taken out with it, put back in
    front of whatever the block is inserted before, and the file keeps the
    rhythm it was written in on both sides of a move.
    """
    end = node.end
    while end + 1 <= faction.end and not _clean(sf.lines[end + 1]):
        end += 1
    return node.start, end


def insert_at(sf: StratFile, faction: Node, place: str,
               skip: Optional[Node] = None) -> int:
    """Which line a block goes in front of to land ``first`` or ``last``.

    ``first`` is in front of the faction's first settlement, which is what makes
    it the capital. ``last`` is after the last one. A faction holding nothing
    yet takes it in front of its first character, and one with no characters
    either takes it at the end of its own block, which is where the file would
    have written it.
    """
    ss = [n for n in settlements_of(sf, faction) if n is not skip]
    if ss:
        return ss[0].start if place == "first" \
            else detach_span(sf, ss[-1], faction)[1] + 1
    after = [n for n in sf.children_of(faction)
             if n.kind in ("character", "character_record", "relative")]
    return after[0].start if after else faction.end + 1


# ---------------------------------------------------------------------------
# the buildings a settlement may have


@dataclass
class LevelInfo:
    """One building level as the EDB declares it, or as the map alone knows it."""

    level: str = ""
    line: str = ""
    #: ``city``, ``castle`` or ``""`` for either
    pin: str = ""
    settlement_min: str = ""
    settlement_max: str = ""
    #: false when the EDB could not be read, so nothing above it is evidence
    declared: bool = False

    def payload(self) -> dict:
        return {"level": self.level, "line": self.line, "pin": self.pin,
                "min": self.settlement_min, "max": self.settlement_max,
                "declared": self.declared}


class Vocabulary:
    """Every value a settlement form may offer, and why one of them is missing.

    Built from the fact table and the mod's EDB, and honest about the stock
    game: with no ``export_descr_buildings.txt`` on disk there is no list of
    levels to pick from and no ``settlement_min`` to check against, so
    :attr:`levels` holds only what the campaign file itself already writes and
    every one of them says ``declared: false``.
    """

    def __init__(self, facts, sf: StratFile):
        self.facts = facts
        self.sf = sf
        self.skipped: List[dict] = list(getattr(facts, "skipped", []))
        self.levels: Dict[str, LevelInfo] = {}
        self.lines: List[str] = []
        self.have_edb = False
        self._from_edb(facts)
        self._from_file(sf)
        self.factions = [str(n.get("name") or n.name) for n in sf.of_kind("faction")]
        self.rosters = {k: list(v) for k, v in sf.rosters.items()}
        self.plan_sets = self._values("plan_set")
        self.creators = self._values("faction_creator")

    def _from_edb(self, facts) -> None:
        try:
            edb = facts.mod.edb
        except Exception:                                  # noqa: BLE001
            edb = None
        if edb is None or not getattr(edb, "buildings", None):
            return
        self.have_edb = True
        for line in edb.buildings:
            self.lines.append(line.name)
            for blk in line.blocks:
                self.levels.setdefault(blk.name, LevelInfo(
                    level=blk.name, line=line.name, pin=blk.settlement,
                    settlement_min=blk.scalars.get("settlement_min", ""),
                    settlement_max=blk.scalars.get("settlement_max", ""),
                    declared=True))

    def _from_file(self, sf: StratFile) -> None:
        """Whatever the campaign file names that the EDB did not.

        On the stock game this is the whole vocabulary, and it is a real one:
        ``descr_strat.txt`` writes ``type <line> <level>``, so the line name is
        already in the campaign file and a settlement's buildings can be edited
        with no EDB anywhere on disk.
        """
        for b in sf.of_kind("building"):
            level, line = str(b.get("level") or ""), b.name or ""
            if not level:
                continue
            self.levels.setdefault(level, LevelInfo(level=level, line=line))
            if line and line not in self.lines:
                self.lines.append(line)
        self.lines.sort(key=str.lower)

    def _values(self, key: str) -> List[str]:
        """Every value the campaign file gives this field, commonest first."""
        counts: Dict[str, int] = {}
        for n in self.sf.of_kind("settlement"):
            v = str(n.get(key) or "")
            if v:
                counts[v] = counts.get(v, 0) + 1
        return [v for v, _ in sorted(counts.items(),
                                     key=lambda kv: (-kv[1], kv[0].lower()))]

    def levels_of(self, line: str) -> List[LevelInfo]:
        got = [i for i in self.levels.values() if i.line == line]
        return sorted(got, key=lambda i: (not i.declared, i.level.lower()))

    def payload(self) -> dict:
        return {
            "ladder": list(LADDER),
            "castle_tier": dict(CASTLE_TIER),
            "types": list(SETTLEMENT_TYPES),
            "have_edb": self.have_edb,
            "lines": [{"name": name,
                       "levels": [i.payload() for i in self.levels_of(name)]}
                      for name in self.lines],
            "factions": list(self.factions),
            "rosters": dict(self.rosters),
            "plan_sets": list(self.plan_sets),
            "creators": list(self.creators),
            "skipped": list(self.skipped),
        }


# ---------------------------------------------------------------------------
# what is wrong with a settlement as it stands


def finding(code: str, fatal: bool, message: str, **extra) -> dict:
    out = {"code": code, "fatal": fatal, "message": message}
    out.update(extra)
    return out


def check_settlement(voc: Vocabulary, kind: str, level: str, population,
                     year_founded, buildings: Sequence[Tuple[str, str]]
                     ) -> List[dict]:
    """Everything wrong with one settlement, fatal first.

    ``buildings`` is ``[(line, level)]`` in the order the block writes them.
    Only four things here are fatal, and each one is a value the engine's own
    vocabulary has no room for. Everything the EDB merely disapproves of is a
    warning, because Third Age Reforged disagrees with its own EDB 680 times
    and runs.
    """
    out: List[dict] = []
    if kind not in SETTLEMENT_TYPES:
        out.append(finding(
            "settlement.type", True,
            _i18n.msg("eng.stratedit.the_header_says_the_engine_reads", "The header says {kind}. The engine reads `settlement` and `settlement castle` and nothing else.", kind=repr(kind))))
    if level not in LADDER:
        out.append(finding(
            "settlement.level", True,
            _i18n.msg("eng.stratedit.is_not_a_settlement_level_the_six", "{level} is not a settlement level. The six are {levels}, for a castle as much as for a city.", level=level or '(nothing)', levels=", ".join(LADDER))))
    for slot, value in (("population", population),
                        ("year_founded", year_founded)):
        text = "" if value is None else str(value).strip()
        if not is_int(text):
            out.append(finding(
                f"settlement.{slot}", True,
                _i18n.msg("eng.stratedit.is_which_is_not_a_whole", "{replace} is {x}, which is not a whole number.", replace=slot.replace('_', ' '), x=text or '(nothing)')))
        elif slot == "population" and int(text) < 0:
            out.append(finding(
                "settlement.population", True,
                _i18n.msg("eng.stratedit.a_settlement_cannot_start_with_a", "A settlement cannot start with a negative population.")))

    seen: Dict[str, int] = {}
    at = LADDER.index(level) if level in LADDER else -1
    for line, lvl in buildings:
        info = voc.levels.get(lvl)
        if voc.have_edb and (info is None or not info.declared):
            out.append(finding(
                "building.unknown", True,
                _i18n.msg("eng.stratedit.is_not_a_building_level_export", "{x} is not a building level export_descr_buildings.txt declares, so the campaign has nothing to put there.", x=lvl or '(nothing)'), level=lvl, line=line))
            continue
        if info is None:
            continue
        if info.declared and line and info.line and line != info.line:
            out.append(finding(
                "building.line", False,
                _i18n.msg("eng.stratedit.is_a_level_of_and_this", "{lvl} is a level of {line} and this line says {line2}. The engine goes by the level; the line name beside it is only read as far as finding the building.", lvl=lvl, line=info.line, line2=line),
                level=lvl, line=line))
        key = (info.line or line).lower()
        seen[key] = seen.get(key, 0) + 1
        if seen[key] == 2:
            out.append(finding(
                "building.repeat", False,
                _i18n.msg("eng.stratedit.two_levels_of_stand_in_this", "Two levels of {x} stand in this settlement at once. Third Age Reforged ships four settlements like it, so it is not fatal, but only one of them is the building.", x=info.line or line),
                level=lvl, line=info.line or line))
        if not info.declared:
            continue
        if info.pin and kind and info.pin != kind:
            out.append(finding(
                "building.pin", False,
                _i18n.msg("eng.stratedit.is_declared_for_a_and_this", "{lvl} is declared for a {pin} and this is a {kind}. It stands and works; nobody can build it back if it falls.", lvl=lvl, pin=info.pin, kind=kind),
                level=lvl, line=info.line))
        lo = info.settlement_min
        if lo in LADDER and at >= 0 and at < LADDER.index(lo):
            out.append(finding(
                "building.min", False,
                _i18n.msg("eng.stratedit.wants_a_and_this_is_a", "{lvl} wants a {replace} and this is a {replace2}. The campaign may start with it anyway; nobody can build it back.", lvl=lvl, replace=lo.replace('_', ' '), replace2=level.replace('_', ' ')),
                level=lvl, line=info.line))
        hi = info.settlement_max
        if hi in LADDER and at >= 0 and at > LADDER.index(hi):
            out.append(finding(
                "building.max", False,
                _i18n.msg("eng.stratedit.is_declared_up_to_a_and", "{lvl} is declared up to a {replace} and this is a {replace2}.", lvl=lvl, replace=hi.replace('_', ' '), replace2=level.replace('_', ' ')),
                level=lvl, line=info.line))
    out.sort(key=lambda f: not f["fatal"])
    return out


# ---------------------------------------------------------------------------
# the form


def settlement_detail(facts, region: str) -> dict:
    """One settlement, everything the panel shows, in one call.

    Read out of the fact table rather than off the disk, which is 16g's rule
    and the reason a panel that opens on a province costs nothing: the join is
    already done and cached, and every picker below is a walk over what it
    holds.
    """
    from .campmap import MapError

    sf = getattr(facts, "strat", None)
    if sf is None:
        raise MapError(_i18n.msg("eng.stratedit.could_not_be_read_so_this", "{strat_rel} could not be read, so this map has no campaign to edit", strat_rel=facts.strat_rel))
    node = find_settlement(sf, region)
    rf = facts.by_name.get(region.strip().lower())
    if node is None and rf is not None:
        # B2 (61): a declared province nobody holds is legal, and the panel can
        # give it a settlement - so it gets what that form needs, not an error
        return {"missing": True, "region": region, "campaign": facts.campaign,
                "file": facts.strat_rel, "shown": rf.shown,
                "message": (_i18n.msg("eng.stratedit.nobody_starts_holding_it_opens_as", "Nobody starts holding {region}: it opens as unclaimed wilderness, which is legal. Give it a settlement:", region=region)),
                "factions": _faction_rows(sf, facts)}
    if node is None:
        raise MapError(
            _i18n.msg("eng.stratedit.no_settlement_stands_in_region_unclaimed", "no settlement in {campaign}'s descr_strat.txt stands in {region}. The province is declared and nobody starts holding it, which is legal: it opens as unclaimed wilderness.", campaign=facts.campaign, region=repr(region))
            if rf is not None else
            _i18n.msg("eng.stratedit.no_settlement_stands_in_region", "no settlement in {campaign}'s descr_strat.txt stands in {region}.", campaign=facts.campaign, region=repr(region)))
    faction = faction_of(sf, node)
    voc = Vocabulary(facts, sf)
    kind = str(node.get("settlement_type") or "city")
    level = str(node.get("level") or "")
    buildings = [(b.name or "", str(b.get("level") or ""))
                 for b in sf.children_of(node, "building")]
    owner = str(faction.get("name") or faction.name) if faction else ""
    capital = capital_of(sf, faction) if faction else ""
    region_name = str(node.get("region") or "")

    return {
        "region": region_name,
        "campaign": facts.campaign,
        "file": facts.strat_rel,
        "shown": rf.shown if rf else "",
        "settlement": rf.settlement if rf else "",
        "shown_settlement": rf.shown_settlement if rf else "",
        "settlement_type": kind,
        "level": level,
        "castle_tier": CASTLE_TIER.get(level, "") if kind == "castle" else "",
        "population": node.get("population"),
        "year_founded": node.get("year_founded"),
        "plan_set": str(node.get("plan_set") or ""),
        "faction_creator": str(node.get("faction_creator") or ""),
        "owner": owner,
        "owner_label": facts.faction_label(owner) if owner else "",
        "capital": capital,
        "is_capital": bool(capital)
        and capital.lower() == region_name.lower(),
        "lines": [node.start + 1, node.end + 1],
        "text": sf.newline.join(sf.lines[node.start:node.end + 1]),
        "buildings": [
            {"line": line, "level": lvl,
             "info": (voc.levels.get(lvl)
                      or LevelInfo(level=lvl, line=line)).payload()}
            for line, lvl in buildings],
        "findings": check_settlement(voc, kind, level, node.get("population"),
                                     node.get("year_founded"), buildings),
        "problems": list(node.problems),
        "vocab": voc.payload(),
        "factions": _faction_rows(sf, facts),
    }


#: 139: a building is typical where this share of the towns that could have it do
TYPICAL = 0.5


def typical_buildings(facts, region: str, kind: str, level: str, owner: str) -> dict:
    """139: what a settlement of this kind and size starts with, by the
    campaign's own habit: the building lines at least half of the others of its
    kind and size have, each at the level most of them have it at.

    A line counts only among those whose owner may build it (a mosque says
    nothing about Christian towns), a harbour only among those with a port. The
    level is one the owner may build at this size; where the usual one is not,
    the best below it. M2EX Total Mod's ``settlement_presets.py`` (MIT) is the
    idea; its lists were Stainless Steel's, so here the campaign is the list.
    """
    from . import buildings as edb_mod
    from .campmap import MapError
    sf = getattr(facts, "strat", None)
    if sf is None:
        raise MapError(_i18n.msg("eng.stratedit.could_not_be_read_so_this", "{strat_rel} could not be read, so this map has no campaign to edit", strat_rel=facts.strat_rel))
    voc = Vocabulary(facts, sf)
    cultures = {k.lower(): v for k, v in (facts.mod.faction_cultures or {}).items()}
    blocks = {b.name: b for line in (facts.mod.edb.buildings if voc.have_edb else []) for b in line.blocks}
    order = {line.name: [b.name for b in line.blocks] for line in (facts.mod.edb.buildings if voc.have_edb else [])}

    def may(lvl: str, who: str) -> bool:
        b = blocks.get(lvl)
        return b is None or not cultures or who.lower() in edb_mod._pool_factions(b.requires, cultures)
    index = facts.cm.index if getattr(facts, "cm", None) is not None else None
    ports = {r.name.lower() for r in index.regions if r.port} if index is not None else set()
    group, ashore = [], {}
    for n in sf.of_kind("settlement"):
        name = str(n.get("region") or "")
        for b in sf.children_of(n, "building"):
            ashore[b.name] = ashore.get(b.name, True) and name.lower() in ports
        if name.lower() == region.strip().lower() or str(n.get("level")) != level or str(n.get("settlement_type") or "city") != kind:
            continue
        f = faction_of(sf, n)
        group.append((str(f.get("name") or f.name) if f else "", name.lower() in ports,
                      {b.name: str(b.get("level") or "") for b in sf.children_of(n, "building")}))
    rows = []
    for line in dict.fromkeys(k for _o, _p, have in group for k in have):
        holders = [g for g in group if line in g[2]]
        harbour = ashore[line]                             # nowhere on the map without a port
        if harbour and region.strip().lower() not in ports:
            continue
        could = [g for g in group if line in g[2] or
                 (any(may(l, g[0]) for l in order.get(line, [])) and (g[1] or not harbour))]
        if len(holders) < 2 or len(holders) < TYPICAL * len(could):
            continue
        levels: Dict[str, int] = {}
        for g in holders:
            levels[g[2][line]] = levels.get(g[2][line], 0) + 1
        ladder = order.get(line, [])
        usual = max(levels, key=lambda l: (levels[l], -ladder.index(l) if l in ladder else 0))
        fits = [l for l in ladder[:ladder.index(usual) + 1] if may(l, owner) and not
                any(f["code"] in ("building.pin", "building.min", "building.max") for f in check_settlement(voc, kind, level, 0, 0, [(line, l)]))] \
            if usual in ladder else [usual]
        if fits:
            rows.append({"line": line, "level": fits[-1], "have": len(holders), "of": len(could)})
    return {"ok": True, "buildings": rows, "of": len(group), "order": order}


#: The castle names ``descr_settlement_mechanics.xml`` gives each rung of the
#: ladder (a castle has no village). Vanilla's file spells the first one
#: ``moot_and_bailey``, so both spellings are looked for.
CASTLE_MECH = {"town": ("motte_and_bailey", "moot_and_bailey"),
               "large_town": ("wooden_castle",), "city": ("castle",),
               "large_city": ("fortress",), "huge_city": ("citadel",)}


def _population_bands(mod) -> Dict[str, Tuple[Optional[int], Optional[int]]]:
    """level name (lowercased) -> (base, upgrade), from the mod's own
    ``descr_settlement_mechanics.xml``; empty when it has none, and then no
    population is checked."""
    from . import settlemech
    try:
        mf, _text = settlemech.read(mod)
    except (settlemech.SettleError, OSError, AttributeError, TypeError):
        return {}
    out: Dict[str, Tuple[Optional[int], Optional[int]]] = {}
    for lv in mf.levels:
        def num(key):
            v = lv.values.get(key)
            return int(v.value) if v is not None and is_int(v.value) else None
        out[lv.name.lower()] = (num("base"), num("upgrade"))
    return out


def check_population(bands: Dict[str, Tuple[Optional[int], Optional[int]]],
                     kind: str, level: str, population) -> List[dict]:
    """Whether a settlement's starting population fits its level: notes only.

    After Mylae's editor, which sets the level from the population. Here it is
    said and not done: a town past its level's ``upgrade`` population can grow
    on the first turn, and one under its level's ``base`` starts small, and
    neither stops the game.
    """
    if not bands or not is_int(population):
        return []
    names = CASTLE_MECH.get(level, ()) if kind == "castle" else (level,)
    band = next((bands[n] for n in names if n in bands), None)
    if band is None:
        return []
    base, upgrade = band
    pop = int(str(population).strip())
    shown = level.replace("_", " ") if kind != "castle" else names[0].replace("_", " ")
    if upgrade is not None and pop >= upgrade and level != LADDER[-1]:
        return [finding("population.upgrade", False, _i18n.msg("eng.stratedit.population_past_upgrade", "Population {pop} is past {upgrade}, where a {level} grows to the next level, so it can grow on the first turn.", pop=pop, upgrade=upgrade, level=shown), severity="note")]
    if base is not None and pop < base:
        return [finding("population.base", False, _i18n.msg("eng.stratedit.population_under_base", "Population {pop} is under {base}, the population a {level} is defined from, so it starts small for its level.", pop=pop, base=base, level=shown), severity="note")]
    return []


def check_all_settlements(facts) -> dict:
    """Every settlement of the campaign, checked as the form checks one.

    The same :func:`check_settlement` the settlement form runs, plus
    :func:`check_population`. Only settlements with something to say are
    listed, fatal ones first, then by how many findings they have.
    """
    from .campmap import MapError

    sf = getattr(facts, "strat", None)
    if sf is None:
        raise MapError(_i18n.msg("eng.stratedit.could_not_be_read_so_this", "{strat_rel} could not be read, so this map has no campaign to edit", strat_rel=facts.strat_rel))
    voc = Vocabulary(facts, sf)
    bands = _population_bands(getattr(facts, "mod", None))
    rows = []
    every = sf.of_kind("settlement")
    for node in every:
        kind = str(node.get("settlement_type") or "city")
        level = str(node.get("level") or "")
        buildings = [(b.name or "", str(b.get("level") or ""))
                     for b in sf.children_of(node, "building")]
        found = check_settlement(voc, kind, level, node.get("population"),
                                 node.get("year_founded"), buildings)
        found += check_population(bands, kind, level, node.get("population"))
        if not found:
            continue
        faction = faction_of(sf, node)
        rows.append({"region": str(node.get("region") or ""), "settlement_type": kind,
                     "level": level, "population": node.get("population"),
                     "owner": str(faction.get("name") or faction.name) if faction else "",
                     "line": node.start + 1, "findings": found})
    rows.sort(key=lambda r: (not any(f["fatal"] for f in r["findings"]),
                             -len(r["findings"]), r["region"].lower()))
    flat = [f for r in rows for f in r["findings"]]
    return {"campaign": getattr(facts, "campaign", ""), "file": getattr(facts, "strat_rel", ""),
            "population_checked": bool(bands), "settlements": rows,
            "counts": {"settlements": len(every), "listed": len(rows),
                       "fatal": sum(1 for f in flat if f["fatal"]),
                       "warn": sum(1 for f in flat if not f["fatal"] and f.get("severity") != "note"),
                       "note": sum(1 for f in flat if f.get("severity") == "note")}}


def _faction_rows(sf: StratFile, facts) -> List[dict]:
    """Every faction the settlement could be given to, with what it holds now.

    The roster it is in comes with it, because a faction in none of the three
    lists is one the campaign never loads, and handing it a province is handing
    the province to nobody.
    """
    roster_of: Dict[str, str] = {}
    for name, members in sf.rosters.items():
        for f in members:
            roster_of.setdefault(f.lower(), name)
    out = []
    for n in sf.of_kind("faction"):
        name = str(n.get("name") or n.name)
        ss = settlements_of(sf, n)
        out.append({
            "name": name,
            "label": facts.faction_label(name),
            "roster": roster_of.get(name.lower(), ""),
            "settlements": len(ss),
            "capital": str(ss[0].get("region") or "") if ss else "",
            "line": n.start + 1,
        })
    return out


# ---------------------------------------------------------------------------
# the block, rewritten a line at a time


def assemble(base: List[str], rewrites: Dict[int, str], drop: set,
              inserts: Dict[int, List[str]]) -> List[str]:
    """``base`` with those three edits applied, in one pass and in order."""
    out: List[str] = []
    for i, line in enumerate(base):
        out += inserts.get(i, [])
        if i in drop:
            continue
        out.append(rewrites.get(i, line))
    return out + inserts.get(len(base), [])


def _field_home(node: Node, base: List[str], key: str) -> Tuple[int, str]:
    """Where a field that is not in the block yet goes, and what it is indented by.

    In front of the next field the file would have written after it, so a
    ``population`` added to a block that has ``plan_set`` lands above it rather
    than at the bottom. A block with none of them at all takes it under the
    ``region`` line, which every settlement has.
    """
    order = list(FIELDS)
    later = order[order.index(key) + 1:] if key in order else []
    for nxt in later:
        at = node.field_lines.get(nxt)
        if at is not None:
            local = at - node.start
            return local, indent_of(base[local])
    homes = [node.field_lines.get(k) for k in ("region",) + FIELDS]
    last = max((a for a in homes if a is not None), default=None)
    if last is not None:
        local = last - node.start
        return local + 1, indent_of(base[local])
    return max(1, len(base) - 1), "\t"


def _building_block(indent: str, inner: str, line: str, level: str) -> List[str]:
    return [f"{indent}building", f"{indent}{{",
            f"{inner}type {line} {level}".rstrip(), f"{indent}}}"]


def render_block(sf: StratFile, node: Node, edits: Optional[dict] = None,
                 buildings: Optional[Sequence[Tuple[str, str]]] = None
                 ) -> List[str]:
    """The settlement's lines as they would be written, and no others.

    A field whose value is not changing is not rewritten at all, which is not
    an optimisation: it is the only way a block whose modder lined its values up
    with tabs comes back with the tabs still in it. The same goes for a building
    that keeps its level, so editing the fourth of six leaves the other five
    exactly as they were, comments included.
    """
    edits = dict(edits or {})
    base = list(sf.lines[node.start:node.end + 1])
    rewrites: Dict[int, str] = {}
    drop: set = set()
    inserts: Dict[int, List[str]] = {}

    kind = str(edits.get("settlement_type")
               or node.get("settlement_type") or "city").strip()
    if kind != str(node.get("settlement_type") or "city"):
        rewrites[0] = rewrite_line(
            base[0], "settlement" if kind == "city" else f"settlement {kind}")

    for key in FIELDS:
        if key not in edits:
            continue
        want = str(edits[key]).strip()
        have = "" if node.get(key) is None else str(node.get(key)).strip()
        if want == have:
            continue
        at = node.field_lines.get(key)
        if at is not None:
            local = at - node.start
            rewrites[local] = rewrite_line(base[local], f"{key} {want}".rstrip())
        elif want:
            local, indent = _field_home(node, base, key)
            inserts.setdefault(local, []).append(f"{indent}{key} {want}")

    if buildings is not None:
        old = sf.children_of(node, "building")
        if old:
            indent = indent_of(base[old[0].start - node.start])
        else:
            # Nothing to copy the shape from, so the block's own fields say how
            # deep a line inside it sits. The opening brace is no use for this:
            # every real file writes it one level out from what it opens.
            home = next((node.field_lines[k] for k in ("region",) + FIELDS
                         if k in node.field_lines), None)
            indent = indent_of(base[home - node.start]) if home is not None \
                else indent_of(base[-1]) + "\t"
        first_type = next((b.field_lines["type"] for b in old
                           if "type" in b.field_lines), None)
        inner = indent_of(sf.lines[first_type]) if first_type is not None \
            else indent + "\t"
        want = list(buildings)
        for i, (line, level) in enumerate(want[:len(old)]):
            b = old[i]
            if (b.name or "", str(b.get("level") or "")) == (line, level):
                continue
            at = b.field_lines.get("type")
            if at is None:                       # a block with no readable type
                drop |= set(range(b.start - node.start, b.end - node.start + 1))
                inserts.setdefault(b.start - node.start, []).extend(
                    _building_block(indent, inner, line, level))
                continue
            local = at - node.start
            rewrites[local] = rewrite_line(base[local], f"type {line} {level}".rstrip())
        for b in old[len(want):]:
            drop |= set(range(b.start - node.start, b.end - node.start + 1))
        if len(want) > len(old):
            home = (old[-1].end - node.start + 1) if old else len(base) - 1
            extra: List[str] = []
            for line, level in want[len(old):]:
                extra += _building_block(indent, inner, line, level)
            inserts.setdefault(home, []).extend(extra)

    return assemble(base, rewrites, drop, inserts)


def split_block(text: str) -> List[str]:
    """Hand-typed block text as lines, whatever the box put in it for newlines."""
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


# ---------------------------------------------------------------------------
# moving the block between faction blocks


def move_lines(lines: List[str], span: Tuple[int, int], at: int) -> List[str]:
    """``lines`` with ``span`` lifted out and put back in front of ``at``.

    ``at`` is a line number in the list as it stands now, which is why it is
    shifted by the length of the slice when the slice came out from above it.
    Nothing is copied and nothing is re-indented: the block that arrives is the
    block that left.
    """
    start, end = span
    payload = lines[start:end + 1]
    rest = lines[:start] + lines[end + 1:]
    landing = at if at <= start else at - len(payload)
    landing = max(0, min(landing, len(rest)))
    return rest[:landing] + payload + rest[landing:]


# ---------------------------------------------------------------------------
# a block that was not there before (B1)
#
# A province made with the New region wizard used to get a record and pixels and
# nothing here, so no faction started in it, the engine could not give it an
# owner, and a beta user's campaign crashed at the end of a turn with
# `ASSERT FAILED: settlement_owner`. This is the writer that closes that, and it
# is the one B2's "create a settlement" is meant to share rather than grow a
# second of.

#: What a new settlement starts as. A village with no buildings, because that is
#: the one rung that needs no core building: every other level wants the walls
#: its EDB line declares, and Demir refuses to create one without them. Every
#: installed campaign already ships villages exactly like it - thirteen in
#: vanilla, four in Third Age Reforged's main campaign - so it is a shape the
#: engine demonstrably starts with, and the settlement panel levels it up.
NEW_LEVEL = "village"
#: Used only when the file has no village of its own to measure one off.
NEW_POPULATION = 400


def _template(sf: StratFile) -> Optional[Node]:
    """The settlement a new block copies its shape from.

    A block with no buildings when there is one, so the lines being copied are
    the lines a bare village is written with in this file; otherwise the first
    settlement, whose head is the same shape with buildings after it.
    """
    ss = sf.of_kind("settlement")
    bare = [n for n in ss if not sf.children_of(n, "building")]
    return (bare or ss or [None])[0]


def _village_population(sf: StratFile) -> int:
    """The median population the file's own villages start with."""
    got = sorted(int(str(n.get("population")).strip())
                 for n in sf.of_kind("settlement")
                 if str(n.get("level") or "") == NEW_LEVEL
                 and is_int(n.get("population")))
    return got[len(got) // 2] if got else NEW_POPULATION


def _commonest(sf: StratFile, key: str) -> str:
    """The value the file gives ``key`` most often - ``default_set``, measured."""
    counts: Dict[str, int] = {}
    for n in sf.of_kind("settlement"):
        v = str(n.get(key) or "")
        if v:
            counts[v] = counts.get(v, 0) + 1
    return max(sorted(counts), key=lambda v: counts[v]) if counts else ""


def new_block(sf: StratFile, region: str, creator: str,
              kind: str = "city") -> List[str]:
    """A new settlement block, in the shape this file already writes them.

    The shape is copied line for line from a real block in the same file - its
    indents, its brace lines, the blank line vanilla and both installed mods put
    after ``region`` - and only the values are this settlement's. The template's
    comments are not carried, because a comment on somebody else's block says
    something about that block. A file with no settlement at all to copy gets
    the shape all three installs write, which is tab-indented.
    """
    values = {
        "level": NEW_LEVEL,
        "region": region,
        "year_founded": "0",
        "population": str(_village_population(sf)),
        "plan_set": _commonest(sf, "plan_set") or "default_set",
        "faction_creator": creator,
    }
    header = "settlement" if kind == "city" else f"settlement {kind}"
    tpl = _template(sf)
    if tpl is None:
        return [header, "{"] + [f"\t{k} {v}" for k, v in values.items()] + ["}"]

    first_building = min((b.start for b in sf.children_of(tpl, "building")),
                         default=tpl.end)
    out: List[str] = []
    wrote = set()
    for i in range(tpl.start, first_building):
        line = sf.lines[i]
        word = _clean(line).split(" ", 1)[0].lower()
        if i == tpl.start:
            out.append(indent_of(line) + header)
        elif word in values and word not in wrote:
            out.append(f"{indent_of(line)}{word} {values[word]}")
            wrote.add(word)
        elif word in ("{", ""):
            out.append(line.rstrip() if word else "")
        # anything else on a template's head is that settlement's own business
    inner = next((indent_of(sf.lines[at]) for at in tpl.field_lines.values()),
                 "\t")
    for key, value in values.items():               # a field the template lacked
        if key not in wrote:
            out.append(f"{inner}{key} {value}")
    while out and not out[-1].strip():
        out.pop()                 # DaC's blank line before its buildings, not ours
    out.append(indent_of(sf.lines[tpl.end]) + "}")
    return out


def plan_new_settlement(sf: StratFile, region: str, owner: str,
                        creator: str) -> Tuple[str, List[str]]:
    """``(text, errors)``: the whole file with one settlement block added.

    The block goes **last** in the owner's faction block, never first, because
    the first settlement in a faction block is that faction's capital (the
    module docstring has the nineteen that say so) and a province somebody has
    just painted is not a capital anybody asked to move.

    Read back before it is handed over, with the same guard a settlement edit
    gets: the file must hold exactly one more settlement, every other block
    must be the text it was, and the new one must land in the faction it was
    given to. A writer that inserts is a writer that can land inside the wrong
    brace, and that is found here rather than at campaign start.
    """
    errors: List[str] = []
    if find_settlement(sf, region) is not None:
        return "", [f"a settlement in {region} is already in this file"]
    faction = sf.faction(owner)
    if faction is None:
        return "", [f"{owner} has no faction block in this file, so it cannot "
                    f"start holding anything"]
    at = insert_at(sf, faction, "last")
    block = new_block(sf, region, creator)
    lines = list(sf.lines)
    # The blank line that separates it travels with it, the rhythm detach_span
    # keeps on a move: in front of whatever it lands before.
    lines[at:at] = block + [""]
    text = serialise(sf, lines)
    done = campstrat.parse_strat(text)

    was, now = sf.counts(), done.counts()
    for kind_ in sorted(set(was) | set(now)):
        want = was.get(kind_, 0) + (1 if kind_ == "settlement" else 0)
        if now.get(kind_, 0) != want:
            errors.append(_i18n.msg("eng.stratedit.adding_one_settlement_would_leave_record", "adding one settlement would leave {now} {kind_} record(s) where there should be {want}", now=now.get(kind_, 0), kind_=kind_, want=want))
    if sf.rosters != done.rosters or sf.globals != done.globals:
        errors.append(_i18n.msg("eng.stratedit.adding_a_settlement_would_change_the", "adding a settlement would change the campaign's header, which it has no business touching"))
    (a, a_odd), (b, b_odd) = blocks_by_region(sf), blocks_by_region(done)
    low = region.strip().lower()
    if set(b) != set(a) | {low} or a_odd != b_odd:
        errors.append(_i18n.msg("eng.stratedit.adding_a_settlement_would_change_which", "adding a settlement would change which provinces the campaign holds beyond the one being added"))
    elif any(a[k] != b[k] for k in a):
        errors.append(_i18n.msg("eng.stratedit.adding_a_settlement_would_rewrite_a", "adding a settlement would rewrite a block it was not adding"))
    node = find_settlement(done, region)
    home = faction_of(done, node) if node is not None else None
    if home is None or str(home.get("name") or home.name).lower() != owner.lower():
        errors.append(_i18n.msg("eng.stratedit.the_new_block_would_not_land", "the new block would not land inside {owner}'s faction block", owner=owner))
    return ("" if errors else text), errors


# ---------------------------------------------------------------------------
# the plan


@dataclass
class StratPlan:
    """One settlement's save, worked out without touching the disk."""

    mod: object = None
    campaign: str = ""
    region: str = ""
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    findings: List[dict] = field(default_factory=list)
    #: the whole file as it would be written - empty when nothing would change
    text: str = ""
    #: the settlement's new lines, for the preview
    block: str = ""
    #: what moved, said in one line, or ``""`` when the block stayed put
    moved: str = ""
    #: the faction the settlement now belongs to, set only when it changed
    owner_to: str = ""
    #: what the capital of each faction involved becomes
    capitals: List[str] = field(default_factory=list)
    path: Optional[Path] = None

    def summary(self) -> str:
        head = (f"edit settlement {self.region} in "
                f"{getattr(self.mod, 'name', '?')}/{self.campaign} "
                f"({len(self.changes)} change(s))")
        return "\n".join([head] + [f"  {c}" for c in self.changes])

    def payload(self) -> dict:
        return {"region": self.region, "campaign": self.campaign,
                "changes": list(self.changes), "warnings": list(self.warnings),
                "errors": list(self.errors), "findings": list(self.findings),
                "block": self.block, "moved": self.moved,
                "owner_to": self.owner_to,
                "capitals": list(self.capitals),
                "ok": not self.errors and bool(self.text)}


def serialise(sf: StratFile, lines: List[str]) -> str:
    """A new set of lines in the file's own newline and trailing-newline shape."""
    return (sf.newline.join(lines)
            + (sf.newline if sf.trailing_newline else ""))


def blocks_by_region(sf: StratFile) -> Tuple[Dict[str, str], List[str]]:
    """Every settlement's own text, keyed by the province it stands in.

    The guard below compares two of these. It is the whole byte-exactness claim
    turned into something the writer can check on itself before it writes,
    rather than something only the suite finds out about afterwards.

    A block with no ``region`` line at all has no key and cannot have one: it is
    a defect 16f reports, this writer will not touch it, and numbering it by
    where it happens to sit would make a move look like a rewrite. Those come
    back as a second list, compared as a set of texts rather than by name. No
    installed campaign has one - 316 blocks, all named - and the list is here so
    that the first mod that does gets an honest answer rather than a confident
    wrong one.
    """
    named: Dict[str, str] = {}
    nameless: List[str] = []
    for n in sf.of_kind("settlement"):
        text = "\n".join(sf.lines[n.start:n.end + 1])
        key = str(n.get("region") or "").strip().lower()
        if key:
            named[key] = text
        else:
            nameless.append(text)
    return named, sorted(nameless)


def _guard(before: StratFile, after: StratFile, region: str) -> List[str]:
    """What the edit did that it was never asked to do.

    Cheap, and it catches the two mistakes this kind of writer actually makes:
    a brace miscounted, so a settlement swallows the one below it, and a move
    that lands inside another block. Both show up here as a count that changed
    or a settlement whose text is not what it was, and both are refused before
    anything reaches the disk.
    """
    out: List[str] = []
    was, now = before.counts(), after.counts()
    for kind in sorted(set(was) | set(now)):
        if kind in ("building", "garrison"):   # the two this phase may change
            continue
        if was.get(kind, 0) != now.get(kind, 0):
            out.append(f"this would leave {now.get(kind, 0)} {kind} record(s) "
                       f"where the file has {was.get(kind, 0)}, and 16h edits "
                       f"one settlement")
    if before.rosters != after.rosters:
        out.append("this would change the playable, unlockable or nonplayable "
                   "lists, which no settlement edit does")
    if before.globals != after.globals:
        out.append("this would change the campaign's own header values")

    (a, a_odd), (b, b_odd) = blocks_by_region(before), blocks_by_region(after)
    if set(a) != set(b):
        gone = sorted(set(a) - set(b))
        got = sorted(set(b) - set(a))
        out.append("this would leave the campaign holding a different set of "
                   "provinces"
                   + (f" (lost {', '.join(gone[:4])})" if gone else "")
                   + (f" (gained {', '.join(got[:4])})" if got else ""))
        return out
    if a_odd != b_odd:
        out.append(f"this would rewrite one of the {len(a_odd)} settlement "
                   f"block(s) that name no province at all, which is a defect "
                   f"to fix rather than a block to edit")
        return out
    low = region.strip().lower()
    changed = [k for k in a if k != low and a[k] != b[k]]
    if changed:
        out.append(f"this would rewrite {len(changed)} settlement block(s) "
                   f"nobody asked it to, starting with {changed[0]}")
    return out


def _describe(before: dict, after: dict) -> List[str]:
    """What changed, said the way somebody would say it out loud."""
    out: List[str] = []
    if before["kind"] != after["kind"]:
        out.append(f"kind: {before['kind']} -> {after['kind']}")
    if before["level"] != after["level"]:
        tier = (f" ({CASTLE_TIER.get(after['level'], '')})"
                if after["kind"] == "castle" else "")
        out.append(f"level: {before['level'] or '(none)'} -> "
                   f"{after['level'] or '(none)'}{tier}")
    for slot in ("year_founded", "population", "plan_set", "faction_creator"):
        if before[slot] != after[slot]:
            out.append(f"{slot.replace('_', ' ')}: {before[slot] or '(none)'}"
                       f" -> {after[slot] or '(none)'}")
    was = [f"{line} {level}" for line, level in before["buildings"]]
    now = [f"{line} {level}" for line, level in after["buildings"]]
    if was != now:
        gone = [b for b in was if b not in now]
        got = [b for b in now if b not in was]
        if got:
            out.append("buildings added: " + ", ".join(got))
        if gone:
            out.append("buildings removed: " + ", ".join(gone))
        if not got and not gone:
            out.append(f"buildings reordered ({len(now)} of them)")
    return out


#: What a settlement whose ``region`` line stopped naming its province is
#: told. The line is the settlement's identity and four other files point at
#: it, so the edit is refused rather than left to be found at campaign start.
_LOST_REGION = (
    "after this edit nothing in the file stands in {region} any more. A "
    "settlement's `region` line is its identity: descr_regions.txt, the "
    "campaign script and the win conditions all name it")


def _snapshot(sf: StratFile, node: Node) -> dict:
    return {
        "kind": str(node.get("settlement_type") or "city"),
        "level": str(node.get("level") or ""),
        "year_founded": node.get("year_founded"),
        "population": node.get("population"),
        "plan_set": str(node.get("plan_set") or ""),
        "faction_creator": str(node.get("faction_creator") or ""),
        "buildings": [(b.name or "", str(b.get("level") or ""))
                      for b in sf.children_of(node, "building")],
    }


def plan_settlement(mod, facts, body: dict) -> StratPlan:
    """Work out the whole new ``descr_strat.txt`` for one settlement's save.

    ``body`` is ``{region, edits, buildings, owner, place, raw_block}``.
    ``edits`` are the form's boxes, ``buildings`` is the whole list in the order
    the panel shows it, ``owner`` and ``place`` are where the block should end
    up, and ``raw_block`` is text somebody hand-edited in the Code View, which
    wins over ``edits`` and ``buildings`` and reaches disk verbatim, the ruling
    every other editor in this toolkit makes.

    **The file is re-read here rather than taken from ``facts``.** The fact
    table is a cache, and a writer that writes out of a cache writes over
    whatever changed on disk since it was filled. ``facts`` is still used for
    the one thing it is: the vocabulary the findings are measured against.

    Nothing is written. What comes back is the whole file as it would be, the
    block as it would read, and the reasons it would be refused.
    """
    from .campmap import MapError

    campaign = str(body.get("campaign") or "") or facts.campaign
    p = StratPlan(mod=mod, campaign=campaign,
                  region=str(body.get("region") or "").strip())
    try:
        sf = campstrat.read_strat(mod, campaign)
    except (OSError, ValueError, MapError) as exc:
        p.errors.append(str(exc))
        return p
    p.path = sf.path

    node = find_settlement(sf, p.region)
    if node is None:
        p.errors.append(_i18n.msg("eng.stratedit.no_settlement_in_s_descr_strat", "no settlement in {campaign}'s descr_strat.txt stands in {region}", campaign=campaign, region=repr(p.region)))
        return p
    faction = faction_of(sf, node)
    if faction is None:
        p.errors.append(_i18n.msg("eng.stratedit.the_settlement_in_is_not_inside", "the settlement in {region} is not inside any faction block, so there is nobody to save it for", region=p.region))
        return p
    source = str(faction.get("name") or faction.name)
    before = _snapshot(sf, node)

    # -- 1) the block itself
    raw = str(body.get("raw_block") or "")
    if raw.strip():
        block = split_block(raw)
        head = _clean(block[0]) if block else ""
        if not head.lower().startswith("settlement"):
            p.errors.append(
                _i18n.msg("eng.stratedit.a_settlement_block_opens_with_the", "a settlement block opens with the word `settlement`, on its own or followed by `castle`. This one opens with {head}", head=repr(head)))
            return p
        depth = sum(_clean(ln).count("{") - _clean(ln).count("}") for ln in block)
        if depth:
            p.errors.append(
                _i18n.msg("eng.stratedit.the_braces_in_this_block_do", "the braces in this block do not balance ({depth:+d}), so everything below it would be read as part of it", depth=depth))
            return p
    else:
        want = body.get("buildings")
        buildings = None if want is None else [
            (str(b.get("line") or "").strip(), str(b.get("level") or "").strip())
            for b in want]
        block = render_block(sf, node, body.get("edits") or {}, buildings)

    lines = sf.lines[:node.start] + block + sf.lines[node.end + 1:]

    # -- 2) where the block sits
    owner = str(body.get("owner") or "").strip()
    place = str(body.get("place") or "").strip().lower()
    place = place if place in ("first", "last") else ""
    if owner or place:
        # The tree is rebuilt here rather than patched, and that is deliberate:
        # a move needs spans that agree with the lines it is moving, and the
        # block above may have changed how many lines there are and where every
        # brace after it sits. A parse costs a fifth of a second on the largest
        # campaign installed; a stale span costs somebody their campaign. When
        # nothing moves this parse is skipped, because step 3 does it anyway.
        mid = campstrat.parse_strat(serialise(sf, lines))
        node2 = find_settlement(mid, p.region)
        if node2 is None:
            p.errors.append(_LOST_REGION.format(region=p.region))
            return p
        dest_name = owner or source
        dest = mid.faction(dest_name)
        if dest is None:
            p.errors.append(
                _i18n.msg("eng.stratedit.has_no_faction_block_in_s", "{dest_name} has no faction block in {campaign}'s descr_strat.txt, so it cannot be given a province. Creating a faction is 16j; cloning one that already works is what the Factions screen does today", dest_name=dest_name, campaign=campaign))
            return p
        src2 = faction_of(mid, node2)
        same = src2 is not None and dest.start == src2.start
        if not place:
            place = "" if same else "last"
        if place:
            held = mid.children_of(dest, "settlement")
            at = insert_at(mid, dest, place, skip=node2 if same else None)
            span = detach_span(mid, node2, src2) if src2 is not None \
                else (node2.start, node2.end)
            if span[0] <= at <= span[1] + 1:
                at = span[1] + 1                  # already where it is going
            lines = move_lines(mid.lines, span, at)
            if not same:
                p.moved = f"{source} -> {dest_name}"
                p.owner_to = dest_name
            elif place == "first":
                p.moved = f"moved to the front of {dest_name}'s block"
            elif held and held[0] is node2:
                p.moved = f"no longer {source}'s first settlement"

    # -- 3) read back exactly what would be written, and check that
    text = serialise(sf, lines)
    done = campstrat.parse_strat(text)
    node3 = find_settlement(done, p.region)
    if node3 is None:
        p.errors.append(_LOST_REGION.format(region=p.region))
        return p
    p.errors += _guard(sf, done, p.region)
    if p.errors:
        return p

    voc = Vocabulary(facts, done)
    after = _snapshot(done, node3)
    p.block = "\n".join(done.lines[node3.start:node3.end + 1])
    p.findings = check_settlement(voc, after["kind"], after["level"],
                                  after["population"], after["year_founded"],
                                  after["buildings"])
    p.errors += [f["message"] for f in p.findings if f["fatal"]]
    p.warnings += [f["message"] for f in p.findings if not f["fatal"]]
    p.changes = _describe(before, after)
    if p.moved:
        p.changes.append(f"owner: {p.moved}")
    p.warnings += _owner_warnings(sf, done, p, source)
    p.capitals = _capital_notes(sf, done, p, source)

    p.text = "" if text == sf.serialise() else text
    if not p.text and not p.errors:
        p.errors.append(_i18n.msg("eng.stratedit.nothing_to_change", "nothing to change"))
    return p


def _owner_warnings(before: StratFile, after: StratFile, p: StratPlan,
                    source: str) -> List[str]:
    """The two things a move does that nobody asked it to do.

    A faction stripped of its last province is not an error, because a mod may
    well want one that starts with nothing and emerges by script, but it is
    never worth finding out about in game. And ``faction_creator`` is what
    decides whose architecture a settlement is built in, so a city that changes
    hands goes on looking like its old owner's until that is changed too.
    """
    out: List[str] = []
    if not p.owner_to:
        return out
    old, new = before.faction(source), after.faction(source)
    if old is not None and new is not None \
            and settlements_of(before, old) and not settlements_of(after, new):
        out.append(f"{source} is left holding no settlement at all, so the "
                   f"campaign opens with it already destroyed unless a script "
                   f"gives it one.")
    node = find_settlement(after, p.region)
    creator = str(node.get("faction_creator") or "") if node is not None else ""
    if creator and creator.lower() == source.lower():
        out.append(f"faction_creator is still {creator}, which is what decides "
                   f"the settlement's own architecture. It changes hands and "
                   f"goes on looking {creator}.")
    return out


def _capital_notes(before: StratFile, after: StratFile, p: StratPlan,
                   source: str) -> List[str]:
    """Which faction's capital this save moves, said before it is saved.

    Only the factions the edit touches are looked at, and only when the answer
    changed. A note per faction per save, rather than a table of every capital
    on the map saying the same thing every time.
    """
    out: List[str] = []
    names = {source}
    node = find_settlement(after, p.region)
    if node is not None:
        f = faction_of(after, node)
        if f is not None:
            names.add(str(f.get("name") or f.name))
    for name in sorted(names):
        old_f, new_f = before.faction(name), after.faction(name)
        if old_f is None or new_f is None:
            continue
        was, now = capital_of(before, old_f), capital_of(after, new_f)
        if was != now:
            out.append(f"{name}'s capital: {was or '(none)'} -> "
                       f"{now or '(none)'}")
    return out


# ---------------------------------------------------------------------------
# the save


def apply_settlement(p: StratPlan) -> dict:
    """Write a planned save, with the same backups and undo as any other job.

    The old ``descr_strat.txt`` goes to ``config/backups/<id>/data/…`` and the
    manifest goes in the transfer log, so the Log's Undo puts it back
    byte-exact.

    **``map.rwm`` is not deleted here, and that is a decision rather than an
    oversight.** The region editor deletes it because it writes
    ``descr_regions.txt``, which is one of the files the compiled map is built
    out of; the campaign file is not. ``descr_strat.txt`` is read fresh every
    time a campaign starts, which is why a mod's own author can move an army
    and see it moved without waiting for the map to rebuild. Deleting the
    binary here would cost a recompile on the next load and change nothing.
    """
    import shutil
    import time

    from . import config
    from .keyblock import write_text
    from .logutil import file_op, log

    if p.errors:
        raise ValueError(_i18n.msg("eng.stratedit.cannot_apply", "cannot apply: {why}", why="; ".join(p.errors)))
    if not p.text:
        raise ValueError(_i18n.msg("eng.stratedit.nothing_to_change", "nothing to change"))
    mod = p.mod
    rel = f"{campstrat.CAMPAIGN_DIR_REL}/{p.campaign}/{campstrat.STRAT_NAME}"
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": [],
                                      "deleted": []}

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
    write_text(target, p.text, campstrat.ENCODING)
    file_op("WRITE", target, f"{len(p.text)} bytes")

    rec = {
        "id": tid,
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "campmap",
        "action": "settlement",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": p.region, "resolved_type": p.region,
        "options": {"campaign": p.campaign, "moved": p.moved},
        "applied": True, "undone": False, "note": "",
        "summary": p.summary(),
        "warnings": list(p.warnings) + list(p.capitals),
        "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("SETTLE %s in %s/%s - %d change(s), id=%s",
             p.region, mod.name, p.campaign, len(p.changes), tid)
    return {"id": tid, "region": p.region, "campaign": p.campaign,
            "record": rec}


# ---------------------------------------------------------------------------
# B2 (Phase 61): take a settlement out, put one in, bring one from another mod


def _read_back(before: StratFile, text: str, gone: str = "", added: str = "") -> List[str]:
    """The guard a create has, for any change of which provinces are held:
    exactly one settlement fewer or more, every other block the text it was,
    the header and rosters untouched."""
    errors: List[str] = []
    done = campstrat.parse_strat(text)
    was, now = before.counts(), done.counts()
    delta = (1 if added else 0) - (1 if gone else 0)
    for kind_ in sorted(set(was) | set(now)):
        if kind_ in ("building", "garrison"):
            continue                    # a settlement's buildings and garrison go with it
        want = was.get(kind_, 0) + (delta if kind_ == "settlement" else 0)
        if now.get(kind_, 0) != want:
            errors.append(_i18n.msg("eng.stratedit.this_would_leave_record_s_where", "this would leave {now} {kind_} record(s) where there should be {want}", now=now.get(kind_, 0), kind_=kind_, want=want))
    if before.rosters != done.rosters or before.globals != done.globals:
        errors.append(_i18n.msg("eng.stratedit.this_would_change_the_campaigns_header", "this would change the campaign's header, which it has no business touching"))
    (a, a_odd), (b, b_odd) = blocks_by_region(before), blocks_by_region(done)
    keep = set(a) - ({gone.lower()} if gone else set())
    want_keys = keep | ({added.lower()} if added else set())
    if set(b) != want_keys or a_odd != b_odd:
        errors.append(_i18n.msg("eng.stratedit.this_would_change_which_provinces_the", "this would change which provinces the campaign holds beyond the one asked about"))
    elif any(a[k] != b[k] for k in keep):
        errors.append(_i18n.msg("eng.stratedit.this_would_rewrite_a_settlement_block", "this would rewrite a settlement block it was not asked to"))
    return errors


def plan_delete_settlement(mod, facts, body: dict) -> StratPlan:
    """The settlement in ``body["region"]`` taken out of ``descr_strat.txt``.

    The province stays on the map with nobody's settlement in it. Vanilla ships
    one like that - Durazzo, which no settlement block claims - and the map
    checker reports such a province as a note (``strat.region_unowned``), so this
    is allowed and said. What it does to its owner is said too: the capital
    moving to the next settlement in the block, or the faction left holding
    nothing, which opens the campaign already destroyed unless a script gives it
    one (the move's own warning, :func:`_owner_warnings`)."""
    from .campmap import MapError
    campaign = str(body.get("campaign") or "") or facts.campaign
    p = StratPlan(mod=mod, campaign=campaign, region=str(body.get("region") or "").strip())
    try:
        sf = campstrat.read_strat(mod, campaign)
    except (OSError, ValueError, MapError) as exc:
        p.errors.append(str(exc))
        return p
    p.path = sf.path
    node = find_settlement(sf, p.region)
    if node is None:
        p.errors.append(_i18n.msg("eng.stratedit.no_settlement_in_s_descr_strat", "no settlement in {campaign}'s descr_strat.txt stands in {region}", campaign=campaign, region=repr(p.region)))
        return p
    faction = faction_of(sf, node)
    owner = str(faction.get("name") or faction.name) if faction is not None else ""
    span = detach_span(sf, node, faction) if faction is not None else (node.start, node.end)
    lines = sf.lines[:span[0]] + sf.lines[span[1] + 1:]
    text = serialise(sf, lines)
    p.errors += _read_back(sf, text, gone=p.region)
    if p.errors:
        return p
    done = campstrat.parse_strat(text)
    snap = _snapshot(sf, node)
    p.changes.append(f"- the {snap['level'] or 'settlement'} in {p.region}"
                     + (f", held by {owner}" if owner else "")
                     + (f", with {len(snap['buildings'])} building(s)" if snap["buildings"] else ""))
    p.block = "\n".join(sf.lines[node.start:node.end + 1])
    if owner:
        new = done.faction(owner)
        if new is not None and not settlements_of(done, new):
            p.warnings.append(_i18n.msg("eng.stratedit.is_left_holding_no_settlement_at", "{owner} is left holding no settlement at all, so the campaign opens with it already destroyed unless a script gives it one.", owner=owner))
        p.capitals = _capital_notes(sf, done, p, owner)
    p.warnings.append(_i18n.msg("eng.stratedit.stays_on_the_map_with_no", "{region} stays on the map with no settlement in it. Vanilla ships one like that (Durazzo); Health lists such a province as a note.", region=p.region))
    p.text = text
    return p


def _declared(facts) -> set:
    """The provinces the map declares, from the fact table's map; empty (no
    check) when there is none to ask."""
    try:
        return {r.name.lower() for r in facts.cm.regions.records}
    except AttributeError:
        return set()


def plan_create_settlement(mod, facts, body: dict) -> StratPlan:
    """A village for a province that has none, held by ``body["owner"]`` - B1's
    writer (:func:`plan_new_settlement`) behind the settlement panel."""
    from .campmap import MapError
    campaign = str(body.get("campaign") or "") or facts.campaign
    p = StratPlan(mod=mod, campaign=campaign, region=str(body.get("region") or "").strip())
    owner = str(body.get("owner") or "").strip()
    try:
        sf = campstrat.read_strat(mod, campaign)
    except (OSError, ValueError, MapError) as exc:
        p.errors.append(str(exc))
        return p
    p.path = sf.path
    if not owner:
        p.errors.append(_i18n.msg("eng.stratedit.a_new_settlement_needs_a_faction", "a new settlement needs a faction to hold it"))
        return p
    declared = _declared(facts)
    if declared and p.region.lower() not in declared:
        p.errors.append(_i18n.msg("eng.stratedit.is_not_a_province_in_this", "{region} is not a province in this map's descr_regions.txt", region=p.region))
        return p
    text, errs = plan_new_settlement(sf, p.region, owner,
                                     str(body.get("creator") or owner).strip())
    p.errors += errs
    if p.errors:
        return p
    done = campstrat.parse_strat(text)
    node = find_settlement(done, p.region)
    p.block = "\n".join(done.lines[node.start:node.end + 1]) if node is not None else ""
    p.changes.append(f"+ a {NEW_LEVEL} in {p.region}, held by {owner}")
    p.capitals = _capital_notes(sf, done, p, owner)
    p.text = text
    return p


def plan_copy_settlement(src_mod, src_facts, dst_mod, dst_facts, body: dict) -> StratPlan:
    """A settlement brought from one mod's campaign into another's.

    ``body``: ``{region, campaign, to_campaign, owner}``. The province has to be
    one the destination map declares, under the same name. If the destination
    already has a settlement there, that block is filled with the source's
    level, population, founding year, kind and buildings, and keeps its own
    owner and place; if it has none, one is created for ``owner`` first (B1's
    writer) and filled the same way. Either way the block is written in the
    destination file's own shape by :func:`render_block`.

    **A building the destination's EDB does not declare is left out and
    named**, because a ``type`` line naming a building the mod lacks is a
    campaign that does not start, and nothing the copy could do would make the
    other mod have it."""
    from .campmap import MapError
    campaign = str(body.get("to_campaign") or "") or dst_facts.campaign
    p = StratPlan(mod=dst_mod, campaign=campaign, region=str(body.get("region") or "").strip())
    try:
        src_sf = campstrat.read_strat(src_mod, str(body.get("campaign") or "") or src_facts.campaign)
        sf = campstrat.read_strat(dst_mod, campaign)
    except (OSError, ValueError, MapError) as exc:
        p.errors.append(str(exc))
        return p
    p.path = sf.path
    src_node = find_settlement(src_sf, p.region)
    if src_node is None:
        p.errors.append(_i18n.msg("eng.stratedit.has_no_settlement_in", "{getattr} has no settlement in {region}", getattr=getattr(src_mod, 'name', '?'), region=p.region))
        return p
    declared = _declared(dst_facts)
    if declared and p.region.lower() not in declared:
        p.errors.append(_i18n.msg("eng.stratedit.s_map_has_no_province_called", "{getattr}'s map has no province called {region}, so there is nowhere for it to go", getattr=getattr(dst_mod, 'name', '?'), region=p.region))
        return p
    snap = _snapshot(src_sf, src_node)
    voc = Vocabulary(dst_facts, sf)
    kept, dropped = [], []
    for line, level in snap["buildings"]:
        info = voc.levels.get(level)
        ok = info is not None and info.line == line and (info.declared or not voc.have_edb)
        (kept if ok else dropped).append((line, level))
    working, added = sf, ""
    node = find_settlement(sf, p.region)
    if node is None:
        owner = str(body.get("owner") or "").strip()
        if not owner:
            p.errors.append(_i18n.msg("eng.stratedit.holds_nothing_in_name_the_faction", "{getattr} holds nothing in {region}; name the faction that should", getattr=getattr(dst_mod, 'name', '?'), region=p.region))
            return p
        creator = snap["faction_creator"] if snap["faction_creator"] in voc.factions else owner
        text, errs = plan_new_settlement(sf, p.region, owner, creator)
        p.errors += errs
        if p.errors:
            return p
        working, added = campstrat.parse_strat(text), p.region
        node = find_settlement(working, p.region)
    edits = {"level": snap["level"], "population": snap["population"],
             "year_founded": snap["year_founded"], "settlement_type": snap["kind"]}
    edits = {k: v for k, v in edits.items() if v not in (None, "")}
    block = render_block(working, node, edits, kept)
    lines = working.lines[:node.start] + block + working.lines[node.end + 1:]
    text = serialise(working, lines)
    if added:
        p.errors += _read_back(sf, text, added=p.region)
    else:
        p.errors += _guard(sf, campstrat.parse_strat(text), p.region)
    if p.errors:
        return p
    done = campstrat.parse_strat(text)
    node3 = find_settlement(done, p.region)
    after = _snapshot(done, node3)
    p.block = "\n".join(done.lines[node3.start:node3.end + 1])
    p.findings = check_settlement(Vocabulary(dst_facts, done), after["kind"], after["level"],
                                  after["population"], after["year_founded"], after["buildings"])
    p.errors += [f["message"] for f in p.findings if f["fatal"]]
    p.warnings += [f["message"] for f in p.findings if not f["fatal"]]
    p.changes.append(("+ " if added else "") + f"{p.region}: the {snap['level']} from "
                     f"{getattr(src_mod, 'name', '?')}, {len(kept)} building(s)")
    if dropped:
        p.warnings.append(_i18n.msg("eng.stratedit.buildings_left_out_not_declared", "{count} building(s) left out, because {mod}'s buildings do not declare them: {buildings}", count=len(dropped), mod=getattr(dst_mod, 'name', '?'), buildings=", ".join(f"{a} {b}" for a, b in dropped[:8])))
    p.text = "" if text == sf.serialise() else text
    if not p.text and not p.errors:
        p.errors.append(_i18n.msg("eng.stratedit.nothing_to_change", "nothing to change"))
    return p
