"""An added faction's place in the campaign: a town, a leader, an heir, armies.

Add a Faction writes every file that lists factions and leaves
``descr_strat.txt`` alone, so the faction was in the mod and in no campaign, and
an editor opening it there said so (Espartan's Jerusalem, 2026-12-30). The
pieces were all here: 16j-2 writes a faction's block, 16h moves a town, the
horde start (72) writes people. This is the three in one plan and one Undo,
offered where the faction is made.

**Which towns may be given** is :func:`towns`' to say. A rebel town may always:
its garrison goes with it, since an army of the old owner inside the town would
be an enemy behind the new walls. Another faction's may when it is not its
capital, which is the first in its block, and nobody stands in it: a governor is
in a family tree, and this does not take people out of those. A garrison written
in the town's own block (``garrisoned_army``) goes either way: its regiments are
the old owner's units, and the new faction has no skin on them.

The leader stands in the town, which is its garrison, and the heir on the
nearest free tile. The town goes first in the new block, so it is the capital.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from . import campmap, campstrat, hordestart, stratcamp, stratchar, stratedit
from . import i18n as _i18n
from .stratedit import is_int, serialise

REBELS = "slave"


def _parsed(sf, lines: List[str]):
    out = campstrat.parse_strat(serialise(sf, lines))
    out.path = sf.path
    return out


def _tiles(cm) -> Dict[str, Tuple[int, int]]:
    """``region, lower case -> its town's tile``, as descr_strat.txt counts tiles."""
    return {r.name.lower(): tuple(cm.game_xy(*r.settlement))
            for r in cm.index.regions if r.name and r.settlement}


def _standing(sf) -> Dict[Tuple[int, int], list]:
    out: Dict[Tuple[int, int], list] = {}
    for n in sf.of_kind("character"):
        if is_int(n.get("x")) and is_int(n.get("y")):
            out.setdefault((int(str(n.get("x"))), int(str(n.get("y")))), []).append(n)
    return out


def _garrison(sf, node) -> List[int]:
    """The lines of a town's own ``garrisoned_army``: the word and its regiments."""
    head = [i for i in range(node.start, node.end + 1)
            if sf.lines[i].split(";", 1)[0].strip().lower() == "garrisoned_army"]
    return head + [u.start for u in sf.children_of(node, "garrison")]


def _region(node) -> str:
    return str(node.get("region") or "").strip()


def towns(mod, facts, campaign: str = "") -> List[dict]:
    """Every town an added faction can be given, the rebels' first."""
    campaign = campaign or facts.campaign
    sf = campstrat.read_strat(mod, campaign)
    tiles, people = _tiles(campmap.map_of(facts, campaign)), _standing(sf)
    names = {r.name.lower(): r.settlement for r in campmap.read_regions(mod).records}
    out = []
    for f in sf.of_kind("faction"):
        rebels = f.name.lower() == REBELS
        for i, node in enumerate(stratedit.settlements_of(sf, f)):
            region = _region(node)
            tile = tiles.get(region.lower())
            if tile is None or (not rebels and (i == 0 or people.get(tile))):
                continue
            out.append({"region": region, "town": names.get(region.lower()) or region,
                        "owner": f.name, "level": str(node.get("level") or "")})
    return sorted(out, key=lambda r: (r["owner"].lower() != REBELS, r["town"].lower()))


def plan(mod, facts, body: dict) -> "hordestart.HordePlan":
    """``{faction, donor, region, campaign}``: the campaign file with ``faction`` in it.

    Comes back as a :class:`hordestart.HordePlan`, so :func:`hordestart.apply`
    writes it with its backup and its Log record."""
    campaign = str(body.get("campaign") or "") or facts.campaign
    new, region = str(body.get("faction") or "").strip(), str(body.get("region") or "").strip()
    p = hordestart.HordePlan(mod=mod, campaign=campaign, faction=new)
    try:
        sf = campstrat.read_strat(mod, campaign)
        offered = towns(mod, facts, campaign)
    except (OSError, ValueError, campmap.MapError) as exc:
        p.errors.append(str(exc))
        return p
    if sf.faction(new) is not None:
        p.errors.append(_i18n.msg("eng.factionstart.already_in", "{faction} is in {campaign} already", faction=new, campaign=campaign))
        return p
    if region.lower() not in {t["region"].lower() for t in offered}:
        p.errors.append(_i18n.msg("eng.factionstart.not_a_town_to_give", "{region} cannot be given to {faction}: it is a capital, its governor is in it, or it is not a town in {campaign}", region=region or "?", faction=new, campaign=campaign))
        return p

    # 1) the faction's block, its place among the playable ones, its diplomacy
    made = stratcamp.CampPlan(mod=mod, campaign=campaign, what="create", faction=new)
    one = _parsed(sf, stratcamp._create_splice(sf, made, {"donor": body.get("donor"), "roster": "playable"}))
    if made.errors:
        p.errors += made.errors
        return p

    # 2) the rebels out of the town, and the garrison in its own block
    cm = campmap.map_of(facts, campaign)
    tile = _tiles(cm)[region.lower()]
    gone = _standing(one).get(tile, [])
    town = stratedit.find_settlement(one, region)
    garrison = len(one.children_of(town, "garrison"))
    drop = {i for n in gone for i in range(n.start, n.end + 1)} | set(_garrison(one, town))
    two = _parsed(one, [ln for i, ln in enumerate(one.lines) if i not in drop])

    # 3) its people, the leader in the town
    beside, note = hordestart.free_tiles(cm, two, region, 1)
    voc = stratchar.Vocabulary(facts, two)
    # a town's garrison is men: engines are for taking one
    owned = [u for u in hordestart.owned_units(mod, new) if u.get("category") != "siege"]
    lines = hordestart._plan_start(
        p, two, two.faction(new), facts,
        {"count": 1 + len(beside), "province": region, "positions": [tile, *beside]},
        {}, hordestart.land_units(owned)[:9], owned, voc)
    if p.errors:
        return p
    if note:
        p.warnings.append(note)
    three = _parsed(two, lines)

    # 4) the town, first in its block
    node, dest = stratedit.find_settlement(three, region), three.faction(new)
    owner = stratedit.faction_of(three, node)
    done = _parsed(three, stratedit.move_lines(
        three.lines, stratedit.detach_span(three, node, owner),
        stratedit.insert_at(three, dest, "first")))

    p.errors += _guard(sf, done, new, region, owner.name, len(gone), len(p.people))
    for person in p.people:
        spec = person.pop("_spec")
        for f in stratchar.check_character(voc, spec, cm):
            into = p.errors if f["fatal"] else p.warnings
            if f["message"] not in into:
                into.append(f["message"])
    p.errors += [f["message"] for f in stratcamp.check_order(done) if f["fatal"]]
    if p.errors:
        return p
    p.changes.insert(0, f"{new} in {campaign}, holding {region}, taken from {owner.name}")
    if gone:
        p.changes.append(f"{len(gone)} of {owner.name}'s in the town taken out: "
                         + ", ".join(n.name for n in gone))
    if garrison:
        p.changes.append(f"{garrison} regiments of {owner.name}'s garrison in the town taken out")
    p.texts[hordestart._rel(mod, sf.path)] = serialise(done, done.lines)
    return p


def _guard(before, after, new: str, region: str, owner: str, gone: int, people: int) -> List[str]:
    """What the four steps did that they were not asked to: everybody else holds
    the towns and the people he held."""
    def held(sf, f):
        return ([_region(n) for n in stratedit.settlements_of(sf, f)],
                [(n.name, n.get("x"), n.get("y")) for n in stratchar.characters_of(sf, f)])
    out = []
    for f in before.of_kind("faction"):
        twin = after.faction(f.name)
        if twin is None:
            out.append(f"this would lose {f.name}'s block")
            continue
        (was, had), (now, has) = held(before, f), held(after, twin)
        if f.name == owner:
            was = [r for r in was if r.lower() != region.lower()]
            if now != was or len(has) != len(had) - gone:
                out.append(f"this would change more of {f.name}'s than the town")
        elif (was, had) != (now, has):
            out.append(f"this would change {f.name}'s towns or people")
    mine = after.faction(new)
    got = held(after, mine) if mine is not None else ([], [])
    if [r.lower() for r in got[0]] != [region.lower()] or len(got[1]) != people:
        out.append(f"this would leave {new} with {len(got[0])} towns and {len(got[1])} people")
    return out
