"""The UV menu's "Use the attachment sheet when full" (2026-12-07).

A mount from a mod's entry has one sheet, so every part of it lands on the
main sheet and the attachment sheet stays unused until the user moves blocks
by hand or takes the overflow's way out (which also scales down). With the
option on, what the main sheet cannot hold goes to the attachment sheet on
its own, nothing scaled, and the bake takes the same plan.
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

tmp = Path(tempfile.mkdtemp(prefix="ut_spill_"))
try:
    shutil.copy(src, tmp / "horse.mesh")
    horse = mesh.read_mesh(tmp / "horse.mesh")
    W = 512
    yy, xx = np.mgrid[0:W, 0:W]
    Image.fromarray(np.stack([xx % 256, yy % 256, np.full_like(xx, 90), np.full_like(xx, 255)], -1)
                    .astype(np.uint8)).save(tmp / "sheet.png")
    key = "ext|" + str(tmp / "horse.mesh").lower()
    proj = {"assets": [{"kind": "external", "path": str(tmp / "horse.mesh"),
                        "textures": {str(i): str(tmp / "sheet.png") for i in range(len(horse.groups))}}],
            "collections": [], "objects": [
                {"id": i + 1, "name": g.name, "mesh": g.texture_group, "flag": g.flag,
                 "src": [{"asset": key, "group": i}], "t": [0, 0, 0], "r": [0, 0, 0], "s": [1, 1, 1]}
                for i, g in enumerate(horse.groups)]}
    im_of = lambda p: Image.open(p)
    # every part on the main sheet, as a mod's horse is; one texture would be
    # kept as it is (test_armory_reuse), so these ask for a bake
    main_only = {str(i + 1): "main" for i in range(len(horse.groups))}
    # at 512 with a 1% margin the horse needs more than one sheet and less than two
    small = {"size": {"both": 512}, "margin": 1.0, "obj_sheet": main_only, "rebake": True}

    off = armbake.plan(proj, None, small, image_of=im_of)
    check(f"without the option a small main sheet leaves islands off it ({len(off['sheets']['main']['left'])})",
          not off["fits"] and off["sheets"]["main"]["left"] and not off["sheets"]["attach"]["blocks"])

    on = armbake.plan(proj, None, dict(small, spill=True), image_of=im_of)
    check(f"with it, what the main sheet cannot hold goes to the attachment sheet "
          f"({len(on['sheets']['attach']['blocks'])} block(s), {on['auto']})",
          on["fits"] and on["sheets"]["attach"]["blocks"] and not on["sheets"]["main"]["left"])
    check("nothing is scaled down for it",
          all(b["scale"] == 1.0 for S in on["sheets"].values() for b in S["blocks"]))
    check("and the plan says how many moved", (on["auto"] or {}).get("moved", 0) == len(on["sheets"]["attach"]["blocks"]))

    roomy = armbake.plan(proj, None, {"obj_sheet": main_only, "spill": True, "rebake": True}, image_of=im_of)
    check("a horse that fits one sheet keeps to it with the option on",
          roomy["fits"] and not roomy["sheets"]["attach"]["blocks"])

    got = armbake.bake(proj, None, dict(small, spill=True), str(tmp / "out"), "spilt", image_of=im_of)
    check(f"the bake writes both sheets ({', '.join(got['files'])})",
          "spilt_attach.texture" in got["files"] and "spilt.texture" in got["files"])
    back = mesh.read_mesh(tmp / "out" / "spilt.mesh", layout=True)
    check("and the model says which parts use the attachment sheet",
          any(g.sheets in ("attach", "both") for g in back.groups))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
