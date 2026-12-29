r"""Every animation a model has, for the Models viewer, straight from the packs (Phase 80).

Phase 55's viewer played what ``descr_skeleton.txt`` names and the mod ships
loose, which for DaC was 1 753 of 15 661 and for most mods nothing. The game
plays the packs, so the viewer does too now:

* **the skeletons** come from the model's modeldb entry, one set per mount
  type (``none``, ``horse``, ``camel``...), each a primary and a secondary
  skeleton and the weapon skeletons of each;
* **the actions** are the filled slots of each skeleton **in
  ``skeletons.dat``**, named by Phase 78's table and grouped by family, with
  the frame count, duration, distance and speed of each out of its
  ``pack.dat`` entry, and the slot's impact frame, turn limits and sound
  events;
* **the keys** are read straight out of ``pack.dat`` and given the packed
  skeleton's bones (:func:`read`). A loose file at the same path is still
  preferred, as the game may prefer it too (Phase 82's question 6).

A mod with no pack of its own plays vanilla's, as the game does, and the view
says so. A skeleton the packs have not got falls back to Phase 55's chain,
``descr_skeleton.txt`` and loose files only.

80b adds the unit as the game assembles it:

* **the weapon skeletons** (:func:`add_weapons`). A weapon skeleton is two or
  three bones rooted at a hand (``bone_Rhand``, ``bone_weapon01``), its root's
  pivot where that hand is in the T-pose. Its action for the body's slot, or
  its ``default`` when that slot is empty, is resampled onto the body's keys
  and its bones hung under the body's hand, so a mesh weighted to
  ``bone_weapon01`` (1 066 of ROCSS's 1 800 soldier meshes) moves its weapon
  with the arm instead of with the pelvis;
* **the mount** (:func:`mounts_for`): the mounts a rider's units ride, out of
  the EDU and ``descr_mount.txt``, each with its model and ``rider_offset``,
  where the rider sits relative to the mount's root bone;
* **a ``.cas`` model** (:func:`cas_view`), played by the skeleton its
  ``descr_model_strat.txt`` entry names;
* **the same action in another mod** (:func:`compare`), for the side-by-side
  view a port is checked with.
"""
from __future__ import annotations

import math
import re
import struct
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from . import animpack, casanim, skelslots, slotneeds
from . import i18n as _i18n

#: An event's type, as descr_skeleton.txt's event files use them.
EVENT_TYPES = {1: "sound", 2: "sound bank", 3: "shockwave", 4: "voice", 5: "ambient"}

#: The last slot, ``default``, filled in every skeleton: what a weapon plays
#: when its slot for the body's action is empty.
DEFAULT_SLOT = animpack.SKELETON_SLOTS - 1


#: The packs a mod plays, its own or vanilla's: :func:`animpack.packs_for`.
packs_for = animpack.packs_for


def _summary(packs: animpack.Packs, fid, entry: animpack.PackEntry, scale: float = 0.0) -> dict:
    """The index record's counts and the entry's eight summary floats, which
    are its last 40 bytes but the mask. ``scale``, the playing skeleton's,
    rescales the distance and speed of a copy baked at another scale.

    Some valid game packs use a NaN in an unused summary field.  JavaScript's
    JSON parser rejects Python's ``NaN`` spelling, so leave that display value
    absent instead of making the whole action list unreadable.
    """
    fid.seek(entry.offset + entry.size - 40)
    s = struct.unpack("<8f", fid.read(32))
    k = (scale / entry.scale) if scale and entry.scale else 1.0
    value = lambda n: round(n, 3) if math.isfinite(n) else None
    return {"frames": entry.frames, "duration": value(s[0]), "distance": value(s[1] * k),
            "speed": value(s[5] * k)}


def _truly_loose(p: Path) -> bool:
    """A loose ``.cas``, not an unpacked pack entry left under a ``.cas`` name
    (DaC has 11 568 of those, byte for byte what the pack holds, so reading
    the pack is the same and needs no unpacked skeleton). Five bytes and the
    size tell them apart."""
    try:
        size = p.stat().st_size
        with open(p, "rb") as f:
            head = f.read(5)
    except OSError:
        return False
    if len(head) < 5:
        return False
    nf, nq, npb = struct.unpack("<HHB", head)
    return not (nf and nq and size == animpack.anim_size(nf, nq, npb))


def _deg(v: int) -> float:
    return round(v * 180.0 / 32768, 1)


def skeleton_view(data_dir, name: str, packs: Optional[animpack.Packs],
                  loose: Optional[dict] = None) -> dict:
    """One skeleton's actions, a row per filled slot."""
    sk = packs.skeleton(name) if packs is not None else None
    if sk is None:
        return {"skeleton": name, "packed": False}
    root = Path(data_dir)
    loose = casanim.loose_index(root) if loose is None else loose
    rows = []
    with open(packs.anims.dat_path, "rb") as fid:
        for i, s in sk.filled():
            label = skelslots.label(i, sk.rome)
            first = (skelslots.names(i, sk.rome) or ("",))[0]
            row = {"slot": i, "action": label, "family": skelslots.family(first) if first else "other",
                   "path": s.path, "file": s.path.replace("\\", "/").rsplit("/", 1)[-1],
                   "impact_frame": s.impact_frame, "turn": [_deg(s.min_turn), _deg(s.max_turn)],
                   "events": [{"type": EVENT_TYPES.get(e.type, str(e.type)), "name": e.name,
                               "start": e.start, "end": e.end} for e in s.events]}
            # the copy this skeleton plays: its path at its scale
            entry = animpack.resolve_slot(packs.anims, s.path, sk.scale) if packs.anims is not None else None
            if entry is not None:
                row.update(_summary(packs, fid, entry, sk.scale))
            hit, _how = casanim.find(root, s.path, loose)
            if hit is not None and _truly_loose(hit):
                row["rel"] = hit.relative_to(root).as_posix()
            row["playable"] = entry is not None or "rel" in row
            rows.append(row)
    return {"skeleton": name, "packed": True, "bones": len(sk.bones),
            "speeds": [round(v, 3) for v in sk.speeds], "actions": rows,
            "needs": None if sk.rome else slotneeds.view(i for i, _s in sk.filled()),
            "playable": sum(1 for r in rows if r["playable"])}


def soldier_of(mod, unit_type: str):
    """The model entry a unit's soldier line names, lower case, or None.

    The soldier line's entry is the only one the engine animates a unit
    from; an armour_ug_models entry is a mesh swap whose own skeletons are
    never played (2026-11-26: Falas Lords' falas_lords lists a bow skeleton,
    its soldier orc_key_host_upg0 a swordsman's)."""
    want = (unit_type or "").strip().lower()
    if not want:
        return None
    for u in mod.edu.units:
        if (u.type or "").lower() == want:
            return (u.soldier_model or "").lower() or None
    return None


def entry_view(data_dir, entry) -> dict:
    """What the viewer's picker offers for a modeldb entry: its skeleton sets,
    and each skeleton's actions once."""
    sets = [{"mount": a.mount_type, "primary": a.primary_skeleton,
             "secondary": a.secondary_skeleton,
             "primary_weapons": list(a.pri_weapons), "secondary_weapons": list(a.sec_weapons)}
            for a in entry.animations]
    return sets_view(data_dir, sets)


#: A rider's weapon, by a word of his skeleton's name, and the foot skeletons
#: that carry it, tried in order (vanilla's and the mods' common names).
_FOOT_BY_WEAPON = (("crossbow", ("MTW2_Crossbow",)), ("bow", ("MTW2_Bowman", "MTW2_Fast_Bowman")),
                   ("javelin", ("MTW2_Javelinman", "MTW2_Fast_Javelin")), ("lance", ("MTW2_Spear",)),
                   ("spear", ("MTW2_Spear",)), ("sword", ("MTW2_Swordsman", "MTW2_Fast_Swordsman")),
                   ("axe", ("MTW2_Mace",)), ("mace", ("MTW2_Mace",)))


def foot_skeleton(data_dir, rider: str) -> str:
    """The foot skeleton a rider stands on when he is shown off his horse (the
    card maker's Mounted off, 2026-11-25): his own name without its rider's
    mark (MTW2_HR_Crossbow is MTW2_Crossbow), else one carrying his weapon,
    else a man with a mace. '' when the packs have none of them."""
    packs, _whose = packs_for(data_dir)
    if packs is None or packs.skels is None:
        return ""
    have = {n.lower(): n for n in packs.skeleton_names()}
    low = (rider or "").lower()
    tries = [re.sub(r"_hr(?=_|$)|(?<=_)hr_|_horse|_mounted|_rider|_cav(alry)?(?=_|$)", "", low)]
    tries += [n for word, names in _FOOT_BY_WEAPON if word in low for n in names]
    tries += ["MTW2_Mace", "MTW2_Swordsman", "MTW2_Spear"]
    return next((have[t.lower()] for t in tries if t and t.lower() != low and t.lower() in have), "")


def sets_view(data_dir, sets: List[dict]) -> dict:
    """The picker for any list of skeleton sets: each skeleton's actions once,
    the weapon skeletons' included."""
    packs, whose = packs_for(data_dir)
    names: List[str] = []
    for st in sets:
        for n in [st.get("primary"), st.get("secondary")] + list(st.get("primary_weapons") or []) \
                + list(st.get("secondary_weapons") or []):
            if n and n.lower() not in {x.lower() for x in names}:
                names.append(n)
    loose = casanim.loose_index(data_dir) if Path(data_dir).is_dir() else {}
    skels = {n.lower(): skeleton_view(data_dir, n, packs, loose) for n in names}
    # a skeleton the packs have not got: Phase 55's chain, loose files only
    missing = [n for n in names if not skels[n.lower()]["packed"]]
    if missing:
        old = {s["skeleton"].lower(): s for s in casanim.actions_view(data_dir, missing)["skeletons"]}
        for n in missing:
            o = old.get(n.lower(), {})
            skels[n.lower()].update(text_only=True, found=o.get("found", False),
                                    actions=[{"action": x["action"], "file": x["file"],
                                              "rel": x["rel"], "playable": bool(x["rel"]),
                                              "family": skelslots.family(x["action"])}
                                             for x in o.get("actions", [])])
    from .launchcheck import no_animdb
    return {"packs": whose, "no_animdb": no_animdb(Path(data_dir).parent),
            "sets": sets, "skeletons": skels,
            "families": [{"id": f, "label": label} for f, label, _rx in skelslots.FAMILIES]}


def read(data_dir, skeleton: str, path: str = "", rel: str = "",
         weapons: Sequence[str] = (), slot: Optional[int] = None) -> casanim.Animation:
    """One action's keys: the loose file ``rel`` under ``data/`` when given,
    else the pack entry ``path`` with its packed skeleton's bones; with the
    ``weapons`` skeletons' bones added for ``slot`` (:func:`add_weapons`)."""
    root = Path(data_dir)
    if rel:
        anim = casanim.read_anim(root / rel, skeleton, root)
    else:
        packs, _whose = packs_for(root)
        if packs is None or packs.anims is None:
            raise casanim.AnimError(_i18n.msg("eng.animview.this_mod_has_no_animation_pack", "this mod has no animation pack, and vanilla's was not found"))
        sk = packs.skeleton(skeleton)
        if sk is None:
            raise casanim.AnimError(_i18n.msg("eng.animview.the_skeleton_pack_has_no", "the skeleton pack has no {skeleton}", skeleton=repr(skeleton)))
        got = packs.animation_for(path, sk.scale)
        if got is None:
            raise casanim.AnimError(_i18n.msg("eng.animview.pack_idx_has_no", "pack.idx has no {path}", path=repr(path)))
        anim = casanim.read_packed_bytes(got[0], path, sk.bone_table(), skeleton, rescale=got[1])
    anim.weapons = add_weapons(root, anim, weapons, slot) if weapons else []
    return anim


# ---------------------------------------------------------------------------
# 80b: the weapon skeletons


def weapon_slot(ws: animpack.PackedSkeleton, slot: Optional[int]) -> Optional[int]:
    """Which of a weapon skeleton's slots plays with the body's ``slot``: the
    same slot when it is filled, else ``default``, else its first filled one.
    (Read off the files, not proven in game: a weapon skeleton fills a handful
    of slots, ``default`` always, and the bow's its draw, hold and release.)"""
    if slot is not None and 0 <= slot < len(ws.slots) and ws.slots[slot] is not None:
        return slot
    if ws.slots[DEFAULT_SLOT] is not None:
        return DEFAULT_SLOT
    filled = ws.filled()
    return filled[0][0] if filled else None


def weapon_place(v: Sequence[float], bone: int, keep: bool = False) -> Tuple[float, float, float]:
    """Where the game puts a weapon's bone that its action keys at ``v``.

    The game turns the place a weapon's action keys before it hangs the bone on
    the hand: x and z for the first bone after the hand (``bone`` 1), y and z for
    the ones after it. Turns are taken as they are, and so is the rest place of a
    bone the action gives none. Seen in a battle on 2026-12-27: a sword keyed to
    stay at the hip was drawn 74 cm out to the man's side. ``keep`` goes the
    other way: what to key for a bone to be at ``v``."""
    x, y, z = v
    if bone > 1:
        return (-x, z, y)
    return (z, y, -x) if keep else (-z, y, x)


def add_weapons(data_dir, anim: casanim.Animation, weapons: Sequence[str],
                slot: Optional[int]) -> List[dict]:
    """Hang each weapon skeleton's bones under the body's, keyed on the body's
    key times, and say what was done with each.

    A weapon skeleton's first bone is a hand (or the torso, an elbow) and is
    not added: the body already has it, and its place is the body's. Every
    bone after it is added under that bone of the body, keyed from the weapon
    action, looped where the weapon action is shorter (a ``default`` is often
    one frame). A bone the body already has is left to the body, so a second
    weapon skeleton naming ``bone_weapon01`` does not fight the first."""
    packs, _whose = packs_for(data_dir)
    if packs is None or packs.anims is None:
        return [{"skeleton": w, "error": _i18n.msg("eng.animview.no_skeleton_pack", "no skeleton pack")} for w in weapons if w]
    report: List[dict] = []
    have = {t.name.lower(): i for i, t in enumerate(anim.tracks)}
    times = list(anim.key_times) or [0.0]
    for w in weapons:
        if not w:
            continue
        ws = packs.skeleton(w)
        if ws is None:
            report.append({"skeleton": w, "error": _i18n.msg("eng.animview.not_in_the_skeleton_pack", "not in the skeleton pack")})
            continue
        at = weapon_slot(ws, slot)
        if at is None:
            report.append({"skeleton": w, "error": _i18n.msg("eng.animview.fills_no_slot", "fills no slot")})
            continue
        path = ws.slots[at].path
        got = packs.animation_for(path, ws.scale)
        if got is None:
            report.append({"skeleton": w, "error": _i18n.msg("eng.animview.pack_idx_has_no", "pack.idx has no {path}", path=repr(path))})
            continue
        try:
            wa = casanim.read_packed_bytes(got[0], path, ws.bone_table(), w, rescale=got[1])
        except casanim.AnimError as exc:
            report.append({"skeleton": w, "error": str(exc)})
            continue
        # wa.tracks: 0 the Scene Root, 1 the weapon skeleton's root, then its bones
        if len(wa.tracks) < 3:
            report.append({"skeleton": w, "error": _i18n.msg("eng.animview.has_no_bone_past_its_root", "has no bone past its root")})
            continue
        root = wa.tracks[1].name
        if root.lower() not in have:
            report.append({"skeleton": w, "error": _i18n.msg("eng.animview.hangs_off_which_the_body_has", "hangs off {root}, which the body has not got", root=root)})
            continue
        into = {1: have[root.lower()]}
        samples = [casanim.sample_to_end(wa, t) for t in times]
        added = []
        for i in range(2, len(wa.tracks)):
            t = wa.tracks[i]
            if t.name.lower() in have:
                into[i] = have[t.name.lower()]
                continue
            tr = casanim.Track(t.name, into.get(t.parent, into[1]), t.pivot)
            for smp in samples:
                tr.rot.extend(smp[i]["rot"])
                at_ = weapon_place(smp[i]["pos"], i - 1) if t.pos_keys else smp[i]["pos"]
                tr.pos.extend(p - q for p, q in zip(at_, t.pivot))
            into[i] = len(anim.tracks)
            have[t.name.lower()] = len(anim.tracks)
            anim.tracks.append(tr)
            added.append(t.name)
        report.append({"skeleton": w, "slot": at, "action": skelslots.label(at),
                       "path": path, "hangs_off": root, "bones": added})
    return report


# ---------------------------------------------------------------------------
# 80b: the mount


_NUM = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def rider_offsets(raw: str) -> List[List[float]]:
    """Every ``rider_offset x, y, z`` of a descr_mount.txt block, in order: an
    elephant lists one per rider (``riders``), the first the driver's."""
    out = []
    for line in raw.splitlines():
        line = line.split(";", 1)[0].strip()
        if line.lower().startswith("rider_offset"):
            nums = _NUM.findall(line[len("rider_offset"):])
            if len(nums) >= 3:
                out.append([float(x) for x in nums[:3]])
    return out


def rider_offset(raw: str) -> Optional[List[float]]:
    """The first ``rider_offset x, y, z`` of a descr_mount.txt block."""
    offs = rider_offsets(raw)
    return offs[0] if offs else None


def mounts_for(mod, entry, mount: str = "") -> dict:
    """The mounts a rider entry can be shown on: first those its own units ride
    (EDU ``soldier`` this entry, ``mount`` that type), then every other mount
    of the class its skeleton sets are for. Each with its modeldb entry, its
    skeleton and its ``rider_offset``. ``mount`` (a descr_mount.txt type) is
    listed whatever the entry's skeletons are: a cavalry unit's model may carry
    foot skeletons only, and the card maker still sets it on its mount."""
    riders = [a for a in entry.animations if (a.mount_type or "none").lower() != "none"]
    want = (mount or "").strip().lower()
    if not riders and not want:
        return {"mounts": [], "classes": []}
    classes = {a.mount_type.lower() for a in riders}
    me = entry.name.lower()
    ridden = {}
    for u in mod.edu.units:
        if (u.soldier_model or "").lower() == me and u.mount:
            ridden.setdefault(u.mount.lower(), []).append(u.type)
    db = mod.model_view.by_name()
    rows = []
    for m in mod.mount_file.mounts:
        units = ridden.get(m.type.lower(), [])
        if not units and (m.mount_class or "").lower() not in classes and want not in (m.type.lower(), (m.model or "").lower()):
            continue
        model = db.get((m.model or "").lower())
        if model is None:
            continue
        off = rider_offset(m.raw)
        skel = next((a.primary_skeleton for a in model.animations if a.primary_skeleton), "")
        rows.append({"type": m.type, "class": m.mount_class, "entry": model.name,
                     "skeleton": skel, "offset": off or [0.0, 0.0, 0.0],
                     "offset_given": off is not None, "offsets": rider_offsets(m.raw), "units": units})
    rows.sort(key=lambda r: (not r["units"], r["type"].lower()))
    return {"mounts": rows, "classes": sorted(classes)}


# ---------------------------------------------------------------------------
# 80b: a .cas model


def _norm(p: str) -> str:
    p = p.replace("\\", "/").lower().lstrip("/")
    return p[5:] if p.startswith("data/") else p


def cas_view(mod, rel: str) -> dict:
    """The picker for a strat ``.cas``: the skeleton each descr_model_strat.txt
    entry that draws it names, one set each. With none, every ``strat_``
    skeleton in the pack is offered, and the view says it is a guess.

    A set carries the entry's ``scale``, which the game multiplies the model's
    vertices by, and the skeleton's own (``skel_scale``), which its bones' places
    are at already. A guess is taken at the skeleton's scale."""
    from .stratscene import _scale
    packs, _whose = packs_for(mod.data)

    def skel_scale(name: str) -> float:
        sk = packs.skeleton(name) if packs else None
        return sk.scale if sk is not None and sk.scale > 0 else 1.0

    key = _norm(rel)
    sets, seen = [], set()
    try:
        entries = mod.strat_models.entries
    except Exception:           # a mod with no descr_model_strat.txt, or one that will not parse
        entries = []
    for e in entries:
        if not e.skeleton or not any(_norm(p) == key for p in e.models):
            continue
        scale = _scale(e)
        if (e.skeleton.lower(), scale) not in seen:
            seen.add((e.skeleton.lower(), scale))
            sets.append({"mount": "none", "primary": e.skeleton, "secondary": "",
                         "primary_weapons": [], "secondary_weapons": [], "entry": e.name,
                         "scale": scale, "skel_scale": skel_scale(e.skeleton)})
    guessed = False
    if not sets:
        names = [n for n in (packs.skeleton_names() if packs else []) if n.lower().startswith("strat_")]
        sets = [{"mount": "none", "primary": n, "secondary": "", "primary_weapons": [],
                 "secondary_weapons": [], "entry": "",
                 "scale": skel_scale(n), "skel_scale": skel_scale(n)} for n in names]
        guessed = bool(sets)
    out = sets_view(mod.data, sets)
    out["guessed"] = guessed
    return out


# ---------------------------------------------------------------------------
# 80b: side by side


def compare(here_dir, there_dir, skeleton: str, slot: int) -> dict:
    """The same skeleton's ``slot`` in another mod: whether it has that
    skeleton and that slot, the path it plays there, and whether the two
    animations and the two skeletons' bones are the same bytes."""
    pa, _w = packs_for(here_dir)
    pb, whose = packs_for(there_dir)
    a = pa.skeleton(skeleton) if pa else None
    b = pb.skeleton(skeleton) if pb else None
    out = {"skeleton": skeleton, "slot": slot, "action": skelslots.label(slot),
           "packs": whose, "has_skeleton": b is not None}
    if b is None:
        return out
    out["same_bones"] = a is not None and [x.to_bytes() for x in a.bones] == [x.to_bytes() for x in b.bones]
    sa = a.slots[slot] if a is not None and 0 <= slot < len(a.slots) else None
    sb = b.slots[slot] if 0 <= slot < len(b.slots) else None
    out["has_slot"] = sb is not None
    if sb is None:
        return out
    out["path"] = sb.path
    out["same_path"] = sa is not None and sa.path.lower() == sb.path.lower()
    da = pa.animation_for(sa.path, a.scale) if sa is not None and pa.anims is not None else None
    db = pb.animation_for(sb.path, b.scale) if pb.anims is not None else None
    out["playable"] = db is not None
    out["same_bytes"] = da is not None and db is not None and da == db
    entry = animpack.resolve_slot(pb.anims, sb.path, b.scale) if pb.anims is not None else None
    if entry is not None:
        with open(pb.anims.dat_path, "rb") as fid:
            out.update(_summary(pb, fid, entry, b.scale))
    return out
