"""Edit a battle animation and save it: M16's editor half (Phase 57a).

The reference tool's ``AnimationEditor`` edits a bone's rotation per frame as
Euler angles and scales the translation data, "useful for fitting
non-standard skeletons (e.g. dwarves)", then writes a new ``.cas``. This is
that, over :func:`unittransfer.casanim.write_anim`, which writes every one of
the 1 751 loose animation files on the installed mods back byte for byte - so
an edit changes what it says it changes and nothing else.

The edits, applied in this order whatever order they are given in::

    baked     {frames, bones, impact} every frame of it anew, from the keyframe
                                      editor (Phase 149): see :func:`_baked`
    keys      [{bone, key, euler}]    set a bone's rotation at one key outright,
                                      the key numbered as the file has it
    trim      [first key, last key]   keep that stretch; its times start at 0
    cut       [first key, last key]   take that stretch out of the middle; the
                                      keys after it close up, one key's step
                                      apart (keys numbered as the file has them,
                                      as trim's are)
    part      {from, to, speed}       that stretch at a speed of its own, the rest
                                      as it was (keys numbered as the file has them)
    speed     2.0                     play in half the time (times / speed)
    join      {slot, blend}           another action after this one, running into
                                      it over ``blend`` seconds; what follows is
                                      done to both (the caller reads the other)
    in_place  true                    take a cycle's travel out of the pelvis
    scale     [sx, sy, sz]            every pivot and position key, per axis
    offsets   [{bone, euler}]         turn a bone by [x, y, z] degrees at every key
    hide      [bone, ...]             move each bone 100 m down at every key, out
                                      of sight (:func:`animconvert.hide_bone`)

Angles are degrees about the bone's own X, then Y, then Z. A bone that had no
rotation keys gets one; a bone with one key that is set at a later key is
given every key first, holding the one it had, which is what the game did
with it anyway.

**What saving does, and does not, reach.** The game plays a mod's animations
from ``data/animations/pack.dat`` (``pack.idx`` lists what is in it); DaC,
ROCSS and Reforged all ship one beside their loose files, and a loose file at
a path the pack holds does **not** override it (Phase 82's question 6, in
game). So in a mod with packs of its own the editor saves into the pack
instead: :mod:`unittransfer.animslot` (Phase 86). What this module writes is a
loose ``.cas``, for a mod that plays vanilla's packs, or for a modder who
rebuilds the packs (the game does that only when they are removed). Every
screen that saves says which.
"""
from __future__ import annotations

import copy
import math
import re
import shutil
import time
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import animview, casanim
from . import i18n as _i18n

REPACK_NOTE = (
    "The game plays animations from animations/pack.dat, and a loose file does "
    "not override a path the pack holds: this file reaches the game only when "
    "the packs are removed and the game rebuilds them from descr_skeleton.txt. "
    "To change what the game plays now, save the edit into the pack.")


#: the longest animation the keyframe editor may make: a minute
MAX_FRAMES = 1201


class EditError(ValueError):
    pass


# ---------------------------------------------------------------------------
# angles


def quat_from_euler(deg) -> Tuple[float, float, float, float]:
    """``[x, y, z]`` degrees -> ``(x, y, z, w)``: X first, then Y, then Z."""
    hx, hy, hz = (math.radians(float(v)) / 2 for v in deg)
    cx, sx = math.cos(hx), math.sin(hx)
    cy, sy = math.cos(hy), math.sin(hy)
    cz, sz = math.cos(hz), math.sin(hz)
    return (sx * cy * cz - cx * sy * sz,
            cx * sy * cz + sx * cy * sz,
            cx * cy * sz - sx * sy * cz,
            cx * cy * cz + sx * sy * sz)


def euler_from_quat(q) -> List[float]:
    """The inverse of :func:`quat_from_euler`, in degrees."""
    x, y, z, w = _norm(q)
    ex = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    sy = max(-1.0, min(1.0, 2 * (w * y - z * x)))
    ey = math.asin(sy)
    ez = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return [round(math.degrees(v), 4) for v in (ex, ey, ez)]


def _norm(q):
    n = math.sqrt(sum(c * c for c in q)) or 1.0
    return tuple(c / n for c in q)


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


# ---------------------------------------------------------------------------
# the edits


def _track(anim: casanim.Animation, name: str) -> casanim.Track:
    low = str(name or "").lower()
    for t in anim.tracks:
        if t.name.lower() == low:
            return t
    raise EditError(_i18n.msg("eng.animedit.this_animation_has_no_bone_called", "this animation has no bone called {name}", name=repr(name)))


def _hub(anim: casanim.Animation) -> Optional[casanim.Track]:
    return next((t for t in anim.tracks if t.parent == 0), None)


def _full(t: casanim.Track, keys: int, what: str) -> None:
    """Give a track every key, holding its last - the game's own reading."""
    width = 4 if what == "rot" else 3
    arr = getattr(t, what)
    have = len(arr) // width
    if have == keys:
        return
    if have == 0:
        last = [0.0, 0.0, 0.0, 1.0] if what == "rot" else [0.0, 0.0, 0.0]
    else:
        last = list(arr[(have - 1) * width:have * width])
    grown = array("f", arr)
    for _ in range(keys - have):
        grown.extend(last)
    setattr(t, what, grown)


def _part(part: Dict, keep: List[int], keys: int) -> List[float]:
    """What each step between two kept keys is divided by, for ``part``."""
    lo, hi, sp = int(part.get("from") or 0), int(part.get("to") or 0), float(part.get("speed") or 0)
    if not 0 <= lo < hi < keys:
        raise EditError(_i18n.msg("eng.animedit.part_keys", "a part from key {lo} to {hi}: this animation has keys 0 to {x}", lo=lo, hi=hi, x=keys - 1))
    if not 0.05 <= sp <= 20:
        raise EditError(_i18n.msg("eng.animedit.a_speed_of_sp_g_is", "a speed of {sp:g} is outside 0.05 to 20", sp=sp))
    return [sp if lo <= i and j <= hi else 1.0 for i, j in zip(keep, keep[1:])]


def moments(times, edits: Optional[Dict]):
    """``at(key)``: when the file's ``key`` comes in the edited animation, so the
    sounds and the hit can go with it. One trimmed off the front is at 0, one cut
    away at the key that closed up, one past the end at the end (before a join)."""
    e, times = edits or {}, list(times)
    keys = len(times)
    if e.get("baked"):
        # every frame is new: a moment stays with the frame made from its own
        # (``map``), or as far through the action as it was
        last, end = int(e["baked"]["frames"]) - 1, times[-1] or 1.0
        came = [float(v) for v in e["baked"].get("map") or []]
        when = lambda key: times[max(0, min(keys - 1, int(key)))]
        if len(came) != last + 1:
            return lambda key: when(key) / end * last * 0.05
        return lambda key: next((f for f, x in enumerate(came) if x >= when(key) / 0.05 - 1e-3), last) * 0.05
    lo, hi = (int(e["trim"][0]), int(e["trim"][1])) if e.get("trim") else (0, keys - 1)
    c0, c1 = (int(e["cut"][0]), int(e["cut"][1])) if e.get("cut") else (keys, -1)
    keep = [k for k in range(lo, hi + 1) if not c0 <= k <= c1]
    by = _part(e["part"], keep, keys) if e.get("part") else [1.0] * (len(keep) - 1)
    speed = float(e.get("speed") or 1.0)
    new = [0.0]
    for i, (j, sp) in enumerate(zip(keep[1:], by)):
        new.append(new[-1] + (times[j] - times[j - 1]) / sp / speed)

    def at(key: int) -> float:
        n = next((i for i, k in enumerate(keep) if k >= key), len(keep) - 1)
        return new[n]
    return at


def _joined(a: casanim.Animation, b: casanim.Animation, blend: float) -> casanim.Animation:
    """``b`` after ``a`` on the engine's frames, the last ``blend`` seconds of
    ``a`` running into the first of ``b``. The man goes on from where ``a`` has
    him: ``b``'s travel starts there. (Joining two actions is after Mylae's M2TW
    Editor, which sets them end to end.)"""
    step, end, more = 0.05, a.key_times[-1], b.key_times[-1]
    blend = min(blend, end, more)
    start = end - blend
    at = [i * step for i in range(max(1, round((start + more) / step)) + 1)]
    # sampling goes round at the end, so the last pose is asked for just before it
    pose = lambda anim, t, last: casanim.sample(anim, max(0.0, min(t, last - 1e-6)))
    mine, theirs = [pose(a, t, end) for t in at], [pose(b, t - start, more) for t in at]
    here, there = pose(a, start, end), casanim.sample(b, 0.0)
    index, hub = {t.name.lower(): i for i, t in enumerate(b.tracks)}, _hub(a)

    def weight(t: float) -> float:
        """How much of ``b`` there is at ``t``: easing in over the blend."""
        if t <= start + 1e-6 or (not blend and t <= end + 1e-6):
            return 0.0
        f = min(1.0, (t - start) / blend) if blend else 1.0
        return f * f * (3 - 2 * f)

    def mix(u, v, w: float):
        if w <= 0 or w >= 1:
            return u if w <= 0 else v
        return casanim._slerp(u, v, w) if len(u) == 4 else tuple(p + (q - p) * w for p, q in zip(u, v))

    weights, out = [weight(t) for t in at], copy.deepcopy(a)
    for x, (t, was) in enumerate(zip(out.tracks, a.tracks)):
        y = index.get(t.name.lower())
        theirs_of = b.tracks[y] if y is not None else was
        if was.rot_keys > 1 or theirs_of.rot_keys > 1 or list(was.rot) != list(theirs_of.rot):
            t.rot = array("f")
            for m, o, w in zip(mine, theirs, weights):
                t.rot.extend(mix(m[x]["rot"], o[y]["rot"] if y is not None else m[x]["rot"], w))
        if was.pos_keys > 1 or theirs_of.pos_keys > 1 or list(was.pos) != list(theirs_of.pos):
            move = (0.0, 0.0, 0.0)
            if was is hub and y is not None:
                move = (here[x]["pos"][0] - there[y]["pos"][0], 0.0, here[x]["pos"][2] - there[y]["pos"][2])
            t.pos = array("f")
            for m, o, w in zip(mine, theirs, weights):
                v = tuple(p + d for p, d in zip(o[y]["pos"], move)) if y is not None else m[x]["pos"]
                t.pos.extend(p - q for p, q in zip(mix(m[x]["pos"], v, w), t.pivot))
    out.key_times = array("f", at)
    out.length = at[-1]
    return out


def _baked(a: casanim.Animation, baked: Dict) -> None:
    """``a`` with every frame given anew, on the engine's 20 a second::

        {"frames": 41, "bones": {"bone_pelvis": {"rot": [[x, y, z, w], ...],
                                                 "pos": [[x, y, z], ...]}, ...}}

    ``pos`` is the offset from the bone's pivot, as the file keys it, and may be
    left out: the bone then sits at its pivot. A bone not named keeps its first
    key, or with ``keep`` its own motion, on the frames of ``map`` (a weapon's
    action, whose first bone is the hand it hangs on; its places are given as the
    game shows them and kept as it wants them, ``animview.weapon_place``). ``map``, which frame of the
    action each one was made from, moves the sounds and the hit (:func:`moments`);
    ``impact`` and ``cues``, the hit and the sounds when they were placed by hand,
    are :mod:`animslot`'s."""
    bones = baked.get("bones") or {}
    try:
        n = int(baked.get("frames") or 0)
    except (TypeError, ValueError):
        n = 0
    if not 2 <= n <= MAX_FRAMES or not isinstance(bones, dict) or not bones:
        raise EditError(_i18n.msg("eng.animedit.baked_frames", "an animation has 2 to {most} frames, and this has {n}", most=MAX_FRAMES, n=n))
    named = {}
    for name, b in bones.items():
        t = _track(a, name)
        keys = {}
        for what, width in (("rot", 4), ("pos", 3)):
            rows = (b or {}).get(what) or []
            flat = [float(v) for row in rows for v in row]
            if (rows or what == "rot") and (len(rows) != n or len(flat) != n * width or not all(map(math.isfinite, flat))):
                raise EditError(_i18n.msg("eng.animedit.baked_bone", "{bone} does not have {n} whole frames", bone=t.name, n=n))
            keys[what] = flat
        if any(sum(v * v for v in keys["rot"][i:i + 4]) < 1e-6 for i in range(0, n * 4, 4)):
            raise EditError(_i18n.msg("eng.animedit.baked_bone", "{bone} does not have {n} whole frames", bone=t.name, n=n))
        named[t.name] = keys
    held = None
    if baked.get("keep") and any(t.name not in named and max(t.rot_keys, t.pos_keys) > 1 for t in a.tracks):
        came = [float(v) for v in baked.get("map") or []]
        if len(came) != n or not all(0 <= v < 1e5 for v in came):
            came = list(range(n))
        held = [casanim.sample_to_end(a, f * 0.05) for f in came]
    moved = []
    for i, t in enumerate(a.tracks):
        if t.name not in named:
            moved.append((t.rot[:4], t.pos[:3]) if held is None else
                         (array("f", [v for s in held for v in s[i]["rot"]]) if t.rot_keys else t.rot,
                          array("f", [v - p for s in held for v, p in zip(s[i]["pos"], t.pivot)]) if t.pos_keys else t.pos))
            continue
        moved.append(None)
    for t, still in zip(a.tracks, moved):
        keys = named.get(t.name)
        if keys is None:
            t.rot, t.pos = still
            continue
        t.rot = array("f")
        for i in range(0, n * 4, 4):
            t.rot.extend(_norm(keys["rot"][i:i + 4]))
        t.pos = array("f", keys["pos"])
        if baked.get("keep"):
            bone = next(i for i, x in enumerate(a.tracks) if x is t) - 1
            t.pos = array("f", [v - q for i in range(0, len(t.pos), 3) for v, q in
                                zip(animview.weapon_place([p + q for p, q in zip(t.pos[i:i + 3], t.pivot)], bone, keep=True), t.pivot)])
    a.key_times = array("f", [i * 0.05 for i in range(n)])
    a.length = a.key_times[-1]


def apply_edits(anim: casanim.Animation, edits: Optional[Dict],
                other: Optional[casanim.Animation] = None) -> casanim.Animation:
    """A copy of ``anim`` with ``edits`` done to it; ``anim`` is left alone.
    ``other`` is the action a ``join`` names, on the same bones."""
    a = copy.deepcopy(anim)
    e = edits or {}
    if e.get("baked"):
        _baked(a, e["baked"])
    keys = len(a.key_times)

    for kv in e.get("keys") or []:
        t = _track(a, kv.get("bone"))
        k = int(kv.get("key", 0))
        if not 0 <= k < keys:
            raise EditError(_i18n.msg("eng.animedit.key_is_not_one_of_this", "key {k} is not one of this animation's 0 to {x}", k=k, x=keys - 1))
        if t.rot_keys <= k or (t.rot_keys == 1 and keys > 1):
            _full(t, keys, "rot")
        t.rot[k * 4:k * 4 + 4] = array("f", quat_from_euler(kv.get("euler") or (0, 0, 0)))

    trim, cut = e.get("trim"), e.get("cut")
    keep = list(range(keys))
    if trim or cut:
        lo, hi = (int(trim[0]), int(trim[1])) if trim else (0, keys - 1)
        if not 0 <= lo < hi < keys:
            raise EditError(_i18n.msg("eng.animedit.keep_keys_to_this_animation_has", "keep keys {lo} to {hi}: this animation has keys 0 to {x}", lo=lo, hi=hi, x=keys - 1))
        keep = list(range(lo, hi + 1))
        if cut:
            c0, c1 = int(cut[0]), int(cut[1])
            keep = [k for k in keep if not c0 <= k <= c1]
            if not (0 <= c0 <= c1 < keys) or len(keep) < 2:
                raise EditError(_i18n.msg("eng.animedit.cut_keys_leaves_too_few", "cut keys {lo} to {hi}: this animation has keys 0 to {x}, and at least two must stay", lo=c0, hi=c1, x=keys - 1))
        # the kept keys close up: across the cut, one key's step (the step
        # into the key after it), so the motion does not pause or jump in time
        old = a.key_times
        times = [0.0]
        for i, j in zip(keep, keep[1:]):
            times.append(times[-1] + (old[j] - old[j - 1]))
        a.key_times = array("f", times)
        for t in a.tracks:
            for what, width in (("rot", 4), ("pos", 3)):
                arr = getattr(t, what)
                have = len(arr) // width
                if have > 1:
                    # a short track (the 3.02 engines) holds its last key past its end
                    _full(t, keys, what)
                    arr = getattr(t, what)
                    out = array("f")
                    for k in keep:
                        out.extend(arr[k * width:(k + 1) * width])
                    setattr(t, what, out)
        keys = len(keep)
        a.length = a.key_times[-1]

    if e.get("part"):
        by, times = _part(e["part"], keep, len(anim.key_times)), [0.0]
        for i, j, sp in zip(a.key_times, a.key_times[1:], by):
            times.append(times[-1] + (j - i) / sp)
        a.key_times = array("f", times)
        a.length = a.key_times[-1]

    speed = e.get("speed")
    if speed not in (None, "", 1, 1.0):
        sp = float(speed)
        if not 0.05 <= sp <= 20:
            raise EditError(_i18n.msg("eng.animedit.a_speed_of_sp_g_is", "a speed of {sp:g} is outside 0.05 to 20", sp=sp))
        a.key_times = array("f", [t / sp for t in a.key_times])
        a.length = a.length / sp

    if e.get("join"):
        blend = float(e["join"].get("blend") or 0)
        if other is None:
            raise EditError(_i18n.msg("eng.animedit.join_nothing", "there is no action to join on: that is done to an action of the mod's own animation packs"))
        if not 0 <= blend <= 5:
            raise EditError(_i18n.msg("eng.animedit.join_blend", "a blend of {blend:g} seconds is outside 0 to 5", blend=blend))
        a = _joined(a, other, blend)
        keys = len(a.key_times)

    if e.get("in_place"):
        hub = _hub(a)
        if hub is not None and hub.pos_keys > 1:
            _full(hub, keys, "pos")
            first, last = hub.pos[0:3], hub.pos[(keys - 1) * 3:keys * 3]
            end = a.key_times[-1] or 1.0
            for k in range(keys):
                f = a.key_times[k] / end
                hub.pos[k * 3] -= (last[0] - first[0]) * f
                hub.pos[k * 3 + 2] -= (last[2] - first[2]) * f

    if e.get("shape"):
        # 2026-12-12: a body preset's own bone lengths (EUR's troll, dwarf, goblin)
        from . import animslot
        body = animslot.body_shape(str(e["shape"]))
        if body is None:
            raise EditError(_i18n.msg("eng.animkit.no_body_shape", "{shape}: not a body shape, or given with a scale", shape=repr(e["shape"])))
        a = animslot.reshape_anim(a, body)

    scale = e.get("scale")
    if scale:
        sx, sy, sz = (float(v) for v in scale)
        for t in a.tracks:
            t.pivot = (t.pivot[0] * sx, t.pivot[1] * sy, t.pivot[2] * sz)
            for k in range(t.pos_keys):
                t.pos[k * 3] *= sx
                t.pos[k * 3 + 1] *= sy
                t.pos[k * 3 + 2] *= sz

    for off in e.get("offsets") or []:
        t = _track(a, off.get("bone"))
        d = quat_from_euler(off.get("euler") or (0, 0, 0))
        if t.rot_keys == 0:
            t.rot = array("f", [0.0, 0.0, 0.0, 1.0])
        for k in range(t.rot_keys):
            q = _qmul(tuple(t.rot[k * 4:k * 4 + 4]), d)
            t.rot[k * 4:k * 4 + 4] = array("f", _norm(q))

    for bone in e.get("hide") or []:
        from . import animconvert
        try:
            animconvert.hide_bone(a, str(bone))
        except animconvert.ConvertError as exc:
            raise EditError(str(exc)) from exc

    return a


def view(anim: casanim.Animation) -> dict:
    """What the page plays and edits: :meth:`Animation.view` and, per bone,
    each rotation key as Euler degrees for the key editor."""
    out = anim.view()
    for b, t in zip(out["bones"], anim.tracks):
        b["euler"] = [euler_from_quat(t.rot[i:i + 4]) for i in range(0, len(t.rot), 4)]
    out["notes"] = list(anim.notes)
    out["keys"] = len(anim.key_times)
    return out


# ---------------------------------------------------------------------------
# saving


@dataclass
class SavePlan:
    mod: object = None
    rel: str = ""                       # the file edited
    target: str = ""                    # where it is written, relative to data/
    data: bytes = b""
    skeleton_edit: Optional[Tuple[str, str]] = None   # (rel, new text) of descr_skeleton.txt
    errors: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def payload(self) -> dict:
        return {"rel": self.rel, "target": self.target, "bytes": len(self.data),
                "overwrites": self.overwrites, "assigns": bool(self.skeleton_edit),
                "errors": list(self.errors), "notes": list(self.notes),
                "ok": not self.errors and bool(self.data)}

    @property
    def overwrites(self) -> bool:
        return bool(self.mod) and (Path(self.mod.data) / self.target).is_file()


_SAFE = re.compile(r"^[A-Za-z0-9_.\- /]+$")


def plan_save(mod, rel: str, edits: Optional[Dict], save_as: str = "",
              assign: Optional[Dict] = None, skeleton: str = "") -> SavePlan:
    """Work out one save: the edited file's bytes and, when ``assign`` names a
    skeleton and an action, that action's line in ``descr_skeleton.txt``
    pointed at it.

    ``skeleton`` is for an animation from the pack (an unpacked ``pack.dat``
    entry), which is read with that skeleton's bones. What is written is
    always a loose ``.cas``, so such a file is never saved over: the tree it is
    in is the pack's own format, and a packer reading it back expects that."""
    from . import factions
    p = SavePlan(mod=mod, rel=rel)
    src = factions.picture_path(mod, rel)
    if src is None or not src.is_file():
        p.errors.append(_i18n.msg("eng.animedit.is_not_a_file_in_this", "{rel} is not a file in this mod", rel=repr(rel)))
        return p
    try:
        anim = casanim.read_anim(src, skeleton, mod.data)
        p.data = casanim.write_anim(apply_edits(anim, edits))
    except (casanim.AnimError, EditError, ValueError, TypeError) as exc:
        p.errors.append(str(exc))
        return p
    target = (save_as or rel).strip().replace("\\", "/").lstrip("/")
    if not target.lower().endswith(".cas"):
        target += ".cas"
    if casanim.packed_counts(src.read_bytes()) is not None \
            and target.lower() == rel.strip().replace("\\", "/").lstrip("/").lower():
        p.errors.append(_i18n.msg("eng.animedit.is_an_animation_from_the_pack", "{name} is an animation from the pack: the save is a loose .cas, so it goes beside it under a name of its own, not over it", name=src.name))
        return p
    if (not target.lower().startswith("animations/") or ".." in target
            or not _SAFE.match(target)):
        p.errors.append(_i18n.msg("eng.animedit.an_animation_is_saved_under_animations", "{target}: an animation is saved under animations/, named with letters, digits, _ . - and /", target=repr(target)))
        return p
    p.target = target
    if p.overwrites and target.lower() != rel.lower():
        p.errors.append(_i18n.msg("eng.animedit.is_already_a_file_in_this", "{target} is already a file in this mod; pick another name or save over the one you opened", target=target))
    scope = str((assign or {}).get("scope") or "action")
    if assign and assign.get("skeleton") and scope in ("skeleton", "all"):
        # 2026-12-07: every line that plays the opened file, in this skeleton
        # or in every one. Pointing one action left the others on the old
        # file, so an edit could not be seen in game.
        edit = _assign_file(mod, rel, target, str(assign["skeleton"]) if scope == "skeleton" else "")
        if isinstance(edit, str):
            p.errors.append(edit)
        else:
            p.skeleton_edit = edit[:2]
            p.notes.append(_i18n.msg("eng.animedit.descr_skeleton_lines_pointed",
                                     "descr_skeleton.txt: {lines} lines in {skeletons} skeletons that played {rel} are pointed at {target}",
                                     lines=edit[2], skeletons=edit[3], rel=rel, target=target))
    elif assign and assign.get("skeleton") and assign.get("action"):
        edit = _assign(mod, str(assign["skeleton"]), str(assign["action"]), target)
        if isinstance(edit, str):
            p.errors.append(edit)
        else:
            p.skeleton_edit = edit
            p.notes.append(_i18n.msg("eng.animedit.descr_skeleton_txt_s_is_pointed", "descr_skeleton.txt: {skeleton}'s {action} is pointed at {target}", skeleton=assign['skeleton'], action=assign['action'], target=target))
    p.notes.append(REPACK_NOTE)
    return p


def _assign(mod, skeleton: str, action: str, target: str, full: str = ""):
    """``descr_skeleton.txt`` with one ``anim`` line pointed at ``target``, or a
    sentence saying why not. Only the path is replaced: the flags after it
    (``-fr``, ``-evt:``) and the file's spacing and line endings stay. The new
    path keeps whatever the old one had before ``data/`` - DaC's name another
    mod's folder for every file, and the game resolves them all the same -
    unless ``full`` gives it whole (Phase 86: a pack path)."""
    path = Path(mod.data) / "descr_skeleton.txt"
    if not path.is_file():
        return "this mod has no descr_skeleton.txt to point at the file"
    text = path.read_bytes().decode("latin-1")
    rx_type = re.compile(r"^[ \t]*type[ \t]+(\S+)", re.M | re.I)
    starts = [(m.start(), m.group(1)) for m in rx_type.finditer(text)]
    span = None
    for i, (at, name) in enumerate(starts):
        if name.lower() == skeleton.lower():
            span = (at, starts[i + 1][0] if i + 1 < len(starts) else len(text))
            break
    if span is None:
        return f"descr_skeleton.txt has no type {skeleton}"
    block = text[span[0]:span[1]]
    rx = re.compile(r"^([ \t]*anim[ \t]+" + re.escape(action) + r"[ \t]+)(\S+)", re.M | re.I)
    m = rx.search(block)
    if m is None:
        return f"{skeleton} has no {action} line in descr_skeleton.txt"
    old = m.group(2)
    at = old.lower().find("data/")
    new_path = full or (old[:at] if at >= 0 else "") + "data/" + target
    block = block[:m.start(2)] + new_path + block[m.end(2):]
    return ("descr_skeleton.txt", text[:span[0]] + block + text[span[1]:])


def _assign_file(mod, rel: str, target: str, skeleton: str = ""):
    """``descr_skeleton.txt`` with every ``anim`` line that plays ``rel``
    pointed at ``target``: in ``skeleton``'s block, or in every block when it
    is "". Returns ``(rel, text, lines, skeletons)`` or a sentence saying why
    not. A line's path is matched on what follows its ``data/``, any case and
    either slash, and keeps what it had before it, as :func:`_assign` does."""
    path = Path(mod.data) / "descr_skeleton.txt"
    if not path.is_file():
        return "this mod has no descr_skeleton.txt to point at the file"
    text = path.read_bytes().decode("latin-1")
    want = rel.replace("\\", "/").lstrip("/").lower()
    rx_type = re.compile(r"^[ \t]*type[ \t]+(\S+)", re.M | re.I)
    rx_anim = re.compile(r"^([ \t]*anim[ \t]+\S+[ \t]+)(\S+)", re.M | re.I)
    starts = [(m.start(), m.group(1)) for m in rx_type.finditer(text)]
    out, at, lines, skels = [], 0, 0, set()
    for i, (start, name) in enumerate(starts):
        if skeleton and name.lower() != skeleton.lower():
            continue
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        for m in rx_anim.finditer(text, start, end):
            old = m.group(2).replace("\\", "/")
            cut = old.lower().find("data/")
            if (old[cut + 5:] if cut >= 0 else old).lower() != want:
                continue
            out.append(text[at:m.start(2)])
            out.append((old[:cut] if cut >= 0 else "") + "data/" + target)
            at = m.end(2)
            lines += 1
            skels.add(name.lower())
    if not lines:
        return (f"no line of {skeleton} plays {rel}" if skeleton
                else f"no line of descr_skeleton.txt plays {rel}")
    out.append(text[at:])
    return ("descr_skeleton.txt", "".join(out), lines, len(skels))


def apply_save(p: SavePlan) -> Dict:
    """Write a planned save, backed up and undoable like every other job."""
    from . import config
    from .logutil import file_op, log

    if p.errors or not p.data:
        raise ValueError(_i18n.msg(
            "eng.animedit.cannot_save", "cannot save: {why}",
            why="; ".join(p.errors) or _i18n.msg("eng.animedit.nothing_planned", "nothing planned")))
    mod = p.mod
    data = Path(mod.data)
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}

    def keep(rel: str) -> Path:
        target = data / rel
        bpath = backup_root / "data" / rel
        bpath.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.copy2(target, bpath)
            manifest["backed_up"].append(rel)
            file_op("BACKUP", target, f"-> {bpath}")
        else:
            manifest["created"].append(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    out_path = keep(p.target)
    out_path.write_bytes(p.data)
    file_op("WRITE", out_path, f"{len(p.data)} bytes (animation)")
    files = [p.target]
    if p.skeleton_edit:
        rel, text = p.skeleton_edit
        sk = keep(rel)
        sk.write_bytes(text.encode("latin-1"))
        file_op("WRITE", sk, f"{len(text)} bytes")
        files.append(rel)
    rec = {
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "models", "action": "animation",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": p.target, "resolved_type": p.target,
        "options": {"from": p.rel},
        "applied": True, "undone": False, "note": "",
        "summary": _i18n.msg("eng.animedit.animation_in", "animation {rel} -> {target} in {name}", rel=p.rel, target=p.target, name=mod.name),
        "warnings": [], "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("ANIM   %s -> %s in %s, id=%s", p.rel, p.target, mod.name, tid)
    return {"id": tid, "files": files, "target": p.target, "notes": list(p.notes),
            "record": rec}
