"""A projectile's area effects and models travel with it (2026-12-14).

DaC's Blue Crag Ballista Tower, carried into Third Age Reforged, fired bolts
that never landed: its ``wartower_ballista`` bursts 0.1 s after launch
(``self_explode 1.0 0.1 0.1 wartower_grape``) into the area effect
``wartower_grape``, which fires three ``wartower_shot``. Reforged had neither,
so the bolt vanished. Its models were also left pointing at
``mods/Divide_and_Conquer_EUR/data/models_missile/`` and never copied.

    python -m tests.test_projectile_area

1. The plan brings the area effect and the projectile it fires.
2. Apply writes both, the area effects file still parses, and the bolt's
   model lines point at the destination's own folder, where the .cas files
   and the texture they name were copied.
3. A second transfer reuses the identical area effect instead of adding it
   again.
4. Undo puts every file back byte for byte.
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import areaeffects, config, projectiles  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402
from unittransfer.transfer import TransferOptions, apply_transfer, plan_transfer, undo  # noqa: E402

MODS = _realmod.mods()
TATR, DAC = MODS / "Third_Age_Reforged", MODS / "Divide_and_Conquer_EUR"
UNIT = "Blue Crag Ballista Tower"
if not (TATR / "data").is_dir() or not (DAC / "data").is_dir():
    print("SKIPPED: needs Third_Age_Reforged and Divide_and_Conquer_EUR installed")
    sys.exit(0)

DEST_FILES = ("export_descr_unit.txt", "text/export_units.txt", "unit_models/battle_models.modeldb",
              "descr_projectile.txt", "descr_area_effects.xml", "descr_engines.txt",
              "descr_engine_skeleton.txt", "descr_sm_factions.txt")
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR, config.BACKUP_DIR = cfg, cfg / "backups"
config.SETTINGS_PATH, config.LOG_PATH = cfg / "settings.json", cfg / "transfers.json"

root = Path(_tmp.mkdtemp(prefix="ut_pa_")) / "mods" / "PA_Dest"
data = root / "data"
for rel in DEST_FILES:
    if (TATR / "data" / rel).exists():
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(TATR / "data" / rel, data / rel)


# the installed Reforged may hold this unit already (a transfer by hand): the
# copy starts without it, its bolt and the area effect, as Reforged ships
import re  # noqa: E402
_pf = projectiles.parse_file(data / "descr_projectile.txt")
(data / "descr_projectile.txt").write_bytes((_pf.preamble + "".join(
    p.raw for p in _pf.projectiles if p.name.lower() not in ("wartower_ballista", "wartower_shot"))
).encode(projectiles.ENCODING))
_edu = (data / "export_descr_unit.txt").read_bytes().decode("latin-1")
_blocks = re.split(r"(?m)^(?=type\s)", _edu)
(data / "export_descr_unit.txt").write_bytes("".join(
    b for b in _blocks if not re.match(r"type\s+" + re.escape(UNIT) + r"\s*$", b.splitlines()[0] if b else "")
).encode("latin-1"))
_ae = re.sub(r"[ \t]*<area_effect>(?:(?!</area_effect>).)*?<name>\s*wartower_grape\s*</name>.*?</area_effect>[ \t]*\r?\n",
             "", (data / "descr_area_effects.xml").read_text(encoding="utf-8", errors="replace"), flags=re.S | re.I)
(data / "descr_area_effects.xml").write_text(_ae, encoding="utf-8")
check("the copy starts without the bolt, the unit and wartower_grape",
      "wartower_ballista" not in (data / "descr_projectile.txt").read_text(encoding="latin-1")
      and UNIT not in (data / "export_descr_unit.txt").read_text(encoding="latin-1")
      and "wartower_grape" not in _ae)


def shas():
    return {str(p.relative_to(data)): hashlib.sha1(p.read_bytes()).hexdigest()
            for p in data.rglob("*") if p.is_file()}


before = shas()
src, dest = Mod(DAC), Mod(root)
opts = TransferOptions(bring_animations=False)

print("1) the plan")
plan = plan_transfer(src, UNIT, dest, opts)
acts = {n.lower(): a for n, a, _d in plan.projectile_actions}
check(f"wartower_ballista is added ({acts.get('wartower_ballista')})", acts.get("wartower_ballista") in ("add", "rename"))
check(f"the projectile its area effect fires comes too ({acts.get('wartower_shot')})",
      acts.get("wartower_shot") in ("add", "rename"))
aacts = {n.lower(): a for n, a, _d in plan.area_effect_actions}
check(f"the area effect wartower_grape is added ({aacts})", aacts.get("wartower_grape") == "add")

print("\n2) apply")
res = apply_transfer(plan)
doc = areaeffects.parse((data / "descr_area_effects.xml").read_text(encoding="utf-8", errors="replace"))
effs = {e["name"].lower(): e for e in areaeffects.area_effects(doc)}
check("descr_area_effects.xml has wartower_grape and still parses", "wartower_grape" in effs)
g = effs.get("wartower_grape", {"fields": []})
check("it fires wartower_shot", any(f["tag"] == "projectile_type" and f["value"] == "wartower_shot" for f in g["fields"]))
pf = projectiles.parse_file(data / "descr_projectile.txt")
check("descr_projectile.txt has wartower_shot", pf.get("wartower_shot") is not None)
bolt = pf.get("wartower_ballista")
lines = [ln.split(None, 1)[1] for ln in (bolt.raw if bolt else "").splitlines() if ln.strip().lower().startswith("model")]
check(f"its model lines point at this mod's folder ({lines[:1]})",
      lines and all(x.lower().startswith("mods/pa_dest/data/models_missile/") for x in lines))
check("the three bolt models were copied",
      all((data / "models_missile" / f"missile_ballista_bolt_{s}.cas").exists()
          or (data / "models_missile" / f"missile_ballista_bolt_{s}.CAS").exists() for s in ("high", "med", "low")))
check("and the texture they name", (data / "models_missile/textures/ballista_bolt.tga").exists()
      or (data / "models_missile/textures/ballista_bolt.tga.dds").exists())

print("\n3) a second transfer of the same unit reuses what is there")
p2 = plan_transfer(src, UNIT, Mod(root), opts)
a2 = {n.lower(): a for n, a, _d in p2.area_effect_actions}
check(f"wartower_grape reused, not added again ({a2})", a2.get("wartower_grape") == "reuse")

print("\n4) undo")
undo(res["id"])
check("every file back byte for byte", shas() == before)

shutil.rmtree(root.parents[1], ignore_errors=True)
shutil.rmtree(cfg, ignore_errors=True)
print("\n" + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
