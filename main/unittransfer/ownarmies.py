"""Starting armies made of units their faction does not own, and the swap for its own.

A campaign fields what its ``descr_strat.txt`` lists, owned or not, and the regiment
then wears the colours of whoever does own it. A faction added on the pattern of another
starts like that when its block was written from the old one's: Novgorod in a reporter's
mod had 18 regiments and all 18 were Russia's, though it owned its own of each
(2026-12-25). Otherwise it is rare, 15 of 16,298 on the installed mods, so it is worth
a line in the faction's audit and one button to put right.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Dict, List

from . import campstrat, stratedit
from . import i18n as _i18n
from .manytowns import unit_cost

#: rebels field anybody's units, and are meant to
ANYBODY = ("slave",)


def _low(values) -> set:
    return {str(v).strip().lower() for v in values or [] if str(v).strip()}


def owns(mod, unit, slot: str) -> bool:
    """Whether the unit's ownership names the faction, its culture or everybody."""
    cultures = {str(k).lower(): str(v).lower() for k, v in (mod.faction_cultures or {}).items()}
    return bool(_low(unit.ownership) & {slot.lower(), cultures.get(slot.lower(), "all"), "all"})


def _role(unit) -> str:
    """What a regiment can stand in for: a ship, a general's bodyguard or an army unit."""
    if (unit.category or "").lower() == "ship":
        return "ship"
    return "general" if "general_unit" in _low(unit.attributes) else "land"


def own_units(mod, slot: str) -> list:
    return [u for u in mod.edu.units if owns(mod, u, slot)]


def _regiments(sf, node) -> list:
    """The faction's regiments: its armies' and those garrisoned in its towns' own blocks."""
    return sf.descendants_of(node, "unit") + sf.descendants_of(node, "garrison")


def foreign(mod, sf) -> Dict[str, dict]:
    """``{faction: {"total": its regiments, "units": Counter of those it does not own}}``.

    A name the unit file does not have is the map check's finding, not one of these."""
    units, out = mod.edu.by_type(), {}
    for node in sf.of_kind("faction"):
        slot = node.name.lower()
        names = Counter(n.name for n in _regiments(sf, node))
        row = out.setdefault(slot, {"total": 0, "units": Counter()})
        row["total"] += sum(names.values())
        if slot not in ANYBODY:
            row["units"].update({name: n for name, n in names.items()
                                 if name in units and not owns(mod, units[name], slot)})
    return out


def suggest(name: str, units: dict, own: list, slot: str) -> str:
    """The faction's own unit to take a regiment's place, or ``""``: its version of the
    very same unit (``EE Archer Militia (novgorod)``), else the nearest of its kind."""
    was = units[name]
    kin = [u for u in own if _role(u) == _role(was)]
    named = [u.type for u in kin if u.type.lower().startswith(name.lower() + " (")]
    if named:
        return min(named, key=lambda t: (t.lower() != f"{name} ({slot})".lower(), len(t), t))
    alike = [u for u in kin if u.category == was.category]
    if not alike:
        return ""
    return min(alike, key=lambda u: (u.class_type != was.class_type,
                                     abs(unit_cost(u) - unit_cost(was)), u.type)).type


def view(mod, campaign: str, faction: str) -> dict:
    """What the dialog shows: each unit the faction fields and does not own, how many
    regiments of it, and its own unit for the place."""
    slot = faction.strip().lower()
    campaign = campaign or campstrat.DEFAULT_CAMPAIGN
    row = foreign(mod, campstrat.read_strat(mod, campaign)).get(slot) or {"total": 0, "units": {}}
    units, own = mod.edu.by_type(), own_units(mod, slot)
    return {"campaign": campaign, "faction": slot, "total": row["total"],
            "count": sum(row["units"].values()),
            "rows": [{"unit": name, "n": n, "role": _role(units[name]),
                      "to": suggest(name, units, own, slot)} for name, n in row["units"].most_common()],
            "own": [{"type": u.type, "name": u.type, "category": u.category, "class": u.class_type,
                     "soldier": u.soldier_model, "factions": list(u.ownership), "role": _role(u)}
                    for u in own]}


@dataclass
class ArmyPlan(stratedit.StratPlan):
    count: int = 0

    def summary(self) -> str:
        return "\n".join([_i18n.msg(
            "eng.ownarmies.summary", "{faction}'s starting armies in {mod}/{campaign}: {n} regiment(s) changed to its own units",
            faction=self.region, mod=getattr(self.mod, "name", "?"), campaign=self.campaign, n=self.count)]
            + [f"  {c}" for c in self.changes])


def plan(mod, body: dict) -> ArmyPlan:
    """``body``: ``{campaign, faction, swaps: {unit now: its own unit}}``. Every regiment
    of a unit named there changes; its experience, equipment and place stay."""
    slot = str(body.get("faction") or "").strip().lower()
    p = ArmyPlan(mod=mod, campaign=str(body.get("campaign") or "") or campstrat.DEFAULT_CAMPAIGN, region=slot)
    sf = campstrat.read_strat(mod, p.campaign)
    p.path = sf.path
    node = next((n for n in sf.of_kind("faction") if n.name.lower() == slot), None)
    if node is None:
        p.errors.append(_i18n.msg("eng.ownarmies.no_block", "{faction} has no block in {campaign}'s descr_strat.txt",
                                  faction=slot or "?", campaign=p.campaign))
        return p
    units = mod.edu.by_type()
    swaps = {str(a): str(b) for a, b in (body.get("swaps") or {}).items() if b}
    for was, now in swaps.items():
        if was not in units or now not in units or not owns(mod, units[now], slot):
            p.errors.append(_i18n.msg("eng.ownarmies.not_its_own", "{unit} is not a unit {faction} owns", unit=now, faction=slot))
        elif _role(units[was]) != _role(units[now]):
            p.errors.append(_i18n.msg(
                "eng.ownarmies.other_role", "{now} cannot take the place of {was}: a ship, a general's bodyguard and an army unit each stand in for their own kind",
                now=now, was=was))
    if p.errors:
        return p
    lines: List[str] = list(sf.lines)
    done: Counter = Counter()
    for n in _regiments(sf, node):
        now = swaps.get(n.name)
        if not now or owns(mod, units[n.name], slot):
            continue
        line = lines[n.start]
        at = line.index(n.name, line.lower().index("unit") + 4)
        lines[n.start] = line[:at] + now + line[at + len(n.name):]
        done[n.name] += 1
    p.count = sum(done.values())
    if not p.count:
        p.errors.append(_i18n.msg("eng.stratedit.nothing_to_change", "nothing to change"))
        return p
    p.changes = [f"{was} -> {swaps[was]} (x{n})" for was, n in done.most_common()]
    text = sf.newline.join(lines) + (sf.newline if sf.trailing_newline else "")
    after = campstrat.parse_strat(text)
    if after.counts() != sf.counts() or [n.name for n in after.of_kind("unit") if n.name not in units]:
        p.errors.append(_i18n.msg("eng.ownarmies.would_break", "the campaign file would not read back the same, so nothing was written"))
        return p
    p.text = text
    return p


def apply(p: ArmyPlan) -> dict:
    """One Log entry with Undo, like any change of the campaign file."""
    out = stratedit.apply_settlement(p)
    out["count"] = p.count
    return out
