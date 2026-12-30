"""A unit's third weapon brings its ammunition along.

    python -m tests.test_third_weapon

Crusades' NE Bombard fires grape_shot from ``stat_ter``. Only the first two stat
lines were read, so a mod that had the unit brought in named ammunition it did
not have, and the game stops at that line and does not start (Espartan's Big
Map, seen in M2EX 2026-12-30).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests import _realmod  # noqa: E402
from unittransfer import edu, transfer  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


BLOCK = """type             Test Bombard
dictionary       Test_Bombard      ; Bombard
category         siege
class            missile
soldier          crew, 16, 2, 1
stat_pri         7, 3, no, 0, 0, melee, artillery_gunpowder, piercing, knife, 25, 1.8
stat_sec         55, 3, bombard_shot, 325, 30, siege_missile, artillery_gunpowder, blunt, none, 25, 1
stat_sec_attr    ap, launching
stat_ter         65, 3, grape_shot, 115, 10, siege_missile, artillery_gunpowder, blunt, none, 26, 1
stat_ter_attr    ap, launching
ownership        england
"""
u = edu.parse_text(BLOCK).units[0]
check(f"all three stat lines are read ({u.projectiles()})", u.projectiles() == ["bombard_shot", "grape_shot"])
opts = transfer.TransferOptions()
check("the transfer wants both", transfer._effective_projectiles(u, opts, False) == ["bombard_shot", "grape_shot"])
check("a base unit's stats bring none, as before", transfer._effective_projectiles(u, opts, True) == [])
new = edu.rewrite_stat_projectile(BLOCK, {"grape_shot": "grape_shot_2"})
check("one renamed on the way is renamed in the third line too",
      new == BLOCK.replace("grape_shot", "grape_shot_2"))

CRU, DAC = _realmod.MODS / "crusades", _realmod.MODS / "Divide_and_Conquer_EUR"
if CRU.is_dir() and any((CRU / "packs").glob("*")) and _realmod.part("a real transfer", DAC):
    p = transfer.plan_transfer(Mod(CRU), "NE Bombard", Mod(DAC), transfer.TransferOptions())
    had = {x.lower() for x in Mod(DAC).projectile_file.by_name()} if hasattr(Mod(DAC).projectile_file, "by_name") else set()
    names = " ".join(str(x) for x in p.warnings + [p.summary()]).lower()
    check("Crusades' bombard into DaC settles grape_shot one way or the other",
          "grape_shot" in names or Mod(DAC).projectile_def("grape_shot") is not None)

print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else f'{len(ok) - sum(ok)} FAILED'}")
sys.exit(0 if all(ok) else 1)
