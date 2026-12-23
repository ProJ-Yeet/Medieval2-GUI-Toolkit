"""140: the M2EX add-ons on the Scripts screen (scriptaddons.py): what goes into the
mod, what is worked out of it, what is refused. The scripts themselves run in
test_addons_nut.js, against a stand-in for the game."""
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import _minimod
from unittransfer import scriptaddons as sa, scripts
from unittransfer.mod import Mod

fails = 0


def ok(what, cond, more=""):
    global fails
    print(("ok   " if cond else "FAIL ") + what + (f"  {more}" if not cond else ""))
    fails += 0 if cond else 1


def refused(addon, mod, values, word):
    try:
        sa.plan(addon, mod, "install", values)
        return False
    except ValueError as e:
        return word in str(e) or str(e)


tmp = Path(tempfile.mkdtemp(prefix="ut_p140_"))
try:
    camp = "world/maps/campaign/imperial_campaign/"
    data = _minimod.write(tmp / "game" / "mods" / "m", [_minimod.unit("Town Militia"), _minimod.unit("Sergeants"),
                                                        _minimod.unit("Knights", category="cavalry")], [], {
        camp + "descr_strat.txt": "campaign imperial_campaign\r\n",
        camp + "descr_events.txt": "event\thistoric\tfirst_windmill\r\ndate\t50\r\n\r\nevent\thistoric\tgunpowder\r\ndate\t20 30\r\n"
                                   "\r\nevent\tearthquake\tno_text_here\r\ndate\t5\r\nposition\t1, 1\r\n",
        "text/historic_events.txt": "\ufeff{FIRST_WINDMILL_TITLE}The \"First\" | Windmill\r\n{FIRST_WINDMILL_BODY}x\r\n{GUNPOWDER_TITLE}Gunpowder\r\n".encode("utf-16-le")})
    (tmp / "game" / "script").mkdir()                       # the game has a script folder of its own
    mod = Mod(data.parent)
    addons = {a.key: a for a in sa.ADDONS}
    new = ["army_sort", "upcoming_events", "recruit_filter", "fort_recruit", "unit_upgrade"]
    ok("they are on the list, for M2EX only", all(addons[k].game == "medieval2" for k in new))
    lines = {"unit_upgrade": {"UU_LINES": ["Town Militia > Sergeants"]}}
    for k in new:
        a = addons[k]
        p = sa.plan(a, mod, "install", lines.get(k, {}))
        files = sorted(Path(f).relative_to(data.parent).as_posix() for f in p.writes)
        want = sorted([f"script/modules/{k}.nut"] + ([f"script/ui/{k}_ui.nut"] if a.window else []))
        ok(f"{k}: into the mod's own folder", files == want, files)
        for f, b in p.writes.items():
            Path(f).parent.mkdir(parents=True, exist_ok=True)
            Path(f).write_bytes(b)
        r = sa.row(a, mod)
        ok(f"{k}: then read back as installed", r["installed"] and not r["error"], r)
        ok(f"{k}: its settings are all in the script", set(r["values"]) >= {s.var for s in a.settings}, r["values"])
        out = sa.plan(a, mod, "remove", {})
        ok(f"{k}: and taken out whole", sorted(Path(f).relative_to(data.parent).as_posix() for f in out.deletions) == want, out.deletions)
        ok(f"{k}: says whose idea it is", "bambaryla-mods" in a.text())

    text = (data.parent / "script/modules/upcoming_events.nut").read_text("utf-8")
    ok("the events come out of the campaign, titles and all",
       'local UE_EVENTS = ["5|5|No text here", "20|30|Gunpowder", "50|50|The First Windmill"]' in text, [l for l in text.splitlines() if "UE_EVENTS =" in l])
    ok("a changed setting keeps the events", "UE_SHOWN = 3" in (t := next(v for f, v in sa.plan(addons["upcoming_events"], mod, "install", {"UE_SHOWN": 3}).writes.items()
       if f.endswith("upcoming_events.nut")).decode()) and "Gunpowder" in t)
    page = {"UE_ENABLED": "false", "UE_SHOWN": "4"}          # as the page sends them
    t = next(v for f, v in scripts.plan_addon(mod, "upcoming_events", "install", page).writes.items() if f.endswith("upcoming_events.nut")).decode()
    ok("a tick and a number arrive as text and are read as what they are", "UE_ENABLED = false" in t and "UE_SHOWN = 4" in t,
       [l for l in t.splitlines() if l.startswith("local UE_")][:2])
    t = scripts.plan_addon(mod, "unit_upgrade", "install", {"UU_LINES": ["Town Militia > Sergeants"], "UU_PRICE": "1.5", "UU_LOSS": "0"}).writes
    t = next(v for f, v in t.items() if f.endswith("unit_upgrade.nut")).decode()
    ok("a price with a fraction too", "UU_PRICE = 1.5" in t and "UU_LOSS = 0" in t)
    try:
        scripts.plan_addon(mod, "upcoming_events", "install", {"UE_SHOWN": "many"})
        ok("a word for a number is refused", False)
    except ValueError as e:
        ok("a word for a number is refused", "whole number" in str(e), e)
    up = addons["unit_upgrade"]
    for what, given, word in (("no steps", [], "at least one"), ("a step without an arrow", ["Town Militia"], "write a step"),
                              ("a unit that is not there", ["Town Militia > Nobody"], "no unit type"), ("a foot unit into a mounted one", ["Sergeants > Knights"], "cavalry"),
                              ("two next units", ["Town Militia > Sergeants", "Town Militia > Town Militia"], "two next")):
        got = refused(up, mod, {"UU_LINES": given}, word)
        ok(f"unit upgrades: {what} is refused", got is True, got)
    ok("unit upgrades: left alone, it asks for the steps", refused(up, mod, {}, "at least one") is True)
    ok("army sort: an order with a kind missing is refused", refused(addons["army_sort"], mod, {"AS_ORDER": ["spear"]}, "each of these once") is True)
    ok("army sort: a correction for no unit is refused", refused(addons["army_sort"], mod, {"AS_FIXED": ["Nobody = gun"]}, "a unit type of this mod") is True)
    (data / camp / "descr_events.txt").write_text("; none\r\n")
    ok("no events, nothing to put in", refused(addons["upcoming_events"], Mod(data.parent), {}, "no dated events") is True)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("FAILED" if fails else "all passed", fails or "")
sys.exit(1 if fails else 0)
