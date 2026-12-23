"""Stats from tags, on Unit Sheets (137).

    tags      a pick wins over a guess; a guess comes from a body everybody agrees on
    tables    fitted, they say what the mod's own units say; a number is its base plus
              its rows, with the reasons
    prices    follow the mod's own scale, and better never costs less
    drafts    staged through the sheet, applied by the sheet, first values kept

    python -m tests.test_sheet_tags
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _minimod as mm, _tmp  # noqa: E402
from unittransfer import config, sheet_native, sheet_tags as st, transfer, unit_sheets as sheets  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return cond


tmp = Path(_tmp.mkdtemp(prefix="ut_137_"))
config.CONFIG_DIR = tmp / "cfg"
config.BACKUP_DIR = tmp / "cfg" / "backups"
config.SETTINGS_PATH = tmp / "cfg" / "settings.json"
config.LOG_PATH = tmp / "cfg" / "transfers.json"
config.CONFIG_DIR.mkdir()

ARMOUR = {"none": 0, "chainmail": 4, "plate": 8}
TRAINING = {"militia": (0, 0), "professional": (3, 2), "elite": (6, 5)}
WEAPON = {"sword": 0, "axe": 2}


def unit(name, arm, train, weapon="sword", shield=0, extra=0, sec=False):
    atk, mor = 5 + TRAINING[train][0] + WEAPON[weapon] + extra, 4 + TRAINING[train][1]
    a, d = ARMOUR[arm], 3 + TRAINING[train][0] // 3
    cost = 10 * (atk + 1 + a + d + shield + mor)
    second = f"stat_sec         {3 + TRAINING[train][0]}, 1, no, 0, 0, melee, melee_blade, piercing, knife, 25, 1\n" if sec else ""
    return mm.unit(name, pri=f"{atk}, 2, no, 0, 0, melee, melee_blade, slashing, {weapon}, 25, 1", lines=second
                   + f"stat_pri_armour  {a}, {d}, {shield}, metal\nstat_mental      {mor}, normal, trained\n"
                   f"stat_cost        1, {cost}, {cost // 2}, 50, 50, {cost}, 4, 10\n")


SPEC = [(f"{a} {t} {w} {n}", a, t, w, sh) for a in ARMOUR for t in TRAINING for w in WEAPON for n, sh in ((1, 0), (2, 4))]
UNITS = [unit(*s) for s in SPEC] + [unit("Odd One", "plate", "elite", extra=20), unit("Untagged", "none", "militia"),
                                    unit("Twin", "plate", "elite"), unit("Two Blades", "none", "elite", sec=True)]
mm.write(tmp / "M", UNITS, [mm.entry("swords")], {"descr_mount.txt": ""})
mod = Mod(tmp / "M")
EDU = mod.edu_path
raw = EDU.read_bytes()


def call(action, **body):
    return st.service(mod, "tags_" + action, dict(body, revision=sheets.revision(sheets.load_project(mod))))


def refused(what):
    try:
        what()
    except sheets.SheetError as e:
        return str(e)
    return ""


row = lambda v, uid: next(r for r in v["rows"] if r["id"] == uid)          # noqa: E731

print("tags")
v = call("load")
check("facts are read off the unit", row(v, "none militia axe 1")["facts"] == {"Weapon": "axe", "Fights as": "infantry", "Mount": "on foot"})
check("nothing is worked out before there are tables", all(not r["want"] for r in v["rows"]))
check("tables need something to go on", "at least 5" in refused(lambda: call("fit")))
for a in ARMOUR:
    call("set", ids=[s[0] for s in SPEC if s[1] == a], group="Armour", value=a)
for t in TRAINING:
    v = call("set", ids=[s[0] for s in SPEC if s[2] == t], group="Training", value=t)
v = call("set", ids=["Odd One"], group="Armour", value="plate")
v = call("set", ids=["Odd One", "Two Blades"], group="Training", value="elite")
v = call("set", ids=["Two Blades"], group="Armour", value="none")
check("a value of one's own joins its list", "sharpshooter" in dict(call("set", ids=["Twin"], group="Training", value="sharpshooter")["groups"])["Training"])
v = call("set", ids=["Twin"], group="Training", value="")
check("a pick taken off is gone", row(v, "Twin")["tags"] == {})
check("an unknown unit or group is refused", refused(lambda: call("set", ids=["Nobody"], group="Armour", value="none"))
      and refused(lambda: call("set", ids=["Twin"], group="Shoes", value="none")))
check("a page behind the project is refused", "changed" in refused(lambda: st.service(mod, "tags_fit", {"revision": "old"})))

print("guesses")
p = sheets.load_project(mod)
u = lambda *names: [{"unit": n, "name": n, "mod": "M", "model": "x"} for n in names]        # noqa: E731
p["units"]["Untagged"] = {"annotations": {"Unit Race": "Dwarf"}}
m, n = st.guess(mod, p, {"bodies": [u("Odd One", "Twin"), u("plate elite axe 1", "none militia axe 1", "Untagged")], "same": []})
check("a unit in a tagged unit's body takes its tags, and says whose",
      m["guesses"]["Twin"] == {"Armour": ["plate", "Odd One"], "Training": ["elite", "Odd One"]})
check("one body tagged two ways guesses nothing", set(m["guesses"]["Untagged"]) == {"People"})
check("the people come from the sheet's Unit Race", m["guesses"]["Untagged"]["People"] == ["Dwarf", "Unit Race"] and n == 3)
m["tags"]["Twin"] = {"Armour": "none"}
check("a pick wins over a guess", st.effective(m, "Twin") == {"Armour": ("none", ""), "Training": ("elite", "Odd One")})

print("tables")
v = call("fit")
worth = lambda g, val, s: v["tables"].get(g, {}).get(val, {}).get(s, 0)                      # noqa: E731
check("mail over cloth, plate over mail: what the mod's units say",
      worth("Armour", "plate", "armor") - worth("Armour", "none", "armor") in (7, 8)
      and worth("Armour", "chainmail", "armor") - worth("Armour", "none", "armor") in (3, 4))
check("an axe over a sword, though nobody tagged a weapon", worth("Weapon", "axe", "attack") - worth("Weapon", "sword", "attack") in (1, 2))
check("armour is not said to teach anybody courage", all("morale" not in x for x in v["tables"]["Armour"].values()))
r = row(v, "plate militia axe 2")
check("a number is its base and its rows", r["want"]["attack"] == sum(x[1] for x in r["why"]["attack"])
      and any(x[0] == "Training: militia" for x in r["why"]["attack"]))
check("most units stay as they are, near enough",
      sum(abs(x["want"]["attack"] - x["now"]["attack"]) <= 1 for x in v["rows"] if x["want"]) >= 0.9 * len(SPEC))
check("the one that stands out is first in line", max((x for x in v["rows"]), key=lambda x: x["off"])["id"] == "Odd One")
check("no shield and no second weapon is invented",
      "shield" not in row(v, "plate elite axe 1")["want"] and "sec_attack" not in r["want"] and "sec_attack" in row(v, "Two Blades")["want"])
v = call("table", group="Armour", value="plate", stat="armor", number=9)
check("a row is the user's to change", worth("Armour", "plate", "armor") == 9)
check("only a stat, only a number", refused(lambda: call("table", group="Armour", value="plate", stat="cost", number=1))
      and refused(lambda: call("table", group="Armour", value="plate", stat="armor", number="lots")))
v = call("fit")

print("prices")
rows = {r["id"]: r for r in v["rows"]}
check("the mod's own scale, near enough",
      all(abs(rows[s[0]]["want"]["recruit_cost"] - rows[s[0]]["now"]["recruit_cost"]) <= 40 for s in SPEC))
rule = {"lines": {}, "any": (1.0, 0.5), "low": 10, "high": 100000, "keep": 0.5}
check("better never costs less", st.price(rule, {"rides": 0, "shoots": 0, "size": 60, "attack": 9})["recruit_cost"]
      > st.price(rule, {"rides": 0, "shoots": 0, "size": 60, "attack": 5})["recruit_cost"])
check("and can be left alone", "recruit_cost" not in row(call("load", prices=False), "Odd One")["want"])

print("drafts")
check("the mod is untouched so far", EDU.read_bytes() == raw)
want = rows["Odd One"]["want"]["attack"]
v = call("stage", ids=["Odd One"])
check("staged as the sheet's own drafts", sheets.load_project(mod)["draft"]["Odd One"]["attack"] == want and v["staged"]["units"] == 1
      and row(v, "Odd One")["first"] and EDU.read_bytes() == raw)
check("a second fit still hears the first numbers", row(call("fit"), "Odd One")["want"]["attack"] == want)
v = call("first", ids=["Odd One"])
check("back to the first values", row(v, "Odd One")["now"]["attack"] == rows["Odd One"]["now"]["attack"] and not row(v, "Odd One")["first"])
check("a unit that would not change is said", "none of these" in refused(lambda: call("first", ids=["Odd One"])))
call("stage", ids=["Odd One"])
p = sheets.load_project(mod)
rec = sheet_native.apply(mod, p, sheet_native.preview(mod, p)["plan_token"])
check("the sheet's apply writes it", Mod(tmp / "M").edu.by_type()["Odd One"].stat_pri[0] == str(want))
transfer.undo(rec["id"])
check("and its Undo takes it back", EDU.read_bytes() == raw)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
