"""BMDB cleanup on a lot of files: how much it writes, and that it can be stopped.

A cleanup used to copy every file it took out twice: once into the export folder,
then again into the Undo backup before deleting it from the mod. On an overhaul
with gigabytes of orphan files that is the step that looked stuck. Now the file
is moved into the backup (a rename on the same drive), which Undo restores from
exactly as before. Covers, on a mod built here with no real mod needed:
  * the file still lands in the export folder and in the backup, and leaves the mod
  * it is moved, not copied, into the backup (copy2 is called once per file)
  * Undo puts every file back byte-exact
  * Cancel during the copy-out stops before the mod is touched
  * the orphan walk still finds what it did, sizes included
"""
import shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import bmdb as bmdb_mod, config
from unittransfer.mod import Mod
from unittransfer.transfer import undo

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")

work = Path(_tmp.mkdtemp(prefix="ut_bmdbio_"))
cfg = work / "cfg"; cfg.mkdir()
config.CONFIG_DIR = cfg; config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"; config.LOG_PATH = cfg / "transfers.json"


def make_mod(n=30) -> Mod:
    root = work / "mods" / f"m{len(list((work / 'mods').glob('*'))) if (work / 'mods').exists() else 0}"
    um = root / "data" / "unit_models"
    for i in range(n):
        p = um / f"folder{i % 3}" / f"orphan_{i}.texture"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(bytes([i % 256]) * (100 + i))
    (um / "battle_models.modeldb").write_text("22 serialization::archive 3 0 0 0 0 1 0 0\n")
    return Mod(root)


def plan_for(mod: Mod, target: Path) -> bmdb_mod.CleanupPlan:
    rels = sorted(p.relative_to(mod.data).as_posix()
                  for p in mod.unit_models_dir.rglob("*.texture"))
    plan = bmdb_mod.CleanupPlan(mod=mod, request=bmdb_mod.CleanupRequest(target=str(target)),
                                target=target)
    plan.exports = [(mod.data / r, bmdb_mod.UNUSED_SUBDIR + "/" + r) for r in rels]
    plan.deletes = list(rels)
    return plan


print("orphan walk")
mod = make_mod()
found = bmdb_mod.orphan_files(mod, set())
check("every orphan found, modeldb left out", len(found) == 30
      and not any(".modeldb" in f["rel"] for f in found))
check("sizes read", {f["rel"]: f["size"] for f in found}["unit_models/folder0/orphan_3.texture"] == 103)
check("sorted by path", [f["rel"].lower() for f in found] == sorted(f["rel"].lower() for f in found))
ref = {bmdb_mod._norm("unit_models/folder1/orphan_1.texture")}
check("a referenced file is not an orphan",
      len(bmdb_mod.orphan_files(mod, ref)) == 29)

print("apply moves into the backup instead of copying twice")
before = {p.relative_to(mod.data).as_posix(): p.read_bytes()
          for p in mod.unit_models_dir.rglob("*.texture")}
target = work / "export"
plan = plan_for(mod, target)
copies = []
real_copy2 = shutil.copy2
def counting_copy2(src, dst, *a, **k):
    copies.append(str(src)); return real_copy2(src, dst, *a, **k)
bmdb_mod.shutil.copy2 = counting_copy2
try:
    rec = bmdb_mod.apply_cleanup(plan)
finally:
    bmdb_mod.shutil.copy2 = real_copy2
check("one copy per file (the export), none for the backup", len(copies) == 30)
check("files gone from the mod", not list(mod.unit_models_dir.rglob("*.texture")))
check("files in the export folder",
      all((target / bmdb_mod.UNUSED_SUBDIR / r).read_bytes() == b for r, b in before.items()))
broot = Path(rec["backup_root"])
check("files in the backup",
      all((broot / "data" / r).read_bytes() == b for r, b in before.items()))
check("manifest lists them deleted and backed up",
      sorted(rec["manifest"]["deleted"]) == sorted(before)
      and set(before) <= set(rec["manifest"]["backed_up"]))
undo(rec["id"])
check("undo puts every file back byte-exact",
      all((mod.data / r).read_bytes() == b for r, b in before.items()))

print("cancel during the copy-out")
mod2 = make_mod()
plan2 = plan_for(mod2, work / "export2")
calls = {"n": 0}
def cancel_after_five():
    calls["n"] += 1
    return calls["n"] > 5
res = bmdb_mod.apply_cleanup(plan2, cancelled=cancel_after_five)
check("says it was cancelled", res.get("cancelled") is True)
check("the mod is untouched", len(list(mod2.unit_models_dir.rglob("*.texture"))) == 30)
check("nothing logged as a cleanup", not any(r.get("source") == mod2.name
                                             for r in config.load_log()))

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
