"""Phase 144f: pictures to DXT5, by the toolkit's own encoder (dxt.py).

    python -m tests.test_dxt

Nothing installed is needed. Pillow reads back what is written, as the judge.

1. The file: the header the game's textures had from nvcompress, byte for byte, the
   levels and their lengths, sizes that are no multiple of four.
2. Colours: one colour, a ramp, noise and a painted edge, each within a limit, and
   closer than Pillow's quick encoder.
3. Alpha: a cut-out stays on or off, a soft edge and a full ramp come back.
4. The same picture gives the same bytes, whatever is worked out side by side.
"""
import io
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import dxt  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def back(raw: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGBA")).astype(int)


def picture(rgb, alpha=255) -> np.ndarray:
    a = np.empty(rgb.shape[:2] + (4,), np.uint8)
    a[..., :3], a[..., 3] = np.clip(np.rint(rgb), 0, 255), np.clip(np.rint(alpha), 0, 255)
    return a


def ours(a: np.ndarray) -> np.ndarray:
    return back(dxt.dds(Image.fromarray(a, "RGBA"), mipmaps=False))


def quick(a: np.ndarray) -> np.ndarray:
    buf = io.BytesIO()
    Image.fromarray(a, "RGBA").save(buf, "DDS", pixel_format="DXT5")
    return back(buf.getvalue())


def rms(x, y) -> float:
    return float(np.sqrt(((x - y.astype(int)) ** 2).mean()))


rng = np.random.default_rng(11)
yy, xx = np.mgrid[0:256, 0:256].astype(float)

print("1) the file")
noise = picture(rng.integers(0, 256, (256, 256, 3)), rng.integers(0, 256, (256, 256)))
flat = dxt.dds(Image.fromarray(noise, "RGBA"), mipmaps=False)
# what nvcompress -bc3 -nomips wrote for 256 x 256, its name in the reserved words left out
want = bytearray(128)
want[:32] = b"DDS " + struct.pack("<7I", 124, 0x81007, 256, 256, 65536, 0, 0)
want[76:112] = struct.pack("<2I4s5I", 32, 4, b"DXT5", 0, 0, 0, 0, 0) + struct.pack("<I", 0x1000)
check("one level: nvcompress's header, and 16 bytes for each 4x4 block", flat[:128] == bytes(want) and len(flat) == 128 + 65536)
odd = Image.fromarray(noise[:61, :35], "RGBA")
raw = dxt.dds(odd)
lengths = [((max(1, 35 >> i) + 3) // 4) * ((max(1, 61 >> i) + 3) // 4) * 16 for i in range(6)]
check("35 x 61 with its smaller copies: six levels down to 1 x 1", struct.unpack_from("<I", raw, 28)[0] == 6
      and struct.unpack_from("<2I", raw, 12) == (61, 35) and len(raw) == 128 + sum(lengths))
check("said in the header as a texture with levels", struct.unpack_from("<I", raw, 8)[0] == 0xA1007 and struct.unpack_from("<I", raw, 108)[0] == 0x401008)
check("and it reads back at its size", back(raw).shape == (61, 35, 4))
step = picture(np.dstack([xx, yy, 255 - xx]))
check("each block is in its place", rms(ours(step), step) < 6)

print("\n2) colours")
worst = 0
for c in [(18, 18, 18), (138, 16, 18), (7, 200, 251), (127, 128, 129), (255, 255, 255), (0, 0, 0), *rng.integers(0, 256, (40, 3))]:
    a = picture(np.zeros((4, 4, 3)) + np.array(c))
    worst = max(worst, np.abs(ours(a)[..., :3] - a[..., :3].astype(int)).max())
check(f"a block of one colour is at most 2 of 255 off in any channel ({worst})", worst <= 2)
ramp = picture(np.dstack([xx, xx * 0.7, 40 + xx * 0.4]))
check(f"a ramp ({rms(ours(ramp), ramp):.2f}, Pillow {rms(quick(ramp), ramp):.2f})", rms(ours(ramp), ramp) < 2)
cloth = 18 + rng.integers(0, 22, (256, 256))
dist = np.abs((yy - 0.6 * xx - 20) / np.hypot(1, 0.6))
paint = np.clip(6.5 - dist, 0, 1)[..., None]
painted = picture(np.dstack([cloth] * 3) * (1 - paint) + np.array([138, 16, 18]) * paint)
at = np.abs(dist - 6.5) < 2
o, q = (np.abs(f(painted)[..., :3] - painted[..., :3].astype(int))[at].mean() for f in (ours, quick))
check(f"red paint's edge on black cloth ({o:.1f}, Pillow {q:.1f})", o < 5 < q)
check("noise, which no four colours hold, is no worse than Pillow's", rms(ours(noise)[..., :3], noise[..., :3]) <= rms(quick(noise)[..., :3], noise[..., :3]))

print("\n3) alpha")
grey = np.full((256, 256, 3), 90.0)
cut = picture(grey, np.where((xx + yy) % 7 < 3, 255, 0))
check("on or off stays on or off", (ours(cut)[..., 3] == cut[..., 3]).all())
soft = picture(grey, np.clip((np.hypot(xx - 128, yy - 128) - 80) * 90 + 128, 0, 255))
off = np.abs(ours(soft)[..., 3] - soft[..., 3].astype(int))
hard = (soft[..., 3] == 0) | (soft[..., 3] == 255)
check(f"a soft edge: what is off or on stays exactly so, the rest within 26 ({off.max()})", off[hard].max() == 0 and off.max() <= 26)
fade = picture(grey, xx)
check(f"a fade within 1 ({np.abs(ours(fade)[..., 3] - fade[..., 3].astype(int)).max()})", np.abs(ours(fade)[..., 3] - fade[..., 3].astype(int)).max() <= 1)

print("\n4) the same every time")
big = Image.fromarray(np.tile(noise, (3, 3, 1)), "RGBA")          # nine times over: enough for several pieces
one = dxt.dds(big, mipmaps=False)
pieces, dxt.PIECE = dxt.PIECE, 1 << 30                             # all in one piece
check("in pieces side by side or in one", dxt.dds(big, mipmaps=False) == one)
dxt.PIECE = pieces
corner = back(one)[256:512, 256:512]
check("and a tile in the middle is the tile alone", (corner == back(flat)).all())

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
