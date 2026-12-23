"""The unit library: a mod's units kept without the mod (136).

    kept      what units need, linked where the disk allows, text always copied
    checked   a copy with a file missing never takes the old one's place
    a source  the toolkit opens it as a mod, a transfer out of it is the one out
              of the mod itself, and nothing can write into it
    the mod   is never touched, and can go

    python -m tests.test_unitlib
"""
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _minimod as mm, _tmp  # noqa: E402
from tests._pack import write_pack  # noqa: E402
from unittransfer import config, gamepack, modflags, modfork, server, transfer, unitlib as ul  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return cond


def refused(what):
    try:
        what()
    except ul.LibraryError as e:
        return str(e)
    return ""


tmp = Path(_tmp.mkdtemp(prefix="ut_lib_"))
config.CONFIG_DIR = tmp / "cfg"
config.BACKUP_DIR = tmp / "cfg" / "backups"
config.SETTINGS_PATH = tmp / "cfg" / "settings.json"
config.LOG_PATH = tmp / "cfg" / "transfers.json"
config.CONFIG_DIR.mkdir()
config._cache_dir = tmp / "cache"
config._cache_dir.mkdir()
game = tmp / "Game"
(game / "packs").mkdir(parents=True)
write_pack(game / "packs" / "data_0.pack", {"data/unit_models/vanilla.texture": b"VANILLA"})
config.save_settings(med2_root=str(game))

MOUNTS = "type             pony\nclass            horse\nmodel            pony\n\n"
ENG = "type             ballista\nmodel_group normal\n  0 data/siege_engines/ballista.mesh 100\n"
FILES = {
    "descr_mount.txt": MOUNTS, "descr_engines.txt": ENG, "descr_sm_factions.txt": "faction england\n",
    "text/export_units.txt": b"\xff\xfe" + "{Swords}Swords\r\n".encode("utf-16-le"),
    "unit_models/swords.mesh": b"MESH" * 50, "unit_models/swords_england.dds": b"SHEET" * 50,
    "unit_models/swords_n.texture": b"n", "unit_sprites/swords.spr": b"s", "unit_sprites/swords_000.dds": b"p",
    "unit_models/pony.mesh": b"PONY", "unit_models/pony_england.texture": b"t", "unit_models/pony_n.texture": b"n",
    "unit_sprites/pony.spr": b"s", "ui/units/england/#Swords.tga": b"CARD", "siege_engines/ballista.mesh": b"ENGINE",
    "siege_engines/textures/inside_the_mesh.texture": b"BAKED", "sounds/Voice.dat": b"V", "sounds/Music.dat": b"M",
    "world/maps/base/map_regions.tga": b"MAP", "unit_models/nobodys.mesh": b"STRAY", "models_strat/castle.cas": b"C"}
ENTRIES = [mm.entry("swords"), mm.entry("pony", skeleton="fs_horse"),
           mm.entry("borrowed", mesh="unit_models/swords.mesh", texture="unit_models/vanilla.texture")]
UNITS = [mm.unit("Swords"), mm.unit("Riders", "swords", category="cavalry", lines="mount            pony\n"),
         mm.unit("Borrowers", "borrowed")]
src = mm.write(game / "mods" / "Old", UNITS, ENTRIES, FILES).parent
snap = lambda root: {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)             # noqa: E731
                     for p in root.rglob("*") if p.is_file()}
before = snap(src)
mod = Mod(src)

print("what is kept")
p = ul.plan(mod)
rels = {i.rel for i in p.items.values()}
check("models, their .dds when a .texture is named, sprites and their pages, cards, engine art, voices, text",
      {"data/unit_models/swords.mesh", "data/unit_models/swords_england.dds", "data/unit_sprites/swords_000.dds",
       "data/ui/units/england/#Swords.tga", "data/siege_engines/textures/inside_the_mesh.texture",
       "data/sounds/Voice.dat", "data/export_descr_unit.txt", "data/text/export_units.txt"} <= rels)
check("not the map, the music, the strat models or a mesh nothing names",
      not {"data/world/maps/base/map_regions.tga", "data/sounds/Music.dat", "data/models_strat/castle.cas",
           "data/unit_models/nobodys.mesh"} & rels)
check("a file the base game has is left to it, and one nobody has is counted",
      not any("vanilla" in r for r in rels) and p.lost == ["unit_models/borrowed_n.texture", "unit_sprites/borrowed.spr"])
shape = ul.payload(mod, p)
check("the dialog knows what a link saves", shape["links"] and shape["bytes_copied"] < shape["bytes"] and shape["already"] is None)

print("gathered")
modflags.set_m2ex(mod, True)
out = ul.gather(mod)
lib = game / "UnitLibrary" / "Old_library"
check("beside mods/, under the mod's own name", Path(out["root"]) == lib and list(ul.copies()) == ["Old_library"])
check("art is linked, text is a copy",
      os.stat(lib / "data/unit_models/swords.mesh").st_nlink == 2 and os.stat(lib / "data/export_descr_unit.txt").st_nlink == 1)
check("the mod is as it was", snap(src) == before)
check("nothing half built is left", [x.name for x in lib.parent.iterdir()] == ["Old_library"])
check("it still runs on M2EX", modflags.is_m2ex(lib))
check("checked, it is whole", ul.check("Old_library")["changed"] == [])
check("a copy is not gathered again from itself", "already" in refused(lambda: ul.gather(Mod(lib))))

print("a copy that is not whole is not kept")
bad = ul.plan(mod)
del bad.items["data/unit_models/pony.mesh"]
marker = (lib / ul.MARKER).read_bytes()
check("a file the plan forgot is found by asking the mod", "pony.mesh" in refused(lambda: ul.gather(mod, p=bad)))
real = os.link
os.link = lambda a, b: (b.write_bytes(b"") if Path(a).name == "swords.mesh" else real(a, b))
check("so is one that came over short", "swords.mesh" in refused(lambda: ul.gather(mod)))
os.link = real
check("the old copy stays, and the half one goes",
      (lib / ul.MARKER).read_bytes() == marker and [x.name for x in lib.parent.iterdir()] == ["Old_library"])
room = ul.shutil.disk_usage
ul.shutil.disk_usage = lambda _p: type("U", (), {"free": 1000})()
check("a full disk is said before anything is written", "free" in refused(lambda: ul.gather(mod)))
ul.shutil.disk_usage = room

print("a source like any mod")
reg = server.Registry(tmp / "icons")
check("it is in the list of mods, as a source only", "Old_library" in reg.discover() and reg.is_library("Old_library"))
modfork.install_write_guard()
try:
    (lib / "data" / "export_descr_unit.txt").open("w")
    check("nothing writes into it", False)
except modfork.ReadOnlyError as e:
    check("nothing writes into it", "library" in str(e))
check("and it reads as it did", len(Mod(lib).edu.units) == 3)
dest = Mod(mm.write(game / "mods" / "New", [mm.unit("Other", "other")], [mm.entry("other")], {"descr_mount.txt": ""}).parent)
opts = transfer.TransferOptions(sound_mode="none")
a, b = (transfer.plan_transfer(m, "Riders", dest, opts) for m in (mod, Mod(lib)))
# the files go into a folder named after where they came from, and that name is all that differs
plain = lambda pl, name: (sorted(r.replace(name, "X") for _p, r in pl.asset_files), [w.replace(name, "X") for w in pl.warnings])  # noqa: E731
check("a transfer out of it brings what one out of the mod does",
      plain(a, "Old") == plain(b, "Old_library") and len(a.asset_files) >= 7)

print("the mod can go")
(src / "data/unit_models/swords.mesh").open("r+b").write(b"EDITED")
check("the toolkit writing into the mod leaves the copy as it was",
      (lib / "data/unit_models/swords.mesh").read_bytes() == b"MESH" * 50)
shutil.rmtree(src)
check("without the mod the copy is whole", ul.check("Old_library")["changed"] == [])
rec = transfer.apply_transfer(transfer.plan_transfer(Mod(lib), "Riders", dest, opts))
check("and a unit still comes out of it",
      "Riders" in Mod(dest.root).edu.by_type() and rec["id"]
      and [f.read_bytes() for f in dest.data.rglob("pony.mesh")] == [b"PONY"])
(lib / "data/unit_models/pony.mesh").unlink()
check("a file gone since is named", ul.check("Old_library")["changed"] == ["data/unit_models/pony.mesh"])
gone = ul.remove("Old_library")
check("the copy is deleted when asked, and says the mod is gone too",
      not lib.exists() and gone["source"] == "Old" and not gone["source_there"])
check("only a copy can be", "no library copy" in refused(lambda: ul.remove("New")) and dest.data.is_dir())

print("a packed campaign")
camp = game / "mods" / "camp"
(camp / "data").mkdir(parents=True)
(camp / "packs").mkdir()
write_pack(camp / "packs" / "data_0.pack", {f"mods/camp/data/{k}": (v if isinstance(v, bytes) else v.encode("latin-1"))
           for k, v in {"export_descr_unit.txt": UNITS[0], "unit_models/battle_models.modeldb": mm.modeldb(ENTRIES[0]),
                        **{k: v for k, v in FILES.items() if k.startswith(("unit_models/swords", "unit_sprites/swords", "ui/", "text/"))}}.items()})
gamepack._PACKS.clear()
ul.gather(Mod(camp))
c = Mod(game / "UnitLibrary" / "camp_library")
check("is unpacked into the copy",
      [u.type for u in c.edu.units] == ["Swords"] and (c.data / "unit_models/swords.mesh").read_bytes() == b"MESH" * 50)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
