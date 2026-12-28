"""What a building's bonuses reach: the units a unit bonus goes to, and what a
construction discount takes off a building (hyruleanknight, Discord, 2026-12-28).

A unit bonus belongs to the settlement, not to the building: every unit trained
there that fits gets it, whichever building trains it. :func:`why_not` says for one
unit why it does not fit, so a unit that is expected and missing can be put right.

A discount is a percentage by what a building is made of (stone, wooden) and one
by its class (military, religious, defensive, other), added up. The cost is
rounded down, and the turns taken off are rounded down.
"""
from __future__ import annotations

import re
from typing import Dict, List

from . import i18n as _i18n

#: bonus -> (the category it asks for, the class)
_KIND = {"archer_bonus": ("infantry", "missile"), "cavalry_bonus": ("cavalry", ""),
         "heavy_cavalry_bonus": ("cavalry", "heavy"), "navy_bonus": ("ship", "")}
#: bonus -> what the first weapon's kind has to be
_WEAPON = {f"weapon_{k}": (k,) for k in ("melee_simple", "melee_blade", "missile_mechanical", "missile_gunpowder",
                                         "artillery_mechanical", "artillery_gunpowder", "naval_gunpowder")}
_WEAPON["weapon_projectile"] = ("missile_gunpowder", "artillery_gunpowder", "artillery_mechanical")
_GUN = ("gunpowder_unit", "gunpowder_artillery_unit")
#: every bonus whose units can be told
CAPS = frozenset(_KIND) | frozenset(_WEAPON) | {"gun_bonus", "armour", "recruits_exp_bonus", "recruits_morale_bonus"}

_DISCOUNT = re.compile(r"construction_(cost|time)_bonus_(stone|wooden|military|religious|defensive|other)$")
#: what a line's class is called in a discount's name
_CLASS = {"fortification": "defensive", "infrastructure": "other"}
#: the lines the game takes for walls whatever they say
_WALLS = ("core_building", "core_castle_building", "defenses")


def _line(unit, key: str) -> List[str]:
    m = re.search(rf"(?m)^\s*{key}\s+([^;\r\n]*)", unit.raw)
    return [x.strip() for x in m.group(1).split(",")] if m else []


def why_not(unit, keyword: str, value: int = 1) -> str:
    """Why ``unit`` gets nothing from this bonus; "" when it does."""
    category, cls = (unit.category or "").lower(), (unit.class_type or "").lower()
    if keyword in _KIND:
        need, kind = _KIND[keyword]
        if category != need:
            return _i18n.msg("eng.bldreach.category", "its category is {now}, and this goes to {need}", now=category or "-", need=need)
        if kind and cls != kind:
            return _i18n.msg("eng.bldreach.class", "its class is {now}, and this goes to class {need}", now=cls or "-", need=kind)
    elif keyword in _WEAPON:
        pri, need = _line(unit, "stat_pri"), _WEAPON[keyword]
        now = pri[6].lower() if len(pri) > 6 else ""
        if now not in need:
            return _i18n.msg("eng.bldreach.weapon", "its first weapon (stat_pri) is {now}, and this goes to {need}", now=now or "-", need=", ".join(need))
    elif keyword == "gun_bonus":
        if not {a.lower() for a in unit.attributes} & set(_GUN):
            return _i18n.msg("eng.bldreach.attribute", "it does not have the attribute {need}", need=_GUN[0])
    elif keyword == "armour":
        steps = [int(x) for x in _line(unit, "armour_ug_levels") if x.isdigit()][1:]
        if not steps:
            return _i18n.msg("eng.bldreach.no_armour", "it has no armour upgrade: its armour_ug_levels line has one number")
        if min(steps) > value:
            return _i18n.msg("eng.bldreach.armour", "its first armour upgrade is at {need}, and this gives {now}", need=min(steps), now=value)
    elif keyword == "recruits_exp_bonus" and category == "ship":
        return _i18n.msg("eng.bldreach.ship", "ships do not get this one, they have navy_bonus")
    return ""


def affected(mod, keyword: str, culture: str = "", value: int = 1) -> dict:
    """The units the culture's factions may have, by whether the bonus reaches them.
    The rebels are left out: they have a culture too, and nearly every unit."""
    if keyword not in CAPS:
        raise ValueError(_i18n.msg("eng.bldreach.not_units", "{keyword} is not a bonus for units", keyword=keyword))
    own = {f.lower() for f, c in mod.faction_cultures.items() if f.lower() != "slave" and (not culture or c == culture)}
    words = mod.loc
    got: List[dict] = []
    out: List[dict] = []
    for u in mod.edu.units:
        mine = {o.lower() for o in u.ownership}
        if not mine & own and "all" not in mine and culture.lower() not in mine:
            continue
        said = words.get(u.dictionary)
        row = {"type": u.type, "name": getattr(said, "name", "") or u.type, "category": u.category, "class": u.class_type}
        why = why_not(u, keyword, value)
        if why:
            out.append({**row, "why": why})
        else:
            got.append(row)
    return {"keyword": keyword, "culture": culture, "units": got, "others": out}


def class_of(line) -> str:
    """A building line's class as a discount names it; "" for one no class discount
    reaches (a guild, a conversion). Its name decides unless the line says."""
    n = line.name.lower()
    if n in _WALLS:
        return "defensive"
    said = (line.extras.get("classification") or "").split()
    if said:
        return _CLASS.get(said[0].lower(), said[0].lower())
    return "religious" if n.startswith("temple_") else "" if n.startswith(("guild_", "convert_")) else "other"


def discounts(mod, name: str, label=None) -> dict:
    """Every level of the mod that makes building cheaper or quicker, and the class of line ``name``."""
    line = mod.edb.get(name)
    if line is None:
        raise KeyError(name)
    rows = []
    for bl in mod.edb.buildings:
        for blk in bl.blocks:
            off: Dict[str, Dict[str, int]] = {"cost": {}, "time": {}}
            for c in list(blk.capabilities) + list(blk.faction_capabilities):
                m = _DISCOUNT.match(c.keyword)
                if m:
                    n = re.search(r"-?\d+", c.args)
                    was = off[m.group(1)]
                    was[m.group(2)] = max(was.get(m.group(2), 0), int(n.group()) if n else 0)
            if off["cost"] or off["time"]:
                rows.append({"line": bl.name, "level": blk.name, "label": label(blk.name) if label else blk.name, **off})
    return {"line": name, "class": class_of(line), "levels": rows}


def cost_of(unit) -> int:
    """What the unit costs to recruit."""
    f = _line(unit, "stat_cost")
    return int(f[1]) if len(f) > 1 and f[1].lstrip("-").isdigit() else 0
