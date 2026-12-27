"""The logo on a mod's Home card: which of its pictures is taken, and when there is none.

Needs no game install.

    python -m tests.test_modlogo
"""
import io
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from tests import _tmp  # noqa: E402
from unittransfer import modlogo  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


RED, BLUE, GREEN, WHITE = (200, 0, 0, 255), (0, 0, 200, 255), (0, 200, 0, 255), (255, 255, 255, 255)
game = Path(_tmp.mkdtemp(prefix="ut_logo_"))


class Mod:
    def __init__(self, name):
        self.name, self.root = name, game / "mods" / name
        self.data = self.root / "data"
        self.data.mkdir(parents=True, exist_ok=True)

    def add(self, rel, colour, size=(64, 64), at=None):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        im = Image.new("RGBA", size, (0, 0, 0, 0) if at else colour)
        if at:
            im.paste(colour, at)
        im.save(path)
        return path


def is_(mod, colour, which=""):
    im = modlogo.picture(mod, which)
    return im is not None and im.convert("RGBA").getpixel((im.width // 2, im.height // 2)) == colour


m = Mod("Nothing_Here")
check("a mod with no picture has none", modlogo.picture(m) is None and modlogo.png(m) is None)
m = Mod("Epic_Mod_EUR")
m.add("data/menu/splash.tga", GREEN, (1024, 768))
check("the first screen, where there is nothing better", is_(m, GREEN))
m.add("data/loading_screen/loading_logo.tga", WHITE, (256, 256), (100, 20, 180, 60))
im = modlogo.picture(m)
check(f"the loading screen's logo before it, without the empty space round it {im.size}", is_(m, WHITE) and im.size == (80, 40))
old = m.add("Old v5.ico", RED)
check("its icon before both", is_(m, RED))
m.add("eur.ico", BLUE)
os.utime(old, (2e9, 2e9))
check("of two icons the one that is named as the folder is, though the other is newer", is_(m, BLUE))
png = io.BytesIO()
Image.new("RGBA", (300, 300), GREEN).save(png, "PNG")
(m.root / "eur.ico").write_bytes(struct.pack("<3H4B2H2I", 0, 1, 1, 0, 0, 0, 0, 1, 32, len(png.getvalue()), 22) + png.getvalue())
check("an icon that is one bare PNG", is_(m, GREEN))
(m.root / "eur.ico").write_bytes(b"not an icon")
check("one that does not read is passed over", is_(m, RED))
small = Image.open(io.BytesIO(modlogo.png(m)))
check(f"made to the card's size {small.size}", small.width <= modlogo.SIZE[0] and small.height <= modlogo.SIZE[1])

asked = []
modlogo.exe_icon = (lambda real: lambda exe, number=0: asked.append((exe.name, number)) or Image.new("RGBA", (48, 48), RED if number else BLUE))(modlogo.exe_icon)
(game / "kingdoms.exe").write_bytes(b"MZ")
check("a Kingdoms campaign wears its helmet out of the game's program", is_(Mod("teutonic"), RED) and asked[-1] == ("kingdoms.exe", 111))
Mod("crusades").add("data/menu/splash.tga", GREEN)
check("before its first screen", is_(Mod("crusades"), RED) and asked[-1][1] == 110)
at = Mod("Medieval II")
at.root = game
check("the game itself", is_(at, RED, "med2") and asked[-1][1] == 101)
check("nobody else gets one", modlogo.picture(Mod("Another")) is None)
(game / "kingdoms.exe").unlink()
check("without the program there is none", modlogo.picture(Mod("americas")) is None)

import importlib  # noqa: E402

from unittransfer import config  # noqa: E402
importlib.reload(modlogo)
real = Path(config.detect_med2_root() or "") / "medieval2.exe"
if real.is_file():
    got = [modlogo.exe_icon(real, n) for n in (modlogo.MEDIEVAL, *modlogo.KINGDOMS.values())]
    check(f"the five helmets are in the installed game {[g and g.size for g in got]}", all(g is not None and g.width >= 48 for g in got))
else:
    print("  SKIPPED: the helmets in medieval2.exe (Medieval II is not installed)")

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
