"""`mount` mode: import a unit's mount and nothing else.

A narrower `models` mode (test_models_only.py). The unit's descr_mount.txt block
comes across with the one battle-model entry it names; no EDU block, no
localisation, no cards, no soldier or officer models. Checked here:

  * the plan holds the mount's entry and only that, adds no unit, and plans the
    descr_mount.txt block
  * a unit that rides nothing is refused with an option error
  * applying appends the block to descr_mount.txt, leaves
    export_descr_unit.txt and text/export_units.txt byte-identical, and undo
    puts descr_mount.txt back

The source and the destination are both the one installed mod: the
destination is a copy with the mount's block cut out of its descr_mount.txt.

    python -m tests.test_mount_only
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import config
from unittransfer.mod import Mod
from unittransfer.transfer import (TransferOptions, apply_transfer, plan_transfer,
                                   undo)

from tests._realmod import pick

SRC_MOD = pick("Divide_and_Conquer_EUR", need="descr_mount.txt")

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"

DEST_RELS = ("export_descr_unit.txt", "text/export_units.txt",
             "unit_models/battle_models.modeldb", "descr_mount.txt")

src = Mod(SRC_MOD)


def pick_unit():
    """A mounted unit whose mount has a model in the modeldb."""
    db = src.modeldb.by_name()
    for u in src.edu.units:
        if u.mount and src.mount_model(u.mount) in db:
            return u
    raise SystemExit("no mounted unit in the installed mod")


unit = pick_unit()
mount = src.mount_def(unit.mount)
mmodel = src.mount_model(unit.mount)
print(f"source unit {unit.type!r} rides {mount.type!r} ({mmodel})  in {SRC_MOD.name}")

root = Path(_tmp.mkdtemp(prefix="ut_dest_"))
data = root / "data"
(data / "text").mkdir(parents=True)
(data / "unit_models").mkdir(parents=True)
for rel in DEST_RELS:
    shutil.copy2(SRC_MOD / "data" / rel, data / rel)
mpath = data / "descr_mount.txt"
mtext = mpath.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
raw = mount.raw.replace("\r\n", "\n")
check("the mount's block is found in the copied file", raw in mtext)
mpath.write_bytes(mtext.replace(raw, "").encode("utf-8"))
dest = Mod(root)
check("the destination lacks the mount", dest.mount_def(unit.mount) is None)

edu_before = (data / "export_descr_unit.txt").read_bytes()
loc_before = (data / "text/export_units.txt").read_bytes()
mount_before = mpath.read_bytes()
units_before = len(dest.edu.units)

# ---- 1) the plan ------------------------------------------------------------
plan = plan_transfer(src, unit.type, dest, TransferOptions(mode="mount"))
check("plan is mount-only", plan.mount_only and plan.models_mode)
check("no option error", not plan.option_error)
check("adds no unit", plan.dest_new_units == 0)
check("only the mount's entry is planned",
      [a.source_name for a in plan.model_actions] == [mmodel])
check("the mount block is planned as added",
      plan.mount_action == "add" and plan.mount_raw.strip())
check("no icons, projectiles or engines",
      not plan.icon_files and not plan.projectile_raws and not plan.engine_raws)
check("the summary says mount only", "MOUNT ONLY" in plan.summary())

# soldier/officer boxes off must not stop the mount coming
off = plan_transfer(src, unit.type, dest,
                    TransferOptions(mode="mount", include_mount=False))
check("include_mount plays no part", off.mount_action == "add"
      and [a.source_name for a in off.model_actions] == [mmodel])

# ---- 2) a unit with no mount is refused -------------------------------------
foot = next(u for u in src.edu.units if not u.mount)
nomount = plan_transfer(src, foot.type, dest, TransferOptions(mode="mount"))
check("a unit with no mount is refused", bool(nomount.option_error))
check("…and plans nothing", not nomount.model_actions)

# ---- 3) apply and undo ------------------------------------------------------
rec = apply_transfer(plan)
check("applied", rec["applied"])
check("the record is marked a mount-only run", rec.get("action") == "mount")
check("export_descr_unit.txt untouched",
      (data / "export_descr_unit.txt").read_bytes() == edu_before)
check("text/export_units.txt untouched",
      (data / "text/export_units.txt").read_bytes() == loc_before)
after = Mod(root)
check("the mount is in the destination's descr_mount.txt",
      after.mount_def(unit.mount) is not None)
check("…naming the same model", after.mount_model(unit.mount) == mmodel)
check("still the same number of units", len(after.edu.units) == units_before)
undo(rec["id"])
check("undo restores descr_mount.txt byte-for-byte", mpath.read_bytes() == mount_before)

shutil.rmtree(root, ignore_errors=True)
shutil.rmtree(cfg, ignore_errors=True)
print("\n" + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
