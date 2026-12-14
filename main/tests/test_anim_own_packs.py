"""2026-12-14: a mod that plays the base game's animation packs had no Edit
this action (there was no pack of its own to save an edit into). The button
under the note gives it its own: the base game's four pack files copied in,
one logged job that one Undo takes out.

    python -m tests.test_anim_own_packs
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import animpack, config, transfer  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


GAME = _realmod.game(required=False)
van = GAME / "data" / "animations" if GAME else None
if van is None or not all((van / n).is_file() for n in animpack.FILES):
    print("SKIPPED: needs the base game's data/animations")
    sys.exit(0)

cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg; config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"; config.LOG_PATH = cfg / "transfers.json"
animpack.game_running = lambda: []

root = Path(_tmp.mkdtemp(prefix="ut_ownpacks_"))
(root / "data" / "animations").mkdir(parents=True)
for n in animpack.FILES:
    shutil.copy2(van / n, root / "data" / "animations" / n)
modroot = root / "mods" / "my_mod"
(modroot / "data").mkdir(parents=True)
mod = Mod(modroot)

_, whose = animpack.packs_for(mod.data)
check("a mod with no packs of its own plays the base game's", whose == "vanilla")
plan = animpack.own_copy_plan(mod)
check(f"the plan copies the four files ({plan.get('bytes', 0):,} bytes)",
      plan["ok"] and [f["rel"] for f in plan["files"]] == [f"animations/{n}" for n in animpack.FILES])
rec = animpack.apply_own_copy(mod)
_, whose = animpack.packs_for(Mod(modroot).data)
check("after it the mod plays its own packs, byte for byte the base game's", whose == "mod" and all(
    (modroot / "data" / "animations" / n).read_bytes() == (van / n).read_bytes() for n in animpack.FILES))
check("a mod that has its own already is refused", not animpack.own_copy_plan(Mod(modroot))["ok"])
transfer.undo(rec["id"])
check("one Undo takes the copies out again",
      not any((modroot / "data" / "animations" / n).exists() for n in animpack.FILES))
animpack.game_running = lambda: ["medieval2.exe"]
check("refused while the game holds the packs open", not animpack.own_copy_plan(Mod(modroot))["ok"])

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
