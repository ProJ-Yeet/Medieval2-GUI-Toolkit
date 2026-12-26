"""Phase 144a and 144b: the data folder can be somewhere else, and Undo says when it cannot.

    python -m tests.test_data_folder

Nothing installed is needed: the mod is a folder of made-up files.

1. A job whose backups are gone is refused in words, and not one file of the mod
   changes. It used to pass over the missing backup, delete the files the job had
   made and mark the job undone. The same for one file missing of many, for a
   file outside data/, and for "back to here" when a job on the way cannot go.
2. A ``config/`` folder copied or moved elsewhere undoes the jobs in it: those
   written by an older version, which hold the full path of their backups, and
   new ones, which do not. Armory Studio's saved work finds the sheets it made.
3. ``UT_DATA_DIR`` moves everything the toolkit keeps for the person and not the
   updates it downloads, which have to be on the program's own drive.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp  # noqa: E402
from unittransfer import armory, config, transfer  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_datafolder_"))


def use(folder: Path) -> None:
    config.CONFIG_DIR, config.BACKUP_DIR = folder, folder / "backups"
    config.SETTINGS_PATH, config.LOG_PATH = folder / "settings.json", folder / "transfers.json"


def files(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def job(mod: Path, name: str, was: dict, now: dict, outside: Path = None) -> str:
    """A finished job on ``mod``: ``was`` backed up and ``now`` written, as every
    writer of the toolkit leaves it. Returns its id."""
    tid = config.new_transfer_id()
    root = config.backup_root_for(tid)
    man = {"backed_up": [], "created": []}
    for rel, new in now.items():
        f = mod / "data" / rel
        if rel in was:
            (root / "data" / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, root / "data" / rel)
            man["backed_up"].append(rel)
        else:
            man["created"].append(rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(new)
    if outside is not None:
        (root / "eop").mkdir(parents=True, exist_ok=True)
        shutil.copy2(outside, root / "eop" / "000_units.txt")
        (root / "outside").mkdir(parents=True, exist_ok=True)
        shutil.copy2(outside, root / "outside" / "000_units.txt")
        man["ext_backed_up"] = [{"path": str(outside), "backup": str(root / "eop" / "000_units.txt")}]
        man["outside_backed_up"] = [[str(outside), str(root / "outside" / "000_units.txt")]]
        outside.write_bytes(b"changed outside")
    config.append_log({"id": tid, "when": "2026-12-26 10:00:00", "mode": "edit", "action": "test", "dest": mod.name,
                       "dest_root": str(mod), "resolved_type": name, "options": {}, "applied": True, "undone": False,
                       "manifest": man, "backup_root": str(root)})
    return tid


def new_mod(name: str) -> Path:
    mod = tmp / name
    (mod / "data" / "text").mkdir(parents=True)
    (mod / "data" / "a.txt").write_bytes(b"a, as the mod had it")
    (mod / "data" / "b.txt").write_bytes(b"b, as the mod had it")
    return mod


def refused(call, *args) -> str:
    try:
        call(*args)
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {e}"
    return ""


def undone(tid: str) -> bool:
    return next(e for e in config.load_log() if e["id"] == tid)["undone"]


print("1) Undo without its backup")
use(tmp / "one" / "config")
mod = new_mod("ModOne")
first = files(mod)
both = {"a.txt": b"new a", "b.txt": b"new b", "made/by/the_job.txt": b"made"}
t1 = job(mod, "Spearmen", {"a.txt", "b.txt"}, both)
after = files(mod)
kept = config.backup_root_for(t1)
shutil.move(kept, tmp / "kept")
said = refused(transfer.undo, t1)
check("a job whose backup folder is gone is refused", "UndoRefused" in said)
check("in words that name a file and where it should be", "a.txt" in said and str(kept) in said)
check("nothing in the mod has changed, the file the job made included", files(mod) == after)
check("and the job is not marked undone", not undone(t1))
shutil.move(tmp / "kept", kept)
(kept / "data" / "b.txt").unlink()
said = refused(transfer.undo, t1)
check("one backup missing of two: refused, that one named", "b.txt" in said and "a.txt" not in said and files(mod) == after)
(kept / "data" / "b.txt").write_bytes(b"b, as the mod had it")
t2 = job(mod, "Archers", {"a.txt"}, {"a.txt": b"newer a"})
newer = files(mod)
(kept / "data" / "b.txt").rename(tmp / "b_kept")
t0 = config.new_transfer_id()
log = config.load_log()
config.save_log([{**log[0], "id": t0, "manifest": {}, "backup_root": ""}] + log)
said = refused(transfer.revert_to, t0)
check("back to here, an older job on the way cannot go: refused before the newer one is touched",
      "b.txt" in said and files(mod) == newer and not undone(t2))
(tmp / "b_kept").rename(kept / "data" / "b.txt")
transfer.revert_to(t0)
check("with its backups there again it goes all the way back", files(mod) == first and undone(t1) and undone(t2))
ext = tmp / "eop_units.txt"
ext.write_bytes(b"units outside data")
t3 = job(mod, "EOP unit", set(), {"c.txt": b"c"}, outside=ext)
(config.backup_root_for(t3) / "outside" / "000_units.txt").unlink()
said = refused(transfer.undo, t3)
check("a file outside data/ counts too", "units.txt" in said and ext.read_bytes() == b"changed outside" and (mod / "data" / "c.txt").is_file())

print("\n2) a data folder that was copied or moved")
use(tmp / "two" / "config")
mod = new_mod("ModTwo")
first = files(mod)
ext.write_bytes(b"units outside data")
old = job(mod, "Old job", {"a.txt"}, {"a.txt": b"new a"}, outside=ext)
# as versions up to 2.5.6 wrote it: every path in full
raw = json.dumps(config.load_log())
check("a loaded record holds full paths", str(config.backup_root_for(old)).replace("\\", "\\\\") in raw)
config.LOG_PATH.write_text(raw, encoding="utf-8")
new = job(mod, "New job", {"b.txt"}, {"b.txt": b"new b", "made.txt": b"made"})
stored = {e["id"]: e for e in json.loads(config.LOG_PATH.read_text(encoding="utf-8"))}
check("a new record is stored without the folder it was made in", stored[new]["backup_root"] == f"config/backups/{new}")
changed = files(mod)
for gone in (False, True):
    word = "moved" if gone else "copied"
    home = tmp / f"two_{word}" / "M2 GUI-Kit"
    (shutil.move if gone else shutil.copytree)(tmp / "two" / "config", home)
    use(home)
    for rel, data in changed.items():
        (mod / rel).write_bytes(data)
    ext.write_bytes(b"changed outside")
    rec = next(e for e in config.load_log() if e["id"] == old)
    check(f"{word}: the old record finds its backups in the folder it is in now", rec["backup_root"] == str(home / "backups" / old)
          and rec["manifest"]["ext_backed_up"][0]["backup"].startswith(str(home)))
    transfer.undo(new)
    transfer.undo(old)
    check(f"{word}: both jobs undo", files(mod) == first and ext.read_bytes() == b"units outside data" and undone(old) and undone(new))

old_dir, new_dir = tmp / "armory_old" / "config" / "armory", tmp / "armory new" / "config" / "armory"
for name in ("lit/guldur_lit_1.png", "shield_2.png"):
    (new_dir / "sheets" / name).parent.mkdir(parents=True, exist_ok=True)
    (new_dir / "sheets" / name).write_bytes(b"png")
lit, gone, theirs = str(old_dir / "sheets" / "lit" / "guldur_lit_1.png"), str(old_dir / "sheets" / "gone.png"), "D:\\art\\sheets\\mine.png"
project = {"session": {"id": "s1"}, "objects": [{"sheet": lit}, {"sheet": gone}, {"sheet": theirs}],
           "extra": {"exp": {"block_scale": {f"mod:x|0|{lit}": 2}}}}
armory.ARMORY_DIR, armory.SHEETS_DIR, armory.PROJECT = new_dir, new_dir / "sheets", new_dir / "project.json"
armory._write(armory.PROJECT, project)
armory._write(new_dir / "sessions" / "s1.json", project)
here = str(new_dir / "sheets" / "lit" / "guldur_lit_1.png")
for label, got in (("the open project", armory.load_project()), ("a saved session", armory._read(new_dir / "sessions" / "s1.json"))):
    check(f"{label}: a sheet it made is found in the folder it is in now, also inside a key",
          got["objects"][0]["sheet"] == here and list(got["extra"]["exp"]["block_scale"]) == [f"mod:x|0|{here}"])
    check("one that is nowhere, and one of the person's own, stay as they are", [o["sheet"] for o in got["objects"][1:]] == [gone, theirs])

print("\n3) UT_DATA_DIR")
home = tmp / "Zürich home" / "M2 GUI-Kit"
env = {**os.environ, "UT_DATA_DIR": str(home), "PYTHONIOENCODING": "utf-8"}
code = """
import json
from unittransfer import armory, changesets, config, icons, logutil, report, startup, updater, webstate
config.save_settings(med2_root='x')
startup.preflight(1, webstate.WEB_DIR)
logutil.setup(False)
home = [config.CONFIG_DIR, config.BACKUP_DIR, config.SETTINGS_PATH, config.LOG_PATH, armory.ARMORY_DIR, report.REPORTS,
        logutil.log_path(), changesets._root() if hasattr(changesets, '_root') else config.CONFIG_DIR]
(config.CONFIG_DIR / 'placeholder_building.png').write_bytes(open(webstate.WEB_DIR / 'favicon.png', 'rb').read() if (webstate.WEB_DIR / 'favicon.png').is_file() else b'')
print(json.dumps({'home': [str(p) for p in home], 'updates': str(updater.UpdateManager().folder), 'program': str(config.PROJECT_ROOT),
                  'icons': hasattr(icons, '_CONFIG_DIR')}))
"""
out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
try:
    said = json.loads(out.stdout.strip().splitlines()[-1])
except (IndexError, ValueError):
    said = {"home": [], "updates": "", "program": "", "icons": True}
    print(out.stdout[-500:], out.stderr[-1500:])
check("settings, Log, backups, Armory, reports and the server's log go there",
      said["home"] and all(p.startswith(str(home)) for p in said["home"]))
check("and are written there", (home / "settings.json").is_file() and (home / "server.log").is_file())
check("the updates stay beside the program", said["updates"] == str(Path(said["program"]) / "config" / "updates"))
check("no module builds the data folder's path itself", not said["icons"])

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
