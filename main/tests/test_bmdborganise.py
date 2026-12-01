"""Phase 130h part two: battle model files put into folders (bmdborganise.py).

    python -m tests.test_bmdborganise

The faction suggestion is read off an installed mod; the moves are made on a
temp mod holding that mod's modeldb, its units and the files of a few
entries: a custom subfolder by entry, one by unit, a file another entry still
uses left where it is, and Undo putting every file back.
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import bmdborganise as bo, config, edit, modeldb, transfer  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

cfg = Path(_tmp.mkdtemp(prefix="ut_organise_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def tree(data: Path) -> dict:
    return {p.relative_to(data).as_posix(): hashlib.sha1(p.read_bytes()).hexdigest()
            for p in data.rglob("*") if p.is_file()}


src = _realmod.pick("Divide_and_Conquer_EUR", need="unit_models/battle_models.modeldb")
real = Mod(src)
print(f"== the faction suggestion, on {real.name} ==")
s = bo.suggest(real)
check(f"a folder per faction whose units alone wear an entry ({len(s['groups'])} folders, "
      f"{sum(len(g['entries']) for g in s['groups'])} entries, {s['shared']} shared left out)",
      s["groups"] and all(g["folder"].startswith(bo.ROOT + "/") for g in s["groups"]))
check("a folder is named for the faction, not its slot (Ñoldor of Eregion -> noldor_of_eregion)",
      bo._slug("Ñoldor of Eregion") == "noldor_of_eregion"
      and all(g["folder"].rsplit("/", 1)[1] == (bo._slug(g["name"]) or g["faction"]) for g in s["groups"]))
owners = {}
for u in real.edu.units:
    for n in u.model_names():
        owners.setdefault(n.lower(), set()).update(f.lower() for f in u.ownership)
check("every suggested entry is worn by that faction's units only (rebels aside)",
      all(owners[e.lower()] - bo.NOT_OWNERS == {g["faction"]} for g in s["groups"] for e in g["entries"]))

# two units, each with an entry of its own files in the mod, and a third entry
# sharing a texture with the first: that texture has to stay
by = real.modeldb.by_name()
users = {}
for e in real.modeldb.entries:
    for p in e.mesh_files() + e.texture_files():
        users.setdefault(modeldb.path_key(p), set()).add(e.name.lower())


def own(e):
    files = [modeldb.path_key(p) for p in e.mesh_files() + e.texture_files()]
    return files and all((Path(real.data) / f).is_file() for f in files)


units = [u for u in real.edu.units if len(u.model_names()) == 1 and u.model_names()[0].lower() in by
         and own(by[u.model_names()[0].lower()])]
pick_entry = next(by[u.model_names()[0].lower()] for u in units
                  if any(len(users[modeldb.path_key(p)]) == 2 for p in by[u.model_names()[0].lower()].texture_files()))
partner = next(n for p in pick_entry.texture_files() for n in users[modeldb.path_key(p)]
               if len(users[modeldb.path_key(p)]) == 2 and n != pick_entry.name.lower())
pick_unit = next(u for u in units if u.model_names()[0].lower() not in (pick_entry.name.lower(), partner))
check(f"a test set: entry {pick_entry.name} (sharing with {partner}), unit {pick_unit.type}", True)

root = Path(_tmp.mkdtemp(prefix="ut_organise_")) / "mods" / "OrganiseTest"
data = root / "data"
for rel in ("unit_models/battle_models.modeldb", "export_descr_unit.txt", "descr_sm_factions.txt"):
    (data / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path(real.data) / rel, data / rel)
for e in (pick_entry, by[partner], by[pick_unit.model_names()[0].lower()]):
    for p in e.mesh_files() + e.texture_files():
        rel = modeldb.path_key(p)
        f = Path(real.data) / rel
        if f.is_file():
            out = data / Path(p.replace("\\", "/")).as_posix().split("data/", 1)[-1]
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, out)
mod = Mod(root)
before = tree(data)

groups = [{"folder": "unit_models/_Units/my_picks/elite", "entries": [pick_entry.name]},
          {"folder": "data/unit_models/_Units/my_picks/by_unit", "units": [pick_unit.type]}]
print("\n== the plan ==")
p = bo.plan(mod, groups)
for bad in ("C:/elsewhere", "../../elsewhere", "unit_models/../../../elsewhere", "data/../.."):
    try:
        bo.plan(mod, [{"folder": bad, "entries": [pick_entry.name]}])
        check(f"a folder outside data/ is refused ({bad})", False)
    except bo.OrganiseError:
        check(f"a folder outside data/ is refused ({bad})", True)
check("a unit brings its own entry", p["groups"][1]["entries"] == pick_unit.model_names()[:1] or
      [x.lower() for x in p["groups"][1]["entries"]] == [n.lower() for n in pick_unit.model_names()])
shared = [k for k in p["kept"] if k["why"] == "shared"]
check(f"the texture {partner} also wears stays where it is ({len(shared)})",
      shared and all(partner in k["entries"] for k in shared))
check("meshes go in the folder, textures in its textures/, a subfolder as asked",
      p["moves"] and all(m["new"].startswith("unit_models/_Units/my_picks/") for m in p["moves"])
      and all(("/textures/" in m["new"]) != m["new"].lower().endswith(".mesh") for m in p["moves"]))

print("\n== applied ==")
r = bo.apply(mod, groups)
mod2 = Mod(root)
moved_ok = all((data / m["new"]).is_file() and not (data / m["old"]).exists() for m in r["moves"])
check(f"{len(r['moves'])} files renamed into their folders", moved_ok)
e2 = mod2.modeldb.by_name()[pick_entry.name.lower()]
news = {modeldb.path_key(m["new"]) for m in r["moves"]}
check("the entry names its files where they are now, and the shared texture where it was "
      "(its sprite stays in unit_sprites/)",
      all(modeldb.path_key(x) in news or modeldb.path_key(x) in {modeldb.path_key(k["rel"]) for k in r["kept"]}
          for x in e2.mesh_files() + e2.texture_files() if not x.lower().endswith(".spr")))
check("the partner entry is untouched", mod2.modeldb.by_name()[partner].raw == by[partner].raw)
check("the modeldb still reads, every entry there", len(mod2.modeldb.entries) == len(real.modeldb.entries))
check("one Log record listing every rename", len(r["manifest"]["moved"]) == len(r["moves"])
      and [x["action"] for x in config.load_log()] == ["organise"])
# the Log's own Undo, as the page's button calls it, not only its inner step
u = transfer.undo(r["id"])
after = tree(data)
check("the Log's Undo takes it back and marks it undone",
      u.get("undone") is True and [x.get("undone") for x in config.load_log()] == [True])
check("Undo puts every file back where it was, byte for byte, and the new folders are gone",
      after == before and not (data / "unit_models/_Units/my_picks").exists())

print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
