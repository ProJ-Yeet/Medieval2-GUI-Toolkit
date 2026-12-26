"""A Rome: Total War unit into a Medieval II mod (phase Rome 3).

**The unit is made into a small Medieval II mod and transferred from there.** That is how a
unit pack works (:mod:`unittransfer.pack`), and it means the port has no planner, no name
conflicts, no faction map and no Undo of its own: :func:`port` writes one unit in Medieval
II's files into the toolkit's cache, and :func:`unittransfer.transfer.plan_transfer` takes it
as it takes any other. Rome's folder is only read.

What becomes what:

* **a model** (``.cas``) is a ``.mesh`` on the skeleton it will be played by, one a level of
  detail, through :func:`unittransfer.rome.battle_mesh`, which the viewer draws with too. The
  two games' soldiers stand alike and hold a sword, a spear and a bow alike. A javelin and a
  shield they do not, seen in the first battle: :func:`_hold` turns those;
* **his movements** are a soldier's of the destination: every set of skeletons its own units
  use is offered, the one for the same weapons first (:func:`_moves`). Rome's animations stay
  behind, so nothing is written into an animation pack. A man on foot may be given his own
  instead (:func:`_own`, phase Rome 7);
* **a texture** is the same picture in a ``.texture``, named as the attachment sheet too (690
  of the plain game's 690 soldiers name one), with a flat normal map of its size;
* **the unit's lines** keep their numbers; the words are Medieval II's (:func:`_block`);
* **a horse or a camel** is one of the destination's, and so is what he shoots.

* **an elephant or a siege engine** is one of the destination's too, with as many men to it as
  it seats and the movements of a crew that serves it (phase Rome 6).

What has no counterpart is said in :attr:`Port.left` before anything is written. Chariots, war
dogs and pigs are refused by name: Medieval II ships no model and no movements for them.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import threading
import time
from array import array
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import animcross, animpack, animview, cas, config, edu, factions, localization, mesh, meshwrite, modeldb, modeltext, rome, skelslots, sprites
from . import i18n as _i18n
from .armbake import NORMAL_FLAT, STANDARD_BONES
from .mod import Mod, ModDataError

#: Part of the cache's key: a change to what is written makes every unit anew.
VERSION = 3
#: The furthest level of detail is drawn to here (a ``.modeldb`` distance, the square of
#: 316): there is no far sprite to take over, and Rome's last model is a hundred triangles.
FAR = 100000

#: A skeleton's weapon, by what its name says, in either game: the first that fits.
_WEAPON = tuple((re.compile(rx), w) for rx, w in (
    (r"crossbow", "crossbow"), (r"bow|archer", "bow"), (r"javelin", "javelin"), (r"sling", "sling"),
    (r"lance", "lance"), (r"pike", "pike"), (r"halberd", "halberd"), (r"2h.?axe", "two-handed axe"),
    (r"2h", "two-handed sword"), (r"standard", "standard"), (r"spear", "spear"), (r"knife|dagger", "knife"),
    (r"mace|axe", "mace"), (r"sword|non_shield", "sword")))
#: What stands in for a weapon a mod has no set for, and how well (10 is the weapon itself).
#: The words a plain soldier's skeleton is named with; another is somebody's (a goblin's).
_PLAIN = re.compile(r"mtw2|fs|fast|slow|semi|primary|secondary|hr|hc|horse|camel|cr|er|new|2handed|2h|non|shield|\d+|" + "|".join(
    ("crossbow", "bowman", "longbowman", "bow", "archer", "string", "javelinman", "javelin", "sling", "slinger", "lance", "pike",
     "halberd", "axe", "swordsman", "sword", "spearman", "spear", "knifeman", "knife", "dagger", "mace")) + r"|_")
_RIDER = re.compile(r"_[hce]r_|_hc_|horse|rider|elephant|chariot", re.I)
_NEAR = {("spear", "lance"): 7, ("spear", "pike"): 3, ("knife", "sword"): 7, ("mace", "sword"): 7, ("sling", "javelin"): 6,
         ("two-handed sword", "two-handed axe"): 7, ("standard", "spear"): 7, ("standard", "sword"): 5,
         ("crossbow", "bow"): 4, ("two-handed sword", "sword"): 3, ("sword", "spear"): 3, ("mace", "spear"): 3, ("knife", "spear"): 2}
#: What a missile of Rome's is looked for as, before what the mod's own units shoot most.
_MISSILE = {"arrow": ("arrow", "medium_arrow"), "crossbow": ("bolt", "crossbow_bolt"), "bullet": ("stone",),
            "stone": ("stone",)}
_DROPPED = ("can_sap", "screeching_women", "warcry")
_MOUNTS = ("horse", "camel", "elephant")
_BEAST = {"horse": r"horse|pony", "camel": r"camel", "elephant": r"eleph|oliph"}
#: Which of the destination's engines one of the other game's is looked for as, by what its
#: name says, before the one most of its units have (phase Rome 6).
_ENGINE = ((r"scorpion|serpentine|ribault|culverin|basilisk", ("scorpion", "ballista")), (r"ballista", ("ballista",)),
           (r"heavy|huge|great|grand|trebuchet|mortar", ("heavy_onager", "trebuchet", "onager", "catapult")),
           (r"", ("onager", "catapult", "mangonel")))


@dataclass
class Port:
    """One Rome unit as a Medieval II mod, and what was chosen for it."""
    mod: Mod
    #: one row a model: ``{entry, rome, pick, choices: [{id, label, units}]}``
    moves: List[dict] = field(default_factory=list)
    #: ``{rome, pick, choices}``, or None on foot
    mount: Optional[dict] = None
    #: the same for a siege engine
    engine: Optional[dict] = None
    #: one row a missile, the same shape
    missiles: List[dict] = field(default_factory=list)
    #: what does not come along, a sentence each
    left: List[str] = field(default_factory=list)
    #: said on its own, not as something left behind
    warn: List[str] = field(default_factory=list)
    #: into Rome, which draws one man: ``{pick, of}``, which of a model's, or None with one
    looks: Optional[dict] = None

    def payload(self) -> dict:
        return {"moves": self.moves, "mount": self.mount, "missiles": self.missiles, "left": self.left, "looks": self.looks, "engine": self.engine,
                "to": self.mod.game}


# ---------------------------------------------------------------------------
# what the destination has to offer

def _weapon(skeleton: str) -> str:
    low = (skeleton or "").lower()
    return next((w for rx, w in _WEAPON if rx.search(low)), "")


def _speed(skeleton: str) -> str:
    low = (skeleton or "").lower()
    return "fast" if "fast" in low else "slow" if "slow" in low else ""


def _near(a: str, b: str) -> int:
    return 10 if a == b else max(_NEAR.get((a, b), 0), _NEAR.get((b, a), 0))


def _man(packs, skeleton: str) -> Optional[float]:
    """How tall the man of a skeleton is against Rome's, 1 for the same; None when the packs
    do not have it or it is no man's."""
    sk = packs.skeleton(skeleton) if packs is not None and packs.skels is not None else None
    leg = next((b.pos for b in sk.bones if b.name.lower() == "bone_rlowerleg"), None) if sk is not None else None
    if leg is None:
        return None
    size = sum(v * v for v in leg) ** 0.5 / 0.4655
    return 1.0 if abs(size - 1) < 0.03 else size


def _sets(dest: Mod) -> List[dict]:
    """Every set of skeletons the destination's soldiers move by, and how many units use it."""
    by, out = dest.modeldb.by_name(), {}
    packs, _whose = animpack.packs_for(dest.data)
    for u in dest.edu.units:
        e = by.get((u.soldier_model or "").lower())
        if e is None or not e.animations:
            continue
        key = ";".join(f"{a.mount_type}:{a.primary_skeleton}/{a.secondary_skeleton}/{'+'.join(a.pri_weapons)}/{'+'.join(a.sec_weapons)}"
                       for a in e.animations).lower()
        row = out.setdefault(key, {"id": hashlib.sha1(key.encode("latin-1", "replace")).hexdigest()[:10],
                                   "animations": e.animations, "units": 0, "rides": set(), "engines": set()})
        row["units"] += 1
        row["engines"].add(u.engine.lower())
        d = dest.mount_file.get(u.mount) if u.mount else None
        row["rides"].add((d.mount_class or "").lower() if d is not None else "none")
    for row in out.values():
        names = [s for a in row["animations"] for s in (a.primary_skeleton, a.secondary_skeleton) if s]
        row["odd"] = any(_PLAIN.sub("", n.lower()) for n in names)
        row["man"] = _man(packs, row["animations"][0].primary_skeleton)
    return [r for r in out.values() if r["man"] is not None]


def _row(row: dict, mounted: str):
    """The animations of a set for a man on foot (``none``) or on that mount. The plain
    game's camel riders are filed under ``horse``, so a set its units ride a camel by is one."""
    of = {(a.mount_type or "none").lower(): a for a in row["animations"]}
    return of.get(mounted) or (of.get("horse") if mounted == "camel" and "camel" in row["rides"] else None)


def _moves(sets: List[dict], entry, mounted: str, shield: bool, pick: str, engine: str = "") -> Tuple[dict, dict]:
    """The set a Rome model moves by, and the row that offers the others: for a siege crew the
    ones the crews of that ``engine`` have, whose hands know its cranks."""
    a = entry.animations[0] if entry.animations else modeldb.Animation(mounted, "", "", [], [])
    first, second = _weapon(a.primary_skeleton), _weapon(a.secondary_skeleton)

    def score(row):
        b = _row(row, mounted)
        return (_near(first, _weapon(b.primary_skeleton)) * 2 + _near(second, _weapon(b.secondary_skeleton))
                + (_speed(a.primary_skeleton) == _speed(b.primary_skeleton)) + 2 * (shield == any("shield" in w.lower() for w in b.pri_weapons))
                - 12 * (row["man"] != 1.0) - 9 * row["odd"] - 9 * (mounted not in row["rides"])
                # a rider's set can name his seat for the man off his horse as well
                - 12 * (bool(_RIDER.search(b.primary_skeleton)) != (mounted != "none")), row["units"])

    fit = sorted((r for r in sets if _row(r, mounted) is not None and engine.lower() in r.get("engines", ("",))), key=score, reverse=True)
    if not fit:
        raise ModDataError(_i18n.msg("eng.romeport.no_moves", "no unit of the mod you are transferring to has a soldier on: {mount}", mount=mounted))
    chosen = next((r for r in fit if r["id"] == pick), fit[0])

    def label(row):
        b = _row(row, mounted)
        return " + ".join(x for x in (b.primary_skeleton, b.secondary_skeleton, "fs_test_shield" if any(
            "shield" in w.lower() for w in b.pri_weapons) else "") if x)

    return chosen, {"entry": entry.name, "rome": " + ".join(x for x in (a.primary_skeleton, a.secondary_skeleton) if x),
                    "pick": chosen["id"], "choices": [{"id": r["id"], "label": label(r), "units": r["units"]} for r in fit]}


def _base(row: dict, mounted: str) -> str:
    """The destination's own skeleton a set of moves stands on: its name says the weapon."""
    return row.get("base") or _row(row, mounted).primary_skeleton


def no_packs(dest: Mod) -> List[str]:
    """Why his own animations are not offered, when it is only that they have nowhere to go."""
    own = animpack.for_data(dest.data)
    return [] if own is not None and own.skels is not None else [_i18n.msg(
        "eng.romeport.no_packs", "the choice of his own animations: {mod} plays the game's animation packs. Give it its own on the Animations tab, and it is offered here", mod=dest.name)]


def _own(source: Mod, dest: Mod, entry, sets: List[dict], shown: dict, pick: str, folder: str) -> Optional[dict]:
    """Phase Rome 7: offer his own game's animations, on copies of the skeletons the port
    would have chosen; the set of moves when they are what was picked, else None. The second
    skeleton (the sword he draws) is his too where both sides have one that can be built.
    ``folder`` names the small mod he is made into, whose mark the copies get."""
    best = next(r for r in sets if r["id"] == shown["choices"][0]["id"])
    a = _row(best, "none")
    him = entry.animations[0] if entry.animations else None
    # (the field, his skeleton, the one it is copied onto)
    pairs = [(f, getattr(him, f), getattr(a, f)) for f in ("primary_skeleton", "secondary_skeleton")] if him else []
    can = [bool(donor and base) and animcross.buildable(source.data, dest.data, donor, base) for _f, donor, base in pairs]
    if best["man"] != 1.0 or not can or not can[0]:
        return None
    on = shown["choices"][0]["label"]
    shown["choices"].append({"id": "own", "units": best["units"], "label":
                             _i18n.msg("eng.romeport.own_moves", "his own Rome animations, on {base}", base=on) if source.game == "rome"
                             else _i18n.msg("eng.romeback.own_moves", "his own Medieval II animations, on {base}", base=on)})
    if pick != "own":
        return None
    shown["pick"] = "own"
    tag = animcross.tag_of(folder)
    made = {f: animcross.build(source.data, dest.data, donor, base, tag) for (f, donor, base), yes in zip(pairs, can) if yes}
    moved = replace(a, **{f: m.name for f, m in made.items()})
    return {**best, "id": "own", "own": list(made.values()), "base": a.primary_skeleton,
            "animations": [moved if x is a else x for x in best["animations"]]}


def _folder(source: Mod) -> str:
    """The name of the Medieval II mod a Rome unit is made into."""
    return "Rome_" + re.sub(r"\W+", "_", "Total_War" if source.root == source.rome_root else source.name)


def _choice(what: str, counts: Counter, wanted: Sequence[str], pick: str) -> dict:
    """A row for a mount or a missile: the pick, else the first of ``wanted`` the mod has,
    else the one most of its units use."""
    rows = [{"id": n, "label": n, "units": c} for n, c in counts.most_common()]
    names = [r["id"] for r in rows]
    best = next((n for n in [pick, *wanted] if n in names), names[0] if names else "")
    return {"rome": what, "pick": best, "choices": rows}


def unskinned(dest: Mod, mount: str, owners) -> List[str]:
    """Which of ``owners`` the destination's mount has no skin for: the game draws none of
    their horses."""
    skins = [{t.faction.lower() for t in e.main_textures} for m in dest.mount_models(mount)
             for e in [dest.modeldb.get(m)] if e is not None]
    return sorted(o for o in owners if any(o not in s and "default" not in s for s in skins))


def crewed(dest: Mod, name: str, mount: str, soldier: Sequence[str]) -> str:
    """A ``soldier`` line's value for men on elephants, who are as many to one as he has seats:
    Rome's forest elephant carries one, Medieval II's three."""
    seats = re.search(r"^\s*riders\s+(\d+)", dest.mount_def(mount).raw, re.M)
    beasts = int(float(soldier[2])) if len(soldier) > 2 else 6
    return ", ".join([name, str(max(1, beasts) * (int(seats.group(1)) if seats else 1)), str(max(1, beasts)), *soldier[3:4]])


def _engines(dest: Mod, name: str, pick: str) -> dict:
    """The destination's siege engines its units have, the nearest to this one first."""
    counts = Counter(u.engine for u in dest.edu.units if u.engine and u.category == "siege")
    wanted = next(names for rx, names in _ENGINE if re.search(rx, name, re.I))
    return _choice(name, counts, [n for w in wanted for n in counts if n.lower() == w], pick)


def _gunner(dest: Mod, engine: str) -> Dict[str, str]:
    """The lines of a unit of the destination's that has the engine: what it shoots and how is
    the engine's, not the crew's."""
    u = next(u for u in dest.edu.units if u.engine == engine and u.category == "siege")
    return dict(edu.block_fields(u.raw))


def dress(dest: Mod, mount: str, owners: Sequence[str]) -> Dict[str, List[str]]:
    """The destination's mount models that have no skin for some of ``owners``, and for whom:
    the game draws none of their animals, and its riders sit in the air (seen 2026-12-26)."""
    out = {}
    for name in dest.mount_models(mount):
        e = dest.modeldb.get(name)
        have = {t.faction.lower() for t in e.main_textures} if e is not None else {""}
        if not have & {"", "default"}:
            out[name] = [o for o in owners if o.lower() not in have]
    return {k: v for k, v in out.items() if v}


def _mounts(dest: Mod, unit, kind: str, pick: str) -> dict:
    """The destination's horses (camels, elephants), the ones its cavalry of this class rides first."""
    same, alike = Counter(), Counter()
    for u in dest.edu.units:
        d = dest.mount_file.get(u.mount) if u.mount and not u.mounted_engine else None
        # a mod's wolves and boars are camels and horses to the game
        if d is not None and (d.mount_class or "").lower() == kind and (kind != "camel" or "camel" in d.type.lower()):
            same[d.type] += 1
            alike[d.type] += (u.class_type or "").lower() == (unit.class_type or "").lower()
    factions_of = set(dest.faction_cultures)
    worn = {n: len(factions_of) - len(unskinned(dest, n, factions_of)) for n in same}
    # one with a skin for most factions, since it is not known here whose the unit will be
    real = sorted(same, key=lambda n: (bool(re.search(_BEAST[kind], n, re.I)),
                                       worn[n] * 2 > max(worn.values()), alike[n], same[n]), reverse=True)
    return _choice(unit.mount, same, real[:1], pick)


def _missile(dest: Mod, name: str, thrown: bool, pick: str) -> dict:
    counts: Counter = Counter()
    for u in dest.edu.units:
        for stat in (u.stat_pri, u.stat_sec):
            if len(stat) > 5 and stat[2].strip().lower() != "no" and stat[5].strip().lower() == ("thrown" if thrown else "missile"):
                counts[stat[2].strip()] += 1
    wanted = _MISSILE.get(name.lower(), ()) if not thrown else (name.lower(), "javelin")
    for n in wanted:
        if dest.projectile_def(n) is not None and n not in counts:
            counts[n] = 0
    return _choice(name, counts, wanted, pick)


# ---------------------------------------------------------------------------
# the files

def _table(m: mesh.MeshFile, bow: bool, own: bool = False) -> None:
    """The bone table every soldier of Medieval II's carries, in place of the skeleton's own
    list: the game reads a bone's number in it as its slot (:data:`armbake.STANDARD_BONES`).

    A weapon goes from the hand to ``bone_weapon01`` and a shield from the hand to the
    forearm, as in every soldier of the plain game's: his weapon skeleton turns the first in
    his grip, and his moves are made for a shield strapped on. A string-bow skeleton takes
    this table too: slot 20 is the bone its bow rides (:mod:`unittransfer.bowbones`).

    With his ``own`` Rome animations both stay in the hand: Rome's motion holds them, and a
    weapon skeleton turning ``bone_weapon01`` would turn a pilum's point behind him."""
    at = {}
    for i, (n, _slot) in enumerate(STANDARD_BONES):
        at.setdefault(n, i)
    to = [at.get(b.lower(), 0) for b in m.bones]
    ids = bytearray(m.bone_ids)
    for i in range(0, len(ids), 4):
        ids[i + 1], ids[i + 2] = to[ids[i + 1]], to[ids[i + 2]]
    for g in () if own else m.groups:
        hand = "bone_lhand" if g.name == "shield0" or (bow and g.name == "primaryactive0") else "bone_rhand"
        if g.name in rome.PARTS.values():
            for v in set(g.indices):
                if ids[4 * v + 2] == at[hand]:
                    ids[4 * v + 2] = at["bone_lelbow" if g.name == "shield0" else "bone_weapon01"]
    m.bone_ids, m.bones, m.bone_links = bytes(ids), [n for n, _s in STANDARD_BONES], [s for _n, s in STANDARD_BONES]


#: Where the plain game's shields are in the T-pose: strapped to the outside of the left
#: forearm, the middle of the Mailed Knights' and the Town Militia's.
SHIELD_AT = (-0.75, 0.60, -0.03)


def _stance(mod: Mod, skeleton: str, bone: str) -> np.ndarray:
    """How a Rome skeleton's bone is turned as its man stands ready, as a matrix; no turn at
    all for a skeleton with no such action."""
    packs, _whose = animpack.packs_for(mod.data)
    sk = packs.skeleton(skeleton) if packs is not None and skeleton else None
    slot = next((s for i, s in sk.filled() if "ready" in skelslots.names(i, True)), None) if sk is not None else None
    if slot is None:
        return np.eye(3)
    tracks = animview.read(mod.data, skeleton, path=slot.path).tracks
    out = np.eye(3)
    at = next((i for i, t in enumerate(tracks) if t.name.lower() == bone), -1)
    while at >= 0:
        x, y, z, w = tracks[at].rot[:4] if len(tracks[at].rot) else (0.0, 0.0, 0.0, 1.0)
        out = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) @ out
        at = tracks[at].parent
    return out


def _part(m: mesh.MeshFile, name: str) -> Tuple[List[int], np.ndarray]:
    """A part's vertices: their numbers, and their places a row each."""
    at = sorted({v for g in m.groups if g.name == name for v in g.indices})
    return at, np.array([m.positions[3 * v:3 * v + 3] for v in at]).reshape(-1, 3)


def _shield_named(models: Sequence[mesh.MeshFile]) -> None:
    """The shield is ``shield0`` on every level of detail. The Nile infantry's nearest model
    calls it ``Plane01``: a part in the very place of the others' shield."""
    boxes = [(p.min(axis=0), p.max(axis=0)) for p in (_part(m, "shield0")[1] for m in models) if len(p)]
    for m in models if boxes else ():
        if any(g.name == "shield0" for g in m.groups):
            continue
        for name in {g.name for g in m.groups}:
            p = _part(m, name)[1]
            if np.abs(p.min(axis=0) - boxes[0][0]).max() < 0.05 and np.abs(p.max(axis=0) - boxes[0][1]).max() < 0.05:
                for g in m.groups:
                    g.name = "shield0" if g.name == name else g.name
                break


def _hold(source: Mod, entry, m: mesh.MeshFile, bow: bool) -> Dict[str, Optional[Tuple[np.ndarray, np.ndarray, np.ndarray]]]:
    """What a man holds otherwise in Medieval II, by part: a turn, about a point, to a point;
    None for a part he has and holds alike.

    * **A javelin.** Rome's comes to its point behind the hand and Medieval II's before it,
      and his weapon skeleton turns it over as he makes ready: as it was, a pilum was carried
      point down. One end is a point (a single vertex, no width) and the
      other is not; a spear with a spike at both is held by its long side in both games.
    * **A shield.** Rome's is held in the fist, so upright is along the forearm; Medieval II's
      is strapped on, upright across it, its face to the outside. Which way was up and out is
      read off the man himself as he stands ready in Rome, since a hoplite's hangs from the
      forearm there too. A scutum left as it was lay on its side."""
    out = {}
    at, p = _part(m, "primaryactive0")
    if at and not bow:
        z = p[:, 2]
        out["primaryactive0"] = None
        width = [float(np.ptp(p[abs(z - e) < 0.02 * np.ptp(z)][:, :2], axis=0).max()) for e in (z.min(), z.max())]
        if width[0] < 0.005 < width[1]:
            hand = np.array([p[:, 0].mean(), p[:, 1].mean(), 0.0])
            out["primaryactive0"] = (np.diag([1.0, -1.0, -1.0]), hand, hand)
    at, p = _part(m, "shield0")
    if len(at) > 3:
        turned = _stance(source, entry.animations[0].primary_skeleton if entry.animations else "",
                         m.bones[m.bone_ids[4 * at[0] + 2]].lower())
        middle = (p.min(axis=0) + p.max(axis=0)) / 2
        face = np.linalg.svd(p - p.mean(axis=0))[2][2]
        face = face if (turned @ face)[2] > 0 else -face            # to the enemy
        up = turned[1] - face * float(turned[1] @ face)
        up /= np.linalg.norm(up)
        out["shield0"] = (np.array([np.cross(face, up), face, up]), middle, np.array(SHIELD_AT))
    return out


def _turned(m: mesh.MeshFile, hold: Dict[str, Optional[Tuple[np.ndarray, np.ndarray, np.ndarray]]]) -> None:
    for name, (turn, about, to) in ((k, v) for k, v in hold.items() if v):
        at, p = _part(m, name)
        for v, place in zip(at, (p - about) @ turn.T + to if at else ()):
            m.positions[3 * v:3 * v + 3] = array("f", place)
            m.normals[3 * v:3 * v + 3] = array("f", turn @ np.array(m.normals[3 * v:3 * v + 3]))


def _dxt5(dds: bytes) -> bytes:
    """A DXT3 picture as DXT5, which is all a ``.texture`` holds besides DXT1: the colours
    are the same bits, and sixteen written alphas become eight steps and an index each."""
    if dds[84:88] != b"DXT3":
        return dds
    out = bytearray(dds)
    out[84:88] = b"DXT5"
    for at in range(128, len(dds) - 15, 16):
        bits = int.from_bytes(dds[at:at + 8], "little")
        alpha = [(bits >> 4 * i & 15) * 17 for i in range(16)]
        hi, lo = max(alpha), min(alpha)
        steps = [hi, lo] + [((7 - i) * hi + i * lo) // 7 for i in range(1, 7)] if hi > lo else [hi]
        code = sum(min(range(len(steps)), key=lambda k, a=a: abs(steps[k] - a)) << 3 * i for i, a in enumerate(alpha))
        out[at:at + 8] = bytes((hi, lo)) + code.to_bytes(6, "little")
    return bytes(out)


def _flat(size: Tuple[int, int]) -> bytes:
    """A flat normal map of ``size``, DXT5 with every smaller copy."""
    r, g, b, a = NORMAL_FLAT
    colour = r >> 3 << 11 | g >> 2 << 5 | b >> 3
    block = bytes((a, a)) + bytes(6) + struct.pack("<HHI", colour, colour, 0)
    w, h = size
    body, levels = b"", 0
    while True:
        body += block * (max(1, (w + 3) // 4) * max(1, (h + 3) // 4))
        levels += 1
        if w == h == 1:
            break
        w, h = max(1, w // 2), max(1, h // 2)
    w, h = size
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0xA1007, h, w, max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * 16, 0, levels)
    return head + struct.pack("<2I4s5I4I4x", 32, 4, b"DXT5", 0, 0, 0, 0, 0, 0x401008, 0, 0, 0) + body


def _write(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)


def _model(source: Mod, dest: Mod, entry, row: dict, mounted: str, owners: Sequence[str], data: Path) -> modeldb.ModelEntry:
    """One battle model's files written under ``data``, and its ``.modeldb`` entry."""
    packs, _whose = animpack.packs_for(dest.data)
    sk = packs.skeleton(_base(row, mounted))
    models, lods, sheets, hold = [], [], [], {}
    bow, own = _weapon(_base(row, mounted)) == "bow", "own" in row
    for rel, _distance in entry.lods:
        src = factions.read_path(source, rel)
        if src is None:
            raise ModDataError(_i18n.msg("eng.mod.is_not_there", "{name}: {rel} is not there. {missing}", name=source.name, rel=rel, missing=""))
        try:
            models.append(rome.battle_mesh(cas.read_cas(src), sk.bone_table(), row["man"], units=1))
        except cas.CasError as e:
            raise ModDataError(str(e)) from e
    _shield_named(models)
    for i, (m, (_rel, distance)) in enumerate(zip(models, entry.lods)):
        if not own:                     # Medieval II's motion holds some things otherwise
            hold = {**_hold(source, entry, m, bow), **hold}     # a part goes by the nearest model that has it
            _turned(m, hold)
        _table(m, bow, own)
        m.lod_name, m.format = f"characterlod{i}", "mesh"
        to = f"unit_models/{entry.name}_lod{i}.mesh"
        _write(data / to, meshwrite.write_mesh(m))
        lods.append((to, FAR if i == len(entry.lods) - 1 else min(int(distance), FAR)))
    worn = {t.faction: t.texture for t in entry.main_textures} or {"": rome.own_sheet(source, entry)}
    # a sheet for every faction is one for each that owns the unit
    for faction, rel in ([(f, worn[""]) for f in owners] if set(worn) == {""} else worn.items()):
        src = factions.read_path(source, rel) if rel else None
        if src is None:
            continue
        dds = _dxt5(src.read_bytes())
        h, w = struct.unpack_from("<2I", dds, 12)
        to, flat = f"unit_models/textures/{Path(rel).name.split('.')[0]}.texture", f"unit_models/textures/flat_{w}x{h}.texture"
        if not (data / to).is_file():
            _write(data / to, sprites.dds_to_texture(dds))
        if not (data / flat).is_file():
            _write(data / flat, sprites.dds_to_texture(_flat((w, h))))
        sheets.append(modeldb.Texture(faction, to, flat, ""))
    e = modeldb.ModelEntry(entry.name, 1.0, lods, sheets, [modeldb.Texture(t.faction, t.texture, t.normal, "") for t in sheets],
                           row["animations"], -1, [0.0] * 6)
    e.raw = modeltext.entry_raw(e)
    return e


# ---------------------------------------------------------------------------
# the unit's own lines

def _stat(value: str, missile: str) -> str:
    """A ``stat_pri`` or ``stat_sec`` in Medieval II's words, its numbers as they were."""
    v = [x.strip() for x in value.split(",")]
    v += [""] * (11 - len(v))
    how, sound = v[5].lower(), v[8].lower()
    if v[2].lower() != "no":
        v[2] = missile or "no"
    v[6] = ("artillery_mechanical" if how == "siege_missile" else "missile_mechanical" if how in ("missile", "thrown")
            else "melee_blade" if how == "melee" and sound in ("sword", "spear", "axe", "knife") else "melee_simple")
    v[7] = "blunt" if v[7].lower() == "no" else "piercing" if v[7].lower() == "fire" else v[7]
    return ", ".join(v)


def _block(unit, owners: Sequence[str], mount: str, missiles: Dict[str, str], pike: bool, left: List[str],
           soldier: str = "", engine: str = "", gunner: Optional[Dict[str, str]] = None) -> str:
    """The unit's ``export_descr_unit.txt`` block. What Medieval II has and Rome has not (a
    banner, what a new regiment costs, eras) is what its own units of the kind say. A siege
    unit's second weapon is its ``gunner``'s (:func:`_gunner`)."""
    get = {**dict(edu.block_fields(unit.raw)), **({"soldier": soldier} if soldier else {})}
    words = lambda key: [w.strip() for w in get.get(key, "").split(",") if w.strip()]            # noqa: E731
    horse, archer = unit.category == "cavalry", unit.class_type == "missile"
    attributes = [w for w in words("attributes") if w.split()[0] not in _DROPPED + ("general_unit", "general_unit_upgrade")]
    gone = [w for w in words("attributes") if w.split()[0] in _DROPPED]
    if gone:
        left.append(_i18n.msg("eng.romeport.left_attributes", "what Medieval II's units have no moves for: {names}", names=", ".join(gone)))
    if len(gone) + len(attributes) < len(words("attributes")):
        left.append(_i18n.msg("eng.romeport.left_general", "its place as a general's bodyguard, which belongs to the mod's own generals"))
    formation = words("formation")
    if "testudo" in formation:
        formation.remove("testudo")
        left.append(_i18n.msg("eng.romeport.left_testudo", "the testudo formation"))
    if "phalanx" in formation and not pike:
        formation[formation.index("phalanx")] = "schiltrom"
        left.append(_i18n.msg("eng.romeport.left_phalanx", "the phalanx, which only a pikeman has in Medieval II: it stands in a schiltrom instead"))
    effects = [w for w in words("mount_effect") if not w.startswith("chariot")]
    attr = lambda key: ", ".join(w for part in words(key) for w in part.split()) or "no"          # noqa: E731
    cost = words("stat_cost")
    who = ", ".join(owners)
    lines = [
        ("type", unit.type), ("dictionary", unit.dictionary), ("category", unit.category), ("class", unit.class_type),
        ("voice_type", {"heavy": "Heavy", "general": "General"}.get(get.get("voice_type", "").split("_")[0].lower(), "Light")),
        ("banner faction", "main_cavalry" if horse else "main_missile" if archer else "main_spear" if unit.class_type == "spearmen" else "main_infantry"),
        ("banner holy", "crusade_cavalry" if horse else "crusade"), ("soldier", get.get("soldier", "")),
        *[("officer", o) for o in unit.officers], ("engine", engine), ("mount", mount), ("mount_effect", ", ".join(effects)),
        ("attributes", ", ".join(dict.fromkeys(attributes + ["can_withdraw"] + ["artillery"] * bool(engine)))), ("formation", ", ".join(formation)),
        ("stat_health", get.get("stat_health", "")),
        ("stat_pri", _stat(get.get("stat_pri", ""), missiles.get("stat_pri", ""))), ("stat_pri_attr", attr("stat_pri_attr")),
        ("stat_sec", gunner["stat_sec"] if gunner else _stat(get.get("stat_sec", ""), missiles.get("stat_sec", ""))),
        ("stat_sec_attr", gunner.get("stat_sec_attr", "no") if gunner else attr("stat_sec_attr")),
        *[(k, get.get(k, "")) for k in ("stat_pri_armour", "stat_sec_armour", "stat_heat", "stat_ground", "stat_mental",
                                        "stat_charge_dist", "stat_fire_delay", "stat_food")],
        # every further regiment past the fourth in training costs a quarter more
        ("stat_cost", ", ".join(cost + ["4", str(max(10, round(int(cost[1]) / 40) * 10))])),
        ("armour_ug_levels", "0"), ("armour_ug_models", unit.soldier_model), ("ownership", who),
        ("era 0", who), ("era 1", who), ("era 2", who)]
    return "\r\n".join(f"{k:<16} {v}" for k, v in lines if v or k in ("ownership",)) + "\r\n\r\n"


_LOCK = threading.Lock()
_MADE: Dict[str, Mod] = {}


def drop_old(cache: Path, made: Dict[str, object]) -> None:
    """Clear the small mods made over a week ago, some 10 MB each, but for the ones in use
    (``made``). One that is asked for again is made again."""
    for old in cache.iterdir():
        if old.name not in made and old.stat().st_mtime < time.time() - 7 * 86400:
            shutil.rmtree(old, ignore_errors=True)


def port(source: Mod, unit_type: str, dest: Mod, picks: Optional[dict] = None) -> Port:
    """``unit_type`` of a Rome mod as a Medieval II mod to transfer into ``dest`` from.

    ``picks`` are the user's: ``{moves: {entry: id}, mount: name, missiles: {rome's: name}}``;
    what is not picked is chosen. The folder is named by everything it is made from, so a
    second plan costs nothing and what a plan showed is what is written."""
    picks = picks or {}
    unit = source.edu.by_type().get(unit_type)
    if unit is None:
        raise KeyError(_i18n.msg("eng.transfer.unit_not_found_in", "unit {unit_type} not found in {name}", unit_type=repr(unit_type), name=source.name))
    ridden = source.mount_file.get(unit.mount) if unit.mount else None
    kind = (ridden.mount_class or "").lower() if ridden is not None else ""
    if kind in ("chariot", "scorpion_cart"):
        raise ModDataError(_i18n.msg("eng.romeport.no_chariots", "{unit} fights from chariots. Medieval II has no chariot, and no movements for its team or its crew, so it stays in Rome.", unit=unit.type))
    if unit.animal:
        raise ModDataError(_i18n.msg("eng.romeport.no_animals", "{unit} leads {animal}. Medieval II still names such animals in descr_animals.txt but has no model and no movements for them, so it stays in Rome.", unit=unit.type, animal=unit.animal))
    if unit.category not in ("infantry", "cavalry", "siege") or (unit.mount and kind not in _MOUNTS) or (unit.category == "siege") != bool(unit.engine):
        raise ModDataError(_i18n.msg(
            "eng.romeport.not_yet", "{unit} cannot go into a Medieval II mod ({kind}): men on foot, on horses, camels and elephants and siege engines can.",
            unit=unit.type, kind=kind or unit.category))
    out = Port(mod=None)
    mount = engine = crew = ""
    if unit.engine:
        out.engine = _engines(dest, unit.engine, str(picks.get("engine") or ""))
        engine = out.engine["pick"]
        if not engine:
            raise ModDataError(_i18n.msg("eng.romeport.no_engine", "{unit} has a siege engine, and no unit of {mod} has one to give it.", unit=unit.type, mod=dest.name))
    if unit.mount:
        out.mount = _mounts(dest, unit, kind, str(picks.get("mount") or ""))
        if not out.mount["choices"] and kind == "camel":            # a mod with no camels
            out.mount = _mounts(dest, unit, "horse", str(picks.get("mount") or ""))
            kind = "horse"
        mount = out.mount["pick"]
        if not mount:
            raise ModDataError(_i18n.msg("eng.romeport.no_mount", "{unit} rides an animal ({kind}) that no unit of {mod} rides.", unit=unit.type, kind=kind, mod=dest.name))
        if kind == "elephant":
            crew = crewed(dest, unit.soldier_model, mount, [v.strip() for v in dict(edu.block_fields(unit.raw))["soldier"].split(",")])
    sets, by = _sets(dest), source.modeldb.by_name()
    armour = [v.strip() for v in dict(edu.block_fields(unit.raw)).get("stat_pri_armour", "").split(",")]
    shield = len(armour) > 2 and armour[2] not in ("", "0")
    chosen: List[tuple] = []
    for name in unit.model_names():
        entry = by.get(name)
        if entry is None:
            raise ModDataError(_i18n.msg("eng.bmdb.model_entry_not_found_in", "model entry {name} not found in {name2}", name=repr(name), name2=source.name))
        # an officer walks among riders as well as among men on foot
        mounted = kind or "none"
        if name in [o.lower() for o in unit.officers] and not any(_row(r, mounted) for r in sets):
            mounted = "none"
        wanted = str((picks.get("moves") or {}).get(name) or "")
        row, shown = _moves(sets, entry, mounted, shield, wanted, engine)
        if mounted == "none" and not engine:
            row = _own(source, dest, entry, sets, shown, wanted, _folder(source)) or row
        chosen.append((entry, row, mounted))
        out.moves.append(shown)
    missiles: Dict[str, str] = {}
    for key, stat in (("stat_pri", unit.stat_pri), ("stat_sec", unit.stat_sec)):
        name = stat[2].strip() if len(stat) > 5 else "no"
        if name.lower() != "no" and stat[5].strip().lower() != "siege_missile":
            shot = _missile(dest, name, stat[5].strip().lower() == "thrown", str((picks.get("missiles") or {}).get(name) or ""))
            missiles[key] = shot["pick"]
            out.missiles.append(shot)
    pike = _weapon(_base(chosen[0][1], chosen[0][2])) == "pike"
    owners = unit.ownership
    gunner = _gunner(dest, engine) if engine else None
    block = _block(unit, owners, mount, missiles, pike, out.left, crew, engine, gunner)
    mades = [m for _e, r, _m in chosen for m in r.get("own", ())]
    if mades:
        his = next(r["own"] for _e, r, _m in chosen if "own" in r)        # the soldier's, not an officer's
        out.left.append(_i18n.msg("eng.romeport.left_own", "his own animations fill {carried} of the {filled} actions of the Medieval II set they are copied onto; the rest, its paired strikes among them, stay the set's", carried=sum(m.carried for m in his), filled=sum(m.filled for m in his)))
    if not unit.mount and not engine:
        out.left += no_packs(dest)
    out.left.append(_i18n.msg("eng.romeport.left_sprites", "its far sprites: the simplest model is drawn at every distance instead"))

    # his horse and what he shoots are the destination's: its own blocks, which it finds it has
    theirs = {"descr_mount.txt": [dest.mount_def(mount)] if mount else [],
              "descr_projectile.txt": [dest.projectile_def(m) for m in dict.fromkeys([*missiles.values(), *_shots(gunner)]) if m],
              "descr_engines.txt": dest.engine_defs(engine) if engine else []}
    borrowed = {rel: "\r\n\r\n".join(b.raw.strip("\r\n") for b in blocks if b is not None) + "\r\n" for rel, blocks in theirs.items()}
    made_of = [VERSION, str(source.root), unit.raw, block, borrowed, [(e.name, r["id"], r["man"], m) for e, r, m in chosen], [x.name for x in mades],
               [[_stamp(factions.read_path(source, rel)) for rel in e.mesh_files() + e.texture_files()] for e, _r, _m in chosen]]
    key = hashlib.sha1(json.dumps(made_of, default=str).encode("utf-8")).hexdigest()[:16]
    name = _folder(source)
    with _LOCK:
        root = config.cache_dir("romeport") / key / name
        if not (root / "data").is_dir():
            shutil.rmtree(root.parent, ignore_errors=True)
            _make(source, dest, unit, chosen, owners, {**borrowed, "export_descr_unit.txt": block}, root.with_name(name + ".part") / "data")
            config.replace(root.with_name(name + ".part"), root)
            _MADE.pop(key, None)
            drop_old(root.parent.parent, _MADE)
        if key not in _MADE:
            if len(_MADE) > 32:
                _MADE.clear()
            _MADE[key] = Mod(root)
        out.mod = _MADE[key]
    return out


def _shots(gunner: Optional[Dict[str, str]]) -> List[str]:
    """What a siege unit's engine shoots."""
    v = [x.strip() for x in (gunner or {}).get("stat_sec", "").split(",")]
    return [v[2]] if len(v) > 2 and v[2].lower() != "no" else []


def _stamp(path: Optional[Path]):
    st = path.stat() if path is not None else None
    return (st.st_size, st.st_mtime_ns) if st else None


def _make(source: Mod, dest: Mod, unit, chosen: List[tuple], owners: Sequence[str], texts: Dict[str, str], data: Path) -> None:
    for rel, body in texts.items():
        _write(data / rel, body.encode("latin-1", "replace"))
    loc = source.loc.get(unit.dictionary) or localization.LocEntry(unit.type)
    clean = lambda s: "\n".join(ln.strip("\t ") for ln in (s or "").splitlines()).strip()         # noqa: E731
    text = localization.upsert_record(f"{localization.NOT}\r\n", unit.dictionary, clean(loc.name) or unit.type,
                                      clean(loc.descr), clean(loc.descr_short))
    _write(data / "text" / "export_units.txt", text.encode("utf-16"))
    entries = [_model(source, dest, e, row, mounted, owners, data) for e, row, mounted in chosen]
    db = modeldb.ModelDb(header_ints=[3, 0, 0, 0, 0, len(entries) + 1, 0, 0], blank_raw=modeltext.BLANK_RAW, entries=entries, trailing="\n")
    db.write(data / "unit_models" / "battle_models.modeldb")
    mades = [m for _e, r, _m in chosen for m in r.get("own", ())]
    if mades:                           # the transfer brings them as it brings any mod's
        animcross.write(mades, data, dest.data)
    # what the faction map reads: Rome's factions, their cultures and their names
    for rel, path in (("descr_sm_factions.txt", source.data / "descr_sm_factions.txt"), ("text/expanded.txt", source.expanded_path)):
        path = source.game_or(path)
        if path.is_file():
            _write(data / rel, path.read_bytes())
    for faction in owners:
        for folder, name, path in (("units", f"#{unit.dictionary}.tga", source.find_unit_card(unit, faction)),
                                   ("unit_info", f"{unit.dictionary}_info.tga", source.find_unit_info(unit, faction))):
            if path is not None:
                _write(data / "ui" / folder / faction / name, path.read_bytes())
