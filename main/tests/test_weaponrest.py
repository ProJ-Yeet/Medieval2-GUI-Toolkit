"""128h: a weapon hidden at rest, shown where its actions bring it back (unittransfer/weaponrest.py).

    python -m tests.test_weaponrest

Planned (nothing written) on a Divide and Conquer unit whose sword is weighted
to its hand and whose weapon skeleton is MTW2_Sword_Primary:

1. the model copy: the sword's vertices on bone_weapon01 alone, moved by d;
   every other vertex as it was; so each sword vertex keeps its place
   relative to the bone's new rest place;
2. the skeleton copy: bone_weapon01's pivot moved by d, its inverse rest
   matrix by -d, the hand as it was;
3. an action that shows it: the bone's packed position is the old rest place
   at every frame, so the sword is in the hand;
4. an action that does not: no weapon animation, so the bone sits on its new
   pivot, d away;
5. the model entry names the copies; refused: a part the model has not got,
   a weapon skeleton the entry does not use.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod  # noqa: E402
from unittransfer import animkit, animpack, animslot, mesh, skelslots, weaponrest  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


DAC = _realmod.mods() / "Divide_and_Conquer_EUR"
if not (DAC / "data" / "animations" / "pack.dat").is_file():
    print("SKIPPED: needs Divide_and_Conquer_EUR installed")
    sys.exit(0)

mod = Mod(DAC)
ENTRY, WEAPON, D = "castamir", "MTW2_Sword_Primary", (0.0, -50.0, -50.0)
info = weaponrest.parts(mod, ENTRY)
sword = [x["name"] for x in info["parts"] if x["bone"] == "bone_rhand" and "primary" in x["name"].lower()]
check(f"the sword part found, on the hand ({sword})", len(sword) == 1)
e = mod.modeldb.by_name()[ENTRY]
packs = animslot._own(mod.data)
_b, body = animslot._skeleton(packs, e.animations[0].primary_skeleton)
show = weaponrest.show_slots(mod, ENTRY)
hidden = next(i for i, _s in body.filled() if skelslots.label(i).startswith("walk"))
p = weaponrest.plan(mod, ENTRY, WEAPON, sword, show, name="ut_test_rest")
check(f"planned ({p.payload()['errors'][:3]})", p.ok)

print("\n1. The model copy")
rel, blob = p.extra_files[0]
old = mesh.read_mesh(DAC / "data" / e.lods[0][0])
new = mesh.read_mesh_bytes(blob, rel)
gi = next(i for i, g in enumerate(old.groups) if g.name == sword[0])
mine = set(old.groups[gi].indices)
wb = [b.lower() for b in new.bones].index("bone_weapon01")
check(f"written beside the old one ({rel})", rel.endswith("_wbone.mesh"))
check("every sword vertex on bone_weapon01 alone",
      all(new.bone_ids[v * 4 + 2] == wb and new.weights[v * 2] == 1.0 for v in mine))
moved = all(abs(new.positions[v * 3 + c] - old.positions[v * 3 + c] - D[c]) < 1e-3 for v in mine for c in range(3))
check("and moved by d", moved)
rest = [v for v in range(old.vertices) if v not in mine]
check("every other vertex as it was", all(new.positions[v * 3:v * 3 + 3] == old.positions[v * 3:v * 3 + 3]
                                          and new.bone_ids[v * 4:v * 4 + 4] == old.bone_ids[v * 4:v * 4 + 4] for v in rest))

print("\n2. The skeleton copy")
sk = animpack.PackedSkeleton(p.skeleton_bytes)
_o, orig = animslot._skeleton(packs, WEAPON)
bi = next(i for i, b in enumerate(sk.bones) if b.name.lower() == "bone_weapon01")
# the sword followed the hand: the bone now rests on the hand itself, moved by d
check(f"the pivot is the hand's own place moved by d ({[round(v, 3) for v in sk.bones[bi].pos]})",
      all(abs(sk.bones[bi].pos[c] - D[c]) < 1e-5 for c in range(3)))
check("its inverse rest matrix: minus the hand's rest place, less d",
      all(abs(sk.bones[bi].matrix[r * 4 + 3] - orig.bones[0].matrix[r * 4 + 3] + D[r]) < 1e-5 for r in range(3)))
check("the hand as it was", sk.bones[0].pos == orig.bones[0].pos and sk.bones[0].matrix == orig.bones[0].matrix)
# a skinned vertex follows the bone relative to its rest place: that offset is unchanged
w_old = [-orig.bones[0].matrix[r * 4 + 3] for r in range(3)]      # the hand it followed
w_new = [-sk.bones[bi].matrix[r * 4 + 3] for r in range(3)]
v = next(iter(mine))
check("each sword vertex keeps its place relative to the hand it followed",
      all(abs((new.positions[v * 3 + c] - w_new[c]) - (old.positions[v * 3 + c] - w_old[c])) < 1e-3 for c in range(3)))

print("\n3. An action that shows it")
by_slot = {r.slot: r for r in p.rows}
row = by_slot[show[0]]
pa = animpack.PackedAnimation(row.data)
check(f"{skelslots.label(show[0])}: the bone keyed", bi in pa.moving)
k = pa.moving.index(bi)
pos = [tuple(pa.positions[(f * pa.pos_bones + k) * 3:(f * pa.pos_bones + k) * 3 + 3]) for f in range(pa.frames)]
check(f"on the hand every frame ({[round(x, 3) for x in pos[0]]})",
      all(abs(q[c]) < 1e-4 for q in pos for c in range(3)))
check("the slot plays it", sk.slots[show[0]].path == row.new_path)
labels = {skelslots.label(i) for i in show}
check(f"the engaged stance shows it too ({sorted(x for x in labels if x.startswith('ready'))[:4]})",
      {"ready", "shuffle_left", "step_forward"} <= labels and "stand_a_idle" not in labels and "walk" not in labels)
check(f"the {len(show)} fight actions share one entry", len({by_slot[s].new_path for s in show}) == 1)

print("\n4. An action that does not")
check(f"{skelslots.label(hidden)}: no weapon animation, so default: not keyed",
      hidden not in by_slot and sk.slots[hidden] is None)
dflt = sk.slots[animkit.DEFAULT_SLOT]
ent = animpack.resolve_slot(packs.anims, dflt.path, sk.scale)
check("default leaves the bone on its pivot, d away", bi not in animpack.PackedAnimation(packs.anims.read_entry(ent)).moving)

print("\n5. The entry, and refusals")
text = p.modeldb_text
check("the entry names the skeleton copy and the model copy", "ut_test_rest" in text and rel in text)
bad = weaponrest.plan(mod, ENTRY, WEAPON, ["no_such_part"], show, name="ut_test_rest2")
check(f"a part the model has not got: {bad.errors[:1]}", not bad.ok)
bad = weaponrest.plan(mod, ENTRY, "MTW2_Pike_Primary", sword, show, name="ut_test_rest3")
check(f"a weapon skeleton the entry does not use: {bad.errors[:1]}", not bad.ok)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
