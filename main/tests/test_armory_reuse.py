"""An export whose parts all wear one texture pair keeps it (2026-12-07).

A model made of parts that all come on the same main and attachment sheets
needs no new sheets: its UVs already address them. By default the export
then writes the model with its UVs untouched and the sheets as they are;
"Bake textures anyway" (``rebake``) packs and bakes as before. Parts on more
than two sheets, or dyed, or stamped, are always baked.
"""
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import _realmod
from unittransfer import armbake, mesh

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")

src = next(_realmod.mods().glob("*/data/unit_models/mounts/barded_horse/mount_barded_horse_lod0.mesh"), None)
if src is None:
    print("  [SKIP] no installed mod carries mount_barded_horse_lod0.mesh")
    sys.exit(0)

tmp = Path(tempfile.mkdtemp(prefix="ut_reuse_"))
try:
    shutil.copy(src, tmp / "horse.mesh")
    horse = mesh.read_mesh(tmp / "horse.mesh")
    W = 256
    yy, xx = np.mgrid[0:W, 0:W]
    art = np.stack([xx, yy, np.full_like(xx, 90), np.full_like(xx, 255)], -1).astype(np.uint8)
    Image.fromarray(art).save(tmp / "sheet.png")
    Image.fromarray(art[::-1].copy()).save(tmp / "other.png")
    key = "ext|" + str(tmp / "horse.mesh").lower()

    def project(textures):
        return {"assets": [{"kind": "external", "path": str(tmp / "horse.mesh"), "textures": textures}],
                "collections": [], "objects": [
                    {"id": i + 1, "name": g.name, "mesh": g.texture_group, "flag": g.flag,
                     "src": [{"asset": key, "group": i}], "t": [0, 0, 0], "r": [0, 0, 0], "s": [1, 1, 1]}
                    for i, g in enumerate(horse.groups)]}
    one = {str(i): str(tmp / "sheet.png") for i in range(len(horse.groups))}
    proj = project(one)
    im_of = lambda p: Image.open(p)

    check("parts all on one sheet can keep it", armbake.reuse_sheets(proj, None, im_of) is not None)
    two = dict(one, **{"0": str(tmp / "other.png")})
    check("parts on two different sheets of their own are baked", armbake.reuse_sheets(project(two), None, im_of) is None)
    dyed = project(one)
    dyed["objects"][0]["dye"] = {"color": [150, 24, 24], "blend": "keepshade"}
    check("a dyed part is baked", armbake.reuse_sheets(dyed, None, im_of) is None)
    check("unless dyes are not applied", armbake.reuse_sheets(dyed, None, im_of, settings={"dyes": False}) is not None)

    P = armbake.plan(proj, None, {}, image_of=im_of)
    check("the UV menu's plan says the sheets are kept, and nothing has to fit", P["reuse"] and P["fits"])
    PB = armbake.plan(proj, None, {"rebake": True}, image_of=im_of)
    check("with Bake textures anyway it says nothing is kept", not PB["reuse"])

    got = armbake.bake(proj, None, {}, str(tmp / "kept"), "kept", image_of=im_of)
    back = mesh.read_mesh(tmp / "kept" / "kept.mesh")
    check(f"the default export keeps the sheets ({', '.join(got['files'])})",
          got.get("reused") and "kept.texture" in got["files"] and "kept_normal.texture" in got["files"])
    check("the model's UVs are its own, untouched",
          np.allclose(np.asarray(back.uvs), np.asarray(horse.uvs), atol=1e-4))
    check("every vertex and triangle is written",
          (back.vertices, back.triangles) == (horse.vertices, horse.triangles))
    kept = np.asarray(Image.open(tmp / "kept" / "kept.png").convert("RGBA"))
    check("the sheet is the source's own pixels, same size", kept.shape == art.shape and np.array_equal(kept, art))

    again = armbake.bake(proj, None, {"rebake": True}, str(tmp / "baked"), "baked", image_of=im_of)
    rb = mesh.read_mesh(tmp / "baked" / "baked.mesh")
    check("Bake textures anyway packs new UVs as before",
          not again.get("reused") and not np.allclose(np.asarray(rb.uvs), np.asarray(horse.uvs), atol=1e-4))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
