"""An imported campaign's garrisons are checked like its armies (2026-12-30).

    python -m tests.test_campimport_garrison

A town's own block may hold a ``garrisoned_army`` (Espartan's Big Map has 3,000
such regiments). A regiment of a unit the destination does not have is left out
or changed for the one asked, in a garrison as in an army, and a garrison with
nobody left loses its keyword too.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from unittransfer import campimport, campstrat  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def town(region, *units):
    held = "\tgarrisoned_army\n" + "".join(f"\tunit\t{u}\t\t\texp 0 armour 0 weapon_lvl 0\n" for u in units) if units else ""
    return (f"settlement\n{{\n\tlevel town\n\tregion {region}\n\tpopulation 400\n\tfaction_creator england\n{held}"
            "\tbuilding\n\t{\n\t\ttype core_building wooden_pallisade\n\t}\n}\n")


STRAT = ("campaign\t\timperial_campaign\nplayable\n\tengland\nend\nunlockable\nend\nnonplayable\nend\n\n"
         "start_date\t1080 summer\nend_date\t1530 winter\ntimescale\t2.00\n\n"
         "faction\tengland, balanced smith\nai_label\t\tdefault\ndenari\t5000\n"
         + town("Both", "Known", "Strange", "Strange") + town("Nobody", "Strange", "Odd") + town("Bare")
         + "character\tHarry, named character, male, leader, age 30, x 1, y 5\narmy\n"
           "unit\t\tKnown\t\t\t\texp 0 armour 0 weapon_lvl 0\nunit\t\tStrange\t\t\t\texp 0 armour 0 weapon_lvl 0\n")


def imported(**body):
    d = SimpleNamespace(units={"known": "Known", "stand in": "Stand In"}, trade=set(), cultures=set(), levels={}, traits={},
                        ancillaries={}, abilities=set(), models=set(), ai_labels={"default"},
                        guard_for=lambda s: "", label_for=lambda s: "default")
    p = campimport.ImportPlan(name="imperial_campaign", folder="x", dst=SimpleNamespace(name="Dst", m2ex=True))
    sf = campstrat.parse_strat(campimport._plan_strat(p, campstrat.parse_strat(STRAT), d, {}, {}, body))
    held = {str(s.get("region")): [u.name for u in sf.children_of(s, "garrison")] for s in sf.of_kind("settlement")}
    return p, sf, held


print("1) a unit the mod does not have")
p, sf, held = imported()
check(f"leaves the garrison, and the one it has stays {held['Both']}", held["Both"] == ["Known"])
check("a garrison with nobody left goes altogether", held["Nobody"] == []
      and sum(ln.strip() == "garrisoned_army" for ln in sf.lines) == 1)
check("the towns and their buildings stay", len(sf.of_kind("settlement")) == 3 and len(sf.of_kind("building")) == 3)
check("the army is treated as before", [u.name for u in sf.of_kind("unit")] == ["Known"])
row = {u["unit"]: u for u in p.units}
check("the plan counts every regiment of it, garrisons and armies", row.get("Strange", {}).get("count") == 4
      and row.get("Odd", {}).get("count") == 1 and row["Strange"]["how"] == "left out")
check("and says how many were left out", any("5 regiment(s)" in c for c in p.changes))

print("\n2) another one chosen for it")
p, sf, held = imported(units={"Strange": "Stand In"})
check("takes its place in the garrisons too", held["Both"] == ["Known", "Stand In", "Stand In"] and held["Nobody"] == ["Stand In"])

print("\n3) a campaign with nothing strange in it")
STRAT = STRAT.replace("Strange", "Known").replace("Odd", "Known")
p, sf, held = imported()
check("comes with its garrisons as they were", sf.lines[1:] == campstrat.parse_strat(STRAT).lines[1:] and not p.units)

print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else f'{len(ok) - sum(ok)} FAILED'}")
sys.exit(0 if all(ok) else 1)
