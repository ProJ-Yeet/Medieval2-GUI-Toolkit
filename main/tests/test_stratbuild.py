"""A strat model built from an Armory bake (stratbuild.py, ported from the
user's Blender kit), checked by reading it back with the toolkit's own reader.

Covers:
  * read back and posed, every vertex lands where the battle model had it
  * the strat skeleton's pivots chain to the kit's bone heads
  * a bone the strat skeleton lacks folds to the bone that carries it
    (clavicle to torso, shield to left hand), one bone per vertex
  * with an attachment sheet the u halves (a 2:1 atlas), without it stays
  * install: the .cas, its .tga.dds and a descr_model_strat entry copied from
    a template, and Undo takes all three back
  * a real Divide and Conquer battle model, when that mod is installed
"""
import shutil, sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import cas, config, mesh, meshwrite, stratbuild, stratmap
from unittransfer.mod import Mod
from unittransfer.transfer import undo

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")

work = Path(_tmp.mkdtemp(prefix="ut_stratbuild_"))
cfg = work / "cfg"; cfg.mkdir()
config.CONFIG_DIR = cfg; config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"; config.LOG_PATH = cfg / "transfers.json"


def model() -> mesh.MeshFile:
    """Six vertices: a head, a right hand, a clavicle, a shield, an unweighted one."""
    m = mesh.MeshFile(source="t", format="mesh")
    m.bones = ["bone_pelvis", "bone_head", "bone_rhand", "bone_rclavical", "bone_shield"]
    pts = [(0.0, 0.70, 0.02), (0.76, 0.51, 0.0), (0.10, 0.48, 0.0),
           (-0.75, 0.50, 0.10), (0.01, 0.69, 0.03), (0.02, 0.72, 0.0)]
    bones = [1, 2, 3, 4, 1, None]
    for p in pts:
        m.positions.extend(p)
        m.normals.extend((0.0, 1.0, 0.0))
    m.uvs.extend([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 1.2, 0.7, 0.9, 0.1, 0.0, 0.0])
    ids = bytearray()
    for b in bones:
        if b is None:
            m.weights.extend((0.0, 0.0)); ids += bytes(4)
        else:
            m.weights.extend((0.8, 0.2)); ids += bytes((0, 0, b, 0))
    m.bone_ids = bytes(ids)
    m.groups.append(mesh.MeshGroup("Head", "head_01", array("H", [0, 4, 5]), 0))
    m.groups.append(mesh.MeshGroup("Body", "body_01", array("H", [1, 2, 3]), 0))
    return m


print("skeleton")
nodes, parents, pivots, world = stratbuild.skeleton()
check("root, 19 body bones and the particle node", len(nodes) == 21 and nodes[0] == "Scene_Root"
      and nodes[-1] == "Particle View 01")
chained = cas.bind_world(cas.CasScene(source="", nodes=nodes, parents=parents, pivots=pivots))
check("pivots chain back to the kit's bone heads",
      all(abs(a - b) < 1e-5 for w, c in zip(world, chained) for a, b in zip(w, c)))

print("build, read back")
m = model()
scene, report = stratbuild.build_scene(m, "textures\\x.tga", halve_u=True)
back = cas.read_cas_bytes(cas.write_cas(scene), "x.cas")
posed = cas.as_mesh(back)
src = [tuple(m.positions[v * 3:v * 3 + 3]) for g in m.groups for v in dict.fromkeys(g.indices)]
got = [tuple(posed.positions[i * 3:i * 3 + 3]) for i in range(posed.vertices)]
check("every vertex lands where the battle model had it",
      len(src) == len(got) and all(abs(a - b) < 1e-5 for s, g in zip(src, got) for a, b in zip(s, g)))
idx = {n: i for i, n in enumerate(nodes)}
body = back.objects[1]
check("clavicle folds to the torso, shield to the left hand, hand stays",
      list(body.bones) == [idx["bone_Rhand"], idx["bone_torso"], idx["bone_Lhand"]])
check("the unweighted vertex takes its nearest neighbour's bone (the head)",
      back.objects[0].bones[2] == idx["bone_head"])
check("the report says what was folded and welded", len(report) == 2)
check("u halves for the 2:1 atlas, v stays", abs(body.uvs[4] - 0.6) < 1e-6 and abs(body.uvs[5] - 0.7) < 1e-6)
check("one mesh per group, named by mesh name", [o.name for o in back.objects] == ["head_01", "body_01"])
check("one material, the texture named", back.materials[0].texture == "textures\\x.tga")
s2, _ = stratbuild.build_scene(m, "textures\\x.tga", halve_u=False)
check("without an attachment sheet u stays", abs(s2.objects[1].uvs[4] - 1.2) < 1e-6)

print("install")
root = work / "mod"
data = root / "data"
(data / "unit_models").mkdir(parents=True)
(data / "export_descr_unit.txt").write_text("", encoding="latin-1")
(data / "descr_model_strat.txt").write_bytes(
    b"; strat models\r\n\r\ntype\t\t\t\tdale_general\r\nskeleton\t\t\tstrat_named_with_army\r\n"
    b"scale\t\t\t\t0.7\r\nindiv_range\t\t\t40\r\ntexture\t\t\t\tscotland, models_strat/textures/dale_general.tga\r\n"
    b"model_flexi_m\t\t\tmodels_strat/dale_general.cas, max\r\nshadow_model_flexi\t\tmodels_strat/shadow_sword.CAS, max\r\n")
before = (data / "descr_model_strat.txt").read_bytes()
bake = work / "bake"; bake.mkdir()
meshwrite.write_mesh(model(), bake / "hero.mesh")
from PIL import Image
Image.new("RGBA", (64, 32), (200, 10, 10, 255)).save(bake / "hero.png")
Image.new("RGBA", (64, 32), (10, 10, 200, 255)).save(bake / "hero_attach.png")
mod = Mod(root)
req = dict(bake_folder=str(bake), stem="hero", name="hero_general", template="dale_general",
           factions=["england", "scotland"])
p = stratbuild.plan(mod, req)
check("plans clean", p.payload()["ok"] and p.triangles == 2)
for bad, why in ((dict(req, name="dale_general"), "a name the file has"),
                 (dict(req, name="bad name"), "a name with a space"),
                 (dict(req, template="nope"), "no template"),
                 (dict(req, factions=[]), "no faction"),
                 (dict(req, stem="gone"), "no bake")):
    check(f"refuses {why}", not stratbuild.plan(Mod(root), bad).payload()["ok"])
rec = stratbuild.apply(p)
mod = Mod(root)
e = stratmap.strat_file(mod).by_name().get("hero_general")
check("the entry is in descr_model_strat.txt, after the template",
      e is not None and e.skeleton == "strat_named_with_army" and e.factions == ["england", "scotland"])
text = (data / "descr_model_strat.txt").read_bytes().decode("latin-1")
check("it copies scale and shadow, swaps model and textures",
      "type\t\t\t\thero_general\r\n" in text and text.count("scale\t\t\t\t0.7") == 2
      and "model_flexi_m\t\t\tmodels_strat/hero_general.cas, max\r\n" in text
      and "texture\t\t\t\tengland, models_strat/textures/hero_general.tga\r\n" in text
      and text.count("shadow_model_flexi") == 2 and text.startswith(before.decode("latin-1")))
written = cas.read_cas(data / "models_strat/hero_general.cas")
check("the .cas reads back", written.triangles == 2 and len(written.nodes) == 21)
dds = (data / "models_strat/textures/hero_general.tga.dds").read_bytes()
check("the texture is a DDS of the 2:1 atlas", dds[:4] == b"DDS "
      and int.from_bytes(dds[16:20], "little") == 128 and int.from_bytes(dds[12:16], "little") == 32)
print("open it again in the Armory, from disk")
from unittransfer import armory
_id, om, tex = armory.read_external(str(data / "models_strat/hero_general.cas"))
check("the .cas opens posed: the same places as the bake",
      all(abs(a - b) < 1e-5 for a, b in zip(om.positions, cas.as_mesh(written).positions))
      and abs(om.positions[1] - 0.70) < 1e-5)
check("its texture is found beside it", all(t.lower().endswith("hero_general.tga.dds") for t in tex.values()))
check("its bones are the strat skeleton's, so it builds again unchanged",
      stratbuild.build_scene(om, "textures/x.tga", halve_u=False)[0].objects[0].bones
      == written.objects[0].bones)
undo(rec["id"])
check("undo takes all three back", (data / "descr_model_strat.txt").read_bytes() == before
      and not (data / "models_strat/hero_general.cas").exists()
      and not (data / "models_strat/textures/hero_general.tga.dds").exists())

print("a real battle model")
from tests import _realmod
dac = _realmod.mods() / "Divide_and_Conquer_EUR" / "data" / "unit_models/_units/en_lmail_hmail"
real = next(iter(sorted(dac.glob("*lod0.mesh"))), None) if dac.is_dir() else None
if real is None:
    print("  SKIPPED - needs Divide_and_Conquer_EUR")
else:
    rm = mesh.read_mesh(real)
    rm.groups = rm.groups[:6]
    sc, rep = stratbuild.build_scene(rm, "textures\\x.tga", halve_u=True)
    pb = cas.as_mesh(cas.read_cas_bytes(cas.write_cas(sc), "x.cas"))
    srcs = [rm.positions[v * 3:v * 3 + 3] for g in rm.groups for v in dict.fromkeys(g.indices)]
    worst = max(abs(a - b) for s, i in zip(srcs, range(pb.vertices))
                for a, b in zip(s, pb.positions[i * 3:i * 3 + 3]))
    check(f"{real.name}: read back within 1e-5 (worst {worst:.2e})", worst < 1e-5)

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
