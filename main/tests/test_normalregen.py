"""Phase 130g: a model entry's normal maps made again from its colour sheets.

    python -m tests.test_normalregen

A mod is built in a temp folder from an installed mod's modeldb and one
entry's colour sheets; its normals are planned, written and taken back by Undo.
"""
import io
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import armbake, config, gamepack, normalregen, sprites, transfer  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

# the Log and backups in a folder of the run's own, never the user's
cfg = Path(_tmp.mkdtemp(prefix="ut_normals_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


print("== the height-to-normal step, on a known picture ==")
ramp = np.zeros((8, 16, 4), np.uint8)
ramp[..., :3] = (np.arange(16) * 16)[None, :, None]
ramp[..., 3] = 255
n = armbake.normal_pixels(ramp, armbake.NORMAL_GENERIC)
mid = n[4, 8]
check(f"art growing lighter to the right tilts the normal against it ({tuple(mid[:3])})",
      mid[0] < 128 and abs(int(mid[1]) - 128) <= 2 and mid[2] > 128)

src = _realmod.pick("Divide_and_Conquer_EUR", need="unit_models/battle_models.modeldb")
real = Mod(src)
print(f"\n== on {real.name}'s modeldb ==")
# an entry whose every colour sheet is in the mod's own data/, with a normal named
entry = None
for e in real.modeldb.entries:
    rows = [t for t in e.main_textures if t.normal and t.normal != "0"]
    if rows and len(rows) <= 6 and all((Path(real.data) / normalregen._clean(t.texture)).is_file() for t in rows):
        entry = e
        break
check(f"an entry to try it on ({entry.name if entry else '-'})", entry is not None)
if entry is None:
    sys.exit(1)

root = Path(_tmp.mkdtemp(prefix="ut_normals_")) / "mods" / "NormalsTest"
db = root / "data" / "unit_models" / "battle_models.modeldb"
db.parent.mkdir(parents=True)
shutil.copy2(Path(real.data) / "unit_models" / "battle_models.modeldb", db)
for t in entry.main_textures + entry.attach_textures:
    rel = normalregen._clean(t.texture)
    f = Path(real.data) / rel
    if f.is_file():
        (root / "data" / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, root / "data" / rel)
mod = Mod(root)

p = normalregen.plan(mod, [entry.name])
rows = p["rows"]
check(f"one row per normal the entry names ({len(rows)})",
      len(rows) == len({normalregen._clean(t.normal).lower() for t in entry.main_textures + entry.attach_textures
                        if t.normal and t.normal != "0" and t.texture and t.texture != "0"}))
check("each made from a colour sheet the mod has", all(r["readable"] and r["from"] == "mod" for r in rows
                                                       if (root / "data" / r["texture"]).is_file()))
check("none of them in the mod yet", not any(r["in_mod"] for r in rows))
try:
    normalregen.plan(mod, ["no_such_entry_here"])
    check("an entry the mod has not is refused", False)
except normalregen.NormalError:
    check("an entry the mod has not is refused", True)

print("\n== written, and undone ==")
# one normal there before, so Undo has a file to put back as well as ones to take away
first = root / "data" / rows[0]["normal"]
first.parent.mkdir(parents=True, exist_ok=True)
first.write_bytes(b"the old normal")
rec = normalregen.apply(mod, [entry.name], {"strength": 1.5})
written = [root / "data" / r for r in rec["done"]]
check(f"every readable row written ({len(rec['done'])} written, {len(rec['skipped'])} skipped)",
      len(rec["done"]) == sum(1 for r in rows if r["readable"]) and all(f.is_file() for f in written))
tex = written[0].read_bytes()
dds = sprites.texture_to_dds(tex) if written[0].suffix.lower() == ".texture" else tex
img = Image.open(io.BytesIO(dds)).convert("RGBA")
src_img = Image.open(io.BytesIO(__import__("unittransfer.icons", fromlist=["x"])._decode_to_png(
    gamepack.lookup(rows[0]["texture"], mod)[0], 0)))
check(f"a DXT5 sheet the size of its colour sheet ({img.size})", dds[:4] == b"DDS " and img.size == src_img.size)
a = np.asarray(img).astype(int)
check(f"and a normal map: blue up, red and green about the middle (mean {a[..., :3].mean(axis=(0, 1)).round()})",
      a[..., 2].mean() > 200 and 90 < a[..., 0].mean() < 166 and 90 < a[..., 1].mean() < 166)
check("the setting asked for is recorded", rec["options"]["setting"]["strength"] == 1.5)
check("the one it replaced is backed up, the rest are new",
      rec["manifest"]["backed_up"] == [rows[0]["normal"]] and len(rec["manifest"]["created"]) == len(rec["done"]) - 1)
log = [r for r in config.load_log() if r.get("id") == rec["id"]]
check("one Log record", len(log) == 1 and log[0]["action"] == "normals")
check("the Log's Undo runs and marks it undone", transfer.undo(rec["id"]).get("undone") is True)
check("Undo puts the old normal back and takes the new ones away",
      first.read_bytes() == b"the old normal" and not any(f.is_file() for f in written[1:]))

print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
