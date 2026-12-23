"""What the two crash guides name and nothing else here checked (Phase 54b).

`Reference/TWCenter/GUIDE - Crashes and how to fix them.pdf` and `Crash to
Desktop - TWC Wiki.pdf` list about forty causes. Most were already somebody's
rule - the map's, the EDB's, the modeldb's, a file editor's - and Health is now
the door to those. These are the ones that belonged to no module: each reads
files that two or three other modules own, and none of those was the obvious
home. So they live together here, on :mod:`unittransfer.mapcheck`'s shape - a
``@rule`` with a code, a label, a severity and a source - and Health runs them.

**Every rule was measured on both installed mods before it was written**, on
Phase 12's ruling that a count from a wiki is not a fact about a mod
(2026-09-22, DaC and ROCSS):

* an undeclared ``ai_label``: only ``papal_faction``, in both of DaC's
  campaigns, and DaC plays - so that label is the engine's own and is exempt.
  ROCSS ships no ``descr_campaign_ai_db.xml`` at all, and a mod without one
  uses the game's, so the rule does not run there.
* ``historic_event`` with no text: **the guide says case-sensitive and the mod
  says otherwise** - 631 of DaC's 633 events differ from their key only by
  case, and it plays. Matched case-blind, two are left on DaC's main campaign
  and four on Shattered Alliances (one of them is called ``crash_game``). DaC
  ships them and plays, so a warning, not the guide's CTD.
* an antitrait whose excluded cultures differ from its trait's: none in 6
  pairs on DaC, none in 323 on ROCSS. A crash rule should find nothing on a
  shipping mod, and this is one - so it ships as the guide states it.
* absolute paths in the banner, projectile and standard files: none on either.
* runs of three or more spaces on a modeldb line: none on either (DaC has one
  line with two).

**One was refused**, and is in :data:`REFUSED` so the next reader of the guide
finds the answer: "a faction a building's later level names and an earlier one
omits crashes the game". DaC has 24 such levels in 14 lines and ROCSS 6 in 4,
and both play.
"""
from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Tuple

from . import keyblock as kb
from . import i18n as _i18n

GUIDE = "GUIDE - Crashes and how to fix them"
WIKI = "Crash to Desktop (TWC Wiki)"


@dataclass
class Finding:
    code: str
    severity: str
    message: str
    file: str = ""
    line: int = 0
    what: str = ""
    #: when it bites, in health.WHEN's terms
    when: str = "campaign"
    #: the record the owning screen opens, when there is one
    name: str = ""


@dataclass
class Rule:
    code: str
    label: str
    severity: str
    source: str
    when: str
    #: the mode that owns the file, for Health's Open
    mode: str
    fn: Callable = None


RULES: List[Rule] = []


def rule(code: str, label: str, severity: str, source: str, when: str, mode: str):
    def wrap(fn):
        RULES.append(Rule(code, label, severity, source, when, mode, fn))
        return fn
    return wrap


def _read(p: Path) -> str:
    try:
        return kb.read_text(p, "latin-1")
    except (OSError, UnicodeError):
        return ""


def _code(line: str) -> str:
    return line.split(";", 1)[0]


# ---------------------------------------------------------------------------


AI_DB_REL = "descr_campaign_ai_db.xml"
#: labels the engine knows without a declaration - measured, see the docstring
AI_LABELS_BUILTIN = frozenset({"papal_faction"})


@rule("ai.label_unknown", "A faction's ai_label the AI file does not declare", "fatal",
      f"{GUIDE}: an ai_label not in descr_campaign_ai_db.xml crashes that faction's turn",
      "play", "rawtext")
def _ai_label(mod) -> List[Finding]:
    from . import renames
    db = Path(mod.data) / AI_DB_REL
    if not db.is_file():
        return []                   # the game's own file is used, and declares its own
    declared = {n.lower() for n in re.findall(r'<faction_ai_label\s+name="([^"]+)"', _read(db))}
    out = []
    for camp in renames.campaign_dirs(mod):
        strat = camp / "descr_strat.txt"
        rel = strat.relative_to(Path(mod.data)).as_posix()
        faction = ""
        for i, line in enumerate(_read(strat).splitlines()):
            words = _code(line).split()
            if len(words) >= 2 and words[0] == "faction":
                faction = words[1].rstrip(",")
            if len(words) >= 2 and words[0] == "ai_label":
                label = words[1]
                if label.lower() in declared or label.lower() in AI_LABELS_BUILTIN:
                    continue
                out.append(Finding(
                    "ai.label_unknown", "fatal",
                    _i18n.msg("eng.crashrules.has_ai_label_and_declares_no", "{name}: {x} has ai_label {label}, and {AI_DB_REL} declares no <faction_ai_label name=\"{label2}\">. The guide: the game crashes during that faction's turn.", name=camp.name, x=faction or 'a faction', label=label, AI_DB_REL=AI_DB_REL, label2=label),
                    file=rel, line=i + 1, what=f"{camp.name}|{faction}|{label}",
                    when="play", name=faction))
    return out


_EVENT = re.compile(r"\bhistoric_event\s+([A-Za-z0-9_]+)")


@rule("event.no_text", "A historic_event with no text to show", "warn",
      f"{GUIDE}: an event not listed in historic_events.txt crashes the turn it fires. "
      "Measured case-blind: DaC plays with 631 events keyed in another case",
      "play", "rawtext")
def _event_text(mod) -> List[Finding]:
    from . import campevents, renames
    keys = {k.upper() for k in campevents.event_text_pairs(mod)}
    if not keys:
        return []                   # no text file at all: the game's own is used
    out = []
    for camp in renames.campaign_dirs(mod):
        script = camp / "campaign_script.txt"
        if not script.is_file():
            continue
        rel = script.relative_to(Path(mod.data)).as_posix()
        seen = set()
        text = _read(script)
        # One pass over the whole script: ROCSS has eight campaigns of scripts
        # that run to tens of thousands of lines, and splitting each into lines
        # first cost four seconds. A match after a `;` on its line is a comment.
        for m in _EVENT.finditer(text):
            start = text.rfind("\n", 0, m.start()) + 1
            if ";" in text[start:m.start()] or m.group(1).lower() in seen:
                continue
            ev = m.group(1)
            seen.add(ev.lower())
            if f"{ev.upper()}_TITLE" in keys or f"{ev.upper()}_BODY" in keys:
                continue
            i = text.count("\n", 0, m.start())   # only for a finding: it is O(n)
            out.append(Finding(
                "event.no_text", "warn",
                _i18n.msg("eng.crashrules.the_script_fires_historic_event_and", "{name}: the script fires historic_event {ev}, and text/historic_events.txt has neither {{ev2}_TITLE} nor {{ev3}_BODY}. The guide says this crashes the turn it fires on; some shipping mods carry one on a path that never runs.", name=camp.name, ev=ev, ev2=ev.upper(), ev3=ev.upper()),
                file=rel, line=i + 1, what=f"{camp.name}|{ev.lower()}", when="play"))
    return out


@rule("trait.antitrait_cultures", "An antitrait excluded for different cultures", "fatal",
      f"{GUIDE}: a culture that has a trait excluded but not its antitrait crashes when "
      "a general swaps one for the other", "play", "traits")
def _antitrait(mod) -> List[Finding]:
    from . import traits
    path = Path(mod.edct_path)
    if not path.exists():
        return []
    tf = traits.parse_file(path)
    by = {t.name: t for t in tf.traits}
    out, done = [], set()
    for t in tf.traits:
        mine = {c.lower() for c in t.exclude_cultures}
        for a in t.anti_traits:
            other = by.get(a)
            if other is None or frozenset((t.name, a)) in done:
                continue
            done.add(frozenset((t.name, a)))
            theirs = {c.lower() for c in other.exclude_cultures}
            if mine == theirs:
                continue
            diff = sorted(mine ^ theirs)
            out.append(Finding(
                "trait.antitrait_cultures", "fatal",
                _i18n.msg("eng.crashrules.and_its_antitrait_exclude_different_cultures", "{name} and its antitrait {a} exclude different cultures ({diff}). The guide: a general of that culture crashes the game when one trait replaces the other. Exclude the same cultures on both.", name=t.name, a=a, diff=', '.join(diff)),
                file=path.name, line=t.start + 1, what=f"{t.name}|{a}", when="play",
                name=t.name))
    return out


PATH_FILES = ("descr_banners_new.xml", "descr_projectile.txt", "descr_projectile_new.txt",
              "descr_standards.txt")
_ABS = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/][^\s\"<>,]*")


@rule("path.absolute", "An absolute path in a battle file", "warn",
      f"{GUIDE}: absolute paths in the banner, projectile and standard files crash "
      "the battle once the mod folder is renamed or moved", "battle", "rawtext")
def _absolute(mod) -> List[Finding]:
    out = []
    for rel in PATH_FILES:
        p = Path(mod.data) / rel
        if not p.is_file():
            continue
        for i, line in enumerate(_read(p).splitlines()):
            for m in _ABS.finditer(_code(line) if rel.endswith(".txt") else line):
                out.append(Finding(
                    "path.absolute", "warn",
                    _i18n.msg("eng.crashrules.names_a_path_on_one_particular", "{rel} names {group}, a path on one particular disk. It works until the mod folder is renamed or moved, and then the battle that needs it crashes. Write it relative to data/.", rel=rel, group=m.group(0)),
                    file=rel, line=i + 1, what=f"{rel}|{m.group(0).lower()}",
                    when="battle", name=rel))
    return out


MODELDB_REL = "unit_models/battle_models.modeldb"


@rule("modeldb.spaces", "A run of spaces in the battle models file", "warn",
      f"{GUIDE}: 'multiple spaces instead of one or two' in battle_models.modeldb "
      "crashes the battle that loads the model", "battle", "bmdb")
def _modeldb_spaces(mod) -> List[Finding]:
    p = Path(mod.data) / MODELDB_REL
    if not p.is_file():
        return []
    out = []
    for i, raw in enumerate(p.read_bytes().split(b"\n")):
        if b"   " in raw.rstrip():
            text = raw.decode("latin-1").strip()
            out.append(Finding(
                "modeldb.spaces", "warn",
                _i18n.msg("eng.crashrules.line_has_three_or_more_spaces", "line {x} has three or more spaces in a row: {text}. The guide says the game crashes loading a battle with that model. A path with spaces in it is the one legitimate case.", x=i + 1, text=text[:80]),
                file=MODELDB_REL, line=i + 1, what=f"{text[:120]}", when="battle"))
            if len(out) >= 50:
                break
    return out


#: Measured 2026-12-09 on Divide and Conquer: a model whose texture paths in
#: the modeldb ran to 113, 120 and 127 characters crashed the game as a battle
#: loaded it, after its 113 and 120 character textures had opened. The same
#: files under a shorter name (101) load. The longest path anywhere else in
#: DaC is 105. Nothing in between has been tried, so 121 to 126 is a warning.
PATH_SAFE = 120
PATH_CRASH = 127
_MODELDB_PATH = re.compile(r"^\s*(\d+) (\S+\.(?:mesh|texture))\b", re.I)


def path_severity(path: str) -> str:
    """``fatal`` for a modeldb path as long as the one that crashed, ``warn``
    for one past the longest known to load, ``""`` for a safe one."""
    n = len(path or "")
    if n >= PATH_CRASH:
        return "fatal"
    return "warn" if n > PATH_SAFE else ""


@rule("modeldb.path_long", "A path in the battle models file long enough to crash a battle", "fatal",
      "measured on Divide and Conquer: a 127 character texture path in battle_models.modeldb crashed "
      "the battle that loaded the model; 120 loaded", "battle", "bmdb")
def _modeldb_path_long(mod) -> List[Finding]:
    p = Path(mod.data) / MODELDB_REL
    if not p.is_file():
        return []
    out = []
    for i, raw in enumerate(p.read_bytes().split(b"\n")):
        m = _MODELDB_PATH.match(raw.decode("latin-1"))
        if not m:
            continue
        path = m.group(2)
        sev = path_severity(path)
        if not sev:
            continue
        out.append(Finding(
            "modeldb.path_long", sev,
            _i18n.msg("eng.crashrules.path_long", "line {x}: the path {path} is {n} characters long. A 127 character path crashed the battle that loaded its model, and 120 loaded: give the model a shorter name or folder.", x=i + 1, path=path, n=len(path)),
            file=MODELDB_REL, line=i + 1, what=path, when="battle"))
        if len(out) >= 50:
            break
    return out


@rule("guild.two_in_town", "Two guild buildings in one town", "warn",
      "a settlement holds one guild, and a "
      "campaign that starts a town with two is refused by the game's guild system",
      "campaign", "campmap")
def _two_guilds(mod) -> List[Finding]:
    """A town that starts with two buildings of guild lines (``guild_*``).

    Measured 2026-11-01: none in either of Divide and Conquer's campaigns, which
    play, so it finds nothing on a working mod.
    """
    from . import campstrat
    from .guilds import BUILDING_PREFIX
    out = []
    for camp in campstrat.campaign_paths(mod):
        try:
            sf = campstrat.read_strat(mod, camp)
        except (OSError, ValueError):
            continue
        rel = campstrat.strat_path(mod, camp).relative_to(Path(mod.data)).as_posix()
        for town in sf.of_kind("settlement"):
            gs = [b.name for b in sf.children_of(town, "building")
                  if (b.name or "").lower().startswith(BUILDING_PREFIX)]
            if len(gs) > 1:
                region = str(town.get("region") or "")
                out.append(Finding(
                    "guild.two_in_town", "warn",
                    _i18n.msg("eng.crashrules.two_guilds_in_town", "{region} starts {camp} with two guild buildings ({guilds}). A settlement holds one guild; keep one.", region=region, camp=camp, guilds=", ".join(gs)),
                    file=rel, line=town.start + 1, what=f"{camp}|{region}", when="campaign",
                    name=region))
    return out


#: Stated by a guide, measured, and not a rule. Kept so the next reader of the
#: guide finds the answer instead of the question.
REFUSED: Tuple[dict, ...] = (
    {"claim": "A faction that a building's later level names but an earlier level "
              "omits crashes the game at the first turn or in the building browser",
     "source": WIKI,
     "measured": "DaC has 24 such levels in 14 building lines and ROCSS 6 in 4, "
                 "and both play (2026-09-22)"},
    {"claim": "An event name is matched case-sensitively against historic_events.txt",
     "source": GUIDE,
     "measured": "631 of DaC's 633 script events differ from their text key only by "
                 "case, and DaC plays; event.no_text matches case-blind"},
)


MERC_REL = "world/maps/base/descr_mercenaries.txt"
_POOL = re.compile(r'^\s*recruit_pool\s+"([^"]+)"')
#: the name ends at a comma in the stock file (``unit merc cog, exp 0``) and
#: at the whitespace before ``exp`` in kirsi's
_MERC = re.compile(r"^\s*unit\s+(.+?)\s*,?\s+exp\b")


@rule("unit.unknown_recruit", "A recruit or mercenary pool naming a unit the unit file has not got",
      "fatal", "the engine looks every pooled unit up in export_descr_unit.txt; Kirsi's "
      "Bigger Map pooled a Greek Firethrower its unit file had lost", "campaign", "rawtext")
def _unknown_recruits(mod) -> List[Finding]:
    try:
        have = {u.type.lower() for u in mod.edu.units}
    except Exception:                                        # noqa: BLE001
        return []
    out = []
    for rel, pat in (("export_descr_buildings.txt", _POOL), (MERC_REL, _MERC)):
        p = Path(mod.data) / rel
        if not p.is_file():
            continue
        for i, line in enumerate(_read(p).splitlines()):
            m = pat.match(_code(line))
            if not m or m.group(1).strip().lower() in have:
                continue
            unit = m.group(1).strip()
            out.append(Finding(
                "unit.unknown_recruit", "fatal",
                _i18n.msg("eng.crashrules.pool_names_a_unit_the_unit_file_lacks", "{rel} names '{unit}', and export_descr_unit.txt has no unit of that type. Port the unit back, or take the line out.", rel=rel, unit=unit),
                file=rel, line=i + 1, what=f"{rel}|{unit.lower()}", when="campaign",
                name=unit))
    return out


EDU_REL = "export_descr_unit.txt"
MERC_SKIN = "merc"


def _units(mod) -> list:
    """The mod's units; none when the unit file does not read."""
    from .mod import ModDataError
    try:
        return mod.edu.units
    except ModDataError:
        return []


def _models(mod) -> dict:
    """The battle models by name; none when the file does not read at all,
    which is another check's finding."""
    from .mod import ModDataError
    try:
        return mod.model_view.by_name()
    except ModDataError:
        return {}


@rule("unit.merc_no_skin", "A unit for hire with a model that has no mercenary skin", "warn",
      "a hired unit is drawn in the `merc` skin. Measured: none on Divide and Conquer, "
      "2 models on SSHIM, which plays, so a warning", "battle", "bmdb")
def _merc_no_skin(mod) -> List[Finding]:
    from . import renames
    hired = set()
    for p in [Path(mod.data) / MERC_REL] + [c / "descr_mercenaries.txt" for c in renames.campaign_dirs(mod)]:
        for line in (_read(p).splitlines() if p.is_file() else ()):
            m = _MERC.match(_code(line))
            if m:
                hired.add(m.group(1).strip().lower())
    entries = _models(mod)
    bare: Dict[str, List[str]] = {}
    for u in _units(mod):
        if not (u.mercenary_unit or u.type.lower() in hired):
            continue
        worn = (u.upgrade_models or [u.soldier_model]) + u.officers
        if u.mount:
            worn = worn + [mod.mount_model(u.mount) or ""]
        for name in dict.fromkeys(n.lower() for n in worn if n):
            e = entries.get(name)
            if e is not None and MERC_SKIN not in {t.faction.lower() for t in e.main_textures}:
                bare.setdefault(name, []).append(u.type)
    return [Finding(
        "unit.merc_no_skin", "warn",
        _i18n.msg("eng.crashrules.merc_no_skin", "{model} has no `merc` skin, and {units} can be hired as mercenaries. Hired, its men are drawn without a texture, and M2EX can stop. Add a `merc` skin to the model.", model=name, units=", ".join(units[:4]) + (f" (+{len(units) - 4})" if len(units) > 4 else "")),
        file=MODELDB_REL, what=name, when="battle", name=name) for name, units in sorted(bare.items())]


@rule("unit.mixed_officers", "Officers on a unit with a `soldiers` block", "warn",
      "M2EX's builds of August 2026 stop at the start of the game on an officer line in a "
      "mixed unit; its later builds read them", "launch", "edit")
def _mixed_officers(mod) -> List[Finding]:
    return [Finding(
        "unit.mixed_officers", "warn",
        _i18n.msg("eng.crashrules.mixed_officers", "{unit} has a `soldiers` block and {n} officer line(s). M2EX builds of August 2026 stop at startup on that; later ones read it. Take the officers out if the mod has to run on an older build.", unit=u.type, n=len(u.officers)),
        file=EDU_REL, what=u.type, when="launch", name=u.type)
        for u in _units(mod) if u.soldier_tiers and u.officers]


@rule("unit.mixed_skeletons", "A `soldiers` block whose models move on different skeletons", "warn",
      "the block's `skeleton` line names the one model whose animations every man plays", "battle", "edit")
def _mixed_skeletons(mod) -> List[Finding]:
    from . import edu
    entries = _models(mod)

    def body(name: str) -> str:
        e = entries.get(name.lower())
        return e.animations[0].primary_skeleton.lower() if e is not None and e.animations else ""

    out = []
    for u in _units(mod):
        if not u.soldier_tiers or not any(s["level"] is None for s in edu.soldier_slots(u.raw)):
            continue                     # with no skeleton line each man plays his own
        lead = body(u.soldier_model)
        odd = [m for m in dict.fromkeys(u.upgrade_models) if lead and body(m) and body(m) != lead]
        if odd:
            out.append(Finding(
                "unit.mixed_skeletons", "warn",
                _i18n.msg("eng.crashrules.mixed_skeletons", "{unit}: every man plays {lead}'s animations ({skeleton}), and {models} is made for another skeleton, so it can move wrongly. Use models of one skeleton, or take the `skeleton` line out.", unit=u.type, lead=u.soldier_model, skeleton=lead, models=", ".join(odd[:4]) + (f" (+{len(odd) - 4})" if len(odd) > 4 else "")),
                file=EDU_REL, what=u.type, when="battle", name=u.type))
    return out


@rule("unit.same_card", "Different units with the same picture on their cards", "note",
      "measured: units in the same model share a card on purpose (a garrison copy), so only "
      "units that look different count", "campaign", "cards")
def _same_card(mod) -> List[Finding]:
    folders: Dict[str, Dict[str, Tuple[Path, int]]] = {}

    def folder(name: str) -> Dict[str, Tuple[Path, int]]:
        # one listing gives every name and size; asking per unit and faction
        # took 20 seconds on SSHIM
        if name not in folders:
            try:
                with os.scandir(Path(mod.data) / "ui" / "units" / name) as it:
                    folders[name] = {f.name.lower(): (Path(f.path), f.stat().st_size) for f in it if f.is_file()}
            except OSError:
                folders[name] = {}
        return folders[name]

    sizes: Dict[int, Dict[str, Tuple[Path, object]]] = {}
    for u in _units(mod):
        want = f"#{u.dictionary.lower()}.tga"
        hit = next((folder(d)[want] for d in u.card_dirs() if want in folder(d)), None)
        if hit:
            sizes.setdefault(hit[1], {}).setdefault(u.dictionary.lower(), (hit[0], u))
    same: Dict[bytes, list] = {}
    for rows in sizes.values():
        for path, u in (rows.values() if len(rows) > 1 else ()):
            same.setdefault(hashlib.md5(path.read_bytes()).digest(), []).append((path, u))
    out = []
    for rows in same.values():
        if len({(u.upgrade_models or [u.soldier_model])[0].lower() for _p, u in rows}) < 2:
            continue
        types = sorted(u.type for _p, u in rows)
        out.append(Finding(
            "unit.same_card", "note",
            _i18n.msg("eng.crashrules.same_card", "{units} have the same picture on their unit cards and look different in battle.", units=", ".join(types[:5]) + (f" (+{len(types) - 5})" if len(types) > 5 else "")),
            file=rows[0][0].relative_to(Path(mod.data)).as_posix(), what="|".join(types),
            when="campaign", name=types[0]))
    return out


#: the cards the recruitment panel shows, M2EX's too; the rest are out of reach
PANEL_CARDS = 33


@rule("town.recruits_past_panel", "A town that trains more units than the panel shows", "note",
      "the recruitment panel shows 33 cards. Counted on the buildings a town starts with, every "
      "condition but the faction and the hidden resources taken as met", "play", "campmap")
def _town_recruits(mod) -> List[Finding]:
    from . import buildings, campstrat, edbvocab
    cultures = mod.faction_cultures or {}
    if not cultures or not Path(mod.edb_path).is_file():
        return []
    edb = mod.edb
    levels = {b.name.lower(): (line, i) for line in edb.buildings for i, b in enumerate(line.blocks)}
    regions = {r["region"].lower(): {h.lower() for h in r["hidden_resources"]}
               for r in edbvocab.regions(mod, edb.hidden_resources)}

    # the same few clauses and levels, thousands of times over
    terms: Dict[str, list] = {}
    pools: Dict[int, list] = {}

    def met(clause: str, faction: str, hidden: set) -> bool:
        ok = None
        if clause not in terms:
            terms[clause] = buildings.parse_clause(clause or "")
        for c in terms[clause]:
            if c.kind == "factions":
                low = {v.strip().lower() for v in c.values}
                hit = bool(low & {"all", faction, cultures.get(faction, "")}) != c.negate
            elif c.kind == "hidden_resource":
                hit = ((c.values or [""])[0].lower() in hidden) != c.negate
            else:
                hit = True
            ok = hit if ok is None else (ok or hit) if c.join == "or" else (ok and hit)
        return ok is not False

    out = []
    for camp in campstrat.campaign_paths(mod):
        try:
            sf = campstrat.read_strat(mod, camp)
        except (OSError, ValueError):
            continue
        rel = campstrat.strat_path(mod, camp).relative_to(Path(mod.data)).as_posix()
        for fac in sf.of_kind("faction"):
            slot = (fac.name or "").lower()
            for town in sf.children_of(fac, "settlement"):
                region = str(town.get("region") or "")
                hidden = regions.get(region.lower(), set())
                units = set()
                for b in sf.children_of(town, "building"):
                    line, at = levels.get(str(b.get("level") or "").lower(), (None, 0))
                    blk = line.blocks[at] if line is not None else None
                    if blk is not None and met(blk.requires, slot, hidden):
                        if id(blk) not in pools:
                            pools[id(blk)] = [(p.unit.lower(), p.requires) for p in blk.recruits]
                        units |= {unit for unit, needs in pools[id(blk)] if met(needs, slot, hidden)}
                if len(units) > PANEL_CARDS:
                    out.append(Finding(
                        "town.recruits_past_panel", "note",
                        _i18n.msg("eng.crashrules.town_recruits", "{region} can train {n} different units with the buildings it starts {camp} with, and the recruitment panel shows {limit}.", region=region, n=len(units), camp=camp, limit=PANEL_CARDS),
                        file=rel, line=town.start + 1, what=f"{camp}|{region}", when="play", name=region))
    return out


@rule("sound.weapon_unlisted", "A gun, siege engine or beast the weapon sounds leave out", "warn",
      "a unit on no `unit` line of descr_sounds_weapons.txt plays the default sound. Measured: 22 "
      "on Divide and Conquer and 2 on SSHIM, each beside a listed unit with the same weapon", "battle", "rawtext")
def _weapon_unlisted(mod) -> List[Finding]:
    from . import weaponsounds
    return [Finding(
        "sound.weapon_unlisted", "warn",
        _i18n.msg("eng.crashrules.weapon_unlisted", "{unit} is on no `unit` line of {rel}, so its weapon plays the default sound. {like} has the same weapon and is on line {x}: add {unit}{qualifier} there.", unit=u.type, rel=weaponsounds.REL, like=p.like, x=p.line + 1, qualifier=p.qualifier),
        file=weaponsounds.REL, line=p.line + 1, what=u.type, when="battle", name=u.type)
        for u, p in (weaponsounds.missing(mod) if _units(mod) else ())]


def run(mod) -> Tuple[List[Tuple[Rule, Finding]], List[dict]]:
    """Every rule. A rule that raises is reported, never lost with the others."""
    found, failed = [], []
    for r in RULES:
        try:
            found += [(r, f) for f in r.fn(mod)]
        except Exception as e:                          # noqa: BLE001
            failed.append({"code": r.code, "error": f"{type(e).__name__}: {e}"})
    return found, failed
