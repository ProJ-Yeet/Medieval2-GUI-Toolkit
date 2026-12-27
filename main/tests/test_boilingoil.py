"""Boiling oil over the gates, for a mod that has none (Discord, 2026-12-27).

    python -m tests.test_boilingoil

1. a mod made from the base game, which has nothing of it: every part is added,
   the game's readers take what was written, and only lines were added
2. a mod that has all but the oil itself (Divide and Conquer): one block a wall
3. the buildings: which are given Boiling Oil, and which are not
4. what is refused, asking twice, and Undo
5. the drops: a picture the game reads, the same every time, nothing at its rim
6. the installed game's and mods' own files, when they are here (read only)
"""
import io
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import _tmp  # noqa: E402
from unittransfer import (areaeffects, boilingoil as bo, config, effects, gamepack, projectiles, transfer,  # noqa: E402
                          walls)
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond, note=""):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}" + (f": {note}" if note and not cond else ""))


def refused(fn):
    try:
        fn()
    except bo.OilError as e:
        return str(e)
    return ""


tmp = Path(_tmp.mkdtemp(prefix="ut_oil_"))
config.CONFIG_DIR = tmp / "cfg"; config.BACKUP_DIR = tmp / "cfg" / "backups"
config.SETTINGS_PATH = tmp / "cfg" / "settings.json"; config.LOG_PATH = tmp / "cfg" / "transfers.json"
config.CONFIG_DIR.mkdir(parents=True)
real_game, real_root_of = gamepack.game_root_of(), gamepack.game_root_of
game = tmp / "game"
gamepack.game_root_of = lambda _mod=None: game

RATES = "".join(f"\t\t\tfire_rate {s}  2000\t1250\n" for s in walls.SIZES)
LEVEL = "\t\t%s\n\t\t{\n\t\t\tstat\t\t12, 0, arrow, 120, 10, missile, missile_mechanical, piercing, arrow_tower, 10, 1\n" \
        "\t\t\tstat_attr\tno\n\t\t\tshot_sfx\tTOWER_ARROW_FIRING\n\t\t\tfire_angle\t90\n" + RATES + "\t\t}\n"
HOUSE = "\tgatehouse\n\t{\n\t\tfull_health 800\n\t\tcontrol_area_radius 10\n\t\tmanned 1\n\t\tlocalised_name gatehouse\n" + LEVEL % "missile_level" + "\t}\n"


def wall(n, house="", tower=True):
    return (f"; WALLS {n}\nwall\n{{\n\tlevel {n}\n\twall\n\t{{\n\t\tfull_health 500\n\t\tlocalised_name wall\n\t}}\n"
            "\tgateway\n\t{\n\t\tfull_health 500\n\t\tlocalised_name gateway\n\t\tmedium_wooden\n\t}\n"
            f"\ttower\n\t{{\n\t\tfull_health {250 * n}\n\t\tcontrol_area_radius 30\n\t\tlocalised_name tower\n"
            + (LEVEL % "level" if tower else "") + "\t}\n" + house + "}\n\n")


GATES = "gates\n{\n\tgate medium_wooden\n\t{\n\t\tfull_health 100\n\t}\n}\n\n"
EDB = """building core_building
{
    levels wooden_wall stone_wall
    {
        wooden_wall requires factions { england, }
        {
            capability
            {
                wall_level 1
                tower_level 1
            }
        }
        stone_wall requires factions { england, }
        {
            capability
            {
                recruit_pool "Town Militia"  1   0.5   3  0  requires factions { england, }
                wall_level 2
                tower_level 1
            }
        }
        large_stone_wall requires factions { england, }
        {
            capability
            {
                gate_defences 2
                recruit_pool "Town Militia"  1   0.5   3  0  requires factions { england, }
                wall_level 3   requires event_counter walls 1 ; a note
            }
        }
        huge_stone_wall requires factions { england, }
        {
            capability
            {
                wall_level 4   requires event_counter walls 1 ; a note
            }
        }
    }
}
"""
AREAS = ('<?xml version="1.0"?>\n<root>\n   <area_effects>\n      <area_effect>\n         <name>ae_cow</name>\n'
         '         <type>nausea</type>\n      </area_effect>\n%s   </area_effects>\n</root>\n')
ARROW = "projectile arrow\n\neffect\t\tdefault_arrow_trail_set\nradius\t\t0.1\nmass\t\t0.05\n"
CAMPAIGN = '<root>\n   <autoresolve>\n     <gate_defence_num_oil_attacks int = "%s"/><!--note -->\n' \
           '     <gate_defence_strength_oil_base float = "%s"/>\n   </autoresolve>\n</root>\n'


def write(base, **files):
    for name, text in files.items():
        name = name.replace("__", ".")
        (base / name).parent.mkdir(parents=True, exist_ok=True)
        (base / name).write_bytes(text.replace("\n", "\r\n").encode("latin-1"))


write(game / "data", descr_walls__txt=GATES + "".join(wall(n) for n in range(5)), descr_projectile__txt=ARROW,
      descr_area_effects__xml=AREAS % "", descr_effects__txt="descr_event_effects.txt\ndescr_effect_impacts.txt",
      descr_event_effects__txt="effect_set default_arrow_trail_set\n{\n\tlod 40\n\t{\n\t\tx\n\t}\n}\n",
      descr_effect_impacts__txt="", export_descr_buildings__txt=EDB, descr_campaign_db__xml=CAMPAIGN % ("3", "8.0"))


def mod(name, **files):
    root = game / "mods" / name
    (root / "data").mkdir(parents=True)
    write(root / "data", **files)
    return Mod(root)


def text(m, rel):
    return (Path(m.data) / rel).read_bytes().decode("latin-1")


def only_added(was, now):
    """Every line of ``was`` is in ``now``, in its order."""
    rest = iter(now.splitlines())
    return all(any(ln == x for x in rest) for ln in was.rstrip().splitlines())


print("a mod made from the base game")
plain = mod("Plain")
p = bo.plan(plain)
check("the stone walls get it, the wooden ones do not", p.levels == [2, 3, 4] and not p.had, p.levels)
check("nothing is written by looking", not any(Path(plain.data).iterdir()))
done = bo.apply(p)
files = {"descr_walls.txt", "descr_projectile.txt", "descr_area_effects.xml", "descr_effects.txt", bo.EFFECTS, bo.EDB,
         "battlefield/fire/gate_oil_pour.texture", "battlefield/fire/gate_oil_splash.texture"}
check("all its files are written, and the campaign's numbers are left alone", set(done["files"]) == files, done["files"])
doc = walls.parse(text(plain, "descr_walls.txt"))
houses = {doc.nodes[n.parent].value("level"): (i, n) for i, n in enumerate(doc.nodes) if n.kind == "gatehouse"}
check("each stone wall has a gatehouse, after its tower", sorted(houses) == ["2", "3", "4"] and all(
    [k.kind for _j, k in doc.kids(n.parent)] == ["wall", "gateway", "tower", "gatehouse"] for _i, n in houses.values()))
check("which shoots first and pours second, as the game reads it",
      all([k.kind for _j, k in doc.kids(i)] == ["level", "oil_level"] for i, _n in houses.values()))
check("under the name of its gate, since the base game's text has no gatehouse",
      all(n.value("localised_name") == "gateway" for _i, n in houses.values()))
check("as strong as its tower", [houses[k][1].value("full_health") for k in "234"] == ["500", "750", "1000"])
oil = next(n for n in doc.nodes if n.kind == "oil_level")
check("the oil falls: straight down, all four unit sizes", oil.value("slot_pitch") == "-95 -70"
      and sum(t[0] == "fire_rate" for _i, t in oil.rows) == 4 and oil.value("shot_gfx") == bo.POUR)
for rel in ("descr_walls.txt", "descr_projectile.txt", "descr_area_effects.xml", "descr_effects.txt", bo.EDB):
    was, now = (game / "data" / rel).read_bytes().decode("latin-1"), text(plain, rel)
    check(f"{rel}: only lines added, all of them ending as the file's do", only_added(was, now) and now.count("\n") == now.count("\r\n"))
shots = {x.name: x for x in projectiles.parse_file(Path(plain.data) / "descr_projectile.txt").projectiles}
check("the projectile is there", set(shots) == {"arrow", "oil"})
areas = {e["name"]: e for e in areaeffects.area_effects(areaeffects.parse(text(plain, "descr_area_effects.xml")))}
check("and its damage, two seconds of it", len(areas[bo.HITS]["members"]) == 10
      and {x["name"] for x in areas[bo.HITS]["members"]} == {bo.HIT} and bo.HIT in areas)
idx = effects.index(plain.data)
check("both effect sets are ones the game loads now", idx.files.loads(bo.EFFECTS) and idx.set_of(bo.POUR) and idx.set_of(bo.SPLASH))
check("every effect a set names is there", all(idx.effect_of(n) for n in (
    "gate_oil_steam", "gate_oil_stream", "gate_oil_splash", "gate_oil_ground_steam")))
new = {f["code"] for f in walls.overview(plain)["findings"]} - {f["code"] for f in walls.check(
    walls.parse((game / "data/descr_walls.txt").read_bytes().decode("latin-1")))}
check("the walls checks find nothing new", not new - {"sfx", "edb_wall"}, new)
check("asking again finds nothing to do", not bo.plan(plain).writes and bo.plan(plain).had == [2, 3, 4])
check("and writing nothing is refused", "already" in refused(lambda: bo.apply(bo.plan(plain))))

print("a mod that has all but the oil itself")
SETS = "".join(f"effect_set {n}\n{{\n\tlod 40\n\t{{\n\t\tx\n\t}}\n}}\n" for n in (bo.POUR, bo.SPLASH))
near = mod("Near", descr_walls__txt=GATES + "".join(wall(n, HOUSE if n > 1 else "") for n in range(5)),
           descr_projectile__txt=ARROW + "\nprojectile oil\n\neffect\nradius\t1.0\nmass\t3.8\n",
           descr_area_effects__xml=AREAS % (bo.AREA_HIT + bo.AREA_HITS), descr_effects__txt="descr_oil.txt\n", descr_oil__txt=SETS,
           descr_campaign_db__xml=CAMPAIGN % ("0", "0.0"))
p = bo.plan(near, auto=False)
check("one file changes: the oil, and how near its defenders must be", [r for r, _b in p.writes] == ["descr_walls.txt"] and len(p.changes) == 2, p.changes)
now = p.writes[0][1].decode("latin-1")
check("each gatehouse is held from further away than Kingdoms has it", now.count(f"control_area_radius {bo.REACH}") == 3
      and "control_area_radius 10" not in now)
check("an oil_level in each gatehouse, its arrows kept", now.count("\toil_level") == 3 and now.count("missile_level") == 3
      and only_added(text(near, "descr_walls.txt").replace("control_area_radius 10", f"control_area_radius {bo.REACH}"), now)
      and not walls.parse(now).errors)
p = bo.plan(near)
camp = dict(p.writes)["descr_campaign_db.xml"].decode("latin-1")
check("a mod that had set it to nothing gets the game's numbers for automatic battles",
      camp == (CAMPAIGN % ("3", "8.0")).replace("\n", "\r\n"))

print("the buildings")
now, n = bo._buildings(EDB)
check("wooden walls, and a building that has it, are left alone", n == 2 and now.count("gate_defences") == 3)
check("a recruit line between does not hide it", now.count("gate_defences 2") == 1)
check("it asks for what its wall asks for", "gate_defences 1 requires event_counter walls 1\n" in now)

print("refused, and Undo")
bad = mod("Bad", descr_walls__txt=GATES + wall(2) + "}\n")
check("a brace out of place", "brace" in refused(lambda: bo.plan(bad)))
wood = mod("Wood", descr_walls__txt=GATES + wall(0) + wall(1))
check("a mod with no stone wall", "no stone wall" in refused(lambda: bo.plan(wood)))
blunt = mod("Blunt", descr_walls__txt=GATES + wall(2, tower=False) + wall(3))
p = bo.plan(blunt)
check("a wall whose tower does not shoot is left alone, and said", p.levels == [3] and len(p.warnings) == 1)
check("Rome has its own", "Rome" in refused(lambda: bo.plan(SimpleNamespace(rome_root=tmp, data=tmp, name="R"))))
transfer.undo(done["id"])
check("Undo takes every file out again", not [f for f in Path(plain.data).rglob("*") if f.is_file()],
      [str(f) for f in Path(plain.data).rglob("*")])

print("the drops")
from PIL import Image  # noqa: E402
for splash in (False, True):
    raw = bo.drops(splash)
    im = Image.open(io.BytesIO(raw[raw.find(b"DDS "):])).convert("RGBA")
    a = im.getchannel("A")
    rim = [a.getpixel(at) for i in range(128) for at in ((i, 0), (i, 127), (0, i), (127, i))]
    check(("the splash" if splash else "the stream") + ": a picture, the same each time, clear at its rim",
          im.size == (128, 128) and raw == bo.drops(splash) and max(rim) < 12 and a.getextrema()[1] > 200)

print("the installed game and mods")
gamepack.game_root_of = real_root_of
seen = 0
for root in sorted((real_game / "mods").iterdir()) if real_game and (real_game / "mods").is_dir() else ():
    if not (root / "data" / "descr_walls.txt").is_file() or "test" in root.name.lower():
        continue
    seen += 1
    p = bo.plan(Mod(root))
    doc = walls.parse(dict(p.writes).get("descr_walls.txt", (root / "data/descr_walls.txt").read_bytes()).decode("latin-1"))
    pour = [n for n in doc.nodes if n.kind == "oil_level"]
    check(f"{root.name}: {len(p.levels)} wall level(s) to add, {len(p.had)} there", not doc.errors and len(pour) >= len(p.levels) + len(p.had) > 0)
if not seen:
    print("  SKIPPED: no installed mod with walls of its own")

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
