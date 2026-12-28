r"""Give units a testudo: a shield wall in front and a roof of shields behind.

The motion is made from each unit's own animations (:mod:`testudomotion`);
this decides how the formation is had in the game, and writes it. Any number
of units, one job in the Log and one Undo.

How it is had (``MODES``), by what the game it runs on can do
------------------------------------------------------------
``vanilla``
    Plain Medieval II. A unit that can form a spear wall (``phalanx``) plays
    the brace actions, by rank, so its Spear Wall becomes the testudo. There
    is no testudo button and no going back to an ordinary stance.
``eop_new``
    M2TWEOP. An ability of its own: the unit keeps a normal stance, and a
    second entry of the unit file, ``<type> Testudo``, is what a script puts
    it on while formed. Formed, it is a Spear Wall.
``eop_shield``
    The same, but formed it stands in its Shield Wall, so what it has against
    arrows is the Shield Walls' number and the mod's pikemen keep theirs. The
    second entry has the Spear Wall here too: the game takes the step by what
    a unit could do, and one that could do a Shield Wall marches with every
    shield held before it and no roof (seen on M2TWEOP, 2026-12-27).
``eop_wall``
    M2TWEOP. No second entry: the unit's Shield Wall is the testudo, and the
    script makes the copy it needs while the game runs.
``ex``
    An M2EX build with a testudo of its own (:func:`ex_engine` looks for
    one). Side shields, with a button of their own, are only to be had here.
    One that closes the ranks only while formed is told how close by a line of
    its own (``CLOSE_LINE``), and the unit keeps its own distances until then.

What it adds against arrows is the formation's in every engine: men copy
their armour, skill and shield as a battle loads, so raising those on an entry
later does nothing for men already on the field. Morale and the bonus against
cavalry are read from the entry all through a battle, so the second entry of
``eop_new`` and ``eop_shield`` can have its own (``RULES``).
"""
from __future__ import annotations

import json
import re
import struct
import time
from array import array
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import (animkit, animloose, animpack, animslot, casanim, config, edu as edu_mod, educeil, gamepack,
               luascan, mesh, meshwrite, modeldb, modflags, scriptcompat, skelslots, testudomotion as motion)
from . import i18n as _i18n

MODES = ("vanilla", "eop_new", "eop_shield", "eop_wall", "ex")
#: an ability of its own, with a second entry; and those that are a Shield Wall while formed
OWN, SHIELDS = ("eop_new", "eop_shield"), ("eop_shield", "eop_wall")
#: on the second entry of ``eop_shield``, for the script: it stays in the Shield Wall
STAYS = "testudo_shield"
BODIES = ("auto", "man", "dwarf")
SUFFIX = " Testudo"
USUAL_NAME = "Testudo"       # on the button, when none is typed in
ART = Path(__file__).parent / "data" / "testudo"
#: what a formation adds against missiles where it can be set, and the most it may
MISSILES = {"eop_new": {"phalanx_missiles": 4}, "eop_shield": {"shield_wall_missiles": 8}, "eop_wall": {"shield_wall_missiles": 8},
            "ex": {"sides_flank": 12, "sides_top": 9, "roof_flank": 4, "roof_top": 12}}
MOST = 63
#: what the game's own walls add against missiles, which is all they add; M2TWEOP's call that changes it for a whole mod;
#: the testudo's setting that does
WALLS = {"spear": (4, "setPhalanxMissileDefense", "phalanx_missiles"), "shield": (0, "setShieldWallMissileDefense", "shield_wall_missiles")}
#: what a mod's first testudo on M2TWEOP is offered against arrows; the game's own number, which every Spear Wall has, is 4
FIRST_ARROWS = 8
#: what else every testudo of a mod shares: the usual number, the least and the
#: most. The AI's use of it and how many seconds it holds on after the last
#: arrow, light fire and heavy, are the script's settings; the clone's are
#: added to the unit's own in its second entry; M2EX's are in battle_config.xml:
#: how many of a hundred a charge still kills, and points of defence in melee,
#: both only where the shields are
RULES = {"eop_new": {"ai_uses_it": (1, 0, 1), "hold_light": (30, 5, 600), "hold_heavy": (60, 5, 600),
                     "clone_morale": (0, 0, 20), "clone_cavalry": (0, 0, 20), "clone_fear_foot": (0, 0, 1), "clone_fear_horse": (0, 0, 1)},
         "ex": {"charge_deaths": (50, 0, 100), "melee_defence": (10, 0, 63)}}
RULES["eop_shield"] = RULES["eop_new"]
#: whom the men frighten while formed, as the unit file says it
FEARS = {"clone_fear_foot": "frighten_foot", "clone_fear_horse": "frighten_mounted"}
#: an engine with a testudo of its own reads these from battle_config.xml
EX_MARK = b"roof-only"
#: the words of the unit file that are all it takes on an M2EX that reads them: how many ranks of shields stand in front of
#: the roof, and whether the men at its sides may turn theirs outwards. M2TWEOP cannot make a testudo of a word, as each
#: unit needs moves of its own there: they mark the units the window is to finish
WORDS = ("testudo2", "testudo3", "testudoside")
OLD_WORDS = ("testudo", "testudo_wall")
#: the line for how close the men stand while formed, on an M2EX that closes the ranks only then; an older one stops at it
CLOSE_LINE = "testudo_spacing"

#: the action a clip is played for
SLOTS = {
    "kneeling_brace": "front_stand", "kneeling_brace_to_ready": "front_to_ready",
    "ready_to_kneeling_brace": "ready_to_front", "kneeling_brace_to_intermediate_brace": "front_to_roof",
    "intermediate_brace_to_kneeling_brace": "roof_to_front",
    "ready_brace": "cover_stand", "ready_brace_to_ready": "cover_to_ready", "ready_to_ready_brace": "ready_to_cover",
    "ready_brace_to_intermediate_brace": "cover_to_roof", "intermediate_brace_to_ready_brace": "roof_to_cover",
    "overhead_brace": "roof_stand_b", "overhead_brace_to_ready": "roof_b_to_ready",
    "ready_to_overhead_brace": "ready_to_roof_b", "overhead_brace_to_intermediate_brace": "roof_b_to_c",
    "intermediate_brace_to_overhead_brace": "roof_c_to_b",
    "intermediate_brace": "roof_stand_c", "stand_a_to_intermediate_brace": "stand_a_to_roof",
    "intermediate_brace_to_stand_a": "roof_to_stand_a", "intermediate_brace_to_ready": "roof_c_to_ready",
    "ready_to_intermediate_brace": "ready_to_roof_c",
    "intermediate_brace_advance": "roof_advance", "intermediate_brace_stand_to_advance": "roof_c_to_advance",
    "intermediate_brace_advance_to_stand": "roof_advance_to_stand", "intermediate_brace_combat_jog": "roof_jog",
    "intermediate_brace_stand_to_combat_jog": "roof_stand_to_jog",
    "intermediate_brace_combat_jog_to_stand": "roof_jog_to_stand",
    "intermediate_brace_advance_to_combat_jog": "roof_advance_to_jog",
    "intermediate_brace_combat_jog_to_advance": "roof_jog_to_advance",
    "intermediate_brace_advance_to_advance": "roof_advance_to_front_advance",
    "intermediate_brace_combat_jog_to_combat_jog": "roof_jog_to_combat_jog",
    "advance_to_intermediate_brace_advance": "front_advance_to_roof_advance",
    "combat_jog_to_intermediate_brace_combat_jog": "combat_jog_to_roof_jog",
    "advance": "front_advance", "ready_to_advance": "ready_to_advance", "advance_to_ready": "advance_to_ready",
    "advance_to_combat_jog": "advance_to_combat_jog", "combat_jog_to_advance": "combat_jog_to_advance",
}
for _w in ("forward", "back", "left", "right"):
    SLOTS.update({f"kneeling_brace_step_{_w}": f"front_step_{_w}", f"overhead_brace_step_{_w}": f"roof_b_step_{_w}",
                  f"intermediate_brace_step_{_w}": f"roof_c_step_{_w}"})
#: in a Shield Wall the second rank is given the overhead brace, which in a Spear Wall is the third's: his cover goes there
SHIELD_SLOTS = {"overhead_brace": "cover_stand", "overhead_brace_to_ready": "cover_to_ready", "ready_to_overhead_brace": "ready_to_cover",
                "overhead_brace_to_intermediate_brace": "cover_to_roof", "intermediate_brace_to_overhead_brace": "roof_to_cover"}
#: how far a turn turns him, in degrees
TURNS = {}
for _w, _s in (("cw", 1), ("ccw", -1)):
    for _a, _b, _g in (("kneeling_brace_turn_15_", "front_turn_15_", 15), ("overhead_brace_turn_15_", "roof_b_turn_15_", 15),
                       ("intermediate_brace_turn_45_", "roof_c_turn_45_", 45)):
        SLOTS[_a + _w], TURNS[_a + _w] = _b + _w, _s * _g
#: the men of one place in the block, on an engine that tells them apart
PLACE_SLOTS = {"ready_brace": "stand", "ready_to_ready_brace": "from_ready", "ready_brace_to_ready": "to_ready",
               "advance": "advance", "ready_to_advance": "set_off", "advance_to_ready": "halt"}


class TestudoError(ValueError):
    pass


# --------------------------------------------------------------- what is there
def ex_engine(mod) -> str:
    """The name of an M2EX beside this mod whose engine has a testudo, or ""."""
    return _ex(mod)[0]


def reads_words(mod) -> bool:
    return _ex(mod)[2]


def closes_ranks(mod) -> bool:
    """Whether the M2EX beside this mod reads :data:`CLOSE_LINE`."""
    return _ex(mod)[3]


def _ex_exes(mod) -> List[Path]:
    try:
        return [p for p in scriptcompat.game_root(mod).glob("*.exe") if "m2ex" in p.name.lower()]
    except OSError:
        return []


def _ex(mod) -> Tuple[str, List[str], bool, bool]:
    """:func:`ex_engine`, which of ``RULES`` it reads, and whether :data:`WORDS` and :data:`CLOSE_LINE`."""
    for p in sorted(_ex_exes(mod), key=lambda q: "testudo" not in q.name.lower()):
        try:
            blob = p.read_bytes()
        except OSError:
            continue
        if EX_MARK in blob:
            return p.name, [k for k in RULES["ex"] if k.replace("_", "-").encode() in blob], WORDS[-1].encode() in blob, CLOSE_LINE.encode() in blob
    return "", [], False, False


def plugin(mod) -> Optional[Path]:
    """The mod's own luaPluginScript.lua, which M2TWEOP starts with."""
    return next((p for p in luascan.eop_scripts(mod) if p.name.lower() == "luapluginscript.lua"), None)


def numbers_now(mod) -> Dict[str, Dict[str, int]]:
    """:data:`MISSILES` as this mod has them by now: one number serves every
    unit, so a second job starts from the first's and not from the usual."""
    out = {k: dict(v) for k, v in MISSILES.items()}
    main = plugin(mod)
    for p in (q for q in luascan.eop_scripts(mod) if q.name.lower() == "testudo_settings.lua") if main else ():
        for k, v in re.findall(r"(?m)^\s*(\w+_missiles)\s*=\s*(\d+)", p.read_text(encoding="utf-8", errors="replace")):
            for mode in OWN + ("eop_wall",):
                if k in out[mode]:
                    out[mode][k] = min(int(v), MOST)
    p = Path(mod.data) / "battle_config.xml"
    text = p.read_bytes().decode("latin-1") if p.is_file() else ""
    for tag, a in (("side-shields", "sides"), ("roof-only", "roof")):
        m = re.search(rf"<testudo>.*?<{tag}>\s*<flank>\s*(\d+)\s*</flank>\s*<top>\s*(\d+)", text, re.S)
        if m:
            out["ex"][a + "_flank"], out["ex"][a + "_top"] = (min(int(x), MOST) for x in m.groups())
    return out


def walls_now(mod) -> Dict[str, dict]:
    """What a Spear Wall and a Shield Wall give against missiles in this mod:
    {wall: {usual, now, where}}. ``where`` names the scripts that set it, "" for
    none; ``now`` is None where a script works it out. The testudo's own setting
    comes before all others: it is made as each battle starts."""
    out = {}
    scripts = [(p, luascan.strip_comments(p.read_text(encoding="utf-8", errors="replace"))) for p in luascan.eop_scripts(mod)
               if p.name.lower() not in ("testudo.lua", "luadocs.lua")] if plugin(mod) else []
    ways, own = used(mod), next((p for p in luascan.eop_scripts(mod) if p.name.lower() == "testudo.lua"), None)
    for wall, (usual, call, key) in WALLS.items():
        found = {}
        for p, text in scripts:
            for arg in re.findall(rf"(?<!function M2TWEOP)[.]\s*{call}\s*\(\s*([^()\n]*?)\s*\)", text):
                found[p.name] = int(arg) if arg.isdigit() else None
        if own and any(w in ways for w in (OWN if wall == "spear" else SHIELDS)):
            if wall == "shield":                             # what the script takes when it is told nothing
                found = {own.name: MISSILES["eop_shield"][key]}
            for p, text in scripts:
                m = re.search(rf"(?m)^\s*{key}\s*=\s*(\d+)", text) if p.name.lower() == "testudo_settings.lua" else None
                if m:
                    found = {p.name: int(m.group(1))}
        numbers = set(found.values())
        out[wall] = {"usual": usual, "now": usual if not found else numbers.pop() if len(numbers) == 1 else None, "where": ", ".join(sorted(found)[:3])}
    return out


def _config_now(mod) -> str:
    p = Path(mod.data) / "battle_config.xml"
    return p.read_bytes().decode("latin-1") if p.is_file() else ""


def _clones(mod) -> List[tuple]:
    """Each unit with a second entry for its testudo, and that entry."""
    by = {u.type: u for u in mod.edu.units}
    return [(u, by[u.type + SUFFIX]) for u in mod.edu.units if u.type + SUFFIX in by and _has(u)]


def used(mod) -> List[str]:
    """The ways the units of this mod have their testudo by now."""
    two = {u.type: "eop_shield" if STAYS in _attributes(c.raw) else "eop_new" for u, c in _clones(mod)}
    found = set()
    for u in mod.edu.units:
        has = {a.lower() for a in u.attributes}
        if "testudo_wall" in has:
            found.add("eop_wall")
        elif "testudo" in has:
            found.add(two.get(u.type, "ex"))
    return [m for m in MODES if m in found]


def _effects(raw: str) -> List[list]:
    """mount_effect as [kind, number], in its order."""
    return [[a.strip(), int(b.replace(" ", ""))] for a, b in re.findall(r"([^,+-]+?)\s*([+-]\s*\d+)", _field(raw, "mount_effect"))]


def _attributes(raw: str) -> List[str]:
    return [a.strip().lower() for a in _field(raw, "attributes").split(",") if a.strip()]


def _morale(raw: str) -> int:
    m = re.match(r"-?\d+", _field(raw, "stat_mental"))
    return int(m.group()) if m else 0


def rules_now(mod) -> Dict[str, Dict[str, dict]]:
    """:data:`RULES` as this mod has them by now, those of M2EX only where its
    engine reads them: {way: {name: {value, least, most}}}."""
    out = {way: {k: {"value": v, "least": a, "most": b} for k, (v, a, b) in rows.items()} for way, rows in RULES.items()}

    def put(way, k, v):
        row = out[way][k]
        row["value"] = max(row["least"], min(row["most"], int(v)))
    if plugin(mod):
        for p in (q for q in luascan.eop_scripts(mod) if q.name.lower() == "testudo_settings.lua"):
            for k, v in _lua_rules(p.read_text(encoding="utf-8", errors="replace")).items():
                put("eop_new", k, v)
    pairs = _clones(mod)
    if pairs:
        own, clone = (x.raw for x in pairs[0])
        put("eop_new", "clone_morale", _morale(clone) - _morale(own))
        put("eop_new", "clone_cavalry", dict(_effects(clone)).get("horse", 0) - dict(_effects(own)).get("horse", 0))
        for k, word in FEARS.items():
            put("eop_new", k, word in _attributes(clone) and word not in _attributes(own))
    out["eop_shield"] = {k: dict(row) for k, row in out["eop_new"].items()}
    reads = _ex(mod)[1]
    out["ex"] = {k: v for k, v in out["ex"].items() if k in reads}
    for k, v in _config_rules(_config_now(mod)).items():
        if k in out["ex"]:
            put("ex", k, v)
    return out


def _lua_rules(text: str) -> Dict[str, int]:
    return {k: {"true": 1, "false": 0}.get(v) if k == "ai_uses_it" else int(v)
            for k, v in re.findall(r"(?m)^\s*(ai_uses_it|hold_light|hold_heavy)\s*=\s*(true|false|\d+)", text)
            if (k == "ai_uses_it") == (not v.isdigit())}


def _config_rules(text: str) -> Dict[str, int]:
    m = re.search(r"<testudo>.*?</testudo>", text, re.S)
    return {k.replace("-", "_"): int(v) for k, v in re.findall(r"<(charge-deaths|melee-defence)>\s*(\d+)", m.group() if m else "")}


def _shield(unit) -> int:
    m = re.search(r"(?m)^\s*stat_pri_armour\s+([^;\r\n]*)", unit.raw)
    try:
        return int(m.group(1).split(",")[2]) if m else 0
    except (IndexError, ValueError):
        return 0


def _brace_ready(unit) -> str:
    """Why this unit cannot have a testudo, as far as the unit file says; ""
    when it may."""
    if (unit.category or "").lower() != "infantry":
        return _i18n.msg("eng.testudo.not_infantry", "not infantry")
    if unit.is_eop:
        return _i18n.msg("eng.testudo.eop_unit", "kept in an M2TWEOP unit file of its own")
    if unit.soldier_tiers:
        return _i18n.msg("eng.testudo.mixed_unit", "a mixed unit, with several models")
    if edu_mod._slot6(unit.stat_pri) != "melee":
        return _i18n.msg("eng.testudo.not_melee", "its first weapon is not for close combat")
    return "" if _shield(unit) > 0 else _i18n.msg("eng.testudo.no_shield", "carries no shield")


def now_of(unit) -> Optional[dict]:
    """The testudo a unit has by now: {ranks, sides}, or None. The older words
    say nothing of the ranks: two, but for one that goes by Iron Bulwark."""
    a = set(_attributes(unit.raw))
    if not (a & set(WORDS) or _has(unit)):
        return None
    return {"ranks": 3 if a & {"testudo3", "iron_bulwark"} else 2, "sides": "testudoside" in a or ("testudo" in a and not a & set(WORDS))}


def _has(unit) -> bool:
    return bool({"testudo", "testudo_wall"} & {a.lower() for a in unit.attributes}) or \
        (unit.soldier_model or "").lower().endswith("_testudo")


def overview(mod) -> dict:
    """What the window opens on: every unit and whether it can have one, and
    what this mod's game can do."""
    units = []
    taken = {u.type for u in mod.edu.units}
    try:
        models = mod.modeldb.by_name()
    except (OSError, ValueError):
        models = None
    ex, _reads, by_word, _closes = _ex(mod)
    try:
        words = mod.loc
    except (OSError, ValueError):
        words = {}
    for u in mod.edu.units:
        if u.type.endswith(SUFFIX) and u.type[:-len(SUFFIX)] in taken:
            continue
        why, a = _brace_ready(u), _attributes(u.raw)
        now = now_of(u) if _has(u) or by_word else None
        gone = next((m for m in [u.soldier_model] + list(u.armour_ug_models) if m and m.lower() not in models), "") if models and not why else ""
        if gone:
            why = _i18n.msg("eng.testudo.model_gone", "its model {model} is not in the mod", model=gone)
        said = words.get(u.dictionary)
        units.append({"type": u.type, "category": u.category, "class": u.class_type, "soldier": u.soldier_model,
                      "factions": u.ownership, "why": why, "has": now is not None, "now": now, "marked": 0 if now or not set(a) & set(WORDS) else 3 if "testudo3" in a else 2, "shield": _shield(u), "name": getattr(said, "name", "") or u.type})
    script, numbers, ways = plugin(mod), numbers_now(mod), used(mod)
    if "eop_new" not in ways and numbers["eop_new"] == MISSILES["eop_new"]:
        numbers["eop_new"] = {"phalanx_missiles": FIRST_ARROWS}
    walls = walls_now(mod)
    for way, wall in (("eop_new", "spear"), ("eop_shield", "shield"), ("eop_wall", "shield")):
        if way not in ways and walls[wall]["where"] and walls[wall]["now"] is not None:      # the modder's own number is where the first one starts
            numbers[way] = {WALLS[wall][2]: min(walls[wall]["now"], MOST)}
    packs = animpack.for_data(mod.data)
    try:
        facs = dict(mod.faction_names)
    except (OSError, ValueError):
        facs = {}
    return {"units": units, "game": "ex" if modflags.is_m2ex(mod) else "eop" if modflags.is_eop(mod) else "plain", "ex_engine": ex, "ex_words": by_word, "eop": script is not None, "packs": bool(packs and packs.anims and packs.skels), "last": last_job(mod), "faction_names": facs, "name_ex": name_ex(mod),
            "missiles": numbers, "walls": walls, "rules": rules_now(mod), "used": ways, "count": len(mod.edu.units), "most_units": educeil.MAX_UNITS}


def last_job(mod) -> Optional[dict]:
    """The newest job in the log that gave units of this mod a testudo or set
    its numbers, for the window's own Undo: {id, when, summary, changed}.
    ``changed`` names those of its files that are newer than the job: an Undo
    would lose what was done to them since."""
    root = Path(mod.root).resolve()
    for rec in reversed(config.load_log()):
        if not rec.get("applied") or rec.get("undone") or not str(rec.get("summary", "")).startswith("testudo ") \
                or Path(rec.get("dest_root", "")).resolve() != root:
            continue
        done, man = time.mktime(time.strptime(rec["when"], "%Y-%m-%d %H:%M:%S")), rec.get("manifest", {})
        files = [root / "data" / rel for rel in man.get("backed_up", []) + man.get("created", [])]
        files += [Path(p) for p, _b in man.get("outside_backed_up", [])] + [Path(p) for p in man.get("outside_created", [])]
        return {"id": rec["id"], "when": rec["when"], "summary": rec["summary"],
                "changed": list(dict.fromkeys(p.name for p in files if p.is_file() and p.stat().st_mtime > done + 5))}
    return None


# ------------------------------------------------------------------- one unit
def _as_new(mod, u):
    """A unit that has a testudo, or a word for one, as it was before it: its
    own models, where the mod still has them, and no such word. For another
    testudo in the place of the first."""
    if not (_has(u) or set(_attributes(u.raw)) & set(WORDS)):
        return u
    there = mod.modeldb.by_name()

    def old(model: str) -> str:
        m = re.match(r"(?i)(.+?)_testudo\d*$", model)
        return m.group(1) if m and m.group(1).lower() in there else model
    s = _numbers(_field(u.raw, "soldier"))
    raw = edu_mod.set_field(u.raw, "soldier", ", ".join([old(s[0])] + s[1:]))
    if u.armour_ug_models:
        raw = edu_mod.set_field(raw, "armour_ug_models", ", ".join(old(m) for m in u.armour_ug_models))
    return edu_mod._parse_block(edu_mod.set_field(raw, "attributes", ", ".join(
        a for a in (x.strip() for x in _field(raw, "attributes").split(",")) if a and a.lower() not in WORDS + OLD_WORDS)))


def _unit(mod, name: str, again: bool = False):
    """The unit; ``again``: it may have a testudo already, and gets another."""
    u = next((u for u in mod.edu.units if u.type == name), None)
    if u is None:
        raise TestudoError(_i18n.msg("eng.testudo.no_unit", "{mod} has no unit {name}", mod=mod.name, name=name))
    why = _i18n.msg("eng.testudo.has_already", "has a testudo already; undo that job in the Log to change it") if _has(u) and not again \
        else _brace_ready(u)
    if why:
        raise TestudoError(f"{name}: {why}")
    return _as_new(mod, u) if again else u


def _mesh_of(mod, rel: str) -> mesh.MeshFile:
    p = Path(mod.data) / rel
    blob = p.read_bytes() if p.is_file() else gamepack.read_bytes(rel, scriptcompat.game_root(mod))
    if blob is None:
        raise TestudoError(_i18n.msg("eng.testudo.no_mesh", "{rel} is not in the mod or the game", rel=rel))
    return mesh.read_mesh_bytes(blob, str(p), layout=True)


def _tall(packs, sk) -> float:
    c = motion.read_clip(packs, sk, "stand_a_idle")
    return float(c.root[0, 1]) if c is not None else 0.0


def _base_for(packs, own: str, body: str, long: bool) -> str:
    """The skeleton the testudo is made on: the unit's own, or when a man or a
    dwarf is asked for and it is not one, that body's with the same weapon."""
    if body == "auto":
        return own
    want = body == "dwarf"
    if (_tall(packs, animkit._base(packs, own)) < 0.85) == want:
        return own
    names = [e.name for e in packs.skels.entries]
    kinds = ("spear", "swordsman", "sword", "mace") if long else ("swordsman", "sword", "mace", "axe", "spear")
    for kind in kinds:
        for n in names:
            low = n.lower()
            if low == (f"mtw2_dwarf_{kind}" if want else f"mtw2_{kind}"):
                return n
    raise TestudoError(_i18n.msg("eng.testudo.no_body", "this mod's packs have no {body} skeleton to use",
                                 body=_i18n.msg("eng.testudo.dwarf", "dwarf") if want else _i18n.msg("eng.testudo.man", "human")))


class Made:
    """One unit's testudo, made and not written."""

    def __init__(self, mod, packs, unit, tiers: int, body: str, sides: bool):
        self.unit = unit
        self.entry = e = mod.modeldb.by_name().get((unit.soldier_model or "").lower())
        if e is None or not e.lods or not e.skeletons():
            raise TestudoError(_i18n.msg("eng.testudo.no_model", "{unit}: its model {model} is not in the modeldb",
                                         unit=unit.type, model=unit.soldier_model))
        self.own = e.skeletons()[0]
        # the soldier line's model moves the men, and the first of the armour
        # models is what they wear
        worn = mod.modeldb.by_name().get((unit.armour_ug_models or [""])[0].lower())
        self.worn = worn if worn is not None and worn.lods else e
        self.mesh = _mesh_of(mod, self.worn.lods[0][0].strip().replace("\\", "/"))
        try:
            first = animkit._base(packs, self.own)
            gear = motion.Gear(motion.Body(first), self.mesh)
            self.base = _base_for(packs, self.own, body, gear.long)
            sk = animkit._base(packs, self.base)
            self.maker = motion.Maker(packs, sk, self.mesh, tiers)
        except (motion.MotionError, animslot.SlotError) as exc:
            raise TestudoError(f"{unit.type}: {exc}") from None
        self.skeleton = sk
        self.clips = self.maker.clips()
        self.places = self.maker.sides(self.clips)
        self.sides = sides
        self.spacing = self.maker.spacing()


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "", name)[:24] or "unit"


def _free(name: str, taken) -> str:
    out, n = name, 2
    while out.lower() in taken:
        out, n = f"{name}{n}", n + 1
    return out


def _to_cas(clip: motion.Clip, table, source: str) -> casanim.Animation:
    nf = clip.frames
    a = casanim.Animation(source=source, version=3.2, length=(nf - 1) * 0.05,
                          key_times=array("f", [i * 0.05 for i in range(nf)]), layout=(2, True),
                          head=animloose._HEAD, tail=None)
    a.tracks.append(casanim.Track("Scene Root", -1, (0.0, 0.0, 0.0)))
    for b, (n, q, v) in enumerate(table[:motion.BONES]):
        t = casanim.Track(n, q + 1 if 0 <= q < b else 0, tuple(map(float, v)))
        t.rot = array("f", clip.rot[:, b].astype("f4").ravel().tolist())
        if b == 0:
            t.pos = array("f", (clip.root - np.array(v)).astype("f4").ravel().tolist())
        a.tracks.append(t)
    return a


def _reach(maker: motion.Maker, slot: animpack.Slot, clip: motion.Clip) -> None:
    """Where the weapon's point is while he stands so, which the engine
    measures a braced man's reach by."""
    g = maker.gear
    if not len(g.weapon):
        return
    v = g.skin(clip)[np.unique(g.weapon)]
    tip = v[v[:, 2].argmax()] - [0, clip.root[0, 1], 0]
    slot.impact = tuple(float(x) for x in tip)
    slot.delta_length = float(np.hypot(tip[0], tip[2]))
    slot.delta_angle = int(round(np.arctan2(tip[0], tip[2]) * 32768 / np.pi))
    slot.impact_frame = 0


def _skeletons(mod, packs, made: Made, name: str, places: List[str], wall: bool = False) -> Tuple[List[tuple], List[animkit.KitRow]]:
    """The unit's new skeletons, ``(name, base, bytes)``, and their rows."""
    sk = animkit._base(packs, made.base)
    table, scale = sk.bone_table(), sk.scale or 1.0
    pike = next((animkit._base(packs, e.name) for e in packs.skels.entries if e.name.lower() == "mtw2_pike"), None)
    ready = sk.slots[skelslots.slots_of("ready")[0]]
    rows: List[animkit.KitRow] = []
    written: Dict[str, str] = {}

    def put(where, action: str, clip_name: str, clip: motion.Clip, pattern: animpack.Slot, turned: float) -> None:
        nf = clip.frames
        rel = written.get(clip_name) or f"mods/{Path(mod.root).name}/data/animations/kit/{name}/{clip_name}.cas"
        n = animslot._retime(pattern, 0, 1.0, nf)
        n.path, n.delta_rot = rel, round(turned * 32768 / 180)
        if action in ("kneeling_brace", "ready_brace", "overhead_brace"):
            _reach(made.maker, n, clip)
        row = animkit.KitRow(slot=0, action=action, source=f"testudo, {clip_name}", new_path=rel,
                             reuse=clip_name in written, scale=scale)
        if not row.reuse:
            row.loose_anim = _to_cas(clip, table, rel)
            row.data = animloose.to_packed(row.loose_anim, sk.scale)
            written[clip_name] = rel
        for i in skelslots.slots_of(action):
            where.slots[i] = n
            row.slot = i
        rows.append(row)

    for action, clip in {**SLOTS, **(SHIELD_SLOTS if wall else {})}.items():
        slots = skelslots.slots_of(action)
        if not slots:
            continue
        old = sk.slots[slots[0]]
        pattern = old or (pike.slots[slots[0]] if pike else None) or ready
        if old is None and pattern.events:
            pattern = animslot._retime(pattern, 0, 1.0, 10 ** 6)
            pattern.events = []
        put(sk, action, clip, made.clips[clip], pattern, TURNS.get(action, 0))
    out = [(name, made.base, sk.to_bytes())]
    for place in places:
        one = animpack.PackedSkeleton(out[0][2], name)
        keep = {animkit.DEFAULT_SLOT}
        for action, end in PLACE_SLOTS.items():
            clip = made.places.get(f"{place}_{end}")
            if clip is not None:
                slot = skelslots.slots_of(action)[0]
                put(one, action, f"{place}_{end}", clip, one.slots[slot], 0)
                keep.update(skelslots.slots_of(action))
        for i in range(len(one.slots)):
            if i not in keep:
                one.slots[i] = None
        out.append((f"{name}_{place}", made.base, one.to_bytes()))
    return out, rows


def other_hand(m: mesh.MeshFile) -> bytes:
    """The model with a second shield and weapon, mirrored onto the other
    hands, for the men on the right side of the block: parts of their own,
    which the engine shows on those men in place of the first."""
    n = m.vertices
    pos, nor = np.array(m.positions).reshape(-1, 3), np.array(m.normals).reshape(-1, 3)
    uv, wt = np.array(m.uvs).reshape(-1, 2), np.array(m.weights).reshape(-1, 2)
    ids = np.frombuffer(m.bone_ids, np.uint8).reshape(-1, 4).copy()
    low = [b.lower() for b in m.bones]

    def swap(i: int) -> int:
        if i >= len(low):
            return i
        if "shield" in low[i] or "weapon" in low[i]:
            want = "bone_rhand" if "shield" in low[i] else "bone_lhand"
        else:
            s = low[i][5:]
            want = "bone_" + {"l": "r", "r": "l"}.get(s[:1], s[:1]) + s[1:]
        return low.index(want) if want in low else i
    table = np.array([swap(i) for i in range(256)], np.uint8)
    shields = [g for g in m.groups if re.match(r"shield(0|_straps)?$", g.name, re.I)]
    weapons = [g for g in m.groups if g.name.lower() == "primaryactive0"]
    if not any("strap" not in g.name.lower() for g in shields) or not weapons:
        raise TestudoError(_i18n.msg("eng.testudo.no_mirror", "its model has no shield0 and primaryactive0 parts to mirror"))
    straps = [g for g in shields if "strap" in g.name.lower()]
    shields = [g for g in shields if g not in straps]
    for g in shields:                       # the engine shows a shield by the name Shield0, straps and all
        g.name = "Shield0" if g.name.lower() == "shield" else g.name
        g.indices = array("H", list(g.indices) + [i for s in straps for i in s.indices])
    m.groups = [g for g in m.groups if g not in straps]
    extra, new = [], []
    for name, groups in (("ShieldMirrored0", shields), ("PrimaryMirrored0", weapons)):
        for g in groups:
            v, inv = np.unique(np.array(g.indices), return_inverse=True)
            q = ids[v].copy()
            q[:, 1:3] = table[q[:, 1:3]]
            extra.append((pos[v] * [-1, 1, 1], nor[v] * [-1, 1, 1], uv[v], wt[v], q))
            new.append(mesh.MeshGroup(name=name, texture_group=g.texture_group, flag=g.flag,
                                      indices=array("H", (inv.reshape(-1, 3)[:, [0, 2, 1]] + n).ravel().tolist())
                                      if n + len(v) < 65536 else array("H")))
            n += len(v)
    if n >= 65536:
        raise TestudoError(_i18n.msg("eng.testudo.too_many_points", "its model is too detailed for a second shield"))
    m.groups += new
    for p, o, u, w, q in extra:
        m.positions.extend(p.ravel().tolist())
        m.normals.extend(o.ravel().tolist())
        m.uvs.extend(u.ravel().tolist())
        m.weights.extend(w.ravel().tolist())
    m.bone_ids = ids.tobytes() + b"".join(q.tobytes() for *_r, q in extra)
    return meshwrite.write_mesh(m)


# ------------------------------------------------------------------ the files
def _numbers(line: str) -> List[str]:
    return [v.strip() for v in line.split(",")]


def _field(raw: str, key: str) -> str:
    m = re.search(rf"(?m)^[ \t]*{key}[ \t]+([^;\r\n]*)", raw)
    return m.group(1).strip() if m else ""


def _apart(unit) -> List[str]:
    """How far apart his men stand until they form: as the unit file has it. One
    given a testudo when that closed his ranks for good gets half the loose
    ones, as nearly every unit has it, and a metre at least."""
    f = _numbers(_field(unit.raw, "formation"))
    if _has(unit) and 0 < float(f[1]) <= 0.62 and not _field(unit.raw, CLOSE_LINE):
        return [f"{min(float(x), max(1, float(x) / 2)):g}" for x in f[2:4]]
    return f[:2]


def _entry_for(unit, mode: str, names: Dict[str, str], spacing: Tuple[float, float], closes: bool = False) -> Tuple[str, List[str], str]:
    """The unit's entry changed, what is lost by it, and its second entry
    (:data:`OWN`), or "". ``closes``: M2EX, and :func:`closes_ranks`."""
    raw, notes = edu_mod.remove_field(unit.raw, CLOSE_LINE), []
    nl = "\r\n" if "\r\n" in raw else "\n"
    s = _numbers(_field(raw, "soldier"))
    s[0] = names[s[0].lower()]
    s += ["0", "1", "0.4"][len(s) - 2:] if len(s) < 5 else []
    # the game lets no two men stand closer than twice this and 0.2, side by
    # side or front to back: wider, he would open the roof again
    room = int((min(spacing) - 0.2) / 2 * 100 + 1e-6) / 100
    s[4] = f"{min(float(s[4] or 0.4), 0.21, room):g}"
    raw = edu_mod.set_field(raw, "soldier", ", ".join(s))
    if unit.armour_ug_models:
        raw = edu_mod.set_field(raw, "armour_ug_models", ", ".join(names[m.lower()] for m in unit.armour_ug_models))
    f = _numbers(_field(raw, "formation"))
    special = [x for x in f[5:] if x.lower() not in educeil.FORMATION_BASE]
    if special:
        notes.append(_i18n.msg("eng.testudo.replaces", "{unit}: takes the place of its {formation}", unit=unit.type,
                               formation=", ".join(special).replace("_", " ")))
    wall = mode in OWN + SHIELDS
    tail = f[2:4] + [str(max(4, int(float(f[4])))), "square"]
    tight = [f"{spacing[0]:g}", f"{spacing[1]:g}"]
    apart = _apart(unit)                # his own, until he is formed: a Shield Wall has its own ranks, 0.6 apart
    raw = edu_mod.set_field(raw, "formation", ", ".join((apart if wall or closes else tight) + tail + ["shield_wall" if wall else "phalanx"]))
    if closes:
        raw = edu_mod.add_field(raw, CLOSE_LINE, ", ".join(tight))
    second = ""
    if mode in OWN:
        second = edu_mod.add_attribute(raw, "no_custom")
        second = re.sub(r"(?m)^(type[ \t]+)[^;\r\n]*?([ \t]*(?:;[^\r\n]*)?)(\r?)$",
                        lambda m: m.group(1) + unit.type + SUFFIX + m.group(2) + m.group(3), second, count=1)
        # leaving the Shield Wall he takes this entry's ranks, so only one that is formed as a Spear Wall is written with close ones
        second = edu_mod.set_field(second, "formation", ", ".join((tight if mode == "eop_new" else apart) + tail + ["phalanx"]))
        if mode == "eop_shield":
            second = edu_mod.add_attribute(second, STAYS)
        second = edu_mod.set_field(second, "ownership", "slave")
        second = re.sub(r"(?m)^(era [012][ \t]+)[^\r\n]*", r"\1slave", second)
        second = second[re.search(r"(?m)^type[ \t]", second).start():].rstrip("\r\n") + nl
        second = f"{nl}{nl}; {unit.type} while in testudo: the testudo script puts them on it. Not recruited, not in custom battles.{nl}" + second
    if mode != "vanilla":
        raw = edu_mod.add_attribute(raw, "testudo_wall" if mode == "eop_wall" else "testudo")
    return raw, notes, second


def _clone_stats(clone: str, own: str, more: Dict[str, int]) -> str:
    """The second entry with the unit's own morale, bonus against cavalry and
    fears, and this much more. From the unit's own each time, so nothing piles up."""
    morale, cavalry = more["clone_morale"], more["clone_cavalry"]
    has, his = [a.strip() for a in _field(clone, "attributes").split(",") if a.strip()], _attributes(own)
    want = [a for a in has if a.lower() not in FEARS.values() or a.lower() in his] + [w for k, w in FEARS.items() if more[k] and w not in his]
    if want != has:
        clone = edu_mod.set_field(clone, "attributes", ", ".join(want))
    mental = _field(own, "stat_mental")
    if mental:
        clone = edu_mod.set_field(clone, "stat_mental", re.sub(r"^-?\d+", str(min(MOST, _morale(own) + morale)), mental))
    rows = _effects(own)
    if cavalry:
        rows = [[k, v + cavalry] for k, v in rows]
        rows += [[k, cavalry] for k in ("horse", "camel", "elephant") if k not in [r[0] for r in rows]][:max(0, 3 - len(rows))]
    if not rows:
        return edu_mod.remove_field(clone, "mount_effect") if _field(clone, "mount_effect") else clone
    words = ", ".join(f"{k} {v:+d}" for k, v in rows)
    if _field(clone, "mount_effect"):
        return edu_mod.set_field(clone, "mount_effect", words)
    return edu_mod.set_field_before(clone, "mount_effect", words, ("attributes",))


def _clone_more(opt: dict, now: Dict[str, dict]) -> Dict[str, int]:
    """What the second entries are to have more than the unit: as asked, else as the mod has it."""
    return {k: opt["rules"].get(k, row["value"]) for k, row in now.items() if k.startswith("clone_")}


def _shared_clones(mod, units: List[str], opt: dict) -> Dict[str, str]:
    """The second entries of the units that have one already, but for ``units``,
    with what every testudo of the mod shares: {entry: its block}, those that change."""
    if opt["how"] not in OWN:
        return {}
    more = _clone_more(opt, rules_now(mod)[opt["how"]])
    new = {c.type: (_clone_stats(c.raw, u.raw, more), c.raw) for u, c in _clones(mod) if u.type not in units}
    return {name: block for name, (block, was) in new.items() if block != was}


def _settings_lua(old: str, names: Dict[str, str], numbers: Dict[str, int], rules: Optional[Dict[str, int]] = None) -> str:
    """testudo_settings.lua with these units and numbers added to what it had."""
    have = {a.replace('\\"', '"'): b.replace('\\"', '"')
            for a, b in re.findall(r'\["((?:[^"\\]|\\.)*)"\]\s*=\s*"((?:[^"\\]|\\.)*)"', old)}
    have.update(names)
    n = {k: int(v) for k, v in re.findall(r"(?m)^\s*(\w+_missiles)\s*=\s*(\d+)", old)}
    n.update({k: v for k, v in numbers.items() if k.endswith("_missiles")})
    r = {**_lua_rules(old), **{k: v for k, v in (rules or {}).items() if k in ("ai_uses_it", "hold_light", "hold_heavy")}}
    ai = [f"    ai_uses_it = {'true' if r['ai_uses_it'] else 'false'},"] if "ai_uses_it" in r else []
    hold = [f"    {k} = {r[k]}," for k in ("hold_light", "hold_heavy") if k in r]

    def q(t: str) -> str:
        return '"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return "\n".join(
        ["-- What the testudo script lets you set. Written by the Medieval 2 GUI Toolkit; change it by hand as you like.",
         "return {",
         "    -- added against missiles, for every unit in that formation, not the testudo's alone",
         *[f"    {k} = {v}," for k, v in sorted(n.items())],
         *(["    -- the AI forms it when it is shot at", *ai] if ai else []),
         *(["    -- seconds the AI holds it after the last arrow: one unit shooting, and three or more", *hold] if hold else []),
         "    -- what the button calls it, by unit",
         "    names = {", *[f"        [{q(a)}] = {q(b)}," for a, b in sorted(have.items())], "    },", "}", ""])


def _script(mod, mode: str, names: Dict[str, str], numbers: Dict[str, int], notes: List[str],
            rules: Optional[Dict[str, int]] = None) -> List[Tuple[Path, bytes]]:
    """The script, its settings and pictures, and the line that starts it."""
    main = plugin(mod)
    if main is None:
        if mode == "ex":
            notes.append(_i18n.msg("eng.testudo.no_pictures", "the mod has no luaPluginScript.lua, so the testudo's buttons wear the game's own pictures"))
            return []
        raise TestudoError(_i18n.msg("eng.testudo.no_plugin", "the mod has no luaPluginScript.lua for M2TWEOP to run the testudo from"))
    text = main.read_bytes().decode("utf-8", "surrogateescape")
    nl = "\r\n" if "\r\n" in text else "\n"
    # a testudo script the plugin starts already is brought up to date where it is
    m = re.search(r"""require\s*\(?\s*["']([^"']*testudo)["']""", luascan.strip_comments(text))
    module = m.group(1).replace(".", "/") if m else "testudo/testudo"
    here = main.parent / (module + ".lua")
    out: List[Tuple[Path, bytes]] = []
    body = (ART / ("testudo_m2ex.lua" if mode == "ex" else "testudo.lua")).read_bytes()
    if here.is_file():
        is_ex = b'"toggle_fire_at_will"' in here.read_bytes()
        others = [u.type for u in mod.edu.units if _has(u)]
        if is_ex != (mode == "ex") and others:
            raise TestudoError(_i18n.msg("eng.testudo.two_engines", "{units} already have a testudo for the other engine; one mod folder can serve only one of the two",
                                         units=", ".join(others[:4])))
    out.append((here, body))
    if mode != "ex":
        at = here.with_name(here.stem + "_settings.lua")
        old = at.read_text(encoding="utf-8") if at.is_file() else ""
        out.append((at, _settings_lua(old, names, numbers, rules).encode("utf-8")))
    images = main.parent.parent / "images" if main.parent.name.lower() == "eopscripts" else None
    if images is None:
        images = Path(mod.root) / "eopData" / "images"
    for n in ("testudo_on", "testudo_off") + (("sides_on", "sides_off") if mode == "ex" else ()):
        out.append((images / f"{n}.png", (ART / f"{n}.png").read_bytes()))
    if not m:
        text = text.rstrip() + f'{nl}{nl}-- the testudo: last, as it adds to the functions above{nl}require("{module}"){nl}'
        out.append((main, text.encode("utf-8", "surrogateescape")))
    return out


def _ex_config(mod, numbers: Dict[str, int], rules: Dict[str, int]) -> Tuple[str, bytes]:
    """battle_config.xml with the testudo's numbers. Those of ``RULES`` not
    given stay as the file has them; one the engine does not read is not added."""
    data, rel = Path(mod.data), "battle_config.xml"
    p = data / rel
    blob = p.read_bytes() if p.is_file() else gamepack.read_bytes(rel, scriptcompat.game_root(mod))
    if blob is None or b"</combat-balancing>" not in blob:
        raise TestudoError(_i18n.msg("eng.testudo.no_battle_config", "no battle_config.xml with a combat-balancing part to put the numbers in"))
    text = blob.decode("latin-1")
    nl = "\r\n" if "\r\n" in text else "\n"
    reads = _ex(mod)[1]
    more = {**_config_rules(text), **{k: v for k, v in rules.items() if k in reads}}
    text = re.sub(r"[ \t]*<!-- the testudo's own defence.*?-->\s*?\n(?=\s*<testudo>)", "", text, flags=re.S)
    text = re.sub(r"[ \t]*<testudo>.*?</testudo>[ \t]*\r?\n", "", text, flags=re.S)
    rows = ["        <!-- the testudo's own defence against missiles; each point is worth one of armour.",
            "             flank: from the left or the right; top: everything else -->", "        <testudo>"]
    for tag, a in (("side-shields", "sides"), ("roof-only", "roof")):
        rows += [f"            <{tag}>", f"                <flank>{numbers[a + '_flank']}</flank>",
                 f"                <top>{numbers[a + '_top']}</top>", f"            </{tag}>"]
    if "charge_deaths" in more:
        rows += ["            <!-- of a hundred men a charge would kill, how many it kills where the shields are: in front, and at the",
                 "                 sides with side shields. 100: no protection -->",
                 f"            <charge-deaths>{more['charge_deaths']}</charge-deaths>"]
    if "melee_defence" in more:
        rows += ["            <!-- points of defence in melee on the same sides, on no unit card. 0: none -->",
                 f"            <melee-defence>{more['melee_defence']}</melee-defence>"]
    rows.append("        </testudo>")
    i = text.rindex("</combat-balancing>")
    i = text.rfind("\n", 0, i) + 1
    return rel, (text[:i] + nl.join(rows) + nl + text[i:]).encode("latin-1")


def _ex_files(mod, numbers: Dict[str, int], rules: Dict[str, int], name: str, notes: List[str]) -> List[Tuple[str, bytes]]:
    """battle_config.xml with the testudo's numbers, battle.txt with its words."""
    out = [_ex_config(mod, numbers, rules)]
    p = Path(mod.data) / "text" / "battle.txt"
    if p.is_file():
        t = p.read_bytes().decode("utf-16")
        nl = "\r\n" if "\r\n" in t else "\n"
        lines = (("BMT_TURTLE", f"Special Ability: {name}"), ("BMT_TURTLE_OFF", f"Disable Special Ability: Leave the {name}"))
        for key, value in lines:
            t, n = re.subn(rf"(?m)^\{{{key}\}}[^\r\n]*", lambda _m: f"{{{key}}}{value}", t)
            if not n:
                t = t.rstrip("\r\n") + f"{nl}{{{key}}}{value}{nl}"
        out.append(("text/battle.txt", b"\xff\xfe" + t.lstrip("\ufeff").encode("utf-16-le")))
        out += _compiled(p, t)
    else:
        notes.append(_i18n.msg("eng.testudo.no_battle_txt", "the mod has no text/battle.txt, so the button has the engine's own words"))
    return out


def _compiled(txt: Path, text: str) -> List[Tuple[str, bytes]]:
    """battle.txt.strings.bin again from the new text, where the mod has one:
    the game reads that and not the text."""
    from . import stringsbin
    p = txt.with_name(txt.name + ".strings.bin")
    if not p.is_file():
        return []
    sb = stringsbin.read(p)
    for key in ("BMT_TURTLE", "BMT_TURTLE_OFF"):
        m = re.search(rf"(?m)^\{{{key}\}}([^\r\n]*)", text)
        sb.set(key, m.group(1))
    return [("text/" + p.name, stringsbin.encode(sb))]


# ------------------------------------------------------------------- the plan
def options_of(body: dict) -> dict:
    """The window's choices, checked."""
    mode = str(body.get("how") or "vanilla")
    if mode not in MODES:
        raise TestudoError(_i18n.msg("eng.testudo.no_mode", "{mode}: not a way to have a testudo", mode=mode))
    tiers = 3 if str(body.get("tiers")) == "3" else 2
    skeleton = str(body.get("body") or "auto")
    skeleton = skeleton if skeleton in BODIES else "auto"
    numbers = dict(MISSILES.get(mode, {}))
    given = body.get("missiles") if isinstance(body.get("missiles"), dict) else {}
    # a mod can have both walls in use, and each number is the mod's: the other wall's goes along when given
    for k in [*numbers, *(w[2] for w in WALLS.values() if mode in OWN + SHIELDS and w[2] not in numbers)]:
        if given.get(k) in (None, ""):
            continue
        try:
            v = int(given[k])
        except (TypeError, ValueError):
            v = -1
        if not 0 <= v <= MOST:
            raise TestudoError(_i18n.msg("eng.testudo.bad_number", "what it adds against arrows is a whole number from 0 to {most}", most=MOST))
        numbers[k] = v
    rules, asked = {}, body.get("rules") if isinstance(body.get("rules"), dict) else {}
    for k, (_usual, least, most) in RULES.get(mode, {}).items():
        if asked.get(k) in (None, ""):
            continue
        try:
            v = int(asked[k])
        except (TypeError, ValueError):
            v = least - 1
        if not least <= v <= most:
            raise TestudoError(_i18n.msg("eng.testudo.bad_rule", "{name}: a whole number from {least} to {most}", name=k.replace("_", " "), least=least, most=most))
        rules[k] = v
    ranks, names = (body.get(k) if isinstance(body.get(k), dict) else {} for k in ("ranks", "names"))

    def plain(name) -> str:
        return " ".join(re.sub(r"[{}\[\]\"\\]", " ", str(name or "")).split())[:40]
    return {"how": mode, "tiers": tiers, "body": skeleton, "sides": bool(body.get("sides")) and mode == "ex",
            "missiles": numbers, "given": {k: v for k, v in numbers.items() if given.get(k) not in (None, "")}, "rules": rules, "name": plain(body.get("name")),
            "ranks": {str(u): 3 if str(n) == "3" else 2 for u, n in ranks.items()}, "names": {str(u): plain(n) for u, n in names.items()}}


def shape_of(opt: dict, unit: str) -> Tuple[int, str]:
    """How many tiers of shields this unit's has, and its name on the button."""
    return opt["ranks"].get(unit, opt["tiers"]), opt["names"].get(unit) or opt["name"] or USUAL_NAME


def name_ex(mod) -> str:
    """What the button says on M2EX, which has one name for every testudo of the mod."""
    p = Path(mod.data) / "text" / "battle.txt"
    m = re.search(r"(?m)^\{BMT_TURTLE\}Special Ability: ([^\r\n]+)", p.read_bytes().decode("utf-16", "replace")) if p.is_file() else None
    return m.group(1).strip() if m else USUAL_NAME


def headline(mod, units: List[str], how: str) -> str:
    """What the log says of the job; :func:`last_job` finds it by its start."""
    return f"testudo in {mod.name} for {', '.join(units[:4])}{f' and {len(units) - 4} more' if len(units) > 4 else ''} ({how})"


def plan(mod, units: List[str], opt: dict) -> animkit.KitPlan:
    """Everything one job writes for ``units``. Writes nothing."""
    units = list(dict.fromkeys(units))
    if not units:
        raise TestudoError(_i18n.msg("eng.testudo.pick_units", "pick at least one unit"))
    mode = opt["how"]
    if mode == "ex" and not ex_engine(mod):
        raise TestudoError(_i18n.msg("eng.testudo.needs_ex", "this game folder has no M2EX build with a testudo of its own; the ordinary M2EX.exe does not have one"))
    if mode in OWN + SHIELDS and plugin(mod) is None:
        raise TestudoError(_i18n.msg("eng.testudo.no_plugin", "the mod has no luaPluginScript.lua for M2TWEOP to run the testudo from"))
    picked = [_unit(mod, n, mode != "ex") for n in units]
    gone = {n + SUFFIX for n in units}                       # the second entries of an earlier one
    packs = animslot._own(mod.data)
    db = mod.modeldb
    by_name = db.by_name()
    names_taken = set(by_name)
    skels_taken = {e.name.lower() for e in packs.skels.entries} | set(casanim.skeleton_types(mod.data))
    p = animkit.KitPlan(mod=mod)
    new_entries, blocks, seconds, skeletons = [], {}, [], []
    now = rules_now(mod)[mode] if mode in OWN else {}
    closes = mode == "ex" and closes_ranks(mod)
    for u in picked:
        made = Made(mod, packs, u, shape_of(opt, u.type)[0], opt["body"], opt["sides"])
        name = _free(f"MTW2_Testudo_{_slug(u.type)}", skels_taken)
        skels_taken.add(name.lower())
        places = (["left", "right"] if opt["sides"] else []) + ["rear", "second"] if mode == "ex" else []
        got, rows = _skeletons(mod, packs, made, name, places, mode in SHIELDS)
        skeletons += got
        p.rows += rows
        renamed: Dict[str, str] = {}
        for model in dict.fromkeys([u.soldier_model] + list(u.armour_ug_models)):
            e = by_name.get(model.lower())
            if e is None:
                raise TestudoError(_i18n.msg("eng.testudo.no_model", "{unit}: its model {model} is not in the modeldb", unit=u.type, model=model))
            new = _free(f"{e.name}_testudo", names_taken)
            names_taken.add(new.lower())
            renamed[model.lower()] = new
            raw = modeldb.rename_skeletons(modeldb.rename_entry_raw(e.raw, new), {(e.skeletons() or [made.own])[0]: name},
                                           pad=e.first_entry_pad)
            if opt["sides"]:
                rel = e.lods[0][0].strip()
                try:
                    blob = other_hand(_mesh_of(mod, rel.replace("\\", "/")))
                except (TestudoError, mesh.MeshError, ValueError) as exc:
                    raise TestudoError(f"{u.type}: {exc}") from None
                to = re.sub(r"(?i)(_lod0)?\.mesh$", "", rel) + f"_{new.lower()}_lod0.mesh"
                raw = modeldb.rewrite_entry_paths(raw, {rel: to}, pad=e.first_entry_pad)
                p.extra_files.append((to.replace("\\", "/"), blob))
            new_entries.append(modeldb.parse_entry_text(raw))
        block, notes, second = _entry_for(u, mode, renamed, made.spacing, closes)
        if second:
            second = _clone_stats(second, block, _clone_more(opt, now))
        if mode != "ex":                                     # how many ranks, for whoever reads the unit file next
            block = edu_mod.add_attribute(block, f"testudo{shape_of(opt, u.type)[0]}")
        blocks[u.type] = block
        if second:
            seconds.append(second)
        p.notes += notes
        if made.base != made.own:
            p.notes.append(_i18n.msg("eng.testudo.other_body", "{unit}: on {base}'s bones in place of {own}'s", unit=u.type, base=made.base, own=made.own))
    blocks.update(_shared_clones(mod, units, opt))
    count = sum(u.type not in gone for u in mod.edu.units) + len(seconds)
    if len(mod.edu.units) <= educeil.MAX_UNITS < count:
        p.notes.append(_i18n.msg("eng.testudo.too_many_units", "the unit file will have {n} units, over the {most} plain Medieval II reads; M2TWEOP and M2EX take more", n=count, most=educeil.MAX_UNITS))
    p.name, p.base, p.skeleton_bytes = skeletons[0]
    p.others = [(n, b, x) for n, b, x in skeletons[1:]]
    p.stamp = animpack._stamp(packs.dir)
    text = mod.edu.preamble + "".join(blocks.get(u.type, u.raw) for u in mod.edu.units if not u.is_eop and u.type not in gone)
    if seconds:
        nl = "\r\n" if "\r\n" in text else "\n"
        text = text.rstrip("\r\n") + nl + "".join(seconds)
    p.extra_files.insert(0, ("export_descr_unit.txt", _edu_bytes(mod, text)))
    was = list(db.entries)
    try:
        db.entries = was + new_entries
        p.modeldb_text = db.to_text()
    finally:
        db.entries = was
    p.entry = new_entries[0].name
    if mode == "ex":
        p.extra_files += _ex_files(mod, opt["missiles"], opt["rules"], opt["name"] or name_ex(mod), p.notes)
    if mode != "vanilla":
        p.outside += _script(mod, mode, {u.type: shape_of(opt, u.type)[1] for u in picked}, opt["missiles"], p.notes, opt["rules"])
    how = {"vanilla": "in place of Spear Wall", "eop_new": "an ability of its own, M2TWEOP", "eop_shield": "an ability of its own, a Shield Wall while formed, M2TWEOP",
           "eop_wall": "in place of Shield Wall, M2TWEOP", "ex": "M2EX's own" + (", with side shields" if opt["sides"] else "")}[mode]
    p.headline = headline(mod, units, how)
    return p


def assign(mod, picks: Dict[str, dict], opt: dict) -> scriptcompat.Plan:
    """M2EX, an engine that reads :data:`WORDS`: they are all it takes, so this
    writes them, what the formation is worth and its name, and no animation.
    ``picks``: {unit: {ranks: 2, 3 or 0 to take it away, sides}}."""
    if not _ex(mod)[2]:
        raise TestudoError(_i18n.msg("eng.testudo.no_words", "the M2EX in this game folder does not read testudo2, testudo3 and testudoside"))
    by, new = {u.type: u for u in mod.edu.units}, {}
    closes = closes_ranks(mod)
    for name, pick in picks.items():
        u, ranks = by.get(name), pick.get("ranks")
        if u is None:
            raise TestudoError(_i18n.msg("eng.testudo.no_unit", "{mod} has no unit {name}", mod=mod.name, name=name))
        why = _brace_ready(u) if ranks else ""
        if why:
            raise TestudoError(f"{name}: {why}")
        raw, was = u.raw, [a.strip() for a in _field(u.raw, "attributes").split(",") if a.strip()]
        keep = [a for a in was if a.lower() not in WORDS + OLD_WORDS]
        raw = edu_mod.set_field(raw, "attributes", ", ".join(keep + ([f"testudo{ranks}"] + (["testudoside"] if pick.get("sides") else []) if ranks else [])))
        if "testudo" in (a.lower() for a in was):       # the older word needed the Spear Wall beside it, these do not
            f = [x for x in _numbers(_field(raw, "formation")) if x.lower() != "phalanx"]
            raw = edu_mod.set_field(raw, "formation", ", ".join(f))
        new[name] = _ranks(raw, u, bool(ranks), closes)
    if not new:
        raise TestudoError(_i18n.msg("eng.testudo.pick_units", "pick at least one unit"))
    p = scriptcompat.Plan(mod)

    def put(path, blob):
        if p.stored(path) != blob:
            p.binary(path, blob)
    if any(new[n] != by[n].raw for n in new):
        put(Path(mod.edu_path), _edu_bytes(mod, mod.edu.preamble + "".join(new.get(u.type, u.raw) for u in mod.edu.units if not u.is_eop)))
    for rel, blob in _ex_files(mod, {**numbers_now(mod)["ex"], **opt["given"]}, opt["rules"], opt["name"] or name_ex(mod), p.notes):
        put(Path(mod.data) / rel, blob)
    for path, blob in _script(mod, "ex", {}, {}, p.notes):
        put(path, blob)
    return p


def _ranks(raw: str, unit, formed: bool, closes: bool) -> str:
    """``raw`` with the distances of a ``unit`` whose close ones the file holds,
    from :data:`CLOSE_LINE` or an older testudo: beside his own where the engine
    tells the two apart, in their place where it does not, and gone with the
    testudo. One with none stays as he is: the engine has its own for him."""
    f, own, line = _numbers(_field(raw, "formation")), _apart(unit), _field(unit.raw, CLOSE_LINE)
    close = _numbers(line) if line else f[:2]
    if not line and own == close:
        return raw
    if not (formed and closes):
        raw = edu_mod.remove_field(raw, CLOSE_LINE)
    elif not line:
        raw = edu_mod.add_field(raw, CLOSE_LINE, ", ".join(close))
    want = close if formed and not closes else own
    return raw if f[:2] == want else edu_mod.set_field(raw, "formation", ", ".join(want + f[2:]))


def _edu_bytes(mod, text: str) -> bytes:
    """Read, the unit file has bare line ends; written so, the game stops
    reading it at the first mount_effect of two kinds, and every unit after it
    is gone."""
    text = text.replace("\r\n", "\n")
    if b"\r\n" in Path(mod.edu_path).read_bytes():
        text = text.replace("\n", "\r\n")
    return text.encode(edu_mod.ENCODING)


def settings(mod, opt: dict) -> scriptcompat.Plan:
    """The numbers every testudo of the mod shares, written without giving one
    to another unit. What is not given stays as the mod has it."""
    mode, p = opt["how"], scriptcompat.Plan(mod)
    if mode not in used(mod) or mode == "vanilla":
        raise TestudoError(_i18n.msg("eng.testudo.not_used", "no unit of this mod has its testudo that way yet; the settings are written along with the first one"))
    numbers = {**numbers_now(mod)[mode], **opt["given"]}

    def put(path, blob):
        if p.stored(path) != blob:
            p.binary(path, blob)
    if mode == "ex":
        rel, blob = _ex_config(mod, numbers, opt["rules"])
        put(Path(mod.data) / rel, blob)
        return p
    for path, blob in _script(mod, mode, {}, numbers, p.notes, opt["rules"]):
        put(path, blob)
    new = _shared_clones(mod, [], opt)
    if new:
        put(Path(mod.edu_path), _edu_bytes(mod, mod.edu.preamble + "".join(new.get(u.type, u.raw) for u in mod.edu.units if not u.is_eop)))
    return p


def explained(mod, unit: str, opt: dict, sides: bool) -> List[dict]:
    """How a testudo is done that way, for whoever wants to know or to do it by
    hand: [{step, file, code}]. On M2TWEOP and plain Medieval II the lines are
    those of the plan itself, so they are what Install would write."""
    u = next((u for u in mod.edu.units if u.type == unit), None)
    if u is None:
        u = next((u for u in mod.edu.units if now_of(u)), None) or next((u for u in mod.edu.units if not _brace_ready(u)), None)
    if u is None:
        return []
    edu, how, (ranks, call) = "data/export_descr_unit.txt", opt["how"], shape_of(opt, u.type)

    def lines(raw: str, *keys: str) -> str:
        return "\n".join(f"{k:<17}{_field(raw, k)}" for k in ("type",) + keys if _field(raw, k))
    if how == "ex":
        text = _config_now(mod)
        m = re.search(r"[ \t]*<testudo>.*?</testudo>", text, re.S)
        n = numbers_now(mod)["ex"]
        was = [a for a in (x.strip() for x in _field(u.raw, "attributes").split(",")) if a and a.lower() not in WORDS + OLD_WORDS]
        words = was + [f"testudo{ranks}"] + (["testudoside"] if sides else [])
        return [{"step": "ex_words", "file": edu, "code": lines(edu_mod.set_field(u.raw, "attributes", ", ".join(words)), "attributes")},
                {"step": "ex_numbers", "file": "data/battle_config.xml", "code": m.group().replace("\r\n", "\n") if m else
                 "\n".join(["<testudo>", "    <side-shields>", f"        <flank>{n['sides_flank']}</flank>", f"        <top>{n['sides_top']}</top>", "    </side-shields>",
                            "    <roof-only>", f"        <flank>{n['roof_flank']}</flank>", f"        <top>{n['roof_top']}</top>", "    </roof-only>", "</testudo>"])},
                {"step": "ex_name", "file": "data/text/battle.txt", "code": f"{{BMT_TURTLE}}Special Ability: {call}\n{{BMT_TURTLE_OFF}}Disable Special Ability: Leave the {call}"}]
    p = plan(mod, [u.type], opt)
    after = {x.type: x.raw for x in edu_mod.parse_text(p.extra_files[0][1].decode(edu_mod.ENCODING)).units}
    own, second = after[u.type], after.get(u.type + SUFFIX, "")
    models = dict.fromkeys(_numbers(_field(own, "soldier"))[:1] + [m for m in _numbers(_field(own, "armour_ug_models")) if m])
    out = [{"step": "moves", "file": "data/animations", "code": p.name},
           {"step": "model", "file": "data/unit_models/battle_models.modeldb", "code": "\n".join(models)},
           {"step": {"vanilla": "spear", "eop_wall": "wall"}.get(how, "own"), "file": edu,
            "code": lines(own, "soldier", "attributes", "formation", "armour_ug_models")}]
    if how == "vanilla":
        return out
    if second:
        out.append({"step": "second_shield" if how == "eop_shield" else "second", "file": edu, "code": lines(second, *(
            k for k in ("attributes", "formation", "mount_effect", "stat_mental", "ownership") if _field(second, k) != _field(own, k)))})
    show, (here, script), (at, numbers) = scriptcompat.Plan(mod).display, p.outside[0], p.outside[1]
    module = here.relative_to(plugin(mod).parent).with_suffix("").as_posix()
    return out + [{"step": "start", "file": show(plugin(mod)), "code": f'require("{module}")'},
                  {"step": "settings", "file": show(at), "code": numbers.decode("utf-8").rstrip()},
                  {"step": "script", "file": show(here), "code": script.decode("utf-8").replace("\r\n", "\n").rstrip()}]


def payload(p: animkit.KitPlan) -> dict:
    """What the window shows of a plan."""
    return {"ok": p.ok, "summary": p.headline, "notes": p.notes, "errors": p.payload()["errors"],
            "skeletons": 1 + len(p.others), "clips": len(p.appends), "bytes": sum(len(r.data) for r in p.appends),
            "files": [rel for rel, _b in p.extra_files] + [scriptcompat.Plan(p.mod).display(f) for f, _b in p.outside]}


# ---------------------------------------------------------------- the preview
def preview_payload(mod, unit: str, opt: dict) -> bytes:
    """:func:`preview` as one answer for the page: "TDOP", the header's length,
    the header, the matrices, then the model as :func:`mesh.geometry_payload`
    has it, with the other hand's shield when the sides are shown."""
    head, blob, model = preview(mod, unit, opt)
    geo = mesh.geometry_payload(model)
    head["matrices"] = len(blob)
    raw = json.dumps(head).encode("utf-8")
    raw += b" " * (-len(raw) % 4)
    return b"TDOP" + struct.pack("<I", len(raw)) + raw + blob + geo


def preview(mod, unit: str, opt: dict) -> Tuple[dict, bytes, mesh.MeshFile]:
    """The unit in its testudo, to be drawn: how the block is laid out and
    which clip each man plays, then every clip as bone matrices (12 floats a
    bone, row by row, from the model's rest pose) one after the other, and the
    model."""
    u = _unit(mod, unit, True)
    made = Made(mod, animslot._own(mod.data), u, shape_of(opt, unit)[0], opt["body"], opt["sides"])
    b = made.maker.body
    use = {"stand": {"front": "front_stand", "second": "cover_stand", "third": "roof_stand_b", "rest": "roof_stand_c"},
           "march": {"front": "front_advance", "second": "front_advance", "third": "roof_advance", "rest": "roof_advance"},
           "form": {"front": "ready_to_front", "second": "ready_to_cover", "third": "ready_to_roof_b", "rest": "ready_to_roof_c"}}
    if opt["how"] in SHIELDS:                                # from the third rank on they are all the rest
        use["stand"]["third"], use["form"]["third"] = use["stand"]["rest"], use["form"]["rest"]
    clips = dict(made.clips)
    if opt["how"] == "ex":
        use["march"]["second"] = "second_advance"
        use["march"]["third"] = use["march"]["rest"] = "rear_advance"
        clips.update(made.places)
        if opt["sides"]:
            for at, end in (("stand", "stand"), ("march", "advance"), ("form", "from_ready")):
                use[at].update(left=f"left_{end}", right=f"right_{end}")
    out, blob, start = {}, [], 0
    for n in sorted({c for row in use.values() for c in row.values()}):
        r, t = b.world(clips[n], travel=False)
        t = t - np.einsum("nbij,bj->nbi", r, b.rest)
        m = np.concatenate([r, t[..., None]], -1).astype("<f4")
        out[n] = {"start": start, "frames": len(m)}
        start += m.size
        blob.append(m.tobytes())
    # the bones of the model by the skeleton's, as the motion read them
    table = [b.low.index(x.lower()) if x.lower() in b.low else b.i["lhand"] if "shield" in x.lower()
             else b.i["rhand"] if "weapon" in x.lower() else 0 for x in made.mesh.bones]
    head = {"unit": unit, "entry": made.worn.name, "clips": out, "use": use, "bones": motion.BONES, "table": table,
            "spacing": made.spacing, "ranks": 5, "files": 7, "tall": made.maker.k,
            "dwarf": made.maker.k < 0.85, "base": made.base, "long": made.maker.gear.long, "held": sorted(made.maker.gear.held), "bare": made.maker.gear.bare}
    model = made.mesh
    if opt["sides"]:
        model = mesh.read_mesh_bytes(other_hand(model), "preview", layout=True)
    return head, b"".join(blob), model
