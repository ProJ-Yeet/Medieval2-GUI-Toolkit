"""Phase 130h: the modeldb's byte-identical textures made one (bmdbdedupe.py).

    python -m tests.test_bmdbdedupe

A temp mod with an installed mod's modeldb and the files of a few of its
groups of identical textures: planned, pointed at one copy, the copies
deleted, and every byte put back by Undo.
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import bmdbdedupe, config, modeldb, transfer  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

cfg = Path(_tmp.mkdtemp(prefix="ut_dedupe_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def sha(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()


src = _realmod.pick("Divide_and_Conquer_EUR", need="unit_models/battle_models.modeldb")
real = Mod(src)
print(f"== on {real.name}'s modeldb ==")
full = bmdbdedupe.plan(real)
check(f"it has groups of identical textures ({len(full['groups'])} groups, {full['files']} copies, "
      f"{full['bytes'] / 1e6:.0f} MB)", full["groups"])
picked = sorted(full["groups"], key=lambda g: g["size"])[:3]

root = Path(_tmp.mkdtemp(prefix="ut_dedupe_")) / "mods" / "DedupeTest"
data = root / "data"
(data / "unit_models").mkdir(parents=True)
shutil.copy2(Path(real.data) / "unit_models" / "battle_models.modeldb", data / "unit_models" / "battle_models.modeldb")
for g in picked:
    for rel in [g["keep"]] + [c["rel"] for c in g["copies"]]:
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(real.data) / rel, data / rel)
# one copy another file of the mod names: never deleted
named = picked[0]["copies"][0]["rel"]
(data / "descr_model_strat.txt").write_text(f"texture {named}\n", encoding="utf-8")
mod = Mod(root)
before = {p.relative_to(data).as_posix(): sha(p) for p in data.rglob("*") if p.is_file()}

print("\n== the plan ==")
p = bmdbdedupe.plan(mod)
check(f"the same groups, found on the files the mod has ({len(p['groups'])})",
      sorted(g["keep"] for g in p["groups"]) == sorted(g["keep"] for g in picked))
check("each copy is byte for byte its kept file",
      all(sha(data / c["rel"]) == sha(data / g["keep"]) for g in p["groups"] for c in g["copies"]))
check("the kept file is the one most lines name",
      all(all(c["lines"] <= bmdbdedupe._uses(mod)[modeldb.path_key(g["keep"])]["lines"] for c in g["copies"])
          for g in p["groups"]))

print("\n== applied ==")
r = bmdbdedupe.apply(mod)
mod2 = Mod(root)
copies = {modeldb.path_key(c["rel"]) for g in p["groups"] for c in g["copies"]}
left = [t for e in mod2.modeldb.entries for t in list(e.main_textures) + list(e.attach_textures)
        for x in (t.texture, t.normal) if x and modeldb.path_key(x) in copies]
check(f"no line names a copy any more ({r['lines']} lines pointed)", r["lines"] > 0 and not left)
check("the modeldb still reads, with every entry", len(mod2.modeldb.entries) == len(real.modeldb.entries))
check("the copies are deleted, but the one a text file names is kept",
      named in r["kept_named"] and (data / named).is_file()
      and all(not (data / x).is_file() for x in r["deleted"]) and named not in r["deleted"])
check(f"the bytes freed are counted ({r['freed']})", r["freed"] > 0)
check("one Log record", [x["action"] for x in config.load_log()] == ["texture_dedupe"])

check("the Log's Undo runs and marks it undone", transfer.undo(r["id"]).get("undone") is True)
after = {p.relative_to(data).as_posix(): sha(p) for p in data.rglob("*") if p.is_file()}
check("Undo puts every byte back: the modeldb and the deleted copies", after == before)

print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
