r"""One game's battle animations in the other's pack (phase Rome 7).

For a unit whose motion the other game has no match for: the destination's own skeleton
is copied, every action both games name alike takes the source skeleton's animation, and
the rest stay the copy's, so the new skeleton is complete for the game it goes into. What
is written is a small pack holding only the new animations and the skeleton
(:data:`unittransfer.animpack.PARTIAL`), which :func:`unittransfer.animpack.plan_port`
brings in as it brings any port, with its appending, backup and Undo.

**Converting an animation.** Each bone of the destination takes the place and the turn in
the world that the bone of the same name has in the source, so the man moves exactly as he
did (within a hundredth of a millimetre on the installed games). A bone the source has not
got (a Medieval II jaw, eyebrow and collarbone) rests at its own place, and the upper arm
under a collarbone makes up for it. A bone the destination has not got (Rome's cloak, or a
collarbone, whose turn then comes out in the upper arm's) is left out. Every bone is given
a place track, Rome's too (its swimming animations carry one for all nineteen), so the
shoulder keeps the place a collarbone gave it: without that track it would be up to a few
centimetres out. Rome keeps the root's step every second frame, in place of its height the
pelvis's step, and measures an animal's root from its pivot; Medieval II from the origin.

A slot that is replaced takes the source's timing (the frame and place a blow lands, the
turn limits, where a missile leaves) with the motion, and keeps the copy's sound cues,
moved to the new length. Walk, run and charge speeds are the source's with their actions.
The combat tables after the slots stay the copy's.
"""
from __future__ import annotations

import hashlib
import struct
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

from . import animloose, animpack, casanim, config, skelslots, skeltables
from . import i18n as _i18n
from .animedit import _qmul
from .animslot import _qrot

#: Rome's name for an action -> Medieval II's, where the two differ. Every other action
#: the games share is named the same.
NAMES = {
    # the standing pose, and Medieval II's first stance of its four
    "stand": "stand_a_idle", "stand_to_walk": "stand_a_to_walk", "walk_to_stand": "walk_to_stand_a",
    "stand_to_walk_backwards": "stand_a_to_walk_backward", "walk_backwards": "walk_backward",
    "walk_backwards_to_stand": "walk_backward_to_stand_a", "stand_to_run": "stand_a_to_run",
    "run_to_stand": "run_to_stand_a", "ready_to_stand": "ready_to_stand_a", "stand_to_ready": "stand_a_to_ready",
    "stand_to_charge": "stand_a_to_charge", "stand_to_hide": "stand_a_to_hide", "hide_to_stand": "hide_to_stand_a",
    "shuffle_back": "shuffle_backward", "step_back": "step_backward",
    # each of these turns a quarter in Rome's files, as Medieval II's 90 do
    "stand_turn_cw_1": "stand_a_turn_90_cw_1", "stand_turn_cw_2": "stand_a_turn_90_cw_2",
    "stand_turn_ccw_1": "stand_a_turn_90_ccw_1", "stand_turn_ccw_2": "stand_a_turn_90_ccw_2",
    "ready_turn_cw": "ready_turn_cw_90", "ready_turn_ccw": "ready_turn_ccw_90",
    # the idles of a man made ready, by his morale
    **{f"ready_idle_{i}": f"ready_hf_idle_{i}" for i in (1, 2, 3)},
    **{f"ready_{m}_morale_{i}": f"ready_lf_{m}_morale_{i}" for m in ("low", "high") for i in (1, 2, 3)},
    # "miss" is Rome's short for missile
    **{f"attack_miss_{x}": f"attack_missile_{x}" for x in ("ready", "hold", "release")},
    "die_forwards": "die_forward_1", "die_forwards_var": "die_forward_2", "die_backwards": "die_backward_1",
    "die_backwards_var": "die_backward_2", "die_to_back_right": "die_to_back_right_1",
    "die_to_back_right_var": "die_to_back_right_2",
    # knocked from before and from behind; Rome's two slanting ones have no like
    "knockback_back": "knockback_from_back", "knockback_back_move": "knockback_move_from_back",
    "knockback_front": "knockback_from_front", "knockback_front_move": "knockback_move_from_front",
    # his root goes back half a metre: struck from before
    "ready_stagger_back": "stagger_from_front",
    # Rome climbs forwards up a ladder and backwards down it
    "climb_forwards": "climb_up", "climb_backwards": "climb_down", "stand_idle_to_climb": "stand_a_to_climb_up",
    "stand_idle_to_climb_backwards": "stand_a_to_climb_down", "climb_forwards_to_stand_idle": "climb_up_to_stand_a",
    "climb_backwards_to_stand_idle": "climb_down_to_stand_a",
    "battle_victory": "victory", "celebrate": "celebrate_1", "spying": "spying_action",
    "diplomacy": "conduct_diplomacy", "swim_shuffle_forwards": "swim_shuffle_forward",
    "swim_shuffle_backwards": "swim_shuffle_backward",
    # a crew at a ram or a tower: the same moves, the carrying named the other way about
    "stand_idle_to_crew_stand_idle": "stand_a_to_crew_stand", "crew_stand_idle": "crew_stand",
    "crew_stand_idle_to_stand_idle": "crew_stand_to_stand_a", "crew_stand_to_carry_idle": "crew_stand_to_carry_stand",
    "crew_carry_idle": "carry_stand", "crew_carry_to_carry_walk": "carry_stand_to_carry_walk",
    "crew_carry_walk": "carry_walk", "crew_carry_walk_to_carry": "carry_walk_to_carry_stand",
    "crew_carry_to_stand": "carry_stand_to_crew_stand", "crew_push": "push", "crew_push_to_stand": "push_to_crew_stand",
    "crew_pull": "pull", "crew_pull_to_stand": "pull_to_crew_stand",
    "crew_stand_to_raise_hand": "crew_stand_to_raise_hand_1", "crew_raise_hand": "raise_hand_1",
    "crew_raise_hand_to_stand": "raise_hand_1_to_crew_stand", "crew_raise_hand_2": "raise_hand_2",
    "crew_raise_hand_2_to_stand": "raise_hand_2_to_crew_stand",
}


def slot_table(into_rome: bool = False) -> Dict[int, int]:
    """``{the destination's slot: the source's}`` for every action both games have."""
    rome = {NAMES.get(n, n): i for i in range(animpack.ROME_SLOTS) for n in skelslots.names(i, True)}
    out: Dict[int, int] = {}
    for j in range(animpack.SKELETON_SLOTS):
        i = next((rome[n] for n in skelslots.names(j) if n in rome), None)
        if i is None:
            continue
        if not into_rome:
            out[j] = i
        else:
            out.setdefault(i, j)
    return out


def _conj(q):
    return np.array([-q[0], -q[1], -q[2], q[3]])


def _floats(a: np.ndarray) -> array:
    return array("f", a.T.astype("<f4").tobytes())


def convert(anim, from_skeleton: animpack.PackedSkeleton, to_skeleton: animpack.PackedSkeleton,
            rescale: float = 1.0, climb: bool = False) -> bytes:
    """A pack entry (bytes, or a :class:`~unittransfer.animpack.PackedAnimation`) played by
    ``from_skeleton``, as the other game's entry for ``to_skeleton``. ``rescale`` is the one
    :meth:`~unittransfer.animpack.Packs.animation_for` gives; ``climb`` for the two
    climbing actions, whose pelvis Medieval II keeps without the rise."""
    data = anim if isinstance(anim, (bytes, bytearray)) else anim.to_bytes()
    src = casanim.read_packed_bytes(bytes(data), "animation", from_skeleton.bone_table(), rescale=rescale)
    keys = len(src.key_times)
    n = keys | 1                       # both games keep an odd count: the last pose holds
    frames = np.minimum(np.arange(n), keys - 1)
    still = np.array([[0.0], [0.0], [0.0], [1.0]]) * np.ones(n)
    origin = np.zeros((3, n))

    def compose(q, p, parent_q, parent_p):
        return np.array(_qmul(parent_q, q)), parent_p + np.array(_qrot(parent_q, p))

    turned: List[tuple] = []           # each source bone in the world
    for t in src.tracks[1:]:
        q = np.array(t.rot, float).reshape(-1, 4)[frames].T if len(t.rot) else still
        p = np.array(t.pivot)[:, None] * np.ones(n)
        if len(t.pos):
            p = p + np.array(t.pos, float).reshape(-1, 3)[frames].T
        turned.append(compose(q, p, *turned[t.parent - 1]) if t.parent else (q, p))
    named = {t.name.lower(): w for t, w in zip(src.tracks[1:], turned)}

    out = casanim.Animation(source="animation", key_times=array("f", [f / casanim.PACKED_FPS for f in range(n)]))
    out.tracks.append(casanim.Track("Scene Root", -1, (0.0, 0.0, 0.0)))
    made: List[tuple] = []
    for b, bone in enumerate(to_skeleton.bones):
        parent_q, parent_p = made[bone.parent] if 0 <= bone.parent < b else (still, origin)
        rest = np.array(bone.pos)[:, None] * np.ones(n)
        want = named.get(bone.name.lower())
        if want is None:
            q, p = still, rest
        else:
            q = np.array(_qmul(_conj(parent_q), want[0]))
            p = np.array(_qrot(_conj(parent_q), want[1] - parent_p))
        made.append(compose(q, p, parent_q, parent_p))
        # the root is written where it is in the world, every other bone from its pivot
        pivot = bone.pos if b else (0.0, 0.0, 0.0)
        out.tracks.append(casanim.Track(bone.name, bone.parent + 1 if 0 <= bone.parent < b else 0, pivot,
                                        rot=_floats(q), pos=_floats(p - np.array(pivot)[:, None])))
    body = animloose.to_packed(out, 1.0, y_compensate=climb and not to_skeleton.rome)
    if not to_skeleton.rome:
        return body
    a = animpack.PackedAnimation(body)
    control = np.array(a.control, float).reshape(n, 3) - np.array(to_skeleton.bones[0].pos)
    places = np.array(a.positions, float).reshape(n, a.pos_bones, 3)
    step = np.diff(control, axis=0, prepend=np.zeros((1, 3)))
    places[:, 0] = np.column_stack((step[:, 0], control[:, 1], step[:, 2]))
    a.rome = True
    a.positions = array("f", places.astype("<f4").tobytes())
    a.control = array("f", control.astype("<f4").tobytes())
    a.steps = array("f", (control[2::2] - control[:-2:2]).astype("<f4").tobytes())
    a.distance_left = a.distance_left[:-1:2]
    return a.to_bytes()


def clone_with(base: animpack.PackedSkeleton, donor: animpack.PackedSkeleton,
               slots: Dict[int, Tuple[int, str, float]]) -> animpack.PackedSkeleton:
    """A copy of ``base`` with ``slots`` replaced: ``{base slot: (donor slot, the converted
    animation's pack path, how much longer it is than the one it replaces)}``. The scale,
    the bones and the IK settings are ``base``'s."""
    out = animpack.PackedSkeleton(base.to_bytes())
    for b, was in zip(out.bones, base.bones):
        b.name = was.name              # Rome's are read off a model, not the pack
    speeds = list(base.speeds)
    for j, (i, path, stretch) in slots.items():
        old, new = out.slots[j], animpack.Slot()
        for k in animpack.Slot.__slots__:
            setattr(new, k, getattr(donor.slots[i], k))
        new.path, new.evade_parry, new.probability = path, old.evade_parry, old.probability
        new.events = [animpack.Event(e.type, round(e.start * stretch), round(e.end * stretch), e.name,
                                     e.stop, e.random, e.looped) for e in old.events]
        out.slots[j] = new
        for k, name in enumerate(("walk", "run", "charge")):
            if name in skelslots.names(j, out.rome) and donor.speeds[k]:
                speeds[k] = donor.speeds[k]
    out.tail = struct.pack("<3f", *speeds) + out.tail[12:]
    skeltables.rebuild(out)
    return out


def _sha(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def tag_of(name: str) -> str:
    """The source's mark on what it brings, as :func:`animpack.plan_port` makes it."""
    return "".join(ch for ch in name.lower() if ch.isalnum())[:16] or "ported"


@dataclass
class Made:
    """A converted skeleton and its animations, not yet written."""
    name: str
    base: str
    skeleton: bytes
    #: pack path -> the entry's bytes
    anims: Dict[str, bytes]
    scale: float
    #: how many of the copy's slots play the source's animation, and how many it fills
    carried: int
    filled: int


def _pair(source_data, dest_data, donor_name: str, base_name: str):
    """``(the source's packs, the destination's, the donor, the base)``, or why not."""
    from .mod import ModDataError
    src, _whose = animpack.packs_for(source_data)
    dst = animpack.for_data(dest_data)
    if dst is None or dst.anims is None or dst.skels is None:
        raise ModDataError(_i18n.msg("eng.animcross.no_packs", "{mod} has no animation packs of its own", mod=Path(dest_data).parent.name))
    donor = src.skeleton(donor_name) if src is not None and src.skels is not None else None
    base = dst.skeleton(base_name)
    for name, sk in ((donor_name, donor), (base_name, base)):
        if sk is None or not all(b.name for b in sk.bones):
            raise ModDataError(_i18n.msg("eng.animcross.no_skeleton", "the skeleton pack has no {name} whose bones can be told apart", name=name))
    return src, dst, donor, base


def buildable(source_data, dest_data, donor_name: str, base_name: str) -> bool:
    """Whether :func:`build` can be asked for these two."""
    from .mod import ModDataError
    try:
        _pair(source_data, dest_data, donor_name, base_name)
    except ModDataError:
        return False
    return True


_BUILT: Dict[tuple, Made] = {}


def build(source_data, dest_data, donor_name: str, base_name: str, tag: str) -> Made:
    """The destination's skeleton ``base_name`` moving as the source's ``donor_name``.
    Kept, so a port planned and then applied is converted once."""
    src, dst, donor, base = _pair(source_data, dest_data, donor_name, base_name)
    key = (str(src.dir), animpack._stamp(src.dir), str(dst.dir), animpack._stamp(dst.dir), donor_name, base_name, tag)
    if key in _BUILT:
        return _BUILT[key]
    anims: Dict[str, bytes] = {}
    done: Dict[tuple, Tuple[str, int]] = {}
    slots: Dict[int, Tuple[int, str, float]] = {}
    for j, i in slot_table(base.rome).items():
        old, new = base.slots[j], donor.slots[i]
        if old is None or new is None:
            continue
        climb = bool({"climb_up", "climb_down"} & set(skelslots.names(j, base.rome)))
        key = (new.path.lower(), climb)
        if key not in done:
            got = src.animation_for(new.path, donor.scale)
            if got is None:
                continue
            out = convert(got[0], donor, base, got[1], climb)
            path = f"data/animations/ported/{tag}/{Path(new.path).stem}_{_sha(out)[:8]}.cas"
            anims[path] = out
            done[key] = (path, struct.unpack_from("<H", out)[0])
        path, frames = done[key]
        was = animpack.resolve_slot(dst.anims, old.path, base.scale)
        slots[j] = (i, path, (frames - 1) / (was.frames - 1) if was is not None and was.frames > 1 else 1.0)
    body = clone_with(base, donor, slots).to_bytes()
    if len(_BUILT) > 8:
        _BUILT.clear()
    _BUILT[key] = Made(f"{donor_name}_{tag}_{_sha(body)[:6]}", base_name, body, anims, base.scale,
                       len(slots), len(base.filled()))
    return _BUILT[key]


def write(mades: Sequence[Made], data, dest_data) -> None:
    """``mades`` as one small pack under ``data``, headed as the destination's are, with each
    copy's ``descr_skeleton.txt`` settings for :mod:`unittransfer.animloose`."""
    dst = animpack.for_data(dest_data)
    folder = Path(data) / "animations"
    folder.mkdir(parents=True, exist_ok=True)

    def pair(stem, like, items):
        entries, at = [], animpack.HEADER_SIZE
        for name, body, counts in items:
            entries.append(animpack.PackEntry(name, at, len(body), *counts))
            at += len(body)
        idx = animpack.PackIndex(like.magic, entries, like.version, like.version2, like.filler)
        (folder / f"{stem}.idx").write_bytes(idx.to_bytes())
        (folder / f"{stem}.dat").write_bytes(idx.header() + b"".join(body for _n, body, _c in items))

    mades = list({m.name: m for m in mades}.values())
    anims = {(p, m.scale): b for m in mades for p, b in m.anims.items()}
    pair("pack", dst.anims, [(p, b, (scale, *struct.unpack_from("<HHB", b))) for (p, scale), b in anims.items()])
    pair("skeletons", dst.skels, [(m.name, m.skeleton, ()) for m in mades])
    (folder / animpack.PARTIAL).write_bytes(b"")
    text = ""
    for m in mades:
        header = animloose.type_header(dest_data, m.base)
        if header is not None:
            text += "\n".join([f"type {m.name}"] + header) + "\n"
    if text:
        (Path(data) / "descr_skeleton.txt").write_text(text, encoding="latin-1")


def plan_into_rome(source_mod, dest_mod, skeleton_name: str, base_skeleton_name: str) -> animpack.PortPlan:
    """A Medieval II skeleton's motion on a copy of Rome's ``base_skeleton_name``, planned
    into ``dest_mod``'s packs. Write it with :func:`animpack.apply_port` or
    :func:`animpack.port`; the skeleton's name there is ``plan.skeletons[0].dest_name``."""
    from .mod import ModDataError
    tag = tag_of(source_mod.name)
    try:
        made = build(source_mod.data, dest_mod.data, skeleton_name, base_skeleton_name, tag)
    except ModDataError as e:
        plan = animpack.PortPlan(source_mod.data, dest_mod.data, tag)
        plan.errors.append(str(e))
        return plan
    data = config.cache_dir("animcross") / _sha(made.skeleton)[:16] / "data"
    write([made], data, dest_mod.data)
    return animpack.plan_port(data, dest_mod.data, [made.name], tag=tag)
