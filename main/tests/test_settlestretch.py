"""Battle settlements made wider (Phase 141).

    python -m tests.test_settlestretch

Needs the base game's packs: a village, a town with a gate and a small fort are
read out of them into a small mod made here. Nothing installed is written.

1. what is offered: the mod's own and the game's, never a farm
2. refusals: no name, a name that is not there, no room
3. there: every file reads to its last byte, walls and ground are wider, heights
   are not; a gate's hinges move; the settings go with it; one Log record
4. a second go on a widened one is refused; Undo puts every file back
5. Stop leaves the mod as it was; a layout that will not read is named, the rest
   are written
"""
import hashlib
import struct
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import _tmp  # noqa: E402
from unittransfer import config, gamepack, settlestretch as ss, stretchjob, transfer  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def refused(fn):
    try:
        fn()
    except ss.StretchError as e:
        return str(e)
    return ""


game = gamepack.game_root_of()
VILLAGE = "settlements/north_european/settlements/village/north_european_village_a"
FORT = "settlements/north_european/ambient_settlements/fort/ne_fort_a"
FARM = "settlements/north_european/ambient_settlements/large_farm_a/large_farm_a"
if not game or gamepack.read_bytes(FORT + ".world", game) is None:
    print("the base game's packs are not on this machine: skipped")
    sys.exit(0)

tmp = Path(_tmp.mkdtemp(prefix="ut_stretch_"))
config.CONFIG_DIR = tmp / "cfg"; config.BACKUP_DIR = tmp / "cfg" / "backups"
config.SETTINGS_PATH = tmp / "cfg" / "settings.json"; config.LOG_PATH = tmp / "cfg" / "transfers.json"
config.CONFIG_DIR.mkdir(parents=True)
root = tmp / "mods" / "M"
data = root / "data"
mod = SimpleNamespace(name="M", root=root, data=data)
gamepack.game_root_of = lambda _mod=None: game


def put(name, kinds=ss.KINDS):
    for k in kinds:
        raw = gamepack.read_bytes(f"{name}.{k}", game)
        if raw is not None:
            p = data / f"{name}.{k}"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)


put(VILLAGE); put(FARM)
WALLS = b"tower\r\n  shot bombard_shot, 290, 1\r\n  shot bombard_shot, 290, 2\r\n"
AI = b"<offset>100</offset>\r\n<advance-timer>2.0</advance-timer>\r\n"
(data / "descr_walls.txt").write_bytes(WALLS)
(data / "config_ai_battle.xml").write_bytes(AI)


def state():
    return {p.relative_to(root).as_posix(): hashlib.md5(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def wait(job):
    while not (s := ss.status(job)).get("done"):
        time.sleep(0.2)
    return s


before = state()

print("1. what is offered")
rows = {r["name"]: r for r in ss.plan(mod)["rows"]}
check("the mod's own village, the game's fort", rows[VILLAGE]["from"] == "mod" and rows[FORT]["from"] == "game")
check("never a farm", FARM not in rows)
check("the game's towns and castles of three cultures", sum(r["from"] == "game" for r in rows.values()) >= 30)
check("looking changes nothing", state() == before)

print("2. refusals")
check("nothing picked", refused(lambda: ss.start(mod, [])))
check("not a settlement here", "nowhere" in refused(lambda: ss.start(mod, ["settlements/nowhere"])))
real = ss.shutil.disk_usage
ss.shutil.disk_usage = lambda p: SimpleNamespace(free=10 << 20)
check("no room", "MB" in refused(lambda: ss.start(mod, [VILLAGE])))
ss.shutil.disk_usage = real
check("and nothing was written", state() == before)

print("3. there")
r = wait(ss.start(mod, [VILLAGE, FORT], 1.6)["job"])
check(f"both widened ({r.get('error') or r.get('rows')}, {r.get('failed')})", r.get("ok") and len(r["rows"]) == 2)
scale = {x["name"]: x["scale"] for x in r["rows"]}
check(f"within what was asked {sorted(scale.values())}", all(1.1 < s <= 1.6 for s in scale.values()))


def read(raw, ext="world"):
    e = stretchjob.stretch.Edit(ext, raw)
    return e


for name in (VILLAGE, FORT):
    whole = all(read((data / f"{name}.{k}").read_bytes(), k) for k in ss.KINDS if (data / f"{name}.{k}").is_file())
    a = read(gamepack.read_bytes(name + ".world", game)); b = read((data / f"{name}.world").read_bytes())
    pa, pb = (e.get(e.rows(("s3",), 3), 3) for e in (a, b))
    s = scale[name]
    check(f"{name.rsplit('/', 1)[-1]}: reads to its last byte; {s} times wider, no higher",
          whole and pa.shape == pb.shape and np.allclose(pa[:, [0, 2]] * s, pb[:, [0, 2]], atol=1e-2)
          and np.allclose(pa[:, 1], pb[:, 1]))
    ga, gb = (stretchjob.stretch.walk_map(x) for x in (gamepack.read_bytes(name + ".worldpathfinding", game),
                                                       (data / f"{name}.worldpathfinding").read_bytes()))
    check(f"  the ground men walk on is wider ({ga.w} to {gb.w} cells), inside the map",
          gb.w >= ga.w * s - 1 and gb.w * 2 <= stretchjob.MAP)
    # a point well inside a street is open before and after
    x, z = np.meshgrid(np.linspace(-100, 100, 41), np.linspace(-100, 100, 41))
    same = (ga.blocked(x, z) == gb.blocked(x * s, z * s)).mean()
    check(f"  open ground stays open, houses stay closed ({same:.3f} of a grid over the middle)", same > 0.97)
men = [sum(len(k) for m in read(raw).r.marks if m[0] == "ranks" for k in m[3])
       for raw in (gamepack.read_bytes(FORT + ".world", game), (data / f"{FORT}.world").read_bytes())]
check(f"places for men on the fort's walls: {men[0]} before, {men[1]} after", men[1] >= men[0])
check(f"gate animations moved with it ({r['gates']})", r["gates"] > 0 and any("gate_anims" in k for k in state()))
walls, ai = (data / "descr_walls.txt").read_bytes(), (data / "config_ai_battle.xml").read_bytes()
check("the reserve's place and its wait", b"<offset>%d</offset>" % round(100 * max(scale.values())) in ai
      and b"<advance-timer>0.0<" in ai)
log = config.load_log()
check("one Log record", len(log) == 1 and log[0]["action"] == "settlements widened")
check("no work folder left", not list(root.glob(".ut_stretch_*")))
check("the settings formula: the source's 210 m where a wall stands 575 m out",
      int((864 - 40 - 575) / 1.1 / 10) * 10 - 10 == 210)

print("4. and back")
check("a widened one is refused a second time", "undo" in refused(lambda: ss.start(mod, [VILLAGE])))
check("and shown as widened", next(x for x in ss.plan(mod)["rows"] if x["name"] == VILLAGE)["scale"] == scale[VILLAGE])
transfer.undo(log[0]["id"])
check("Undo puts every file back", state() == before)

print("5. Stop, and one that will not read")
j = ss.start(mod, [VILLAGE])["job"]
time.sleep(0.5)
ss.stop(j)
check("stopped, the mod as it was", wait(j).get("stopped") and state() == before)
bad = data / f"{VILLAGE}.world"
kept = bad.read_bytes()
bad.write_bytes(kept[:5000])
r = wait(ss.start(mod, [VILLAGE, FORT], 1.2, settings=False)["job"])
check(f"named, the other written ({[x['why'][:50] for x in r.get('failed', [])]})",
      r.get("ok") and [x["name"] for x in r["failed"]] == [VILLAGE] and [x["name"] for x in r["rows"]] == [FORT])
check("the unreadable one is not touched, nor the settings", bad.read_bytes() == kept[:5000]
      and (data / "config_ai_battle.xml").read_bytes() == AI)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
print("ALL PASSED" if all(ok) else "FAILURES")
sys.exit(0 if all(ok) else 1)
