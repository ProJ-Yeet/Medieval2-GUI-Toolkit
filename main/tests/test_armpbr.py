"""The PBR mask M2EX reads beside a colour sheet, baked by Armory Studio.

    python -m tests.test_armpbr

Nothing installed is needed: the models, their maps and the mods are made here.

1. a model from disk whose materials bring maps, or only a material's name
2. maps found by their names beside the image, packed ones taken apart
3. sheets an export keeps: the mask they have, or each part's material
4. off is off, and a mask an earlier bake left does not outlive its layout
5. the files go where their texture goes: installed under another name, moved,
   transferred, packed; and the cleanup never offers them
"""
import base64
import json
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import _tmp  # noqa: E402
from unittransfer import armbake, armory, armpbr, bmdb, bmdborganise, config, edit, icons, modeldb, pack  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402
from unittransfer.transfer import TransferOptions, plan_transfer  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_armpbr_"))
config.CONFIG_DIR = tmp / "cfg"; config.BACKUP_DIR = tmp / "cfg" / "backups"
config.SETTINGS_PATH = tmp / "cfg" / "settings.json"; config.LOG_PATH = tmp / "cfg" / "transfers.json"
armory.ARMORY_DIR = tmp / "armory"
W = 64


def image(name, rgba, size=W):
    Image.fromarray(np.full((size, size, 4), rgba, np.uint8)).save(tmp / name)
    return str(tmp / name)


def gltf(name, parts):
    """A model of one quad per part, each on the whole of its own image."""
    quad = struct.pack("<12f", 0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0) + struct.pack("<8f", .1, .1, .9, .1, .9, .9, .1, .9) \
        + struct.pack("<6H", 0, 1, 2, 0, 2, 3)
    images, mats = [], []

    def tex(f):
        images.append({"uri": f})
        return {"index": len(images) - 1}
    for m in parts:
        pbr = {k: v for k, v in m.items() if k.endswith("Factor")}
        if m.get("colour"):
            pbr["baseColorTexture"] = tex(m["colour"])
        if m.get("mr"):
            pbr["metallicRoughnessTexture"] = tex(m["mr"])
        mats.append({"pbrMetallicRoughness": pbr, **({"occlusionTexture": tex(m["ao"])} if m.get("ao") else {})})
    doc = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": len(quad), "uri": "data:;base64," + base64.b64encode(quad).decode()}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 48}, {"buffer": 0, "byteOffset": 48, "byteLength": 32},
                           {"buffer": 0, "byteOffset": 80, "byteLength": 12}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3"},
                         {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC2"},
                         {"bufferView": 2, "componentType": 5123, "count": 6, "type": "SCALAR"}],
           "images": images, "textures": [{"source": i} for i in range(len(images))], "materials": mats,
           "nodes": [{"name": f"part{i}", "mesh": i} for i in range(len(parts))],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": i}]}
                      for i in range(len(parts))]}
    (tmp / name).write_text(json.dumps(doc), encoding="utf-8")
    return str(tmp / name)


def project(path, materials, textures=None):
    return {"assets": [{"kind": "external", "path": path, "textures": textures or {}}], "collections": [], "objects": [
        {"id": i + 1, "name": f"part{i}", "material": m, "src": [{"asset": "ext|" + path.lower(), "group": i}],
         "t": [0, 0, 0], "r": [0, 0, 0], "s": [1, 1, 1]} for i, m in enumerate(materials)]}


def seen(*pngs):
    """The colours the masks hold over more than a sliver of them."""
    px, n = np.unique(np.concatenate([np.asarray(Image.open(f).convert("RGBA")).reshape(-1, 4) for f in pngs]), axis=0, return_counts=True)
    return {tuple(int(v) for v in p) for p, c in zip(px, n) if c > 150}


def masks(folder):
    """What a bake's masks hold, the main sheet's and the attachment's."""
    return seen(*(tmp / folder).glob("man*_pbr.png"))


ON = {"pbr": {"on": True}}
image("a.png", (200, 30, 30, 255)); image("b.png", (30, 200, 30, 255))
image("mr.png", (0, 64, 255, 255)); image("ao.png", (100, 100, 100, 255), 32)

print("1. a glTF's own maps, and a part with none")
two = gltf("two.gltf", [{"colour": "a.png", "mr": "mr.png", "ao": "ao.png"}, {"colour": "b.png"}])
proj = project(two, ["fabric", "leather"])
plan = armbake.plan(proj, None, dict(ON))
check("the plan says which parts bring maps", [o["source_pbr"] for o in plan["objects"]] == [True, False])
check("and nothing of it while PBR is off", "source_pbr" not in armbake.plan(proj, None, {})["objects"][0])
got = armbake.bake(proj, None, dict(ON), str(tmp / "out"), "man")
check(f"a mask beside the sheet, as the game's own file and a picture ({[f for f in got['files'] if 'pbr' in f]})",
      {"man_pbr.texture", "man_pbr.png"} <= set(got["files"]))
have = masks("out")
check(f"metal, shade and roughness out of the maps: metal 255, shade 100, roughness 64 ({sorted(have)})", (255, 100, 0, 64) in have)
check("the other part has its material's: leather, roughness 0.6", (0, 255, 0, 153) in have)
check("and the rest of the sheet is what the game takes for no mask", armpbr.NEUTRAL in have)
back = Image.open(__import__("io").BytesIO(icons._decode_to_png(tmp / "out" / "man_pbr.texture", 0))).convert("RGBA")
diff = np.abs(np.asarray(back).astype(int) - np.asarray(Image.open(tmp / "out" / "man_pbr.png").convert("RGBA")).astype(int))
check(f"the .texture holds the same four channels (off by {np.median(diff):.0f}, {np.percentile(diff, 95):.0f} at most in 95%)",
      np.percentile(diff, 95) <= 8 and back.size == Image.open(tmp / "out" / "man.png").size)
art = np.asarray(Image.open(tmp / "out" / "man.png").convert("RGBA")); mask = np.asarray(Image.open(tmp / "out" / "man_pbr.png").convert("RGBA"))
red = (art[..., 0] > 190) & (art[..., 1] < 40)
check("the metal lies exactly under the metal part's art", red.any() and (mask[red][:, 0] == 255).all() and (mask[~red & (art[..., 3] == 0)][:, 0] == 0).all())
own = dict(ON, pbr={"on": True, "materials": {"leather": {"metal": 0.5, "rough": 0.2}}})
armbake.bake(proj, None, own, str(tmp / "own"), "man")
check("a material set by hand", (128, 255, 0, 51) in masks("own"))
fac = gltf("factor.gltf", [{"colour": "a.png", "metallicFactor": 1.0, "roughnessFactor": 0.2}, {"colour": "b.png"}])
armbake.bake(project(fac, ["fabric", "fabric"]), None, dict(ON), str(tmp / "fac"), "man")
check("a material's numbers count where it has no maps", (255, 255, 0, 51) in masks("fac"))
pv = armbake.preview(proj, None, dict(ON), side=64)
check("the preview shows it", pv["sheets"]["main"]["pbr"].startswith("data:image/png") and "pbr" not in armbake.preview(proj, None, {}, side=64)["sheets"]["main"])

print("2. maps by their names")
image("helm_d.png", (90, 90, 90, 255)); image("helm_s.png", (255, 200, 120, 255)); image("coat_basecolor.png", (90, 60, 30, 255))
image("coat_Roughness.png", (40, 40, 40, 255)); image("coat_Metallic.png", (10, 10, 10, 255)); image("coat_AO.png", (77, 77, 77, 255))
bare = gltf("bare.gltf", [{}, {}])
armbake.bake(project(bare, ["metal", "fabric"], {"0": str(tmp / "helm_d.png"), "1": str(tmp / "coat_basecolor.png")}), None,
             dict(ON), str(tmp / "named"), "man")
have = masks("named")
check(f"a packed _s: metal, gloss turned round, shade ({sorted(have)})", (255, 120, 0, 55) in have)
check("separate maps of one set", (10, 77, 0, 40) in have)

print("3. sheets kept as they are")
one = gltf("one.gltf", [{"colour": "c.png"}])
image("c.png", (120, 120, 120, 255))
r = armbake.bake(project(one, ["metal"]), None, dict(ON), str(tmp / "kept"), "man")
m = np.asarray(Image.open(tmp / "kept" / "man_pbr.png").convert("RGBA"))
check("a part's material under its own triangles, the rest as without a mask",
      r.get("reused") and tuple(m[32, 32]) == (255, 255, 0, 89) and tuple(m[1, 1]) == armpbr.NEUTRAL)
image("c_pbr.png", (12, 34, 56, 78))
armbake.bake(project(one, ["metal"]), None, dict(ON), str(tmp / "kept2"), "man")
check("the mask the sheet has already is kept whole", seen(tmp / "kept2" / "man_pbr.png") == {(12, 34, 56, 78)})

print("4. off")
r = armbake.bake(proj, None, {}, str(tmp / "out"), "man")
check("no mask is written, and the earlier bake's pair is gone", not any("pbr" in f for f in r["files"]) and not list((tmp / "out").glob("*_pbr*")))
(tmp / "out" / "man_pbr.texture").write_bytes(b"mine")
armbake.bake(proj, None, {}, str(tmp / "out"), "man")
check("a file that is no bake's pair is left alone", (tmp / "out" / "man_pbr.texture").read_bytes() == b"mine")

print("5. wherever its texture goes")
check("the names", modeldb.pbr_beside("a/x.texture") == ["a/x_pbr.texture", "a/x_pbrn.texture"]
      and not modeldb.pbr_beside("a/x_pbr.texture") and not modeldb.pbr_beside("a/x.mesh") and not modeldb.pbr_beside("0"))
s = lambda v: f"{len(v)} {v}"


def make(name, units):
    data = tmp / name / "data"
    (data / "unit_models/_units/guard").mkdir(parents=True); (data / "text").mkdir()
    entry = lambda n: (f"{s(n)}\n1 1\n{s('unit_models/_units/guard/' + n + '.mesh')} 6400\n1\n{s('england')}\n"
                       f"{s('unit_models/_units/guard/' + n + '.texture')}\n{s('unit_models/_units/guard/' + n + '_normal.texture')}\n1 0\n0\n"
                       f"1\n{s('none')}\n{s('MTW2_Spear')} {s('MTW2_Spear_Secondary')}\n0\n0\n-1\n0 0 0 0 0 0\n")
    names = units or ["other"]
    (data / "unit_models/battle_models.modeldb").write_text(
        f"{len(modeldb.ARCHIVE_MAGIC)} {modeldb.ARCHIVE_MAGIC} 3 0 0 0 0 {len(names) + 1} 0 0\n5 blank " + " ".join(["0"] * 39) + "\n"
        + "\n".join(map(entry, names)), encoding=modeldb.ENCODING)
    (data / "export_descr_unit.txt").write_text("\n".join(
        f"type {n}\ndictionary {n}\ncategory infantry\nclass heavy\nsoldier {n}, 40, 0, 1\narmour_ug_levels 0\narmour_ug_models {n}\nownership england\n"
        for n in names), encoding="latin-1")
    (data / "text/export_units.txt").write_text("".join(f"{{{n}}}{n}\n" for n in names), encoding="utf-16")
    (data / "descr_sm_factions.txt").write_text("faction england\nculture northern_european\n")
    for n in units:
        for end in (".mesh", ".texture", "_normal.texture", "_pbr.texture"):
            (data / f"unit_models/_units/guard/{n}{end}").write_bytes(f"{n}{end}".encode())
    return Mod(tmp / name)


src, dst = make("src", ["guard"]), make("dst", [])
stray = src.data / "unit_models/_units/guard/old_pbr.texture"
stray.write_bytes(b"x")
offered = [o["rel"].rsplit("/", 1)[-1] for o in bmdb.audit(src)["orphans"]]
check(f"the cleanup offers only the mask of a texture nothing uses ({offered})", offered == ["old_pbr.texture"])
rels = [r for _s, r in plan_transfer(src, "guard", dst, TransferOptions()).asset_files]
check("a transfer brings it, beside its texture", {r.replace("_pbr", "") for r in rels if "_pbr" in r} == {r for r in rels if r.endswith("guard.texture")} != set())
check("so does a unit pack", "unit_models/_units/guard/guard_pbr.texture" in [r for _s, r in pack._entry_files(src, ["guard"])])
moves = {m["old"].rsplit("/", 1)[-1]: m["new"] for m in bmdborganise.plan(src, [{"folder": "unit_models/england", "entries": ["guard"], "units": []}])["moves"]}
check(f"sorting models into folders moves it with its texture ({moves.get('guard_pbr.texture')})",
      moves.get("guard_pbr.texture", "").rsplit("/", 1)[0] == moves["guard.texture"].rsplit("/", 1)[0])
p = SimpleNamespace(errors=[], copies=[], changes=[], warnings=[])
edit._plan_file_copy(p, dst, src.data / "unit_models/_units/guard/guard.texture", "unit_models/new", "knight.texture")
check("an install under another name renames it too", [r for _s, r in p.copies] == ["unit_models/new/knight.texture", "unit_models/new/knight_pbr.texture"])

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
