"""Clearing the unit-text cache (`unittransfer.cleaner`) and when it runs.

The tool used to shell out to the mod's "Full Cleaner.bat", which deleted mod
files the game never rebuilds. It now deletes exactly one file - the compiled
`data/text/export_units.txt.strings.bin` - and does it for every job unless the
`clear_strings_bin` setting says otherwise.

Needs no game install: it works on temp folders and a temp settings file.

    python -m tests.test_cleaner
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import cleaner, config
from unittransfer.server import _strings_bin_wanted

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def make_mod(with_bin=True) -> Path:
    root = Path(_tmp.mkdtemp(prefix="ut_clean_"))
    text = root / "data" / "text"
    text.mkdir(parents=True)
    (root / "data" / "export_descr_unit.txt").write_text("type test\n", encoding="utf-8")
    if with_bin:
        (text / "export_units.txt.strings.bin").write_bytes(b"\xff\xfe compiled")
    return root


print("== clear_strings_bin ==")

mod = make_mod()
target = cleaner.strings_bin_path(mod)
check("the fixture really has a .strings.bin", target.exists())

res = cleaner.clear_strings_bin(mod)
check("reports it ran", res.get("ran") is True)
check("reports it deleted something", res.get("deleted") is True)
check("the file is gone", not target.exists())
check("nothing else was touched", (mod / "data" / "export_descr_unit.txt").exists())
check("the mod's data/text folder survives", (mod / "data" / "text").is_dir())

# ---- already clear: a no-op, not an error -------------------------------
res = cleaner.clear_strings_bin(mod)
check("second run still 'ran'", res.get("ran") is True)
check("second run deleted nothing", res.get("deleted") is False)
check("second run says the file was missing", res.get("missing") is True)

# ---- a mod folder that isn't there --------------------------------------
res = cleaner.clear_strings_bin(mod / "nope")
check("missing mod folder -> ran False", res.get("ran") is False)
check("missing mod folder -> an error string", bool(res.get("error")))

# ---- a locked file (the game is running) must not raise -----------------
mod2 = make_mod()
locked = cleaner.strings_bin_path(mod2)
with locked.open("rb"):
    # Windows refuses the unlink while the handle is open; POSIX allows it, so
    # only the "did not raise" half of this is asserted everywhere.
    res = cleaner.clear_strings_bin(mod2)
check("a held-open file never raises", isinstance(res, dict))
check("a held-open file either deletes or explains why not",
      res.get("deleted") is True or bool(res.get("error")))

print("\n== when it runs ==")

cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
real_cfg, real_settings = config.CONFIG_DIR, config.SETTINGS_PATH
config.CONFIG_DIR, config.SETTINGS_PATH = cfg, cfg / "settings.json"

check("no setting saved -> on by default", _strings_bin_wanted({}) is True)

config.save_settings(clear_strings_bin=False)
check("setting off -> a plain job does not clear", _strings_bin_wanted({}) is False)
check("setting off is overridable per job",
      _strings_bin_wanted({"clear_strings_bin": True}) is True)

config.save_settings(clear_strings_bin=True)
check("setting on -> a plain job clears", _strings_bin_wanted({}) is True)
check("setting on is overridable per job (batch: last unit only)",
      _strings_bin_wanted({"clear_strings_bin": False}) is False)

print("\n== an undo takes the compiled text back too ==")
from unittransfer import stringsbin                                          # noqa: E402
from unittransfer.server import _clear_cache                                 # noqa: E402
from unittransfer.transfer import undo                                       # noqa: E402

real_log, real_backups = config.LOG_PATH, config.BACKUP_DIR
config.LOG_PATH, config.BACKUP_DIR = cfg / "log.json", cfg / "backups"
REL = "text/export_units.txt"
WAS, NOW = "\u00ac\n{Knights}Knights\n", "\u00ac\n{Knights}Paladins\n{Knights_copy}Copy\n"


def shown(root):
    """What the game reads: the compiled text."""
    sb = stringsbin.read(cleaner.strings_bin_path(root))
    return dict(zip(sb.tags, sb.values))


def job(root, tid, created):
    """A job that writes NOW as any editor does, then refreshes the cache."""
    keep = config.backup_root_for(tid)
    txt = root / "data" / REL
    if not created:
        (keep / "data" / "text").mkdir(parents=True)
        (keep / "data" / REL).write_bytes(txt.read_bytes())
    txt.write_text(NOW, encoding=stringsbin.TXT_ENCODING)
    rec = {"id": tid, "applied": True, "dest_root": str(root), "backup_root": str(keep), "action": "edit",
           "manifest": {"backed_up": [] if created else [REL], "created": [REL] if created else []}}
    config.save_log(config.load_log() + [rec])
    _clear_cache(root, {}, rec, "M")


for only_bin in (False, True):
    root = make_mod(with_bin=False)
    txt = root / "data" / REL
    txt.write_text(WAS, encoding=stringsbin.TXT_ENCODING)
    cleaner.refresh_strings_bin(root)
    first = cleaner.strings_bin_path(root).read_bytes()
    if only_bin:
        txt.unlink()
    job(root, f"t{only_bin}", only_bin)
    changed = shown(root) != {"Knights": "Knights"}
    undo(f"t{only_bin}")
    label = "a mod with the compiled text alone" if only_bin else "a mod with its .txt"
    check(f"{label}: the name is the old one in what the game reads",
          changed and shown(root) == {"Knights": "Knights"} and txt.exists() != only_bin)
    check(f"{label}: byte for byte", cleaner.strings_bin_path(root).read_bytes() == first)

root = make_mod(with_bin=False)
(root / "data" / REL).write_text(WAS, encoding=stringsbin.TXT_ENCODING)
cleaner.refresh_strings_bin(root)
config.save_settings(clear_strings_bin=False)
job(root, "off", False)
cleaner.strings_bin_path(root).write_bytes(b"mine")
undo("off")
check("setting off -> an undo leaves the compiled text alone too",
      cleaner.strings_bin_path(root).read_bytes() == b"mine")

config.LOG_PATH, config.BACKUP_DIR = real_log, real_backups
config.CONFIG_DIR, config.SETTINGS_PATH = real_cfg, real_settings

print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
