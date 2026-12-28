"""A testudo told by words in the unit file: testudo2, testudo3, testudoside (unittransfer/testudo.py: assign, now_of).

    python -m tests.test_testudo_words

A made-up mod, no game needed.

1. M2EX with an engine that reads the words: the window's choice writes them
   and nothing else of the unit; switching and taking away; line ends; Undo.
2. A unit with the older "testudo": read as two ranks with side shields, and
   its Spear Wall goes with it when it is taken away.
3. M2TWEOP cannot make one of the words alone: they mark a unit for the window.
4. An engine that closes the ranks only while formed (its exe has the word
   testudo_spacing): one whose ranks an older testudo closed for good gets his
   own back and keeps the close ones beside them; an older engine is never
   given that line, as it would stop at it.
5. What the mod runs on.
"""
import hashlib
import sys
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


def unit(name, more="", form="", shield=6):
    return f"""type             {name}
dictionary       {name}
category         infantry
class            heavy
voice_type       Heavy
soldier          men, 48, 0, 1, 0.4
attributes       sea_faring, can_withdraw{more}
formation        1.2, 1.2, 2, 2, 4, square{form}
stat_health      1, 0
stat_pri         9, 3, no, 0, 0, melee, melee_blade, slashing, sword, 25, 1
stat_pri_armour  7, 8, {shield}, metal
stat_mental      9, disciplined, trained
ownership        england

"""


UNITS = unit("Plain") + unit("Wall", form=", shield_wall") + unit("Old", ", testudo", ", phalanx") + unit("Hand", ", testudo3") + unit("Bare", shield=0)
READS = b"MZ combat-balancing/testudo/roof-only/top combat-balancing/testudo/charge-deaths testudo2 testudo3 testudoside"


def small(engine=b"", eop=False):
    game = Path(_tmp.mkdtemp(prefix="ut_tdword_"))
    root = game / "mods" / "Small"
    (root / "data" / "text").mkdir(parents=True)
    (root / "data" / "export_descr_unit.txt").write_bytes(UNITS.replace("\n", "\r\n").encode("latin-1"))
    (root / "data" / "battle_config.xml").write_bytes(b"<config>\r\n    <combat-balancing>\r\n        <x>1</x>\r\n    </combat-balancing>\r\n</config>\r\n")
    if engine:
        (game / "M2EX_own.exe").write_bytes(engine)
    if eop:
        (root / "eopData" / "eopScripts").mkdir(parents=True)
        (root / "eopData" / "eopScripts" / "luaPluginScript.lua").write_bytes(b"function draw(device)\r\nend\r\n")
    return game, root


def raws(root):
    return {u.type: u.raw for u in Mod(root).edu.units}


def words(raw):
    return [a for a in testudo._attributes(raw) if a.startswith("testudo")]


def write(root, picks, **body):
    mod = Mod(root)
    p = testudo.assign(mod, picks, testudo.options_of({"how": "ex", **body}))
    return p.run("testudo", "ex", f"testudo in {mod.name} for {', '.join(picks)}")


def refused(run):
    try:
        run()
    except (testudo.TestudoError, ValueError) as e:
        return str(e)
    return ""


print("\n1) M2EX: the words are all it takes")
game, root = small(READS)
before, was = {f: hashlib.sha1(f.read_bytes()).hexdigest() for f in game.rglob("*") if f.is_file()}, raws(root)
write(root, {"Plain": {"ranks": 3, "sides": True}, "Wall": {"ranks": 2, "sides": False}}, name="Shell")
now = raws(root)
check(f"written: {words(now['Plain'])}, {words(now['Wall'])}", words(now["Plain"]) == ["testudo3", "testudoside"] and words(now["Wall"]) == ["testudo2"])
check("nothing else of them is touched", all(now[n].replace(more, "") == was[n] for n, more in (("Plain", ", testudo3, testudoside"), ("Wall", ", testudo2"))))
check("the others stay as they were", all(now[n] == was[n] for n in ("Old", "Hand", "Bare")))
raw = (root / "data" / "export_descr_unit.txt").read_bytes()
check("line ends as they were", raw.count(b"\n") == raw.count(b"\r\n") > 0)
check("the numbers against arrows are the mod's now", b"<testudo>" in (root / "data" / "battle_config.xml").read_bytes())
row = {r["type"]: r for r in testudo.overview(Mod(root))["units"]}
check(f"read again {row['Plain']['now']}, {row['Wall']['now']}, by hand {row['Hand']['now']}", row["Plain"]["now"] == {"ranks": 3, "sides": True}
      and row["Wall"]["now"] == {"ranks": 2, "sides": False} and row["Hand"]["now"] == {"ranks": 3, "sides": False} and row["Bare"]["now"] is None)
write(root, {"Plain": {"ranks": 2, "sides": False}, "Wall": {"ranks": 0, "sides": False}})
now = raws(root)
check("switched, and taken away", words(now["Plain"]) == ["testudo2"] and now["Wall"] == was["Wall"])
said = refused(lambda: write(root, {"Bare": {"ranks": 2, "sides": False}}))
check(f"a unit with no shield: {said}", said)
for r in reversed(config.load_log()):
    transfer.undo(r["id"])
check("Undo puts every file back", {f: hashlib.sha1(f.read_bytes()).hexdigest() for f in game.rglob("*") if f.is_file()} == before)

print('\n2) the older "testudo"')
check(f"two ranks and side shields {row['Old']['now']}", row["Old"]["now"] == {"ranks": 2, "sides": True})
write(root, {"Old": {"ranks": 3, "sides": False}})
check("switched: the words take its place", words(raws(root)["Old"]) == ["testudo3"])
write(root, {"Old": {"ranks": 0, "sides": False}})
old = raws(root)["Old"]
check("taken away: no Spear Wall is left behind", not words(old) and testudo._field(old, "formation").endswith("square"))

print("\n3) M2TWEOP: a mark for the window")
_g, eop = small(eop=True)
o = testudo.overview(Mod(eop))
row = {r["type"]: r for r in o["units"]}
check(f"marked {row['Hand']['marked']}, and it has none yet", row["Hand"]["marked"] == 3 and row["Hand"]["now"] is None and not row["Hand"]["has"] and not row["Plain"]["marked"])

print("\n4) close only while formed")


def far(raw):
    return testudo._field(raw, "formation").split(", ")[:2], testudo._field(raw, "testudo_spacing")


def closed(engine):
    """Three with ranks closed for good, and Hand as he is."""
    _g, r = small(engine)
    p = r / "data" / "export_descr_unit.txt"
    t = p.read_bytes().decode("latin-1")
    p.write_bytes((t + unit("Shut", ", testudo", ", phalanx").replace("1.2, 1.2, 2, 2", "0.87, 0.62, 2, 2").replace("\n", "\r\n")
                   + unit("Known", ", testudo2").replace("4, square\n", "4, square\ntestudo_spacing  0.8, 0.5\n").replace("\n", "\r\n")).encode("latin-1"))
    return r


root = closed(READS + b" testudo_spacing")
was = raws(root)
write(root, {"Shut": {"ranks": 3, "sides": False}, "Known": {"ranks": 3, "sides": True}, "Plain": {"ranks": 2, "sides": False}})
now = raws(root)
check(f"his own ranks again, the close ones beside them {far(now['Shut'])}", far(now["Shut"]) == (["1", "1"], "0.87, 0.62"))
check("the line stands right under the formation", "square\r\ntestudo_spacing" in (root / "data" / "export_descr_unit.txt").read_bytes().decode("latin-1"))
check(f"one who has it keeps it {far(now['Known'])}", far(now["Known"]) == (["1.2", "1.2"], "0.8, 0.5") and now["Known"] == was["Known"].replace("testudo2", "testudo3, testudoside"))
check("one never closed needs none", far(now["Plain"]) == (["1.2", "1.2"], "") and now["Plain"].replace(", testudo2", "") == was["Plain"])
write(root, {n: {"ranks": 0, "sides": False} for n in ("Shut", "Known")})
now = raws(root)
check(f"taken away: his own ranks, and no line {far(now['Shut'])}, {far(now['Known'])}", far(now["Shut"]) == (["1", "1"], "") and far(now["Known"]) == (["1.2", "1.2"], ""))
root = closed(READS)
write(root, {"Shut": {"ranks": 3, "sides": False}, "Known": {"ranks": 3, "sides": False}})
now = raws(root)
check(f"an older engine: closed for good, and never the line {far(now['Shut'])}, {far(now['Known'])}", far(now["Shut"]) == (["0.87", "0.62"], "") and far(now["Known"]) == (["0.8", "0.5"], ""))

print("\n5) what the mod runs on")
_g, bare = small()
_g, older = small(b"MZ combat-balancing/testudo/roof-only/top")
_g, stock = small(b"MZ an ordinary M2EX")
got = [(x["game"], bool(x["ex_engine"]), x["ex_words"]) for x in (testudo.overview(Mod(r)) for r in (root, eop, bare, older, stock))]
check(f"{got}", got == [("ex", True, True), ("eop", False, False), ("plain", False, False), ("ex", True, False), ("ex", False, False)])

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
