"""A strat model wears the sheets descr_model_strat.txt gives it, by faction.

    python -m tests.test_stratskins

A ``.cas`` names a texture of its own, and it is often the one it was made
from: DaC's dale_general still says England's general, and was drawn in that,
half black (seen 2026-12-30). The game takes the ``texture <faction>, <path>``
lines of the entry instead. ``stratscene.skins`` lists them for the viewer.

1. A mod written here: one sheet for several factions is one row, a faction's
   second line does not count, a sheet that is nowhere is said to be, an entry
   sharing the mesh adds its own rows, a shadow and a model of no entry get none.
2. The route answers with them, and with the .cas's own names as before.
3. DaC: dale_general, and that every figure with a sheet on disk gets one.
"""
import json
import shutil
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests import _realmod, _tmp  # noqa: E402
from unittransfer import config, stratscene  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

DAC = _realmod.MODS / "Divide_and_Conquer_EUR"
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


root = Path(_tmp.mkdtemp(prefix="ut_stratskins_"))
data = root / "mods" / "Skins" / "data"
tex = data / "models_strat" / "textures"
tex.mkdir(parents=True)
(data / "descr_model_strat.txt").write_text("""\
type            gen
skeleton        strat_named_with_army
scale           0.7
texture         england, models_strat/textures/red.tga
texture         france, models_strat/textures/BLUE.tga
texture         scotland, models_strat/textures/red.tga
texture         denmark, models_strat/textures/gone.tga
texture_no_move england, models_strat/textures/blue.tga
model_flexi_m   models_strat/gen.cas, 20
model_flexi_m   models_strat/gen_far.cas, max
shadow_model_flexi models_strat/shadow.cas, max

type            gen_old
texture         spain, models_strat/textures/blue.tga
model_flexi_m   models_strat/Gen.CAS, max

type            plain
model_flexi_m   models_strat/plain.cas, max
""", encoding="utf-8")
(tex / "red.tga.dds").write_bytes(b"x")
(tex / "red.tga").write_bytes(b"")
(tex / "blue.TGA").write_bytes(b"x")
mod = Mod(data.parent)

print("1) the rows")
rows = stratscene.skins(mod, "models_strat/gen.cas")
check("one row a sheet, its factions together, in the file's order",
      [(r["entry"], r["factions"], r["exists"]) for r in rows]
      == [("gen", ["england", "scotland"], True), ("gen", ["france"], True), ("gen", ["denmark"], False),
          ("gen_old", ["spain"], True)])
check("each as the file really is on disk, the .dds before the empty .tga beside it",
      [r["rel"] for r in rows] == ["models_strat/textures/red.tga.dds", "models_strat/textures/blue.TGA",
                                   "models_strat/textures/gone.tga", "models_strat/textures/blue.TGA"])
check("the far model wears the same", len(stratscene.skins(mod, "data\\models_strat\\gen_far.cas")) == 3)
check("a shadow is not dressed", stratscene.skins(mod, "models_strat/shadow.cas") == [])
check("nor an entry with no texture lines, nor a model of no entry",
      stratscene.skins(mod, "models_strat/plain.cas") == stratscene.skins(mod, "models_strat/castle.cas") == [])
check("the 3D map's table is what it was: a sheet that is nowhere left out",
      stratscene._textures(mod, mod.strat_models.by_name()["gen"], {})
      == {"england": "models_strat/textures/red.tga.dds", "france": "models_strat/textures/blue.TGA",
          "scotland": "models_strat/textures/red.tga.dds"})
bare = root / "mods" / "Bare" / "data"
bare.mkdir(parents=True)
check("a mod with no descr_model_strat.txt has no rows, and no error",
      isinstance(stratscene.skins(Mod(bare.parent), "models_strat/gen.cas"), list))

if _realmod.part("DaC's strat models", DAC):
    print("\n2) the route, on DaC")
    from unittransfer.server import Handler, Registry, _Server  # noqa: E402
    cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
    config.CONFIG_DIR, config.BACKUP_DIR = cfg, cfg / "backups"
    config.SETTINGS_PATH, config.LOG_PATH = cfg / "settings.json", cfg / "transfers.json"
    config.save_settings(med2_root=str(DAC.parents[1]), run_full_cleaner=False)
    Handler.registry = Registry(cfg / "icons")
    httpd = _Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def get(rel):
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}/api/map/model"
                                    f"?mod={DAC.name}&rel={urllib.request.quote(rel)}", timeout=120) as r:
            return json.loads(r.read())

    dale = get("models_strat/dale_general.cas")
    check("dale_general wears dale_general.tga, one sheet for both its factions",
          [(s["rel"].rsplit("/", 1)[-1].lower(), s["factions"]) for s in dale["skins"]]
          == [("dale_general.tga.dds", ["scotland", "slave"])])
    check("  while its .cas still names England's general, as before",
          "late_general_england" in dale["materials"][0]["rel"])
    evil = get("models_strat/evil_ambassador.cas")["skins"]
    check(f"evil_ambassador has a sheet for each faction that has its own ({len(evil)})",
          len(evil) > 3 and len({s["rel"] for s in evil}) == len(evil) and all(s["exists"] for s in evil))
    httpd.shutdown()

    print("\n3) every figure of DaC's")
    dac, bare_figures, wrong = Mod(DAC), [], []
    for e in dac.strat_models.entries:
        worn = set(stratscene._textures(dac, e, {}).values())
        for kind, path in e.files:
            if worn and kind.startswith("model_flexi") and (dac.data / path).is_file():
                got = [s for s in stratscene.skins(dac, path) if s["entry"] == e.name and s["exists"]]
                if not got:
                    bare_figures.append(e.name)
                elif not worn <= {s["rel"] for s in got}:
                    wrong.append(e.name)
    check(f"each has every sheet the 3D map would dress it in {bare_figures[:3]} {wrong[:3]}",
          not bare_figures and not wrong)

shutil.rmtree(root, ignore_errors=True)
print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else f'{len(ok) - sum(ok)} FAILED'}")
sys.exit(0 if all(ok) else 1)
