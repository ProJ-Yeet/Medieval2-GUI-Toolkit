"""A file the mod does not have is taken from the game by itself, wherever it is: loose
in the game's data/ or in its archives. Nobody is told to unpack anything (2026-12-25).

    python -m tests.test_packed_first
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests import _minimod, _pack                                 # noqa: E402
from tests._tmp import mkdtemp                                    # noqa: E402
from unittransfer import (casanim, climatenew, config, factionaudit, factionclone, factions, gamepack, guilds,   # noqa: E402
                          mapquery, mapterrain, mapvocab, namekeys, renames, transfer)
from unittransfer.mod import Mod                                  # noqa: E402

tmp = Path(mkdtemp(prefix="ut_packed_"))
config.SETTINGS_PATH, config.LOG_PATH, config.BACKUP_DIR = tmp / "s.json", tmp / "log.json", tmp / "backups"
gamepack.RECHECK_SECONDS = 0
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


ROSTER = "".join(f"""faction\t\t\t\t\t{s}
culture\t\t\t\t\tsouthern_european
religion\t\t\t\tcatholic
symbol\t\t\t\t\tmodels_strat/symbol_{s}.CAS
rebel_symbol\t\t\t\tmodels_strat/symbol_rebels.CAS
primary_colour\t\t\t\tred 21, green 51, blue 16
secondary_colour\t\t\tred 21, green 91, blue 45
loading_logo\t\t\t\tloading_screen/symbols/symbol128_{s}.tga
standard_index\t\t\t\t12
logo_index\t\t\t\tFACTION_LOGO_{s.upper()}
small_logo_index\t\t\tSMALL_FACTION_LOGO_{s.upper()}
triumph_value\t\t\t\t5
custom_battle_availability\t\tyes
can_sap\t\t\t\t\tno
prefers_naval_invasions\t\t\tno
can_have_princess\t\t\tyes
has_family_tree\t\t\t\tyes

""" for s in ("milan", "sicily"))
PIC = f"ui/faction_symbols/milan.tga"
GAME = {
    "descr_sm_factions.txt": ROSTER,
    "descr_names.txt": "faction: milan\n\n\tcharacters\n\t\tAldo\n\n\tsurnames\n\n\twomen\n\t\tBianca\n",
    "descr_climates.txt": "climates\n{\n\talpine\n}\n\nclimate alpine\n{\n\tcolour\t100 100 100\n\theat\t1\n}\n",
    "descr_aerial_map_ground_types.txt": "climate alpine\n{\n\tfertile_low\tgrass.tga\n}\n",
    "terrain/aerial_map/ground_types/grass.tga": "a picture",
    "ui/resources/resource_amber.tga": "a picture",
    "export_descr_buildings.txt": "building guild_masons_guild\n{\n    levels masons_guild\n    {\n        masons_guild requires factions { all, }\n"
                                  "        {\n            capability\n            {\n            }\n            material wooden\n"
                                  "            construction 1\n            cost 10\n            settlement_min town\n            upgrades\n"
                                  "            {\n            }\n        }\n    }\n    plugins\n    {\n    }\n}\n",
}
GAME.update({t.format(f="milan"): "a picture" for _label, t in factions.PICTURE_DIRS[:1]})


def build(name, loose):
    """A game with one plain mod in it; ``loose``: the game was unpacked."""
    game = tmp / name
    mod = game / "mods" / "Plain"
    _minimod.write(mod, [_minimod.unit("Spearmen")], [_minimod.entry("swords")])
    if loose:
        for rel, text in GAME.items():
            (game / "data" / rel).parent.mkdir(parents=True, exist_ok=True)
            (game / "data" / rel).write_text(text, encoding="latin-1")
    else:
        (game / "packs").mkdir()
        _pack.write_pack(game / "packs" / "data_0.pack", {f"data/{r}": t.encode("latin-1") for r, t in GAME.items()})
    return Mod(mod)


for name, loose in (("packed", False), ("unpacked", True)):
    print(f"== the game's files {'unpacked in its data/' if loose else 'only in its archives'} ==")
    mod = build(name, loose)
    data = Path(mod.data)
    seen = factions.overview(mod)
    check("the Factions screen lists the game's factions", not seen.get("error")
          and {f["name"].split(",")[0] for f in seen["factions"]} == {"milan", "sicily"})
    check("with the pictures they have", [p["rel"] for p in factions.pictures(mod, "milan")]
          == [factions.PICTURE_DIRS[0][1].format(f="milan")])
    check("the audit reads them too", {f["slot"] for f in factionaudit.audit(mod)["factions"]} >= {"milan", "sicily"})
    check("a name's pool is there to add to", "Aldo" in namekeys.read_pool(mod)[1])
    check("the guild editor knows the buildings", guilds.building_names(mod) == {"guild_masons_guild"})
    check("the climates and their ground textures are known", [c["code"] for c in mapvocab.climates(mod)][:1] == ["alpine"]
          and mapterrain.read_vocabulary(mod).present and mapterrain.texture_path(mod, "grass.tga").is_file())
    check("a resource has its picture", mapquery._resource_art(mod, "amber") == "ui/resources/resource_amber.tga")
    check("and reading put nothing into the mod", not (data / "descr_sm_factions.txt").exists()
          and not (data / "ui").exists() and not (data / "terrain").exists())

    p = factions.plan(mod, {"faction": "milan", "edits": {"triumph_value": "9"}})
    check("a change to a faction is planned on the whole list", not p.errors and p.text.count("faction\t\t\t\t\t") == 2)
    factions.apply(p)
    own = (data / "descr_sm_factions.txt").read_text(encoding="latin-1")
    check("saving it gives the mod its own list, all of it",
          own.replace("\r\n", "\n") == ROSTER.replace("triumph_value\t\t\t\t5", "triumph_value\t\t\t\t9", 1))
    check("which is what is read from then on", factions.path_for(Mod(mod.root)) == data / "descr_sm_factions.txt")
    transfer.undo(config.load_log()[-1]["id"])
    check("and Undo takes it away again", not (data / "descr_sm_factions.txt").exists())
    print()

print("== a faction copied and renamed in a mod whose pictures and lists are the game's ==")
ART = ("menu/symbols/fe_buttons_24/symbol24_milan.tga", "ui/faction_symbols/milan.tga", "ui/captain banners/captain_card_milan.tga",
       "banners/textures/faction_banner_milan.texture", "ui/units/milan/#spearmen.tga", "ui/unit_info/milan/spearmen_info.tga")
NOT_ITS = ("ui/units/milan/#norman_knights.tga", "ui/units/sicily/#spearmen.tga")
BANNERS = ('<Banners>\n<FactionBanners>\n<Banner Name="main">\n'
           '<Texture Faction="milan" DiffuseMap="banners/textures/faction_banner_milan.texture"/>\n</Banner>\n</FactionBanners>\n</Banners>\n')
GAME.update({r: "a picture" for r in ART + NOT_ITS})
GAME.update({"descr_banners_new.xml": BANNERS, "descr_lbc_db.txt": "faction milan\n{\n\tpopulace a\n}\n"})
for name, loose in (("copy_packed", False), ("copy_unpacked", True)):
    mod = build(name, loose)
    data = Path(mod.data)
    before = {f.relative_to(data).as_posix(): f.read_bytes() for f in data.rglob("*") if f.is_file()}
    rows = {r["id"]: r for r in next(f for f in factionaudit.audit(mod)["factions"] if f["slot"] == "sicily")["rows"]}
    check(f"{name}: the audit reads the game's lists, and says what they lack",
          rows["names"]["state"] == "missing" and rows["populace"]["state"] == "missing")
    p = factionclone.plan(mod, {"source": "milan", "new": "genoa", "label": "Genoa", "art": True})
    got = {a.dst for a in p.assets}
    check("the copy gets every picture the game shows for the first one", not p.errors
          and got == {r.replace("milan", "genoa") for r in ART})
    check("and only places neither the mod nor the game has one for are left to draw",
          {g["rel"] for g in p.art} == {x.rel for x in factionclone.ART_PLACES}
          - {pl.rel for pl in factionclone.ART_PLACES for d in got if d.startswith(pl.rel + "/")})
    done = factionclone.apply(p)
    text = (data / "descr_names.txt").read_text(encoding="latin-1")
    check("the lists are written whole, with the new faction in them",
          "faction: milan" in text and "faction: genoa" in text and "Aldo" in text
          and "faction genoa" in (data / "descr_lbc_db.txt").read_text(encoding="latin-1"))
    check("its banner row names its own picture, which is there",
          'Faction="genoa" DiffuseMap="banners/textures/faction_banner_genoa.texture"'
          in (data / "descr_banners_new.xml").read_text(encoding="latin-1")
          and (data / "banners/textures/faction_banner_genoa.texture").read_text() == "a picture")
    transfer.undo(done["id"])
    check("Undo leaves the mod as it was", before == {f.relative_to(data).as_posix(): f.read_bytes()
                                                      for f in data.rglob("*") if f.is_file()})
    (data / "descr_sm_factions.txt").write_text(ROSTER, encoding="latin-1")     # as one save in Factions leaves it
    r = renames.plan(Mod(mod.root), {"subject": "faction", "old": "milan", "new": "genoa"})
    check("a rename copies them under the new name too", not r.errors and {a.dst for a in r.assets} == got
          and sum(a["files"] for a in r.payload()["assets"]) == len(ART) and not any("no art under" in w for w in r.warnings))
    edits = {e.rel: e.text for e in r.written()}
    check("and follows the name in the game's lists, which the mod then has whole",
          "faction: genoa" in edits["descr_names.txt"] and "Aldo" in edits["descr_names.txt"]
          and "faction genoa" in edits["descr_lbc_db.txt"]
          and 'Faction="genoa" DiffuseMap="banners/textures/faction_banner_genoa.texture"' in edits["descr_banners_new.xml"])
print()

print("== texts in UTF-8, as an M2EX mod may keep them ==")
mod = build("utf8", False)
(Path(mod.data) / "text").mkdir(exist_ok=True)
(Path(mod.data) / "text/campaign_descriptions.txt").write_bytes(
    "\u00ac M2TW strings\r\n{IMPERIAL_CAMPAIGN_MILAN_TITLE}Mil\u00e1n\r\n{IMPERIAL_CAMPAIGN_MILAN_DESCR}Rich.\r\n".encode("utf-8"))
p = factionclone.plan(mod, {"source": "milan", "new": "genoa", "label": "G\u00e9nova", "art": False})
factionclone.apply(p)
raw = (Path(mod.data) / "text/campaign_descriptions.txt").read_bytes()
check("the new faction gets its title and description, and the file stays UTF-8",
      "{IMPERIAL_CAMPAIGN_GENOA_TITLE}G\u00e9nova" in raw.decode("utf-8") and "Mil\u00e1n" in raw.decode("utf-8"))
print()

print("== a climate added to a mod that has neither file ==")
mod = build("climate", False)
p = climatenew.plan(mod, None, {"code": "new_one", "label": "New", "colour": [1, 2, 3], "heat": 1,
                                "winter": False, "donor": "alpine"})
check("the plan is not refused", not p.errors)
check("the ground types are added to the game's, not written as a file of one climate that hides the rest",
      all(f"climate {c}" in p.texts.get("descr_aerial_map_ground_types.txt", "") for c in ("alpine", "new_one")))
check("and so is the list of climates", all(f"climate {c}" in p.texts.get("descr_climates.txt", "")
                                            for c in ("alpine", "new_one")))

print("\n== the bones of a packed animation ==")
check("a skeleton no pack has is None, not an error", casanim.skeleton_bones(mod.data, "nobody") is None)

print("\n== no text tells a person to unpack ==")
said = []
for k, v in json.loads((ROOT / "web" / "i18n" / "en.json").read_text(encoding="utf-8")).items():
    for text in [v] if isinstance(v, str) else v.values() if isinstance(v, dict) else []:
        if (re.search(r"\bunpack (it|them|the|your)\b|unpacked (here|in this mod|copies)|inside (a|the game's) .{0,6}\.pack|has to be unpacked", text, re.I)
                and not k.startswith(("packfiles.", "eng.packfiles."))):
            said.append(k)
for f in sorted((ROOT / "unittransfer").rglob("*.py")):
    if f.name == "packfiles.py":
        continue
    for i, line in enumerate(f.read_text(encoding="utf-8").split("\n"), 1):
        if re.search(r"f?\"[^\"]*(Unpack it|has to be unpacked|until the mod is unpacked|nothing here can read)", line):
            said.append(f"{f.name}:{i}")
check(f"in the catalogue or the code{': ' + ', '.join(said) if said else ''}", not said)

print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else 'SOME FAILED'}")
sys.exit(0 if all(ok) else 1)
