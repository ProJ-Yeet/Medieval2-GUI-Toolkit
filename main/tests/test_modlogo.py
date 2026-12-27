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
steam = game / "steam"
modlogo._steam = lambda: steam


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


def is_(mod, colour, app=""):
    im = modlogo.picture(mod, app)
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

for app, colour in ((modlogo.KINGDOMS_APP, RED), (modlogo.MEDIEVAL, BLUE)):
    (steam / "appcache/librarycache" / app / "0a1b").mkdir(parents=True)
    Image.new("RGB", (460, 215), colour[:3]).save(steam / "appcache/librarycache" / app / "0a1b" / "logo.png")
check("a Kingdoms campaign that brings none wears Steam's", is_(Mod("teutonic"), RED))
check("one that brings its own does not", Mod("crusades").add("data/menu/splash.tga", GREEN) and is_(Mod("crusades"), GREEN))
check("the game itself", is_(Mod("Medieval II"), BLUE, modlogo.MEDIEVAL))
check("nobody else gets Steam's", modlogo.picture(Mod("Another")) is None)
modlogo._steam = lambda: None
check("without Steam there is none", modlogo.picture(Mod("americas")) is None)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
