"""Rome 8: the campaign screens on Rome: Total War and Barbarian Invasion.

The first part needs no game: a Rome of a few lines written here. The rest copies the
installed game's files into a temp Rome, and in a mod folder that ships none of them
makes one edit on each screen, saves it and undoes it. The install is only read.
"""
import difflib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp
from unittransfer import (ancillaries, buildings, campmap, campstrat, characters, config,
                          factions, factionsites, mercpools, minorfiles, rawtext, rome,
                          sidefiles, stratedit, strings, stringsbin, traits, transfer, walls)
from unittransfer.mod import Mod

ok = []
def check(label, cond, why=""):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}" + (f"  {why}" if why and not cond else ""))


tmp = Path(_tmp.mkdtemp(prefix="ut_rome8_"))
config.CONFIG_DIR, config.BACKUP_DIR = tmp / "cfg", tmp / "cfg" / "backups"
config.SETTINGS_PATH, config.LOG_PATH = tmp / "cfg" / "settings.json", tmp / "cfg" / "transfers.json"

print("Rome's own lines")
EDB = """building barracks
{
    levels muster militia
    {
        muster requires factions { roman, }
        {
            capability
            {
                recruit "roman hastati"  1  requires factions { roman, }
            }
            construction  1
            cost  400
            settlement_min town
            upgrades
            {
            }
        }
    }
    plugins
    {
    }
}
"""
pool = buildings.parse_text(EDB).buildings[0].blocks[0].recruits
check("a recruit line is a unit and its experience",
      [(p.unit, p.experience, p.once, p.maximum) for p in pool] == [("roman hastati", "1", True, "")])
check("and is written as one", pool[0].to_args() == '"roman hastati"  1')

REG = "A\n\tTown\n\tromans\n\tRebels\n\t1 2 3\n\tnone\n\t5\n\t4\n"
bi = REG + "\tpagan 90 christianity 10\n"
rec = campmap.parse_regions(bi).records[0]
check("Barbarian Invasion's religions line has no braces",
      rec.religions == {"pagan": 90, "christianity": 10} and not rec.problems and rec.farming == 4)
new = campmap.render_block(bi, {"religions": {"pagan": 80, "christianity": 20}})
check("and is written back without them", "\tpagan 80 christianity 20" in new and "{" not in new, new)

strat = campstrat.parse_strat(
    "faction\tromans, balanced smith\nsuperfaction senate\ncore_attitudes\tromans, 100 gauls\n"
    "region A\nroad_level 0\nfarming_level 1\n")
check("superfaction, core_attitudes and road_level are read",
      not [p for n in strat.nodes for p in n.problems])
merc = mercpools.parse_text("pool P\n\tregions\tA B\n")
check("a tab after regions", merc.pools[0].regions == ["A", "B"] and not merc.warnings)
cul = minorfiles.parse_cultures("culture roman\n{\ntown\n{\n\tnormal a.cas, p\n\twall b.cas, q\n}\n}\n")
check("a culture level's walls", not cul.warnings, str(cul.warnings))
body = "{A}one\r\n{B}two\r\nmore\r\n{C}three\r\n"
check("a tag is taken out of a text file with the lines below it",
      stringsbin.upsert_txt(body, {}, ["B"]) == "{A}one\r\n{C}three\r\n")

fake = tmp / "Fake Rome"
(fake / "data").mkdir(parents=True)
(fake / "RomeTW.exe").write_bytes(b"")
(fake / "data" / "export_descr_ancillaries.txt").write_text(
    "Ancillary a\n    Description a_desc\n    EffectsDescription a_eff\n", encoding="latin-1")
(fake / "mine" / "data").mkdir(parents=True)
mine = Mod(fake / "mine")
check("what the game's own file is told is not said of a mod of it",
      not ancillaries.overview(mine)["finding_list"], str(ancillaries.overview(mine)["finding_list"]))
shutil.copy(fake / "data" / "export_descr_ancillaries.txt", mine.eda_path)
with open(mine.eda_path, "a", encoding="latin-1") as fh:
    fh.write("\nAncillary b\n    ExcludedAncillaries nobody\n    Description a_desc\n"
             "    EffectsDescription a_eff\n")
said = [f["kind"] for f in ancillaries.overview(mine)["finding_list"]]
check("and what is new is", said == ["unknown-excluded"], str(said))

# ---------------------------------------------------------------------------
installed = next((p for p in sorted(_realmod.GAME_FOUND.parent.glob("Rome Total War*")) if rome.folders(p)), None) \
    if _realmod.GAME_FOUND else None
if installed is None:
    print("SKIPPED part: Rome's own files - no Rome: Total War beside Medieval II")
    print(f"\n{sum(ok)}/{len(ok)}")
    sys.exit(0 if all(ok) else 1)

game = tmp / "Rome Total War"
(game / "data").mkdir(parents=True)
(game / "RomeTW.exe").write_bytes(b"")
for f in (installed / "data").glob("*.txt"):
    shutil.copy(f, game / "data" / f.name)
for d in ("text", "world/maps/base", "world/maps/campaign/imperial_campaign"):
    shutil.copytree(installed / "data" / d, game / "data" / d)
(game / "mine" / "data").mkdir(parents=True)
mod = Mod(game / "mine")


def one_edit(label, rel, make_plan, apply, lines=1, encoding="latin-1"):
    """Plan, save and undo one edit of a file the mod does not ship."""
    source, target = game / "data" / rel, mod.data / rel
    plan = make_plan()
    if plan.errors:
        return check(label, False, str(plan.errors))
    made = apply(plan)
    was = source.read_bytes().decode(encoding).splitlines()
    now = target.read_bytes().decode(encoding).splitlines() if target.exists() else []
    moved = [ln for ln in difflib.ndiff(was, now) if ln[:1] in "+-"]
    check(f"{label}: the mod gets the whole file, one edit different",
          now and len(moved) == 2 * lines and source.read_bytes() == (installed / "data" / rel).read_bytes(),
          str(moved[:6]))
    ids = made.get("id") or made["record"]["id"]
    transfer.undo(ids)
    check(f"{label}: Undo takes it away again", not target.exists())
    mod.drop_caches()


edb = mod.edb
blk = edb.buildings[0].blocks[0]
cap = next(c for c in blk.capabilities if c.keyword == "recruit")
one_edit("Buildings", "export_descr_buildings.txt", lambda: buildings.plan_edit(mod, {
    "line": edb.buildings[0].name, "levels": [{"name": blk.name, "capabilities": [{
        "line": cap.line, "keyword": "recruit", "args": cap.args[:-1].rstrip() + "  3",
        "requires": cap.requires}]}]}), buildings.apply_edit)

t = traits.overview(mod)["traits"][0]["name"]
text = traits.detail(mod, t)["text"]
one_edit("Traits", "export_descr_character_traits.txt", lambda: traits.plan(mod, {
    "trait": t, "write_loc": False, "raw_block": text.replace("Threshold ", "Threshold 1", 1)}), traits.apply)

a = ancillaries.overview(mod)["ancillaries"][0]["name"]
text = ancillaries.detail(mod, a)["text"]
one_edit("Ancillaries", "export_descr_ancillaries.txt", lambda: ancillaries.plan(mod, {
    "ancillary": a, "write_loc": False, "raw_block": text.replace("Image ", "Image x", 1)}), ancillaries.apply)

one_edit("Factions", "descr_sm_factions.txt", lambda: factions.plan(mod, {
    "faction": "romans_julii", "write_loc": False, "edits": {"triumph_value": "6"}}), factions.apply)
tag = "ROMANS_JULII"
check("a Rome faction's name is in expanded_bi.txt", factions.loc_rel(mod) == "text/expanded_bi.txt"
      and tag in factions.loc(mod))
one_edit("a faction's name", "text/expanded_bi.txt", lambda: factions.plan(mod, {
    "faction": "romans_julii", "loc": {tag: "The Julii"}}), factions.apply, encoding="utf-16")

rebel = minorfiles.overview(mod, "rebels")["records"][0]["name"]
one_edit("Rebels", "descr_rebel_factions.txt", lambda: minorfiles.plan(mod, {
    "tab": "rebels", "name": rebel, "write_loc": False, "edits": {"chance": "77"}}), minorfiles.apply)
one_edit("Resources", "descr_sm_resources.txt", lambda: minorfiles.plan(mod, {
    "tab": "resources", "name": "gold", "write_loc": False, "edits": {"trade_value": "16"}}), minorfiles.apply)
one_edit("Cultures", "descr_cultures.txt", lambda: minorfiles.plan(mod, {
    "tab": "cultures", "name": "roman", "edits": {"fort_cost": "501"}}), minorfiles.apply)
block = minorfiles.detail(mod, "names", "romans_julii")["text"]
one_edit("Character names", "descr_names.txt", lambda: minorfiles.plan(mod, {
    "tab": "names", "name": "romans_julii", "raw_block": block.replace("Appius", "Appiusx", 1)
    if "Appius" in block else block.replace("\tcharacters", "\tcharacters\n\t\tZeno", 1)}),
    minorfiles.apply)

files = strings.overview(mod)["files"]
check("the Strings screen lists Rome's text files",
      {"export_units.txt", "names.txt", "strat.txt"} <= {f["name"] for f in files}
      and all(f["plain"] and f["entries"] for f in files))
row = strings.entries(mod, "text/strat.txt")["rows"][0]
one_edit("Strings", "text/strat.txt", lambda: strings.plan(mod, {
    "file": "text/strat.txt", "edits": [{"id": row["id"], "value": row["value"] + " x"}]}),
    strings.apply, encoding="utf-16")

view = characters.overview(mod)
line, value = next((r["line"], r["value"]) for r in view["types"][0]["head"] if r["key"] == "wage_base")
one_edit("Characters", "descr_character.txt", lambda: characters.plan(mod, {
    "sig": view["sig"], "values": {str(line): str(int(value) + 1)}}), characters.apply)
lbc = factionsites.overview(mod)["lbc"][0]
shares = [[m["model"], m["share"]] for m in lbc["models"]]
shares[0][1], shares[1][1] = str(int(shares[0][1]) + 1), str(int(shares[1][1]) - 1)
one_edit("Populace", "descr_lbc_db.txt", lambda: factionsites.plan(mod, {
    "lbc": {lbc["faction"]: shares}}), factionsites.apply, lines=2)
side = sidefiles.overview(mod)
animal = side["animals"][0]
key = "mass"
one_edit("Animals", "descr_animals.txt", lambda: sidefiles.plan(mod, {
    "sigs": side["sigs"], "animals": {"edit": {animal["name"]: {
        key: "1.5"}}}}), sidefiles.apply)
read = rawtext.read(mod, "descr_walls.txt")
one_edit("Raw text", "descr_walls.txt", lambda: rawtext.plan(mod, {
    "rel": "descr_walls.txt", "sig": read["sig"], "text": read["text"] + "; mine\n"}), rawtext.apply, lines=0.5)

cm = campmap.CampaignMap(mod)
check("the map is read where the game reads it", len(cm.regions.records) > 90 and campmap.view(cm, "mine")["regions"])
region = cm.regions.records[0]
one_edit("Region", "world/maps/base/descr_regions.txt", lambda: campmap.plan_region(mod, {
    "region": region.name, "edits": {"farming": region.farming + 1}}), campmap.apply_region)

from unittransfer.registry import mapquery
facts = mapquery.Facts(mod, campmap.CampaignMap(mod), "imperial_campaign")
one_edit("Settlement", "world/maps/campaign/imperial_campaign/descr_strat.txt",
         lambda: stratedit.plan_settlement(mod, facts, {"region": "Etruria", "edits": {"population": 4100}}),
         stratedit.apply_settlement)

# a file the mod does ship comes back to the byte
shutil.copy(game / "data" / "descr_sm_resources.txt", mod.data / "descr_sm_resources.txt")
before = (mod.data / "descr_sm_resources.txt").read_bytes()
made = minorfiles.apply(minorfiles.plan(mod, {"tab": "resources", "name": "gold", "write_loc": False,
                                              "edits": {"trade_value": "16"}}))
transfer.undo(made["record"]["id"])
check("a file the mod ships is put back byte for byte",
      (mod.data / "descr_sm_resources.txt").read_bytes() == before)

print("the game's own files: nothing to say about them")
for who, m in (("Rome", Mod(installed)), ("Barbarian Invasion", Mod(installed / "bi"))):
    found = {"traits": traits.overview(m)["finding_list"],
             "ancillaries": ancillaries.overview(m)["finding_list"],
             "factions": factions.overview(m)["finding_list"],
             "characters": characters.overview(m)["findings"], "walls": walls.overview(m)["findings"],
             "side files": sidefiles.overview(m)["findings"],
             "populace": factionsites.overview(m)["findings"],
             "buildings": buildings.checks(m)["tree"]["findings"] + buildings.checks(m)["lines"]}
    for tab in ("rebels", "resources", "cultures", "names"):
        o = minorfiles.overview(m, tab)
        found[tab] = o.get("finding_list", []) + o.get("warnings", [])
    bad = {k: v[:2] for k, v in found.items() if v}
    check(f"{who}: no findings", not bad, str(bad)[:400])
    edb = m.edb
    check(f"{who}: every building, level and recruit line",
          len(edb.buildings) > 30 and not edb.warnings
          and sum(len(b.recruits) for l in edb.buildings for b in l.blocks) > 400)
    sf = campstrat.read_strat(m, "")
    odd = [p for n in sf.nodes for p in n.problems]
    check(f"{who}: its campaign reads whole", sf.nodes and not odd, str(odd[:3]))
    check(f"{who}: its mercenary pools", not mercpools.read(m, campstrat.campaign_for(m))[0].warnings)

print(f"\n{sum(ok)}/{len(ok)}")
sys.exit(0 if all(ok) else 1)
