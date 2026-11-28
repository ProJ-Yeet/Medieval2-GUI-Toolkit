r"""A weapon hidden at rest, shown where its actions bring it back (Phase 128h).

A modder's way to have a weapon (a lightsaber blade, a sword in its sheath)
only in some actions: the weapon's part weighted to a weapon bone
(``bone_weapon01``), and that bone's rest place and the part both moved far
off, so the weapon is out of sight wherever no weapon animation moves the bone
back. Death actions included, which do not take weapon animations well. The
actions that show it carry a weapon animation that moves the bone back by the
same distance.

What the packs hold, measured: a weapon skeleton (``MTW2_Sword_Primary``) is
the hand, at its world rest place, and ``bone_weapon01`` under it. Each packed
bone carries its pivot (relative to its parent) and a 3x4 inverse rest matrix,
whose translation is minus the bone's world rest place. A model's vertices sit
at that rest pose, the pelvis at the origin (``mesh.py``). Packed position
keys are absolute, pivot included (``animloose``), and a bone with no position
track sits on its pivot.

So, one job and one Undo for a model entry (:func:`plan`, through
:func:`animkit.apply_kit`):

* a copy of each of its LODs, the chosen parts weighted wholly to the bone and
  moved by ``d``;
* a copy of the weapon skeleton with that bone's pivot moved by ``d`` and its
  matrix by ``-d``; every action that keys the bone's position shifted with
  it, so it stays hidden; and the chosen actions given a weapon animation that
  brings it back by ``-d``, the skeleton's default action where they have
  none of their own;
* the model entry pointed at both copies.
"""
from __future__ import annotations

import copy
from array import array
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import animkit, animloose, animpack, animslot, casanim, mesh, modeldb
from . import i18n as _i18n

OFFSET = (0.0, -50.0, -50.0)
BONE = "bone_weapon01"
#: the action families that show the weapon unless told otherwise: in a
#: fight, charging and braced it is in the hand (128h, seen in the game)
SHOW_FAMILIES = ("attack", "defend", "charge", "brace")
#: and the engaged stance between strikes, its steps, and the moves into and
#: out of a fight (the families count them as standing and moving)
SHOW_NAMES = r"^(ready|shuffle_|step_|advance|retreat|combat_jog)|_to_ready$"


def show_slots(mod, entry: str, families: Sequence[str] = SHOW_FAMILIES, names: str = SHOW_NAMES) -> List[int]:
    """The slots of the entry's body skeleton in ``families`` or whose action
    name matches ``names``, filled."""
    import re
    from . import skelslots
    e = mod.modeldb.by_name().get((entry or "").lower())
    if e is None or not e.animations:
        return []
    _e, sk = animslot._skeleton(animslot._own(mod.data), e.animations[0].primary_skeleton)
    return [i for i, _s in sk.filled() if skelslots.family(skelslots.label(i)) in families
            or (names and re.search(names, skelslots.label(i)))]


class RestError(ValueError):
    pass


# ---------------------------------------------------------------------------
# the model

def parts(mod, entry: str) -> dict:
    """A model entry's LOD 0 parts, each with the bone most of it follows,
    its weapon skeletons, and whether its model has the weapon bones."""
    e = mod.modeldb.by_name().get((entry or "").lower())
    if e is None:
        raise RestError(_i18n.msg("eng.weaponrest.no_entry", "no model entry {entry}", entry=repr(entry)))
    rel = e.lods[0][0] if e.lods else ""
    m = mesh.read_mesh(Path(mod.data) / rel)
    out = []
    for gi, g in enumerate(m.groups):
        verts = sorted(set(g.indices))
        count: Dict[str, int] = {}
        for v in verts:
            b = m.bone_ids[v * 4 + 2] if len(m.bone_ids) == m.vertices * 4 else 255
            name = m.bones[b] if b < len(m.bones) else ""
            count[name] = count.get(name, 0) + 1
        main = max(count, key=count.get) if count else ""
        out.append({"index": gi, "name": getattr(g, "name", "") or f"part {gi}", "vertices": len(verts), "bone": main})
    return {"entry": e.name, "mesh": rel, "parts": out, "bones": list(m.bones),
            "weapon_skeletons": e.weapon_skeletons()}


def rebind(m: mesh.MeshFile, groups: Iterable[int], bone: str, offset: Sequence[float]) -> List[str]:
    """``groups``' vertices weighted wholly to ``bone`` and moved by
    ``offset``, in place. Returns notes; raises when the model has not got
    the bone, or a vertex is shared with a part left as it is."""
    names = [b.lower() for b in m.bones]
    if bone.lower() not in names:
        raise RestError(_i18n.msg("eng.weaponrest.no_bone", "the model has no bone {bone} to weight the part to", bone=bone))
    if len(m.bone_ids) != m.vertices * 4 or len(m.weights) != m.vertices * 2:
        raise RestError(_i18n.msg("eng.weaponrest.not_skinned", "the model is not skinned"))
    bi = names.index(bone.lower())
    chosen = set(groups)
    mine = {v for gi in chosen for v in m.groups[gi].indices}
    shared = mine & {v for gi, g in enumerate(m.groups) if gi not in chosen for v in g.indices}
    if shared:
        raise RestError(_i18n.msg("eng.weaponrest.shared", "{n} of the part's vertices are shared with another part, which would move with it",
                                  n=len(shared)))
    ids = bytearray(m.bone_ids)
    for v in mine:
        ids[v * 4 + 1] = ids[v * 4 + 2] = bi
        m.weights[v * 2], m.weights[v * 2 + 1] = 1.0, 0.0
        for c in range(3):
            m.positions[v * 3 + c] += offset[c]
    m.bone_ids = bytes(ids)
    return []


# ---------------------------------------------------------------------------
# the skeleton

def _shift(sk: animpack.PackedSkeleton, bone: str, d: Sequence[float], on_parent: bool) -> Tuple[int, tuple]:
    """The bone's rest place moved by ``d``: from where it was, or with
    ``on_parent`` from its parent's own place (a part that followed the hand
    then follows it exactly: the game does not turn a weapon bone's pivot
    with the hand, so a sword 8.5 cm out sat off the fist, 128h)."""
    bi = next((i for i, b in enumerate(sk.bones) if b.name.lower() == bone.lower()), -1)
    if bi < 0:
        raise RestError(_i18n.msg("eng.weaponrest.skeleton_no_bone", "the weapon skeleton has no bone {bone}", bone=bone))
    b = sk.bones[bi]
    target = (0.0, 0.0, 0.0) if on_parent and 0 <= b.parent < len(sk.bones) else tuple(b.pos)
    par = sk.bones[b.parent].matrix if 0 <= b.parent < len(sk.bones) else (0.0,) * 12
    m = list(b.matrix)
    for r in range(3):
        # the inverse rest matrix's translation is minus the world rest place
        world = -par[r * 4 + 3] + target[r] + d[r]
        m[r * 4 + 3] = -world
    b.pos = tuple(t + o for t, o in zip(target, d))
    b.matrix = tuple(m)
    return bi, target


def _deltas_of(packs, sk, slot: int, raw: bytes, anim: casanim.Animation) -> bool:
    """Whether ``raw`` was packed with root deltas: the way that gives its
    bytes back. A weapon skeleton's stand idle often shares its default's
    entry, packed as a default is, without them."""
    with_d = animslot.pack_for(packs, sk, slot, anim)
    if with_d == raw:
        return slot != animkit.DEFAULT_SLOT and not animloose._no_deltas(packs, sk)
    return False


def plan(mod, entry: str, weapon_skeleton: str, part_names: Sequence[str], show: Iterable[int],
         name: str = "", offset: Sequence[float] = OFFSET, bone: str = BONE,
         on_parent: Optional[bool] = None) -> animkit.KitPlan:
    """The whole change for one model entry, as a kit plan that
    :func:`animkit.apply_kit` writes as one job. Writes nothing."""
    d = tuple(float(v) for v in offset)
    show = sorted({int(s) for s in show})
    e = mod.modeldb.by_name().get((entry or "").lower())
    if e is None:
        p = animkit.KitPlan(mod=mod)
        p.errors.append(_i18n.msg("eng.weaponrest.no_entry", "no model entry {entry}", entry=repr(entry)))
        return p
    if weapon_skeleton.lower() not in {w.lower() for w in e.weapon_skeletons()}:
        p = animkit.KitPlan(mod=mod)
        p.errors.append(_i18n.msg("eng.weaponrest.not_its_weapon", "{entry} does not use the weapon skeleton {skeleton}",
                                  entry=e.name, skeleton=weapon_skeleton))
        return p
    name = name or f"{weapon_skeleton}_rest_{animslot._tag(e.name)}"[:63]
    p = animkit.plan_kit(mod, weapon_skeleton, name, [], entry=e.name, entry_skeleton=weapon_skeleton, allow_none=True)
    if p.errors:
        return p

    # the model: each LOD copied with the parts on the bone, moved by d
    want = {n.lower() for n in part_names}
    if not want:
        p.errors.append(_i18n.msg("eng.weaponrest.no_parts", "pick the parts that are the weapon"))
        return p
    path_map: Dict[str, str] = {}
    data = Path(mod.data)
    for li, lod in enumerate(e.lods):
        rel = lod[0]
        try:
            m = mesh.read_mesh(data / rel, layout=True)
        except (mesh.MeshError, OSError) as exc:
            p.errors.append(f"{rel}: {exc}")
            continue
        groups = [gi for gi, g in enumerate(m.groups) if (getattr(g, "name", "") or "").lower() in want]
        if li == 0 and on_parent is None:
            # the part followed the weapon bone's parent (the hand): it keeps following it exactly
            follows = {m.bones[m.bone_ids[v * 4 + 2]].lower() for gi in groups for v in m.groups[gi].indices
                       if m.bone_ids[v * 4 + 2] < len(m.bones)}
            on_parent = follows <= {"bone_rhand", "bone_lhand"}
        if not groups:
            (p.errors if li == 0 else p.notes).append(_i18n.msg("eng.weaponrest.lod_no_part", "{rel} has none of the parts {parts}",
                                                                 rel=rel, parts=", ".join(sorted(want))))
            continue
        try:
            rebind(m, groups, bone, d)
        except RestError as exc:
            p.errors.append(f"{rel}: {exc}")
            continue
        stem = rel.rsplit(".", 1)[0]
        new = f"{stem}_wbone.mesh"
        k = 2
        while (data / new).exists():
            new, k = f"{stem}_wbone{k}.mesh", k + 1
        p.extra_files.append((new, mesh.write_mesh(m)))
        path_map[rel] = new
    if p.errors:
        return p

    # the skeleton: the bone's rest place moved, every action kept true to it
    packs = animslot._own(mod.data)
    original = animkit._base(packs, weapon_skeleton)
    sk = animpack.PackedSkeleton(p.skeleton_bytes)
    try:
        bi, _target = _shift(sk, bone, d, bool(on_parent))
    except RestError as exc:
        p.errors.append(str(exc))
        return p
    default = sk.slots[animkit.DEFAULT_SLOT]
    table = original.bone_table()
    taken = set(packs.anims._names())
    mod_name = data.parent.name
    seen: Dict[bytes, str] = {}
    shown = 0
    for i in range(animpack.SKELETON_SLOTS):
        cur = sk.slots[i]
        src = cur if cur is not None else (default if i in show else None)
        if src is None:
            continue
        ent = animpack.resolve_slot(packs.anims, src.path, original.scale)
        if ent is None:
            p.errors.append(_i18n.msg("eng.animkit.pack_idx_has_no", "{mod}'s pack.idx has no {path}", mod=mod.name, path=repr(src.path)))
            continue
        raw = packs.anims.read_entry(ent)
        keyed = bi in animpack.PackedAnimation(raw).moving
        if i not in show and not keyed:
            continue                     # it sits on the pivot, now far off
        anim = animloose.to_cas(raw, table, ent.scale, src.path, bone_scale=original.scale)
        deltas = _deltas_of(packs, original, i if cur is not None else animkit.DEFAULT_SLOT, raw, anim)
        t = next(x for x in anim.tracks if x.name.lower() == bone.lower())
        t.pivot = tuple(sk.bones[bi].pos)
        if i in show:
            n = len(anim.key_times)
            base = [tuple(t.pos[k * 3:k * 3 + 3]) if t.pos_keys else (0.0, 0.0, 0.0) for k in range(n)]
            t.pos = array("f", [v - o for b in base for v, o in zip(b, d)])
            shown += 1
        blob = animloose.to_packed(animslot.on_frames(anim), sk.scale or 1.0, generate_deltas=deltas,
                                   y_compensate=animslot._climbs(i))
        row = animkit.KitRow(slot=i, action=animkit._label(i), data=blob, scale=sk.scale or 1.0, src_slot=src,
                             source=f"{mod.name}: {weapon_skeleton} / {animkit._label(i if cur is not None else animkit.DEFAULT_SLOT)}")
        if blob in seen:
            row.reuse, row.new_path = True, seen[blob]
        else:
            row.new_path = animpack._unique(f"mods/{mod_name}/data/animations/kit/{animslot._tag(name)}/"
                                            f"{animslot._tag(animkit._label(i))}.cas", taken)
            taken = set(taken) | {animpack._key(row.new_path)}
            seen[blob] = row.new_path
        row.notes.append(_i18n.msg("eng.weaponrest.shown", "shows the weapon") if i in show
                         else _i18n.msg("eng.weaponrest.kept_hidden", "keys the bone; moved with it, so the weapon stays hidden"))
        p.rows.append(row)
        nf = animpack.PackedAnimation(blob).frames
        new = animslot._retime(src, 0, 1.0, nf)
        new.path = row.new_path
        sk.slots[i] = new
    if p.errors:
        return p
    p.skeleton_bytes = sk.to_bytes()

    # the entry: the copies' paths, the new skeleton (point_entry's text)
    db = mod.modeldb
    changed = copy.copy(e)
    changed.raw = modeldb.rewrite_entry_paths(
        modeldb.rename_skeletons(e.raw, {weapon_skeleton: name}, pad=e.first_entry_pad), path_map, pad=e.first_entry_pad)
    original_entries = list(db.entries)
    try:
        db.entries = [changed if x is e else x for x in original_entries]
        p.modeldb_text = db.to_text()
    finally:
        db.entries = original_entries
    p.notes.append(_i18n.msg("eng.weaponrest.summary",
                             "{parts} on {bone}, moved {d} m in {n} model file(s); {bone} rests there in {name}, and {shown} action(s) bring it back",
                             parts=", ".join(sorted(want)), bone=bone, d=", ".join(f"{v:g}" for v in d), n=len(path_map),
                             name=name, shown=shown))
    return p
