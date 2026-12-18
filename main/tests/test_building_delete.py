"""Deleting a whole building line, and the refusal while anything names it.

Asked for on the Discord suggestions forum (2026-12-10, "Building suggestions").
It used to be refused outright, because a line is named from outside its own
block: settlements in descr_strat.txt, another line's ``convert_to`` or
``building_present`` clause, guilds, the campaign script. Now those places are
looked for, and the delete goes ahead only when there are none. Pinned here:

  * a line nothing else names is taken out, and only it: the other line, the
    rest of the file and its bytes stay as they were
  * a level named in descr_strat.txt refuses the delete and says where
  * another line's ``convert_to`` and a ``building_present`` clause refuse it too
  * a mention inside a comment does not
  * the apply goes through the log, and Undo puts the file back byte for byte

    python -m tests.test_building_delete
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import buildings, config
from unittransfer.mod import Mod
from unittransfer.transfer import undo

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"


def block(name, levels, extra=""):
    body = "".join(f"""\t\t{lv} city requires factions {{ england, }}{extra}
\t\t{{
\t\t\tcapability
\t\t\t{{
\t\t\t}}
\t\t\tconstruction  1
\t\t\tcost  400
\t\t}}
""" for lv in levels)
    return (f"building {name}\r\n{{\r\n\tlevels {' '.join(levels)}\r\n\t{{\r\n"
            + body.replace("\n", "\r\n") + "\t}\r\n\tplugins\r\n\t{\r\n\t}\r\n}\r\n\r\n")


def make_mod(edb, strat=""):
    root = Path(_tmp.mkdtemp(prefix="ut_bdel_"))
    data = root / "data"
    data.mkdir(parents=True)
    (data / "export_descr_unit.txt").write_text("", encoding="latin-1")
    (data / "export_descr_buildings.txt").write_bytes(edb.encode("latin-1"))
    if strat:
        p = data / "world" / "maps" / "campaign" / "imperial_campaign" / "descr_strat.txt"
        p.parent.mkdir(parents=True)
        p.write_text(strat, encoding="latin-1")
    return Mod(root)


HEAD = "hidden_resources river\r\n\r\n"
EDB = HEAD + block("barracks", ["town_watch", "militia_barracks"]) \
    + block("zz_forge", ["zz_forge_1", "zz_forge_2"])

print("\n1) a line nothing names goes, and only it")
mod = make_mod(EDB, "; a comment naming zz_forge_1 does not count\n"
                    "\tbuilding\n\t{\n\t\ttype barracks town_watch\n\t}\n")
p = buildings.plan_edit(mod, {"mod": "x", "delete_line": "zz_forge"})
check("planned without errors", not p.errors and p.edb_text)
check("the change names the line and its levels",
      any("zz_forge_1, zz_forge_2" in c for c in p.changes))
before = mod.edb_path.read_bytes()
rec = buildings.apply_edit(p)
check("the block is gone and the rest is the file as it was, byte for byte",
      mod.edb_path.read_bytes()
      == (HEAD + block("barracks", ["town_watch", "militia_barracks"])).encode("latin-1"))
undo(rec["id"])
check("Undo puts the file back byte for byte", mod.edb_path.read_bytes() == before)

print("\n2) refused while something names it")
p = buildings.plan_edit(make_mod(EDB, "\tbuilding\n\t{\n\t\ttype barracks town_watch\n\t}\n"),
                        {"mod": "x", "delete_line": "barracks"})
check("a level built in descr_strat.txt refuses it", p.errors and not p.edb_text)
check("…and says where",
      any(w.startswith("world/maps/campaign/imperial_campaign/descr_strat.txt:3:")
          for w in p.warnings))

edb = HEAD + block("barracks", ["town_watch"]) \
    + block("zz_forge", ["zz_forge_1"], " and building_present_min_level barracks town_watch")
p = buildings.plan_edit(make_mod(edb), {"mod": "x", "delete_line": "barracks"})
check("another line's building_present clause refuses it",
      p.errors and any("export_descr_buildings.txt:" in w for w in p.warnings))

edb = HEAD + block("barracks", ["town_watch"]) + block("zz_forge", ["zz_forge_1"]).replace(
    "\tlevels", "\tconvert_to barracks\r\n\tlevels")
p = buildings.plan_edit(make_mod(edb), {"mod": "x", "delete_line": "barracks"})
check("another line's convert_to refuses it", bool(p.errors))

p = buildings.plan_edit(make_mod(EDB), {"mod": "x", "delete_line": "nope"})
check("a line that is not there is refused", bool(p.errors))

print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
