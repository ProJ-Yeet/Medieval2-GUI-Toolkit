"""Units that look the same (134), and marks applied together (135).

    134  one mesh under two names is one look, across mods; one body with other
         weapons is told by the main sheet; a stand-in soldier model is named;
         ships, engines and different beasts never count
    135  a mark changes nothing in the mod; the plan says what each would do; the
         lot is written as one Log record, and one Undo puts every file back; a
         soldier line only follows to a skeleton the unit's weapons can play

    python -m tests.test_phase134_135
"""
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _minimod as mm, _tmp  # noqa: E402
from unittransfer import config, edit, lookalike as lk, marks, mesh, transfer  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return cond


tmp = Path(_tmp.mkdtemp(prefix="ut_135_"))
config.CONFIG_DIR = tmp / "cfg"
config.BACKUP_DIR = tmp / "cfg" / "backups"
config.SETTINGS_PATH = tmp / "cfg" / "settings.json"
config.LOG_PATH = tmp / "cfg" / "transfers.json"
config.CONFIG_DIR.mkdir()
config._cache_dir = tmp / "cache"
config._cache_dir.mkdir()

print("134: a body, whatever is in its hands")


def model(body=0.0, weapon=0.0, order=(0, 1, 2, 3, 4, 5)):
    """Six vertices: three on the main sheet, three on the attachment sheet."""
    pos = [(0, 0, body), (1, 0, 0), (0, 1, 0), (2, 0, weapon), (3, 0, 0), (2, 1, 0)]
    uv = [(0.1, 0.1), (0.9, 0.1), (0.1, 0.9), (1.1, 0.1), (1.9, 0.1), (1.1, 0.9)]
    at = {v: i for i, v in enumerate(order)}
    m = mesh.MeshFile(source="x", format="mesh")
    m.positions = array("f", [c for v in order for c in pos[v]])
    m.uvs = array("f", [c for v in order for c in uv[v]])
    m.groups = [mesh.MeshGroup("Body", "b", array("H", [at[0], at[1], at[2], at[2], at[1], at[0]])),
                mesh.MeshGroup("primaryactive0", "w", array("H", [at[3], at[4], at[5], at[5], at[4], at[3]]))]
    return m


base = lk.body_print(model())
check("another weapon is the same body", lk.body_print(model(weapon=5.0)) == base)
check("the vertices in another order too", lk.body_print(model(order=(5, 3, 1, 0, 4, 2))) == base)
check("another body is not", lk.body_print(model(body=0.5)) != base)
bare = model()
bare.groups = bare.groups[1:]
check("a model with nothing on the main sheet has none", lk.body_print(bare) == "")

BODIES = {b"SWORD": model(weapon=1.0), b"AXE": model(weapon=2.0), b"OTHER": model(body=3.0)}
real = mesh.read_mesh_bytes


def fake(raw, source, layout=False):
    if raw not in BODIES:
        raise mesh.MeshError("not a model")
    return BODIES[raw]


mesh.read_mesh_bytes = fake
mounts = "".join(f"type             {t}\nclass            elephant\nmodel            {t}\n\n" for t in ("wolf", "troll"))
stand = [mm.unit(f"Extra {i}", "peasants") for i in range(10)]
A = mm.write(tmp / "A", [
    mm.unit("Swordsmen", "swords"), mm.unit("Garrison Swordsmen", "swords_copy"), mm.unit("Axemen", "axes"),
    mm.unit("Others", "others"), mm.unit("Wolf Pack", "swords", category="cavalry", lines="mount            wolf\n"),
    mm.unit("Trolls", "swords", category="cavalry", lines="mount            troll\n"),
    mm.unit("Cog", "swords", category="ship"), mm.unit("Ballista", "swords", category="siege", lines="engine           ballista\n"),
    mm.unit("Lost", "nowhere"), mm.unit("Guards", "peasants")] + stand,
    [mm.entry("swords", texture="unit_models/a/coat.texture"), mm.entry("swords_copy", texture="unit_models/b/coat.texture"),
     mm.entry("axes", texture="unit_models/c/coat.texture"), mm.entry("others"), mm.entry("peasants"), mm.entry("guards")],
    {"descr_mount.txt": mounts, "unit_models/swords.mesh": b"SWORD", "unit_models/swords_copy.mesh": b"SWORD",
     "unit_models/axes.mesh": b"AXE", "unit_models/others.mesh": b"OTHER", "unit_models/peasants.mesh": b"UNREADABLE"})
B = mm.write(tmp / "B", [mm.unit("Foreign Swords", "fs")], [mm.entry("fs", texture="unit_models/z/coat.texture")],
             {"unit_models/fs.mesh": b"SWORD"})
a, b = Mod(tmp / "A"), Mod(tmp / "B")
r = lk.look([a])
units = lambda gs: [sorted(u["unit"] for u in g) for g in gs]                      # noqa: E731
check("one mesh file under two entries is one look",
      ["Garrison Swordsmen", "Swordsmen"] in units(r["same"]))
check("a crew on two different beasts, a ship and an engine are not in it",
      not {"Wolf Pack", "Trolls", "Cog", "Ballista"} & {u for g in units(r["same"]) for u in g})
check("one body under a sheet of the same name, with other weapons",
      units(r["bodies"]) == [["Axemen", "Garrison Swordsmen", "Swordsmen"]])
check("a stand-in soldier model, and the one that was meant",
      [(s["unit"], s["own"], s["shared"]) for s in r["standins"]] == [("Guards", "guards", 11)])
check("a unit with no mesh is counted, not lost", r["unread"] == 1)
r2 = lk.look([a, b])
check("and across mods", ["Foreign Swords", "Garrison Swordsmen", "Swordsmen"] in units(r2["same"]))
mesh.read_mesh_bytes = lambda *_a, **_k: 1 / 0
check("a second look reads no mesh again", units(lk.look([a, b])["bodies"]) == units(r2["bodies"]))
mesh.read_mesh_bytes = real

print("135: marks")
BOW = "9, 1, arrow, 120, 30, missile, missile_mechanical, piercing, none, 25, 1"
UG = "armour_ug_levels 0, 1, 2, 3\narmour_ug_models {}\n"
C = mm.write(tmp / "C", [
    mm.unit("Levy", "l0", lines=UG.format("l0, L1, l2, l2")), mm.unit("Bows", "b0", pri=BOW, lines=UG.format("b0, s1, s1, s1")),
    mm.unit("Shared", "l2"), mm.unit("Goner", "g0"), mm.unit("Plain", "l0"), mm.unit("Other Bows", "b0", pri=BOW)],
    [mm.entry(n) for n in ("l0", "l1", "l2", "g0", "s1")] + [mm.entry("b0", skeleton="MTW2_Bowman")],
    {"text/export_units.txt": b"\xff\xfe" + "{Goner}Goner\r\n{Levy}Levy\r\n".encode("utf-16-le"),
     "export_descr_buildings.txt": "hidden_resources x\n", "unit_models/l1.mesh": b"m", "unit_models/l1_england.texture": b"t"})
c = Mod(tmp / "C")
snap = lambda: {p.relative_to(C).as_posix(): p.read_bytes() for p in C.rglob("*") if p.is_file()}   # noqa: E731
before = snap()
check("one look a level, neighbours in the same model being one",
      [(x["index"], x["model"], x["other"]) for x in marks.levels_of(c.edu.by_type()["Levy"])]
      == [(0, "l0", "l1"), (1, "l1", "l0"), (2, "l2", "l1")])
marks.put(c, "Levy", level=1)
marks.put(c, "Levy", note="  too\n shiny ")
marks.put(c, "Bows", level=0)
marks.put(c, "Goner", delete=True)
marks.put(c, "Plain", note="ask about this one")
check("marking changes nothing in the mod", snap() == before)
marks.put(c, "Shared", delete=True)
marks.put(c, "Shared", delete=False)
check("a mark taken off again is forgotten", sorted(marks.load(c)) == ["Bows", "Goner", "Levy", "Plain"])
check("the marks are this mod's alone", marks.load(a) == {})
try:
    marks.put(c, "Plain", level=1)
    check("a unit with one look has no level to mark", False)
except marks.MarkError:
    check("a unit with one look has no level to mark", True)

opts = marks.options({"remove_assets": True})
p = marks.plan(c, opts)
by = {x["unit"]: x for x in p["rows"]}
check("the plan is per unit", p["jobs"] == 3 and by["Levy"]["note"] == "too shiny" and not by["Plain"]["changes"])
check("a level takes the look before it", "armour_ug_models = l0, l0, l2, l2" in by["Levy"]["changes"])
check("a first level takes the next, and the soldier line stays on the bowman's skeleton",
      any("s1, s1, s1, s1" in x for x in by["Bows"]["changes"]) and any("stays on b0" in x for x in by["Bows"]["changes"]))
check("the entry nothing wears any more goes, with its files", p["entries"] == ["l1"] and p["files"] == 2)
check("planning writes nothing", snap() == before)
try:
    marks.apply(c, opts, "stale")
    check("a plan gone stale is refused", False)
except marks.MarkError:
    check("a plan gone stale is refused", True)
logged = len(config.load_log())
out = marks.apply(c, opts, p["token"])
c = Mod(tmp / "C")
now = c.edu.by_type()
check("the units are as the plan said",
      now["Levy"].armour_ug_models == ["l0", "l0", "l2", "l2"] and now["Bows"].soldier_model == "b0" and "Goner" not in now)
check("the freed models are gone, the shared one is not",
      sorted(c.modeldb.by_name()) == ["b0", "l0", "l2", "s1"] and not (C / "unit_models/l1.mesh").exists())
check("it is one Log entry", len(config.load_log()) == logged + 1 and config.load_log()[-1]["action"] == "marks")
check("what was done is no longer marked, the comments are kept",
      marks.load(c) == {"Levy": {"note": "too shiny"}, "Plain": {"note": "ask about this one"}})
transfer.undo(out["id"])
check("one Undo puts every file back", snap() == before)

c = Mod(tmp / "C")
marks.put(c, "Levy", level=1)
marks.put(c, "Levy", level=2)
u = c.edu.by_type()["Levy"]
check("marks in a row chain to the first look",
      "l0, l0, l0, l0" in marks.level_block(c, u, marks.load(c)["Levy"]["levels"])[0])
moved = Path(C / "export_descr_unit.txt")
moved.write_bytes(moved.read_bytes().replace(b"l0, L1, l2, l2", b"l0, l2, l2, l2"))
c = Mod(tmp / "C")
row = next(x for x in marks.plan(c, opts)["rows"] if x["unit"] == "Levy")
check("a mark whose level has changed since is said, not guessed", not row["changes"] and len(row["warnings"]) == 2)

print("the skeleton check in the Unit Editor")
req = lambda v: edit.EditRequest(unit="Bows", field_overrides={"soldier": v})        # noqa: E731
w = edit.plan_edit(c, req("l0, 60, 0, 1")).warnings
check("a bowman's line on a swordsman's model is warned about", any("only played by melee units" in x for x in w))
check("the men alone are not", not any("animate" in x for x in edit.plan_edit(c, req("b0, 40, 0, 1")).warnings))

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
