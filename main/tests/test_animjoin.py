"""Part of an action at its own speed, and one action joined onto another."""
import math
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod                                                   # noqa: E402
from unittransfer import animedit, animpack, animslot, casanim               # noqa: E402
from unittransfer.mod import Mod                                             # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def turn(deg):
    return (0.0, math.sin(math.radians(deg) / 2), 0.0, math.cos(math.radians(deg) / 2))


def anim(keys, travel, first, last, x=0.0):
    """``keys`` keys 0.05 s apart: the pelvis goes ``travel`` metres ahead, the
    arm turns from ``first`` to ``last`` degrees, the head keeps still."""
    a = casanim.Animation(source="t", version=3.2, key_times=array("f", [k * .05 for k in range(keys)]), length=(keys - 1) * .05)
    f = [k / (keys - 1) for k in range(keys)]
    a.tracks = [casanim.Track("Scene Root", -1, (0.0, 0.0, 0.0)),
                casanim.Track("bone_pelvis", 0, (0.0, 1.0, 0.0), rot=array("f", [0, 0, 0, 1] * keys),
                              pos=array("f", [v for q in f for v in (x, 0.0, travel * q)])),
                casanim.Track("bone_arm", 1, (0.2, 0.4, 0.0), rot=array("f", [v for q in f for v in turn(first + (last - first) * q)])),
                casanim.Track("bone_head", 1, (0.0, 0.6, 0.0), rot=array("f", [0, 0, 0, 1]))]
    return a


def refused(fn):
    try:
        fn()
    except animedit.EditError:
        return True
    return False


near = lambda a, b, e=1e-4: len(a) == len(b) and all(abs(x - y) <= e for x, y in zip(a, b))
angle = lambda t, k: round(math.degrees(2 * math.atan2(t.rot[k * 4 + 1], t.rot[k * 4 + 3])), 2)

print("\n1) part of it at its own speed")
walk = anim(11, 1.0, 0, 90)
half = animedit.apply_edits(walk, {"part": {"from": 2, "to": 6, "speed": 0.5}})
check("the stretch takes twice as long, the rest as long as before",
      near(half.key_times, [0, .05, .1, .2, .3, .4, .5, .55, .6, .65, .7]) and abs(half.length - .7) < 1e-4)
check("no key is changed", half.tracks[1].pos == walk.tracks[1].pos and half.tracks[2].rot == walk.tracks[2].rot)
both = animedit.apply_edits(walk, {"trim": [1, 9], "cut": [3, 4], "part": {"from": 5, "to": 7, "speed": 2}, "speed": 2})
check("with a trim, a cut and a speed, its keys numbered as the file has them",
      near(both.key_times, [0, .025, .05, .0625, .075, .1, .125]))
at = animedit.moments(walk.key_times, {"trim": [1, 9], "cut": [3, 4], "part": {"from": 5, "to": 7, "speed": 2}, "speed": 2})
check("a sound or a hit goes with its key: before the trim, kept, cut away, after the cut, past the end",
      near([at(0), at(2), at(3), at(6), at(10)], [0, .025, .05, .0625, .125]))
check("refused: keys that are not there, no speed",
      refused(lambda: animedit.apply_edits(walk, {"part": {"from": 4, "to": 40, "speed": 2}}))
      and refused(lambda: animedit.apply_edits(walk, {"part": {"from": 4, "to": 5, "speed": 0}})))

print("\n2) another one joined on")
stop = anim(5, 0.0, 180, 180, x=7.0)
one = animedit.apply_edits(walk, {"join": {"slot": 1, "blend": 0}}, stop)
check("one after the other, on the game's frames", len(one.key_times) == 15 and abs(one.length - .7) < 1e-4)
pel, arm = one.tracks[1], one.tracks[2]
check("the first plays as it did", near(pel.pos[:33], walk.tracks[1].pos) and angle(arm, 10) == 90)
check("the second goes on where the first came to, not back where it was made", near(pel.pos[33:36], (0, 0, 1)) and near(pel.pos[-3:], (0, 0, 1)))
check("...in its own pose", angle(arm, 11) == angle(arm, 14) == 180)
soft = animedit.apply_edits(walk, {"join": {"slot": 1, "blend": .2}}, stop)
turns = [angle(soft.tracks[2], k) for k in range(len(soft.key_times))]
check("a blend overlaps the two, so the whole is that much shorter", abs(soft.length - .5) < 1e-4 and len(soft.key_times) == 11)
check("...untouched before it, never jumping in it, the second's pose after",
      turns[6] == 54 and turns[10] == 180 and turns == sorted(turns) and max(b - a for a, b in zip(turns, turns[1:])) < 60)
check("a bone that keeps still in both stays one key", soft.tracks[3].rot_keys == 1)
check("the speed is the first one's, what comes after is done to both",
      abs(animedit.apply_edits(walk, {"speed": 2, "join": {"slot": 1, "blend": 0}}, stop).length - .45) < 1e-4
      and near(animedit.apply_edits(walk, {"scale": [2, 2, 2], "join": {"slot": 1, "blend": 0}}, stop).tracks[1].pos[-3:], (0, 0, 2)))
check("refused: a join with nothing to join, a blend below nothing",
      refused(lambda: animedit.apply_edits(walk, {"join": {"slot": 1}}))
      and refused(lambda: animedit.apply_edits(walk, {"join": {"slot": 1, "blend": -1}}, stop)))

print("\n3) in a mod's own packs, planned and not written")
real = _realmod.mods(required=False)
dac = real / "Divide_and_Conquer_EUR" if real else None
if dac is None or not (dac / "data/animations/skeletons.dat").is_file():
    print("  skipped: Divide and Conquer is not installed")
else:
    mod = Mod(dac)
    packs = animpack.open_packs(mod.data / "animations")
    sk = packs.skeleton("MTW2_Swordsman")
    sounds = [i for i, s in enumerate(sk.slots) if s is not None and s.events and s.path]
    a, b = sounds[0], sounds[1]
    p = animslot.plan_edit(mod, "MTW2_Swordsman", a, {"join": {"slot": b, "blend": .1}})
    check("it is planned", p.ok and not p.errors)
    frames = lambda i: animpack.PackedAnimation(packs.anims.read_entry(animpack.resolve_slot(packs.anims, sk.slots[i].path, sk.scale))).frames
    whole = animpack.PackedAnimation(p.data).frames
    check(f"as long as both less the blend ({frames(a)} and {frames(b)} frames make {whole})", abs(whole - (frames(a) + frames(b) - 1 - 2)) <= 1)
    ev = p.new_slot.events
    check("the first's sounds where they were, the second's after them",
          [e.start for e in ev[:len(sk.slots[a].events)]] == [e.start for e in sk.slots[a].events]
          and len(ev) == len(sk.slots[a].events) + len(sk.slots[b].events)
          and all(e.start >= frames(a) - 4 and e.start < whole for e in ev[len(sk.slots[a].events):]))
    cut = animslot.plan_edit(mod, "MTW2_Swordsman", a, {"part": {"from": 0, "to": 4, "speed": 0.5}})
    check("a slowed start moves every later sound back by as much",
          [e.start for e in cut.new_slot.events] == [min(e.start, 4) * 2 + max(e.start - 4, 0) for e in sk.slots[a].events])
    check("an empty slot to join is said", any("empty" in x for x in animslot.plan_edit(
        mod, "MTW2_Swordsman", a, {"join": {"slot": next(i for i, s in enumerate(sk.slots) if s is None or not s.path), "blend": 0}}).errors))

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
