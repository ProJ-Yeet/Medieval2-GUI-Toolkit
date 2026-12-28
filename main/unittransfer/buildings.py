"""Parser + surgical editor for ``data/export_descr_buildings.txt`` (the EDB).

The EDB is the settlement-building database. It is a brace-nested tree of
*building lines* - a group of buildings that upgrade into one another::

    building cannon
    {
        convert_to castle_cannon
        levels gunsmith cannon_maker cannon_foundry royal_arsenal
        {
            gunsmith city requires factions { northern_european, } and event_counter gunpowder_discovered 1
            {
                convert_to 0
                capability
                {
                    recruit_pool "NE Bombard"  1  0.4  3  0  requires factions { england, }
                    armour 1
                }
                material wooden
                construction 3
                cost 800
                settlement_min city
                upgrades
                {
                    cannon_maker
                }
            }
            ...
        }
        plugins
        {
        }
    }

So the nesting is::

    building <line>            -> BuildingLine
      levels <a> <b> <c>       -> the upgrade order
      { <level> ... }          -> LevelBlock, one per name in `levels`
          capability { ... }   -> Capability lines (recruit_pool, armour, …)
          faction_capability { ... }
          upgrades { ... }     -> which level(s) this one upgrades into
      plugins <names> { ... }  -> Plugin (a legacy sub-building, no capabilities)

Non-destructive by construction
-------------------------------
Same rule as :mod:`unittransfer.sounds`: the file is kept as its **verbatim
lines** and every edit is a splice of a known line range. That matters more here
than anywhere else in the tool - Divide and Conquer's EDB is 17.5k lines whose
``recruit_pool`` lines carry hand-written trailing comments
(``;ok old_pool=2 new_pool=2 (Orc infantry T4 @ T5)``), the indentation mixes
tabs and spaces line by line, and a re-emitted file would lose all of it. Nothing
outside the spliced range is ever rewritten.

Localisation lives in ``data/text/export_buildings.txt``, which is the same
UTF-16 keyed format as ``export_units.txt`` but with ``_desc`` / ``_desc_short``
suffixes instead of ``_descr`` / ``_descr_short``.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import (bldreach, rome, config, edbvocab, edu as edu_mod, eop, localization,
               minorfiles, modeldb as modeldb_mod, stringsbin)
from .logutil import counted, file_op, fingerprint, log
from . import i18n as _i18n
from . import modeltext

#: EDB is plain 8-bit text, like the EDU - latin-1 round-trips every byte.
ENCODING = "latin-1"

#: Path of the EDB relative to a mod's ``data/`` folder.
EDB_REL = "export_descr_buildings.txt"

#: Path of the building localisation relative to ``data/``.
LOC_REL = "text/export_buildings.txt"

#: The settlement types a level line may be pinned to. Omitted = both.
SETTLEMENT_TYPES = ("city", "castle")

#: Settlement sizes, smallest first - what ``settlement_min`` names.
SETTLEMENT_LEVELS = ("village", "town", "large_town", "city", "large_city", "huge_city")

#: Scalar keys inside a level block (everything that is not a nested block).
LEVEL_SCALARS = ("convert_to", "material", "construction", "cost",
                 "settlement_min", "settlement_max", "year_available")

#: Nested blocks inside a level block.
LEVEL_BLOCKS = ("capability", "faction_capability", "upgrades")

#: Capability keywords that take a ``bonus <n>`` argument rather than a bare
#: number. Kept so the editor can offer the right widget (and so a value typed
#: into the number box is written back in the shape the game expects).
BONUS_CAPS = frozenset({
    "free_upkeep", "happiness_bonus", "law_bonus", "trade_base_income_bonus",
    "recruitment_cost_bonus_naval", "population_health_bonus",
    "population_growth_bonus", "population_loyalty_bonus", "retrain_cost_bonus",
    "religion_level", "heavy_cavalry_bonus", "construction_cost_bonus_stone",
    "construction_cost_bonus_wooden", "construction_time_bonus_defensive",
    "construction_time_bonus_other", "construction_time_bonus_religious",
    "income_bonus", "taxable_income_bonus", "trade_level_bonus",
    "recruits_exp_bonus", "recruits_morale_bonus",
    # from the reference tool's capability sheet - see docs/upstream/audit-edb.md
    "construction_cost_bonus_defensive", "construction_cost_bonus_military",
    "construction_cost_bonus_other", "construction_cost_bonus_religious",
    "construction_time_bonus_military", "construction_time_bonus_stone",
    "construction_time_bonus_wooden",
})

#: What each capability keyword does, for the editor's tooltips. From the TWC
#: guide "A Guide to the export_descr_buildings.txt file" (Dol Guldur) plus the
#: keywords the installed mods actually use.
CAP_HELP: Dict[str, str] = {
    "recruit_pool": "Lets this building train a unit. Values: starting points, points gained per turn, maximum points, starting experience (0-9).",
    "wall_level": "Settlement walls. 0 wooden palisade, 1 wooden wall, 2 stone, 3 large stone, 4 huge stone.",
    "tower_level": "Settlement towers. 1 arrow, 2 ballista, 3 cannon.",
    "gate_strength": "Gate strength. 1 reinforced, 2 iron.",
    "free_upkeep": "Supports this many militia units free of charge.",
    "happiness_bonus": "Public order through happiness, 5% per point.",
    "law_bonus": "Public order through law, 5% per point.",
    "population_loyalty_bonus": "No effect of its own - the game prints its line, 5% per point, and does nothing else with it. Mods reword the line to show something else.",
    "recruitment_slots": "Extra recruitment slots in the settlement.",
    "stage_races": "Allows horse races (ceremonial sacrifices in the Americas campaign).",
    "stage_games": "Allows ceremonial dances (Americas campaign).",
    "armour": "Upgrades armour like a blacksmith. 1 padded/leather, 2 light mail, 3 heavy mail, 4 partial plate, 5 full plate, 6 advanced plate.",
    "trade_base_income_bonus": "Bonus on tradeable goods.",
    "trade_level_bonus": "Raises the settlement's trade level.",
    "trade_fleet": "Adds this many trade fleets.",
    "recruitment_cost_bonus_naval": "Ships cost 10% less per point.",
    "navy_bonus": "Experience bonus for cannon-armed ships trained here.",
    "agent": "Lets the building train an agent: agent <type> <level>. Types: spy, assassin, diplomat, admiral, princess, merchant, priest, heretic, witch, inquisitor.",
    "agent_limit": "Raises the cap for an agent type: agent_limit <type> <n>.",
    "road_level": "Road level in the province. 0 dirt, 1 paved, 2 highways.",
    "farming_level": "Raises farm level in the province.",
    "mine_resource": "Mining income. Vanilla mines are 4, mining networks 7.",
    "population_health_bonus": "Settlement health, 5% per point.",
    "population_growth_bonus": "Population growth, 0.5% per point.",
    "retrain_cost_bonus": "Retraining costs 10% less per point.",
    "weapon_missile_gunpowder": "Upgrades the weapons of gun-armed troops.",
    "weapon_artillery_gunpowder": "Upgrades gunpowder artillery.",
    "weapon_missile_mechanical": "Upgrades bows and crossbows.",
    "weapon_artillery_mechanical": "Upgrades mechanical artillery.",
    "weapon_naval_gunpowder": "Upgrades naval guns.",
    "weapon_projectile": "Upgrades gun-armed troops and gunpowder artillery.",
    "weapon_melee_blade": "Upgrades the weapons of melee troops.",
    "religion_level": "Conversion bonus for this building's religion, 5% per point.",
    "amplify_religion_level": "Multiplies the effect of religious buildings.",
    "pope_approval": "Sends a message about the Pope's approval when built.",
    "pope_disapproval": "Makes the Pope unhappy with your faction.",
    "heavy_cavalry_bonus": "Experience bonus for knights trained here.",
    "cavalry_bonus": "Experience bonus for all cavalry trained here.",
    "archer_bonus": "Experience bonus for all archers trained here.",
    "gun_bonus": "Experience bonus for gunpowder-armed troops.",
    "recruits_exp_bonus": "Experience bonus for every unit trained here.",
    "recruits_morale_bonus": "Morale bonus for every unit trained here.",
    "income_bonus": "Flat income bonus for the settlement.",
    "taxable_income_bonus": "The original game prints its line, 1% per point, and does nothing else with it; mods reword the line to show something else. M2EX also raises the settlement's tax by it.",
    "construction_cost_bonus_stone": "Stone buildings cost 1% less per point.",
    "construction_cost_bonus_wooden": "Wooden buildings cost 1% less per point.",
    "construction_time_bonus_defensive": "Defensive buildings are built faster.",
    "construction_time_bonus_other": "Other buildings are built faster.",
    "construction_time_bonus_religious": "Religious buildings are built faster.",
    # ---- taken from the reference tool's capability sheet (Phase 12) ----
    # Eleven keywords the engine reads that no installed mod happens to use.
    # Adopted as FIELDS, which is the rule: a keyword is engine vocabulary, and a
    # list built only from three mods' habits would keep every mod to those
    # habits. The four whose own source says they do nothing say so here, because
    # a keyword that silently does nothing is worse than a missing one.
    "construction_cost_bonus_defensive": "Core (settlement) buildings cost 1% less per point.",
    "construction_cost_bonus_other": "Buildings that are neither core nor temple_ cost 1% less per point.",
    "construction_cost_bonus_religious": "temple_ buildings cost 1% less per point.",
    "construction_cost_bonus_military": "No effect - the engine reads it and does nothing with it.",
    "construction_time_bonus_stone": "Stone buildings are built 1% faster per point.",
    "construction_time_bonus_wooden": "Wooden buildings are built 1% faster per point.",
    "construction_time_bonus_military": "No effect - the engine reads it and does nothing with it.",
    "gate_defences": "Boiling oil over the gate. 0 none, 1 oil.",
    "upgrade_bodyguard": "Lets generals' bodyguards be upgraded after the Marian reforms event.",
    "weapon_melee_simple": "Upgrades the weapons of melee troops that use blunt weapons.",
    "fire_risk": "No effect - the fire disaster was cut before Rome shipped.",
}

#: ``keyword -> (group, argument range)`` for the capability picker: what to
#: file it under and what the engine will accept. Groups come from the reference
#: tool's spreadsheet, which is the one thing in its EDB half that our own list
#: had nothing like - a flat alphabetical list of 60 keywords is a list you scan,
#: not one you choose from. A keyword absent here falls under "Other".
CAP_META: Dict[str, Tuple[str, str]] = {
    "recruit_pool": ("Recruitment", ""),
    "agent": ("Agents", "level 0-2"),
    "agent_limit": ("Agents", "1+"),
    "wall_level": ("Defence", "0-4"),
    "tower_level": ("Defence", "1-3"),
    "gate_strength": ("Defence", "0-2"),
    "gate_defences": ("Defence", "0-1"),
    "free_upkeep": ("Recruitment", "1+"),
    "recruitment_slots": ("Recruitment", "1+"),
    "recruitment_cost_bonus_naval": ("Recruitment", "1-2"),
    "recruits_exp_bonus": ("Recruitment", "1-5"),
    "recruits_morale_bonus": ("Recruitment", "1+"),
    "retrain_cost_bonus": ("Recruitment", "0-1"),
    "upgrade_bodyguard": ("Recruitment", "1+"),
    "happiness_bonus": ("Population", "1-25"),
    "law_bonus": ("Population", "1-25"),
    "population_health_bonus": ("Population", "1-25"),
    "population_growth_bonus": ("Population", "1-25"),
    "population_loyalty_bonus": ("Population", "1-25"),
    "stage_games": ("Population", "1-3"),
    "stage_races": ("Population", "1-2"),
    "fire_risk": ("Population", ""),
    "income_bonus": ("Economy", "1+"),
    "taxable_income_bonus": ("Economy", "1+"),
    "trade_base_income_bonus": ("Economy", "1+"),
    "trade_level_bonus": ("Economy", "1+"),
    "trade_fleet": ("Economy", "1+"),
    "farming_level": ("Economy", "1-3"),
    "mine_resource": ("Economy", "1+"),
    "road_level": ("Economy", "0-3"),
    "religion_level": ("Religion", "1+"),
    "amplify_religion_level": ("Religion", "1+"),
    "pope_approval": ("Religion", "1+"),
    "pope_disapproval": ("Religion", "1+"),
    "construction_cost_bonus_stone": ("Construction", "1-100"),
    "construction_cost_bonus_wooden": ("Construction", "1-100"),
    "construction_cost_bonus_defensive": ("Construction", "1-100"),
    "construction_cost_bonus_other": ("Construction", "1-100"),
    "construction_cost_bonus_religious": ("Construction", "1-100"),
    "construction_cost_bonus_military": ("Construction", "1-100"),
    "construction_time_bonus_defensive": ("Construction", "1-100"),
    "construction_time_bonus_other": ("Construction", "1-100"),
    "construction_time_bonus_religious": ("Construction", "1-100"),
    "construction_time_bonus_stone": ("Construction", "1-100"),
    "construction_time_bonus_wooden": ("Construction", "1-100"),
    "construction_time_bonus_military": ("Construction", "1-100"),
    "armour": ("Unit upgrades", "1-6"),
    "navy_bonus": ("Unit upgrades", "0-9"),
    "archer_bonus": ("Unit upgrades", "0-9"),
    "cavalry_bonus": ("Unit upgrades", "0-9"),
    "heavy_cavalry_bonus": ("Unit upgrades", "0-9"),
    "gun_bonus": ("Unit upgrades", "0-9"),
    "weapon_melee_blade": ("Weapons", "0-9"),
    "weapon_melee_simple": ("Weapons", "0-9"),
    "weapon_missile_gunpowder": ("Weapons", "0-9"),
    "weapon_missile_mechanical": ("Weapons", "0-9"),
    "weapon_artillery_gunpowder": ("Weapons", "0-9"),
    "weapon_artillery_mechanical": ("Weapons", "0-9"),
    "weapon_naval_gunpowder": ("Weapons", "0-9"),
    "weapon_projectile": ("Weapons", "0-9"),
}

#: The original game prints no line for any ``construction_*_bonus_*``, so a
#: building that has them looks like it does nothing. It does print these two,
#: which have no effect of their own there, and mods reword their text in
#: ``text/strat.txt`` to say what the construction bonuses do: Divide and
#: Conquer's read "Building costs reduced by" and "Building times reduced by".
#: ``per`` is what the game multiplies the value by when it prints it.
SHOWN_CAPS = (
    {"keyword": "taxable_income_bonus", "prefix": "construction_cost_bonus_",
     "per": 1, "tag": "SMT_CAPABILITY_TAXABLE_INCOME_BONUS"},
    {"keyword": "population_loyalty_bonus", "prefix": "construction_time_bonus_",
     "per": 5, "tag": "SMT_CAPABILITY_POPULATION_LOYALTY_BONUS"},
)

#: The order the picker shows the groups in, coarsest first.
CAP_GROUPS = ("Recruitment", "Unit upgrades", "Weapons", "Defence", "Agents",
              "Population", "Economy", "Religion", "Construction", "Other")

#: Vanilla's five religions - a last resort only. A building line's `religion`
#: names whatever ``descr_religions.txt`` defines, and a mod routinely replaces
#: the lot (DaC has ten, none of them `pagan`), so the real list comes from
#: :func:`unittransfer.minorfiles.religion_names` via the mod's own vocab.
VANILLA_RELIGIONS = ("catholic", "orthodox", "islam", "pagan", "heretic")

#: Materials a level may be built from.
MATERIALS = ("wooden", "stone")

_WS = re.compile(r"^(\s*)")


def _strip_comment(line: str) -> Tuple[str, str]:
    """Split an EDB line into (code, comment) - the comment keeps its ``;``."""
    i = line.find(";")
    if i < 0:
        return line, ""
    return line[:i], line[i:]


def _code(line: str) -> str:
    """The runnable part of a line, trimmed."""
    return _strip_comment(line)[0].strip()


def _indent(line: str) -> str:
    return _WS.match(line).group(1)


def _is_annotation(code: str) -> bool:
    """Is this line a modder's ``#`` note rather than something the engine reads?

    The EDB's comment marker is ``;``, so a line starting with ``#`` is not a
    comment as far as the format is concerned - but it is not a keyword either,
    and the engine evidently ignores it: Divide and Conquer ships **109** of
    them, all inside one capability block, grouping its ``recruit_pool`` lines by
    faction (``# GONDOR``, ``# ERIADOR``, …), and the mod runs.

    Reading one as a capability put ``#`` in the capability picker as if it were
    engine vocabulary. Nothing is skipped on *write*: this module splices known
    line ranges and never re-emits a block, so a line no parser claims survives
    a save untouched.
    """
    return code.startswith("#")


def _split_requires(text: str) -> Tuple[str, str]:
    """Split ``<args> requires <clause>`` into (args, clause).

    ``requires`` only ever appears as its own word, so a unit called
    "Requires Guard" in a quoted recruit_pool name can't be mistaken for it.
    """
    m = re.search(r"(?<![\w\"])requires\b", text)
    if not m:
        return text.strip(), ""
    return text[:m.start()].strip(), text[m.end():].strip()


# ---------------------------------------------------------------------------
# data model


@dataclass
class Capability:
    """One line inside a ``capability`` / ``faction_capability`` block."""
    keyword: str = ""
    args: str = ""                # everything between the keyword and `requires`
    requires: str = ""            # the clause after `requires` ('' = always)
    line: int = 0                 # index into EdbFile.lines
    indent: str = "\t\t\t\t"
    comment: str = ""             # trailing `;…` kept verbatim

    # ---- recruit_pool view ----
    @property
    def is_recruit(self) -> bool:
        """Medieval II's ``recruit_pool``, or Rome's ``recruit``."""
        return self.keyword in ("recruit_pool", "recruit")

    def pool(self) -> Optional["RecruitPool"]:
        return RecruitPool.parse(self) if self.is_recruit else None

    def text(self) -> str:
        """Re-emit this capability as a full line (with its line ending)."""
        body = self.keyword
        if self.args:
            body += " " + self.args
        if self.requires:
            body += "  requires " + self.requires
        tail = ("\t\t" + self.comment) if self.comment else ""
        return f"{self.indent}{body}{tail}\n"


@dataclass
class RecruitPool:
    """The parsed shape of a ``recruit_pool`` capability.

    ``recruit_pool "Unit Type"  <initial>  <per turn>  <max>  <exp>  [requires …]``
    """
    unit: str = ""
    initial: str = "1"
    per_turn: str = "0.5"
    maximum: str = "1"
    experience: str = "0"
    requires: str = ""
    quoted: bool = True
    #: Rome's ``recruit "Unit" <exp>``: no pool, so the three numbers are empty
    once: bool = False

    @classmethod
    def parse(cls, cap: Capability) -> Optional["RecruitPool"]:
        args = cap.args.strip()
        if args.startswith('"'):
            end = args.find('"', 1)
            if end < 0:
                return None
            unit, rest, quoted = args[1:end], args[end + 1:], True
        else:                                   # unquoted single-word unit type
            parts = args.split(None, 1)
            if not parts:
                return None
            unit, rest, quoted = parts[0], (parts[1] if len(parts) > 1 else ""), False
        nums = rest.split()
        if cap.keyword == "recruit":
            return cls(unit=unit, initial="", per_turn="", maximum="", experience=(nums or ["0"])[0],
                       requires=cap.requires, quoted=quoted, once=True)
        while len(nums) < 4:
            nums.append("0")
        return cls(unit=unit, initial=nums[0], per_turn=nums[1], maximum=nums[2],
                   experience=nums[3], requires=cap.requires, quoted=quoted)

    def to_args(self) -> str:
        name = f'"{self.unit}"' if (self.quoted or " " in self.unit) else self.unit
        if self.once:
            return f"{name}  {self.experience}"
        return f"{name}  {self.initial}  {self.per_turn}  {self.maximum}  {self.experience}"


@dataclass
class LevelBlock:
    """One building inside a line - a ``gunsmith``, a ``stone_wall``…"""
    name: str = ""
    settlement: str = ""          # 'city' | 'castle' | '' (both)
    requires: str = ""
    header: int = 0               # index of the `<name> city requires …` line
    start: int = 0                # index of the opening `{`
    end: int = 0                  # index just past the closing `}`
    scalars: Dict[str, str] = field(default_factory=dict)      # key -> value
    scalar_lines: Dict[str, int] = field(default_factory=dict)  # key -> line index
    upgrades: List[str] = field(default_factory=list)
    upgrades_span: Tuple[int, int] = (0, 0)      # (open brace, close brace)
    capabilities: List[Capability] = field(default_factory=list)
    cap_span: Tuple[int, int] = (0, 0)
    faction_capabilities: List[Capability] = field(default_factory=list)
    fcap_span: Tuple[int, int] = (0, 0)

    @property
    def recruits(self) -> List[RecruitPool]:
        return [p for c in self.capabilities + self.faction_capabilities
                if (p := c.pool()) is not None]


@dataclass
class Plugin:
    """A ``plugins`` sub-building. No capability block; carries ``building_min``."""
    name: str = ""
    levels: List[str] = field(default_factory=list)
    start: int = 0
    end: int = 0


@dataclass
class BuildingLine:
    """A ``building <name> { … }`` block: one upgrade chain."""
    name: str = ""
    convert_to: str = ""
    religion: str = ""
    #: Other line-level keys some EDBs carry (``classification``, ``factions``).
    #: Kept so nothing is silently dropped from the view; not editable.
    extras: Dict[str, str] = field(default_factory=dict)
    levels: List[str] = field(default_factory=list)
    levels_line: int = 0
    start: int = 0                # index of the `building <name>` line
    end: int = 0                  # index just past the line's closing `}`
    blocks: List[LevelBlock] = field(default_factory=list)
    plugins: List[Plugin] = field(default_factory=list)
    plugins_span: Tuple[int, int] = (0, 0)

    def level(self, name: str) -> Optional[LevelBlock]:
        for b in self.blocks:
            if b.name == name:
                return b
        return None

    @property
    def settlement(self) -> str:
        """'city', 'castle' or 'both' - what kind of settlement this line is for."""
        kinds = {b.settlement for b in self.blocks}
        kinds.discard("")
        if kinds == {"city"}:
            return "city"
        if kinds == {"castle"}:
            return "castle"
        return "both"


@dataclass
class EdbFile:
    lines: List[str] = field(default_factory=list)          # verbatim, keepends
    hidden_resources: List[str] = field(default_factory=list)
    hidden_resources_line: int = -1
    buildings: List[BuildingLine] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_text(self) -> str:
        return "".join(self.lines)

    def get(self, name: str) -> Optional[BuildingLine]:
        for b in self.buildings:
            if b.name == name:
                return b
        return None

    def by_level(self) -> Dict[str, Tuple[BuildingLine, LevelBlock]]:
        """level name -> (its line, its block). Level names are unique in a valid EDB."""
        out: Dict[str, Tuple[BuildingLine, LevelBlock]] = {}
        for line in self.buildings:
            for blk in line.blocks:
                out.setdefault(blk.name, (line, blk))
        return out


# ---------------------------------------------------------------------------
# parsing


def parse_text(text: str) -> EdbFile:
    """Parse the EDB, keeping every line verbatim.

    A hand-rolled brace walker rather than a tokeniser: braces can share a line
    with code (``upgrades { }``), a level header can carry a ``requires`` clause
    with its own braces (``factions { england, }``) and comments can appear
    anywhere. Only *structural* braces - the ones that open a block on their own
    line, or trail a block keyword - change the nesting.
    """
    lines = text.splitlines(keepends=True)
    edb = EdbFile(lines=lines)

    i, n = 0, len(lines)
    while i < n:
        code = _code(lines[i])
        if not code:
            i += 1
            continue
        head = code.split(None, 1)
        kw = head[0]
        if kw == "hidden_resources":
            edb.hidden_resources = (head[1].split() if len(head) > 1 else [])
            edb.hidden_resources_line = i
            i += 1
            continue
        if kw == "building" and len(head) > 1:
            bl, i = _parse_building(edb, lines, i)
            if bl is not None:
                edb.buildings.append(bl)
            continue
        i += 1
    return edb


def parse_file(path: str | Path) -> EdbFile:
    p = Path(path)
    if not p.exists():
        return EdbFile()
    return parse_text(p.read_text(encoding=ENCODING))


def _open_brace(lines: List[str], i: int, n: int) -> int:
    """Index of the ``{`` that opens the block starting at/after line ``i``.

    Returns -1 if the next non-blank code line isn't a brace. Braces normally sit
    on their own line in the EDB but are tolerated trailing the keyword.
    """
    while i < n:
        code = _code(lines[i])
        if code:
            return i if code.startswith("{") or code.endswith("{") else -1
        i += 1
    return -1


def _matching_close(lines: List[str], open_idx: int, n: int) -> int:
    """Index of the ``}`` closing the block whose ``{`` is at ``open_idx``.

    Braces inside a ``requires factions { … }`` clause are skipped: such a clause
    always opens and closes on the same line, so a line whose braces balance can
    never change the depth.
    """
    depth = 0
    i = open_idx
    while i < n:
        code = _code(lines[i])
        if code:
            opens, closes = code.count("{"), code.count("}")
            if opens and opens == closes and i != open_idx:
                pass                      # inline `factions { … }` - no net change
            depth += opens - closes
            if depth <= 0 and i > open_idx:
                return i
            if depth <= 0 and i == open_idx and opens and closes:
                return i                  # `{ }` on one line
        i += 1
    return n - 1


def _parse_building(edb: EdbFile, lines: List[str], i: int) -> Tuple[Optional[BuildingLine], int]:
    n = len(lines)
    bl = BuildingLine(name=_code(lines[i]).split(None, 1)[1].strip(), start=i)
    open_idx = _open_brace(lines, i + 1, n)
    if open_idx < 0:
        edb.warnings.append(_i18n.msg("eng.buildings.line_building_has_no_opening_brace", "line {x}: `building {name}` has no opening brace", x=i + 1, name=bl.name))
        return None, i + 1
    close_idx = _matching_close(lines, open_idx, n)
    bl.end = close_idx + 1

    j = open_idx + 1
    while j < close_idx:
        code = _code(lines[j])
        if not code:
            j += 1
            continue
        parts = code.split(None, 1)
        kw, rest = parts[0], (parts[1].strip() if len(parts) > 1 else "")
        if kw == "convert_to":
            bl.convert_to = rest
        elif kw == "religion":
            bl.religion = rest
        elif kw in ("classification", "factions"):
            bl.extras[kw] = rest
        elif kw == "levels":
            # Divide and Conquer writes `levels gundabad, lorien, fennas, …` on at
            # least one line, so commas are separators here as well as spaces.
            bl.levels = [t for t in rest.replace(",", " ").split() if t]
            bl.levels_line = j
            lv_open = _open_brace(lines, j + 1, n)
            if lv_open >= 0:
                lv_close = _matching_close(lines, lv_open, n)
                _parse_levels(edb, lines, lv_open, lv_close, bl)
                j = lv_close + 1
                continue
        elif kw == "plugins":
            pg_open = _open_brace(lines, j + 1, n)
            if pg_open >= 0:
                pg_close = _matching_close(lines, pg_open, n)
                bl.plugins_span = (pg_open, pg_close)
                bl.plugins = _parse_plugins(lines, pg_open, pg_close)
                j = pg_close + 1
                continue
        j += 1
    return bl, close_idx + 1


def _parse_levels(edb: EdbFile, lines: List[str], open_idx: int, close_idx: int,
                  bl: BuildingLine) -> None:
    n = len(lines)
    j = open_idx + 1
    while j < close_idx:
        code = _code(lines[j])
        if not code or code in ("{", "}"):
            j += 1
            continue
        blk = _parse_level_header(code, j)
        lv_open = _open_brace(lines, j + 1, n)
        if lv_open < 0:
            edb.warnings.append(_i18n.msg("eng.buildings.line_level_has_no_opening_brace", "line {x}: level `{name}` has no opening brace", x=j + 1, name=blk.name))
            j += 1
            continue
        lv_close = _matching_close(lines, lv_open, n)
        blk.start, blk.end = lv_open, lv_close + 1
        _parse_level_body(lines, lv_open, lv_close, blk)
        bl.blocks.append(blk)
        j = lv_close + 1


def _parse_level_header(code: str, idx: int) -> LevelBlock:
    """``<name> [city|castle] [requires <clause>]``."""
    args, requires = _split_requires(code)
    toks = args.split()
    name = toks[0] if toks else ""
    settlement = ""
    if len(toks) > 1 and toks[1] in SETTLEMENT_TYPES:
        settlement = toks[1]
    return LevelBlock(name=name, settlement=settlement, requires=requires, header=idx)


def _parse_level_body(lines: List[str], open_idx: int, close_idx: int,
                      blk: LevelBlock) -> None:
    n = len(lines)
    j = open_idx + 1
    while j < close_idx:
        code = _code(lines[j])
        if not code or code in ("{", "}") or _is_annotation(code):
            j += 1
            continue
        parts = code.split(None, 1)
        kw, rest = parts[0], (parts[1].strip() if len(parts) > 1 else "")
        if kw in LEVEL_BLOCKS:
            sub_open = _open_brace(lines, j + 1, n)
            if sub_open < 0:
                j += 1
                continue
            sub_close = _matching_close(lines, sub_open, n)
            if kw == "upgrades":
                blk.upgrades_span = (sub_open, sub_close)
                blk.upgrades = [c for k in range(sub_open + 1, sub_close)
                                if (c := _code(lines[k])) and c not in ("{", "}")
                                and not _is_annotation(c)]
            else:
                caps = _parse_capabilities(lines, sub_open, sub_close)
                if kw == "capability":
                    blk.cap_span, blk.capabilities = (sub_open, sub_close), caps
                else:
                    blk.fcap_span, blk.faction_capabilities = (sub_open, sub_close), caps
            j = sub_close + 1
            continue
        blk.scalars[kw] = rest
        blk.scalar_lines[kw] = j
        j += 1


def _parse_capabilities(lines: List[str], open_idx: int, close_idx: int) -> List[Capability]:
    caps: List[Capability] = []
    for j in range(open_idx + 1, close_idx):
        raw = lines[j]
        code, comment = _strip_comment(raw)
        stripped = code.strip()
        if not stripped or stripped in ("{", "}") or _is_annotation(stripped):
            continue
        parts = stripped.split(None, 1)
        args, requires = _split_requires(parts[1] if len(parts) > 1 else "")
        caps.append(Capability(keyword=parts[0], args=args, requires=requires,
                               line=j, indent=_indent(raw), comment=comment.strip()))
    return caps


def _parse_plugins(lines: List[str], open_idx: int, close_idx: int) -> List[Plugin]:
    """Plugins are shaped like building lines but have no capability block.

    Only the outline is parsed - the tool doesn't edit plugins, it just shows a
    line that has them so nothing looks missing.
    """
    out: List[Plugin] = []
    n = len(lines)
    j = open_idx + 1
    while j < close_idx:
        code = _code(lines[j])
        if not code or code in ("{", "}"):
            j += 1
            continue
        name = code.split()[0]
        p_open = _open_brace(lines, j + 1, n)
        if p_open < 0:
            j += 1
            continue
        p_close = _matching_close(lines, p_open, n)
        levels: List[str] = []
        for k in range(p_open + 1, p_close):
            c = _code(lines[k])
            if c.startswith("levels "):
                levels = c.split()[1:]
                break
        out.append(Plugin(name=name, levels=levels, start=j, end=p_close + 1))
        j = p_close + 1
    return out


# ---------------------------------------------------------------------------
# icons + cultures


#: Building icons live per culture: ``data/ui/<culture>/buildings/#<culture>_<level>.tga``
#: is the small (build-browser) icon and ``…_constructed.tga`` the big one shown
#: once it stands. A third, ``construction/#<culture>_<level>.tga``, is the small
#: one again for the list of what can be built: the game reads it from there only,
#: and shows a plain stand-in without it. ``.dds`` is accepted too - some mods ship that instead, and
#: ``.webp`` is what the packed vanilla fallback stores.
ICON_EXTS = (".tga", ".dds", ".png", ".webp")

#: Names inside a packed vanilla art folder - see ``dev/release/pack_vanilla_ui.py``.
MANIFEST_NAME = "manifest.json"
PACK_ART_DIR = "art"


def icon_stem(culture: str, level: str, kind: str = "small") -> str:
    """``#<culture>_<level>`` (+ ``_constructed`` for the big icon; in the folder
    ``construction/`` for the one shown while it can be built)."""
    if kind == "construction":
        return f"construction/#{culture}_{level}"
    suffix = "_constructed" if kind in ("large", "big", "constructed") else ""
    return f"#{culture}_{level}{suffix}"


#: folder -> (mtime, {lower-case stem: path}). Building art folders hold 300-700
#: files and every level asks about every culture, so a per-request `iterdir()`
#: per miss turned one detail view into tens of thousands of directory reads.
_DIR_INDEX: Dict[str, Tuple[int, Dict[str, Path]]] = {}

#: What :func:`one_look` has seen so far, per thread.
_LOOK = threading.local()


@contextmanager
def one_look():
    """While open, this thread looks at each art folder once and believes it.

    The building list asks some twenty pictures of every level, in the same few
    folders: 10,000 looks at them, for one answer."""
    outer, _LOOK.seen = getattr(_LOOK, "seen", None), {}
    try:
        yield
    finally:
        _LOOK.seen = outer


def _index(folder: Path) -> Dict[str, Path]:
    key = str(folder)
    seen = getattr(_LOOK, "seen", None)
    if seen is None:
        return _read_index(folder, key)
    if key not in seen:
        seen[key] = _read_index(folder, key)
    return seen[key]


def _read_index(folder: Path, key: str) -> Dict[str, Path]:
    try:
        mtime = folder.stat().st_mtime_ns
    except OSError:
        _DIR_INDEX.pop(key, None)
        return {}
    cached = _DIR_INDEX.get(key)
    if cached is not None and cached[0] == mtime:
        return cached[1]
    out: Dict[str, Path] = {}
    try:
        for p in folder.iterdir():
            if p.suffix.lower() in ICON_EXTS:
                out.setdefault(p.stem.lower(), p)
    except OSError:
        return {}
    _DIR_INDEX[key] = (mtime, out)
    return out


def _lookup(folder: Path, stem: str) -> Optional[Path]:
    """Find ``<stem>.<tga|dds|png>`` in ``folder``, case-insensitively."""
    sub, _, name = stem.rpartition("/")
    return _index(folder / sub if sub else folder).get(name.lower())


class VanillaUi:
    """The vanilla building art a mod's missing icons fall back to.

    Two shapes are accepted, because one of them is what anyone gets by
    unpacking the game themselves:

    ``packed``  a folder holding ``manifest.json`` + ``art/`` - deduplicated
                lossless WebP, ~6x smaller, what this repo ships
    ``raw``     ``<culture>/buildings/#<culture>_<level>.tga``, i.e. the .pack
                files' own layout, straight out of any unpacker

    Both answer the same question: given a culture and a file stem, where is the
    picture? Instances are cached per path+mtime by :func:`vanilla_ui`.
    """

    def __init__(self, root: Path):
        self.root = Path(root)
        self.manifest: Dict[str, str] = {}
        self.packed = False
        mf = self.root / MANIFEST_NAME
        if mf.is_file():
            try:
                self.manifest = json.loads(mf.read_text(encoding="utf-8")).get("entries", {})
                self.packed = True
            except (OSError, ValueError):
                self.manifest = {}
        self._cultures: Optional[List[str]] = None

    @property
    def cultures(self) -> List[str]:
        # Memoised: the buildings overview asks which cultures exist thousands of
        # times (once per line per culture per icon size) and a directory walk
        # each time was most of the request.
        if self._cultures is None:
            if self.packed:
                self._cultures = sorted({k.split("/", 1)[0] for k in self.manifest})
            else:
                try:
                    self._cultures = sorted(p.name for p in self.root.iterdir()
                                            if p.is_dir() and (p / "buildings").is_dir())
                except OSError:
                    self._cultures = []
        return self._cultures

    def lookup(self, culture: str, stem: str) -> Optional[Path]:
        if self.packed:
            rel = self.manifest.get(f"{culture}/{stem}")
            if rel is None:                       # manifests are written lower-case-safe
                rel = self.manifest.get(f"{culture}/{stem}".lower())
            if rel is None:
                return None
            p = self.root / PACK_ART_DIR / rel
            return p if p.exists() else None
        return _lookup(self.root / culture / "buildings", stem)


_VANILLA_CACHE: Dict[str, Optional["VanillaUi"]] = {}


def vanilla_ui(root) -> Optional["VanillaUi"]:
    """A cached :class:`VanillaUi` for ``root``, or None when there isn't one.

    Cached by path for the life of the process. This art is a static download,
    not something a mod edits under us - and it is asked about thousands of times
    per page, so re-stat'ing it each time showed up as most of a request.
    """
    if not root:
        return None
    key = str(root)
    if key in _VANILLA_CACHE:
        return _VANILLA_CACHE[key]
    p = Path(root)
    ui = VanillaUi(p) if p.is_dir() else None
    _VANILLA_CACHE[key] = ui
    return ui


class GameUi:
    """The building art of the base game a mod leans on (98f).

    The game's loose ``data/ui/<culture>/buildings`` first (an install that was
    unpacked, and where a patch puts a file), then the same folders inside its
    ``packs/``; a picture out of a pack is read into the toolkit's cache once.
    The same two questions as :class:`VanillaUi`, so :func:`find_icon` asks
    either without knowing which it has.
    """

    def __init__(self, root: Path, packs):
        self.root = Path(root)
        self.loose = self.root / "data" / "ui"
        self.packed: Dict[str, str] = {}          # "culture/#stem" -> data/... name
        for pack in packs:
            for name in pack.entries:
                parts = name.split("/")
                if (parts[1:2] == ["ui"] and parts[3:4] == ["buildings"]
                        and (len(parts) == 5 or len(parts) == 6 and parts[4] == "construction")
                        and "." in parts[-1]
                        and "." + parts[-1].rsplit(".", 1)[1] in ICON_EXTS):
                    stem = "/".join(parts[4:]).rsplit(".", 1)[0]
                    self.packed.setdefault(f"{parts[2]}/{stem}", name)
        cultures = {k.split("/", 1)[0] for k in self.packed}
        try:
            cultures |= {p.name.lower() for p in self.loose.iterdir()
                         if p.is_dir() and (p / "buildings").is_dir()}
        except OSError:
            pass
        self.cultures: List[str] = sorted(cultures)

    def __bool__(self) -> bool:
        return bool(self.cultures)

    def lookup(self, culture: str, stem: str) -> Optional[Path]:
        hit = _lookup(self.loose / culture / "buildings", stem)
        if hit is not None:
            return hit
        name = self.packed.get(f"{culture}/{stem}".lower())
        if name is None:
            return None
        from . import gamepack
        return gamepack.extract(name, self.root)


_GAME_UI: Dict[str, Tuple[tuple, Optional[GameUi]]] = {}


def game_ui(mod=None) -> Optional[GameUi]:
    """The cached :class:`GameUi` of ``mod``'s base game, or None without one."""
    from . import gamepack
    root = gamepack.game_root_of(mod)
    if root is None:
        return None
    packs = gamepack.packs(root)
    stamp = tuple(p.stamp for p in packs)
    key = str(root).lower()
    hit = _GAME_UI.get(key)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    ui = GameUi(root, packs)
    ui = ui if ui else None
    _GAME_UI[key] = (stamp, ui)
    return ui


def find_icon(mod, culture: str, level: str, kind: str = "small",
              vanilla_root: Optional[Path] = None,
              any_culture: bool = False) -> Tuple[Optional[Path], str]:
    """Locate a building icon, falling back to unpacked vanilla art.

    Mods routinely ship only the icons they changed and let the game fall back to
    the vanilla ones for everything else, so a missing file in the mod is normal
    rather than a fault. Search order, and the ``source`` returned with the hit:

    ``mod``      the mod's own ``data/ui/<culture>/buildings``
    ``vanilla``  the same culture in the base game's art (its loose
                 ``data/ui``, then its packs - 98f), then in the vanilla UI the
                 settings point at or the toolkit ships
    ``mod``      with ``any_culture``: the same level drawn for one of the mod's
                 OTHER cultures
    ``vanilla*`` any vanilla culture (a mod culture like ``gondor`` has no vanilla
                 namesake, so this is the only way it can borrow one)
    ``""``       nothing found - the caller paints the placeholder

    ``any_culture`` is off by default and stays off for the building browser,
    which is showing one culture on purpose: a level the picked culture has no
    art for is a fact about that culture, and the grid says so with a
    placeholder. It is on for screens that are not showing a culture at all -
    the unit editor's Recruitment tab lists pools from every line in the mod,
    where a mod-invented level like DaC's ``ancestral_dun`` is drawn once, for
    the one culture that builds it, and a placeholder would be saying "this
    building has no art" when it plainly has.
    """
    stem = icon_stem(culture, level, kind)
    hit = _lookup(mod.data / "ui" / culture / "buildings", stem)
    if hit is not None:
        return hit, "mod"
    # 98f: the base game's own art, out of its data/ui or its packs, ahead of
    # the copy the toolkit used to ship; both are the same vanilla pictures
    vans = [v for v in (game_ui(mod), vanilla_ui(vanilla_root)) if v is not None]
    # the picked culture's own vanilla art beats the mod's art for a culture
    # nobody asked about, so this stays ahead of the any-culture sweep
    for van in vans:
        hit = van.lookup(culture, stem)
        if hit is not None:
            return hit, "vanilla"
    if any_culture:
        for other in mod.cultures:
            if other == culture:
                continue
            hit = _lookup(mod.data / "ui" / other / "buildings",
                          icon_stem(other, level, kind))
            if hit is not None:
                return hit, "mod"
    for van in vans:
        for other in van.cultures:
            if other == culture:
                continue
            hit = van.lookup(other, icon_stem(other, level, kind))
            if hit is not None:
                return hit, "vanilla"
    return None, ""


def cultures_of(mod) -> List[str]:
    """Culture folders under ``data/ui`` that actually hold building icons."""
    ui = mod.data / "ui"
    uis = [ui, mod.rome_root / "data" / "ui"] if rome.is_rome(mod) else [ui]
    if any(u.is_dir() for u in uis):
        found = sorted({p.name for u in uis if u.is_dir() for p in u.iterdir()
                        if p.is_dir() and (p / "buildings").is_dir()})
        if found:
            return found
    # a Kingdoms campaign or the base game: the folders are inside its packs
    from . import gamepack
    prefix = gamepack.own_prefix(mod)
    found = set()
    if prefix:
        for pk in gamepack.packs(mod.root):
            for key in pk.entries:
                if key.startswith(prefix + "ui/"):
                    parts = key[len(prefix) + 3:].split("/")
                    if len(parts) > 2 and parts[1] == "buildings":
                        found.add(parts[0])
    if found:
        return sorted(found)
    # a mod with none of its own draws every building from the base game's
    # folders, so those are its cultures (kirsi_biggermap_medieval2)
    game = game_ui(mod)
    return list(game.cultures) if game else []


def faction_cultures(mod) -> Dict[str, str]:
    """faction slot -> culture - :mod:`unittransfer.factions` is the source.

    Building icons are picked by *culture*, but a level's ``requires`` clause
    names *factions*, so this is what lets the browser show the right art for
    "the buildings England can build". It used to read the file with a regex of
    its own, which got the head line's comma modifier right by accident
    (``faction egypt, spawned_on_event``) and would have been the fifth parser of
    a file the toolkit now edits.
    """
    from . import factions as fac
    return fac.faction_cultures(mod)


_FACTIONS_CLAUSE = re.compile(r"factions\s*\{([^}]*)\}", re.I)


def clause_factions(clause: str) -> List[str]:
    """Every faction/culture named in a ``requires`` clause's ``factions { … }``."""
    out: List[str] = []
    for m in _FACTIONS_CLAUSE.finditer(clause or ""):
        for tok in m.group(1).split(","):
            tok = tok.strip()
            if tok:
                out.append(tok)
    return list(dict.fromkeys(out))


# ---------------------------------------------------------------------------
# how many units one building can offer one faction

#: Most units M2TW will show in a settlement's recruitment panel for one
#: building. Past this the panel overflows and the game can crash on opening it,
#: which is the sort of failure that only shows up on the one save where enough
#: conditions have lined up at once - hence the check.
RECRUIT_LIMIT = 32


def _pool_factions(requires: str, faction_cultures: Dict[str, str]) -> set:
    """Which factions a pool's clause admits, cultures and ``all`` expanded.

    A pool with no ``factions { }`` at all is open to everyone, which is the
    case that quietly makes a building the same size for every faction.
    """
    every = set(faction_cultures)
    named = clause_factions(requires)
    if not named:
        return set(every)
    cultures = set(faction_cultures.values())
    out: set = set()
    for tok in named:
        low = tok.lower()
        if low == "all":
            return set(every)
        if low in cultures:
            out |= {f for f, c in faction_cultures.items() if c == low}
        else:
            out.add(tok)
    return out


def _is_gated(requires: str) -> bool:
    """True when a clause says anything beyond which factions it applies to."""
    return any(c.kind != "factions" for c in parse_clause(requires or ""))


def recruitment_pressure(blk: "LevelBlock", faction_cultures: Dict[str, str],
                         limit: int = RECRUIT_LIMIT) -> List[dict]:
    """How many units one level could offer each faction, worst case first.

    Two numbers per faction, because they answer different questions:

    ``always``
        pools this faction gets with no further condition at all. If this is
        over the limit the building is already broken, on every save.
    ``most``
        every pool whose ``factions { }`` admits it, taking every other
        condition - event counters, hidden resources, settlement size - as
        satisfied at the same time. This is an upper bound, and deliberately so:
        working out which of a mod's conditions can truly hold at once is not
        decidable from the EDB alone, and a warning that under-counts is worse
        than one that occasionally over-counts.

    Only factions at or over ``limit`` are returned.
    """
    pools = [c for c in blk.capabilities + blk.faction_capabilities
             if c.keyword == "recruit_pool"]
    most: Dict[str, int] = {}
    always: Dict[str, int] = {}
    for cap in pools:
        gated = _is_gated(cap.requires)
        for f in _pool_factions(cap.requires, faction_cultures):
            most[f] = most.get(f, 0) + 1
            if not gated:
                always[f] = always.get(f, 0) + 1
    rows = [{"faction": f, "most": n, "always": always.get(f, 0), "limit": limit}
            for f, n in most.items() if n > limit or always.get(f, 0) > limit]
    rows.sort(key=lambda r: (-r["always"], -r["most"], r["faction"]))
    return rows


# ---------------------------------------------------------------------------
# `requires` clauses, as structure


#: How many arguments each condition takes after its keyword, and what they mean.
#: Anything not here is kept as raw text - the EDB has a few malformed clauses in
#: the wild (``requires woe_unlock_siege.``) and a typo must not become a crash.
CONDITION_ARGS: Dict[str, Tuple[str, ...]] = {
    "factions": ("factions",),                       # a { a, b, } list
    "hidden_resource": ("hidden_resource",),
    "resource": ("resource",),
    "event_counter": ("event", "value"),
    "region_religion": ("religion", "percent"),
    "building_present_min_level": ("building", "level"),
    "building_present": ("building",),
    "settlement_min": ("settlement",),
    "is_players_turn": (),
    "market_level": ("value",),
    "governor_trait": ("trait", "compare", "value"),
    "governor_attribute": ("attribute", "compare", "value"),
    "governor_ancillary": ("ancillary",),
    "faction_leader_trait": ("trait", "compare", "value"),
    "faction_leader_attribute": ("attribute", "compare", "value"),
}

#: The ones only M2EX reads. Offered on a mod marked as running on it, and
#: shown as what they are wherever they are already written.
M2EX_CONDITIONS = ("governor_trait", "governor_attribute", "governor_ancillary",
                   "faction_leader_trait", "faction_leader_attribute")

#: What each condition means, for the editor's tooltips.
CONDITION_HELP = {
    "factions": "Only these factions (or whole cultures) can build it. `all` means everyone.",
    "hidden_resource": "The region must carry this hidden resource - the list at the top of the EDB.",
    "resource": "The region must produce this trade resource.",
    "event_counter": "An event counter must have this value. 1 = after the event, 0 = before.",
    "region_religion": "At least this percentage of the region must follow the religion.",
    "building_present_min_level": "Another building line must be present, at this level or better.",
    "building_present": "Another building line must be present at any level.",
    "settlement_min": "The settlement must be at least this size.",
    "governor_trait": "M2EX: the settlement's governor must have this trait at this level. 0 is a governor without it. With no governor there it never holds.",
    "governor_attribute": "M2EX: the settlement's governor must have this much of an attribute, such as Chivalry or Piety. With no governor there it never holds.",
    "governor_ancillary": "M2EX: the settlement's governor must have this ancillary.",
    "faction_leader_trait": "M2EX: the faction's leader must have this trait at this level. 0 is a leader without it.",
    "faction_leader_attribute": "M2EX: the faction's leader must have this much of an attribute, such as Chivalry or Authority.",
}

_JOIN_SPLIT = re.compile(r"\s+(and|or)\s+", re.I)


@dataclass
class Condition:
    """One term of a ``requires`` clause.

    ``join`` is the word that attached it to the term before it ('' for the
    first). M2TW evaluates a clause strictly left to right with no precedence, so
    keeping the terms in order with their own joiner is the whole of the grammar.
    """
    join: str = ""                # 'and' | 'or' | ''
    negate: bool = False
    kind: str = "raw"
    values: List[str] = field(default_factory=list)
    raw: str = ""                 # the term verbatim, for anything unparsed

    def text(self) -> str:
        """This term on its own, without its joiner."""
        body = self.raw if self.kind == "raw" else self._body()
        return ("not " + body) if self.negate else body

    def _body(self) -> str:
        if self.kind == "factions":
            inner = "".join(f" {v}," for v in self.values)
            return "factions {" + inner + " }"
        return " ".join([self.kind] + [v for v in self.values if v != ""])


def parse_clause(clause: str) -> List[Condition]:
    """Split a ``requires`` clause into its terms.

    Braces only ever appear inside a ``factions { … }`` list, and such a list is
    always on one line, so the split can simply ignore any ``and``/``or`` that
    falls between braces.
    """
    clause = (clause or "").strip()
    if not clause:
        return []
    # mask the brace contents so a faction called `and` couldn't split the clause
    masked = []
    depth = 0
    for ch in clause:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        masked.append("\x00" if (depth and ch not in "{}") else ch)
    masked = "".join(masked)

    # Spans on the masked copy index the real string exactly (masking is 1:1), so
    # the terms are sliced out rather than reassembled - the joiners are padded
    # with runs of whitespace in the wild and any length arithmetic gets it wrong.
    out: List[Condition] = []
    pos, join = 0, ""
    for m in _JOIN_SPLIT.finditer(masked):
        term = clause[pos:m.start()].strip()
        if term:
            out.append(_parse_term(term, join if out else ""))
        join = m.group(1).lower()
        pos = m.end()
    term = clause[pos:].strip()
    if term:
        out.append(_parse_term(term, join if out else ""))
    return out


def _parse_term(term: str, join: str) -> Condition:
    negate = False
    body = term
    m = re.match(r"(?i)^not\s+(.*)$", body)
    if m:
        negate, body = True, m.group(1).strip()
    head = body.split(None, 1)[0].lower() if body.split() else ""
    if head == "factions":
        return Condition(join=join, negate=negate, kind="factions",
                         values=clause_factions(body), raw=term)
    spec = CONDITION_ARGS.get(head)
    if spec is None:
        return Condition(join=join, negate=negate, kind="raw", raw=body)
    rest = body.split()[1:]
    if len(rest) != len(spec):
        # right keyword, wrong number of arguments - keep it verbatim rather than
        # silently dropping or inventing one
        return Condition(join=join, negate=negate, kind="raw", raw=body)
    return Condition(join=join, negate=negate, kind=head, values=rest, raw=term)


def clause_text(conditions: List[Condition]) -> str:
    """Re-emit a whole clause from its terms."""
    out = ""
    for i, c in enumerate(conditions):
        if i:
            out += f" {c.join or 'and'} "
        out += c.text()
    return out.strip()


def conditions_from_dicts(raw) -> List[Condition]:
    """The UI's JSON shape -> :class:`Condition` objects."""
    out: List[Condition] = []
    for d in (raw or []):
        kind = str(d.get("kind") or "raw")
        out.append(Condition(join=str(d.get("join") or ""),
                             negate=bool(d.get("negate")),
                             kind=kind,
                             values=[str(v) for v in (d.get("values") or [])],
                             raw=str(d.get("raw") or "")))
    return out


def condition_payload(c: Condition) -> dict:
    return {"join": c.join, "negate": c.negate, "kind": c.kind,
            "values": list(c.values), "raw": c.raw, "text": c.text()}


def clause_payload(clause: str) -> List[dict]:
    return [condition_payload(c) for c in parse_clause(clause)]


# ---------------------------------------------------------------------------
# editing - every operation is a splice of known line indices


@dataclass
class LineEdit:
    """A pending change to one contiguous run of lines.

    ``start``/``end`` are indices into the *original* file (``end`` exclusive);
    ``text`` replaces them. Deletions carry an empty ``text``. All edits for one
    apply are collected, sorted and spliced back-to-front, so no index shifts.
    """
    start: int
    end: int
    text: str = ""
    note: str = ""


def splice(lines: List[str], edits: List[LineEdit]) -> str:
    """Apply every edit to ``lines`` and return the new file text."""
    out = list(lines)
    for e in sorted(edits, key=lambda x: x.start, reverse=True):
        out[e.start:e.end] = ([e.text] if e.text else [])
    return "".join(out)


def _insert_before(lines: List[str], idx: int, text: str) -> LineEdit:
    """An edit that puts ``text`` immediately above line ``idx``.

    Written as a *replacement* of line ``idx`` with ``text + that line`` rather
    than a zero-width insert, so two edits that both target ``idx`` can't be
    applied twice over - the splice is index-stable either way, and a pure insert
    that also re-emitted the anchor line silently duplicated it.
    """
    return LineEdit(idx, idx + 1, text + lines[idx])


def _rewrite_header(blk: LevelBlock, lines: List[str], settlement: str,
                    requires: str) -> str:
    raw = lines[blk.header]
    _, comment = _strip_comment(raw)
    body = blk.name
    if settlement:
        body += " " + settlement
    if requires:
        body += " requires " + requires
    tail = ("\t\t" + comment.strip()) if comment.strip() else ""
    return f"{_indent(raw)}{body}{tail}\n"


def _scalar_line(indent: str, key: str, value: str, comment: str = "") -> str:
    tail = ("\t\t" + comment) if comment else ""
    return f"{indent}{key} {value}{tail}\n"


def _norm(text: str) -> str:
    """Collapse runs of whitespace - for comparing two capabilities by meaning."""
    return " ".join((text or "").split())


def _same_capability(old: Capability, new: Capability) -> bool:
    """True when ``new`` says exactly what ``old`` already says.

    Compared field by field rather than as text: the EDB lines up its
    ``recruit_pool`` numbers with runs of spaces and tabs, and an editor that
    re-emits ``1 0.135 3 0`` with a different gap has changed nothing. Without
    this, opening a level and saving would rewrite - and re-space - every one of
    its several hundred pool lines.
    """
    return (old.keyword == new.keyword
            and _norm(old.args) == _norm(new.args)
            and _norm(old.requires) == _norm(new.requires))


def _cap_indent(blk: LevelBlock, lines: List[str], span: Tuple[int, int]) -> str:
    """The indent to give a freshly added capability line."""
    caps = blk.capabilities if span == blk.cap_span else blk.faction_capabilities
    if caps:
        return caps[0].indent
    return _indent(lines[span[0]]) + "\t"


def plan_level_edit(edb: EdbFile, bl: BuildingLine, blk: LevelBlock,
                    changes: dict) -> Tuple[List[LineEdit], List[str], List[str]]:
    """Turn one level's edit payload into splices.

    ``changes`` mirrors what the UI sends::

        {"settlement": "city", "requires": "factions { england, }",
         "scalars": {"cost": "800", "construction": "3", …},
         "upgrades": ["cannon_maker"],
         "capabilities": [{"keyword": …, "args": …, "requires": …,
                           "line": <original index or null for a new one>,
                           "delete": false}, …]}

    Returns (edits, changed descriptions, warnings).
    """
    lines = edb.lines
    edits: List[LineEdit] = []
    notes: List[str] = []
    warn: List[str] = []

    # ---- header: settlement type + requires clause ----
    if "settlement" in changes or "requires" in changes or "conditions" in changes:
        settlement = str(changes.get("settlement", blk.settlement) or "").strip()
        if "conditions" in changes:
            requires = clause_text(conditions_from_dicts(changes["conditions"]))
        else:
            requires = str(changes.get("requires", blk.requires) or "").strip()
        if settlement and settlement not in SETTLEMENT_TYPES:
            warn.append(f"{blk.name}: '{settlement}' is not a settlement type - ignored")
            settlement = blk.settlement
        # whitespace-only differences are not edits: the clause editor re-emits
        # with one space where the file often has two or three
        if settlement != blk.settlement or _norm(requires) != _norm(blk.requires):
            edits.append(LineEdit(blk.header, blk.header + 1,
                                  _rewrite_header(blk, lines, settlement, requires)))
            if settlement != blk.settlement:
                notes.append(f"{blk.name}: settlement {blk.settlement or 'both'} -> "
                             f"{settlement or 'both'}")
            if _norm(requires) != _norm(blk.requires):
                notes.append(f"{blk.name}: requires -> {requires or '(none)'}")

    # ---- scalars: cost / construction / material / settlement_min / convert_to ----
    for key, value in (changes.get("scalars") or {}).items():
        value = str(value).strip()
        old = blk.scalars.get(key, "")
        if value == old:
            continue
        idx = blk.scalar_lines.get(key)
        if idx is None:
            if not value:
                continue
            # Insert a missing scalar just before the closing brace, at the same
            # indent as the level's other scalars.
            anchor = min(blk.scalar_lines.values()) if blk.scalar_lines else blk.end - 1
            edits.append(_insert_before(lines, blk.end - 1,
                                        _scalar_line(_indent(lines[anchor]), key, value)))
            notes.append(f"{blk.name}: {key} added = {value}")
            continue
        if not value:
            edits.append(LineEdit(idx, idx + 1, ""))
            notes.append(_i18n.msg("eng.buildings.removed_was", "{name}: {key} removed (was {old})", name=blk.name, key=key, old=old))
            continue
        _, comment = _strip_comment(lines[idx])
        edits.append(LineEdit(idx, idx + 1,
                              _scalar_line(_indent(lines[idx]), key, value,
                                           comment.strip())))
        notes.append(f"{blk.name}: {key} {old or '(unset)'} -> {value}")

    # ---- upgrades list ----
    if "upgrades" in changes:
        want = [u.strip() for u in (changes.get("upgrades") or []) if str(u).strip()]
        if want != blk.upgrades and blk.upgrades_span != (0, 0):
            o, c = blk.upgrades_span
            indent = (_indent(lines[o + 1]) if c > o + 1 else _indent(lines[o]) + "\t")
            body = "".join(f"{indent}{u}\n" for u in want)
            edits.append(LineEdit(o + 1, c, body))
            notes.append(f"{blk.name}: upgrades {', '.join(blk.upgrades) or '(none)'} "
                         f"-> {', '.join(want) or '(none)'}")

    # ---- capability lines ----
    cap_ops = changes.get("capabilities")
    if cap_ops is not None:
        edits += _plan_capabilities(edb, blk, cap_ops, notes, warn, faction=False)
    fcap_ops = changes.get("faction_capabilities")
    if fcap_ops is not None:
        edits += _plan_capabilities(edb, blk, fcap_ops, notes, warn, faction=True)
    return edits, notes, warn


def _plan_capabilities(edb: EdbFile, blk: LevelBlock, ops: List[dict],
                       notes: List[str], warn: List[str],
                       faction: bool) -> List[LineEdit]:
    """Rewrite / delete / append / reorder capability lines.

    Existing lines are edited *in place* so their neighbours - including the
    hand-written trailing comments DaC's EDB is full of - stay byte-exact.

    The ops arrive in the order the editor lists them, and that order is what
    gets written (Phase 51). When it is the file's own order with any new rows
    at the end - every save before 51, and every save that moves nothing - the
    edits are one splice per line and new lines go just above the closing
    brace, exactly as before. When a row was moved, or a new one was put
    anywhere but the end, the block's inside is re-laid in the list's order by
    ``_relay_capabilities``, which still copies every untouched line byte for
    byte and carries each line's comments with it.
    """
    lines = edb.lines
    span = blk.fcap_span if faction else blk.cap_span
    existing = {c.line: c for c in
                (blk.faction_capabilities if faction else blk.capabilities)}
    label = "faction_capability" if faction else "capability"
    edits: List[LineEdit] = []
    additions: List[str] = []
    # the list's order: ("old", line) for a line already in the file, ("new",
    # text) for one being added. What each old line becomes is in `becomes`
    # (absent = unchanged, "" = deleted).
    seq: List[Tuple[str, object]] = []
    becomes: Dict[int, str] = {}

    if span == (0, 0):
        if any(not o.get("delete") for o in ops):
            warn.append(f"{blk.name}: no {label} block to write into")
        return edits

    for op in ops:
        idx = op.get("line")
        keyword = str(op.get("keyword") or "").strip()
        args = str(op.get("args") or "").strip()
        # a row whose clause was edited structurally sends `conditions`; one that
        # was left alone sends its original `requires` text, so an untouched
        # clause is never re-emitted (and never quietly tidied)
        requires = (clause_text(conditions_from_dicts(op["conditions"]))
                    if "conditions" in op else str(op.get("requires") or "").strip())
        if idx is None:                                   # a new capability
            if op.get("delete") or not keyword:
                continue
            cap = Capability(keyword=keyword, args=args, requires=requires,
                             indent=_cap_indent(blk, lines, span))
            additions.append(cap.text())
            seq.append(("new", cap.text()))
            notes.append(f"{blk.name}: + {keyword} {args}".rstrip())
            continue
        cap = existing.get(int(idx))
        if cap is None:
            warn.append(f"{blk.name}: capability line {idx} is no longer there - skipped")
            continue
        seq.append(("old", cap.line))
        if op.get("delete"):
            becomes[cap.line] = ""
            notes.append(f"{blk.name}: - {cap.keyword} {cap.args}".rstrip())
            continue
        new = Capability(keyword=keyword or cap.keyword, args=args,
                         requires=requires, indent=cap.indent, comment=cap.comment)
        if _same_capability(cap, new):
            continue
        becomes[cap.line] = new.text()
        # Report whichever half actually moved: rewriting only a pool's `requires`
        # is the commonest edit here, and a note that repeated the unchanged
        # numbers on both sides read as "nothing happened".
        if _norm(cap.args) == _norm(new.args) and cap.keyword == new.keyword:
            notes.append(f"{blk.name}: {cap.keyword} {cap.args} - requires "
                         f"{cap.requires or '(none)'} -> {new.requires or '(none)'}")
        else:
            what = f"{cap.keyword} {cap.args} -> {new.keyword} {new.args}".rstrip()
            if _norm(cap.requires) != _norm(new.requires):
                what += f" (requires -> {new.requires or 'none'})"
            notes.append(f"{blk.name}: {what}")

    if _order_moved(seq, becomes):
        return _relay_capabilities(lines, span, existing, seq, becomes,
                                   blk.name, label, notes, warn)
    edits += [LineEdit(i, i + 1, text) for i, text in becomes.items()]
    if additions:
        edits.append(_insert_before(lines, span[1], "".join(additions)))
    return edits


def _order_moved(seq: List[Tuple[str, object]], becomes: Dict[int, str]) -> bool:
    """True when the list's order is not the file's with new rows at the end.

    Either an existing line comes after one that followed it in the file, or a
    new row stands in front of an existing one. Anything else is what the
    append-at-the-brace path already writes, so it keeps that path and its
    one-splice-per-line edits. A line being deleted is not written anywhere, so
    where the list happens to hold it says nothing about order.
    """
    last, seen_new = -1, False
    for kind, v in seq:
        if kind == "new":
            seen_new = True
            continue
        if becomes.get(v) == "":
            continue
        if seen_new or v < last:
            return True
        last = v
    return False


def _relay_capabilities(lines: List[str], span: Tuple[int, int],
                        existing: Dict[int, Capability],
                        seq: List[Tuple[str, object]], becomes: Dict[int, str],
                        name: str, label: str, notes: List[str],
                        warn: List[str]) -> List[LineEdit]:
    """Re-lay a capability block's inside in the editor's order, as one splice.

    Nothing is re-emitted that was not edited. Each existing line is copied as
    the file has it, and it takes along the comment and blank lines directly
    above it - a `;; Gondor` header over a run of pools belongs to the pool
    under it, and moving that pool without it would leave the header labelling
    the wrong unit. Lines after the last capability stay at the bottom, where a
    closing remark would be. A deleted line drops only itself; the comments
    above it stay where the list now puts its slot.
    """
    o, c = span
    lead: Dict[int, List[str]] = {}
    pending: List[str] = []
    for j in range(o + 1, c):
        if j in existing:
            lead[j] = pending
            pending = []
        else:
            pending.append(lines[j])
    tail = pending

    body: List[str] = []
    placed = set()
    for kind, v in seq:
        if kind == "new":
            body.append(v)
            continue
        placed.add(v)
        body += lead.get(v, [])
        text = becomes.get(v)
        body.append(lines[v] if text is None else text)
    # a line the editor did not send is kept, never lost - after the rest
    for j in sorted(set(existing) - placed):
        warn.append(f"{name}: {label} line {j} was not in the edit - kept at the end")
        body += lead.get(j, []) + [lines[j]]
    body += tail
    notes.append(_i18n.msg("eng.buildings.order_changed", "{name}: {label} order changed", name=name, label=label))
    return [LineEdit(o + 1, c, "".join(body))]


# ---------------------------------------------------------------------------
# "can this faction actually field this unit?"


def _expand_factions(mod, names) -> List[str]:
    """Turn a ``factions { … }`` list into the real factions it covers.

    The list accepts three things and only one of them is a faction: ``all``
    means every faction, a culture name means every faction of that culture, and
    anything else is a faction. Ownership is per faction, so a culture has to be
    expanded before it can be checked.
    """
    fac_cultures = mod.faction_cultures
    everyone = [f for f in fac_cultures if f != "slave"]
    out: List[str] = []
    for name in names or []:
        low = (name or "").strip().lower()
        if not low:
            continue
        if low == edbvocab.ALL:
            return list(dict.fromkeys(everyone))
        members = [f for f, c in fac_cultures.items() if c == low and f != "slave"]
        out += members or [low]
    return list(dict.fromkeys(out))


def ownership_report(mod, checks) -> List[dict]:
    """For each ``{unit, factions}``, who can't actually field it and why.

    A ``recruit_pool`` naming a faction is not enough on its own. The unit also
    has to list that faction in its EDU ``ownership`` - otherwise the building
    trains nothing for them - and its battle model needs a texture record for
    the faction, or the soldiers turn up untextured. Both are quiet failures in
    game, so they are worth saying out loud here.
    """
    by_type = {u.type.lower(): u for u in mod.edu.units}
    out: List[dict] = []
    for chk in (checks or []):
        name = str(chk.get("unit") or "")
        unit = by_type.get(name.lower())
        wanted = _expand_factions(mod, chk.get("factions"))
        row = {"unit": name, "factions": wanted, "missing_ownership": [],
               "missing_textures": [], "entries": [], "known": unit is not None}
        if unit is None or not wanted:
            out.append(row)
            continue
        owned = {f.lower() for f in unit.ownership}
        row["ownership"] = list(unit.ownership)
        row["missing_ownership"] = [f for f in wanted if f.lower() not in owned]

        # the battle model's per-faction textures: `slave` is the catch-all a
        # faction with no record of its own falls back to, so an entry that has
        # it can never be untextured
        for entry_name in _unit_entries(unit):
            entry = mod.modeldb.get(entry_name)
            if entry is None:
                continue
            have = {f.lower() for f in entry.factions()}
            row["entries"].append(entry_name)
            if "slave" in have:
                continue
            row["missing_textures"] += [f for f in wanted if f.lower() not in have]
        row["missing_textures"] = list(dict.fromkeys(row["missing_textures"]))
        out.append(row)
    return out


def _unit_entries(unit) -> List[str]:
    """The battle-model entries a unit's own soldiers use (not mount or crew)."""
    names = [unit.soldier_model] + unit.upgrade_models
    return [n for n in dict.fromkeys(names) if n]


def _plan_ownership(mod, plan: "BuildingPlan", checks) -> None:
    """Stage the EDU / modeldb writes that make those factions able to field it."""
    report = ownership_report(mod, checks)
    edu_blocks: Dict[str, str] = {}
    entry_facs: Dict[str, List[str]] = {}
    for row in report:
        if not row["known"]:
            plan.warnings.append(
                _i18n.msg("eng.buildings.named_by_a_recruit_pool_but", "{unit}: named by a recruit pool but not a unit in {name} - ownership not changed", unit=row['unit'], name=mod.name))
            continue
        unit = next(u for u in mod.edu.units if u.type.lower() == row["unit"].lower())
        if row["missing_ownership"]:
            merged = list(dict.fromkeys(list(unit.ownership) + row["missing_ownership"]))
            edu_blocks[unit.type] = edu_mod.set_field(
                edu_blocks.get(unit.type, unit.raw), "ownership", ", ".join(merged))
            plan.changes.append(
                f"{unit.type}: ownership += {', '.join(row['missing_ownership'])}")
        for entry_name in row["entries"]:
            if row["missing_textures"]:
                entry_facs.setdefault(entry_name, [])
                entry_facs[entry_name] += row["missing_textures"]

    if edu_blocks:
        split = eop.compose(mod, eop.edited(mod.edu.units, edu_blocks))
        plan.edu_text = split.main
        plan.eop_texts = dict(split.files)
        for key in split.files:
            plan.changes.append(f"EOP unit file rewritten: {eop.rel_to_root(mod, key)}")

    if entry_facs:
        text = mod.modeldb.to_text()
        for entry_name, facs in entry_facs.items():
            entry = mod.modeldb.get(entry_name)
            if entry is None:
                continue
            wanted = list(dict.fromkeys(f.lower() for f in facs))
            new_raw = modeldb_mod.add_texture_factions(entry.raw, wanted)
            if new_raw != entry.raw:
                text = text.replace(entry.raw, new_raw, 1)
                plan.changes.append(
                    f"{entry_name}: battle-model textures += {', '.join(wanted)} "
                    f"(copied from an existing faction's)")
        if text != mod.modeldb.to_text():
            plan.modeldb_text = text


# ---------------------------------------------------------------------------
# plan / apply


@dataclass
class BuildingPlan:
    mod: object
    line: str = ""                 # the building line being edited
    edb_text: str = ""             # '' = EDB unchanged
    loc_text: str = ""             # '' = export_buildings.txt unchanged
    # Written only when the edit asked for the ownership fix: a recruit pool can
    # name a faction the unit itself doesn't belong to, and putting that right
    # means the EDU (and, for an M2TWEOP unit, its own file) and the modeldb.
    edu_text: str = ""
    eop_texts: Dict[str, str] = field(default_factory=dict)
    modeldb_text: str = ""
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    #: True when this plan CREATES the line rather than editing one.
    created: bool = False
    #: For a create: the building-card files the new levels will want. Reported,
    #: never written - see :func:`icon_slots`.
    slots: List[dict] = field(default_factory=list)
    #: 96f: plain building cards drawn for a create, ``(rel under data/, tga bytes)``
    drawn: List[Tuple[str, bytes]] = field(default_factory=list)
    #: A tier copied from another: its pictures under the new name, ``(rel under
    #: data/, the file to copy)``
    copied: List[Tuple[str, Path]] = field(default_factory=list)
    #: For an edit of the hidden_resources line: what each removal would
    #: darken, and the count against the ceiling - see :func:`plan_hidden`.
    impact: Dict = field(default_factory=dict)
    # Batch sheet previews preserve original newline bytes and commit a complete
    # EDB through one rename, so interruption cannot leave a truncated document.
    atomic_edb: bool = False
    atomic_text: bool = False
    log_mode: str = 'buildings'
    log_action: str = ''

    def summary(self) -> str:
        if self.created:
            out = [f"new building line {self.line!r} in {self.mod.name}"]
            out += ["  " + c for c in self.changes]
            out += ["  ! " + w for w in self.warnings]
            out += ["  ERROR: " + e for e in self.errors]
            return "\n".join(out)
        out = [f"building edits in {self.mod.name} ({self.line or 'multiple lines'})"]
        out += ["  " + c for c in self.changes]
        out += ["  ! " + w for w in self.warnings]
        out += ["  ERROR: " + e for e in self.errors]
        return "\n".join(out)


def _all_line_bodies(body: dict) -> List[dict]:
    """The building lines this request touches: the main one, then any extras.

    ``also`` carries ``[{"line": …, "levels": [...]}]`` - mirroring a pool into
    the castle variant, or pushing one unit's numbers across every tree that
    trains it, both land here. They are planned against the same parse and
    spliced in the same pass as the main line, so one Save is one edit and one
    undo step rather than one per building.
    """
    out = [body]
    for extra in (body.get("also") or []):
        if isinstance(extra, dict) and extra.get("line"):
            out.append(extra)
    return out


def plan_edit(mod, body: dict) -> BuildingPlan:
    """Plan every level edit in one request.

    All edits are planned against the *original* line indices and spliced
    back-to-front in one pass, so several levels - and, via ``also``, several
    building lines - can be saved together without any of them moving the others.
    """
    # a new tree is its own job: there is no line to splice into yet, and the
    # two files it writes have to fail together
    if body.get("create"):
        return plan_new_tree(mod, body["create"])
    if body.get("delete_line"):
        return plan_delete_tree(mod, str(body["delete_line"]))
    if body.get("add_level"):
        return plan_add_level(mod, str(body.get("line") or ""), body["add_level"])
    if body.get("remove_level"):
        return plan_remove_level(mod, str(body.get("line") or ""), str(body["remove_level"]))
    if body.get("temples"):
        t = body["temples"]
        return plan_new_tree(mod, temple_spec(mod, str(t.get("religion") or ""),
                                              list(t.get("factions") or [])))

    plan = BuildingPlan(mod=mod, line=str(body.get("line") or ""))
    edb = mod.edb
    if not rome.or_game(mod, mod.edb_path).exists():
        plan.errors.append(_i18n.msg("eng.buildings.has_no_data", "{name} has no data/{EDB_REL}", name=mod.name, EDB_REL=EDB_REL))
        return plan

    edits: List[LineEdit] = []
    bl = None
    for part in _all_line_bodies(body):
        name = str(part.get("line") or "")
        cur = edb.get(name)
        if cur is None:
            plan.errors.append(_i18n.msg("eng.buildings.has_no_building_line_named", "{name} has no building line named {name2}", name=mod.name, name2=repr(name)))
            return plan
        if bl is None:
            bl = cur
        # A line hand-edited in Code View replaces its whole block, and the box
        # edits then apply on top of THAT text - line order, indenting and the
        # EDB's many hand-written comments are edits no level payload can carry,
        # so re-deriving them from the boxes would throw them away.
        raw = str(part.get("raw_block") or "")
        if raw:
            edits.append(_raw_line_edit(plan, cur, part, raw))
            continue
        for lv in (part.get("levels") or []):
            blk = cur.level(str(lv.get("name") or ""))
            if blk is None:
                plan.warnings.append(_i18n.msg("eng.buildings.has_no_level", "{name} has no level {lv}", name=name, lv=repr(lv.get('name'))))
                continue
            e, notes, warn = plan_level_edit(edb, cur, blk, lv)
            edits += e
            # a note from another line has to say which line, or the preview reads
            # as if the building on screen grew rows it never had
            tag = "" if cur is bl else f"{name} · "
            plan.changes += [tag + n for n in notes]
            plan.warnings += [tag + w for w in warn]

    # the line's own header fields
    if "convert_to" in body or "religion" in body:
        edits += _plan_line_fields(edb, bl, body, plan)

    if plan.errors:
        return plan
    if edits:
        text = splice(edb.lines, edits)
        if text != edb.to_text():
            plan.edb_text = text
            reparsed = parse_text(text)
            if reparsed.warnings or not reparsed.get(plan.line):
                plan.errors.append(
                    _i18n.msg("eng.buildings.the_edit_would_produce_an_edb", "the edit would produce an EDB this tool can no longer read - refusing to write it"))
                return plan

    for part in _all_line_bodies(body):
        _check_recruit_limit(mod, edb.get(str(part.get("line") or "")), part, plan,
                             merge_existing=part is not body)

    loc = _plan_localisation(mod, body, plan)
    if loc:
        plan.loc_text = loc

    # Every faction each recruit pool names, so the fix covers what the edit
    # leaves behind as well as what it adds.
    if body.get("fix_ownership"):
        checks: Dict[str, List[str]] = {}
        for part in _all_line_bodies(body):
            for lv in (part.get("levels") or []):
                for op in ((lv.get("capabilities") or [])
                           + (lv.get("faction_capabilities") or [])):
                    if op.get("delete") or op.get("keyword") != "recruit_pool":
                        continue
                    pool = RecruitPool.parse(Capability(keyword="recruit_pool",
                                                        args=str(op.get("args") or "")))
                    if pool is None:
                        continue
                    requires = (clause_text(conditions_from_dicts(op["conditions"]))
                                if "conditions" in op else str(op.get("requires") or ""))
                    checks.setdefault(pool.unit, [])
                    checks[pool.unit] += clause_factions(requires)
        wanted = [{"unit": u, "factions": f} for u, f in checks.items() if f]
        if wanted:
            _plan_ownership(mod, plan, wanted)
    return plan


def _check_recruit_limit(mod, bl: Optional[BuildingLine], body: dict,
                         plan: BuildingPlan, merge_existing: bool = False) -> None:
    """Warn when a level being saved could offer one faction too many units.

    Counted from the payload rather than the file, so the warning is about what
    you are about to write. A level the edit does not mention is skipped: it is
    not changing, and nagging about a mod's pre-existing shape on every unrelated
    save is how a warning gets ignored.

    ``merge_existing`` is for the lines reached through ``also``: those payloads
    carry only the rows being added, so the level's untouched pools have to come
    from the file or every mirrored add would look free.
    """
    cultures = mod.faction_cultures
    if not cultures:
        return
    # The recruitment panel's 32 slots are one of the engine tables M2EX
    # replaces, so on a mod marked for it this is not a limit and saying so on
    # every save is noise. See :mod:`unittransfer.modflags`.
    if getattr(mod, "m2ex", False):
        return
    for lv in (body.get("levels") or []):
        ops = (lv.get("capabilities") or []) + (lv.get("faction_capabilities") or [])
        if not ops:
            continue
        name = str(lv.get("name") or "")
        if merge_existing and bl is not None:
            blk = bl.level(name)
            if blk is not None:
                touched = {op.get("line") for op in ops if op.get("line") is not None}
                ops = ops + [{"keyword": c.keyword, "args": c.args,
                              "requires": c.requires, "line": c.line}
                             for c in blk.capabilities + blk.faction_capabilities
                             if c.line not in touched]
        most: Dict[str, int] = {}
        always: Dict[str, int] = {}
        for op in ops:
            if op.get("delete") or op.get("keyword") != "recruit_pool":
                continue
            requires = (clause_text(conditions_from_dicts(op["conditions"]))
                        if "conditions" in op else str(op.get("requires") or ""))
            gated = _is_gated(requires)
            for f in _pool_factions(requires, cultures):
                most[f] = most.get(f, 0) + 1
                if not gated:
                    always[f] = always.get(f, 0) + 1
        over = [(f, n) for f, n in most.items()
                if n > RECRUIT_LIMIT or always.get(f, 0) > RECRUIT_LIMIT]
        if not over:
            continue
        over.sort(key=lambda r: (-always.get(r[0], 0), -r[1], r[0]))
        for f, n in over[:6]:
            a = always.get(f, 0)
            label = mod.faction_label(f) if hasattr(mod, "faction_label") else f
            if a > RECRUIT_LIMIT:
                plan.warnings.append(
                    _i18n.msg("eng.buildings.can_already_train_units_here_with", "{name}: {label} can already train {a} units here with no conditions attached - over the {RECRUIT_LIMIT} the recruitment panel holds", name=name, label=label, a=a, RECRUIT_LIMIT=RECRUIT_LIMIT))
            else:
                plan.warnings.append(
                    _i18n.msg("eng.buildings.could_reach_units_here_if_every", "{name}: {label} could reach {n} units here if every event, resource and settlement condition lined up at once (limit {RECRUIT_LIMIT}; {a} apply unconditionally)", name=name, label=label, n=n, RECRUIT_LIMIT=RECRUIT_LIMIT, a=a))
        if len(over) > 6:
            plan.warnings.append(_i18n.msg("eng.buildings.and_more_faction_s_over_the", "{name}: …and {x} more faction(s) over the {RECRUIT_LIMIT}-unit limit", name=name, x=len(over) - 6, RECRUIT_LIMIT=RECRUIT_LIMIT))


def _raw_line_edit(plan: BuildingPlan, bl: BuildingLine, part: dict,
                   raw: str) -> LineEdit:
    """One splice replacing a whole building line with hand-edited text.

    The text is checked before it is trusted with the file: it has to still be
    exactly one building line, and still be *this* one. Renaming a line in the
    text would leave every `levels` list, plugin and settlement plan that names
    it pointing at nothing, and unlike a unit's `type` there is no rename flow
    to hand that to - so it is refused rather than warned about.
    """
    from . import codeview
    try:
        doc = codeview.parse("edb", raw)
    except codeview.CodeViewError as e:
        plan.errors.append(_i18n.msg("eng.buildings.the_edited_text_isnt_a_valid", "{name}: the edited text isn't a valid building line: {message}", name=bl.name, message=e.message))
        return LineEdit(bl.start, bl.start, "")
    if doc.ident != bl.name:
        plan.errors.append(
            _i18n.msg("eng.buildings.the_text_renames_the_line_to", "the text renames the line to '{ident}' - a building line's name is used by its levels list and by the settlement plans, so '{name}' has to stay. Rename it everywhere by hand, or not at all.", ident=doc.ident, name=bl.name))
        return LineEdit(bl.start, bl.start, "")
    # box edits made after the text edit still land, on top of the typed text
    text = render_block(raw, part)
    if text != block_text_of(plan, bl):
        plan.changes.append(f"{bl.name}: building line edited as text")
    return LineEdit(bl.start, bl.end, text)


def block_text_of(plan: BuildingPlan, bl: BuildingLine) -> str:
    """The line's current on-disk text (the plan knows the mod it came from)."""
    return block_text(plan.mod.edb, bl) if plan.mod is not None else ""


def _plan_line_fields(edb: EdbFile, bl: BuildingLine, body: dict,
                      plan: BuildingPlan) -> List[LineEdit]:
    """``convert_to`` / ``religion`` on the building line itself."""
    lines = edb.lines
    edits: List[LineEdit] = []
    for key, old in (("convert_to", bl.convert_to), ("religion", bl.religion)):
        if key not in body:
            continue
        new = str(body.get(key) or "").strip()
        if new == old:
            continue
        idx = next((j for j in range(bl.start + 1, bl.end)
                    if _code(lines[j]).split(None, 1)[:1] == [key]), None)
        if idx is None:
            if not new:
                continue
            anchor = bl.levels_line or bl.start + 1
            edits.append(_insert_before(lines, anchor,
                                        _scalar_line(_indent(lines[anchor]), key, new)))
        elif new:
            edits.append(LineEdit(idx, idx + 1,
                                  _scalar_line(_indent(lines[idx]), key, new)))
        else:
            edits.append(LineEdit(idx, idx + 1, ""))
        plan.changes.append(f"{bl.name}: {key} {old or '(unset)'} -> {new or '(none)'}")
    return edits


# ---------------------------------------------------------------------------
# creating a building tree
#
# The one thing this module could not do before: every other operation edits a
# line that is already there. A new tree is three files at once - the EDB block,
# three text keys per level in export_buildings.txt (a level short of any one of
# them is a CTD, and all 1099 real levels measured have all three), and the
# per-culture icons, which are art and stay the modder's to draw.


def upgrade_name(entry: str) -> str:
    """The level an ``upgrades`` entry points at.

    An entry may carry its own clause - ``ce_wooden_wall requires event_counter
    cex_avail_wooden_wall_erebor 1`` - so the level is the first word and the
    rest is a condition on taking that branch. 41 of the 771 upgrade entries in
    the three installed mods are of that shape.
    """
    parts = (entry or "").split(None, 1)
    return parts[0] if parts else ""


#: Vanilla's ceiling on levels in one tree (TWCenter, *List of Hardcoded
#: Limits*). M2TWEOP raises it and mods lean on that - Third Age 6's
#: ``core_building`` is 51 levels deep - so passing it is said, not refused.
VANILLA_MAX_LEVELS = 9

#: Upgrades one level may offer (same source). The deepest real level offers 6.
MAX_UPGRADES = 8

#: Prefixes the game reads on a building line's name, with what each one costs
#: you. Written from a sweep of the 277 real building lines in the three
#: installed mods, not from the reference tool's four one-line hints - two of
#: which are claims about the engine that the real files do not support (see
#: ``docs/upstream/audit-edb.md``).
TREE_PREFIXES: List[Dict[str, str]] = [
    {"prefix": "", "label": "(no prefix)",
     "hint": _i18n.msg("eng.buildings.an_ordinary_settlement_building_what_145", "An ordinary settlement building - what 145 of the 277 real lines are.")},
    {"prefix": "hinterland_", "label": "hinterland_",
     "hint": _i18n.msg("eng.buildings.vanillas_province_wide_lines_roads_farms", "Vanilla's province-wide lines (roads, farms, mines, ports) carry it. Nothing restricts it: the mods use it for 66 different things, 75 lines in all.")},
    {"prefix": "temple_", "label": "temple_",
     "hint": _i18n.msg("eng.buildings.the_religious_lines_all_32_real", "The religious lines. All 32 real ones also carry a `religion` line, so pick a religion below if you take this.")},
    {"prefix": "guild_", "label": "guild_",
     "hint": _i18n.msg("eng.buildings.needs_a_matching_entry_in_data", "Needs a matching entry in data/export_descr_guilds.txt. All 19 real guild_ lines have one, and nothing else in that file does - a guild the file does not name is never offered.")},
    {"prefix": "core_", "label": "core_",
     "hint": _i18n.msg("eng.buildings.the_settlements_own_chain_every_mod", "The settlement's own chain. Every mod measured defines exactly two - core_building and core_castle_building - and both already exist, so a third is not a thing any real mod does.")},
]

#: What this module will and will not do to a whole tree, and why. Same
#: ``ACTIONS``/``REFUSED`` pair the minor-file tabs and the faction roster use,
#: so the screen can show the reason where the button would be.
TREE_ACTIONS = {"create": True, "delete": True, "rename": False}

TREE_REFUSED = {
    "rename": "The name is the key its levels list, its twin's `convert_to`, the "
              "settlement plans and every script line that builds it all point at "
              "- the same ruling the text pane already makes.",
}

_NAME_OK = re.compile(r"^[A-Za-z0-9_]+$")


#: Folders whose .txt files never name a building: the mod's own text (the
#: names and descriptions go with the block, harmlessly) and its art.
_REF_SKIP = ("text/", "ui/", "unit_models/", "animations/", "sounds/", "banners/")
#: How many places a refusal lists before it stops counting them out
_REF_SHOWN = 40


def tree_references(mod, bl: BuildingLine) -> List[str]:
    """Every place outside ``bl``'s own block that names it or one of its levels.

    A building line is named from outside its block: a settlement in
    descr_strat.txt that has it built, the twin line's ``convert_to``, another
    line's ``building_present`` clause, export_descr_guilds.txt, the campaign
    script, trait and ancillary triggers. Deleting the block while any of
    those stands leaves the campaign start, or a save, pointing at a building
    that is no longer there. So those are found first, by whole word, in the
    EDB outside the block and in every other .txt the mod ships, comments left
    out. ``file:line: text`` each.
    """
    return _name_hits(mod, {bl.name} | set(bl.levels), range(bl.start, bl.end))


def _name_hits(mod, names, skip) -> List[str]:
    """``file:line: text`` for every line of code naming one of ``names``, but
    for the EDB's lines in ``skip``."""
    word = re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
                      + r")\b", re.I | re.A)
    plain = [n.lower() for n in names]
    hits: List[str] = []
    for i, line in enumerate(mod.edb.lines):
        if i in skip:
            continue
        code = _code(line)
        if code and word.search(code):
            hits.append(f"{EDB_REL}:{i + 1}: {code[:100]}")
    for f in sorted(mod.data.rglob("*.txt")):
        rel = f.relative_to(mod.data).as_posix()
        if rel.lower() == EDB_REL.lower() or rel.lower().startswith(_REF_SKIP):
            continue
        try:
            text = f.read_text(encoding="latin-1")
        except OSError:
            continue
        low = text.lower()                  # 20 times quicker than the pattern
        if not any(n in low for n in plain):
            continue
        for i, line in enumerate(text.splitlines()):
            code = _code(line)
            if code and word.search(code):
                hits.append(f"{rel}:{i + 1}: {code[:100]}")
    return hits


def plan_delete_tree(mod, name: str) -> BuildingPlan:
    """Take a whole building line out of the EDB, when nothing else names it.

    Refused, with every place listed, while :func:`tree_references` finds the
    line or a level named anywhere else: those are the files to change first.
    The level names in text/export_buildings.txt and the pictures stay: without
    the block nothing reads them, and Undo has less to put back.
    """
    plan = BuildingPlan(mod=mod, line=name, log_action="building-delete")
    if not rome.or_game(mod, mod.edb_path).exists():
        plan.errors.append(_i18n.msg("eng.buildings.has_no_data", "{name} has no data/{EDB_REL}", name=mod.name, EDB_REL=EDB_REL))
        return plan
    edb = mod.edb
    bl = edb.get(name)
    if bl is None:
        plan.errors.append(_i18n.msg("eng.buildings.has_no_building_line_named", "{name} has no building line named {name2}", name=mod.name, name2=repr(name)))
        return plan
    hits = tree_references(mod, bl)
    if hits:
        plan.errors.append(_i18n.msg("eng.buildings.delete_still_named", "{name} is still named in {n} place(s) outside its own block. Deleting it now would leave those pointing at a building that is gone, so take them out first", name=name, n=len(hits)))
        plan.warnings += hits[:_REF_SHOWN]
        if len(hits) > _REF_SHOWN:
            plan.warnings.append(_i18n.msg("eng.buildings.delete_and_more", "... and {n} more", n=len(hits) - _REF_SHOWN))
        return plan
    end = bl.end
    # the blank line that separated it from the next block goes with it
    if end < len(edb.lines) and not edb.lines[end].strip():
        end += 1
    text = "".join(edb.lines[:bl.start] + edb.lines[end:])
    reparsed = parse_text(text)
    if reparsed.get(name) is not None or len(reparsed.warnings) > len(edb.warnings):
        plan.errors.append(_i18n.msg("eng.buildings.delete_would_break_edb", "the EDB would not read the same without this block - refusing to write it"))
        return plan
    plan.edb_text = text
    plan.changes.append(f"building {name} removed, with its {len(bl.levels)} level(s): "
                        + ", ".join(bl.levels))
    plan.warnings.append(_i18n.msg("eng.buildings.delete_leaves_names", "its names in text/export_buildings.txt and its pictures stay; nothing reads them without the block"))
    return plan


# ---------------------------------------------------------------------------
# one tier of a line, added or taken out (Discord, 2026-12-27)


def _levels_line_edit(edb: EdbFile, bl: BuildingLine, names: List[str]) -> LineEdit:
    """The ``levels a b c`` line with these names, its comment kept."""
    raw = edb.lines[bl.levels_line]
    code, comment = _strip_comment(raw)
    sep = ", " if "," in code else " "
    return LineEdit(bl.levels_line, bl.levels_line + 1,
                    _scalar_line(_indent(raw), "levels", sep.join(names), comment.strip()))


def _upgrades_edit(lines: List[str], blk: LevelBlock, want: List[str]) -> Optional[LineEdit]:
    """``blk``'s upgrades block saying ``want``, written in when it has none."""
    if want == blk.upgrades:
        return None
    o, c = blk.upgrades_span
    if (o, c) != (0, 0) and o < c:
        ind = _indent(lines[o + 1]) if c > o + 1 else _indent(lines[o]) + "\t"
        return LineEdit(o + 1, c, "".join(f"{ind}{u}\n" for u in want))
    if (o, c) != (0, 0):
        ind = _indent(lines[o])
    elif blk.scalar_lines:
        ind = _indent(lines[min(blk.scalar_lines.values())])
    else:
        ind = _indent(lines[blk.start]) + "\t"
    body = f"{ind}{{\n" + "".join(f"{ind}\t{u}\n" for u in want) + f"{ind}}}\n"
    if (o, c) != (0, 0):                        # `{ }` on one line
        return LineEdit(o, o + 1, body)
    return _insert_before(lines, blk.end - 1, f"{ind}upgrades\n" + body)


def _shift_convert_to(edb: EdbFile, bl: BuildingLine, at: int, step: int,
                      plan: BuildingPlan) -> List[LineEdit]:
    """The lines that convert into ``bl`` name its levels by number, counted from
    0. A tier put in at ``at`` (``step`` 1) or taken out of it (-1) moves every
    number behind it."""
    edits: List[LineEdit] = []
    for other in edb.buildings:
        if other.convert_to != bl.name:
            continue
        for blk in other.blocks:
            old = blk.scalars.get("convert_to", "")
            if not old.isdigit() or int(old) < at:
                continue
            new = max(0, int(old) + step)
            if new == int(old):                 # the first tier went, the next is 0 now
                continue
            idx = blk.scalar_lines["convert_to"]
            _, comment = _strip_comment(edb.lines[idx])
            edits.append(LineEdit(idx, idx + 1, _scalar_line(
                _indent(edb.lines[idx]), "convert_to", str(new), comment.strip())))
            plan.changes.append(f"{other.name}/{blk.name}: convert_to {old} -> {new}")
    return edits


def _tier_plan(mod, name: str, action: str) -> Tuple[BuildingPlan, Optional[BuildingLine]]:
    plan = BuildingPlan(mod=mod, line=name, log_action=action)
    bl = mod.edb.get(name)
    if bl is None:
        plan.errors.append(_i18n.msg("eng.buildings.has_no_building_line_named", "{name} has no building line named {name2}", name=mod.name, name2=repr(name)))
    return plan, bl


def _finish_tiers(edb: EdbFile, plan: BuildingPlan, edits: List[LineEdit],
                  names: List[str]) -> bool:
    """Splice, and hold the result to the order asked for before it is written."""
    text = splice(edb.lines, edits)
    new = parse_text(text)
    bl = new.get(plan.line)
    if len(new.warnings) > len(edb.warnings) or bl is None or bl.levels != names \
            or {b.name for b in bl.blocks} != set(names) \
            or len(new.buildings) != len(edb.buildings):
        plan.errors.append(_i18n.msg("eng.buildings.the_edit_would_produce_an_edb", "the edit would produce an EDB this tool can no longer read - refusing to write it"))
        return False
    plan.edb_text = text
    return True


def _loc_suffixes(mod) -> List[str]:
    """What may follow a level's name in its text keys: nothing, a culture, or a
    faction (Divide and Conquer has ``{grand_lodge_turks}``)."""
    return [""] + list(dict.fromkeys(list(mod.cultures) + list(mod.faction_cultures)))


def plan_add_level(mod, line: str, spec: dict) -> BuildingPlan:
    """A new tier in an existing line, copied from one of its tiers or empty.

    ``spec``::

        name    the new level's code name
        label   its shown name ('' = the code name spelled out)
        copy    the level to copy: cost, requirements, recruits, bonuses, texts
                and pictures ('' = an empty tier)
        after   the level it follows ('' = first in the line)
        link    the level before upgrades into it, and it into what that one
                upgraded into

    An empty tier takes its requirements, material and settlement size from the
    level it stands beside.
    """
    plan, bl = _tier_plan(mod, line, "building-tier-add")
    if bl is None:
        return plan
    edb = mod.edb
    name = str(spec.get("name") or "").strip()
    copy, after = str(spec.get("copy") or ""), str(spec.get("after") or "")
    taken = edb.by_level()
    if not name:
        plan.errors.append(_i18n.msg("eng.buildings.every_level_needs_a_name", "every level needs a name"))
    elif not _NAME_OK.match(name):
        plan.errors.append(_i18n.msg("eng.buildings.level_letters_digits_and_underscores_only", "level {lname}: letters, digits and underscores only", lname=repr(name)))
    elif name in taken:
        plan.errors.append(_i18n.msg("eng.buildings.already_has_a_level_called_in", "{name} already has a level called {lname}, in the {owner} line - a level name is the key its text, its icons and every settlement plan use, so two of them cannot share one", name=mod.name, lname=repr(name), owner=repr(taken[name][0].name)))
    elif edb.get(name) is not None:
        plan.errors.append(_i18n.msg("eng.buildings.already_has_a_building_line_called", "{name} already has a building line called {name2}", name=mod.name, name2=repr(name)))
    for lv in (copy, after):
        if lv and (bl.level(lv) is None or lv not in bl.levels):
            plan.errors.append(_i18n.msg("eng.buildings.has_no_level", "{name} has no level {lv}", name=line, lv=repr(lv)))
    if plan.errors:
        return plan

    lines = edb.lines
    at = bl.levels.index(after) + 1 if after else 0
    names = bl.levels[:at] + [name] + bl.levels[at:]
    before = bl.level(after) if after else None
    edits = [_levels_line_edit(edb, bl, names)]
    upgrades: List[str] = []
    if spec.get("link"):
        if before is not None:
            upgrades = list(before.upgrades)
            e = _upgrades_edit(lines, before, [name])
            if e is not None:
                edits.append(e)
            plan.changes.append(f"{after}: upgrades {', '.join(before.upgrades) or '(none)'} -> {name}")
        elif bl.levels:
            upgrades = [bl.levels[0]]

    src = bl.level(copy) if copy else None
    if src is not None:
        own = [LineEdit(src.header, src.header + 1,
                        re.sub(r"^(\s*)\S+", lambda m: m.group(1) + name, lines[src.header]))]
        e = _upgrades_edit(lines, src, upgrades)
        if e is not None:
            own.append(e)
        for e in own:
            e.start -= src.header
            e.end -= src.header
        block = splice(lines[src.header:src.end], own)
        plan.changes.append(f"{line}: new level {name}, a copy of {copy}"
                            f" ({len(src.recruits)} recruit pool(s))")
    else:
        beside = before or (bl.blocks[0] if bl.blocks else None)
        lv = {"name": name, "requires": beside.requires if beside else "",
              "settlement": beside.settlement if beside else ""}
        for key in ("material", "settlement_min"):
            if beside is not None and beside.scalars.get(key):
                lv[key] = beside.scalars[key]
        lv = new_tree_spec(mod, {"levels": [lv]})["levels"][0]
        block = _level_text(lv, upgrades, _tree_indent(edb))
        plan.changes.append(f"{line}: new empty level {name}")
    # in the file it stands where it stands on the levels line
    if before is not None:
        edits.append(_insert_before(lines, before.end, block))
    else:
        edits.append(_insert_before(lines, bl.level(bl.levels[0]).header, block))
    edits += _shift_convert_to(edb, bl, at, 1, plan)
    if not _finish_tiers(edb, plan, edits, names):
        return plan
    if len(names) > VANILLA_MAX_LEVELS and not getattr(mod, "m2ex", False):
        plan.warnings.append(
            _i18n.msg("eng.buildings.levels_vanilla_stops_at_per_tree", "{levels_n} levels - vanilla stops at {VANILLA_MAX_LEVELS} per tree and crashes past it. M2TWEOP raises the ceiling and mods use that (Third Age 6's core_building is 51 deep), so this only works with EOP.", levels_n=len(names), VANILLA_MAX_LEVELS=VANILLA_MAX_LEVELS))
    if at < len(bl.levels):
        plan.warnings.append(_i18n.msg("eng.buildings.tier_moves_saves", "a saved campaign remembers a building by its place in the line, so in saves made before this the tiers behind it are one off. Start a new campaign."))

    label = str(spec.get("label") or "").strip() or name.replace("_", " ").title()
    text, _ = localization.read_for_edit(mod.data / LOC_REL, mod)
    if not text.strip():
        plan.errors.append(
            _i18n.msg("eng.buildings.has_no_data_so_the_new", "{name} has no data/{LOC_REL}, so the new levels would have no names - and a level with no text key crashes the game. Nothing written.", name=mod.name, LOC_REL=LOC_REL))
        plan.edb_text = ""
        return plan
    # each of the three keys is written even when empty: a level short of one
    # closes the game
    writes = {name: label, name + "_desc": "", name + "_desc_short": ""}
    for suffix in _loc_suffixes(mod) if copy else ():
        rec = mod.building_loc.get(loc_key(copy, suffix))
        if rec is not None:
            key = loc_key(name, suffix)
            writes.update({key: label, key + "_desc": rec.descr or "",
                           key + "_desc_short": rec.descr_short or ""})
    plan.loc_text = stringsbin.upsert_txt(text, writes)
    plan.changes.append(f"{name}: {len(writes)} text keys written, shown as {label!r}")

    if copy:
        vanilla = config.get_vanilla_ui_root()
        for culture in mod.cultures:
            for kind in ("small", "large"):
                hit, _where = find_icon(mod, culture, copy, kind, vanilla)
                # only the culture's own picture, not one borrowed for the screen
                if hit is None or hit.stem.lower() != icon_stem(culture, copy, kind).lower():
                    continue
                pairs = [(kind, hit)]
                if kind == "small":
                    pairs.append(("construction", _construction_twin(mod, hit, culture, copy, vanilla)))
                for k, path in pairs:
                    ext = path.suffix.lower() if path.suffix.lower() in (".tga", ".dds") else ".tga"
                    plan.copied.append((f"ui/{culture}/buildings/{icon_stem(culture, name, k)}{ext}", path))
        if plan.copied:
            plan.changes.append(f"+ {len(plan.copied)} building pictures copied from {copy}")
    else:
        spec1 = {"levels": [{"name": name, "label": label}]}
        _plan_cards(mod, spec1, plan, [s for s in icon_slots(mod, spec1) if not s["found"]])
    return plan


def plan_remove_level(mod, line: str, name: str) -> BuildingPlan:
    """Take one tier out of its line; what upgraded into it upgrades into what it
    did. Refused, with the places listed, while the campaign start, a script or
    a clause names it. Its texts and pictures stay, as :func:`plan_delete_tree`
    leaves them."""
    plan, bl = _tier_plan(mod, line, "building-tier-remove")
    if bl is None:
        return plan
    edb = mod.edb
    blk = bl.level(name)
    if blk is None or name not in bl.levels:
        plan.errors.append(_i18n.msg("eng.buildings.has_no_level", "{name} has no level {lv}", name=line, lv=repr(name)))
        return plan
    if len(bl.levels) < 2:
        plan.errors.append(_i18n.msg("eng.buildings.tier_is_the_last", "{name} is the only level of {line}. Delete the building instead.", name=name, line=line))
        return plan
    # the line's own mentions are the ones rewritten below
    skip = set(range(blk.header, blk.end)) | {bl.levels_line}
    for b in bl.blocks:
        skip |= set(range(b.upgrades_span[0], b.upgrades_span[1] + 1)) if b.upgrades_span != (0, 0) else set()
    # a level may be called `castle` or `market`, words those files use for other
    # things: only a line about buildings is one that builds or tests this level
    about = re.compile(r"building|(?<![A-Za-z0-9_])" + re.escape(line) + r"(?![A-Za-z0-9_])", re.I)
    hits = [h for h in _name_hits(mod, {name}, skip) if about.search(h.split(": ", 1)[1])]
    if hits:
        plan.errors.append(_i18n.msg("eng.buildings.delete_still_named", "{name} is still named in {n} place(s) outside its own block. Deleting it now would leave those pointing at a building that is gone, so take them out first", name=name, n=len(hits)))
        plan.warnings += hits[:_REF_SHOWN]
        if len(hits) > _REF_SHOWN:
            plan.warnings.append(_i18n.msg("eng.buildings.delete_and_more", "... and {n} more", n=len(hits) - _REF_SHOWN))
        return plan

    at = bl.levels.index(name)
    names = [n for n in bl.levels if n != name]
    edits = [_levels_line_edit(edb, bl, names), LineEdit(blk.header, blk.end, "")]
    plan.changes.append(f"{line}: level {name} removed, with {len(blk.recruits)} recruit pool(s)")
    for b in bl.blocks:
        if b is blk or name not in [upgrade_name(u) for u in b.upgrades]:
            continue
        have = {upgrade_name(u) for u in b.upgrades}
        want: List[str] = []
        for u in b.upgrades:
            want += ([x for x in blk.upgrades if upgrade_name(x) not in have]
                     if upgrade_name(u) == name else [u])
        edits.append(_upgrades_edit(edb.lines, b, want))
        plan.changes.append(f"{b.name}: upgrades {', '.join(b.upgrades)} -> {', '.join(want) or '(none)'}")
    edits += _shift_convert_to(edb, bl, at, -1, plan)
    if not _finish_tiers(edb, plan, edits, names):
        return plan
    if at < len(names):
        plan.warnings.append(_i18n.msg("eng.buildings.tier_moves_saves", "a saved campaign remembers a building by its place in the line, so in saves made before this the tiers behind it are one off. Start a new campaign."))
    plan.warnings.append(_i18n.msg("eng.buildings.delete_leaves_names", "its names in text/export_buildings.txt and its pictures stay; nothing reads them without the block"))
    return plan


def _tree_indent(edb: EdbFile) -> str:
    """One level of indentation, taken from the file being written into.

    The EDB is hand-maintained and the three installed mods are not consistent
    with each other (or, in Third Age 6's case, with themselves), so a new block
    copies whatever the file's own `levels` lines use rather than imposing tabs
    on a file written with spaces.
    """
    for bl in edb.buildings:
        if bl.levels_line:
            ind = _indent(edb.lines[bl.levels_line])
            if ind:
                return ind
    return "\t"


def _level_text(lv: dict, upgrades: List[str], indent: str) -> str:
    """One level's block, from a filled-in row of the new-tree form."""
    i2, i3, i4 = indent * 2, indent * 3, indent * 4
    head = lv["name"]
    if str(lv.get("settlement") or "").strip():
        head += " " + str(lv["settlement"]).strip()
    if str(lv.get("requires") or "").strip():
        head += " requires " + str(lv["requires"]).strip()
    out = [f"{i2}{head}\n{i2}{{\n", f"{i3}capability\n{i3}{{\n"]
    out += [f"{i4}{str(cap).strip()}\n" for cap in lv.get("capabilities") or []]
    out.append(f"{i3}}}\n")
    for key in ("material", "construction", "cost", "settlement_min"):
        val = str(lv.get(key, "")).strip()
        if val:
            out.append(f"{i3}{key} {val}\n")
    out.append(f"{i3}upgrades\n{i3}{{\n")
    out += [f"{i4}{u}\n" for u in upgrades]
    out.append(f"{i3}}}\n{i2}}}\n")
    return "".join(out)


def new_tree_text(spec: dict, indent: str = "\t") -> str:
    """Render a whole ``building … { … }`` block from the new-tree form.

    Every level is chained into the next through its ``upgrades`` block, because
    that is the only thing that makes a tree a tree - and the direction is
    forced: all 771 upgrade entries in the three installed mods point at a level
    listed *after* them on the `levels` line, which is what TWCenter's hardcoded
    limits say the engine requires.
    """
    i1 = indent
    name = str(spec.get("name") or "").strip()
    levels = list(spec.get("levels") or [])
    names = [str(lv.get("name") or "").strip() for lv in levels]

    out = [f"building {name}\n", "{\n"]
    if str(spec.get("convert_to") or "").strip():
        out.append(f"{i1}convert_to {str(spec['convert_to']).strip()}\n")
    if str(spec.get("religion") or "").strip():
        out.append(f"{i1}religion {str(spec['religion']).strip()}\n")
    out.append(f"{i1}levels {' '.join(names)}\n")
    out.append(f"{i1}{{\n")
    for pos, lv in enumerate(levels):
        out.append(_level_text(dict(lv, name=names[pos]), names[pos + 1:pos + 2], indent))
    out.append(f"{i1}}}\n")
    # every one of the 277 real building lines has one, empty or not
    out.append(f"{i1}plugins\n{i1}{{\n{i1}}}\n")
    out.append("}\n")
    return "".join(out)


def _median(vals: List[float]) -> float:
    vals = sorted(vals)
    return vals[len(vals) // 2] if vals else 0


def temple_spec(mod, religion: str, factions: List[str]) -> dict:
    """96f: a temple chain for ``religion`` from nothing, as a new-tree spec.

    The numbers are this mod's usual temple numbers: the lines that carry a
    ``religion`` give the usual number of levels, and each level, by its place
    in the chain, the median cost and turns, the usual town size, and the
    median of its plain (unconditional) ``religion_level`` and
    ``happiness_bonus``. A mod with no temple lines gets three levels at the
    new-tree defaults, each one a step of faith. Built by ``factions`` (all
    of the mod's cultures when none are picked). City levels, the way every
    temple line in the installed mods is."""
    religion = (religion or "").strip()
    temples = [b for b in mod.edb.buildings if b.religion and b.blocks]
    city = [b for b in temples if all(lb.settlement != "castle" for lb in b.blocks)] or temples
    count = int(_median([len(b.blocks) for b in city])) if city else 3
    count = max(1, min(count, VANILLA_MAX_LEVELS))

    def plain(lb, key):
        return [float((c.args.split() or ["0"])[-1]) for c in lb.capabilities
                if c.keyword == key and not c.requires.strip()
                and re.fullmatch(r"(bonus\s+)?-?\d+(\.\d+)?", c.args.strip())]

    from collections import Counter
    levels = []
    for pos in range(count):
        at = [b.blocks[pos] for b in city if len(b.blocks) > pos]
        lv: Dict = {"name": f"{religion}_temple_{pos + 1}",
                    "label": f"{religion.replace('_', ' ').title()} Temple {pos + 1}"}
        caps = []
        if at:
            for key in ("cost", "construction"):
                nums = [float(lb.scalars[key]) for lb in at
                        if re.fullmatch(r"\d+(\.\d+)?", lb.scalars.get(key, ""))]
                if nums:
                    lv[key] = str(int(_median(nums)))
            sizes = Counter(lb.scalars.get("settlement_min") for lb in at if lb.scalars.get("settlement_min"))
            if sizes:
                lv["settlement_min"] = sizes.most_common(1)[0][0]
            mats = Counter(lb.scalars.get("material") for lb in at if lb.scalars.get("material"))
            if mats:
                lv["material"] = mats.most_common(1)[0][0]
            for key in ("religion_level", "happiness_bonus"):
                vals = [v for lb in at for v in plain(lb, key)[:1]]
                # said only when most of the temples at this place say it
                if len(vals) * 2 > len(at):
                    caps.append(f"{key} bonus {int(_median(vals))}")
        else:
            caps.append(f"religion_level bonus {pos + 1}")
        lv["capabilities"] = caps
        levels.append(lv)
    picked = [f.strip() for f in factions or [] if f.strip()]
    requires = ("factions { " + "".join(f"{f}, " for f in picked) + "}") if picked else ""
    fc = faction_cultures(mod) if picked else {}
    return {"name": f"temple_{religion}", "religion": religion, "settlement": "city",
            "requires": requires, "levels": levels, "from_temples": len(city),
            "draw_cards": True, "card_cultures": sorted({fc[f] for f in picked if f in fc})}


def _default_requires(mod) -> str:
    """``factions { … }`` naming every culture the mod has.

    A new tree nobody can build is the easiest thing in the world to write here
    - Third Age 6 ships four levels whose clause is a literal `factions { }` -
    so the default is "everyone", spelled with this mod's own names rather than
    with vanilla's. The reference tool's new-building default is a hardcoded
    ``northern_european, southern_european``, which in Divide and Conquer means
    two of its nine cultures.

    "Everyone" is the cultures a faction in this mod actually belongs to, not
    every culture the file declares: Third Age 6's ``descr_cultures.txt`` lists
    22, of which ten have no faction and no building art at all (``dummy``,
    ``avari``, ``warg_riders`` …), and naming those in the clause would say
    nothing while making it three times as long to read.
    """
    used = sorted(set(faction_cultures(mod).values()))
    names = used or minorfiles.culture_names(mod) or cultures_of(mod)
    if not names:
        return ""
    return "factions { " + "".join(f"{c}, " for c in names) + "}"


def new_tree_spec(mod, spec: dict) -> dict:
    """Fill a half-written new-tree form in, so the preview shows real text.

    The form may send nothing but a name and a level count; everything else has
    a default taken from the mod rather than from vanilla.
    """
    out = dict(spec)
    out["name"] = str(spec.get("name") or "").strip()
    settlement = str(spec.get("settlement") or "").strip()
    requires = str(spec.get("requires") or "").strip() or _default_requires(mod)
    levels = []
    for pos, lv in enumerate(spec.get("levels") or []):
        lv = dict(lv)
        lv["name"] = str(lv.get("name") or "").strip()
        lv.setdefault("settlement", settlement)
        lv["requires"] = str(lv.get("requires") or "").strip() or requires
        lv.setdefault("material", "wooden")
        lv.setdefault("construction", "2")
        lv.setdefault("cost", str(600 * (pos + 1)))
        lv.setdefault("settlement_min", SETTLEMENT_LEVELS[min(pos, len(SETTLEMENT_LEVELS) - 1)])
        # An empty box is absent, not blank: the form sends "" for a level whose
        # shown name you left alone, and a level whose `{name}` key is empty is
        # a blank entry in the construction panel.
        lv["label"] = (str(lv.get("label") or "").strip()
                       or lv["name"].replace("_", " ").title())
        lv["descr"] = str(lv.get("descr") or "")
        lv["descr_short"] = str(lv.get("descr_short") or "")
        levels.append(lv)
    out["levels"] = levels
    return out


def icon_slots(mod, spec: dict) -> List[dict]:
    """The building-card files a new tree will want, and which already exist.

    Written down rather than written: these are TGA art, and the toolkit has
    nothing to put in them. A level with no card is not a crash - the same
    ruling Phase 10a made about pips and settlement cards - so this is a list to
    draw against, not a list of faults.

    One row per level and culture, carrying both files: they are drawn as a pair
    (the button and the constructed picture) and nobody makes one without the
    other. Only the cultures with a ``data/ui/<culture>/buildings`` folder are
    listed - a culture the mod has no art folder for has no slot to fill.
    """
    vanilla = config.get_vanilla_ui_root()
    out: List[dict] = []
    for lv in (spec.get("levels") or []):
        level = str(lv.get("name") or "")
        for culture in (cultures_of(mod) or list(mod.cultures)):
            row = {"level": level, "culture": culture, "found": True}
            for kind in ("small", "large"):
                found, source = find_icon(mod, culture, level, kind, vanilla)
                row[kind] = f"data/ui/{culture}/buildings/{icon_stem(culture, level, kind)}.tga"
                row[kind + "_found"] = bool(found)
                row[kind + "_source"] = source
                row["found"] = row["found"] and bool(found)
            out.append(row)
    return out


def plan_new_tree(mod, spec: dict) -> BuildingPlan:
    """Plan the whole of a new building tree: EDB block, then its text keys.

    Refuses rather than half-writes. A name already in the file, a level name
    already used *anywhere* in the EDB (level names are the EDB's one global
    namespace - ``EdbFile.by_level`` and every text key rely on it) or a name the
    game cannot read all stop the plan, because the second half of this job
    writes into a different file and there is no such thing as a tree that
    reached one of them.
    """
    spec = new_tree_spec(mod, spec)
    plan = BuildingPlan(mod=mod, line=spec["name"], created=True)
    edb = mod.edb
    if not rome.or_game(mod, mod.edb_path).exists():
        plan.errors.append(_i18n.msg("eng.buildings.has_no_data", "{name} has no data/{EDB_REL}", name=mod.name, EDB_REL=EDB_REL))
        return plan

    name = spec["name"]
    levels = spec["levels"]
    if not name:
        plan.errors.append(_i18n.msg("eng.buildings.the_new_building_line_needs_a", "the new building line needs a name"))
    elif not _NAME_OK.match(name):
        plan.errors.append(_i18n.msg("eng.buildings.is_not_a_name_the_edb", "{name} is not a name the EDB can carry - letters, digits and underscores only, and no spaces", name=repr(name)))
    elif edb.get(name) is not None:
        plan.errors.append(_i18n.msg("eng.buildings.already_has_a_building_line_called", "{name} already has a building line called {name2}", name=mod.name, name2=repr(name)))
    if not levels:
        plan.errors.append(_i18n.msg("eng.buildings.a_building_line_needs_at_least", "a building line needs at least one level"))

    taken = edb.by_level()
    seen: set = set()
    for lv in levels:
        lname = lv["name"]
        if not lname:
            plan.errors.append(_i18n.msg("eng.buildings.every_level_needs_a_name", "every level needs a name"))
        elif not _NAME_OK.match(lname):
            plan.errors.append(_i18n.msg("eng.buildings.level_letters_digits_and_underscores_only", "level {lname}: letters, digits and underscores only", lname=repr(lname)))
        elif lname in taken:
            owner = taken[lname][0].name
            plan.errors.append(
                _i18n.msg("eng.buildings.already_has_a_level_called_in", "{name} already has a level called {lname}, in the {owner} line - a level name is the key its text, its icons and every settlement plan use, so two of them cannot share one", name=mod.name, lname=repr(lname), owner=repr(owner)))
        elif lname in seen:
            plan.errors.append(_i18n.msg("eng.buildings.level_is_in_the_new_line", "level {lname} is in the new line twice", lname=repr(lname)))
        seen.add(lname)
    if name and name in taken:
        plan.errors.append(_i18n.msg("eng.buildings.is_already_the_name_of_a", "{name} is already the name of a level in the {name2} line", name=repr(name), name2=repr(taken[name][0].name)))
    if plan.errors:
        return plan

    if len(levels) > VANILLA_MAX_LEVELS:
        plan.warnings.append(
            _i18n.msg("eng.buildings.levels_vanilla_stops_at_per_tree", "{levels_n} levels - vanilla stops at {VANILLA_MAX_LEVELS} per tree and crashes past it. M2TWEOP raises the ceiling and mods use that (Third Age 6's core_building is 51 deep), so this only works with EOP.", levels_n=len(levels), VANILLA_MAX_LEVELS=VANILLA_MAX_LEVELS))
    for prefix, why in (("guild_", "needs a matching entry in "
                                   "data/export_descr_guilds.txt - all 19 real "
                                   "guild_ lines have one, and a guild that file "
                                   "does not name is never offered"),
                        ("core_", "is the settlement's own chain; every mod "
                                  "measured defines exactly core_building and "
                                  "core_castle_building, and nothing suggests a "
                                  "third one does anything")):
        if name.startswith(prefix):
            plan.warnings.append(f"a {prefix} line {why}.")
    if name.startswith("temple_") and not str(spec.get("religion") or "").strip():
        plan.warnings.append(_i18n.msg("eng.buildings.every_one_of_the_32_real", "every one of the 32 real temple_ lines also carries a `religion` line; this one has none."))
    convert = str(spec.get("convert_to") or "").strip()
    if convert and edb.get(convert) is None:
        plan.warnings.append(_i18n.msg("eng.buildings.convert_to_names_which_this_edb", "convert_to names {convert}, which this EDB has no building line for", convert=repr(convert)))

    block = new_tree_text(spec, _tree_indent(edb))
    text = edb.to_text()
    if text and not text.endswith("\n"):
        text += "\n"
    text += "\n" + block
    reparsed = parse_text(text)
    new = reparsed.get(name)
    if reparsed.warnings or new is None or len(new.blocks) != len(levels):
        plan.errors.append(_i18n.msg("eng.buildings.the_new_line_would_produce_an", "the new line would produce an EDB this tool can no longer read - refusing to write it"))
        return plan
    plan.edb_text = text
    plan.changes.append(f"{name}: new building line, {len(levels)} level"
                        f"{'' if len(levels) == 1 else 's'} "
                        f"({', '.join(lv['name'] for lv in levels)})")

    plan.loc_text = _plan_new_localisation(mod, spec, plan)
    plan.slots = icon_slots(mod, spec)
    missing = [s for s in plan.slots if not s["found"]]
    if missing and spec.get("draw_cards"):
        _plan_cards(mod, spec, plan, missing)
        missing = [s for s in missing if not s.get("drawn")]
    if missing:
        plan.warnings.append(
            _i18n.msg("eng.buildings.of_building_cards_have_no_picture", "{missing_n} of {slots_n} building cards have no picture yet - those levels show a blank card until you draw them. The paths are listed below; this is art, not a fault.", missing_n=len(missing), slots_n=len(plan.slots)))
    return plan


def card_sizes(mod) -> Dict[str, Tuple[int, int]]:
    """The size most of this mod's loose building cards are, small, large and in the
    construction folder; vanilla's 78x62, 300x245 and 64x51 when it has none."""
    from collections import Counter
    sizes = {"small": Counter(), "large": Counter(), "construction": Counter()}
    try:
        from PIL import Image
        ui = Path(mod.data, "ui")
        files = (sorted(ui.glob("*/buildings/#*.tga"))[:400]
                 + sorted(ui.glob("*/buildings/construction/#*.tga"))[:200])
        for f in files:
            try:
                with Image.open(f) as im:
                    sizes["construction" if f.parent.name.lower() == "construction" else
                          "large" if f.stem.endswith("_constructed") else "small"][im.size] += 1
            except (OSError, ValueError):
                continue
    except ImportError:
        pass
    out = {"small": (78, 62), "large": (300, 245), "construction": (64, 51)}
    for k, c in sizes.items():
        if c:
            out[k] = c.most_common(1)[0][0]
    return out


#: How far in from the edge the game's frame on a big building picture can
#: reach. Measured on the vanilla pictures: a 19 pixel border along the sides,
#: 23 along the diagonal where the inner corners round off.
FRAME_REACH = 24
FRAME_SIDE = 19
_FRAME: Dict[str, object] = {}


def _art_stems(van, culture: str) -> List[str]:
    """Every picture stem one vanilla art source holds for one culture."""
    if isinstance(van, GameUi):
        own = [k.split("/", 1)[1] for k in van.packed if k.startswith(culture + "/")]
        return own + list(_index(van.loose / culture / "buildings"))
    if van.packed:
        return [k.split("/", 1)[1] for k in van.manifest if k.startswith(culture + "/")]
    return list(_index(van.root / culture / "buildings"))


def constructed_frame(mod, vanilla_root=None):
    """The border the game draws round every big building picture, as
    ``(picture, mask)``, or None when no vanilla art can be found.

    The frame is not a separate file: it is painted into each of the game's
    ``_constructed`` pictures, the same in all of them. So it is taken from
    them: a few are read, and the pixels near the edge that all of them agree
    on are the frame. With only one picture to go on, the measured border width
    stands in.
    """
    sources = [v for v in (game_ui(mod), vanilla_ui(vanilla_root)) if v is not None]
    key = "|".join(str(getattr(v, "root", "")) for v in sources)
    if key in _FRAME:
        return _FRAME[key]
    from collections import Counter
    from PIL import Image, ImageChops
    pics = []
    for van in sources:
        for culture in van.cultures:
            for stem in sorted(_art_stems(van, culture)):
                if not stem.endswith("_constructed"):
                    continue
                path = van.lookup(culture, stem)
                if path is None:
                    continue
                try:
                    with Image.open(path) as im:
                        pics.append(im.convert("RGBA"))
                except (OSError, ValueError):
                    continue
                if len(pics) >= 4:
                    break
            if len(pics) >= 4:
                break
        if len(pics) >= 4:
            break
    if not pics:
        _FRAME[key] = None
        return None
    size = Counter(p.size for p in pics).most_common(1)[0][0]
    pics = [p for p in pics if p.size == size]
    w, h = size
    near = Image.new("L", size, 0)
    reach = FRAME_REACH if len(pics) > 1 else FRAME_SIDE
    near.paste(255, (0, 0, w, h))
    near.paste(0, (reach, reach, w - reach, h - reach))
    same = Image.new("L", size, 255)
    for other in pics[1:]:
        diff = ImageChops.difference(pics[0], other).convert("L")
        same = ImageChops.multiply(same, diff.point(lambda v: 255 if v == 0 else 0))
    mask = ImageChops.multiply(near, same)
    _FRAME[key] = (pics[0], mask)
    return _FRAME[key]


#: Where a picture for a copy can come from
ART_FROM = ("mod", "other", "game")


def _art_source(mod, src: dict, kind: str, registry=None, vanilla_root=None):
    """``(path, says)`` for the picture a copy reads, or ``(None, why not)``."""
    where = str(src.get("where") or "mod")
    culture = str(src.get("culture") or "")
    level = str(src.get("level") or "")
    if where not in ART_FROM or not culture or not level:
        return None, _i18n.msg("eng.buildings.art_no_culture_or_level", "the picture to copy names no culture or level")
    stem = icon_stem(culture, level, kind)
    if where == "game":
        for van in (game_ui(mod), vanilla_ui(vanilla_root)):
            if van is None:
                continue
            hit = van.lookup(culture, stem)
            if hit is not None:
                return hit, _i18n.msg("eng.buildings.art_the_games", "the game's {stem}", stem=stem)
        return None, _i18n.msg("eng.buildings.art_game_has_no", "the game has no {stem}", stem=stem)
    other = mod
    if where == "other":
        name = str(src.get("mod") or "")
        if registry is None or name not in registry.names():
            return None, _i18n.msg("eng.buildings.art_no_mod_called", "no mod called {name}", name=repr(name))
        other = registry.get(name)
    hit = _lookup(other.data / "ui" / culture / "buildings", stem)
    if hit is None:
        # the mod's own art first; what it shows from its game second, which is
        # the picture on screen when a mod ships none of its own
        hit, found = find_icon(other, culture, level, kind, vanilla_root)
        if hit is not None:
            return hit, (_i18n.msg("eng.buildings.art_mods_own", "{mod}'s {stem}", mod=other.name, stem=stem) if found == "mod"
                         else _i18n.msg("eng.buildings.art_from_its_game", "{stem} from the game {mod} shows it from", mod=other.name, stem=stem))
    if hit is None:
        return None, _i18n.msg("eng.buildings.art_mod_has_no", "{mod} has no {stem} of its own", mod=other.name, stem=stem)
    return hit, _i18n.msg("eng.buildings.art_mods_own", "{mod}'s {stem}", mod=other.name, stem=stem)


def _construction_twin(mod, small: Path, culture: str, level: str, vanilla_root=None) -> Path:
    """The construction folder's picture that goes with a small one, or the small one
    itself where there is none. Both from the same place: a mod that redrew only
    the small one is not paired with the game's old one."""
    stem = icon_stem(culture, level, "construction")
    hit = _lookup(small.parent, stem)
    if hit is None:
        for van in (game_ui(mod), vanilla_ui(vanilla_root)):
            if van is not None and van.lookup(culture, icon_stem(culture, level)) == small:
                hit = van.lookup(culture, stem)
                break
    return hit or small


def art_sources(mod, registry=None, other: str = "", vanilla_root=None) -> dict:
    """What the art copy dialog can pick from: the other mods, the cultures the
    game's own building art covers (loose and packed), and with ``other`` that
    mod's cultures."""
    game = set()
    for van in (game_ui(mod), vanilla_ui(vanilla_root)):
        if van is not None:
            game |= set(van.cultures)
    out = {"mods": [n for n in (registry.names() if registry else []) if n != mod.name],
           "game": sorted(game), "other": []}
    if other and registry is not None and other in registry.names():
        o = registry.get(other)
        try:
            folders = {p.name for p in (o.data / "ui").iterdir() if (p / "buildings").is_dir()}
        except OSError:
            folders = set()
        out["other"] = sorted(folders | set(o.cultures))
    return out


def plan_art_copy(mod, body: dict, registry=None, vanilla_root=None) -> dict:
    """Copy one level's building pictures into other cultures of this mod.

    ``body``::

        level    the level the pictures are FOR in this mod
        to       cultures to write
        kinds    any of small, large; small is also written to the construction
                 folder, where the game looks for it while the level can be built
        from     {where: mod|other|game, mod, culture, level} - the picture to
                 copy; a level may borrow another level's art
        fit      cut each picture to the size this mod's cards are
        frame    lay the game's frame over the big picture

    Each target is ``data/ui/<culture>/buildings/#<culture>_<level>.tga`` (or
    the mod's own ``.dds`` when the copy is one); a same-stem file with the other
    extension is removed so only one answers to the name, as for a replaced
    picture. Planned and written through :mod:`images`, so Undo puts it back.
    """
    from . import images
    out = {"ok": False, "rows": [], "warnings": [], "error": "", "changes": []}
    level = str(body.get("level") or "")
    to = [str(c) for c in (body.get("to") or []) if str(c)]
    kinds = [k for k in (body.get("kinds") or ["small", "large"]) if k in ("small", "large")]
    if not level or not mod.edb.by_level().get(level):
        out["error"] = _i18n.msg("eng.buildings.art_no_level", "{mod} has no building level {level}", mod=mod.name, level=repr(level))
        return out
    if not to or not kinds:
        out["error"] = _i18n.msg("eng.buildings.art_pick_one", "pick at least one culture and one picture")
        return out
    bad = [c for c in to if not _NAME_OK.match(c)]
    if bad:
        out["error"] = _i18n.msg("eng.buildings.art_not_a_culture", "not a culture name: {names}", names=', '.join(bad))
        return out
    src = dict(body.get("from") or {})
    src.setdefault("level", level)
    sizes = card_sizes(mod) if body.get("fit") else {}
    frame = constructed_frame(mod, vanilla_root) if body.get("frame") else None
    if body.get("frame") and frame is None:
        out["warnings"].append(_i18n.msg("eng.buildings.art_no_frame", "no vanilla building art was found to take the frame from"))
    found = []
    for kind in kinds:
        path, says = _art_source(mod, src, kind, registry, vanilla_root)
        if path is None:
            out["warnings"].append(says)
            continue
        found.append((kind, path, says))
        if kind == "small":
            found.append(("construction", _construction_twin(mod, path, src["culture"], src["level"], vanilla_root), says))
    for kind, path, says in found:
        pick_frame = frame if kind == "large" else None
        size = sizes.get(kind)
        native = path.suffix.lower() in images.NATIVE_EXTS
        redraw = bool(size or pick_frame) or not native
        ext = ".tga" if redraw else path.suffix.lower()
        for culture in to:
            stem = icon_stem(culture, level, kind)
            if (src.get("where") or "mod") == "mod" and culture == src.get("culture") \
                    and src["level"] == level:
                continue                      # a picture onto itself
            rel = f"ui/{culture}/buildings/{stem}{ext}"
            other = images._swap_ext(rel, ".dds" if ext == ".tga" else ".tga")
            row = {"rel": rel, "exists": (mod.data / rel).is_file(),
                   "drops": [other] if (mod.data / other).is_file() else [],
                   "src": str(path), "kind": kind, "says": says,
                   "size": list(size) if size else [], "frame": pick_frame is not None}
            out["rows"].append(row)
            out["changes"].append(f"{rel} <- {says}")
    if not out["rows"]:
        out["error"] = out["error"] or _i18n.msg("eng.buildings.art_nothing_to_copy", "nothing to copy")
        return out
    out["ok"] = True
    return out


def apply_art_copy(mod, body: dict, registry=None, vanilla_root=None) -> dict:
    """Write what :func:`plan_art_copy` lists. Re-planned here, never trusted."""
    from . import images
    p = plan_art_copy(mod, body, registry, vanilla_root)
    if not p["ok"]:
        raise ValueError(p["error"])
    frame = constructed_frame(mod, vanilla_root) if body.get("frame") else None
    rows = []
    for r in p["rows"]:
        src = Path(r["src"])
        if r["size"] or r["frame"] or src.suffix.lower() not in images.NATIVE_EXTS:
            data = images.render(src, tuple(r["size"]) or None,
                                 frame if r["frame"] else None)
        else:
            data = None
        rows.append({"rel": r["rel"], "drops": r["drops"], "src": src, "data": data})
    level = str(body.get("level") or "")
    out = images.commit(mod, rows, p["warnings"],
                        lambda n, d: (_i18n.msg("eng.buildings.art_copied_summary", "building art for {level}: {n} picture(s) copied", level=level, n=n)
                                      if not d else _i18n.msg("eng.buildings.art_copied_removed_summary", "building art for {level}: {n} picture(s) copied, {d} removed", level=level, n=n, d=d)),
                        level, action="building-art")
    out["changes"] = p["changes"]
    return out


def draw_card(label: str, size: Tuple[int, int]) -> bytes:
    """96f: a plain building card: the level's shown name on a dark panel with a
    gold edge, ``size`` pixels, as TGA. A placeholder that reads, until real art
    is drawn."""
    import io
    import textwrap
    from PIL import Image, ImageDraw, ImageFont
    w, h = size
    im = Image.new("RGBA", (w, h), (46, 38, 30, 255))
    d = ImageDraw.Draw(im)
    edge = max(1, min(w, h) // 30)
    d.rectangle((0, 0, w - 1, h - 1), outline=(176, 146, 82, 255), width=edge)
    px = max(8, h // 6)
    font = ImageFont.load_default(size=px)
    chars = max(4, int((w - 4 * edge) / (px * 0.55)))
    lines = textwrap.wrap(label, chars)[:3] or [""]
    d.multiline_text((w / 2, h / 2), "\n".join(lines), fill=(232, 220, 190, 255), font=font,
                     anchor="mm", align="center", spacing=max(1, px // 5))
    buf = io.BytesIO()
    im.save(buf, "TGA")
    return buf.getvalue()


def _plan_cards(mod, spec: dict, plan: BuildingPlan, missing: List[dict]) -> None:
    """96f: draw the cards a new tree has no picture for, in the cultures
    ``spec['card_cultures']`` names (every culture when it names none)."""
    want = set(spec.get("card_cultures") or [])
    labels = {lv["name"]: lv.get("label") or lv["name"] for lv in spec.get("levels") or []}
    try:
        sizes = card_sizes(mod)
        for s in missing:
            if want and s["culture"] not in want:
                continue
            for kind in ("small", "large"):
                if s.get(kind + "_found"):
                    continue
                rel = s[kind][5:] if s[kind].lower().startswith("data/") else s[kind]
                plan.drawn.append((rel, draw_card(labels.get(s["level"], s["level"]), sizes[kind])))
                if kind == "small":
                    rel = f"ui/{s['culture']}/buildings/{icon_stem(s['culture'], s['level'], 'construction')}.tga"
                    plan.drawn.append((rel, draw_card(labels.get(s["level"], s["level"]), sizes["construction"])))
            s["drawn"] = True
    except ImportError:
        plan.warnings.append(_i18n.msg("eng.buildings.drawing_cards_needs_pillow", "drawing building cards needs Pillow, which this Python lacks"))
        return
    if plan.drawn:
        plan.changes.append(f"+ {len(plan.drawn)} plain building cards drawn, "
                            f"{sizes['small'][0]}x{sizes['small'][1]} and {sizes['large'][0]}x{sizes['large'][1]}")


def _plan_new_localisation(mod, spec: dict, plan: BuildingPlan) -> str:
    """The text keys a new tree needs in ``data/text/export_buildings.txt``.

    Three per level - ``{x}``, ``{x_desc}``, ``{x_desc_short}`` - because all
    1099 levels in the three installed mods have all three and a level short of
    one crashes the game at the construction panel. The tree's own
    ``{<line>_name}`` is written too when the form gave it a name: it is the
    heading the browser groups the levels under, and 227 of the 277 real lines
    have one.
    """
    # a released mod often has only the .strings.bin, or reads the base game's
    text, _ = localization.read_for_edit(mod.data / LOC_REL, mod)
    if not text.strip():
        plan.errors.append(
            _i18n.msg("eng.buildings.has_no_data_so_the_new", "{name} has no data/{LOC_REL}, so the new levels would have no names - and a level with no text key crashes the game. Nothing written.", name=mod.name, LOC_REL=LOC_REL))
        return ""
    for lv in (spec.get("levels") or []):
        key = lv["name"]
        text = localization.upsert_record(text, key, str(lv.get("label") or key),
                                          str(lv.get("descr") or ""),
                                          str(lv.get("descr_short") or ""),
                                          descr_suffix="_desc")
        plan.changes.append(f"{key}: text keys written ({{{key}}}, {{{key}_desc}}, "
                            f"{{{key}_desc_short}})")
    label = str(spec.get("label") or "").strip()
    if label:
        # ONE key, not a three-key record: no real line has a `<line>_name_desc`
        text = stringsbin.upsert_txt(text, {spec["name"] + "_name": label})
        plan.changes.append(f"{spec['name']}_name: tree shown as {label!r}")
    return text


# ---------------------------------------------------------------------------
# Code View: one building line as text, and which line each box came from


def block_text(edb: EdbFile, bl: BuildingLine) -> str:
    """The verbatim text of one ``building … { … }`` block."""
    return "".join(edb.lines[bl.start:bl.end])


def block_spans(edb: EdbFile, bl: BuildingLine) -> Dict[str, List[List[int]]]:
    """Map each editable thing in a building line to the lines it occupies.

    Lines are 1-based and inclusive, counted from the first line of the BLOCK
    (not of the file), because that is what the code view is showing. Labels are
    the ones :func:`unittransfer.codeview` hands the page, and they are
    hierarchical so a hover can be as coarse or as fine as the box that raised
    it: hovering a level's card lights the whole level, hovering its cost line
    lights one line.

        building                  the `building <name>` line
        convert_to / religion / classification / factions
        levels                    the `levels a, b, c` line
        level:<name>              the whole level block, brace to brace
        level:<name>:header       its `<name> city requires …` line
        level:<name>:<scalar>     cost, construction, material, …
        level:<name>:upgrades     the whole upgrades block
        level:<name>:cap#<i>      the i-th capability line (1-based)
        level:<name>:fcap#<i>     the i-th faction_capability line
    """
    spans: Dict[str, List[List[int]]] = {}
    base = bl.start

    def put(label: str, first: int, last: int = None) -> None:
        if first < base or first >= bl.end:
            return
        last = first if last is None else min(last, bl.end - 1)
        spans.setdefault(label, []).append([first - base + 1, last - base + 1])

    put("building", bl.start)
    # convert_to / religion / the extras are found the way _plan_line_fields
    # finds them to edit them - same scan, so the two can never disagree
    for j in range(bl.start + 1, bl.end):
        head = _code(edb.lines[j]).split(None, 1)[:1]
        if head and head[0] in ("convert_to", "religion", "classification", "factions"):
            put(head[0], j)
    if bl.levels_line:
        put("levels", bl.levels_line)
    for p in bl.plugins:
        put(f"plugin:{p.name}", p.start, p.end - 1)

    for blk in bl.blocks:
        key = f"level:{blk.name}"
        put(key, blk.header, blk.end - 1)
        put(key + ":header", blk.header)
        for name, idx in blk.scalar_lines.items():
            put(f"{key}:{name}", idx)
        if blk.upgrades_span != (0, 0):
            o, c = blk.upgrades_span
            # the brace usually sits on its own line under the keyword; the
            # highlight should cover the keyword the user is looking at, not
            # start one line below it
            head = o - 1 if (o - 1 > blk.header
                             and _code(edb.lines[o - 1]) == "upgrades") else o
            put(key + ":upgrades", head, c)
        for i, c in enumerate(blk.capabilities, 1):
            put(f"{key}:cap#{i}", c.line)
            # the editor's rows carry a capability's LINE, not its position, so
            # the same span is addressable that way too - that is what survives
            # rows being filtered, reordered or hidden in the list
            put(f"capline#{c.line}", c.line)
        for i, c in enumerate(blk.faction_capabilities, 1):
            put(f"{key}:fcap#{i}", c.line)
            put(f"capline#{c.line}", c.line)
    return spans


def block_fields(edb: EdbFile, bl: BuildingLine) -> List[Tuple[str, str]]:
    """``(label, value)`` for every span :func:`block_spans` reports.

    A flat list of what the block says, in the same vocabulary as the spans -
    enough for the page to show a value beside a highlight without walking the
    tree itself.
    """
    out: List[Tuple[str, str]] = [("building", bl.name)]
    for key, val in (("convert_to", bl.convert_to), ("religion", bl.religion)):
        if val:
            out.append((key, val))
    for key, val in bl.extras.items():
        out.append((key, val))
    if bl.levels:
        out.append(("levels", ", ".join(bl.levels)))
    for blk in bl.blocks:
        key = f"level:{blk.name}"
        out.append((key + ":header",
                    " ".join(x for x in (blk.settlement,
                                         ("requires " + blk.requires) if blk.requires else "")
                             if x)))
        for name in blk.scalar_lines:
            out.append((f"{key}:{name}", blk.scalars.get(name, "")))
        if blk.upgrades_span != (0, 0):
            out.append((key + ":upgrades", ", ".join(blk.upgrades)))
        for i, c in enumerate(blk.capabilities, 1):
            out.append((f"{key}:cap#{i}", _code(c.text())))
        for i, c in enumerate(blk.faction_capabilities, 1):
            out.append((f"{key}:fcap#{i}", _code(c.text())))
    return out


def render_block(base: str, body: dict) -> str:
    """Apply the editor's level-edit payload to ONE building line's text.

    The same :func:`plan_level_edit` and :func:`splice` the save runs, just
    pointed at the block on its own instead of at the whole 30 000-line EDB - so
    the code view shows exactly the bytes a save would put in the file, and
    there is no second serialiser to drift from the first.
    """
    sub = parse_text(base)
    if not sub.buildings:
        return base
    bl = sub.buildings[0]
    plan = BuildingPlan(mod=None, line=bl.name)
    edits: List[LineEdit] = []
    for lv in (body.get("levels") or []):
        blk = bl.level(str(lv.get("name") or ""))
        if blk is None:
            continue
        e, _notes, _warn = plan_level_edit(sub, bl, blk, lv)
        edits += e
    if "convert_to" in body or "religion" in body:
        edits += _plan_line_fields(sub, bl, body, plan)
    return splice(sub.lines, edits) if edits else base


def _plan_localisation(mod, body: dict, plan: BuildingPlan) -> str:
    """Rewrite ``text/export_buildings.txt`` for any renamed level.

    Every level needs three keys (``{x}``, ``{x_desc}``, ``{x_desc_short}``) or
    the game CTDs, so a name edit always writes all three.

    A level may be named once for everyone (the base key) and again for each
    culture (``{x_<culture>}``). ``loc`` on a level payload is the base record;
    ``loc_cultures`` maps culture -> record for the rest. Only the ones that
    actually differ from the file are written.
    """
    edits = [lv for lv in (body.get("levels") or [])
             if "loc" in lv or "loc_cultures" in lv]
    # the line's own title is ONE key, `{<line>_name}`, with no culture forms
    title = str(body.get("line_label") or "").strip()
    if title and title == line_title(mod, plan.line):
        title = ""
    if not edits and not title:
        return ""
    text, _ = localization.read_for_edit(mod.data / LOC_REL, mod)
    if not text.strip():
        plan.warnings.append(_i18n.msg("eng.buildings.has_no_data_names_not_written", "{name} has no data/{LOC_REL} - names not written", name=mod.name, LOC_REL=LOC_REL))
        return ""
    changed = False
    for lv in edits:
        name = str(lv.get("name") or "")
        targets = []
        if "loc" in lv:
            targets.append(("", lv.get("loc") or {}))
        for culture, rec in (lv.get("loc_cultures") or {}).items():
            targets.append((str(culture), rec or {}))
        for culture, loc in targets:
            key = loc_key(name, culture)
            cur = mod.building_loc.get(key)
            new_name = str(loc.get("name", cur.name if cur else "") or "")
            new_desc = str(loc.get("descr", cur.descr if cur else "") or "")
            new_short = str(loc.get("descr_short", cur.descr_short if cur else "") or "")
            if cur and (new_name, new_desc, new_short) == (cur.name or "", cur.descr or "",
                                                           cur.descr_short or ""):
                continue
            if not cur and not (new_name or new_desc or new_short):
                continue          # an untouched culture the file never had
            text = localization.upsert_record(text, key, new_name, new_desc, new_short,
                                              descr_suffix="_desc")
            plan.changes.append(f"{key}: name -> {new_name!r}")
            changed = True
    if title:
        text = stringsbin.upsert_txt(text, {plan.line + "_name": title})
        plan.changes.append(f"{plan.line}_name: name -> {title!r}")
        changed = True
    return text if changed else ""


# ---------------------------------------------------------------------------
# the hidden_resources line (Phase 45)

#: The name shape the line holds: one whitespace-free word. Every name on the
#: two installed mods' lines (149 of them) is letters, digits and underscores.
HIDDEN_NAME = re.compile(r"^[A-Za-z0-9_]+$")
#: What TWCenter's *List of Hardcoded Limits* says, and what the mods here say
#: back. Stated beside the count, never enforced: a ceiling two shipping mods
#: are over is not a ceiling (Phase 12's ruling).
HIDDEN_CEILING_NOTE = _i18n.msg("eng.buildings.hidden_ceiling_note", "TWCenter's List of Hardcoded Limits puts the ceiling at 63 or 64 and says more crash the game. Divide and Conquer ships 75 and ROCSS 74, and both play, so it is not enforced here.")


def hidden_impact(mod, name: str) -> dict:
    """Everything a hidden resource gates, found before it is removed.

    A hidden resource is named in three places: the EDB's ``hidden_resources``
    line declares it, ``descr_regions.txt`` says which provinces carry it, and
    ``requires hidden_resource X`` clauses say what it unlocks. Take it off the
    line and both of the others go dark in silence - the building or the pool
    simply never becomes available - so this is the list a removal shows.

    The clauses come from the parse (a level's own requires, every capability
    and faction_capability), and then from a scan of every other line, so a
    clause somewhere the parser does not model - an ``upgrades`` entry, a
    plugin - is still named.
    """
    edb = mod.edb
    rx = re.compile(r"\bhidden_resource\s+" + re.escape(name) + r"\b", re.I)
    clauses: List[dict] = []
    seen = set()
    for bl in edb.buildings:
        for blk in bl.blocks:
            if blk.requires and rx.search(blk.requires):
                clauses.append({"line": blk.header + 1, "building": bl.name,
                                "level": blk.name, "what": "level",
                                "text": blk.requires})
                seen.add(blk.header)
            for c in blk.capabilities + blk.faction_capabilities:
                if c.requires and rx.search(c.requires):
                    clauses.append({"line": c.line + 1, "building": bl.name,
                                    "level": blk.name, "what": c.keyword,
                                    "text": f"{c.keyword} {c.args}".strip()})
                    seen.add(c.line)
    for i, line in enumerate(edb.lines):
        if i in seen or i == edb.hidden_resources_line:
            continue
        code = _code(line)
        if code and rx.search(code):
            clauses.append({"line": i + 1, "building": "", "level": "",
                            "what": "other", "text": code})
    provinces = [{"region": r["name"], "settlement": r["settlement_name"],
                  "faction": r["faction"]}
                 for r in edbvocab.regions(mod, edb.hidden_resources)
                 if name.lower() in (h.lower() for h in r["hidden_resources"])]
    return {"name": name, "clauses": clauses, "provinces": provinces}


def hidden_usage(mod) -> List[dict]:
    """Every declared name with how many provinces carry it and how many clauses
    gate on it - one pass over each file, for the list the panel opens on."""
    edb = mod.edb
    clauses: Dict[str, int] = {}
    rx = re.compile(r"\bhidden_resource\s+([A-Za-z0-9_]+)", re.I)
    for i, line in enumerate(edb.lines):
        if i == edb.hidden_resources_line:
            continue
        # a clause is a LINE: one naming the resource twice is still one gate
        for k in {m.group(1).lower() for m in rx.finditer(_code(line))}:
            clauses[k] = clauses.get(k, 0) + 1
    provinces: Dict[str, int] = {}
    for r in edbvocab.regions(mod, edb.hidden_resources):
        for h in r["hidden_resources"]:
            provinces[h.lower()] = provinces.get(h.lower(), 0) + 1
    return [{"name": h, "provinces": provinces.get(h.lower(), 0),
             "clauses": clauses.get(h.lower(), 0)} for h in edb.hidden_resources]


def _hidden_line(old: str, names: List[str]) -> str:
    """The line rewritten with ``names``, keeping how it was written.

    The keyword's own indent and the gap after it (DaC writes two spaces),
    the gap between names, and a trailing comment all survive: only the list
    changes.
    """
    body_ = old.rstrip("\r\n")
    eol = old[len(body_):]
    code, comment = _strip_comment(body_)
    m = re.match(r"^(\s*hidden_resources)(\s*)(.*?)(\s*)$", code)
    head, gap, body, tail = (m.groups() if m else ("hidden_resources", " ", "", ""))
    seps = re.findall(r"\s+", body.strip())
    sep = max(set(seps), key=seps.count) if seps else " "
    return head + (gap or " ") + sep.join(names) + tail + comment + (eol or "\n")


def plan_hidden(mod, body: dict) -> BuildingPlan:
    """Add names to, and take names off, the EDB's ``hidden_resources`` line.

    ``body``: ``{"add": [...], "remove": [...], "acknowledged": [...]}``. A
    removal of a name that anything still uses is refused until that name is in
    ``acknowledged`` - the page shows :func:`hidden_impact` first and the person
    says they have read it. The write is one splice of the one line, so every
    other line of the file, comments included, is untouched.
    """
    edb = mod.edb
    plan = BuildingPlan(mod=mod, line="(hidden_resources)")
    have = list(edb.hidden_resources)
    lower = {h.lower(): h for h in have}
    add = [str(x).strip() for x in body.get("add") or [] if str(x).strip()]
    remove = [str(x).strip() for x in body.get("remove") or [] if str(x).strip()]
    acked = {str(x).strip().lower() for x in body.get("acknowledged") or []}

    want = list(have)
    impact = []
    for name in remove:
        real = lower.get(name.lower())
        if real is None:
            plan.errors.append(_i18n.msg("eng.buildings.is_not_on_the_hidden_resources", "{name} is not on the hidden_resources line", name=name))
            continue
        hit = hidden_impact(mod, real)
        used = bool(hit["clauses"] or hit["provinces"])
        hit["acknowledged"] = real.lower() in acked
        impact.append(hit)
        if used and not hit["acknowledged"]:
            plan.errors.append(
                _i18n.msg("eng.buildings.is_still_used_province_s_carry", "{real} is still used: {provinces_n} province(s) carry it and {clauses_n} requires clause(s) gate on it. Removing it makes every one of them silently unbuildable - acknowledge that first", real=real, provinces_n=len(hit['provinces']), clauses_n=len(hit['clauses'])))
        want = [w for w in want if w.lower() != real.lower()]
        plan.changes.append(f"- {real}" + (f" ({len(hit['provinces'])} province(s), "
                                          f"{len(hit['clauses'])} clause(s) go dark)"
                                          if used else " (nothing uses it)"))
    for name in add:
        if not HIDDEN_NAME.match(name):
            plan.errors.append(_i18n.msg("eng.buildings.is_not_a_name_the_line", "{name} is not a name the line can hold: one word of letters, digits and underscores", name=repr(name)))
            continue
        if name.lower() in {w.lower() for w in want}:
            plan.errors.append(_i18n.msg("eng.buildings.is_already_on_the_hidden_resources", "{name} is already on the hidden_resources line", name=name))
            continue
        want.append(name)
        plan.changes.append(f"+ {name}")

    plan.impact = {"removals": impact, "count_before": len(have),
                   "count_after": len(want), "ceiling_note": HIDDEN_CEILING_NOTE,
                   "names": hidden_usage(mod)}
    if len(want) > 64:
        plan.warnings.append(_i18n.msgN("eng.buildings.hidden_resources_count", len(want), "{count} hidden resource. {note}", "{count} hidden resources. {note}", note=HIDDEN_CEILING_NOTE))
    if plan.errors or want == have:
        return plan
    lines = list(edb.lines)
    if edb.hidden_resources_line >= 0:
        i = edb.hidden_resources_line
        lines[i] = _hidden_line(lines[i], want)
    else:
        # no line yet: it goes above the first building, where every mod puts it
        at = next((i for i, l in enumerate(lines) if _code(l).startswith("building ")),
                  len(lines))
        nl = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
        lines.insert(at, "hidden_resources " + " ".join(want) + nl + nl)
    plan.edb_text = "".join(lines)
    return plan


def _atomic_edb_write(target: Path, blob: bytes) -> None:
    fd,name=tempfile.mkstemp(prefix=target.name+'.',suffix='.tmp',dir=target.parent)
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(blob);out.flush();os.fsync(out.fileno())
        config.replace(name,target)
    finally:
        if os.path.exists(name):os.unlink(name)


def apply_edit(plan: BuildingPlan) -> Dict:
    """Write the plan into the mod, with per-file backups and a log record.

    Same machinery as a transfer, a unit edit or a voice edit: every touched file
    is copied into ``config/backups/<id>/`` first and the manifest goes in the
    transfer log, so 🕑 Log -> Undo restores the EDB byte-exact.
    """
    if plan.errors:
        raise ValueError(_i18n.msg("eng.buildings.cannot_apply", "cannot apply: {why}", why="; ".join(plan.errors)))
    mod = plan.mod
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}

    fingerprint(mod)
    log.info("BUILD  id=%s in %s - %r (%d change(s))", tid, mod.name, plan.line,
             len(plan.changes))
    log.info("  backups -> %s", backup_root)

    def write_text(rel: str, text: str, encoding: str) -> None:
        # 92a: a mod on M2EX's text models gets descr_model_battle.txt instead
        rel, text, encoding = modeltext.redirect(mod, rel, text, encoding)
        target = mod.data / rel
        if target.exists():
            bpath = backup_root / "data" / rel
            bpath.parent.mkdir(parents=True, exist_ok=True)
            if not bpath.exists():
                shutil.copy2(target, bpath)
            manifest["backed_up"].append(rel)
            file_op("BACKUP", target, f"-> {bpath}")
        else:
            manifest["created"].append(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        if plan.atomic_text or rel == EDB_REL and plan.atomic_edb:
            _atomic_edb_write(target,text.encode(encoding))
        else:
            target.write_text(text, encoding=encoding)
        file_op("WRITE", target, f"{encoding}, {len(text)} chars")

    if plan.edb_text:
        write_text(EDB_REL, plan.edb_text, ENCODING)
    if plan.loc_text:
        write_text(LOC_REL, plan.loc_text, localization.ENCODING)
    if plan.edu_text:
        write_text("export_descr_unit.txt", plan.edu_text, edu_mod.ENCODING)
    if plan.eop_texts:
        eop.write_split(mod, plan.eop_texts, (), backup_root, manifest,
                        atomic_writer=_atomic_edb_write if plan.atomic_text else None)
    if plan.modeldb_text:
        write_text("unit_models/battle_models.modeldb", plan.modeldb_text,
                   modeldb_mod.ENCODING)
    for rel, blob in plan.drawn:
        target = mod.data / rel
        if target.exists():                 # never: only missing cards are drawn
            continue
        manifest["created"].append(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
        file_op("WRITE", target, f"{len(blob)} bytes, drawn")
    if plan.copied:
        from . import images
    for rel, src in plan.copied:
        target = mod.data / rel
        if target.exists():
            continue
        manifest["created"].append(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() == target.suffix.lower():
            shutil.copyfile(src, target)
        else:
            target.write_bytes(images.render(src))
        file_op("WRITE", target, f"copied from {src}")

    rec = {
        "id": tid,
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": plan.log_mode,
        "action": plan.log_action or ("building-new" if plan.created else "building"),
        "source": mod.name,
        "source_root": str(mod.root),
        "dest": mod.name,
        "dest_root": str(mod.root),
        "unit_type": plan.line,
        "resolved_type": plan.line,
        "options": {},
        "applied": True,
        "undone": False,
        "note": "",
        "summary": plan.summary(),
        "warnings": list(plan.warnings),
        "manifest": manifest,
        "backup_root": str(backup_root),
    }
    config.append_log(rec)
    counted(manifest)
    log.info("BUILD  done id=%s", tid)
    for cached in ("edb", "building_loc", "edb_vocab", "edu", "edu_vocab", "modeldb"):
        mod.__dict__.pop(cached, None)
    return rec


# ---------------------------------------------------------------------------
# payloads for the Buildings-mode UI


def loc_key(level: str, culture: str = "") -> str:
    """The export_buildings.txt key holding one level's text for one culture.

    A level has a base key (``{stables}``) and one key per culture
    (``{stables_northern_european}``). The game shows the culture's key to a
    faction of that culture and the base key to everyone else.
    """
    return f"{level}_{culture}" if culture else level


def _placeholder(key: str, name: str) -> bool:
    """True when a key's value is not a real name.

    Divide and Conquer writes the key's own text back as its value for ~3000
    base keys - ``{stables}stables``, described as "DO NOT TRANSLATE" - because
    every one of its buildings is named per culture instead. Treating that as a
    name is what made the browser show code names for the whole mod.
    """
    n = (name or "").strip()
    return not n or n == key


def _loc_of(mod, key: str) -> dict:
    e = mod.building_loc.get(key)
    return {"name": (e.name or "") if e else "",
            "descr": (e.descr or "") if e else "",
            "descr_short": (e.descr_short or "") if e else ""}


def line_title(mod, line: str) -> str:
    """What the game calls a whole building line, '' when no text names it."""
    return _loc_of(mod, line + "_name")["name"].strip()


def shown_caps(mod) -> List[dict]:
    """:data:`SHOWN_CAPS` as this mod has them, for the editor.

    ``label`` is the text the game prints before the number. ``used`` says the
    mod already pairs the two: some level carries a construction bonus and the
    printed capability under the same condition, at the same figure. Empty for
    Rome; ``own`` is a mod marked for M2EX, where the construction bonuses print
    lines of their own.
    """
    if rome.is_rome(mod):
        return []
    try:
        text, _ = localization.read_for_edit(mod.data / "text/strat.txt", mod)
    except (OSError, UnicodeError, stringsbin.StringsBinError):
        text = ""                       # the game's compiled one has no key names
    out = []
    for p in SHOWN_CAPS:
        m = re.search(r"^\W*\{" + p["tag"] + r"\}(.*)$", text, re.M)
        out.append({"keyword": p["keyword"], "prefix": p["prefix"], "per": p["per"],
                    "label": m.group(1).strip() if m else "", "tag": p["tag"],
                    "own": bool(getattr(mod, "m2ex", False)),
                    "used": any(_pairs_shown(b, p) for bl in mod.edb.buildings for b in bl.blocks)})
    return out


def _pairs_shown(blk: LevelBlock, pair: dict) -> bool:
    def rows(want):
        return {(_norm(c.requires), c.args.split()[-1]) for c in blk.capabilities
                if want(c.keyword) and c.args.split() and c.args.split()[-1].isdigit()}
    shown = rows(lambda k: k == pair["keyword"])
    return bool(shown) and any(
        (req, str(int(val) // pair["per"])) in shown and int(val) % pair["per"] == 0
        for req, val in rows(lambda k: k.startswith(pair["prefix"])))


def _loc_all(mod, level: str) -> Dict[str, dict]:
    """Every record export_buildings.txt holds for one level.

    Keyed by culture, with ``''`` for the base key. Cultures the file says
    nothing about are still listed (``present: False``) so the editor can offer
    to write them.
    """
    out: Dict[str, dict] = {}
    for culture in [""] + list(mod.cultures):
        key = loc_key(level, culture)
        e = mod.building_loc.get(key)
        out[culture] = {"key": key, "present": e is not None,
                        "name": (e.name or "") if e else "",
                        "descr": (e.descr or "") if e else "",
                        "descr_short": (e.descr_short or "") if e else ""}
    return out


def _best_loc(mod, level: str, culture: str = "") -> dict:
    """The record a level actually shows, for the culture being looked at.

    Same order the game reads them in - the culture's own key first, then the
    base key - with one addition: a base key that is only a placeholder falls
    through to whichever culture DOES have text, so a mod that names everything
    per culture still reads as names rather than as code.
    """
    recs = _loc_all(mod, level)
    order = ([culture] if culture in recs and culture else []) + [""]
    order += [c for c in recs if c and c != culture]
    for c in order:
        r = recs[c]
        if not _placeholder(r["key"], r["name"]):
            return dict(r, culture=c)
    return dict(recs.get(culture) or recs[""], culture=culture if culture in recs else "")


def _label(mod, key: str, fallback: str = "", culture: str = "") -> str:
    """A level's or line's display name, falling back to its code name."""
    name = (_best_loc(mod, key, culture)["name"] or "").strip()
    return name if name else (fallback or key)


def _cap_payload(cap: Capability) -> dict:
    """One capability line, split into the pieces the editor's widgets need."""
    args = cap.args
    bonus = args.split(None, 1)[0] == "bonus" if args else False
    out = {
        "line": cap.line,
        "keyword": cap.keyword,
        "args": args,
        "requires": cap.requires,
        "conditions": clause_payload(cap.requires),
        "comment": cap.comment,
        "bonus": bonus,
        "value": (args.split(None, 1)[1].strip() if bonus and " " in args else
                  ("" if bonus else args)),
        "help": CAP_HELP.get(cap.keyword, ""),
    }
    pool = cap.pool()
    if pool is not None:
        out["pool"] = {"unit": pool.unit, "initial": pool.initial,
                       "per_turn": pool.per_turn, "maximum": pool.maximum,
                       "experience": pool.experience}
        if pool.once:
            out["pool"]["once"] = True
    return out


def _units_index(mod) -> Dict[str, dict]:
    """Lower-cased EDU type -> the bits the recruitment list shows for a unit."""
    out: Dict[str, dict] = {}
    for u in mod.edu.units:
        loc = mod.loc.get(u.dictionary)
        out[u.type.lower()] = {
            "type": u.type,
            "name": (loc.name.strip() if loc and loc.name else "") or u.type,
            "kind": u.kind(),
            "class": u.class_type,
            "category": u.category,
            "cost": bldreach.cost_of(u),
            "ownership": list(u.ownership),
            "mercenary": u.mercenary_unit,
            "eop": u.is_eop,
        }
    return out


# ---------------------------------------------------------------------------
# city / castle variants
#
# Nearly every recruitment building in a real mod exists twice - once for cities
# and once for castles - and the two are expected to stay in step. Nothing in the
# EDB says which two lines are a pair, though: the file just has two independent
# `building` blocks whose names differ by a marker the mod picked. Divide and
# Conquer alone ships all four spellings below, sometimes in the same file.

#: Name fragments that mean "this is the castle (or city) half", not part of the
#: building's identity. `c` is the short form both DaC and vanilla use.
_VARIANT_BITS = frozenset(("castle", "city", "c"))


def variant_key(name: str) -> str:
    """A building or level name with its city/castle marker taken out.

    ``castle_barracks``, ``c_barracks``, ``barracks_castle`` and
    ``temple_c_academic`` all key as their marker-free form, so the two halves of
    a pair meet in the middle. Nothing else is normalised - two names that differ
    by anything but a marker are different buildings.

    A name that is *only* a marker (the ``castle`` level of a core castle line)
    keeps itself rather than collapsing to nothing.
    """
    parts = [p for p in name.strip().lower().split("_") if p]
    kept = [p for p in parts if p not in _VARIANT_BITS]
    return "_".join(kept or parts)


def variant_pairs(edb: EdbFile) -> Dict[str, str]:
    """``line name -> the opposite settlement's line``, both ways round.

    Only unambiguous pairs are reported: exactly one city line and exactly one
    castle line sharing a key. Two candidates on a side means the mod is using
    the marker for something else, and guessing there would mirror an edit into
    the wrong building.
    """
    sides: Dict[str, Dict[str, List[str]]] = {}
    for bl in edb.buildings:
        kind = bl.settlement
        if kind not in ("city", "castle"):
            continue
        sides.setdefault(variant_key(bl.name), {}).setdefault(kind, []).append(bl.name)
    out: Dict[str, str] = {}
    for by_kind in sides.values():
        city, castle = by_kind.get("city") or [], by_kind.get("castle") or []
        if len(city) == 1 and len(castle) == 1:
            out[city[0]] = castle[0]
            out[castle[0]] = city[0]
    return out


def pair_levels(a: BuildingLine, b: BuildingLine) -> Dict[str, str]:
    """``level of a -> the level of b that mirrors it``.

    Marker-free names first (``stables`` -> ``c_stables``), then position in the
    chain for whatever is left: a mod that renamed its castle tiers outright
    still has tier 1 facing tier 1, and that is the pairing a human would make.
    """
    by_key: Dict[str, List[str]] = {}
    for blk in b.blocks:
        by_key.setdefault(variant_key(blk.name), []).append(blk.name)
    out: Dict[str, str] = {}
    used: set = set()
    for blk in a.blocks:
        for cand in by_key.get(variant_key(blk.name), []):
            if cand not in used:
                out[blk.name] = cand
                used.add(cand)
                break
    for i, blk in enumerate(a.blocks):
        if blk.name in out:
            continue
        if i < len(b.blocks) and b.blocks[i].name not in used:
            out[blk.name] = b.blocks[i].name
            used.add(b.blocks[i].name)
    return out


# ---------------------------------------------------------------------------
# recruitment checks
#
# Three mistakes that are invisible one level at a time and obvious across a
# whole line: a unit that stops being recruitable when the building is upgraded,
# a unit one settlement type has and the other does not, and the same unit listed
# twice in one level.


def _pool_rows(bl: BuildingLine) -> List[dict]:
    """Every recruit pool in a line, tagged with where it lives."""
    rows: List[dict] = []
    for i, blk in enumerate(bl.blocks):
        for faction, caps in ((False, blk.capabilities), (True, blk.faction_capabilities)):
            for cap in caps:
                pool = cap.pool()
                if pool is None:
                    continue
                rows.append({"line": bl.name, "level": blk.name, "level_index": i,
                             "faction": faction, "cap_line": cap.line,
                             "unit": pool.unit, "unit_key": pool.unit.lower(),
                             "initial": pool.initial, "per_turn": pool.per_turn,
                             "maximum": pool.maximum, "experience": pool.experience,
                             "requires": cap.requires})
    return rows


def _pool_brief(r: dict) -> dict:
    """Just enough of a pool row to recreate it somewhere else."""
    return {k: r[k] for k in
            ("unit", "initial", "per_turn", "maximum", "experience", "requires")}


def _pool_side(r: Optional[dict]) -> Optional[dict]:
    """One half of a city/castle pair's pool, as that panel needs it.

    :func:`_pool_brief` plus the EDB line the row occupies and whether it sits in
    a ``faction_capability`` block. Those two are what let a number typed on
    either side of the panel be staged as a rewrite of *that* row rather than as
    a second copy of the unit - the same key the unit view stages an edit to
    another building line by.
    """
    if r is None:
        return None
    return dict(_pool_brief(r), cap_line=r["cap_line"], faction=r["faction"])


# ---------------------------------------------------------------------------
# Phase 44 - the TREE, checked
#
# Everything above this line is about recruitment: `line_checks` finds a unit
# that stops being recruitable up the chain, the same unit twice in one level,
# and a divergence between a line and its city/castle twin. That is the half of
# the EDB the unit editor cares about, and until now it was the only half
# anything here looked at.
#
# This is the other half: the SHAPE of the file. A building name that is used
# twice, a line with no levels in it, an `upgrades` entry naming a level that is
# not there, a `convert_to` naming a building that does not exist, a
# `building_present_min_level` naming a line or a level that does not exist.
# Every one of those is a reference that either resolves or does not, which is
# why they can be rules at all.
#
# THE SHAPE IS `mapcheck.py`'s, DELIBERATELY, down to the decorator: a code, a
# label, a severity, a SOURCE saying who says it is a rule, and a function that
# yields findings. Copying that shape rather than inventing a second one is what
# lets M17 - the five-star dashboard that is the complaint that we have more
# validators than any reference tool and no single door to them - put the EDB
# behind the same door as the map without a translation layer in between.
#
# WHAT IS NOT HERE, AND WHY, is as much of this phase as what is. See
# `RULES_REFUSED` at the bottom.
# ---------------------------------------------------------------------------


@dataclass
class EdbFinding:
    """One thing wrong with the tree, and enough to go and look at it.

    ``what`` is the identity, and like :class:`mapcheck.Finding` it never
    carries a line number: adding a building at the top of the file must not
    make every finding below it a different finding.
    """

    code: str
    severity: str
    message: str
    #: 1-based index into the EDB, or 0 when the finding is about the file
    line: int = 0
    #: the building line this is about, for the panel's jump
    building: str = ""
    what: str = ""
    count: int = 1


@dataclass
class EdbRule:
    """One rule, and who says it is one.

    ``source`` is not decoration - it is `mapcheck.Rule`'s reason, kept: every
    rule here came from his validator, from the file's own grammar or from a
    measurement, and a validator whose rules have no provenance is a list of
    somebody's opinions that nobody can argue with later.
    """

    code: str
    label: str
    severity: str
    source: str
    fn: object = None


EDB_RULES: List[EdbRule] = []


def edb_rule(code: str, label: str, severity: str, source: str):
    def wrap(fn):
        EDB_RULES.append(EdbRule(code, label, severity, source, fn))
        return fn
    return wrap


class TreeCheck:
    """What every rule below reads: the parsed file and three indexes over it.

    Built once and handed to each rule, so a nine-rule run walks the buildings
    once for the indexes and then works out of dictionaries. The whole run is
    well under a tenth of a second on the largest installed EDB.
    """

    def __init__(self, edb: EdbFile, refs: Optional[Dict[str, Optional[set]]] = None):
        self.edb = edb
        self.lines = edb.buildings
        #: what the mod declares, from :func:`requires_refs`: kind -> lowercased
        #: names, or None for a list the mod does not have. No refs at all (the
        #: EDB import's call) and the ``ref.*`` rules say nothing.
        self.refs = refs
        #: name -> the FIRST line with that name. A duplicate is a rule of its
        #: own; everything else resolves against the first, which is what the
        #: engine does with the file as written.
        self.by_name: Dict[str, BuildingLine] = {}
        for bl in self.lines:
            self.by_name.setdefault(bl.name, bl)
        #: line name -> the level names on it
        self.levels_of: Dict[str, set] = {
            bl.name: {b.name for b in bl.blocks} for bl in self.by_name.values()}
        #: clause -> its terms: a file writes the same few hundred thousands of times
        self._terms: Dict[str, List[Condition]] = {}

    def terms(self, clause: str) -> List[Condition]:
        """:func:`parse_clause`, each clause once a run. To read, not to change."""
        if clause not in self._terms:
            self._terms[clause] = parse_clause(clause)
        return self._terms[clause]

    def upgrades_of(self, b: LevelBlock) -> List[str]:
        """The level names a block upgrades into, clauses stripped.

        Through :func:`upgrade_name` and never off the raw entry: an
        ``upgrades`` entry may carry a clause (``ce_wooden_wall requires
        event_counter cex_avail 1``), and a rule that compared the raw string
        against the level names would report every one of those as a level that
        does not exist. `tests/test_edb_tree.py` has asserted `upgrade_name`
        against every real entry since Phase 12; this is the caller that would
        have needed it most.
        """
        out = []
        for entry in b.upgrades:
            nm = upgrade_name(entry)
            if nm:
                out.append(nm)
        return out


@edb_rule("tree.name_twice", "A building name used twice", "fatal",
          "His EDBValidator: a duplicate name, and the engine reads the first")
def _t_name_twice(tc: TreeCheck):
    seen: Dict[str, BuildingLine] = {}
    for bl in tc.lines:
        first = seen.get(bl.name)
        if first is None:
            seen[bl.name] = bl
            continue
        yield EdbFinding(
            "tree.name_twice", "fatal",
            _i18n.msg("eng.buildings.is_declared_twice_at_line_and", "{name} is declared twice - at line {x} and again here. Everything that names it reaches the first one, so this block's levels, costs and recruitment are unreachable.", name=bl.name, x=first.start + 1),
            line=bl.start + 1, building=bl.name, what=bl.name)


@edb_rule("tree.no_levels", "A building line with no levels", "fatal",
          "His EDBValidator: a line is its levels; an empty one builds nothing")
def _t_no_levels(tc: TreeCheck):
    for bl in tc.lines:
        if bl.blocks:
            continue
        yield EdbFinding(
            "tree.no_levels", "fatal",
            _i18n.msg("eng.buildings.has_no_levels_in_it_so", "{name} has no levels in it, so there is nothing for a settlement to build and nothing for anything else to upgrade into.", name=bl.name),
            line=bl.start + 1, building=bl.name, what=bl.name)


@edb_rule("tree.upgrade_unknown", "An upgrades entry naming nothing", "fatal",
          "His EDBValidator: the reference either resolves on its own line or not")
def _t_upgrade_unknown(tc: TreeCheck):
    for bl in tc.lines:
        have = {b.name for b in bl.blocks}
        for b in bl.blocks:
            for nm in tc.upgrades_of(b):
                if nm in have:
                    continue
                yield EdbFinding(
                    "tree.upgrade_unknown", "fatal",
                    _i18n.msg("eng.buildings.upgrades_into_and_there_is_no", "{name}/{name2} upgrades into {nm}, and there is no level called that on this line.", name=bl.name, name2=b.name, nm=nm),
                    line=(b.upgrades_span[0] or b.header) + 1,
                    building=bl.name, what=f"{bl.name}|{b.name}|{nm}")


@edb_rule("tree.convert_unknown", "A convert_to naming nothing", "fatal",
          "His EDBValidator: convert_to names another building line by name")
def _t_convert_unknown(tc: TreeCheck):
    for bl in tc.lines:
        target = (bl.convert_to or "").strip()
        if not target or target in tc.by_name:
            continue
        yield EdbFinding(
            "tree.convert_unknown", "fatal",
            _i18n.msg("eng.buildings.converts_to_and_no_building_line", "{name} converts to {target}, and no building line is called that.", name=bl.name, target=target),
            line=bl.start + 1, building=bl.name, what=f"{bl.name}|{target}")


#: ``building_present_min_level <line> <level>`` - the one condition in the EDB
#: that names a level of another line, so it is the one that can dangle twice.
_MIN_LEVEL = re.compile(r"building_present_min_level\s+(\S+)\s+(\S+)")


@edb_rule("tree.min_level_unknown", "A building_present_min_level naming nothing",
          "fatal",
          "The file's own grammar: the condition names a line and a level on it")
def _t_min_level_unknown(tc: TreeCheck):
    for bl in tc.lines:
        for b in bl.blocks:
            blob = (b.requires or "") + " " + " ".join(
                c.text() for c in b.capabilities + b.faction_capabilities)
            for m in _MIN_LEVEL.finditer(blob):
                chain, lvl = m.group(1), m.group(2)
                if chain not in tc.by_name:
                    yield EdbFinding(
                        "tree.min_level_unknown", "fatal",
                        _i18n.msg("eng.buildings.requires_at_and_no_building_line", "{name}/{name2} requires {chain} at {lvl}, and no building line is called {chain2}.", name=bl.name, name2=b.name, chain=chain, lvl=lvl, chain2=chain),
                        line=b.header + 1, building=bl.name,
                        what=f"{bl.name}|{b.name}|{chain}")
                elif lvl not in tc.levels_of.get(chain, set()):
                    yield EdbFinding(
                        "tree.min_level_unknown", "fatal",
                        _i18n.msg("eng.buildings.requires_at_and_has_no_level", "{name}/{name2} requires {chain} at {lvl}, and {chain2} has no level called {lvl2}.", name=bl.name, name2=b.name, chain=chain, lvl=lvl, chain2=chain, lvl2=lvl),
                        line=b.header + 1, building=bl.name,
                        what=f"{bl.name}|{b.name}|{chain}|{lvl}")


@edb_rule("tree.second_entry", "A chain with more than one way in", "note",
          "Reshaped from his 'unreachable level' - see RULES_REFUSED")
def _t_second_entry(tc: TreeCheck):
    """A level on a CHAIN that nothing upgrades into.

    **A note, and only on a line that is a chain**, and both halves of that were
    forced by measuring his rule as written. See `RULES_REFUSED` below: stated as
    "a level no upgrades entry reaches", it fires 42 times across the two
    installed mods on lines that are working exactly as their author meant.

    What is left after the alternatives are excluded is a line that upgrades
    somewhere and still has a second level nothing points at - three of them on
    Divide and Conquer, which ships and plays. So it is worth SAYING, because a
    second entry point is usually not what somebody drawing a chain meant, and
    it is not worth calling wrong.
    """
    for bl in tc.lines:
        if not any(b.upgrades for b in bl.blocks):
            continue                      # alternatives, not a chain
        reached = {nm for b in bl.blocks for nm in tc.upgrades_of(b)}
        heads = [b for b in bl.blocks if b.name not in reached]
        if len(heads) < 2:
            continue
        for b in heads[1:]:
            yield EdbFinding(
                "tree.second_entry", "note",
                _i18n.msg("eng.buildings.is_an_upgrade_chain_starting_at", "{name} is an upgrade chain starting at {name2}, and nothing upgrades into {name3} - it is a second way into the same line. Deliberate on some lines; worth a look if it was not.", name=bl.name, name2=heads[0].name, name3=b.name),
                line=b.header + 1, building=bl.name,
                what=f"{bl.name}|{b.name}")


@edb_rule("tree.free_level", "A level that costs nothing", "warn",
          "His EDBValidator, and measured: 4 of 789 real levels")
def _t_free_level(tc: TreeCheck):
    for bl in tc.lines:
        for b in bl.blocks:
            if b.scalars.get("cost", "").strip() != "0":
                continue
            yield EdbFinding(
                "tree.free_level", "warn",
                _i18n.msg("eng.buildings.costs_0_so_any_settlement_that", "{name}/{name2} costs 0, so any settlement that can build it can have it for nothing.", name=bl.name, name2=b.name),
                line=b.scalar_lines.get("cost", b.header) + 1,
                building=bl.name, what=f"{bl.name}|{b.name}")


@edb_rule("tree.instant_level", "A level that takes no turns", "warn",
          "His EDBValidator, and measured: 1 of 789 real levels")
def _t_instant_level(tc: TreeCheck):
    for bl in tc.lines:
        for b in bl.blocks:
            if b.scalars.get("construction", "").strip() != "0":
                continue
            yield EdbFinding(
                "tree.instant_level", "warn",
                _i18n.msg("eng.buildings.has_construction_0_so_it_finishes", "{name}/{name2} has construction 0, so it finishes the turn it is started.", name=bl.name, name2=b.name),
                line=b.scalar_lines.get("construction", b.header) + 1,
                building=bl.name, what=f"{bl.name}|{b.name}")


@edb_rule("tree.no_factions", "A level no faction can build", "warn",
          "His EDBValidator, and measured: 0 of 789 real levels lack the clause")
def _t_no_factions(tc: TreeCheck):
    for bl in tc.lines:
        for b in bl.blocks:
            if "factions" in (b.requires or ""):
                continue
            yield EdbFinding(
                "tree.no_factions", "warn",
                _i18n.msg("eng.buildings.has_no_factions_clause_on_its", "{name}/{name2} has no factions clause on its requires, so no faction is named as able to build it.", name=bl.name, name2=b.name),
                line=b.header + 1, building=bl.name, what=f"{bl.name}|{b.name}")


@edb_rule("tree.no_title", "A building line with no name", "warn",
          "Asked for on Discord; the game reads {<line>_name} for the line's "
          "title and has nothing to show without it")
def _t_no_title(tc: TreeCheck):
    titles = (tc.refs or {}).get("titles")
    if titles is None:
        return
    for bl in tc.by_name.values():
        if bl.name.lower() in titles:
            continue
        yield EdbFinding(
            "tree.no_title", "warn",
            _i18n.msg("eng.buildings.has_no_title", "{name} has no name of its own: {key} is missing or empty in text/export_buildings.txt. Open the building and type one at the top.", name=bl.name, key="{" + bl.name + "_name}"),
            line=bl.start + 1, building=bl.name, what=bl.name)


# ---------------------------------------------------------------------------
# what a requires clause names, against what the mod declares

def requires_refs(mod) -> Dict[str, Optional[set]]:
    """The names a ``requires`` clause may use, lowercased, one set per kind.

    The same lists :mod:`edbvocab` offers in the clause editor, so the editor
    and this check can never disagree. A kind whose file the mod does not have
    is ``None`` and is not checked: calling every religion unknown because
    ``descr_religions.txt`` is missing would bury the one finding that matters.
    """
    def low(names) -> Optional[set]:
        out = {str(n).lower() for n in names if n}
        return out or None
    factions = low(mod.faction_cultures)
    return {"factions": factions,
            "cultures": low(edbvocab.cultures(mod)) if factions else None,
            "religions": low(edbvocab.religions(mod)),
            "resources": low(edbvocab.resources(mod)),
            # the lines text/export_buildings.txt gives a title
            "titles": low(k[:-5] for k, e in mod.building_loc.entries.items()
                          if k.endswith("_name") and (e.name or "").strip())}


def _clauses(tc: TreeCheck):
    """Every requires clause in the file, with the level it stands on: the
    level's own, each capability line's, and the clause an upgrades entry may
    carry (``zz_2 requires event_counter zz_open 1``)."""
    for bl in tc.lines:
        for b in bl.blocks:
            yield bl, b, b.requires or ""
            for c in b.capabilities + b.faction_capabilities:
                yield bl, b, c.requires or ""
            for entry in b.upgrades:
                yield bl, b, _split_requires(entry)[1]


#: kind -> (the clause's term, the refs list it is checked against, the file
#: that declares it, the rule's label)
_REF_KINDS = {
    "faction": ("factions", "factions", "descr_sm_factions.txt or descr_cultures.txt",
                "A factions list naming no faction or culture"),
    "hidden_resource": ("hidden_resource", "hidden", "the EDB's own hidden_resources line",
                        "A hidden_resource nothing declares"),
    "resource": ("resource", "resources", "descr_sm_resources.txt",
                 "A trade resource nothing declares"),
    "religion": ("region_religion", "religions", "descr_religions.txt",
                 "A religion nothing declares"),
}


def _ref_names(kind: str, cond) -> List[str]:
    if kind == "faction":
        return [v for v in cond.values if v.lower() != edbvocab.ALL]
    return cond.values[:1]


def _ref_rule(kind: str):
    term, list_key, where, _label = _REF_KINDS[kind]

    def rule(tc: TreeCheck):
        if tc.refs is None:
            return
        if list_key == "hidden":
            known = {h.lower() for h in tc.edb.hidden_resources}
        elif list_key == "factions":
            if tc.refs.get("factions") is None:
                return
            known = set(tc.refs["factions"]) | set(tc.refs.get("cultures") or ())
        else:
            known = tc.refs.get(list_key)
            if known is None:
                return
        first: Dict[str, Tuple[BuildingLine, LevelBlock]] = {}
        count: Dict[str, int] = {}
        for bl, b, clause in _clauses(tc):
            for cond in tc.terms(clause):
                if cond.kind != term:
                    continue
                for name in _ref_names(kind, cond):
                    if not name or name.lower() in known:
                        continue
                    key = name.lower()
                    first.setdefault(key, (bl, b))
                    count[key] = count.get(key, 0) + 1
        for key, (bl, b) in first.items():
            yield EdbFinding(
                f"ref.{kind}", "warn",
                _i18n.msg("eng.buildings.ref_unknown", "{name}/{name2} requires {kind} {what}, and {where} declares no such name ({n} clause(s) in the file name it). The game does not complain; the condition is simply never true.", name=bl.name, name2=b.name, kind=term, what=key, where=where, n=count[key]),
                line=b.header + 1, building=bl.name, what=f"{kind}|{key}",
                count=count[key])
    return rule


for _ref_kind, _ref_spec in _REF_KINDS.items():
    edb_rule(f"ref.{_ref_kind}", _ref_spec[3], "warn",
             "Mylae's buildingRequirementValidation: a clause is checked against "
             "the lists the clause editor (edbvocab) offers; case-blind, as the "
             "engine reads them")(_ref_rule(_ref_kind))


#: The rules that were on the table and are NOT here, with what decided it.
#:
#: Kept in the module rather than in the write-up because the next person to
#: read his validator will find these in it and wonder why we do not have them.
#: The answer is a measurement each, and it is the same answer Phase 12 gave
#: when it kept ``guild_`` at three levels as a hint and refused "the engine
#: refuses a fourth": **a count from a wiki is not a fact about a mod.**
RULES_REFUSED: Tuple[dict, ...] = (
    {"rule": "a line may not have more than 9 levels",
     "his source": "stated as the vanilla limit",
     "measured": "Divide and Conquer ships two lines over it - hinterland_unique1 "
                 "at 13 levels and hinterland_unique2 at 12 - and the mod plays. "
                 "A ceiling a shipping mod is over is not a ceiling.",
     "verdict": "refused"},
    {"rule": "warn when a line approaches 50 levels, the M2TWEOP limit",
     "his source": "stated as the M2TWEOP limit",
     "measured": "the largest line on either installed mod is 13. There is "
                 "nothing here to check the claim against, and a rule that has "
                 "never seen its own subject is not a measurement.",
     "verdict": "refused"},
    {"rule": "a level no `upgrades` entry reaches is unreachable",
     "his source": "EDBValidator, as an error",
     "measured": "42 lines across the two installed mods have no upgrades "
                 "entries at all - their levels are ALTERNATIVES chosen by "
                 "hidden_resource, not a chain, so 'reachable' means nothing on "
                 "them. Excluding those leaves three real chains on Divide and "
                 "Conquer with a second entry point, and it ships.",
     "verdict": "reshaped into tree.second_entry, at note"},
    {"rule": "an event_counter no file sets is unknown",
     "his source": "Mylae's buildingRequirementValidation, checked against descr_events",
     "measured": "a counter is moved by the campaign script, by descr_events.txt's "
                 "historic events and by the engine itself, and edbvocab's list "
                 "already counts every counter the EDB names as known. Nothing in "
                 "a mod's files proves a counter is never set, so the ref.* rules "
                 "leave it out rather than guess.",
     "verdict": "refused"},
)


def tree_check(edb: EdbFile, line: str = "", mod=None,
               refs: Optional[Dict[str, Optional[set]]] = None) -> dict:
    """Every tree rule over one parsed EDB, or over one line of it.

    Returns the findings and the rule table together, because the panel needs
    both: a rule that found nothing still has to be listable, or a validator
    that is silent is indistinguishable from one that did not run.
    """
    if refs is None and mod is not None:
        refs = requires_refs(mod)
    tc = TreeCheck(edb, refs)
    out: List[EdbFinding] = []
    for r in EDB_RULES:
        for f in r.fn(tc):
            if line and f.building != line:
                continue
            out.append(f)
    order = {"fatal": 0, "warn": 1, "note": 2}
    out.sort(key=lambda f: (order.get(f.severity, 9), f.code, f.line))
    counts = {s: sum(1 for f in out if f.severity == s)
              for s in ("fatal", "warn", "note")}
    return {
        "findings": [{"code": f.code, "severity": f.severity,
                      "message": f.message, "line": f.line,
                      "building": f.building, "what": f.what,
                      "count": f.count} for f in out],
        "counts": counts,
        "rules": [{"code": r.code, "label": r.label, "severity": r.severity,
                   "source": r.source} for r in EDB_RULES],
        "refused": [dict(x) for x in RULES_REFUSED],
    }


def line_checks(edb: EdbFile, bl: BuildingLine,
                pairs: Optional[Dict[str, str]] = None) -> dict:
    """Continuity, mirror and duplicate findings for one building line."""
    rows = _pool_rows(bl)
    levels = [b.name for b in bl.blocks]

    # ---- a unit that stops being recruitable further up the chain ----
    at: Dict[str, set] = {}
    names: Dict[str, str] = {}
    best: Dict[str, dict] = {}
    for r in rows:
        at.setdefault(r["unit_key"], set()).add(r["level_index"])
        names.setdefault(r["unit_key"], r["unit"])
        # the highest tier that does train it - what a filled-in gap should copy,
        # since the numbers a mod gives a unit tend to climb with the building
        cur = best.get(r["unit_key"])
        if cur is None or r["level_index"] > cur["level_index"]:
            best[r["unit_key"]] = dict(_pool_brief(r), level_index=r["level_index"])
    gaps = []
    for key, seen in sorted(at.items()):
        first = min(seen)
        missing = [i for i in range(first, len(levels)) if i not in seen]
        if missing:
            gaps.append({"unit": names[key], "first": first,
                         "present": sorted(seen), "missing": missing,
                         "missing_levels": [levels[i] for i in missing],
                         "pool": best[key]})

    # ---- the same unit twice in one level ----
    dupes = []
    per_level: Dict[Tuple[int, str], List[dict]] = {}
    for r in rows:
        per_level.setdefault((r["level_index"], r["unit_key"]), []).append(r)
    for (idx, key), group in sorted(per_level.items()):
        if len(group) > 1:
            dupes.append({"unit": group[0]["unit"], "level": levels[idx],
                          "level_index": idx, "count": len(group),
                          "cap_lines": [g["cap_line"] for g in group],
                          # two rows with different clauses are usually deliberate
                          # (one per faction); identical ones never are
                          "same_requires": len({_norm(g["requires"]) for g in group}) == 1})

    # ---- what the other settlement type has and this one does not ----
    pairs = variant_pairs(edb) if pairs is None else pairs
    other_name = pairs.get(bl.name, "")
    other = edb.get(other_name) if other_name else None
    mirror: List[dict] = []
    forward: Dict[str, str] = {}
    twin_units: Dict[str, List[str]] = {}
    if other is not None:
        forward = pair_levels(bl, other)
        mine: Dict[str, Dict[str, dict]] = {}
        for r in rows:
            mine.setdefault(r["level"], {}).setdefault(r["unit_key"], r)
        theirs: Dict[str, Dict[str, dict]] = {}
        for r in _pool_rows(other):
            theirs.setdefault(r["level"], {}).setdefault(r["unit_key"], r)
        # everything the twin trains, not only what differs: mirroring a row
        # across has to know whether it is already there
        twin_units = {lvl: sorted(by_unit) for lvl, by_unit in theirs.items()}
        for i, blk in enumerate(bl.blocks):
            twin = forward.get(blk.name)
            if not twin:
                continue
            here, there = mine.get(blk.name, {}), theirs.get(twin, {})
            only_here = [_pool_brief(here[k]) for k in sorted(here) if k not in there]
            only_there = [_pool_brief(there[k]) for k in sorted(there) if k not in here]
            if not only_here and not only_there:
                continue
            # the numbers travel with the names: copying a unit across is the
            # point of the finding, and it should land on the twin's own figures
            # rather than on a default nobody chose
            mirror.append({
                "level": blk.name, "level_index": i, "twin": twin,
                "only_here": only_here, "only_there": only_there,
            })
    return {
        "line": bl.name,
        "settlement": bl.settlement,
        "levels": levels,
        "twin": other_name,
        # this line's level -> the twin's level, for every tier and not only the
        # ones that differ: mirroring a pool needs the target level name even
        # where the two halves currently agree
        "level_pairs": forward,
        # lower-cased unit types the twin already trains, per twin level
        "twin_units": twin_units,
        "gaps": gaps,
        "dupes": dupes,
        "mirror": mirror,
    }


def checks(mod, line: str = "") -> dict:
    """Recruitment checks for one line, or a per-line rollup for the whole mod.

    44: the tree findings ride in the SAME answer rather than behind a route of
    their own. The screen asks this question once when it opens a mod and once
    per line; a second route would be a second request on both paths, and the
    two halves of "what is wrong with this EDB" would arrive at different times
    and be rendered by different code.
    """
    edb = mod.edb
    pairs = variant_pairs(edb)

    def one(bl) -> dict:
        res = line_checks(edb, bl, pairs)
        if rome.is_rome(mod):
            # Rome names a unit on a line for each faction that trains it, so
            # only a line written twice over is a repeat
            res["dupes"] = [d for d in res["dupes"] if d["same_requires"]]
        return res

    def tree(*only) -> dict:
        out = tree_check(edb, *only, mod=mod)
        found = rome.only_new(mod, out["findings"], "buildings/" + "".join(only),
                              lambda game: tree_check(game.edb, *only, mod=game)["findings"])
        if len(found) != len(out["findings"]):
            out = dict(out, findings=found, counts={
                k: sum(f["severity"] == k for f in found) for k in out["counts"]})
        return out

    if line:
        bl = edb.get(line)
        if bl is None:
            raise KeyError(line)
        return {"mod": mod.name, "pairs": pairs,
                "lines": [one(bl)],
                "tree": tree(line)}
    rollup = []
    for bl in edb.buildings:
        res = one(bl)
        if res["gaps"] or res["dupes"] or res["mirror"]:
            rollup.append({k: res[k] for k in
                           ("line", "settlement", "twin", "gaps", "dupes", "mirror")})
    return {"mod": mod.name, "pairs": pairs, "lines": rollup,
            "tree": tree()}


def unit_instances(mod, unit: str, culture: str = "") -> dict:
    """Every recruit pool in the mod that trains ``unit``, across all lines.

    What the building browser's "compare this unit everywhere" panel is built
    from: the same unit is usually recruited from four or five buildings with
    numbers that drifted apart, and seeing them in one table is the only way to
    tell which one is the odd one out.
    """
    edb = mod.edb
    key = unit.strip().lower()
    pairs = variant_pairs(edb)
    #: line -> {its level name: the facing level in its city/castle twin}, and
    #: line -> {level name: units it trains there}. Worked out once per line
    #: rather than per row, because a unit with five pools in one building would
    #: otherwise pair the same two blocks five times.
    twin_levels: Dict[str, Dict[str, str]] = {}
    twin_trains: Dict[str, Dict[str, set]] = {}

    def _twin_of(bl):
        """``(level pairing, what the twin trains per level)`` for one line."""
        if bl.name not in twin_levels:
            other = edb.get(pairs.get(bl.name, "")) if pairs.get(bl.name) else None
            trains: Dict[str, set] = {}
            if other is not None:
                for r in _pool_rows(other):
                    trains.setdefault(r["level"], set()).add(r["unit_key"])
            twin_levels[bl.name] = pair_levels(bl, other) if other is not None else {}
            twin_trains[bl.name] = trains
        return twin_levels[bl.name], twin_trains[bl.name]

    rows = []
    for bl in edb.buildings:
        for r in _pool_rows(bl):
            if r["unit_key"] != key:
                continue
            blk = bl.blocks[r["level_index"]]
            # Does the settlement's other half train this unit at the facing
            # tier? A city/castle pair that has drifted apart is the thing this
            # panel is read to find, and the answer is per TIER: a twin that
            # trains the unit five levels up is not the same building.
            levels, trains = _twin_of(bl)
            tw_level = levels.get(blk.name, "")
            rows.append({
                "line": bl.name,
                "line_label": _label(mod, bl.name + "_name", bl.name, culture),
                "settlement": blk.settlement or bl.settlement,
                "twin": pairs.get(bl.name, ""),
                "twin_level": tw_level,
                "twin_level_label": (_label(mod, tw_level, tw_level, culture)
                                     if tw_level else ""),
                "twin_has": bool(tw_level and key in trains.get(tw_level, ())),
                "level": blk.name,
                "level_label": _label(mod, blk.name, blk.name, culture),
                "level_index": r["level_index"],
                "level_count": len(bl.blocks),
                "faction": r["faction"],
                "cap_line": r["cap_line"],
                "initial": r["initial"], "per_turn": r["per_turn"],
                "maximum": r["maximum"], "experience": r["experience"],
                "requires": r["requires"],
                "conditions": clause_payload(r["requires"]),
            })
    info = _units_index(mod).get(key)
    return {"mod": mod.name, "unit": unit,
            "info": info or {"type": unit, "name": unit, "missing": True},
            "instances": rows}


def variant_compare(mod, line: str, culture: str = "") -> dict:
    """One building line beside its city/castle twin, tier by tier.

    The two halves of a settlement building are written as two separate lines in
    the EDB with nothing tying them together, so they drift: a unit is added to
    the city barracks and forgotten in the castle one, and the only way to see it
    was to open both lines and read them against each other by eye. This puts
    them in one answer.

    The pairing is the same one the mirror findings use - :func:`variant_pairs`
    for the lines, :func:`pair_levels` for the tiers within them - so what this
    shows and what "⇄ Mirror" acts on can never disagree.

    A tier is a row of units, and every unit carries ``where``:

    ``both``
        trained on both sides. ``same`` then says whether the four numbers and
        the ``requires`` clause match as well, because a unit both sides train
        with different pools is a divergence the old mirror findings never
        reported at all.
    ``a`` / ``b``
        trained on one side only. This is what a mirror closes.

    Units are keyed lower-case, as everywhere else here, and a level with no
    facing tier in the twin is still listed: "this tier has no counterpart" is
    an answer, and hiding the row would make the chains look shorter than they
    are.
    """
    edb = mod.edb
    bl = edb.get(line)
    if bl is None:
        raise KeyError(line)
    pairs = variant_pairs(edb)
    other_name = pairs.get(bl.name, "")
    other = edb.get(other_name) if other_name else None
    units = _units_index(mod)

    def _side(b):
        """``{level name: {unit key: pool row}}`` for one line."""
        out: Dict[str, Dict[str, dict]] = {}
        for r in _pool_rows(b):
            out.setdefault(r["level"], {}).setdefault(r["unit_key"], r)
        return out

    head = {
        "mod": mod.name,
        "line": bl.name,
        "line_label": _label(mod, bl.name + "_name", bl.name, culture),
        "settlement": bl.settlement,
        "twin": other_name,
        "twin_label": (_label(mod, other_name + "_name", other_name, culture)
                       if other_name else ""),
        "twin_settlement": other.settlement if other is not None else "",
        "levels": [],
    }
    if other is None:
        # Not an error: most lines are buildable in both settlement types and so
        # have no opposite half at all. The page says so rather than showing an
        # empty table.
        head["reason"] = ("This building line has no city/castle counterpart the "
                          "tool can match, so there is nothing to compare it with.")
        return head

    forward = pair_levels(bl, other)
    mine, theirs = _side(bl), _side(other)
    by_name = {blk.name: blk for blk in other.blocks}

    for i, blk in enumerate(bl.blocks):
        tw = forward.get(blk.name, "")
        here, there = mine.get(blk.name, {}), theirs.get(tw, {}) if tw else {}
        rows = []
        for key in sorted(set(here) | set(there)):
            a, b = here.get(key), there.get(key)
            info = units.get(key) or {}
            where = "both" if a and b else ("a" if a else "b")
            # WHICH fields disagree, not just that some do. Measured on Divide
            # and Conquer's barracks pair, 411 of 466 shared units "differ" -
            # nearly all of them only in `requires`, because a city clause names
            # the city factions and a castle clause names the castle ones. A
            # single yes/no would therefore flag the whole roster and mean
            # nothing; naming the fields lets the page keep the numbers and the
            # clause apart, and treat a missing unit as the real finding.
            diff = [f for f in ("initial", "per_turn", "maximum", "experience",
                                "requires")
                    if a and b and _norm(str(a[f])) != _norm(str(b[f]))]
            rows.append({
                "unit": (a or b)["unit"],
                "name": info.get("name") or (a or b)["unit"],
                "missing": not info or bool(info.get("missing")),
                "where": where,
                "same": not diff,
                "diff": diff,
                "numbers_differ": bool([f for f in diff if f != "requires"]),
                "a": _pool_side(a),
                "b": _pool_side(b),
            })
        head["levels"].append({
            "level": blk.name,
            "level_label": _label(mod, blk.name, blk.name, culture),
            "level_index": i,
            "twin_level": tw,
            "twin_level_label": _label(mod, tw, tw, culture) if tw else "",
            "twin_level_index": (other.blocks.index(by_name[tw])
                                 if tw in by_name else -1),
            "units": rows,
            "only_a": sum(1 for r in rows if r["where"] == "a"),
            "only_b": sum(1 for r in rows if r["where"] == "b"),
            "differs": sum(1 for r in rows if r["numbers_differ"]),
        })
    head["only_a"] = sum(l["only_a"] for l in head["levels"])
    head["only_b"] = sum(l["only_b"] for l in head["levels"])
    head["differs"] = sum(l["differs"] for l in head["levels"])
    return head


def _art_sources(mod, level: str, vanilla) -> Dict[str, Dict[str, str]]:
    """``{culture: {'small': src, 'large': src}}`` for one level, '' where absent.

    Answered here rather than left to the icon endpoint so the grid can badge
    borrowed art and filter on "this mod has none of its own" without firing a
    request per card. Cheap: :func:`find_icon` reads a cached directory index.
    """
    out: Dict[str, Dict[str, str]] = {}
    for culture in mod.cultures:
        small = find_icon(mod, culture, level, "small", vanilla)[1]
        large = find_icon(mod, culture, level, "large", vanilla)[1]
        out[culture] = {"small": small, "large": large}
    return out


@one_look()
def overview(mod, culture: str = "") -> dict:
    """Every building line in one mod, light enough for the browser grid.

    ``culture`` picks which of a level's per-culture names is shown; sending the
    lot would mean nine names per level over several thousand levels, so the
    browser re-asks when the culture picker moves.
    """
    edb = mod.edb
    units = _units_index(mod)
    vanilla = config.get_vanilla_ui_root()
    lines = []
    for bl in edb.buildings:
        recruits: List[str] = []
        factions: List[str] = []
        for blk in bl.blocks:
            factions += clause_factions(blk.requires)
            for pool in blk.recruits:
                recruits.append(pool.unit)
                factions += clause_factions(pool.requires)
        uniq = list(dict.fromkeys(recruits))
        # the last level is the finished building, and its art is what the card shows
        top = bl.blocks[-1].name if bl.blocks else ""
        lines.append({
            "name": bl.name,
            "top_level": top,
            "art": _art_sources(mod, top, vanilla) if top else {},
            "label": _label(mod, bl.name + "_name", bl.name, culture),
            "convert_to": bl.convert_to,
            "religion": bl.religion,
            "extras": dict(bl.extras),
            "settlement": bl.settlement,
            "levels": [b.name for b in bl.blocks],
            "level_labels": [_label(mod, b.name, "", culture) for b in bl.blocks],
            "level_count": len(bl.blocks),
            "recruit_count": len(uniq),
            "missing_units": [u for u in uniq if u.lower() not in units],
            "factions": list(dict.fromkeys(factions)),
            "plugin_count": len(bl.plugins),
        })
    return {
        "mod": mod.name,
        "has_file": rome.or_game(mod, mod.packed_or(mod.edb_path)).exists(),
        "has_loc": mod.building_loc_path.exists(),
        "lines": lines,
        "culture": culture,
        "cultures": mod.cultures,
        "faction_cultures": mod.faction_cultures,
        "faction_names": mod.faction_names,
        "hidden_resources": edb.hidden_resources,
        # this mod's own religions, falling back to vanilla's five only when it
        # has no descr_religions.txt to read them out of
        "religions": (minorfiles.religion_names(mod) or list(VANILLA_RELIGIONS)),
        # …and say so, or the picker silently offers `pagan` to a mod that has
        # ten religions and none of them is pagan
        "religions_are_vanilla": not minorfiles.religion_names(mod),
        "materials": list(MATERIALS),
        "settlement_levels": list(SETTLEMENT_LEVELS),
        "recruit_limit": RECRUIT_LIMIT,
        "capabilities": [{"keyword": k, "help": v, "bonus": k in BONUS_CAPS,
                          "group": CAP_META.get(k, ("Other", ""))[0],
                          "range": CAP_META.get(k, ("Other", ""))[1],
                          "units": k in bldreach.CAPS,
                          "no_effect": v.startswith("No effect -")}
                         for k, v in sorted(CAP_HELP.items())],
        "capability_groups": list(CAP_GROUPS),
        "shown_caps": shown_caps(mod),
        # what a `requires` clause may name, so the editor can offer checklists
        # of real names instead of a free-text box - see :mod:`edbvocab`
        "vocab": mod.edb_vocab,
        "condition_kinds": [{"kind": k, "args": list(a),
                             "offered": k not in M2EX_CONDITIONS or bool(
                                 getattr(mod, "m2ex", False)),
                             "help": CONDITION_HELP.get(k, "")}
                            for k, a in CONDITION_ARGS.items()],
        "vanilla_ui": bool(config.get_vanilla_ui_root()) or game_ui(mod) is not None,
        "warnings": edb.warnings[:20],
        # the new-tree form: what a name may start with, what the tool will and
        # will not do to a whole tree, and the two limits it warns about
        "prefixes": [dict(p) for p in TREE_PREFIXES],
        "actions": dict(TREE_ACTIONS),
        "refused": dict(TREE_REFUSED),
        "max_levels": VANILLA_MAX_LEVELS,
        "max_upgrades": MAX_UPGRADES,
        "default_requires": _default_requires(mod),
    }


def detail(mod, name: str, culture: str = "", bl: "BuildingLine" = None) -> dict:
    """One building line in full - every level, capability and recruit pool.

    Unlike the browser grid this carries every culture's name and description
    (``loc_all``), because the editor has to be able to show and write any of
    them without going back to the server.

    ``bl`` overrides the mod's own parse of the line. Code View passes the line
    it just re-read out of hand-edited text, so the boxes can be redrawn from
    text that is not on disk yet, while art, localisation and the unit index -
    none of which live in the block - still come from the mod.
    """
    bl = bl if bl is not None else mod.edb.get(name)
    if bl is None:
        raise KeyError(name)
    units = _units_index(mod)
    vanilla = config.get_vanilla_ui_root()
    #: Only the units this line can actually train, keyed by lower-cased type.
    #: Sent once for the whole line rather than inlined per pool - a big barracks
    #: has hundreds of pools and most of them name the same handful of units.
    referenced: Dict[str, dict] = {}
    levels = []
    for blk in bl.blocks:
        caps = [_cap_payload(c) for c in blk.capabilities]
        fcaps = [_cap_payload(c) for c in blk.faction_capabilities]
        for c in caps + fcaps:
            pool = c.get("pool")
            if pool:
                key = pool["unit"].lower()
                info = units.get(key)
                referenced[key] = info or {"type": pool["unit"], "name": pool["unit"],
                                           "missing": True}
        # which cultures actually have art for this level, so the UI can offer a
        # culture switcher that only lists the ones that will show something
        art = {}
        for c in mod.cultures:
            small, s_src = find_icon(mod, c, blk.name, "small", vanilla)
            large, l_src = find_icon(mod, c, blk.name, "large", vanilla)
            if small or large:
                art[c] = {"small": s_src, "large": l_src}
        best = _best_loc(mod, blk.name, culture)
        levels.append({
            "name": blk.name,
            "label": _label(mod, blk.name, "", culture),
            "loc": _loc_of(mod, blk.name),
            "loc_all": _loc_all(mod, blk.name),
            # which culture's record the label above came from, so the editor
            # opens on the text you are actually looking at
            "loc_culture": best["culture"],
            "settlement": blk.settlement,
            "requires": blk.requires,
            "conditions": clause_payload(blk.requires),
            "factions": clause_factions(blk.requires),
            "scalars": dict(blk.scalars),
            "upgrades": list(blk.upgrades),
            # the same list taken apart: an upgrade entry may carry its own
            # clause (`wooden_wall requires factions { … }` - 41 of the 771 in
            # the installed mods), and the editor needs it as conditions to put
            # a picker on it rather than a read-only chip. The strings above are
            # still what a save sends, so nothing else has to change shape.
            "upgrade_paths": [
                {"name": upgrade_name(u),
                 "requires": _split_requires(u)[1],
                 "conditions": clause_payload(_split_requires(u)[1])}
                for u in blk.upgrades],
            "capabilities": caps,
            "faction_capabilities": fcaps,
            "has_faction_capability": blk.fcap_span != (0, 0),
            "art": art,
            # factions this level could offer too many units at once - see
            # recruitment_pressure. The page recomputes it as pools are edited;
            # this is what it starts from.
            "recruit_pressure": recruitment_pressure(blk, mod.faction_cultures),
        })
    return {
        "mod": mod.name,
        "units": referenced,
        "name": bl.name,
        "culture": culture,
        "cultures": list(mod.cultures),
        "label": _label(mod, bl.name + "_name", bl.name, culture),
        "title": line_title(mod, bl.name),
        "convert_to": bl.convert_to,
        "religion": bl.religion,
        "extras": dict(bl.extras),
        "settlement": bl.settlement,
        "levels_order": list(bl.levels),
        "levels": levels,
        "plugins": [{"name": p.name, "levels": p.levels} for p in bl.plugins],
    }
