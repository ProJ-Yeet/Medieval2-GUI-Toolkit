"""Building art copied between cultures, mods and the game; fitting and framing.

Asked for on the Discord suggestions forum (2026-12-10, "Building suggestions"):
copy a level's art from the culture on screen to the others, take art from the
base game or another mod (packed art included), and have an uploaded picture
cut to the size the game's UI expects, with the game's frame on the big one.
What is pinned here:

  * a copy from this mod's culture writes ``#<culture>_<level>`` into each
    target culture, byte for byte when nothing has to change, and skips the
    culture it was copied from
  * a level can borrow another level's picture, and a copy from another mod or
    from the game's own art lands the same way
  * ``fit`` cuts a picture of any size to the mod's card size
  * the frame is the border all the game's ``_constructed`` pictures share, and
    ``frame`` lays exactly that border over the copied picture
  * a ``.dds`` already answering to a target's name is removed, and Undo puts
    the mod back as it was
  * the picture-replace dialog's plan and apply take ``fit`` and ``frame`` too
  * the small picture goes into ``buildings/construction`` as well, the file the
    game shows while the level can be built (Discord, 2026-12-27): the source's
    own one, or its small picture where it has none

    python -m tests.test_building_art
"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import buildings, config, images
from unittransfer.mod import Mod
from unittransfer.transfer import undo

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"

from PIL import Image  # noqa: E402


def paint(path: Path, w, h, colour, fmt="TGA"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (w, h), colour).save(path, format=fmt)
    return path


EDB = """\
building barracks
{
	levels town_watch militia_barracks
	{
		town_watch city requires factions { england, }
		{
			capability
			{
			}
			construction  1
			cost  400
		}
		militia_barracks city requires factions { england, }
		{
			capability
			{
			}
			construction  2
			cost  800
		}
	}
	plugins
	{
	}
}
"""


def make_mod(name):
    root = Path(_tmp.mkdtemp(prefix=f"ut_bart_{name}_"))
    (root / "data").mkdir(parents=True)
    (root / "data" / "export_descr_unit.txt").write_text("", encoding="latin-1")
    (root / "data" / "export_descr_buildings.txt").write_text(EDB, encoding="latin-1")
    return root


root = make_mod("here")
ui = root / "data" / "ui"
NE = ui / "northern_european" / "buildings"
small = paint(NE / "#northern_european_town_hall.tga", 78, 62, (200, 40, 40, 255))
paint(NE / "#northern_european_town_watch.tga", 78, 62, (200, 40, 40, 255))
paint(NE / "#northern_european_town_watch_constructed.tga", 300, 245, (40, 200, 40, 255))
# a .dds already answering to one target's name
paint(ui / "southern_european" / "buildings" / "#southern_european_town_watch.dds",
      78, 62, (9, 9, 9, 255), "DDS")
mod = Mod(root)
before = {p.relative_to(root).as_posix(): p.read_bytes()
          for p in root.rglob("*") if p.is_file()}


class Reg:
    def __init__(self, mods):
        self.mods = mods

    def names(self):
        return list(self.mods)

    def get(self, n):
        return self.mods[n]


other_root = make_mod("there")
paint(other_root / "data" / "ui" / "gondor" / "buildings" / "#gondor_stables_constructed.tga",
      512, 400, (10, 10, 200, 255))
reg = Reg({"Here": mod, "There": Mod(other_root)})

# A raw vanilla UI: three constructed pictures with one shared 19 px frame
van = Path(_tmp.mkdtemp(prefix="ut_bart_van_"))
for i, culture in enumerate(("eastern_european", "greek", "middle_eastern")):
    im = Image.new("RGBA", (300, 245), (90, 60, 30, 255))
    inner = Image.new("RGBA", (300 - 38, 245 - 38), (i * 80, 255 - i * 80, 30, 255))
    im.paste(inner, (19, 19))
    for x in range(300):                      # a soft shadow on the outer pixels
        im.putpixel((x, 0), (0, 0, 0, 3))
    p = van / culture / "buildings" / f"#{culture}_inn_constructed.tga"
    p.parent.mkdir(parents=True, exist_ok=True)
    im.save(p, format="TGA")

print("\n1) copy from the culture on screen to the others")
body = {"level": "town_watch", "to": ["northern_european", "southern_european", "nordic"],
        "kinds": ["small", "large"],
        "from": {"where": "mod", "culture": "northern_european"}}
p = buildings.plan_art_copy(mod, body, reg, van)
rels = sorted(r["rel"] for r in p["rows"])
check("plans the pictures for the two other cultures, not the source itself",
      p["ok"] and rels == sorted([
          "ui/southern_european/buildings/#southern_european_town_watch.tga",
          "ui/southern_european/buildings/construction/#southern_european_town_watch.tga",
          "ui/nordic/buildings/construction/#nordic_town_watch.tga",
          "ui/southern_european/buildings/#southern_european_town_watch_constructed.tga",
          "ui/nordic/buildings/#nordic_town_watch.tga",
          "ui/nordic/buildings/#nordic_town_watch_constructed.tga"]))
check("the .dds answering to one target's name is to be removed",
      any(r["drops"] == ["ui/southern_european/buildings/#southern_european_town_watch.dds"]
          for r in p["rows"]))
check("a plan writes nothing",
      not (ui / "nordic").exists())
r = buildings.apply_art_copy(mod, body, reg, van)
nordic = ui / "nordic" / "buildings" / "#nordic_town_watch.tga"
check("the copy lands", r["ok"] and nordic.is_file())
check("byte for byte when nothing had to change",
      nordic.read_bytes() == (NE / "#northern_european_town_watch.tga").read_bytes())
queue = ui / "nordic" / "buildings" / "construction" / "#nordic_town_watch.tga"
check("the construction folder gets the small picture too",
      queue.is_file() and queue.read_bytes() == nordic.read_bytes())
check("the .dds is gone",
      not (ui / "southern_european" / "buildings" / "#southern_european_town_watch.dds").exists())
undo(r["id"])
after = {p.relative_to(root).as_posix(): p.read_bytes()
         for p in root.rglob("*") if p.is_file()}
check("Undo puts the mod back as it was", after == before)

print("\n1b) the picture in the construction folder")
own = paint(NE / "construction" / "#northern_european_town_watch.tga", 64, 51, (7, 7, 7, 255))
old = paint(ui / "nordic" / "buildings" / "construction" / "#nordic_town_watch.dds", 64, 51, (1, 1, 1, 255), "DDS")
r = buildings.apply_art_copy(mod, dict(body, to=["nordic"]), reg, van)
check("the source's own one is copied where it has one",
      queue.read_bytes() == own.read_bytes() and nordic.read_bytes() != own.read_bytes())
check("a .dds there with the same name is removed", not old.exists())
undo(r["id"])
check("Undo takes it back out", old.is_file() and not queue.exists())
p = buildings.plan_art_copy(mod, dict(body, to=["nordic"], kinds=["large"]), reg, van)
check("the big picture alone leaves it alone",
      [r["rel"] for r in p["rows"]] == ["ui/nordic/buildings/#nordic_town_watch_constructed.tga"])
paint(van / "northern_european" / "buildings" / "construction" / "#northern_european_town_hall.tga",
      64, 51, (3, 3, 3, 255))
p = buildings.plan_art_copy(mod, {"level": "town_watch", "to": ["nordic"], "kinds": ["small"],
                                  "from": {"where": "mod", "culture": "northern_european", "level": "town_hall"}}, reg, van)
check("a mod's own small picture is not paired with the game's old one",
      [Path(r["src"]) for r in p["rows"]] == [small, small])
paint(van / "greek" / "buildings" / "#greek_inn.tga", 78, 62, (5, 5, 5, 255))
paint(van / "greek" / "buildings" / "construction" / "#greek_inn.tga", 64, 51, (6, 6, 6, 255))
p = buildings.plan_art_copy(mod, {"level": "town_watch", "to": ["nordic"], "kinds": ["small"],
                                  "from": {"where": "game", "culture": "greek", "level": "inn"}}, reg, van)
check("from the game, both of the game's",
      [Path(r["src"]).parent.name for r in p["rows"]] == ["buildings", "construction"])
own.unlink(); old.unlink()

print("\n2) another level's picture, another mod, the game, fit and frame")
body = {"level": "militia_barracks", "to": ["nordic"], "kinds": ["small"],
        "from": {"where": "mod", "culture": "northern_european", "level": "town_hall"}}
r = buildings.apply_art_copy(mod, body, reg, van)
check("a level borrows another level's picture",
      (ui / "nordic" / "buildings" / "#nordic_militia_barracks.tga").read_bytes()
      == small.read_bytes())

body = {"level": "militia_barracks", "to": ["nordic"], "kinds": ["large"], "fit": True,
        "from": {"where": "other", "mod": "There", "culture": "gondor", "level": "stables"}}
r = buildings.apply_art_copy(mod, body, reg, van)
got = ui / "nordic" / "buildings" / "#nordic_militia_barracks_constructed.tga"
with Image.open(got) as im:
    check("another mod's 512x400 picture is cut to this mod's 300x245", im.size == (300, 245))

frame = buildings.constructed_frame(mod, van)
check("the frame is found in the game's constructed pictures", frame is not None)
pic, mask = frame
check("…and is the shared 19 px border, not the art inside it",
      mask.getpixel((5, 120)) == 255 and mask.getpixel((18, 120)) == 255
      and mask.getpixel((19, 120)) == 0 and mask.getpixel((150, 120)) == 0)

body = {"level": "militia_barracks", "to": ["nordic"], "kinds": ["large"], "frame": True,
        "from": {"where": "game", "culture": "greek", "level": "inn"}}
p = buildings.plan_art_copy(mod, body, reg, van)
check("the game's own picture is a source", p["ok"] and "the game's" in p["rows"][0]["says"])
body["from"] = {"where": "other", "mod": "There", "culture": "gondor", "level": "stables"}
r = buildings.apply_art_copy(mod, body, reg, van)
with Image.open(got) as im:
    im = im.convert("RGBA")
    check("a framed copy keeps the game's border and shadow",
          im.getpixel((5, 120)) == pic.getpixel((5, 120))
          and im.getpixel((10, 0)) == pic.getpixel((10, 0)))
    check("…and the copied art inside it", im.getpixel((150, 120))[:3] == (10, 10, 200))

check("a level this mod does not have is refused",
      not buildings.plan_art_copy(mod, dict(body, level="nope"), reg, van)["ok"])
check("a culture that is not a name is refused",
      not buildings.plan_art_copy(mod, dict(body, to=["../x"]), reg, van)["ok"])

print("\n3) the picture dialog fits too")
src = paint(Path(_tmp.mkdtemp(prefix="ut_bart_src_")) / "photo.png", 640, 480,
            (1, 2, 3, 255), "PNG")
url = "/building_icon?mod=Here&culture=northern_european&level=town_hall&kind=small"
p = images.plan(mod, url, str(src), van, fit=True)
check("plan offers the size of the picture it replaces", p["fit_to"] == [78, 62])
check("…and says the picture is cut to it", any("78x62" in w for w in p["warnings"]))
r = images.apply(mod, url, str(src), van, fit=True)
with Image.open(small) as im:
    check("apply writes the fitted 78x62", im.size == (78, 62))
queue = NE / "construction" / "#northern_european_town_hall.tga"
check("the construction folder gets the new small picture too",
      queue.is_file() and queue.read_bytes() == small.read_bytes())
url = "/building_icon?mod=Here&culture=northern_european&level=town_watch&kind=large"
check("a big building picture can take the frame",
      images.plan(mod, url, str(src), van)["can_frame"])
check("a small one cannot",
      not images.plan(mod, url.replace("large", "small"), str(src), van)["can_frame"])

print("\n4) the plain cards drawn for a new building")
plan = buildings.BuildingPlan(mod=mod, line="x", created=True)
buildings._plan_cards(mod, {"levels": [{"name": "keep"}]}, plan,
                      [{"level": "keep", "culture": "nordic", "small": "data/ui/nordic/buildings/#nordic_keep.tga",
                        "large": "data/ui/nordic/buildings/#nordic_keep_constructed.tga"}])
drawn = dict(plan.drawn)
with Image.open(io.BytesIO(drawn["ui/nordic/buildings/construction/#nordic_keep.tga"])) as im:
    check("one goes into the construction folder, the size of those there",
          len(drawn) == 3 and im.size == buildings.card_sizes(mod)["construction"])

print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
