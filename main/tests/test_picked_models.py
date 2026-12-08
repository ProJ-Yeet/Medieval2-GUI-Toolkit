"""Unit Transfer's Model entries and Mounts galleries: import what was picked,
with no unit in between (transfer.plan_picked).

  * picked entries plan exactly those entries, add no unit and touch no mount
  * a picked mount plans its descr_mount.txt block and the one entry it names
  * an entry the source has not got is reported, and nothing picked is refused
  * apply writes the modeldb (or descr_mount.txt) and nothing of a unit, and
    undo puts the files back
  * the plan / apply routes take `entries` or `mount` in place of `unit`

The one installed mod is both the source and the destination: the destination
is a copy whose modeldb lacks the picked entries and whose descr_mount.txt
lacks the picked mount.

    python -m tests.test_picked_models
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import config, modeldb
from unittransfer.mod import Mod
from unittransfer.transfer import TransferOptions, apply_transfer, plan_picked, undo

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

src = Mod(SRC_MOD)
db = src.modeldb.by_name()

# two entries no mount names, and one mount with a model
mount_models = {m.model.lower() for m in src.mount_file.mounts if m.model}
ENTRIES = [n for n in db if n not in mount_models][:2]
MOUNT = next(m for m in src.mount_file.mounts if m.model and m.model.lower() in db)
MMODEL = MOUNT.model.lower()
print(f"entries {ENTRIES}, mount {MOUNT.type!r} ({MMODEL})  in {SRC_MOD.name}")


def fresh_dest():
    """A copy of the mod without the picked entries and the picked mount."""
    root = Path(_tmp.mkdtemp(prefix="ut_dest_"))
    data = root / "data"
    for rel in ("export_descr_unit.txt", "text/export_units.txt",
                "unit_models/battle_models.modeldb", "descr_mount.txt"):
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SRC_MOD / "data" / rel, data / rel)
    mdb = data / "unit_models/battle_models.modeldb"
    parsed = modeldb.parse_file(mdb)
    drop = set(ENTRIES) | {MMODEL}
    parsed.entries = [e for e in parsed.entries if e.name.lower() not in drop]
    parsed.write(mdb)
    mpath = data / "descr_mount.txt"
    text = mpath.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
    mpath.write_bytes(text.replace(MOUNT.raw.replace("\r\n", "\n"), "").encode("utf-8"))
    return root


root = fresh_dest()
data = root / "data"
dest = Mod(root)
check("the destination lacks the picked entries",
      not any(n in dest.modeldb.by_name() for n in ENTRIES))
check("the destination lacks the picked mount", dest.mount_def(MOUNT.type) is None)
edu_before = (data / "export_descr_unit.txt").read_bytes()
loc_before = (data / "text/export_units.txt").read_bytes()
mount_before = (data / "descr_mount.txt").read_bytes()
db_before = (data / "unit_models/battle_models.modeldb").read_bytes()
units_before = len(dest.edu.units)

# ---- 1) picked entries -------------------------------------------------------
plan = plan_picked(src, dest, entries=[e.upper() for e in ENTRIES])
check("plan is models-only", plan.models_mode and not plan.mount_only)
check("no option error", not plan.option_error)
check("exactly the picked entries are planned",
      sorted(a.source_name for a in plan.model_actions) == sorted(ENTRIES))
check("each is added", all(a.action == "add" for a in plan.model_actions))
check("no mount block", plan.mount_action == "" and not plan.mount_raw)
check("adds no unit", plan.dest_new_units == 0)

bad = plan_picked(src, dest, entries=[ENTRIES[0], "no_such_entry_here"])
check("an entry the source lacks is reported",
      "no_such_entry_here" in bad.missing_models
      or any("no_such_entry_here" in w for w in bad.warnings))
check("nothing picked is refused", bool(plan_picked(src, dest, entries=[]).option_error))

# ---- 2) a picked mount -------------------------------------------------------
mplan = plan_picked(src, dest, mount=MOUNT.type)
check("plan is mount-only", mplan.mount_only)
check("no option error", not mplan.option_error)
check("only the mount's entry is planned",
      [a.source_name for a in mplan.model_actions] == [MMODEL])
check("the mount block is added", mplan.mount_action == "add" and mplan.mount_raw.strip())
check("an unknown mount is refused",
      bool(plan_picked(src, dest, mount="no such mount").option_error))

# ---- 3) apply and undo -------------------------------------------------------
rec = apply_transfer(plan)
after = Mod(root)
check("entries applied", rec["applied"] and rec.get("action") == "models")
check("the entries are in the destination modeldb",
      all(n in after.modeldb.by_name() for n in ENTRIES))
check("EDU untouched", (data / "export_descr_unit.txt").read_bytes() == edu_before)
check("export_units untouched", (data / "text/export_units.txt").read_bytes() == loc_before)

mrec = apply_transfer(plan_picked(src, Mod(root), mount=MOUNT.type))
after = Mod(root)
check("mount applied", mrec["applied"] and mrec.get("action") == "mount")
check("the mount is in descr_mount.txt", after.mount_def(MOUNT.type) is not None)
check("its entry is in the modeldb", MMODEL in after.modeldb.by_name())
check("still the same number of units", len(after.edu.units) == units_before)

undo(mrec["id"])
undo(rec["id"])
check("undo restores descr_mount.txt", (data / "descr_mount.txt").read_bytes() == mount_before)
check("undo restores the modeldb",
      (data / "unit_models/battle_models.modeldb").read_bytes() == db_before)

# ---- 4) the routes -----------------------------------------------------------
from unittransfer import server  # noqa: E402


class _Reg:
    def __init__(self, mods):
        self.mods = mods

    def get(self, name):
        return self.mods[name]

    def invalidate(self, name):
        self.mods[name] = Mod(self.mods[name].root)


h = server.Handler.__new__(server.Handler)
h.registry = _Reg({"src": src, "dst": Mod(root)})
out = h._plan({"source": "src", "dest": "dst", "entries": ENTRIES})
check("the plan route takes entries",
      sorted(a["source_name"] for a in out["model_actions"]) == sorted(ENTRIES))
out = h._plan({"source": "src", "dest": "dst", "mount": MOUNT.type})
check("the plan route takes a mount", out.get("mount_action") == "add")

shutil.rmtree(root, ignore_errors=True)
shutil.rmtree(cfg, ignore_errors=True)
print("\n" + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
