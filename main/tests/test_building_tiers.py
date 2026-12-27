"""One tier added to a building line or taken out of it, the line's own name, and
the capabilities the game prints without doing anything.

All three from the Discord suggestions forum, 2026-12-27. Pinned here:

  * a tier copied from another has its requirements, recruits, comments, texts
    (each culture's and faction's) and pictures, and the chain runs through it
  * the levels line, the order of the blocks and the numbers another line's
    ``convert_to`` gives stay in step, both ways
  * nothing outside the edit changes, and Undo puts every file back
  * a tier something else names is not removed; a word that only looks like its
    name does not stop it
  * a line's name is one key, written alone; a line without one is reported
  * what the game prints for construction bonuses is read from the mod's text

    python -m tests.test_building_tiers
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import buildings, config, stringsbin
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

EDB = """hidden_resources river

building lodge_line
{
\tconvert_to castle_lodge
\tlevels lodge master_lodge grand_lodge ; the masons
\t{
\t\tlodge city requires factions { england, }
\t\t{
\t\t\tcapability
\t\t\t{
\t\t\t\trecruit_pool "Peasants"  1   0.5   2  0  requires factions { england, }\t\t;ok old=2
\t\t\t\tconstruction_cost_bonus_stone bonus 10
\t\t\t\ttaxable_income_bonus bonus 10
\t\t\t}
\t\t\tconvert_to 0
\t\t\tcost  400
\t\t\tupgrades
\t\t\t{
\t\t\t\tmaster_lodge
\t\t\t}
\t\t}
\t\tmaster_lodge city requires factions { england, }
\t\t{
\t\t\tcapability
\t\t\t{
\t\t\t\tconstruction_time_bonus_other bonus 12
\t\t\t\tpopulation_loyalty_bonus bonus 1
\t\t\t}
\t\t\tcost  800
\t\t\tupgrades
\t\t\t{
\t\t\t\tgrand_lodge requires event_counter open 1
\t\t\t}
\t\t}
\t\tgrand_lodge city requires factions { england, }
\t\t{
\t\t\tcapability
\t\t\t{
\t\t\t}
\t\t\tcost  1600
\t\t}
\t}
\tplugins
\t{
\t}
}

building castle_lodge
{
\tconvert_to lodge_line
\tlevels c_lodge c_master
\t{
\t\tc_lodge castle requires factions { england, }
\t\t{
\t\t\tconvert_to 0
\t\t\tcapability
\t\t\t{
\t\t\t}
\t\t}
\t\tc_master castle requires factions { england, }
\t\t{
\t\t\tconvert_to 2
\t\t\tcapability
\t\t\t{
\t\t\t}
\t\t}
\t}
\tplugins
\t{
\t}
}
"""
LOC = ("\u00ac----\n{lodge}Lodge\n{lodge_desc}A lodge.\n{lodge_desc_short}Short.\n"
       "{lodge_northern_european}Mason's Lodge\n{lodge_northern_european_desc}Northern.\n"
       "{lodge_northern_european_desc_short}N.\n"
       "{lodge_england}English Lodge\n{lodge_england_desc}English.\n{lodge_england_desc_short}E.\n"
       "{master_lodge}Master\n{master_lodge_desc}M\n{master_lodge_desc_short}m\n"
       "{lodge_line_name}Masons\n")
SMF = "faction\t\tengland\nculture\t\tnorthern_european\n"
CULT = "culture northern_european\n{\n}\n"
ART = "ui/northern_european/buildings"


def make_mod(edb=EDB, extra=None, loc=LOC):
    root = Path(_tmp.mkdtemp(prefix="ut_btier_"))
    files = {"export_descr_unit.txt": "", "export_descr_buildings.txt": edb,
             "descr_sm_factions.txt": SMF, "descr_cultures.txt": CULT, **(extra or {})}
    for rel, text in files.items():
        p = root / "data" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="latin-1")
    (root / "data" / "text").mkdir(exist_ok=True)
    (root / "data" / "text" / "export_buildings.txt").write_text(loc, encoding="utf-16")
    for rel, blob in {f"{ART}/#northern_european_lodge.tga": b"small",
                      f"{ART}/#northern_european_lodge_constructed.tga": b"large",
                      f"{ART}/construction/#northern_european_lodge.tga": b"built"}.items():
        p = root / "data" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(blob)
    return Mod(root)


def shot(mod):
    return {p.relative_to(mod.data).as_posix(): p.read_bytes()
            for p in mod.data.rglob("*") if p.is_file()}


def add(mod, **spec):
    return buildings.plan_edit(mod, {"mod": "x", "line": "lodge_line", "add_level": spec})


print("\n1) a tier copied into the middle")
mod = make_mod()
before = shot(mod)
p = add(mod, name="lodge_2", label="Elite Lodge", copy="lodge", after="lodge", link=True)
check("planned without errors", not p.errors)
rec = buildings.apply_edit(p)
bl = mod.edb.get("lodge_line")
new = bl.level("lodge_2")
check("it stands after its source, on the levels line and in the file",
      bl.levels == ["lodge", "lodge_2", "master_lodge", "grand_lodge"]
      and [b.name for b in bl.blocks] == bl.levels)
check("the levels line keeps its comment", "; the masons" in mod.edb.lines[bl.levels_line])
check("the chain runs through it",
      bl.level("lodge").upgrades == ["lodge_2"] and new.upgrades == ["master_lodge"])
check("the recruit line came whole, spacing and comment too",
      sum('"Peasants"  1   0.5   2  0  requires factions { england, }\t\t;ok old=2' in ln
          for ln in mod.edb.lines) == 2)
check("cost and requirements are the source's",
      new.scalars["cost"] == "400" and new.settlement == "city" and "england" in new.requires)
twin = mod.edb.get("castle_lodge")
check("the castle twin's numbers behind it moved, the one before it did not",
      [b.scalars["convert_to"] for b in twin.blocks] == ["0", "3"])
loc = mod.building_loc
check("every culture's and faction's text came, under the new name",
      [(loc.get(k).name, loc.get(k).descr) for k in
       ("lodge_2", "lodge_2_northern_european", "lodge_2_england")]
      == [("Elite Lodge", "A lodge."), ("Elite Lodge", "Northern."), ("Elite Lodge", "English.")])
check("the three pictures came",
      [(mod.data / ART / n).read_bytes() for n in
       ("#northern_european_lodge_2.tga", "#northern_european_lodge_2_constructed.tga",
        "construction/#northern_european_lodge_2.tga")] == [b"small", b"large", b"built"])
check("saves made before are spoken of", any("saved campaign" in w for w in p.warnings))
undo(rec["id"])
check("Undo puts every file back, and takes the pictures away", shot(mod) == before)

print("\n2) other places, and an empty tier")
mod = make_mod()
p = add(mod, name="lodge_top", copy="lodge", after="grand_lodge", link=True)
bl = buildings.parse_text(p.edb_text).get("lodge_line")
check("on top: the last tier gets an upgrades block of its own",
      bl.levels[-1] == "lodge_top" and bl.level("grand_lodge").upgrades == ["lodge_top"]
      and bl.level("lodge_top").upgrades == [])
check("nothing behind it, so no number moves and no save is spoken of",
      not any("convert_to" in c for c in p.changes) and not any("saved" in w for w in p.warnings))
p = add(mod, name="hut", label="Hut", copy="", after="", link=True)
bl = buildings.parse_text(p.edb_text).get("lodge_line")
check("empty and first: it upgrades into the old first tier",
      bl.levels[0] == bl.blocks[0].name == "hut" and bl.level("hut").upgrades == ["lodge"]
      and not bl.level("hut").capabilities and "england" in bl.level("hut").requires)
check("it has all three texts and a drawn card",
      all("{hut" + k + "}" in p.loc_text for k in ("", "_desc", "_desc_short"))
      and any("hut" in rel for rel, _ in p.drawn))
p = add(mod, name="branch", copy="lodge", after="master_lodge", link=False)
bl = buildings.parse_text(p.edb_text).get("lodge_line")
check("without the link the chain is left alone",
      bl.level("master_lodge").upgrades == ["grand_lodge requires event_counter open 1"]
      and bl.level("branch").upgrades == [])
for bad, why in (("c_lodge", "a level of another line"), ("no good", "a space"),
                 ("lodge_line", "a line's name"), ("", "no name")):
    check(f"refused: {why}", add(mod, name=bad, copy="lodge", after="lodge").errors)
check("refused: a source that is not there", add(mod, name="x1", copy="nope", after="lodge").errors)

print("\n3) a tier taken out")
rm = lambda m, n: buildings.plan_edit(m, {"mod": "x", "line": "lodge_line", "remove_level": n})
mod = make_mod(extra={"descr_sounds.txt": "master_lodge ambience\n"})
before = shot(mod)
p = rm(mod, "master_lodge")
check("a mention that is not about buildings does not stop it", not p.errors)
rec = buildings.apply_edit(p)
bl = mod.edb.get("lodge_line")
check("the tier before upgrades into what it did, clause and all",
      bl.levels == ["lodge", "grand_lodge"]
      and bl.level("lodge").upgrades == ["grand_lodge requires event_counter open 1"])
check("the twin's number behind it moved back",
      [b.scalars["convert_to"] for b in mod.edb.get("castle_lodge").blocks] == ["0", "1"])
undo(rec["id"])
check("Undo puts every file back", shot(mod) == before)
strat = "world/maps/campaign/imperial_campaign/descr_strat.txt"
p = rm(make_mod(extra={strat: "\tbuilding\n\t{\n\t\ttype lodge_line lodge\n\t}\n"}), "lodge")
check("refused while the campaign start builds it, and says where",
      p.errors and not p.edb_text and p.warnings[0].startswith(strat + ":3:"))
p = rm(make_mod(extra={"export_descr_ancillaries.txt": "and SettlementBuildingExists >= lodge\n"}), "lodge")
check("refused while a trigger tests it", bool(p.errors))
mod = make_mod()
for n in ("lodge", "master_lodge"):
    buildings.apply_edit(rm(mod, n))
check("the last tier stays", rm(mod, "grand_lodge").errors and mod.edb.get("lodge_line").levels == ["grand_lodge"])

print("\n4) the line's own name")
mod = make_mod()
name = lambda m, line, t: buildings.plan_edit(m, {"mod": "x", "line": line, "levels": [], "line_label": t})
p = name(mod, "lodge_line", "Mason's Quarters")
check("one key, and nothing else in either file",
      not p.edb_text and p.loc_text.replace("Mason's Quarters", "Masons").split()
      == LOC.split())
check("the same name, or none, writes nothing",
      not name(mod, "lodge_line", "Masons").loc_text and not name(mod, "lodge_line", " ").loc_text)
found = [f for f in buildings.checks(mod)["tree"]["findings"] if f["code"] == "tree.no_title"]
check("the line without a name is reported, and only that one",
      [f["building"] for f in found] == ["castle_lodge"] and "{castle_lodge_name}" in found[0]["message"])
buildings.apply_edit(name(mod, "castle_lodge", "Castle Masons"))
check("naming it settles that",
      buildings.detail(mod, "castle_lodge")["title"] == "Castle Masons"
      and not [f for f in buildings.checks(mod)["tree"]["findings"] if f["code"] == "tree.no_title"])

print("\n5) the lines the game prints")
TXT = ("{SMT_CAPABILITY_TAXABLE_INCOME_BONUS}Building costs reduced by\n"
       "{SMT_CAPABILITY_POPULATION_LOYALTY_BONUS}Public order bonus:\n")
mod = make_mod(extra={"text/strat.txt": TXT})
cost, time = buildings.overview(mod)["shown_caps"]
check("the mod's own wording is read",
      (cost["label"], time["label"]) == ("Building costs reduced by", "Public order bonus:"))
check("used only where a level pairs them at the same figure", cost["used"] and not time["used"])
mod = make_mod()
stringsbin.write(mod.data / "text/strat.txt.strings.bin",
                 stringsbin.StringsBin(style=stringsbin.UNTAGGED, values=["Tax income bonus:"]))
check("a compiled strat.txt without key names gives no wording, and the screen still opens",
      [p["label"] for p in buildings.overview(mod)["shown_caps"]] == ["", ""])

print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
