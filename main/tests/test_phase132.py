"""Phase 132: the checks and fixes the M2EX Total Mod comparison asked for.

    c  Health: a hired unit with no mercenary skin, officers and mixed skeletons
       in a ``soldiers`` block, one card on two units, a town past the panel
    d  a gun, engine or beast the weapon sounds leave out, checked and carried
    e  a modeldb with a broken entry opens to look at, and never to save
    f  a new ancillary goes last, since a save remembers it by its place

    python -m tests.test_phase132
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _minimod as mm, _tmp  # noqa: E402
from unittransfer import (ancillaries, bmdb, config, crashrules, edit, modeldb, transfer,  # noqa: E402
                          weaponsounds as ws)
from unittransfer.mod import Mod, ModDataError  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return cond


tmp = Path(_tmp.mkdtemp(prefix="ut_132_"))
config.CONFIG_DIR = tmp / "cfg"
config.BACKUP_DIR = tmp / "cfg" / "backups"
config.SETTINGS_PATH = tmp / "cfg" / "settings.json"
config.LOG_PATH = tmp / "cfg" / "transfers.json"
config.CONFIG_DIR.mkdir()

GUN = "12, 1, {shot}, 120, 20, missile, missile_gunpowder, piercing, musket, 25, 1"
MIX = "soldiers         60, 0, 1\n{\n%s    default { swords  archers }\n}\n"
SOUND = ("BANK: weapon_hit\r\n"
         "\tunit Elephants:sec\r\n\t\thit flesh\r\n\t\t\tevent volume -5\r\n\t\t\t\tKick\r\n\t\t\tend\r\n"
         "\tunit NE Ballista, EE Ballista \t; bolts\r\n\t\tfly\r\n\t\t\tevent\r\n\t\t\t\tBolt\r\n\t\t\tend\r\n"
         "\tunit Musketeers, Elephants:pri\r\n\t\tfly\r\n\t\t\tevent\r\n\t\t\t\tShot\r\n\t\t\tend\r\n")
MOUNTS = "".join(f"type             {t}\nclass            {c}\nmodel            {m}\n\n"
                 for t, c, m in (("war elephant", "elephant", "beast"), ("pony", "horse", "pony")))
ENTRIES = [mm.entry("swords"), mm.entry("sellswords", ("england", "merc")),
           mm.entry("archers", skeleton="MTW2_Bowman"), mm.entry("beast", skeleton="fs_elephant")]
UNITS = [
    mm.unit("Hired Swords", attributes="sea_faring, mercenary_unit"),
    mm.unit("Pool Swords"),
    mm.unit("Good Mercs", "sellswords", attributes="sea_faring, mercenary_unit"),
    mm.unit("Mix", soldier=MIX % "    skeleton swords\n", lines="officer          swords\n"),
    mm.unit("Free Mix", soldier=MIX % ""),
    mm.unit("NE Ballista", category="siege", lines="engine           ballista\n"),
    mm.unit("New Ballista", category="siege", lines="engine           ballista\n"),
    mm.unit("Musketeers", pri=GUN.format(shot="musket_ball")),
    mm.unit("New Guns", pri=GUN.format(shot="musket_ball")),
    mm.unit("Other Guns", pri=GUN.format(shot="pistol_ball")),
    mm.unit("Elephants", category="cavalry", lines="mount            war elephant\n"),
    mm.unit("New Elephants", category="cavalry", lines="mount            war elephant\n"),
    mm.unit("Plain Archers", "archers"),
]
CARDS = {"ui/units/mercs/#Good_Mercs.tga": b"SAME-PICTURE", "ui/units/england/#Plain_Archers.tga": b"SAME-PICTURE",
         "ui/units/england/#Pool_Swords.tga": b"TWIN-PICTURE",
         "ui/units/mercs/#Hired_Swords.tga": b"TWIN-PICTURE",
         "ui/units/england/#Musketeers.tga": b"ELSE-PICTURE"}
mm.write(tmp / "One", UNITS, ENTRIES, {
    "descr_mount.txt": MOUNTS, "descr_sounds_weapons.txt": SOUND, **CARDS,
    "world/maps/campaign/imperial_campaign/descr_strat.txt": "campaign\timperial_campaign\n",
    "world/maps/campaign/imperial_campaign/descr_mercenaries.txt":
        "pool Somewhere\n\tregions A\n\tunit Pool Swords, exp 0 cost 100 replenish 0.1 - 0.2 max 1 initial 1\n"})
one = Mod(tmp / "One")


def found(code, mod=None):
    r = next(r for r in crashrules.RULES if r.code == code)
    return r.fn(mod or one)


print("c) Health")
f = found("unit.merc_no_skin")
check("one finding per model, naming who is hired, a campaign's own pool included",
      [x.what for x in f] == ["swords"] and "Hired Swords" in f[0].message and "Pool Swords" in f[0].message)
check("officers on a mixed unit", [x.what for x in found("unit.mixed_officers")] == ["Mix"])
f = found("unit.mixed_skeletons")
check("a model of another skeleton, only where one model drives them all",
      [x.what for x in f] == ["Mix"] and "archers" in f[0].message)
f = found("unit.same_card")
check("one card on units that look different, and not on two in the same model",
      [x.what for x in f] == ["Good Mercs|Plain Archers"])
check("no map and no buildings: the town rule has nothing to say", found("town.recruits_past_panel") == [])
_f, failed = crashrules.run(one)
check("no rule raises", failed == [])

print("b) the Unit Editor on a mixed unit")
d = edit.unit_detail(one, "Mix")
check("each model is a place of its own, the skeleton's too",
      [(x["slot"], x["level"], x["model"]) for x in d["soldier_slots"]]
      == [("soldiers#1", None, "swords"), ("soldiers#2", 0, "swords"), ("soldiers#3", 0, "archers")])
pl = edit.plan_edit(one, edit.EditRequest(unit="Mix", field_overrides={"armour_ug_models": "swords"}))
check("an armour line beside the block is refused", len(pl.errors) == 1 and "mixed unit" in pl.errors[0])
pl = edit.plan_edit(one, edit.EditRequest(unit="Mix", field_overrides={"soldiers": "40, 0, 1"}))
check("the count alone is a normal save", not pl.errors and "soldiers         40, 0, 1\n{" in pl.edu_block)

print("d) weapon sounds")
got = {u.type: (p.like, p.qualifier, p.why) for u, p in ws.missing(one)}
check("the same engine, the same shot, the same mount",
      got == {"New Ballista": ("NE Ballista", "", "engine"), "New Guns": ("Musketeers", "", "shot"),
              "New Elephants": ("Elephants", ":sec", "mount")})
check("Health says so", len(found("sound.weapon_unlisted")) == 3)
text = ws.add(SOUND, "New Ballista", "NE Ballista")
check("added at the end of the line, its comment and spacing kept",
      text == SOUND.replace("EE Ballista \t; bolts", "EE Ballista, New Ballista \t; bolts"))
check("never twice", ws.add(text, "New Ballista", "NE Ballista") == text)
check("the qualifier picks the line",
      ws.add(SOUND, "New Elephants", "Elephants", ":sec") == SOUND.replace("Elephants:sec", "Elephants:sec, New Elephants:sec"))

SRC_SOUND = "BANK: weapon_hit\r\n\tunit Pistoleers, Oddity\r\n\t\tfly\r\n\t\t\tevent\r\n\t\t\t\tShot\r\n\t\t\tend\r\n"
mm.write(tmp / "Two", [mm.unit("Pistoleers", "guns", pri=GUN.format(shot="pistol_x")),
                       mm.unit("Quiet Guns", "guns", pri=GUN.format(shot="pistol_x")),
                       mm.unit("Oddity", "guns")],
         [mm.entry("guns")], {"descr_mount.txt": MOUNTS, "descr_sounds_weapons.txt": SRC_SOUND,
                              "unit_models/guns.mesh": b"m", "unit_models/guns_england.texture": b"t",
                              "unit_models/guns_n.texture": b"n", "unit_sprites/guns.spr": b"s"})
(tmp / "One" / "data" / "sounds").mkdir()
for n in ("events.dat", "events.idx"):
    (tmp / "One" / "data" / "sounds" / n).write_bytes(b"compiled")
two = Mod(tmp / "Two")


def plan(unit):
    return transfer.plan_transfer(two, unit, one, transfer.TransferOptions(sound_mode="none"))


p = plan("Pistoleers")
check("a gun the source lists joins the destination's guns, whatever its shot",
      p.weapon_sounds == [("Musketeers", "")] and p.sound_compiled == ["sounds/events.dat", "sounds/events.idx"])
check("and the plan says so", "weapon sound: added beside 'Musketeers'" in p.summary())
check("one the source leaves out is left alone", plan("Quiet Guns").weapon_sounds == [])
odd = plan("Oddity")
check("one like nothing here is said, not guessed",
      odd.weapon_sounds == [] and any("Oddity has its own weapon sound" in w for w in odd.warnings))
sfile, dat = tmp / "One" / "data" / "descr_sounds_weapons.txt", tmp / "One" / "data" / "sounds" / "events.dat"
before = sfile.read_bytes()
rec = transfer.apply_transfer(p)
check("the transfer writes the line and takes the compiled sounds out",
      sfile.read_bytes() == before.replace(b"Musketeers, Elephants:pri", b"Musketeers, Elephants:pri, Pistoleers")
      and not dat.exists())
transfer.undo(rec["id"])
check("Undo puts both back", sfile.read_bytes() == before and dat.read_bytes() == b"compiled")

print("e) a modeldb with a broken entry")
good = [mm.entry(f"model_{i}") for i in range(6)]
bad = list(good)
bad[2] = bad[2].replace("7 england", "9 england")
mm.write(tmp / "Bad", [mm.unit("U", "model_4")], bad)
broken = Mod(tmp / "Bad")
try:
    broken.modeldb
    check("the editors' reader still refuses it", False)
except ModDataError:
    check("the editors' reader still refuses it", True)
view = broken.model_view
check("every other entry is there to look at",
      [e.name for e in view.entries] == [f"model_{i}" for i in (0, 1, 3, 4, 5)] and view.skipped == ["model_2"])
check("each with its own text", view.entries[2].raw.strip() == good[3].strip())
try:
    view.to_text()
    check("and it cannot be saved", False)
except ValueError:
    check("and it cannot be saved", True)
over = bmdb.overview(broken)
check("the Models list opens and names what it left out", over["count"] == 5 and over["skipped"] == ["model_2"])
check("a whole file is the same object both ways", one.model_view is one.modeldb and not hasattr(one.modeldb, "skipped"))
check("two bad ones in a row, and the last one",
      modeldb.parse_view(mm.modeldb(*[g.replace("7 england", "9 england") if i in (1, 2, 5) else g
                                      for i, g in enumerate(good)])).skipped[0] == "model_1")
one_db = mm.modeldb(*good)
check("a good file reads the same either way",
      [e.name for e in modeldb.parse_view(one_db).entries] == [e.name for e in modeldb.parse_text(one_db).entries])

print("f) ancillaries")
EDA = ("Ancillary first\n    Type Academic\n    Image a.tga\n    Description first_desc\n    EffectsDescription first_eff\n"
       "    Effect Command  1\n\nTrigger t1\n    WhenToTest CharacterTurnEnd\n    AcquireAncillary first chance  10\n")
pl = ancillaries.AncillaryPlan(mod=one, action="add", name="second")
out = ancillaries._plan_block(pl, EDA, {"edits": {"type": "Academic"}})
check("a new one goes after the last, before the triggers",
      [a.name for a in ancillaries.parse_text(out).ancillaries] == ["first", "second"]
      and out.index("Ancillary second") < out.index("Trigger t1"))

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
