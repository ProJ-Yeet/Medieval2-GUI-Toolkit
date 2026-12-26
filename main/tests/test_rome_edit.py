"""Rome 4: a mod of Rome: Total War's edited, and a unit transferred from one Rome mod into another.

The first part needs no game. The rest writes into a temporary folder that counts as a mod of
the installed Rome (``tests/_rome.py``); the game itself is only read.
"""
import re, sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _rome, _tmp
from unittransfer import bulkstats, config, edit, educeil, edu, gamepack, keyblock as kb, modeldb, modeltext, modfork, rome, transfer, vocab
from unittransfer.mod import Mod
from unittransfer.registry import Registry

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_rome4_"))
config.CONFIG_DIR, config.BACKUP_DIR = tmp / "cfg", tmp / "cfg" / "backups"
config.SETTINGS_PATH, config.LOG_PATH = tmp / "cfg" / "settings.json", tmp / "cfg" / "transfers.json"

print("a mod folder of Rome's")
game = tmp / "Rome Total War"
for rel, body in {"RomeTW.exe": "", "RomeTW-BI.exe": "", "data/export_descr_unit.txt": "", "data/world/maps/base/descr_regions.txt": "r",
                  "data/world/maps/campaign/imperial_campaign/descr_strat.txt": "s", "data/world/maps/battle/custom/x/map.rbm": "b",
                  "data/models_unit/a.cas": "a", "bi/data/export_descr_unit.txt": "bi", "bi/data/models_unit/b.cas": "b"}.items():
    (game / rel).parent.mkdir(parents=True, exist_ok=True)
    (game / rel).write_text(body)
config.save_settings(rome_root=str(game))
reg = Registry(tmp / "cache")
modfork.install_write_guard()
made = modfork.create(game, "mine")
files = sorted(p.relative_to(game / "mine").as_posix() for p in (game / "mine").rglob("*") if p.is_file())
check("made from Rome it starts with the maps, which the game does not look for elsewhere, and nothing else",
      files == ["Start_mine.bat", "data/world/maps/base/descr_regions.txt", "data/world/maps/campaign/imperial_campaign/descr_strat.txt",
                "toolkit_linked_mod.json"] and made["linked"] == 0)
check("it is started with Rome's own switch", "RomeTW.exe -mod:mine" in (game / "mine/Start_mine.bat").read_text())
modfork.create(game / "bi", "late"); modfork.create(game / "late", "later")
check("made from Barbarian Invasion it has all of it, and so has a mod made from that one",
      all((game / n / "data/models_unit/b.cas").is_file() and "RomeTW-BI.exe -mod:" + n in (game / n / f"Start_{n}.bat").read_text()
          for n in ("late", "later")))
reg.discover()
for folder, own in (("", True), ("bi", True), ("mine", False), ("late", False)):
    try:
        with open(game / folder / "data" / "new.txt", "w") as f:
            f.write("x")
        wrote = True
    except modfork.ReadOnlyError:
        wrote = False
    check(f"{folder or 'Rome itself'} is {'read only' if own else 'written to'}", wrote is not own and rome.is_own(game / folder) is own)
with open(game / "late/data/models_unit/b.cas", "w") as f:
    f.write("changed")
check("a file linked from the game is given a copy of its own before it is written", (game / "bi/data/models_unit/b.cas").read_text() == "b")

print("its model list, written as Rome writes it")
SPAN = """type\t\tman ; a man
;-----
skeleton\tfs_a, fs_b\t; sword
indiv_range\t40
texture\tgauls, data/models_unit/textures/g.tga
texture\tslave, data/models_unit/textures/s.tga
model_flexi_m\tdata/models_unit/man_high.cas, 15
model_flexi\tdata/models_unit/man_low.cas, max
model_sprite\t60.0, data/sprites/man.spr
model_sprite\tgauls, 60.0, data/sprites/g_man.spr
model_tri\t400, 0.5f, 0.5f, 0.5f
"""
man = modeltext.parse(SPAN)[0]
line = lambda text, start: [ln for ln in text.splitlines() if ln.startswith(start)]                    # noqa: E731
check("an entry nothing changed is its own bytes", modeltext.rome_fit(SPAN, man) == SPAN
      and modeltext.rome_fit(SPAN.replace("\n", "\r\n"), man) == SPAN.replace("\n", "\r\n"))
got = modeltext.rome_fit(SPAN, replace(man, name="him", animations=[modeldb.Animation("", "fs_c", "", [], [])]))
check("a new name and skeleton change their two lines, comments kept",
      [a for a, b in zip(got.splitlines(), SPAN.splitlines()) if a != b] == ["type\t\thim ; a man", "skeleton\tfs_c\t; sword"])
got = modeltext.rome_fit(SPAN, replace(man, lods=[man.lods[0], ("models_unit/mid.cas", 30.0), man.lods[1]]))
check("a level put in between keeps the last at max", line(got, "model_flexi") == [
    "model_flexi_m\tdata/models_unit/man_high.cas, 15", "model_flexi\tdata/models_unit/mid.cas, 30", "model_flexi\t\t\tdata/models_unit/man_low.cas, max"])
T = modeldb.Texture
got = modeltext.rome_fit(SPAN, replace(man, main_textures=[T("gauls", "models_unit/x.tga.dds", "", "sprites/g_man.spr"), T("spain", "models_unit/y.tga", "", "sprites/man.spr")]))
check("skins: one changed, one gone, one new, whose sprite is the one for all",
      line(got, "texture") == ["texture\tgauls, data/models_unit/x.tga", "texture\t\t\t\tspain, data/models_unit/y.tga"]
      and line(got, "model_sprite") == line(SPAN, "model_sprite"))
new = modeltext.rome_fit("", man)
back = modeltext.parse(new)[0]
check("an entry with no lines yet gets all Rome's have", (back.name, back.lods, [(t.faction, t.texture, t.sprite) for t in back.main_textures])
      == (man.name, man.lods, [(t.faction, t.texture, t.sprite) for t in man.main_textures]) and "indiv_range" in new and "model_tri" in new)
check("the lines come back as an entry one time over again", modeltext.rome_fit(new, man) == new)

mine = Mod(game / "mine")
(game / "mine/data/models_unit").mkdir()
(game / "mine/data/models_unit/own.cas").write_text("o")
said = "model_flexi bi/data/models_unit/own.cas, 15 ; data/models_unit/own.cas\nmodel_flexi bi/data/models_unit/a.cas, 20\ntexture x, data/new.tga\ntexture y, data/no.tga"
check("a file of the mod's own is named by its folder, the game's by data/, and one neither has is left",
      rome.repath(said, mine, ["new.tga.dds"]).splitlines() == [
          "model_flexi mine/data/models_unit/own.cas, 15 ; data/models_unit/own.cas", "model_flexi data/models_unit/a.cas, 20",
          "texture x, mine/data/new.tga", "texture y, data/no.tga"])

print("Rome's words and limits")
UNIT = """type             a man
dictionary       a_man
category         infantry
class            light
soldier          man, 80, 0, 1
attributes       sea_faring
formation        1, 2, 2, 3, 4, square, testudo
stat_health      1, 0
stat_pri         11, 70, no, 0, 0, melee, simple, piercing, sword, 25 ,1
stat_pri_armour  70, 4, 40, metal
stat_cost        1, 440, 170, 50, 70, 440
ownership        gauls
"""
found = {(f["field"], f["limit"]) for f in educeil.unit_findings(UNIT, limits=educeil.ROME)}
check("his men, charge, armour and shield are past Rome's, and a testudo is a formation there",
      found == {("soldier", 60), ("stat_pri", 63), ("stat_pri_armour", 63), ("stat_pri_armour", 31)})
check("Medieval II checks what it did", {f["field"] for f in educeil.unit_findings(UNIT)} == {"formation"})
check("the words offered are Rome's", "berserker" in vocab.fixed(mine)["discipline"] and "gunpowder_unit" not in vocab.fixed(mine)["unit_attr"]
      and vocab.fixed(None) is vocab.STATIC)
check("and so are the lines", "armour_ug_levels" not in edu.known_fields(False, True) and "stat_food" in edu.known_fields(False, True))
page = (ROOT / "web/js/core.js").read_text(encoding="utf-8")
check("the Unit Editor is one of its screens", "'edit'" in re.search(r"ROME_MODES=\[(.*?)\]", page, re.S).group(1))

install = _rome.install()
if install is None:
    print("SKIPPED part: Rome's own files - no Rome: Total War beside Medieval II")
    print(f"\n{sum(ok)}/{len(ok)} checks passed"); sys.exit(0 if all(ok) else 1)

print("the installed game's own files")
for root in (install, install / "bi"):
    if not (root / "data").is_dir():
        continue
    mod = Mod(root)
    old = kb.read_text(modeltext.text_path(mod), modeltext.ENCODING)
    check(f"{root.name}: the {len(mod.modeldb.entries)} models written back are the same bytes", modeltext.text_from_modeldb(mod, mod.modeldb.to_text()) == old)
    over = {t for t, f in educeil.report(mod)["per_unit"].items()}
    check(f"{root.name}: no unit is past a limit, but the cheat elephants", over <= {"cheat oliphants"})
    words = vocab.build(mod)
    used = {a for u in mod.edu.units for a in u.attributes} | {d for u in mod.edu.units for d in [dict(edu.block_fields(u.raw))["stat_mental"].split(",")[1].strip()]}
    check(f"{root.name}: every attribute and discipline it uses is among Rome's", used <= set(vocab.fixed(mod)["unit_attr"]) | set(vocab.fixed(mod)["discipline"]))

print("a unit edited in a mod that ships nothing")
kit = _rome.beside(install, tmp / "kit")
(kit / "data").mkdir(parents=True)
check("it plays the game's: its units, their names and their cards", len(Mod(kit).edu.units) == len(Mod(install).edu.units)
      and Mod(kit).loc.get("roman_hastati").name == "Hastati" and Mod(kit).find_unit_card(Mod(kit).edu.by_type()["roman hastati"]) is not None)


def do(**body):
    plan = edit.plan_edit(Mod(kit), edit.request_from_dict({"mod": "kit", **body}))
    assert not plan.errors, plan.errors
    return edit.apply_edit(plan)


def changed(rel, enc="latin-1"):
    """Lines of the mod's file that are not the game's, line for line."""
    a, b = ((r / "data" / rel).read_bytes().decode(enc).splitlines() for r in (install, kit))
    return [y for x, y in zip(a, b) if x != y] if len(a) == len(b) else [y for y in b if y not in set(a)]


one = do(unit="roman hastati", field_overrides={"stat_cost": "1, 555, 170, 50, 70, 440"}, loc={"name": "Men of the Kit", "descr": "x", "descr_short": "y"})
check("a stat: the game's whole file, one line of it changed", changed("export_descr_unit.txt") == ["stat_cost        1, 555, 170, 50, 70, 440"])
check("his name is in the game's own list of names", Mod(kit).loc.get("roman_hastati").name == "Men of the Kit" and Mod(kit).loc.get("roman_triarii").name)
after_one = _rome.state(kit)
two = do(unit="roman hastati", new_type="kit men", new_dictionary="kit_men")
check("a new type is followed into the files the mod played from the game", "kit men" in (kit / "data/export_descr_buildings.txt").read_text("latin-1")
      and "roman hastati" not in (kit / "data/export_descr_buildings.txt").read_text("latin-1"))
check("a new dictionary has its text keys listed, and his cards under it", changed(rome.ENUMS)[-3:] == ["kit_men", "kit_men_descr", "kit_men_descr_short"]
      and (kit / "data/ui/units/romans_julii/#kit_men.tga").is_file())
sheet = tmp / "blue.tga"; sheet.write_bytes(b"\0" * 64)
three = do(unit="kit men", new_models=[{"name": "kit_man", "clone_from": "roman_hastati", "assign_to": "soldier", "texture_src": str(sheet), "dest_dir": "models_unit/kit"}])
text = Mod(kit).modeldb.get("kit_man").text
check("a model of his own wears the new sheet, named by the mod's folder, on the game's own body",
      len(re.findall(r"^texture\t+\w+, kit/data/models_unit/kit/textures/blue\.tga", text, re.M)) == 5
      and "data/models_unit/unit_roman_hastati_high.cas, 15" in text and "kit/data/models_unit/unit_" not in text)
check("the rest of the list is as the game has it", (kit / "data/descr_model_battle.txt").read_bytes().startswith((install / "data/descr_model_battle.txt").read_bytes().rstrip()))
four = do(unit="roman archer", delete=True)
check("a deleted unit is out of the unit file and of the buildings that train him", "roman archer" not in Mod(kit).edu.by_type()
      and '"roman archer"' not in (kit / "data/export_descr_buildings.txt").read_text("latin-1"))
ops = [{"stat": "armor", "op": "multiply", "value": 2}]
plan = bulkstats.plan(Mod(kit), ["roman triarii", "roman princeps"], ops)
bulkstats.apply(Mod(kit), ["roman triarii", "roman princeps"], ops, plan["plan_token"])
check("bulk stats write there too", dict(edu.block_fields(Mod(kit).edu.by_type()["roman triarii"].raw))["stat_pri_armour"].startswith("14,"))
import json
log = json.loads(config.LOG_PATH.read_text(encoding="utf-8"))
log = log if isinstance(log, list) else log["transfers"]
for rec in [r["id"] for r in reversed(log) if r["id"] != one["id"] and str(kit) in str(r.get("dest_root"))]:
    transfer.undo(rec)
check("every one undone, and every byte is back", _rome.state(kit) == after_one)
transfer.undo(one["id"])
check("the first undone, and the folder is as empty as it was", _rome.state(kit) == {})

if (install / "bi" / "data").is_dir():
    print("from Barbarian Invasion into that mod")
    bi = Mod(install / "bi")
    to = {f: "gauls" for f in bi.faction_cultures if f != "slave"}

    def bring(unit, **opts):
        return transfer.plan_transfer(bi, unit, Mod(kit), transfer.TransferOptions(on_conflict="rename", **opts))

    p = bring("celtic slingers", faction_map={f: "gauls" for f in bi.edu.by_type()["celtic slingers"].ownership}, set_recruitment=True)
    check("a unit can be recruited where it was, on Rome's own lines", len(p.recruit_pools) == len(re.findall(
        r'^\s*recruit "celtic slingers"  \d  requires factions \{ gauls, \}', p.recruit_text, re.M)) > 1 and "recruit_pool" not in p.recruit_text)
    p = bring("frankish paladins", faction_map=to)
    rec = transfer.apply_transfer(p)
    m = Mod(kit)
    u = m.edu.by_type()["frankish paladins"]
    entries = [m.modeldb.get(n) for n in u.model_names() + m.mount_models(u.mount)]
    named = [v for e in entries for ln in e.text.splitlines() for v in re.findall(r"^(?:texture|model_\w+)[^;]*?((?:\w+/)?data/[^\s,;]+)", ln)]
    there = lambda v: any((install / v).with_name(Path(v).name + x).is_file() for x in ("", ".dds")) if v.startswith("data/") \
        else any((kit.parent / (v + x)).is_file() for x in ("", ".dds"))                          # noqa: E731
    check(f"he, his horse and all {len(named)} files they name are where the lines say", len(named) > 15 and not p.missing_assets
          and all(v.startswith(("data/", "kit/data/")) for v in named) and all(there(v) or gamepack.exists(v[5:], None, root=install) or gamepack.exists(v[5:] + ".dds", None, root=install) for v in named))
    check("he is the Gauls', and so are his skins and his horse's", u.ownership == ["gauls"]
          and all({t.faction for t in e.main_textures} <= {"gauls", "slave", "merc"} and "gauls" in {t.faction for t in e.main_textures} for e in entries))
    check("the horse Rome has under that name is another, so his is brought beside it", u.mount != "heavy horse" and m.mount_def("heavy horse") is not None)
    transfer.undo(rec["id"])
    check("undone, the folder is empty again", _rome.state(kit) == {})
    p = bring("bucellarii")
    rec = transfer.apply_transfer(p)
    m = Mod(kit)
    e = m.modeldb.get("bucellarii")
    check("a unit whose factions Rome has not got is the rebels', with one sheet for all and no name the game would stop at",
          m.edu.by_type()["bucellarii"].ownership == ["slave"] and [t.faction for t in e.main_textures] == [""]
          and not re.search(r"^(?:texture|model_sprite)\s+\w+,", e.text, re.M))
    check("his crossbow's bolt is added to the file Rome reads, its effects ones Rome has", "projectile crossbow" in (kit / "data/descr_projectile_new.txt").read_text("latin-1")
          and "invisible_placeholder" not in (kit / "data/descr_projectile_new.txt").read_text("latin-1"))
    transfer.undo(rec["id"])
    men = [u.type for u in bi.edu.units if u.category in ("infantry", "cavalry") and not (u.mount and (bi.mount_def(u.mount).mount_class or "") not in ("horse", "camel"))][::9]
    plans = [bring(t, faction_map=to) for t in men]
    lost = [(q.unit_type, q.missing_assets, q.missing_models, q.missing_skeletons) for q in plans if q.missing_assets or q.missing_models or q.missing_skeletons or q.errors or q.base_error or q.option_error]
    check(f"{len(men)} more of its units planned with nothing missing {lost[:2] or ''}", len(men) > 15 and not lost)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
