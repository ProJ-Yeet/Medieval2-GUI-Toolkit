"""Packed files: the .pack archives listed and unpacked, into a mod or a folder.

Made-up packs first (no game needed), through the module and over HTTP; then,
when the game is installed, its real packs, read only.

    python -m tests.test_packfiles
"""
import json
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp
from tests._pack import write_pack
from unittransfer import config, factions, gamepack, packfiles, transfer
from unittransfer.mod import Mod
from unittransfer.server import Registry, Handler, _Server

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg; config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"; config.LOG_PATH = cfg / "transfers.json"
config._cache_dir = Path(_tmp.mkdtemp(prefix="ut_cache_"))
tmp = Path(_tmp.mkdtemp(prefix="ut_packfiles_"))

CAS = b"\x00\x01junk\x00#symbol_x.tga\x00more\x00..\\..\\..\\evil.tga\x00"
game = tmp / "game"
(game / "packs").mkdir(parents=True)
(game / "data").mkdir()
write_pack(game / "packs" / "data_0.pack", {
    "data/models_strat/symbol_x.cas": CAS,
    "data/models_strat/#symbol_x.tga.dds": b"SYMBOL-TEXTURE",
    "data/ui/units/a/one.tga": b"ONE",
    "data/ui/units/a/two.tga": b"TWOTWO",
    "data/loading_screen/logo.tga": b"LOGO",
    # names that must never be written anywhere
    "data/../evil_up.txt": b"EVIL",
    "data//evil_root.txt": b"EVIL",
    "data/c:/evil_drive.txt": b"EVIL",
    "data/ui/con.txt": b"EVIL",
    "c:/evil_abs.txt": b"EVIL",
    "../evil_out.txt": b"EVIL"})
(game / "mods" / "other").mkdir(parents=True)
mod_root = game / "mods" / "m"
(mod_root / "data" / "ui" / "units" / "a").mkdir(parents=True)
(mod_root / "data" / "ui" / "units" / "a" / "one.tga").write_bytes(b"MY ONE")
data = mod_root / "data"
config.save_settings(med2_root=str(game))


def everything():
    return sorted(p.relative_to(tmp).as_posix() for p in tmp.rglob("*") if p.is_file())


print("names from an archive")
for bad in ("../x", "a/../../x", "/x", "a//x", "c:/x", "a\\..\\x", "a/con", "a/x. ", "", "."):
    check(f"refused: {bad!r}", packfiles.safe_rel(bad) is None)
check("an ordinary one is kept", packfiles.safe_rel("ui\\units/a/#x (1).tga") == "ui/units/a/#x (1).tga")

mod = Mod(mod_root)
print("\nthe list")
r = packfiles.listing(mod)
rels = [x["rel"] for x in r["rows"]]
check("the five good files, none of the bad names",
      rels == ["loading_screen/logo.tga", "models_strat/#symbol_x.tga.dds",
               "models_strat/symbol_x.cas", "ui/units/a/one.tga", "ui/units/a/two.tga"])
check("the loose copy is marked", [x["have"] for x in r["rows"]] == [False, False, False, True, False])
check("folders for the filter", "ui/units" in r["folders"] and "models_strat" in r["folders"])
r = packfiles.listing(mod, q="TGA a/", folder="ui")
check("search and folder together", [x["rel"] for x in r["rows"]] == ["ui/units/a/one.tga", "ui/units/a/two.tga"]
      and r["count"] == 2 and r["bytes"] == 9 and r["total"] == 5)
keep_page, packfiles.PAGE = packfiles.PAGE, 2
r = packfiles.listing(mod, offset=2)
check("a page at a time", [x["rel"] for x in r["rows"]] == ["models_strat/symbol_x.cas", "ui/units/a/one.tga"]
      and r["count"] == 5)
packfiles.PAGE = keep_page

print("\ninto the mod")
before = everything()
p = packfiles.plan(mod, everything=True)
check("the plan counts and leaves the loose file alone",
      p.payload()["count"] == 4 and p.skipped == 1 and p.replaced == [] and not p.errors)
check("the plan writes nothing", everything() == before)
out = packfiles.apply(p)
check("four written, at their own paths",
      out["count"] == 4 and (data / "ui/units/a/two.tga").read_bytes() == b"TWOTWO"
      and (data / "models_strat/symbol_x.cas").read_bytes() == CAS)
check("the loose file kept its bytes", (data / "ui/units/a/one.tga").read_bytes() == b"MY ONE")
check("nothing outside the mod's data/",
      all(f.startswith("game/mods/m/data/") for f in set(everything()) - set(before)))
check("one Log entry", [e["mode"] for e in config.load_log()] == ["packfiles"])
transfer.undo(out["id"])
check("Undo takes them out again", everything() == before and not (data / "models_strat").exists())

p = packfiles.plan(mod, rels=["ui/units/a/one.tga", "../evil_up.txt", "nothing/here"], replace=True)
check("only names the packs hold are taken", [i[0] for i in p.items] == ["ui/units/a/one.tga"]
      and p.replaced == ["ui/units/a/one.tga"])
out = packfiles.apply(p)
check("replaced when asked", (data / "ui/units/a/one.tga").read_bytes() == b"ONE")
transfer.undo(out["id"])
check("and Undo brings the old one back", (data / "ui/units/a/one.tga").read_bytes() == b"MY ONE")

p = packfiles.plan(mod, rels=["ui/units/a/one.tga"])
check("nothing to do is said", p.errors and not p.items)

n_log = len(config.load_log())
seen = []
p = packfiles.plan(mod, everything=True)
try:
    packfiles.apply(p, cancelled=lambda: len(seen) > 1 or seen.append(1))
    stopped = False
except packfiles.PackFilesError:
    stopped = True
check("a cancel part way puts everything back and logs nothing",
      stopped and everything() == before and len(config.load_log()) == n_log)

print("\nspace")
import shutil
keep_usage = shutil.disk_usage
packfiles.shutil.disk_usage = lambda where: type("U", (), {"free": 3})()
p = packfiles.plan(mod, everything=True)
check("too little room is refused with the numbers", p.errors and "MB" in p.errors[0])
packfiles.shutil.disk_usage = keep_usage

print("\nto a folder")
exp = tmp / "export"
exp.mkdir()
p = packfiles.plan(mod, everything=True, dest=str(exp))
out = packfiles.apply(p)
check("all five, under <folder>/data/", out["count"] == 5
      and (exp / "data/ui/units/a/one.tga").read_bytes() == b"ONE" and len(list(exp.rglob("*.*"))) == 5)
check("no Log entry for an export", len(config.load_log()) == n_log)
check("nothing of the bad names anywhere", not [f for f in everything() if "evil" in f])
check("a folder inside the game is refused", packfiles.plan(mod, everything=True, dest=str(game / "mods" / "other")).errors)
check("the mod itself is refused", packfiles.plan(mod, everything=True, dest=str(mod_root)).errors)
check("a folder that is not there is refused", packfiles.plan(mod, everything=True, dest=str(tmp / "no")).errors)

print("\na faction's symbol")
check("found in the game's packs", packfiles.where_of("models_strat/symbol_x.CAS", mod) == "pack")
check("a .tga kept as .dds is found", packfiles.where_of("models_strat/#symbol_x.tga", mod) == "pack")
check("in no pack at all", packfiles.where_of("models_strat/none.cas", mod) == "")
p = packfiles.plan_file(mod, "models_strat/symbol_x.CAS")
check("the .cas and the texture it names, and nothing from a path that climbs",
      [i[0].lower() for i in p.items] == ["models_strat/symbol_x.cas", "models_strat/#symbol_x.tga.dds"])
out = packfiles.apply(p)
check("written where the game looks", (data / "models_strat/symbol_x.CAS").read_bytes() == CAS
      and (data / "models_strat/#symbol_x.tga.dds").read_bytes() == b"SYMBOL-TEXTURE")
check("the editor now calls it the mod's", packfiles.where_of("models_strat/symbol_x.CAS", mod) == "mod"
      and factions.art_path(mod, "models_strat/symbol_x.CAS") is not None)
check("asked again there is nothing to do", packfiles.plan_file(mod, "models_strat/symbol_x.CAS").errors)
transfer.undo(out["id"])
check("Undo", everything() == sorted(before + [f for f in everything() if f.startswith("export/")]))
p = packfiles.plan_file(mod, "models_strat/none.cas")
check("not found anywhere is said", p.errors and "none.cas" in p.errors[0])

print("\na Kingdoms campaign's own packs")
(mod_root / "packs").mkdir()
write_pack(mod_root / "packs" / "data_0.pack", {
    "mods/m/data/ui/units/a/two.tga": b"CAMPAIGN-TWO",
    "mods/m/data/../../x.txt": b"EVIL"})
r = packfiles.listing(mod, q="two")
check("its own copy wins, and is marked", r["rows"][0]["own"] and r["rows"][0]["size"] == 12 and r["total"] == 5)
p = packfiles.plan_file(mod, "ui/units/a/two.tga")
packfiles.apply(p)
check("and is the one unpacked", (data / "ui/units/a/two.tga").read_bytes() == b"CAMPAIGN-TWO")
(data / "ui/units/a/two.tga").unlink()

print("\nover HTTP")
for _ in range(100):               # Windows reserves blocks of ports (WinError 10013)
    try:
        httpd = _Server(("127.0.0.1", 0), Handler)
        break
    except PermissionError:
        continue
Handler.registry = Registry(cfg / "icons")
BASE = f"http://127.0.0.1:{httpd.server_address[1]}"
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


r = get("/api/packfiles/list?mod=m&q=tga&folder=ui")
check("list", r["count"] == 2 and r["rows"][0]["rel"] == "ui/units/a/one.tga")
check("list of an unknown mod", "error" in get("/api/packfiles/list?mod=nope"))
r = post("/api/packfiles/plan", {"mod": "m", "rels": ["ui/units/a/two.tga"]})
check("plan", r["plan"]["count"] == 1 and not (data / "ui/units/a/two.tga").exists())
r = post("/api/packfiles/apply", {"mod": "m", "rels": ["ui/units/a/two.tga"], "job": "j1"})
check("apply", r.get("count") == 1 and (data / "ui/units/a/two.tga").is_file())
post("/api/undo", {"id": r["id"]})
check("undo through the Log's own route", not (data / "ui/units/a/two.tga").exists())
r = post("/api/packfiles/file", {"mod": "m", "rel": "loading_screen/logo.tga"})
check("one file", r.get("count") == 1 and (data / "loading_screen/logo.tga").read_bytes() == b"LOGO")
r = post("/api/packfiles/file", {"mod": "m", "rel": "../packs/data_0.pack"})
check("a path out of data/ is not found", "error" in r)
r = post("/api/packfiles/apply", {"mod": game.name, "rels": ["ui/units/a/two.tga"]})
check("the base game is read only", "error" in r and not (game / "data" / "ui").exists())
httpd.shutdown()

G = _realmod.game(required=False)
if not gamepack.pack_paths(G):
    print("\nSKIPPED the real packs - no packs/ under the install")
else:
    print("\nthe installed game's packs, read only")
    bare = tmp / "bare"
    (bare / "data").mkdir(parents=True)
    config.save_settings(med2_root=str(G))
    real = Mod(bare)
    idx = packfiles.index(real)
    check(f"{len(idx)} files listed", len(idx) > 30000)
    packed = sum(len(p.entries) for p in gamepack.packs(G))
    names = {n for p in gamepack.packs(G) for n in p.entries}
    check("no real name is refused as unsafe", len(idx) == len(names))
    check("a page is capped", len(packfiles.listing(real)["rows"]) == packfiles.PAGE)
    symbols = [r for r in idx if r.startswith("models_strat/") and r.endswith(".cas") and "symbol" in r]
    check(f"{len(symbols)} symbol models in the packs", symbols)
    p = None
    for rel in sorted(symbols):
        p = packfiles.plan_file(real, rel)
        if len(p.items) > 1:
            break
    check(f"a symbol brings its texture: {[i[0] for i in p.items] if p else None}", p and len(p.items) > 1)
    out = packfiles.apply(packfiles.plan(real, rels=[i[0] for i in p.items], dest=str(tmp / "export")))
    check("and reads out at the packed size",
          all((tmp / "export" / "data" / i[0]).stat().st_size == i[1] for i in p.items))

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
