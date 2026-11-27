"""128d: an animation from another tool onto a battle skeleton (unittransfer/animimport.py).

    python -m tests.test_animimport

The reference is Divide and Conquer's own MTW2_Mace stand_a_idle, read out of
its pack. Each file below is made from it here, so the right answer is known:

1. a .glb as the toolkit's export writes it (X mirrored): read back, every
   rotation and position as the game's;
2. the same .glb under an "Armature" node scaled 0.01, its lengths in
   centimetres: the scale found and said, the keys the same;
3. a .dae the way a COLLADA exporter wrote the modder's sample (Z up, Y and Z
   swapped, row-major pose matrices per bone, an added rest frame first):
   the axes found, the rest frame left out, the keys the same;
4. through ``animslot.from_ms3d``, the slot's door: the notes said;
5. refused: a file of another skeleton, a .glb with no animation, a file that
   is no animation.
"""
import json
import struct
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod  # noqa: E402
from unittransfer import animconvert, animimport, animloose, animpack, animslot, modelexport, skelslots  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


DATA = _realmod.mods() / "Divide_and_Conquer_EUR" / "data"
if not (DATA / "animations" / "pack.dat").is_file():
    print("SKIPPED: needs Divide_and_Conquer_EUR installed")
    sys.exit(0)

packs = animslot._own(DATA)
_e, sk = animslot._skeleton(packs, "MTW2_Mace")
slot = next(i for i in range(animpack.SKELETON_SLOTS) if skelslots.label(i) == "stand_a_idle")
cur = sk.slots[slot]
ent = animpack.resolve_slot(packs.anims, cur.path, sk.scale)
ref = animloose.to_cas(packs.anims.read_entry(ent), sk.bone_table(), ent.scale, cur.path, bone_scale=sk.scale)
BONES = [t.name for t in ref.tracks[1:]]


def worst(out):
    """The largest rotation and position difference from the reference."""
    r = p = 0.0
    by = {t.name.lower(): t for t in out.tracks}
    for t in ref.tracks[1:]:
        o = by[t.name.lower()]
        for k in range(t.rot_keys):
            r = max(r, 1 - abs(sum(a * b for a, b in zip(t.rot[k * 4:k * 4 + 4], o.rot[k * 4:k * 4 + 4]))))
        for k in range(t.pos_keys):
            p = max(p, max(abs(a - b) for a, b in zip(t.pos[k * 3:k * 3 + 3], o.pos[k * 3:k * 3 + 3])))
    return r, p


def convert(data, name):
    m3, notes = animimport.read_any(data, name, ref)
    return animconvert.ms3d_to_anim(m3, ref, bones=BONES), notes


def glb(scale=1.0, wrap=False, with_anim=True):
    b = modelexport._Bin()
    gltf = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [],
            "buffers": [], "bufferViews": b.views, "accessors": b.accessors}
    first = 1 if wrap else 0
    if wrap:
        gltf["nodes"].append({"name": "Armature", "scale": [scale] * 3, "children": []})
        gltf["scenes"][0]["nodes"].append(0)
    for i, t in enumerate(ref.tracks):
        gltf["nodes"].append({"name": t.name, "translation": [v / scale for v in modelexport._mirror(t.pivot)]})
    for i, t in enumerate(ref.tracks):
        if 0 <= t.parent < i:
            gltf["nodes"][first + t.parent].setdefault("children", []).append(first + i)
        elif wrap:
            gltf["nodes"][0]["children"].append(first + i)
        else:
            gltf["scenes"][0]["nodes"].append(first + i)
    if with_anim:
        gltf["animations"] = []
        modelexport._animation(gltf, b, "stand_a_idle", ref, {t.name.lower(): first + i for i, t in enumerate(ref.tracks)})
        if scale != 1.0:
            for s in gltf["animations"][0]["samplers"]:
                acc = b.accessors[s["output"]]
                if acc["type"] == "VEC3":
                    view = b.views[acc["bufferView"]]
                    at, n = view.get("byteOffset", 0), acc["count"] * 3
                    vals = struct.unpack_from(f"<{n}f", b.data, at)
                    struct.pack_into(f"<{n}f", b.data, at, *[v / scale for v in vals])
    gltf["buffers"] = [{"byteLength": len(b.data)}]
    return modelexport._glb(gltf, bytes(b.data))


def dae():
    """Z up, (x, y, z) of the file = (x, z, y) of the game, a rest frame first."""
    def sw(v):
        return (v[0], v[2], v[1])

    def mat(q, t):
        p =[[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]]
        m = animimport._mul(animimport._mul(p, animimport._trs(t, q)), p)
        return " ".join(f"{v:.8f}" for row in m for v in row)

    times = [0.0] + [float(t) + 0.05 for t in ref.key_times]
    anims, nodes = [], {}
    for t in ref.tracks[1:]:
        frames = [mat((0, 0, 0, 1), t.pivot)]
        for k in range(len(ref.key_times)):
            q = tuple(t.rot[k * 4:k * 4 + 4]) if t.rot_keys > k else (0, 0, 0, 1)
            p = tuple(t.pivot[c] + (t.pos[k * 3 + c] if t.pos_keys > k else 0) for c in range(3))
            frames.append(mat(q, p))
        nid = "Armature_" + t.name
        anims.append(f"""<animation id="a_{t.name}"><source id="{nid}-in"><float_array id="{nid}-in-a" count="{len(times)}">{' '.join(f'{v:.8f}' for v in times)}</float_array></source>
<source id="{nid}-out"><float_array id="{nid}-out-a" count="{len(times) * 16}">{' '.join(frames)}</float_array></source>
<sampler id="{nid}-s"><input semantic="INPUT" source="#{nid}-in"/><input semantic="OUTPUT" source="#{nid}-out"/></sampler>
<channel source="#{nid}-s" target="{nid}/transform"/></animation>""")
        nodes[t.name] = (nid, t)
    by_parent = {}
    for t in ref.tracks[1:]:
        by_parent.setdefault(ref.tracks[t.parent].name if t.parent > 0 else "", []).append(t.name)

    def node(name):
        nid, t = nodes[name]
        kids = "".join(node(c) for c in by_parent.get(name, []))
        return f'<node id="{nid}" name="{name}" sid="{name}" type="JOINT"><matrix sid="transform">{mat((0, 0, 0, 1), t.pivot)}</matrix>{kids}</node>'
    tops = "".join(node(n) for n in by_parent[""])
    return f"""<?xml version="1.0" encoding="utf-8"?>
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1"><asset><up_axis>Z_UP</up_axis></asset>
<library_animations>{''.join(anims)}</library_animations>
<library_visual_scenes><visual_scene id="Scene"><node id="Armature" name="Armature" type="NODE"><matrix sid="transform">1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1</matrix>{tops}</node></visual_scene></library_visual_scenes>
</COLLADA>""".encode("utf-8")


print("1. A .glb as the toolkit writes it")
out, notes = convert(glb(), "idle.glb")
r, p = worst(out)
check(f"every key as the game's (rotation {r:.1e}, position {p:.1e})", r < 1e-5 and p < 1e-4)
check(f"41 keys, no note ({len(out.key_times)}, {notes})", len(out.key_times) == 41 and not notes)

print("\n2. The same in centimetres under a scaled Armature")
out, notes = convert(glb(0.01, wrap=True), "idle_cm.glb")
r, p = worst(out)
check(f"the keys the same (rotation {r:.1e}, position {p:.1e})", r < 1e-5 and p < 1e-4)
check(f"the scale said ({notes})", any("scaled by 0.01" in n for n in notes))

print("\n3. A .dae, Z up, Y and Z swapped, a rest frame first")
out, notes = convert(dae(), "idle.dae")
r, p = worst(out)
check(f"the keys the same (rotation {r:.1e}, position {p:.1e})", r < 1e-5 and p < 1e-4)
check(f"the rest frame left out ({len(out.key_times)} keys, {notes})", len(out.key_times) == 41 and any("rest pose" in n for n in notes))

print("\n4. Through the slot's door")
conv, missing, notes = animslot.from_ms3d(dae(), ref, "idle.dae")
check(f"no bone missing, the note passed on ({missing}, {notes})", not missing and any("rest pose" in n for n in notes))
conv, missing, notes = animslot.from_ms3d(animconvert.write_ms3d(animconvert.cas_to_ms3d(ref)), ref, "idle.ms3d")
check("an .ms3d still read as before", not missing and not notes and worst(conv)[0] < 1e-5)

print("\n5. Refused")
other = glb().replace(b'"bone_', b'"xone_')
for label, data in (("a file of another skeleton", other), ("a .glb with no animation", glb(with_anim=False)),
                    ("a file that is no animation", b"<html></html>")):
    try:
        convert(data, "x")
        check(label, False)
    except animconvert.ConvertError as e:
        check(f"{label}: {e}", True)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
