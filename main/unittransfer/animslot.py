r"""Animations on their own: one slot of a mod's pack written, and a skeleton ported alone (Phase 86).

Phases 81 and 83 bring a unit's skeletons into another mod's packs because a
unit was transferred. This is the same engine without a unit:

* **An edit saved into the pack.** An action opened in the animation editor
  (57a), edited, is packed the way the engine packs a ``.cas`` and appended to
  ``pack.dat`` under a path of its own, and the skeleton's slot is pointed
  there. It cannot go under the old path: the game plays the first of two
  entries with one name (Phase 82's question 5), so a second copy would never
  play. Nor can the skeleton be appended again under its own name, for the
  same reason, so its entry in ``skeletons.dat`` is written again with the
  slot's path changed. ``skeletons.dat`` is small (Reforged's is 9 MB) and is
  backed up whole; ``pack.dat`` is only ever appended to.
* **One animation from another mod into a chosen slot.** The same write, the
  bytes out of the other mod's pack: as they are when the two skeletons share
  their bones (the same names, in the same order), else carried across bone
  by bone, by name, and packed again for this skeleton.
* **A skeleton ported alone**, with every animation its slots name, through
  :func:`unittransfer.animpack.plan_port`, and optionally a model entry
  pointed at it: a skeleton whose name the destination already has is added
  as ``<name>_<tag>``, and nothing plays it until an entry asks for it.

Each is one job in the transfer log and one Undo. And each keeps the mod
rebuildable where it can (Phase 84): the new animation written loose at the
path its slot names, and ``descr_skeleton.txt``'s line for the action pointed
there, so a modder who later deletes the packs to have the game rebuild them
does not lose the edit.

From a pack entry to an edit and back
-------------------------------------
:func:`unittransfer.animloose.to_cas` turns an entry into the loose animation
the engine would pack back into it; the editor's edits
(:func:`unittransfer.animedit.apply_edits`) are made to that; it is put back on
the engine's 20 frames a second (a speed change moves the keys off them); and
:func:`unittransfer.animloose.to_packed` packs it at the skeleton's scale, with
the root motion worked out as a rebuild would (none for ``default`` or a
``no_deltas`` type, the rise taken out of the two climbs). An unedited action
packs back to its own entry (``tests/test_animloose.py`` holds that on every
installed animation), so an edit changes what it says it changes. The
preview the editor plays is these same bytes read back.
"""
from __future__ import annotations

import math
import shutil
import time
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import animedit, animloose, animpack, casanim, modeldb, skelslots, skeltables
from . import i18n as _i18n
from . import modeltext
from .animedit import _qmul

DEFAULT_SLOT = animpack.SKELETON_SLOTS - 1
FRAME_TIME = animloose.FRAME_TIME


class SlotError(ValueError):
    pass


def _tag(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())[:16] or "ported"


def _own(data_dir) -> animpack.Packs:
    """The mod's own packs, or why there are none to write to."""
    packs = animpack.for_data(data_dir)
    if packs is None or packs.anims is None or packs.skels is None:
        raise SlotError(_i18n.msg("eng.animslot.this_mod_ships_no_animation_packs", "this mod ships no animation packs of its own (the game plays vanilla's), so there is no pack of its own to save into"))
    return packs


def _skeleton(packs: animpack.Packs, name: str) -> Tuple[animpack.PackEntry, animpack.PackedSkeleton]:
    e = packs.skels.first(name)
    if e is None:
        raise SlotError(_i18n.msg("eng.animslot.the_skeleton_pack_has_no", "the skeleton pack has no {name}", name=repr(name)))
    return e, animpack.PackedSkeleton(packs.skels.read_entry(e), e.name)


def _rot_bones(packs: animpack.Packs, sk: animpack.PackedSkeleton, slot: int) -> int:
    """How many bones this skeleton's animations turn: the count its slot's
    entry has, else its ``default``'s, else every bone."""
    for i in (slot, DEFAULT_SLOT):
        s = sk.slots[i] if 0 <= i < len(sk.slots) else None
        if s is not None:
            e = animpack.resolve_slot(packs.anims, s.path, sk.scale)
            if e is not None and e.rot_bones:
                return min(e.rot_bones, len(sk.bones))
    return len(sk.bones)


def _climbs(slot: int) -> bool:
    return any(n in animloose.Y_COMPENSATED for n in skelslots.names(slot))


# ---------------------------------------------------------------------------
# an animation put on a skeleton, packed

def on_frames(anim: casanim.Animation) -> casanim.Animation:
    """``anim`` keyed on the engine's frames, 0.05 s apart, an odd number of
    them (the engine drops the last of an even count). An animation already on
    them is returned as it is; one a speed change or a loose file's own rate
    moved off them is sampled onto them, holding its last pose."""
    times = list(anim.key_times)
    if not times:
        return anim
    on = all(abs(t - i * FRAME_TIME) < 1e-4 for i, t in enumerate(times))
    if on and len(times) % 2:
        return anim
    end = times[-1]
    nf = max(1, int(round(end / FRAME_TIME))) + 1
    if not nf % 2:
        nf += 1
    out = casanim.Animation(source=anim.source, version=anim.version, length=(nf - 1) * FRAME_TIME,
                            key_times=array("f", [i * FRAME_TIME for i in range(nf)]),
                            layout=anim.layout, head=anim.head, tail=None)
    out.notes = list(anim.notes)
    frames = [casanim.sample(anim, min(i * FRAME_TIME, max(end - 1e-6, 0.0))) for i in range(nf)]
    for x, tr in enumerate(anim.tracks):
        t = casanim.Track(tr.name, tr.parent, tr.pivot)
        if tr.rot_keys:
            for f in frames:
                t.rot.extend(f[x]["rot"])
        if tr.pos_keys:
            for f in frames:
                t.pos.extend(p - b for p, b in zip(f[x]["pos"], tr.pivot))
        out.tracks.append(t)
    return out


def own_place(pos, was, now) -> array:
    """A bone's position keys (offsets from its rest ``was``) for a body that
    rests it at ``now``. Half of EUR's skeletons have actions that hold a bone
    off its rest from first to last: a troll's rests its head 40 cm forward
    and its push holds it straight up. That is how the troll is built, not a
    movement, and carried over it pulled the head off a man (2026-12-26, seen
    in the game). So what the action never comes back from stays behind, and
    the movement goes over by the length of the bone. A bone that rests in the
    same place keeps its keys."""
    if not pos or math.dist(was, now) < 1e-3:
        return array("f", pos)
    keys = [pos[i:i + 3] for i in range(0, len(pos), 3)]
    held = min(keys, key=lambda p: math.hypot(*p))
    k = math.hypot(*now) / math.hypot(*was) if math.hypot(*was) > 0.03 else 1.0
    return array("f", [(p[c] - held[c]) * k for p in keys for c in range(3)])


def onto(anim: casanim.Animation, sk: animpack.PackedSkeleton, nq: int) -> Tuple[casanim.Animation, List[str]]:
    """``anim`` on ``sk``'s first ``nq`` bones, each bone's keys taken from the
    track of the same name (any case), its pivot the skeleton's own (over its
    scale, as a loose file has it). Returns it and the bones no track moved,
    which hold their bind pose."""
    have = {t.name.lower(): t for t in anim.tracks[1:]}
    out = casanim.Animation(source=anim.source, version=anim.version, length=anim.length,
                            key_times=array("f", anim.key_times), layout=anim.layout,
                            head=anim.head, tail=None)
    out.tracks.append(casanim.Track("Scene Root", -1, (0.0, 0.0, 0.0)))
    s = sk.scale or 1.0
    missing: List[str] = []
    for b in range(nq):
        bone = sk.bones[b]
        par = bone.parent + 1 if 0 <= bone.parent < b else 0
        t = casanim.Track(bone.name, par, tuple(float(v) / s for v in bone.pos))
        src = have.get(bone.name.lower())
        if src is None:
            missing.append(bone.name)
        else:
            t.rot = array("f", src.rot)
            t.pos = own_place(src.pos, src.pivot, t.pivot) if b else array("f", src.pos)
        out.tracks.append(t)
    if len(missing) == nq:
        raise SlotError(_i18n.msg("eng.animslot.none_of_this_skeletons_bones_is", "none of this skeleton's {nq} bones is in {x}: it was made for another kind of skeleton (a horse's on a camel, say), and every bone would hold still", nq=nq, x=Path(anim.source).name or 'the animation'))
    return out, missing


def root_shift(anim: casanim.Animation, sk: animpack.PackedSkeleton) -> str:
    """A note when ``anim``'s root and ``sk``'s share a name but not a rest
    height: a root's keys are offsets from its own pivot, so the unit would
    stand that much higher or lower. Mounts differ this way (a horse's root is
    its saddle at 0,0,0 with the hooves below, a camel's is 1.5 up with its
    feet at 0), and a custom skeleton can too."""
    if len(anim.tracks) < 2 or not sk.bones:
        return ""
    src, dst = anim.tracks[1], sk.bones[0]
    if src.name.lower() != dst.name.lower():
        return ""
    dy = dst.pos[1] / (sk.scale or 1.0) - src.pivot[1]
    if abs(dy) < 0.25:
        return ""
    return (f"the root bone {dst.name} rests {abs(dy):.2f} {'higher' if dy > 0 else 'lower'} here than in the "
            f"animation's own skeleton, so the unit will stand about that much "
            f"{'above' if dy > 0 else 'below'} the ground")


def pack_for(packs: animpack.Packs, sk: animpack.PackedSkeleton, slot: int,
             anim: casanim.Animation) -> bytes:
    """``anim`` (on ``sk``'s bones) packed as the engine packs a ``.cas`` for
    this skeleton's ``slot``."""
    deltas = slot != DEFAULT_SLOT and not animloose._no_deltas(packs, sk)
    return animloose.to_packed(on_frames(anim), sk.scale or 1.0, generate_deltas=deltas,
                               y_compensate=_climbs(slot))


def _same_bones(a: animpack.PackedSkeleton, b: animpack.PackedSkeleton, nq: int) -> bool:
    return len(a.bones) >= nq and len(b.bones) >= nq and all(
        x.name.lower() == y.name.lower() for x, y in zip(a.bones[:nq], b.bones[:nq]))


def _same_shape(a: animpack.PackedSkeleton, b: animpack.PackedSkeleton, nq: int, tol: float = 0.02) -> bool:
    """Whether the first ``nq`` bones of each sit within ``tol`` of each other
    from their parents. A packed action holds every bone's place, so bytes
    copied from one skeleton to another with the same bone names but other
    lengths play the first one's (2026-12-12: a man's walk on a troll)."""
    sa, sb = a.scale or 1.0, b.scale or 1.0
    return all(math.dist([v / sa for v in x.pos], [v / sb for v in y.pos]) <= tol
               for x, y in zip(a.bones[:nq], b.bones[:nq]))


def rest_of(sk: animpack.PackedSkeleton) -> Dict[str, Tuple[float, float, float]]:
    """Each bone's offset from its parent, by name (lower case), over its scale."""
    s = sk.scale or 1.0
    return {b.name.lower(): tuple(v / s for v in b.pos) for b in sk.bones}


def _depth(offsets: List[Tuple[float, float, float]], parents: List[int]) -> float:
    """How far the lowest bone sits below the first (the root) at rest."""
    at: List[Tuple[float, float, float]] = []
    for i, (o, par) in enumerate(zip(offsets, parents)):
        base = at[par] if 0 <= par < i else (0.0, 0.0, 0.0)
        at.append(tuple(base[k] + o[k] for k in range(3)))
    return max(0.0, at[0][1] - min(p[1] for p in at)) if at else 0.0


def _leg_depth(sk: animpack.PackedSkeleton, nq: int) -> float:
    """How far the lowest of the first ``nq`` bones sits below the root at rest."""
    s = sk.scale or 1.0
    bones = sk.bones[:nq]
    return _depth([tuple(v / s for v in b.pos) for b in bones], [b.parent for b in bones])


def body_shape(name: str) -> Optional[Dict[str, Tuple[float, float, float]]]:
    """A body preset's bone offsets by name (data/body_shapes.json: Divide and
    Conquer EUR's own troll, dwarf and goblin), or None for an unknown one."""
    import json
    try:
        data = json.loads((Path(__file__).parent / "data" / "body_shapes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    hit = data.get(str(name or "").lower())
    return {k: tuple(v) for k, v in hit["bones"].items()} if isinstance(hit, dict) else None


def shape_bones(sk: animpack.PackedSkeleton, shape: Dict[str, Tuple[float, float, float]]) -> None:
    """``sk``'s bones at ``shape``'s offsets, where it names them: each
    offset, and its inverse bind's translation (minus the bone's place at
    rest; every bind turn is none), over the skeleton's scale."""
    s, at = sk.scale or 1.0, []
    for i, b in enumerate(sk.bones):
        if b.name.lower() in shape:
            b.pos = tuple(v * s for v in shape[b.name.lower()])
        base = at[b.parent] if 0 <= b.parent < i else (0.0, 0.0, 0.0)
        at.append(tuple(base[k] + b.pos[k] for k in range(3)))
        m = list(b.matrix)
        m[3], m[7], m[11] = -at[-1][0], -at[-1][1], -at[-1][2]
        b.matrix = tuple(m)


def reshape_anim(anim: casanim.Animation, shape: Dict[str, Tuple[float, float, float]]) -> casanim.Animation:
    """A copy of ``anim`` on ``shape``'s bone lengths (a man's walk as a
    troll's, 2026-12-12): each bone's pivot the shape's, its motion kept, the
    root moved to the new legs (:func:`fit_root`'s rule) and each limb aimed
    as it was (:func:`fit_rest`)."""
    import copy
    a = copy.deepcopy(anim)
    tracks = a.tracks[1:]
    if not tracks:
        return a
    rest = {t.name.lower(): tuple(t.pivot) for t in tracks}
    parents = [t.parent - 1 for t in tracks]
    k0 = _depth([t.pivot for t in tracks], parents)
    src_root = tuple(tracks[0].pivot)
    for i, t in enumerate(tracks):
        if t.name.lower() in shape:
            was, t.pivot = t.pivot, tuple(shape[t.name.lower()])
            t.pos = own_place(t.pos, was, t.pivot) if i else t.pos
    k1 = _depth([t.pivot for t in tracks], parents)
    _move_root(tracks[0], src_root, k1 / k0 if k0 >= 0.1 and k1 >= 0.1 else 1.0)
    fit_rest(a, rest)
    return a


def _move_root(root: casanim.Track, src_pivot, k: float) -> None:
    """The root's keys taking it ``k`` times as far as they took it from
    ``src_pivot``, measured from its own pivot now."""
    if not root.pos_keys:
        root.pos = array("f", [src_pivot[i] * k - root.pivot[i] for i in range(3)]) if k != 1.0 else root.pos
        return
    root.pos = array("f", [(src_pivot[j % 3] + root.pos[j]) * k - root.pivot[j % 3]
                           for j in range(len(root.pos))])


def _qrot(q, v):
    """``v`` turned by ``q`` (x, y, z, w)."""
    x, y, z, w = _qmul(_qmul(q, (v[0], v[1], v[2], 0.0)), (-q[0], -q[1], -q[2], q[3]))
    return (x, y, z)


def _arc(u, v):
    """The least turn taking direction ``u`` onto ``v``, or None for no turn."""
    lu, lv = math.hypot(*u), math.hypot(*v)
    if lu < 1e-4 or lv < 1e-4:
        return None
    u, v = [c / lu for c in u], [c / lv for c in v]
    d = sum(a * b for a, b in zip(u, v))
    if d > 1 - 1e-9:
        return None
    if d < -1 + 1e-9:                       # opposite: half a turn about any side axis
        ax = (0.0, -u[2], u[1]) if abs(u[0]) < 0.9 else (-u[2], 0.0, u[0])
        n = math.hypot(*ax)
        return (ax[0] / n, ax[1] / n, ax[2] / n, 0.0)
    c = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    q = (c[0], c[1], c[2], 1.0 + d)
    n = math.sqrt(sum(x * x for x in q))
    return tuple(x / n for x in q)


def fit_rest(anim: casanim.Animation, rest: Dict[str, Tuple[float, float, float]], most: float = 45) -> int:
    """``anim``'s rotations (carried by :func:`onto` onto another skeleton of
    the same bone names) turned so each bone's limb points where ``src``'s
    does, not where the same turn sends this skeleton's: a troll's arms rest
    10 to 17 degrees from a man's, and a man's walk copied as it is aims
    them that far off (2026-12-12). Each bone gets the least turn ``A`` from
    its own rest direction to its child's in ``src``; its keys become
    ``A_parent^-1 * q * A`` and its position keys are turned by
    ``A_parent^-1``, so every bone's world turn is the source's times its own
    ``A``. ``rest`` is the source's bone offsets by name (:func:`rest_of`);
    a limb more than ``most`` degrees off is taken to be another kind of bone.
    Returns how many bones were turned."""
    tracks = anim.tracks
    kids: Dict[int, List[int]] = {}
    for i, t in enumerate(tracks):
        if t.parent is not None and t.parent >= 0:
            kids.setdefault(t.parent, []).append(i)
    turn: Dict[int, Tuple[float, float, float, float]] = {}
    for i, t in enumerate(tracks):
        # a limb's segment only: one child, both long enough to have a way to
        # point, and pointing roughly the same way. A torso with a head and two
        # clavicles keeps the troll's hunch, a head is not aimed by its jaw and
        # brow (86 to 120 degrees apart on Reforged_Troll, it looked at the sky)
        aim = kids.get(i, [])
        if len(aim) != 1 or tracks[aim[0]].name.lower() not in rest:
            continue
        d, m = tracks[aim[0]].pivot, rest[tracks[aim[0]].name.lower()]
        if math.hypot(*d) < 0.03 or math.hypot(*m) < 0.03:
            continue
        q = _arc(d, m)
        if q is not None and 2 * math.degrees(math.acos(min(1.0, abs(q[3])))) < most:
            turn[i] = q
    if not turn:
        return 0
    one = (0.0, 0.0, 0.0, 1.0)
    for i, t in enumerate(tracks):
        a = turn.get(i, one)
        pa = turn.get(t.parent, one) if t.parent is not None and t.parent >= 0 else one
        if a is one and pa is one:
            continue
        inv = (-pa[0], -pa[1], -pa[2], pa[3])
        keys = [tuple(t.rot[k * 4:k * 4 + 4]) for k in range(t.rot_keys)] or [one]
        t.rot = array("f", [c for q in keys for c in _qmul(_qmul(inv, q), a)])
        if pa is not one and t.pos_keys:
            t.pos = array("f", [c for k in range(t.pos_keys) for c in _qrot(inv, t.pos[k * 3:k * 3 + 3])])
    return len(turn)


def fit_root(anim: casanim.Animation, src: animpack.PackedSkeleton, dst: animpack.PackedSkeleton,
             nq: int) -> float:
    """``anim``'s root keys (carried by :func:`onto`) moved to ``dst``'s legs:
    its height and stride times how much deeper ``dst``'s lowest bone sits
    below its root than ``src``'s, so a man's walk on a troll stands on the
    ground. Returns the ratio, 1.0 when either has no legs to measure."""
    a, b = _leg_depth(src, nq), _leg_depth(dst, nq)
    if a < 0.1 or b < 0.1 or len(anim.tracks) < 2:
        return 1.0
    k = b / a
    s = src.scale or 1.0
    _move_root(anim.tracks[1], tuple(v / s for v in src.bones[0].pos), k)
    return k


# ---------------------------------------------------------------------------
# a plan for one slot

@dataclass
class SlotPlan:
    kind: str = ""                       # "edit" or "bring"
    mod: object = None
    skeleton: str = ""
    slot: int = -1
    action: str = ""
    old_path: str = ""
    new_path: str = ""
    data: bytes = b""                    # the entry's bytes
    scale: float = 1.0                   # its index record's scale
    reuse: bool = False                  # the pack has these bytes at new_path already
    new_slot: Optional[animpack.Slot] = None
    skeleton_bytes: bytes = b""
    loose: Optional[Tuple[str, bytes]] = None          # (rel under data/, .cas bytes)
    text_edit: Optional[Tuple[str, str]] = None        # descr_skeleton.txt, rewritten
    source: str = ""
    stamp: tuple = ()
    notes: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and bool(self.data)

    def payload(self) -> dict:
        return {"kind": self.kind, "skeleton": self.skeleton, "slot": self.slot,
                "action": self.action, "old_path": self.old_path, "new_path": self.new_path,
                "bytes": len(self.data), "reuse": self.reuse, "source": self.source,
                "frames": animpack.PackedAnimation(self.data).frames if self.data else 0,
                "loose": self.loose[0] if self.loose else "",
                "descr_skeleton": bool(self.text_edit),
                "notes": list(self.notes), "errors": list(self.errors), "ok": self.ok}


def _retime(slot: animpack.Slot, lo: int, speed: float, nf: int) -> animpack.Slot:
    """A copy of ``slot`` with its impact frame and cue frames moved by a trim
    from frame ``lo`` and a speed change, and held inside ``nf`` frames."""
    import copy
    s = copy.deepcopy(slot)
    fix = lambda f: max(0, min(nf - 1, int(round((f - lo) / (speed or 1.0)))))
    if s.impact_frame > 0:
        s.impact_frame = fix(s.impact_frame)
    for e in s.events:
        e.start, e.end = fix(e.start), fix(e.end) if e.end > 0 else e.end
    return s


def _with_cues(slot: animpack.Slot, times, edits: Dict, nf: int, after=None) -> animpack.Slot:
    """A copy of ``slot`` whose impact frame and cues go where the edits put
    their keys (:func:`animedit.moments`), with the cues of an action joined on
    (``after``: its slot and its animation) behind them. Its impact counts when
    the first has none."""
    import copy
    at = animedit.moments(times, edits)
    fix = lambda f: max(0, min(nf - 1, int(round(at(f) / FRAME_TIME))))
    s = copy.deepcopy(slot)
    if s.impact_frame > 0:
        s.impact_frame = fix(s.impact_frame)
    for ev in s.events:
        ev.start, ev.end = fix(ev.start), fix(ev.end) if ev.end > 0 else ev.end
    if after:
        other, anim = after
        end = at(len(times) - 1)
        start = end - min(float(edits["join"].get("blend") or 0), end, anim.key_times[-1])
        put = lambda f: max(0, min(nf - 1, int(round(start / FRAME_TIME + f))))
        if s.impact_frame <= 0 < other.impact_frame:
            s.impact_frame, s.impact, s.impact_dist = put(other.impact_frame), other.impact, other.impact_dist
        for ev in copy.deepcopy(other.events):
            ev.start, ev.end = put(ev.start), put(ev.end) if ev.end > 0 else ev.end
            s.events.append(ev)
    return s


def _placed(sk: animpack.PackedSkeleton, cues, nf: int) -> List[animpack.Event]:
    """The sounds and effects as the keyframe editor placed them: each ``{slot,
    i, at}``, the skeleton's own cue ``i`` of ``slot`` starting at frame ``at``."""
    import copy
    out = []
    for c in cues:
        slot, i, at = int(c["slot"]), int(c["i"]), max(0, min(nf - 1, int(c["at"])))
        there = sk.slots[slot].events if 0 <= slot < len(sk.slots) and sk.slots[slot] is not None else []
        if not 0 <= i < len(there):
            raise SlotError(_i18n.msg("eng.animslot.no_such_cue", "a sound this action does not have was moved: open the action again"))
        ev = copy.deepcopy(there[i])
        ev.start, ev.end = at, max(at, min(nf - 1, at + ev.end - ev.start)) if ev.end > 0 else ev.end
        out.append(ev)
    return out


def _slot_of(packs: animpack.Packs, join: Dict, sk: animpack.PackedSkeleton, nq: int):
    """``(slot, animation)`` of the action a join names, on ``sk``'s bones."""
    entry, src = _skeleton(packs, str(join["skeleton"])) if join.get("skeleton") else (None, sk)
    n = int(join.get("slot", -1))
    slot = src.slots[n] if 0 <= n < len(src.slots) else None
    if slot is None or not slot.path:
        raise SlotError(_i18n.msg("eng.animslot.join_is_empty", "the action to join on is empty in {name}", name=entry.name if entry else "this skeleton"))
    e = animpack.resolve_slot(packs.anims, slot.path, src.scale)
    if e is None:
        raise SlotError(_i18n.msg("eng.animslot.pack_idx_has_no", "pack.idx has no {path}", path=repr(slot.path)))
    cas = animloose.to_cas(packs.anims.read_entry(e), src.bone_table(), e.scale, slot.path, bone_scale=src.scale)
    return slot, onto(cas, sk, nq)[0]


def _finish(p: SlotPlan, packs: animpack.Packs, sk_entry: animpack.PackEntry,
            sk: animpack.PackedSkeleton, want: str, loose_anim: Optional[casanim.Animation],
            keep_rebuildable: bool) -> SlotPlan:
    """Where the bytes go, the skeleton with its slot pointed there, and the
    rebuildable copy."""
    mod_name = Path(p.mod.data).parent.name
    hit = animpack.content_index(packs, "anims").find(p.data)
    if hit is not None and hit.scale == p.scale:
        if p.old_path and animpack._key(hit.name) == animpack._key(p.old_path):
            p.errors.append(_i18n.msg("eng.animslot.s_plays_exactly_these_bytes_already", "{skeleton}'s {action} plays exactly these bytes already", skeleton=p.skeleton, action=p.action))
            return p
        p.reuse, p.new_path = True, hit.name
        p.notes.append(_i18n.msg("eng.animslot.the_pack_already_holds_these_bytes", "the pack already holds these bytes as {name}; the slot is pointed there and nothing is appended", name=hit.name))
    else:
        p.new_path = animpack._unique(want, set(packs.anims._names()))
    s = p.new_slot
    s.path = p.new_path
    sk.slots[p.slot] = s
    skeltables.rebuild(sk, packs, {p.new_path: p.data})
    p.skeleton_bytes = sk.to_bytes()
    p.stamp = animpack._stamp(packs.dir)
    if len(packs.skels.find(sk_entry.name)) > 1:
        p.notes.append(_i18n.msg("eng.animslot.the_skeleton_pack_lists_more_than", "the skeleton pack lists {name} more than once; the first copy, the one the game plays, is the one changed", name=sk_entry.name))
    if keep_rebuildable and not p.reuse:
        rel = animloose.loose_rel(mod_name, p.new_path)
        if (Path(p.mod.data) / rel).exists():
            p.notes.append(_i18n.msg("eng.animslot.is_a_file_already_it_is", "{rel} is a file already; it is left alone, and a rebuild would read it", rel=rel))
        elif loose_anim is not None:
            p.loose = (rel, casanim.write_anim(loose_anim))
        for name in skelslots.names(p.slot) or (p.action,):
            edit = animedit._assign(p.mod, p.skeleton, name, rel, full=p.new_path)
            if not isinstance(edit, str):
                p.text_edit = edit
                break
        if p.text_edit is None:
            p.notes.append(_i18n.msg("eng.animslot.descr_skeleton_txt_has_no_line", "descr_skeleton.txt has no {action} line for {skeleton} to point at the new file, so a rebuild of the packs would not keep it", action=p.action, skeleton=p.skeleton))
    return p


def from_ms3d(data: bytes, template: casanim.Animation, name: str = "") -> Tuple[casanim.Animation, List[str], List[str]]:
    """An animation from another tool as a .cas on ``template``'s bones, the
    slot's own action as the pack plays it: a .glb, or a .dae or MilkShape
    .ms3d for older tools (128d, :mod:`unittransfer.animimport`; 128f), weapon
    and shield bones kept, as GOAT does not (:mod:`unittransfer.animconvert`).
    Returns it, the template's bones the file has no joint for, which hold
    their bind pose, and what reading it did (a rest frame left out, a scale)."""
    from . import animconvert, animimport
    m, notes = animimport.read_any(data, name or "animation.ms3d", template)
    joints = {j.name.lower() for j in m.joints}
    bones = [t.name for t in template.tracks[1:] if t.name.lower() in joints]
    missing = [t.name for t in template.tracks[1:] if t.name.lower() not in joints]
    if not bones:
        raise SlotError(_i18n.msg("eng.animslot.ms3d_no_bone_of_skeleton",
                                  "{name} has none of this skeleton's bones ({bones}): it was made for another skeleton",
                                  name=name or "the .ms3d", bones=", ".join(t.name for t in template.tracks[1:4])))
    return animconvert.ms3d_to_anim(m, template, bones=bones, source=name or "animation.cas"), missing, notes


def plan_edit(mod, skeleton: str, slot: int, edits: Optional[Dict], name: str = "",
              rel: str = "", keep_rebuildable: bool = True, ms3d: bytes = b"",
              ms3d_name: str = "", into: Optional[int] = None) -> SlotPlan:
    """Save the editor's ``edits`` to ``skeleton``'s ``slot`` into the mod's
    own pack. The action edited is the pack's (what the game plays), the
    loose file ``rel`` under ``data/`` when the editor opened one, or a
    MilkShape animation dropped on the slot (``ms3d``, its bytes, 128f).
    ``name`` is the new file's name; it goes under
    ``animations/edited/<skeleton>/``. ``into`` is another slot to put it in
    (Phase 149), ``slot`` left as it is: a filled one keeps its own hit, sounds
    and turn limits, an empty one takes those of ``slot``."""
    p = SlotPlan(kind="edit", mod=mod, skeleton=skeleton, slot=int(slot),
                 action=skelslots.label(int(slot)) if 0 <= int(slot) < animpack.SKELETON_SLOTS else "")
    if not rel and not ms3d and not any((v not in (None, "", 1) if k == "speed" else v not in (None, "", [], {}, False))
                           for k, v in (edits or {}).items()):
        p.errors.append(_i18n.msg("eng.animslot.nothing_is_edited_the_slot_would", "nothing is edited: the slot would play what it plays now"))
        return p
    try:
        packs = _own(mod.data)
        sk_entry, sk = _skeleton(packs, skeleton)
        p.skeleton = sk_entry.name
        cur = sk.slots[p.slot] if 0 <= p.slot < len(sk.slots) else None
        if cur is None:
            raise SlotError(_i18n.msg("eng.animslot.leaves_empty_there_is_no_action", "{name} leaves {x} empty; there is no action to edit", name=sk_entry.name, x=p.action or p.slot))
        p.old_path = cur.path
        nq = _rot_bones(packs, sk, p.slot)
        put = p.slot if into is None else int(into)
        if not 0 <= put < len(sk.slots):
            raise SlotError(_i18n.msg("eng.animkit.no_slot", "there is no slot {slot}", slot=put))
        if rel:
            src = Path(mod.data) / rel
            if not src.is_file():
                raise SlotError(_i18n.msg("eng.animslot.is_not_a_file_in_this", "{rel} is not a file in this mod", rel=repr(rel)))
            loaded = casanim.read_anim(src, skeleton, mod.data)
            base, missing = onto(loaded, sk, nq)
            shift = root_shift(loaded, sk)
            if shift:
                p.notes.append(shift)
            if missing:
                p.notes.append(_i18n.msg("eng.animslot.of_s_bones_are_not_in", "{missing_n} of {name}'s bones are not in {name2} and hold their bind pose: {missing}{x}", missing_n=len(missing), name=sk_entry.name, name2=Path(rel).name, missing=', '.join(missing[:6]), x='...' if len(missing) > 6 else ''))
            p.source = rel
        else:
            e = animpack.resolve_slot(packs.anims, cur.path, sk.scale)
            if e is None:
                raise SlotError(_i18n.msg("eng.animslot.pack_idx_has_no", "pack.idx has no {path}", path=repr(cur.path)))
            base = animloose.to_cas(packs.anims.read_entry(e), sk.bone_table(), e.scale, cur.path,
                                    bone_scale=sk.scale)
            p.source = cur.path
            if ms3d:
                conv, missing, read_notes = from_ms3d(ms3d, base, ms3d_name)
                p.notes += read_notes
                base, _gone = onto(conv, sk, nq)
                if missing:
                    p.notes.append(_i18n.msg("eng.animslot.ms3d_bones_held", "{missing_n} of {name}'s bones are not in {name2} and hold their bind pose: {missing}{x}", missing_n=len(missing), name=sk_entry.name, name2=ms3d_name or ".ms3d", missing=", ".join(missing[:6]), x="..." if len(missing) > 6 else ""))
                p.source = ms3d_name or ".ms3d"
        after = _slot_of(packs, (edits or {}).get("join"), sk, nq) if (edits or {}).get("join") else None
        edited = animedit.apply_edits(base, edits, after and after[1])
        p.data, p.scale = pack_for(packs, sk, put, edited), sk.scale or 1.0
    except (SlotError, animpack.PackError, casanim.AnimError, animedit.EditError,
            animloose.LooseError, ValueError, TypeError) as exc:
        p.errors.append(str(exc))
        return p
    nf = animpack.PackedAnimation(p.data).frames
    p.new_slot = _with_cues(cur, base.key_times, edits or {}, nf, after) if not (rel or ms3d) else _retime(cur, 0, 1.0, nf)
    baked = (edits or {}).get("baked") or {}
    if baked.get("cues") is not None and (put == p.slot or sk.slots[put] is None):
        try:
            p.new_slot.events = _placed(sk, baked["cues"], nf)
        except (SlotError, KeyError, TypeError, ValueError) as exc:
            p.errors.append(str(exc))
            return p
    if put != p.slot:
        there = sk.slots[put]
        if there is not None:
            p.new_slot = _retime(there, 0, 1.0, nf)
        p.slot, p.action, p.old_path = put, skelslots.label(put), there.path if there is not None else ""
    impact = baked.get("impact")
    if impact is not None:
        p.new_slot.impact_frame = max(0, min(nf - 1, int(impact)))
    default = Path(ms3d_name.replace("\\", "/")).stem if ms3d and ms3d_name else Path(cur.path.replace("\\", "/")).stem + "_edited"
    stem = (name or default).strip().replace("\\", "/")
    stem = stem.rsplit("/", 1)[-1]
    if stem.lower().endswith(".cas"):
        stem = stem[:-4]
    if not stem or not animedit._SAFE.match(stem):
        p.errors.append(_i18n.msg("eng.animslot.name_the_file_with_letters_digits", "{stem}: name the file with letters, digits, _ . and -", stem=repr(stem)))
        return p
    mod_name = Path(mod.data).parent.name
    want = f"mods/{mod_name}/data/animations/edited/{p.skeleton}/{stem}.cas"
    return _finish(p, packs, sk_entry, sk, want, on_frames(edited), keep_rebuildable)


def preview_edit(mod, skeleton: str, slot: int, edits: Optional[Dict], rel: str = "",
                 ms3d: bytes = b"", ms3d_name: str = "") -> casanim.Animation:
    """What :func:`plan_edit` would write, read back as the viewer plays a
    pack entry: the preview is the bytes the game would get."""
    p = plan_edit(mod, skeleton, slot, edits, name="preview", rel=rel, keep_rebuildable=False,
                  ms3d=ms3d, ms3d_name=ms3d_name)
    if p.errors and not p.data:
        raise SlotError("; ".join(p.errors))
    packs = _own(mod.data)
    _e, sk = _skeleton(packs, skeleton)
    return casanim.read_packed_bytes(p.data, p.old_path, sk.bone_table(), skeleton)


def plan_bring(mod, skeleton: str, slot: int, source_mod, source_skeleton: str = "",
               keep_rebuildable: bool = True) -> SlotPlan:
    """``source_skeleton``'s ``slot`` in ``source_mod`` (its own packs, or
    vanilla's when it ships none) played by this mod's ``skeleton`` in the
    same slot: appended under ``animations/ported/<source>/...`` unless this
    pack holds the bytes already."""
    p = SlotPlan(kind="bring", mod=mod, skeleton=skeleton, slot=int(slot),
                 action=skelslots.label(int(slot)) if 0 <= int(slot) < animpack.SKELETON_SLOTS else "")
    source_skeleton = source_skeleton or skeleton
    try:
        packs = _own(mod.data)
        sk_entry, sk = _skeleton(packs, skeleton)
        p.skeleton = sk_entry.name
        src, whose = animpack.packs_for(source_mod.data)
        if src is None or src.anims is None or src.skels is None:
            raise SlotError(_i18n.msg("eng.animslot.has_no_animation_packs_and_vanillas", "{name} has no animation packs, and vanilla's were not found", name=source_mod.name))
        _se, ssk = _skeleton(src, source_skeleton)
        sslot = ssk.slots[p.slot] if 0 <= p.slot < len(ssk.slots) else None
        if sslot is None:
            raise SlotError(_i18n.msg("eng.animslot.s_leaves_empty", "{name}'s {name2} leaves {action} empty", name=source_mod.name, name2=_se.name, action=p.action))
        e = animpack.resolve_slot(src.anims, sslot.path, ssk.scale)
        if e is None:
            raise SlotError(_i18n.msg("eng.animslot.s_pack_idx_has_no", "{name}'s pack.idx has no {path}", name=source_mod.name, path=repr(sslot.path)))
        raw = src.anims.read_entry(e)
        cur = sk.slots[p.slot]
        p.old_path = cur.path if cur is not None else ""
        p.source = f"{source_mod.name}: {sslot.path}" + (" (vanilla's packs)" if whose == "vanilla" else "")
        nq = e.rot_bones or len(ssk.bones)
        loose_anim = animloose.to_cas(raw, ssk.bone_table(), e.scale, sslot.path, bone_scale=ssk.scale)
        if _same_bones(ssk, sk, nq):
            p.data, p.scale = raw, e.scale
            loose_anim = animloose.to_cas(raw, sk.bone_table(), e.scale, sslot.path, bone_scale=sk.scale)
        else:
            dnq = _rot_bones(packs, sk, p.slot)
            moved, missing = onto(loose_anim, sk, dnq)
            shift = root_shift(loose_anim, sk)
            if shift:
                p.notes.append(shift)
            p.data, p.scale = pack_for(packs, sk, p.slot, moved), sk.scale or 1.0
            loose_anim = on_frames(moved)
            if missing:
                held = _i18n.msg("eng.animslot.bone_s_it_does_not_move_hold",
                                 "{missing_n} bone(s) it does not move hold their bind pose: {names}",
                                 missing_n=len(missing),
                                 names=f"{', '.join(missing[:6])}{'...' if len(missing) > 6 else ''}")
                p.notes.append(_i18n.msg("eng.animslot.has_other_bones_than_here_so_held",
                                         "{name} in {mod} has other bones than {skeleton} here, so the animation "
                                         "is carried across bone by bone, by name; {held}",
                                         name=_se.name, mod=source_mod.name, skeleton=p.skeleton, held=held))
            else:
                p.notes.append(_i18n.msg("eng.animslot.has_other_bones_than_here_so",
                                         "{name} in {mod} has other bones than {skeleton} here, so the animation "
                                         "is carried across bone by bone, by name",
                                         name=_se.name, mod=source_mod.name, skeleton=p.skeleton))
    except (SlotError, animpack.PackError, casanim.AnimError, animloose.LooseError,
            ValueError, TypeError) as exc:
        p.errors.append(str(exc))
        return p
    nf = animpack.PackedAnimation(p.data).frames
    if cur is not None:
        # this skeleton's own timing for the slot, its cues and its combat
        # settings; only the impact frame is held inside the new frames
        p.new_slot = _retime(cur, 0, 1.0, nf)
        if cur.impact_frame > 0 and sslot.impact_frame > 0 and cur.impact_frame != sslot.impact_frame:
            p.notes.append(_i18n.msg("eng.animslot.the_slot_keeps_s_impact_frame", "the slot keeps {skeleton}'s impact frame, {impact_frame}; {name} strikes at frame {impact_frame2}", skeleton=p.skeleton, impact_frame=p.new_slot.impact_frame, name=source_mod.name, impact_frame2=sslot.impact_frame))
    else:
        import copy
        p.new_slot = copy.deepcopy(sslot)
        if p.new_slot.events:
            p.notes.append(_i18n.msg("eng.animslot.sound_or_effect_cue_s_of", "{events_n} sound or effect cue(s) of {name}'s slot are left out: their names are that mod's", events_n=len(p.new_slot.events), name=source_mod.name))
            p.new_slot.events = []
    mod_name = Path(mod.data).parent.name
    want = f"mods/{mod_name}/data/animations/ported/{_tag(source_mod.name)}/{animpack._tail_of(sslot.path)}"
    if p.old_path and animpack._key(p.old_path) == animpack._key(sslot.path):
        hit = animpack.resolve_slot(packs.anims, p.old_path, sk.scale)
        if hit is not None and packs.anims.read_entry(hit) == p.data:
            p.errors.append(_i18n.msg("eng.animslot.s_is_that_animation_already_byte", "{skeleton}'s {action} is that animation already, byte for byte", skeleton=p.skeleton, action=p.action))
            return p
    return _finish(p, packs, sk_entry, sk, want, loose_anim, keep_rebuildable)


# ---------------------------------------------------------------------------
# writing one

def apply(p: SlotPlan) -> dict:
    """Write ``p``: the bytes appended to ``pack.dat`` (unless reused), the
    skeleton's entry written with its slot pointed at them, and the loose
    copy and ``descr_skeleton.txt`` line. One job in the transfer log; Undo
    truncates ``pack.dat`` back and puts the rest back from the backup."""
    from . import config
    from .logutil import file_op, log

    if not p.ok:
        raise SlotError(_i18n.msg("eng.animslot.cannot_save", "cannot save: {why}", why="; ".join(p.errors) or _i18n.msg("eng.animslot.nothing_planned", "nothing planned")))
    running = animpack.game_running()
    if running:
        raise SlotError(_i18n.msg("eng.animslot.is_running_and_holds_the_packs", "{running} is running and holds the packs open; close the game first", running=', '.join(running)))
    data = Path(p.mod.data)
    packs = _own(data)
    if animpack._stamp(packs.dir) != p.stamp:
        raise SlotError(_i18n.msg("eng.animslot.the_mods_packs_changed_since_this", "the mod's packs changed since this was planned; plan it again"))
    need = len(p.data) + 2 * (packs.skels.dat_path.stat().st_size + packs.anims.path.stat().st_size) \
        + animpack.SPACE_MARGIN
    if shutil.disk_usage(packs.dir).free < need:
        raise SlotError(_i18n.msg("eng.animslot.it_needs_x_0f_mb_free", "it needs {x:.0f} MB free on that drive", x=need / 1e6))
    rel_dir = packs.dir.relative_to(data).as_posix()
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, list] = {"backed_up": [], "created": [], "appended": []}

    def keep(rel: str) -> Path:
        target = data / rel
        b = backup_root / "data" / rel
        b.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.copy2(target, b)
            manifest["backed_up"].append(rel)
            file_op("BACKUP", target, f"-> {b}")
        else:
            manifest["created"].append(rel)
        return target

    for n in (["pack.idx"] if not p.reuse else []) + ["skeletons.idx", "skeletons.dat"]:
        keep(f"{rel_dir}/{n}")
    old_pack_idx = packs.anims.path.read_bytes()
    try:
        if not p.reuse:
            c = animpack.PackedAnimation(p.data)
            entry = animpack.PackEntry(p.new_path, 0, len(p.data), p.scale, c.frames, c.rot_bones, c.pos_bones)
            rec = animpack._append(packs.anims, [(entry, p.data)], f"{rel_dir}/pack.dat")
            manifest["appended"].append(rec)
            file_op("APPEND", packs.anims.dat_path, f"+{rec['added']} bytes ({p.new_path})")
        sk_entry = packs.skels.first(p.skeleton)
        animpack.replace_entry(packs.skels, sk_entry, p.skeleton_bytes)
        file_op("WRITE", packs.skels.dat_path, f"{p.skeleton}'s {p.action} -> {p.new_path}")
    except BaseException:
        for r in manifest["appended"]:
            animpack._put_back(r, packs.anims.dat_path, packs.anims.path, old_pack_idx)
        for n in ("skeletons.idx", "skeletons.dat"):
            shutil.copy2(backup_root / "data" / rel_dir / n, packs.dir / n)
        raise
    files = [f"{rel_dir}/skeletons.dat"]
    if p.loose:
        rel, blob = p.loose
        target = keep(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
        file_op("WRITE", target, f"{len(blob)} bytes (kept rebuildable)")
        files.append(rel)
    if p.text_edit:
        rel, text = p.text_edit
        target = keep(rel)
        target.write_bytes(text.encode("latin-1"))
        file_op("WRITE", target, f"{len(text)} chars")
        files.append(rel)
    mod = p.mod
    what = "edited" if p.kind == "edit" else f"from {p.source}"
    summary = f"{p.skeleton}'s {p.action} in {mod.name}: {what}, as {p.new_path}"
    rec = {
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "models", "action": "animation into pack",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": f"{p.skeleton} / {p.action}", "resolved_type": p.new_path,
        "options": {"kind": p.kind, "slot": p.slot, "old_path": p.old_path, "source": p.source},
        "applied": True, "undone": False, "note": "", "summary": summary,
        "warnings": list(p.notes), "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("SLOT   %s, id=%s", summary, tid)
    return {"id": tid, "summary": summary, "new_path": p.new_path, "files": files,
            "notes": list(p.notes)}


# ---------------------------------------------------------------------------
# a skeleton ported alone

@dataclass
class SkeletonPort:
    port: Optional[animpack.PortPlan] = None
    loose: Optional[animloose.Rebuild] = None
    entry: str = ""                      # the model entry pointed at it
    entry_skeleton: str = ""             # the name that entry had
    modeldb_text: str = ""
    notes: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def dest_name(self) -> str:
        rows = self.port.skeletons if self.port is not None else []
        return rows[0].dest_name if rows else ""

    def payload(self) -> dict:
        return {"port": self.port.payload() if self.port is not None else None,
                "dest_name": self.dest_name,
                "loose": self.loose.payload() if self.loose is not None else None,
                "entry": self.entry, "entry_skeleton": self.entry_skeleton,
                "notes": list(self.notes), "errors": list(self.errors),
                "ok": not self.errors and self.port is not None and self.port.ok}


def plan_skeleton(mod, source_mod, name: str, entry: str = "", entry_skeleton: str = "",
                  keep_rebuildable: bool = True) -> SkeletonPort:
    """``name`` and every animation its slots name, from ``source_mod`` into
    ``mod``'s own packs, as a transfer would bring it; and, when ``entry`` is
    given, that model entry's ``entry_skeleton`` (its body or weapon skeleton
    of that name) pointed at the one the port lands as."""
    out = SkeletonPort()
    out.port = animpack.plan_port(source_mod.data, mod.data, [name], _tag(source_mod.name))
    out.errors += out.port.errors
    out.notes += out.port.notes
    if out.errors:
        return out
    row = out.port.skeletons[0]
    if row.action == "reuse":
        out.notes.append(_i18n.msg("eng.animslot.has_already_byte_for_byte_nothing", "{name} has {dest_name} already, byte for byte: nothing to bring", name=mod.name, dest_name=row.dest_name))
    elif row.action == "reuse_as":
        out.notes.append(_i18n.msg("eng.animslot.has_these_bytes_already_as", "{name} has these bytes already, as {dest_name}", name=mod.name, dest_name=row.dest_name))
    elif row.action == "rename":
        if entry:
            out.notes.append(_i18n.msg("eng.animslot.pack_has_another_skeleton_called_so",
                                       "{name}'s pack has another skeleton called {row_name}, so this one "
                                       "comes in as {dest_name}, and {entry} is pointed at it",
                                       name=mod.name, row_name=row.name, dest_name=row.dest_name, entry=entry))
        else:
            out.notes.append(_i18n.msg("eng.animslot.pack_has_another_skeleton_called_so_2",
                                       "{name}'s pack has another skeleton called {row_name}, so this one "
                                       "comes in as {dest_name}; nothing plays it until a model entry asks for it",
                                       name=mod.name, row_name=row.name, dest_name=row.dest_name))
    if keep_rebuildable and row.appends:
        out.loose = animloose.for_port(out.port, source_mod.data)
        out.notes += out.loose.notes
    if entry:
        out.entry, out.entry_skeleton, out.modeldb_text, notes, errors = point_entry(
            mod, entry, entry_skeleton, row.dest_name)
        out.notes += notes
        out.errors += errors
    return out


def point_entry(mod, entry: str, entry_skeleton: str, new_name: str) -> Tuple[str, str, str, List[str], List[str]]:
    """Model entry ``entry``'s skeleton ``entry_skeleton`` (its first body
    skeleton when not given; a weapon skeleton works too) renamed to
    ``new_name``: ``(entry, old name, the whole modeldb text, notes, errors)``.
    The text is "" when there is nothing to change. Writes nothing."""
    e = mod.modeldb.by_name().get(entry.lower())
    if e is None:
        return "", "", "", [], [_i18n.msg("eng.animslot.no_model_entry", "no model entry {entry}", entry=repr(entry))]
    old = entry_skeleton or (e.skeletons() or [""])[0]
    if old.lower() not in {x.lower() for x in e.skeletons() + e.weapon_skeletons()}:
        return e.name, old, "", [], [_i18n.msg("eng.animslot.names_no_skeleton", "{name} names no skeleton {old}", name=e.name, old=repr(old))]
    if old == new_name:
        return e.name, old, "", [_i18n.msg("eng.animslot.asks_for_already", "{name} asks for {old} already", name=e.name, old=old)], []
    # the whole file from its parse with the one entry's text changed,
    # as the model editor writes it (Phase 15)
    db = mod.modeldb
    original = list(db.entries)
    import copy
    changed = copy.copy(e)
    changed.raw = modeldb.rename_skeletons(e.raw, {old: new_name}, pad=e.first_entry_pad)
    try:
        db.entries = [changed if x is e else x for x in original]
        text = db.to_text()
    finally:
        db.entries = original
    return e.name, old, text, [], []


def write_modeldb(mod, keep, text: str) -> str:
    """``text`` written as the mod's modeldb through ``keep`` (the job's
    backup), or as descr_model_battle.txt on M2EX's text models (92a).
    Returns the path written, under ``data/``."""
    data = Path(mod.data)
    rel = Path(mod.modeldb_path).relative_to(data).as_posix()
    rel, db_text, db_enc = modeltext.redirect(mod, rel, text, modeldb.ENCODING)
    keep(rel).write_text(db_text, encoding=db_enc)
    return rel


def apply_skeleton(sp: SkeletonPort, mod, source_mod) -> dict:
    """Write a :class:`SkeletonPort` as one job: the port (Phase 81's append),
    the rebuildable copy (Phase 84) and the model entry pointed at it."""
    from . import config
    from .logutil import file_op, log

    if sp.errors or sp.port is None or not sp.port.ok:
        raise SlotError(_i18n.msg("eng.animslot.cannot_port", "cannot port: {why}",
                                  why="; ".join(sp.errors or [_i18n.msg("eng.animslot.nothing_planned", "nothing planned")])))
    if not any(s.appends for s in sp.port.skeletons) and not sp.modeldb_text:
        raise SlotError(_i18n.msg("eng.animslot.nothing_to_write", "nothing to write: {why}", why="; ".join(sp.notes)))
    data = Path(mod.data)
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest = animpack.apply_port(sp.port, backup_root) if any(
        s.appends for s in sp.port.skeletons) else {"backed_up": [], "created": [], "appended": []}
    for r in manifest["appended"]:
        file_op("APPEND", data / r["rel"], f"+{r['added']} bytes (skeleton port)")

    def keep(rel: str) -> Path:
        target = data / rel
        b = backup_root / "data" / rel
        b.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.copy2(target, b)
            manifest["backed_up"].append(rel)
        else:
            manifest["created"].append(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    if sp.loose is not None:
        loose = animloose.build(data, [(s.dest_name, s.name) for s in sp.port.skeletons if s.appends],
                                source_mod.data, sp.port.tag)
        for f in loose.files:
            if (data / f.rel).exists():
                continue
            keep(f.rel).write_bytes(f.data)
            file_op("WRITE", data / f.rel, f"{f.size} bytes ({f.kind}, kept rebuildable)")
        if loose.blocks and (data / loose.text_rel).is_file():
            old = (data / loose.text_rel).read_bytes().decode("latin-1")
            keep(loose.text_rel).write_bytes(animloose.append_blocks(
                old, loose.blocks, f"brought from {source_mod.name} by Unit Transfer ({tid})").encode("latin-1"))
    if sp.modeldb_text:
        rel = write_modeldb(mod, keep, sp.modeldb_text)
        file_op("WRITE", data / rel, f"{sp.entry}: {sp.entry_skeleton} -> {sp.dest_name}")
    summary = (f"skeleton {sp.port.skeletons[0].name} from {source_mod.name} into {mod.name}"
               + (f" as {sp.dest_name}" if sp.dest_name != sp.port.skeletons[0].name else "")
               + (f"; {sp.entry} plays it" if sp.modeldb_text else ""))
    rec = {
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "models", "action": "skeleton port",
        "source": source_mod.name, "source_root": str(source_mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": sp.port.skeletons[0].name, "resolved_type": sp.dest_name,
        "options": {"tag": sp.port.tag, "renames": sp.port.renames, "entry": sp.entry},
        "applied": True, "undone": False, "note": "", "summary": summary,
        "warnings": list(sp.notes), "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("PORT   %s, id=%s", summary, tid)
    return {"id": tid, "summary": summary, "dest_name": sp.dest_name, "notes": list(sp.notes)}
