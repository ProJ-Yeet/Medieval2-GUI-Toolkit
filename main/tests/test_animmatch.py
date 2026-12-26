"""One skeleton's bones paired up with another's (unittransfer/animmatch.py, Phase 149i).

    python -m tests.test_animmatch

1. A man, and the same man made by somebody else: every bone by another name, a second
   back bone, a toe and a cloak more, no collarbone and no jaw. The pairs are the right
   ones, side for side.
2. An action carried across: every joint both have turns in the world as it did, so the
   hands and feet are where they were, whatever bones lie between; the same skeleton
   gives the same action back; one at half the size stands on the ground. A bone the
   action holds off its rest all along sits where the new body has it.
3. The installed mods' kinds of body, each on each: no left limb on a right one, no
   leg on an arm.
"""
import math
import re
import sys
from array import array
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod  # noqa: E402
from unittransfer import animmatch as M, animpack, animslot, casanim  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def skeleton(rows, size=1.0):
    at = {n: i for i, (n, _p, _o) in enumerate(rows)}
    return NS(scale=1.0, bones=[NS(name=n, parent=at.get(p, -1), pos=tuple(v * size for v in o)) for n, p, o in rows])


def limb(side, x, names, parent, offs):
    out = []
    for n, (dx, dy, dz) in zip(names, offs):
        out.append((n.format(s=side), parent, (dx * x, dy, dz)))
        parent = n.format(s=side)
    return out


ARM, LEG = [(.16, -.05, 0), (.30, .01, -.01), (.28, 0, .02)], [(.095, 0, 0), (.02, -.46, .01), (.02, -.40, -.03)]
MAN = [("bone_pelvis", "", (0, .97, 0)), *limb("R", 1, ["bone_{s}Thigh", "bone_{s}lowerleg", "bone_{s}foot"], "bone_pelvis", LEG),
       ("bone_abs", "bone_pelvis", (0, .21, 0)), ("bone_torso", "bone_abs", (0, .21, 0)), ("bone_head", "bone_torso", (0, .24, 0)),
       ("bone_jaw", "bone_head", (0, .02, .08)),
       *limb("R", 1, ["bone_{s}clavical", "bone_{s}upperarm", "bone_{s}elbow", "bone_{s}hand"], "bone_torso", [(.013, .13, -.03)] + ARM),
       *limb("L", -1, ["bone_{s}clavical", "bone_{s}upperarm", "bone_{s}elbow", "bone_{s}hand"], "bone_torso", [(.013, .13, -.03)] + ARM),
       *limb("L", -1, ["bone_{s}Thigh", "bone_{s}lowerleg", "bone_{s}foot"], "bone_pelvis", LEG)]
OTHER = [("Hips", "", (0, .97, 0)), ("Spine", "Hips", (0, .14, 0)), ("Spine1", "Spine", (0, .14, 0)), ("Spine2", "Spine1", (0, .14, 0)),
         ("Neck", "Spine2", (0, .14, -.01)), ("Head", "Neck", (0, .10, .01)), ("cloak_top", "Spine2", (0, .05, -.1)),
         *limb("Left", -1, ["{s}Arm", "{s}ForeArm", "{s}Hand"], "Spine2", [(.173, .08, -.03)] + ARM[1:]),
         *limb("Right", 1, ["{s}Arm", "{s}ForeArm", "{s}Hand"], "Spine2", [(.173, .08, -.03)] + ARM[1:]),
         *limb("Left", -1, ["{s}UpLeg", "{s}Leg", "{s}Foot", "{s}Toe"], "Hips", LEG + [(0, -.05, .12)]),
         *limb("Right", 1, ["{s}UpLeg", "{s}Leg", "{s}Foot", "{s}Toe"], "Hips", LEG + [(0, -.05, .12)])]
man, them = skeleton(MAN), skeleton(OTHER)


def pairs(a, b):
    return {b.bones[i].name: a.bones[j].name for i, j in M.match(a, b).items()}


print("\n1) the pairs")
p = pairs(them, man)
WANT = {"bone_pelvis": "Hips", "bone_head": "Head", "bone_abs": "Spine", "bone_torso": "Spine2",
        **{f"bone_{s}{a}": f"{S}{b}" for s, S in (("R", "Right"), ("L", "Left"))
           for a, b in (("Thigh", "UpLeg"), ("lowerleg", "Leg"), ("upperarm", "Arm"), ("elbow", "ForeArm"), ("hand", "Hand"))}}
check("hips, back, head, both arms and legs, each to its own side", all(p.get(k) == v for k, v in WANT.items()))
check("the collarbones and the jaw have nobody, the cloak is nobody's", not {"bone_jaw", "bone_Rclavical", "bone_Lclavical"} & set(p) and "cloak_top" not in p.values())
q = pairs(man, them)
check("and the other way", q["RightHand"] == "bone_Rhand" and q["LeftUpLeg"] == "bone_LThigh" and "cloak_top" not in q and "Spine1" not in q)
again = pairs(man, skeleton([(n.replace("_", " ").upper(), pn.replace("_", " ").upper(), o) for n, pn, o in MAN]))
check("the same names in capitals and with spaces are the same bones", len(again) == len(MAN) and again["BONE LELBOW"] == "bone_Lelbow")

print("\n2) an action carried across")


def turn(ax, deg):
    s = math.sin(math.radians(deg) / 2)
    return [ax[0] * s, ax[1] * s, ax[2] * s, math.cos(math.radians(deg) / 2)]


def action(sk, n=9):
    a = casanim.Animation(source="t", key_times=array("f", [i * .05 for i in range(n)]), length=(n - 1) * .05)
    a.tracks.append(casanim.Track("Scene Root", -1, (0, 0, 0)))
    for i, b in enumerate(sk.bones):
        t = casanim.Track(b.name, b.parent + 1, b.pos)
        ax = ((1, 0, 0), (0, 1, 0), (0, 0, 1))[i % 3]
        t.rot = array("f", [v for f in range(n) for v in turn(ax, (7 + 3 * i) * math.sin(f / 2))])
        if i == 0:
            t.pos = array("f", [v for f in range(n) for v in (0, -.05 * f / n, .1 * f)])
        a.tracks.append(t)
    return a


def joints(a, sk, f):
    rows = casanim.sample(a, a.key_times[f])
    out = []
    for i, r in enumerate(rows[1:]):
        k = sk.bones[i].parent
        up, base = (out[k][1], out[k][0]) if k >= 0 else ([0, 0, 0, 1], (0, 0, 0))
        x, y, z, w = up
        v = r["pos"]
        t = [2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])]
        place = tuple(base[c] + v[c] + w * t[c] + (y * t[2] - z * t[1], z * t[0] - x * t[2], x * t[1] - y * t[0])[c] for c in range(3))
        b = r["rot"]
        out.append((place, [w*b[0] + x*b[3] + y*b[2] - z*b[1], w*b[1] - x*b[2] + y*b[3] + z*b[0], w*b[2] + x*b[1] - y*b[0] + z*b[3], w*b[3] - x*b[0] - y*b[1] - z*b[2]]))
    return {b.name: o[0] for b, o in zip(sk.bones, out)}


def furthest(a, sa, b, sb, names):
    return max(math.dist(joints(a, sa, f)[x], joints(b, sb, f)[y]) for f in range(len(a.key_times)) for y, x in names.items())


src = action(them)
out, still = M.carry(src, them, man, len(man.bones), M.match(them, man))
LIMBS = {k: v for k, v in WANT.items() if re.search("Thigh|leg|pelvis", k)}
d = furthest(src, them, out, man, LIMBS)
check(f"the legs are where they were on every frame ({d * 1000:.2f} mm)", d < 1e-3)
rel = lambda j, a, b: [p - q for p, q in zip(j[a], j[b])]
d = max(math.dist(rel(joints(src, them, f), "RightHand", "RightArm"), rel(joints(out, man, f), "bone_Rhand", "bone_Rupperarm")) for f in range(9))
check(f"so is the arm, from its own shoulder, with no collarbone turned ({d * 1000:.2f} mm)", d < 1e-3 and "bone_Rclavical" in still)
same, gone = M.carry(action(man), man, man, len(man.bones), M.match(man, man))
check("on the same skeleton it is the same action", not gone and furthest(action(man), man, same, man, {b.name: b.name for b in man.bones}) < 1e-5)
small = skeleton(MAN, .5)
half, _g = M.carry(action(man), man, small, len(man.bones), M.match(man, small))
big_, small_ = joints(action(man), man, 8), joints(half, small, 8)
check("at half the size it goes half as far and stands on the ground", all(math.dist([v / 2 for v in big_[k]], small_[k]) < 2e-3 for k in ("bone_Lfoot", "bone_pelvis", "bone_Rhand")))
check("no jump between keys: each turn goes the short way", all(sum(t.rot[k * 4 + c] * t.rot[k * 4 + 4 + c] for c in range(4)) > 0 for t in out.tracks if t.rot_keys > 1 for k in range(t.rot_keys - 1)))

# 2026-12-26, seen in the game: a troll's skeleton rests its head 40 cm forward, its push holds it straight up
hunched = skeleton([(n, pn, (0, .43, .40) if n == "bone_head" else tuple(v * 1.8 for v in o)) for n, pn, o in MAN])
held = action(hunched)
head = next(i for i, b in enumerate(MAN) if b[0] == "bone_head")
held.tracks[head + 1].pos = array("f", [0, .07, -.40] * 9)
AT = lambda a: [[a.tracks[head + 1].pivot[c] + (a.tracks[head + 1].pos[f * 3 + c] if a.tracks[head + 1].pos_keys else 0) for c in range(3)] for f in range(9)]
for how, got in (("paired", M.carry(held, hunched, man, len(man.bones), M.match(hunched, man))[0]), ("by name", animslot.onto(held, man, len(man.bones))[0])):
    check(f"a bone held off its rest all along sits at the new body's own rest ({how})", all(math.dist(p, (0, .24, 0)) < 1e-6 for p in AT(got)))
held.tracks[head + 1].pos = array("f", [v for f in range(9) for v in (0, .07 + .01 * f, -.40)])
for how, got in (("paired", M.carry(held, hunched, man, len(man.bones), M.match(hunched, man))[0]), ("by name", animslot.onto(held, man, len(man.bones))[0])):
    up = [p[1] for p in AT(got)]
    check(f"what it moves on top of that goes over, by the length of the bone ({how})", abs(up[0] - .24) < 1e-6 and abs(up[8] - up[0] - .08 * .24 / math.hypot(.43, .40)) < 1e-6)
alike = action(man)
alike.tracks[head + 1].pos = array("f", [0, .03, -.02] * 9)
check("on a bone that rests in the same place it is kept as it was", all(math.dist(p, (0, .27, -.02)) < 1e-6 for a in (M.carry(alike, man, man, len(man.bones), M.match(man, man))[0], animslot.onto(alike, man, len(man.bones))[0]) for p in AT(a)))

print("\n3) the installed mods' bodies")
place = _realmod.mods() / "Divide_and_Conquer_EUR" / "data"
if not (place / "animations" / "skeletons.dat").is_file():
    print("  SKIPPED: needs Divide_and_Conquer_EUR")
else:
    packs, kinds = animpack.for_data(place), {}
    for e in packs.skels.entries:
        s = packs.skeleton(e.name)
        if len(s.bones) > 15:
            kinds.setdefault(tuple(M._key(b.name) for b in s.bones), s)

    def side(n):
        m = re.search(r"left|right|(?<=_)[fr]_([lr])|bone_([lr])(?=thigh|low|foot|clav|upper|elbow|hand)", n.lower())
        return "" if not m else {"left": "l", "right": "r"}.get(m.group(0)) or m.group(1) or m.group(2)

    seen = wrong = 0
    for a in kinds.values():
        for b in kinds.values():
            for i, j in M.match(a, b).items():
                seen += 1
                wrong += side(b.bones[i].name) != side(a.bones[j].name)
    check(f"{len(kinds)} kinds of body on each other: {seen} pairs, {wrong} on the wrong side", len(kinds) > 10 and seen and not wrong)
    troll, spear = packs.skeleton("lotr_troll"), packs.skeleton("MTW2_Spear")
    check("a troll's platform is a man's hips, the rest has the same names", pairs(troll, spear)["bone_pelvis"].lower() == "bone_e_platform" and len(pairs(troll, spear)) == 20)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
