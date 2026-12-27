"""The action slots a skeleton cannot do without (Phase 149i).

Most of the 687 slots may be empty: the game asks first, and leaves the action
out. A few it plays without asking, and an empty one of those takes the game
down the moment a man does that thing. They come in groups, because the game
uses some of them only for a unit that has the rest: nobody without a missile
animation shoots, but one with ``attack_missile_ready`` alone crashes.

:data:`GROUPS` is that list. A group counts for a skeleton that fills any of
its ``when`` (each a set of slots filled together); then an empty slot of
``crash`` crashes the game, or nails the unit to the spot, and one of ``need`` leaves the man sliding,
standing still or frozen, or a blow out. The attacks and defends themselves may
all go, once the skeleton's own tables know of it (:mod:`unittransfer.skeltables`).

Held against every skeleton of vanilla, Divide and Conquer and Big Map on
2026-12-26: of about 640 the rules find 13 with a gap, four of them worn by
units (Divide and Conquer's dwarves with a mace or a flail have no way down a
ladder).

Tried in battles on M2TWEOP on 2026-12-27, a slot at a time and then all at once,
on skeletons stripped to this list. Setting off crashes the game, coming to a stop
does not; without the walk itself a unit told to walk gets one metre in 35 seconds,
and the same with the run. Setting off from the other ways of standing crashed it
only in a battle of six long stands, so one battle got through proves nothing about
a slot few men use: every way of setting off stays on the list, all of those that
crashed did it at the same address. M2EX asks for more of them first, and crashes
on fewer.

A weapon's skeleton only follows the man's, and plays its ``default`` for what
it has not got: it needs :data:`CORE` and nothing else.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Set, Tuple

from . import i18n as _i18n
from . import skelslots

CRASH, NEED = "crash", "need"
CORE = ("default", "stand_a_idle")


@dataclass(frozen=True)
class Group:
    id: str
    when: Tuple[Tuple[str, ...], ...]
    crash: Tuple[str, ...]
    need: Tuple[str, ...] = ()


def _w(*sets: str) -> Tuple[Tuple[str, ...], ...]:
    return tuple(tuple(s.split()) for s in sets)


GROUPS = (
    Group("walk", _w("walk", "stand_a_to_walk"), ("stand_a_to_walk",), ("walk_to_stand_a",)),
    Group("run", _w("run", "stand_a_to_run"), ("stand_a_to_run",), ("run_to_stand_a", "walk_to_run", "run_to_walk")),
    Group("stuck", _w("walk", "stand_a_to_walk"), ("walk",)),
    Group("stuck", _w("run", "stand_a_to_run"), ("run",)),
    Group("die", _w("run"), (), ("die_forward_1", "die_backward_1")),
    *(Group("stance", _w(f"stand_{x}_idle"), (f"stand_{x}_to_walk", f"stand_{x}_to_run"),
            (f"stand_{x}_to_stand_a", f"stand_a_to_stand_{x}", f"stand_{x}_to_ready")) for x in "bcd"),
    Group("ready", _w("ready"), (), ("stand_a_to_ready", "ready_to_stand_a")),
    Group("fight", _w("advance", "combat_jog", "retreat", "ready_to_advance"),
          ("ready_to_advance", "ready_to_combat_jog", "ready_to_retreat"),
          ("ready", "advance", "combat_jog", "retreat", "advance_to_ready", "combat_jog_to_ready", "retreat_to_ready")),
    Group("charge", _w("ready charge_attack", "ready ready_to_charge"), ("charge_attack", "ready_to_charge"),
          ("charge", "charge_to_ready")),
    Group("missile", _w("attack_missile_ready", "attack_missile_hold", "attack_missile_release"),
          ("attack_missile_ready", "attack_missile_hold", "attack_missile_release")),
    Group("climb", _w("climb_up", "climb_down", "stand_a_to_climb_up", "stand_a_to_climb_down"),
          ("climb_up", "climb_down", "stand_a_to_climb_down"),
          ("stand_a_to_climb_up", "climb_up_to_stand_a", "climb_down_to_stand_a")),
    Group("swim", _w("swim", "idle_to_swim"), ("swim",), ("swim_idle", "idle_to_swim", "swim_to_idle")),
    # a ram rolled to the gate and a trebuchet across a field with none of these: no crash, the men stand and
    # slide beside it (2026-12-26, M2TWEOP and M2EX). Ladders and towers are carried with the plain walk
    Group("crew", _w("push", "crew_left", "crew_right", "crew_rear"), (), ("crew_stand", "crew_stand_to_push", "push", "push_to_crew_stand")),
    Group("crew", _w("pull"), (), ("crew_stand", "crew_stand_to_pull", "pull_to_crew_stand")),
    Group("crew", _w("carry_walk"), (), ("carry_stand", "carry_stand_to_carry_walk", "carry_walk_to_carry_stand")),
    Group("brace", _w("intermediate_brace_advance"), ("intermediate_brace_stand_to_advance",)),
    Group("brace", _w("intermediate_brace_combat_jog"), ("intermediate_brace_stand_to_combat_jog",)),
)
#: a mount charges from a stand: it has no ready stance to charge from
_MOUNT = Group("charge", _w("charge"), ("stand_a_to_charge",))
#: an elephant, and whatever else is one to the game (a mumak, a warg pack, a balrog). Against men and
#: its own kind it fights on without any of its three blows (2026-12-27, M2TWEOP); at a siege engine it
#: waits for the frame its head, or on a low one its foot, comes down, there or not: that has not been
#: seen, in five sieges they went for the crews. A horse has the middle blow alone
_ENGINES = _w("attack_mid_low_1", "attack_mid_high_1")
_BEAST = Group("beast", _ENGINES, ("attack_mid_low_1", "attack_mid_high_1"))
_MOUNTS = (_MOUNT, _BEAST, Group("blow", _ENGINES, (), ("attack_mid_centre_1",)))
_RULES = None


def _rules():
    """The groups by slot number, the attacks' pairs among them."""
    global _RULES
    if _RULES is None:
        at = lambda n: (skelslots.slots_of(n) or (-1,))[0]
        every = {n for i in range(len(skelslots._load())) for n in skelslots.names(i)}
        rows = [(g.id, [frozenset(map(at, s)) for s in g.when], [at(n) for n in g.crash], [at(n) for n in g.need])
                for g in GROUPS + _MOUNTS]
        for n in sorted(every):
            stem = n[:-len("_success")]
            if not n.endswith("_success") or stem + "_fail" not in every:
                continue
            parts = [at(stem + x) for x in ("_fail", "_fatality", "_victim") if stem + x in every]
            rows.append(("blow", [frozenset([p]) for p in parts], [], [at(n)]))
            rows.append(("blocked", [frozenset([at(n)])], [], [at(stem + "_fail")]))
        _RULES = rows
    return _RULES


def why(group: str) -> str:
    """What the game does without a slot of ``group``."""
    return {
        "core": _i18n.msg("eng.slotneeds.core", "the game crashes as soon as the unit appears"),
        "walk": _i18n.msg("eng.slotneeds.walk", "the game crashes when the unit walks"),
        "run": _i18n.msg("eng.slotneeds.run", "the game crashes when the unit runs"),
        "stuck": _i18n.msg("eng.slotneeds.stuck", "the unit does not move from the spot"),
        "stance": _i18n.msg("eng.slotneeds.stance", "the game crashes when the unit sets off from this way of standing"),
        "fight": _i18n.msg("eng.slotneeds.fight", "the game crashes when the unit moves ready to fight"),
        "charge": _i18n.msg("eng.slotneeds.charge", "the game crashes when the unit charges"),
        "missile": _i18n.msg("eng.slotneeds.missile", "the game crashes when the unit shoots"),
        "climb": _i18n.msg("eng.slotneeds.climb", "the game crashes when the unit uses a ladder"),
        "swim": _i18n.msg("eng.slotneeds.swim", "the game crashes when the unit swims"),
        "brace": _i18n.msg("eng.slotneeds.brace", "the game crashes when the braced unit moves"),
        "beast": _i18n.msg("eng.slotneeds.beast", "the game can crash when the beast attacks a siege engine"),
        "blow": _i18n.msg("eng.slotneeds.blow", "the unit never strikes this blow"),
        "blocked": _i18n.msg("eng.slotneeds.blocked", "nothing shows when this blow is blocked"),
    }.get(group) or _i18n.msg("eng.slotneeds.need", "the unit slides or stands still where this belongs")


def needed(filled: Iterable[int], also: Iterable[int] = ()) -> Dict[int, Tuple[str, str]]:
    """``{slot: (level, group)}`` of every slot a skeleton with ``filled``
    cannot do without, the ones it has among them. ``also`` are slots it had
    before a change: what it did then it is still asked to do."""
    at = lambda n: skelslots.slots_of(n)[0]
    uses: Set[int] = set(filled) | set(also)
    out: Dict[int, Tuple[str, str]] = {at(n): (CRASH, "core") for n in CORE}
    if not uses & {at("walk"), at("stand_a_to_walk")}:
        return out                            # a weapon's, a banner's: it only follows
    mount = at("ready") not in uses
    for i, (gid, when, crash, need) in enumerate(_rules()):
        if len(GROUPS) <= i < len(GROUPS) + len(_MOUNTS) and not mount or not any(w <= uses for w in when):
            continue
        for s in crash:
            out[s] = (CRASH, gid)
        for s in need:
            out.setdefault(s, (NEED, gid))
    return out


def missing(filled: Iterable[int], also: Iterable[int] = ()) -> Dict[int, Tuple[str, str]]:
    have = set(filled)
    return {s: v for s, v in needed(have, also).items() if s not in have}


def view(filled: Iterable[int]) -> dict:
    """For the page: the slots it cannot do without and has, and those it lacks."""
    have = set(filled)
    rows = needed(have)
    lack: List[dict] = [{"slot": s, "action": skelslots.label(s), "family": skelslots.family(skelslots.names(s)[0]),
                         "level": lv, "why": why(g if lv == CRASH or g in ("blow", "blocked") else "")}
                        for s, (lv, g) in sorted(rows.items()) if s not in have]
    return {"required": {str(s): why(g) for s, (lv, g) in rows.items() if lv == CRASH and s in have},
            "missing": lack}
