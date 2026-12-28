"""The numbers every testudo of a mod shares, read and written on their own (unittransfer/testudo.py: rules_now, settings).

    python -m tests.test_testudo_settings

A made-up mod of three units, no game needed.

1. What is offered: the usual numbers, then the ones the mod has; an M2EX
   build is only offered what it reads.
2. M2TWEOP: the script's settings file and the second entry's morale, bonus
   against cavalry and whom it frightens. The unit's own entry stays, names and
   line ends stay, nothing piles up when it is written twice, 0 takes it out.
3. M2EX: battle_config.xml, everything else in it kept. Giving another unit a
   testudo no longer drops the charge and melee numbers.
4. What is refused, and Undo.
5. The window's own Undo: the newest testudo job of this mod, and which of its
   files were changed since, as an Undo would lose that.
"""
import hashlib
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp  # noqa: E402
from unittransfer import config, testudo, transfer  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


UNIT = """type             {type}
dictionary       {dic}
category         infantry
class            heavy
voice_type       Heavy
soldier          shieldmen, 48, 0, 1, 0.21
{effect}attributes       sea_faring, can_withdraw{more}
formation        0.8, 0.62, 2, 2, 6, square, {form}
stat_health      1, 0
stat_pri         9, 3, no, 0, 0, melee, melee_blade, slashing, sword, 25, 1
stat_pri_armour  7, 8, 6, metal
stat_mental      9, disciplined, trained
ownership        {own}

"""


def edu(effect=""):
    return "".join([
        UNIT.format(type="Shieldmen", dic="Shieldmen", effect=effect, more=", testudo", form="shield_wall", own="england"),
        UNIT.format(type="Archers", dic="Archers", effect="", more="", form="horde", own="england"),
        UNIT.format(type="Shieldmen Testudo", dic="Shieldmen", effect=effect, more=", no_custom", form="phalanx", own="slave")])


def small(name, text, engine=b""):
    game = Path(_tmp.mkdtemp(prefix="ut_tdset_"))
    root = game / "mods" / name
    (root / "data").mkdir(parents=True)
    (root / "data" / "export_descr_unit.txt").write_bytes(text.replace("\n", "\r\n").encode("latin-1"))
    if engine:
        (game / "M2EX_own.exe").write_bytes(b"MZ combat-balancing/testudo/roof-only/top " + engine)
    return game, root


def shas(game):
    return {str(f.relative_to(game)): hashlib.sha1(f.read_bytes()).hexdigest() for f in game.rglob("*") if f.is_file()}


def unit(root, name):
    return next(u for u in Mod(root).edu.units if u.type == name).raw


def refused(run):
    try:
        run()
    except (testudo.TestudoError, ValueError) as e:
        return str(e)
    return ""


def write(root, **body):
    mod = Mod(root)
    p = testudo.settings(mod, testudo.options_of(body))
    return p.run("testudo settings", body["how"], f"testudo settings in {mod.name}")


# ---- 1) what is offered ------------------------------------------------------------
print("\n1) what is offered")
game, root = small("Eop", edu())
scripts = root / "eopData" / "eopScripts"
scripts.mkdir(parents=True)
(scripts / "luaPluginScript.lua").write_bytes(b"function draw(device)\r\nend\r\n\r\nrequire(\"testudo/testudo\")\r\n")
(scripts / "testudo").mkdir()
(scripts / "testudo" / "testudo.lua").write_bytes(b"-- an older one\r\n")
(scripts / "testudo" / "testudo_settings.lua").write_text(
    'return {\n    phalanx_missiles = 7,\n    names = {\n        ["Shieldmen"] = "Shell",\n    },\n}\n', encoding="utf-8")
o = testudo.overview(Mod(root))
eop = o["rules"]["eop_new"]
check(f"the usual numbers {({k: v['value'] for k, v in eop.items()})}", {k: v["value"] for k, v in eop.items()} == {
    "ai_uses_it": 1, "hold_light": 30, "hold_heavy": 60, "clone_morale": 0, "clone_cavalry": 0, "clone_fear_foot": 0, "clone_fear_horse": 0})
check(f"which ways the mod uses {o['used']}, and no M2EX numbers without that engine", o["used"] == ["eop_new"] and o["rules"]["ex"] == {})
g_all, r_all = small("Ex", edu().replace("Shieldmen Testudo", "Other"), b"combat-balancing/testudo/charge-deaths combat-balancing/testudo/melee-defence")
g_old, r_old = small("Old", edu().replace("Shieldmen Testudo", "Other"), b"combat-balancing/testudo/charge-deaths")
g_none, r_none = small("None", edu().replace("Shieldmen Testudo", "Other"), b"nothing more")
check("M2EX is offered what it reads", [sorted(testudo.overview(Mod(r))["rules"]["ex"]) for r in (r_all, r_old, r_none)]
      == [["charge_deaths", "melee_defence"], ["charge_deaths"], []])
row = {r["type"]: r for r in o["units"]}
check(f"a row has the unit's shield and a name {row['Shieldmen']['name'], row['Shieldmen']['shield']}", row["Shieldmen"]["shield"] == 6 and row["Shieldmen"]["name"] == "Shieldmen")
check("arrows: the mod's own number, and 8 for a mod's first testudo", o["missiles"]["eop_new"] == {"phalanx_missiles": 7}
      and testudo.overview(Mod(r_none))["missiles"]["eop_new"] == {"phalanx_missiles": 8})
print("  what the walls give, and who set it")
w = testudo.walls_now(Mod(root))
check(f"the game's own 4 and 0, and the testudo's own setting {w}", w == {
    "spear": {"usual": 4, "now": 7, "where": "testudo_settings.lua"}, "shield": {"usual": 0, "now": 0, "where": ""}})
g_w, r_w = small("Walls", edu().replace("Shieldmen Testudo", "Other").replace(", testudo", ""))
s_w = r_w / "eopData" / "eopScripts"
s_w.mkdir(parents=True)
(s_w / "luaPluginScript.lua").write_text("function onPluginLoad()\n    M2TWEOP.setPhalanxMissileDefense( 6 )\n    -- M2TWEOP.setShieldWallMissileDefense(9)\nend\n", encoding="utf-8")
(s_w / "LuaDocs.lua").write_text("function M2TWEOP.setShieldWallMissileDefense(bonus) end\n", encoding="utf-8")
o_w = testudo.overview(Mod(r_w))
check(f"a number another script sets is found, one in a comment and the manual are not {o_w['walls']}", o_w["walls"] == {
    "spear": {"usual": 4, "now": 6, "where": "luaPluginScript.lua"}, "shield": {"usual": 0, "now": 0, "where": ""}})
check("and is where the first testudo starts", o_w["missiles"]["eop_new"] == {"phalanx_missiles": 6} and o_w["missiles"]["eop_shield"] == {"shield_wall_missiles": 8})
(s_w / "other.lua").write_text("local hard = 3\nM2TWEOP.setShieldWallMissileDefense(hard * 2)\nM2TWEOP.setPhalanxMissileDefense(5)\n", encoding="utf-8")
w = testudo.walls_now(Mod(r_w))
check(f"one that is worked out, and two that differ, are not given a number {w}", (w["spear"]["now"], w["shield"]["now"]) == (None, None)
      and w["spear"]["where"] == "luaPluginScript.lua, other.lua" and w["shield"]["where"] == "other.lua")
(s_w / "testudo").mkdir()
(s_w / "testudo" / "testudo.lua").write_text("-- an older one", encoding="utf-8")
(r_w / "data" / "export_descr_unit.txt").write_bytes(edu().replace("Shieldmen Testudo", "Other").replace(", testudo", ", testudo_wall").replace("\n", "\r\n").encode("latin-1"))
w = testudo.walls_now(Mod(r_w))
check(f"a Shield Wall testudo with no settings gives what its script takes then {w['shield']}", w["shield"] == {"usual": 0, "now": 8, "where": "testudo.lua"})
check("a unit with the attribute and no second entry is M2EX's", testudo.overview(Mod(r_all))["used"] == ["ex"])

# ---- 2) M2TWEOP ---------------------------------------------------------------------
print("\n2) M2TWEOP")
before, his, archers = shas(game), unit(root, "Shieldmen"), unit(root, "Archers")
rules = {"ai_uses_it": 0, "hold_light": 20, "hold_heavy": 45, "clone_morale": 5, "clone_cavalry": 6, "clone_fear_foot": 1, "clone_fear_horse": 0}
rec = write(root, how="eop_new", missiles={"phalanx_missiles": 9}, rules=rules)
lua = (scripts / "testudo" / "testudo_settings.lua").read_text(encoding="utf-8")
check("the settings file has them, and the button's name still", all(x in lua for x in (
    "ai_uses_it = false,", "hold_light = 20,", "hold_heavy = 45,", "phalanx_missiles = 9,", '["Shieldmen"] = "Shell"')))
check("the script is brought up to date", (scripts / "testudo" / "testudo.lua").read_bytes() == (testudo.ART / "testudo.lua").read_bytes())
clone = unit(root, "Shieldmen Testudo")
check("the clone's morale and bonus against cavalry", "stat_mental      14," in clone and testudo._field(clone, "mount_effect") == "horse +6, camel +6, elephant +6")
check("and whom it frightens", testudo._field(clone, "attributes") == "sea_faring, can_withdraw, no_custom, frighten_foot")
check("the unit itself and the others as they were", unit(root, "Shieldmen") == his and unit(root, "Archers") == archers)
raw = (root / "data" / "export_descr_unit.txt").read_bytes()
check("the unit file's line ends as they were", raw.count(b"\n") == raw.count(b"\r\n") > 0)
now = {k: v["value"] for k, v in testudo.overview(Mod(root))["rules"]["eop_new"].items()}
check(f"read again {now}", now == rules)
write(root, how="eop_new", missiles={"phalanx_missiles": 9}, rules={**rules, "clone_morale": 6, "clone_fear_horse": 1})
check("written again: not on top of the last", "stat_mental      15," in unit(root, "Shieldmen Testudo") and "horse +6," in unit(root, "Shieldmen Testudo")
      and testudo._field(unit(root, "Shieldmen Testudo"), "attributes") == "sea_faring, can_withdraw, no_custom, frighten_foot, frighten_mounted")
write(root, how="eop_new", missiles={"phalanx_missiles": 9}, rules={**rules, "clone_morale": 0, "clone_cavalry": 0, "clone_fear_foot": 0})
check("0 takes them out again", testudo._field(unit(root, "Shieldmen Testudo"), "stat_mental") == "9, disciplined, trained"
      and "mount_effect" not in unit(root, "Shieldmen Testudo") and "frighten" not in unit(root, "Shieldmen Testudo"))
print("  both walls' numbers are the mod's, whichever way is picked")
opt = testudo.options_of({"how": "eop_new", "missiles": {"phalanx_missiles": 3, "shield_wall_missiles": 12, "sides_top": 5}})
check(f"the other wall's goes with it when given, M2EX's never {opt['given']}", opt["given"] == {"phalanx_missiles": 3, "shield_wall_missiles": 12})
check("and is not made up when it is not", testudo.options_of({"how": "eop_new", "missiles": {}})["missiles"] == {"phalanx_missiles": 4})
m = Mod(root)
new = testudo._shared_clones(m, ["Archers"], testudo.options_of({"how": "eop_new", "rules": {"clone_morale": 5}}))
check(f"another unit given one with more morale: those that have one get it too {sorted(new)}", sorted(new) == ["Shieldmen Testudo"] and "stat_mental      14," in new["Shieldmen Testudo"])
check("not the ones being written anyway, and none when nothing changes", testudo._shared_clones(m, ["Shieldmen"], testudo.options_of({"how": "eop_new", "rules": {"clone_morale": 5}})) == {}
      and testudo._shared_clones(m, ["Archers"], testudo.options_of({"how": "eop_new"})) == {})
for r in reversed(config.load_log()):
    transfer.undo(r["id"])
check("Undo puts every file back", shas(game) == before)
game2, root2 = small("Has", edu("mount_effect     horse +4, elephant -2\n"))
(root2 / "eopData" / "eopScripts").mkdir(parents=True)
(root2 / "eopData" / "eopScripts" / "luaPluginScript.lua").write_bytes(b"function draw(device)\nend\n")
write(root2, how="eop_new", rules={"clone_cavalry": 3})
check("a unit with an effect of its own: added to it", testudo._field(unit(root2, "Shieldmen Testudo"), "mount_effect") == "horse +7, elephant +1, camel +3")
check("and read as what was added", testudo.overview(Mod(root2))["rules"]["eop_new"]["clone_cavalry"]["value"] == 3)
write(root2, how="eop_new", rules={"clone_cavalry": 0})
check("0: its own again", testudo._field(unit(root2, "Shieldmen Testudo"), "mount_effect") == "horse +4, elephant -2")

# ---- 3) M2EX ------------------------------------------------------------------------
print("\n3) M2EX")
XML = """<config>
    <combat-balancing>
        <melee-hit-rate>1.35</melee-hit-rate>
        <!-- the testudo's own defence against missiles, by hand -->
        <testudo>
            <side-shields>
                <flank>12</flank>
                <top>9</top>
            </side-shields>
            <roof-only>
                <flank>4</flank>
                <top>11</top>
            </roof-only>
            <!-- of a hundred men -->
            <charge-deaths>35</charge-deaths>
        </testudo>
    </combat-balancing>
    <tasks>kept</tasks>
</config>
"""
for r in (r_all, r_old):
    (r / "data" / "battle_config.xml").write_bytes(XML.replace("\n", "\r\n").encode())
seen = {k: v["value"] for k, v in testudo.overview(Mod(r_all))["rules"]["ex"].items()}
check(f"read from the file, or the usual {seen}", seen == {"charge_deaths": 35, "melee_defence": 10})
before = shas(g_all)
rec = write(r_all, how="ex", missiles={"roof_top": 13}, rules={"charge_deaths": 60, "melee_defence": 7})
xml = (r_all / "data" / "battle_config.xml").read_bytes().decode()
check("the numbers are in, the rest is kept", all(x in xml for x in (
    "<charge-deaths>60</charge-deaths>", "<melee-defence>7</melee-defence>", "<top>13</top>", "<melee-hit-rate>1.35</melee-hit-rate>", "<tasks>kept</tasks>"))
    and xml.count("<testudo>") == 1 and xml.count("\n") == xml.count("\r\n"))
import xml.etree.ElementTree as ET  # noqa: E402
check("it is still XML", ET.fromstring(xml).find("combat-balancing/testudo/melee-defence").text == "7")
check("numbers not given stay the mod's", "<flank>12</flank>" in xml and "<top>9</top>" in xml)
transfer.undo(rec["id"])
check("Undo", shas(g_all) == before)
opt = testudo.options_of({"how": "ex", "sides": True})
given = dict(testudo._ex_files(Mod(r_all), {**opt["missiles"]}, {}, "Testudo", []))["battle_config.xml"].decode()
check("another unit given a testudo leaves the charge number alone", "<charge-deaths>35</charge-deaths>" in given)
write(r_old, how="ex", rules={"charge_deaths": 40, "melee_defence": 9})
older = (r_old / "data" / "battle_config.xml").read_bytes().decode()
check("an engine that does not read a number is not given it", "<charge-deaths>40<" in older and "melee-defence" not in older)

# ---- 4) what is refused --------------------------------------------------------------
print("\n4) what is refused")
for body, why in (({"how": "ex", "rules": {"charge_deaths": 101}}, "over the most"), ({"how": "eop_new", "rules": {"hold_light": 2}}, "under the least"),
                  ({"how": "eop_new", "rules": {"hold_heavy": "soon"}}, "no number")):
    said = refused(lambda: testudo.options_of(body))
    check(f"{why}: {said}", said)
said = refused(lambda: testudo.settings(Mod(root), testudo.options_of({"how": "ex"})))
check(f"a way the mod does not use: {said}", said)
said = refused(lambda: write(root2, how="eop_new", rules={"clone_cavalry": 0}))
check(f"nothing changed, nothing written: {said}", said)

# ---- 5) the window's own Undo --------------------------------------------------------
print("\n5) the window's own Undo")
check("no job of this mod: nothing to undo", testudo.last_job(Mod(root)) is None)
rec = write(root, how="eop_new", rules={"clone_morale": 3})
last = testudo.last_job(Mod(root))
check(f"the job just written {last}", last["id"] == rec["id"] and not last["changed"] and testudo.last_job(Mod(root2))["id"] != rec["id"])
f = root / "data" / "export_descr_unit.txt"
os.utime(f, (time.time() + 60, time.time() + 60))
check("a file of it changed since is named", testudo.last_job(Mod(root))["changed"] == ["export_descr_unit.txt"])
transfer.undo(rec["id"])
check("undone: gone from the window", testudo.last_job(Mod(root)) is None)

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
