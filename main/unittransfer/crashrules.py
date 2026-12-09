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

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Tuple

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


def run(mod) -> Tuple[List[Tuple[Rule, Finding]], List[dict]]:
    """Every rule. A rule that raises is reported, never lost with the others."""
    found, failed = [], []
    for r in RULES:
        try:
            found += [(r, f) for f in r.fn(mod)]
        except Exception as e:                          # noqa: BLE001
            failed.append({"code": r.code, "error": f"{type(e).__name__}: {e}"})
    return found, failed
