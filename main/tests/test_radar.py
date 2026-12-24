"""Phase 143e: the radar's two pictures drawn from the campaign map.

    python -m tests.test_radar

The whole map fills the picture, whatever its size; each province is its
starting owner's colour and the sea is one colour; a picture the mod ships
keeps its size and its kind of TGA; one Undo puts both back.
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# the resize suite's clean little map, without running its checks
_src = (ROOT / "tests" / "test_mapresize.py").read_text(encoding="utf-8")
exec(_src.split('tmp = Path(_tmp.mkdtemp(prefix="ut_resize_"))')[0])  # noqa: S102

from unittransfer import mapquery, modflags, radar  # noqa: E402

RED, BLUE = (200, 30, 30), (30, 30, 200)
CAMP = "imperial_campaign"
root = Path(_tmp.mkdtemp(prefix="ut_radar_")) / "mods" / "Tiny"
mod = tiny_mod(root)
(mod.data / "descr_sm_factions.txt").write_text("".join(
    f"faction\t\t\t\t{f}\nculture\t\t\t\tnorthern_european\nreligion\t\t\tcatholic\n"
    f"primary_colour\t\tred {c[0]}, green {c[1]}, blue {c[2]}\n"
    f"secondary_colour\tred 0, green 0, blue 0\n\n" for f, c in (("england", RED), ("slave", BLUE))),
    encoding="latin-1")
mod = Mod(root)


def facts():
    return mapquery.Facts(mod, campmap.CampaignMap(mod), CAMP)


f = facts()
check("the provinces' owners are read", {r.name: r.owner for r in f.regions if r.name}
      == {"A_Province": "england", "B_Province": "england", "C_Province": "slave"})
a = np.asarray(radar.draw(f, (W, H))).astype(int)
near = lambda p, c: abs(np.array(p) - np.array(c)).max() < 6                 # noqa: E731
check("a tile a pixel: england's land its colour, the rebels' theirs, the sea one colour",
      near(a[0, 0], RED) and near(a[1, 6], RED) and near(a[5, 0], BLUE) and all(near(p, radar.SEA) for p in a[6]))
check("a settlement's and a port's pixel is its province's", near(a[1, 2], RED) and near(a[5, 6], BLUE))
check("two provinces of one owner have no line between them", near(a[1, 3], RED) and near(a[1, 4], RED))
check("two owners have", a[3, 0].sum() < a[2, 0].sum() * 0.7)
big = np.asarray(radar.draw(f, (W * 10, H * 5))).astype(int)
check("another shape is the whole map stretched over it",
      big.shape[:2] == (H * 5, W * 10) and near(big[2, 5], RED) and near(big[27, 5], BLUE) and near(big[34, 75], radar.SEA))

camp = mod.data / campstrat.CAMPAIGN_DIR_REL / CAMP
write_tga(camp / "radar_map2.tga", Image.new("RGB", (64, 40), (1, 2, 3)), depth=24, image_type=10, desc=0x20)
before = files_of(root)
v = radar.view(mod, CAMP)["pictures"]
check("the sizes: the usual one, and the shipped picture's own",
      [(p["present"], p["size"]) for p in v] == [(False, [250, 125]), (True, [64, 40])])
rec = radar.apply(mod, facts(), CAMP)
one, i1 = read(camp / "radar_map1.tga")
two, i2 = read(camp / "radar_map2.tga")
check("written at those sizes", one.size == (250, 125) and two.size == (64, 40))
check("the shipped one keeps its kind of TGA", (i2.image_type, i2.depth, i2.descriptor) == (10, 24, 0x20))
check("both the right way up", all(near(im.convert("RGB").getpixel((3, 3)), RED)
      and near(im.convert("RGB").getpixel((im.width // 2, im.height - 2)), radar.SEA) for im in (one, two)))
transfer.undo(rec["id"])
check("one Undo puts both back", files_of(root) == before)

for d in sorted(_realmod.MODS.iterdir()) if _realmod.MODS.is_dir() else []:
    if not (d / "data/world/maps/base/map_regions.tga").is_file() \
            or not (d / "data" / campstrat.CAMPAIGN_DIR_REL / CAMP / campstrat.STRAT_NAME).is_file():
        continue
    modflags.set_m2ex(Mod(d), True)             # in this suite's own settings
    m = Mod(d)
    fa = mapquery.Facts(m, campmap.CampaignMap(m), CAMP)
    im = radar.draw(fa, (500, 250))
    seen = len(set(im.resize((250, 125), Image.Resampling.NEAREST).getdata()))
    check(f"{d.name}: drawn, {seen} colours in it", seen > 20)

print()
print("ALL PASSED" if all(ok) else f"{ok.count(False)} FAILED", f"({len(ok)} checks)")
sys.exit(0 if all(ok) else 1)
