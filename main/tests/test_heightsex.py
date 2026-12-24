"""Phase 143b: M2EX's exact heights survive a heights edit.

    python -m tests.test_heightsex

The claim that matters: an edit in one corner leaves every other 16-bit sample
equal, through the brush, the map check's fixes, a resize and a campaign
import; the PNG is written after the TGA, so the game still takes it; one Undo
puts both back. The game's own ``map_heights.hgt`` and ``map_heights.tga``, when
M2EX is installed, settle the scale and which way up it is.
"""
import os
import struct
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# the resize suite's clean little map, without running its checks
_src = (ROOT / "tests" / "test_mapresize.py").read_text(encoding="utf-8")
exec(_src.split('tmp = Path(_tmp.mkdtemp(prefix="ut_resize_"))')[0])  # noqa: S102

from unittransfer import campaint, heightsex, modflags  # noqa: E402
from unittransfer.campmap import CampaignMap  # noqa: E402

tmp = Path(_tmp.mkdtemp(prefix="ut_heightsex_"))
made = 0


def fresh(m2ex=True, png=True, hgt=False, png_age=0):
    """A tiny mod whose exact heights are finer than its TGA's 256 steps."""
    global made
    made += 1
    m = tiny_mod(tmp / "mods" / f"Tiny{made}")
    modflags.set_m2ex(m, m2ex)
    m = Mod(m.root)
    b = m.data / campmap.BASE_REL
    t = campmap.read_terrain(m)
    rgb = np.asarray(read(b / heightsex.TGA)[0].convert("RGB"))
    metres = heightsex.tga_metres(rgb, t)
    rng = np.random.default_rng(7)
    metres += np.where(metres > 0, rng.uniform(-1.4, 1.4, metres.shape), 0.0)
    now = time.time() - 1000
    os.utime(b / heightsex.TGA, (now, now))
    s = heightsex.to_samples(metres, t)
    if png:
        (b / heightsex.PNG).write_bytes(heightsex.write_png(s))
        os.utime(b / heightsex.PNG, (now + png_age, now + png_age))
    if hgt:
        h, w = metres.shape
        (b / heightsex.HGT).write_bytes(struct.pack("<ii", w, h)
                                        + metres[::-1].astype("<f4").tobytes())
        os.utime(b / heightsex.HGT, (now, now))
    return m, b, t, s


def png_of(b):
    return heightsex.read_png((b / heightsex.PNG).read_bytes())


def stroke(m, points=((4, 1),), rgb=(150, 150, 150)):
    sess = campaint.PaintSession(m, CampaignMap(m))
    campaint.paint(sess, {"tool": "pencil", "target": "heights",
                          "points": [list(p) for p in points],
                          "rgb": list(rgb)})
    p = campaint.plan_paint(sess)
    return p, campaint.apply_paint(p)


# ---- 1) the file ----------------------------------------------------------------
print("\n1) the file itself")
m, b, t, s = fresh()
check("16-bit samples come back as written", (png_of(b) == s).all() and s.max() > 255)
check("a height survives the round trip to a twentieth of a metre",
      np.abs(heightsex.to_metres(s, t)
             - heightsex.to_metres(heightsex.to_samples(heightsex.to_metres(s, t), t), t)
             ).max() < 0.05)
land = heightsex.first_land(t)
check("0 metres is land and a hair under it is sea",
      heightsex.to_samples(np.array([0.0, -0.001]), t).tolist() == [land, land - 1])
check("an 8-bit PNG is not taken for one", heightsex.read_png(
    (lambda o: (Image.new("L", (3, 3)).save(o, "PNG"), o.getvalue())[1])(
        __import__("io").BytesIO())) is None)

# ---- 2) the brush ------------------------------------------------------------------
print("\n2) a brush stroke")
before = files_of(m.root)
p, out = stroke(m)
new = png_of(b)
tga = np.asarray(read(b / heightsex.TGA)[0].convert("RGB"))
hit = (tga == 150).all(-1)
check(f"the stroke changed {int(hit.sum())} corner(s), and the PNG says so",
      0 < hit.sum() < 20 and p.exact and (new[hit] != s[hit]).all())
check("every other 16-bit sample is equal", (new[~hit] == s[~hit]).all())
check("a painted corner is the TGA's height",
      np.abs(heightsex.to_metres(new, t)[hit] - 150 * 1000 / 255).max() < 0.05)
check("the PNG is not older than the TGA, so the game takes it",
      (b / heightsex.PNG).stat().st_mtime >= (b / heightsex.TGA).stat().st_mtime)
check("the plan says how many corners were written",
      any(c.startswith(heightsex.PNG) for c in p.changes))
transfer.undo(out["id"])
check("one Undo puts both files back", files_of(m.root) == before)

# ---- 3) which file the game takes ----------------------------------------------------
print("\n3) dates")
m, b, t, s = fresh(png_age=-500)
raw = np.asarray(read(b / heightsex.TGA)[0].convert("RGB")).copy()
raw[0:4, 0:4] = 40                                    # edited elsewhere, after the PNG
write_tga(b / heightsex.TGA, Image.fromarray(raw.astype("uint8")).convert("RGBA"))
stroke(m, points=((5, 3),))
new = png_of(b)
check("a TGA edited after the PNG is believed where the two differ",
      np.abs(heightsex.to_metres(new, t)[0:4, 0:4] - 40 * 1000 / 255).max() < 0.05)
check("and the exact height is kept where they agree", (new[8:11, 0:4] == s[8:11, 0:4]).all())

m, b, t, s = fresh(png=False, hgt=True)
stroke(m)
new = png_of(b)
check("only an .hgt: M2EX gets a PNG made from it, newer than it",
      (new != s).sum() < 20
      and (b / heightsex.PNG).stat().st_mtime > (b / heightsex.HGT).stat().st_mtime)
m, b, t, s = fresh(m2ex=False, png=False, hgt=True)
p, _ = stroke(m)
check("the original game: no PNG is made", not p.exact and not (b / heightsex.PNG).exists())
m, b, t, s = fresh(png=False)
p, _ = stroke(m)
check("no exact file, nothing extra", not p.exact and not (b / heightsex.PNG).exists())
m, b, t, s = fresh()
(b / heightsex.PNG).write_bytes(heightsex.write_png(s[:-2]))
p, _ = stroke(m)
check("a PNG of another size is left alone, as the game leaves it", not p.exact)

# ---- 4) a resize -------------------------------------------------------------------------
print("\n4) a resize")
m, b, t, s = fresh()
before = files_of(m.root)
p = mapresize.plan(m, {"west": 2, "south": 1, "north": 1, "east": 3})
out = mapresize.apply(p)
new = png_of(b)
check("the PNG is the new size and the old map is in it, sample for sample",
      not p.errors and new.shape == (19, 27)
      and (new[2:2 + s.shape[0], 4:4 + s.shape[1]] == s).all())
check("the new ground is sea", (new[:2] < heightsex.first_land(t)).all())
back = mapresize.apply(mapresize.plan(Mod(m.root), {"west": -2, "south": -1,
                                                    "north": -1, "east": -3}))
check("shrunk back it is the file it was", (png_of(b) == s).all())
transfer.undo(back["id"])
transfer.undo(out["id"])
check("and two Undos put everything back", files_of(m.root) == before)

# ---- 5) the map check's fixes --------------------------------------------------------------
print("\n5) a fix")
m, b, t, s = fresh()
raw = np.asarray(read(b / heightsex.TGA)[0].convert("RGB")).copy()
raw[2:5, 2:5] = 0
write_tga(b / heightsex.TGA, Image.fromarray(raw.astype("uint8")).convert("RGBA"))
s[2:5, 2:5] = heightsex.first_land(t)
(b / heightsex.PNG).write_bytes(heightsex.write_png(s))
fix = mapcheck.plan_fix(Mod(m.root), ["heights_black"])
mapcheck.apply_fix(fix)
new = png_of(b)
now = np.asarray(read(b / heightsex.TGA)[0].convert("RGB"))
same = (now == raw).all(-1)
check("black land lifted in both files, the rest exact",
      not fix.errors and not same.all() and (new[same] == s[same]).all()
      and (new[~same] > s[~same]).all())

# ---- 6) the game's own pair ------------------------------------------------------------------
print("\n6) the game's own files")
real = Path("C:/Games/M2EX/data/world/maps/base")
if (real / heightsex.HGT).is_file():
    t = campmap.parse_terrain((real / "descr_terrain.txt").read_text("latin-1"))
    rgb = np.asarray(read(real / heightsex.TGA)[0].convert("RGB"))
    s = heightsex.to_samples(heightsex.read_hgt((real / heightsex.HGT).read_bytes()), t)
    same = heightsex.says_the_same(s, rgb, t)
    check(f"{same.mean():.2%} of its corners say the same height in both",
          same.mean() > 0.999)
    check("upside down they do not", heightsex.says_the_same(s[::-1], rgb, t).mean() < 0.9)
else:
    print("  M2EX is not installed - not checked")

print()
print("ALL PASSED" if all(ok) else f"{ok.count(False)} FAILED", f"({len(ok)} checks)")
sys.exit(0 if all(ok) else 1)
