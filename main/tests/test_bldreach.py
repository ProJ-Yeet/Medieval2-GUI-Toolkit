"""What a building's bonuses reach (unittransfer/bldreach.py): which units, and why not the others; what a discount takes off.

    python -m tests.test_bldreach

Made-up units and buildings, so it needs no mod.
"""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from unittransfer import bldreach as r  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def unit(name, category, cls, weapon="melee_blade", attributes=(), armour="0, 1, 2", own=("england",)):
    pri = f"5, 2, no, 0, 0, melee, {weapon}, piercing, spear, 25, 1"
    return NS(type=name, dictionary=name, category=category, class_type=cls, attributes=list(attributes), ownership=list(own),
              raw=f"type {name}\r\nstat_pri          {pri}\r\narmour_ug_levels  {armour} ; from the smith\r\nstat_cost  1, 575, 160, 95, 75, 575, 4, 55\r\n")


knights = unit("Knights", "cavalry", "heavy")
hobilars = unit("Hobilars", "cavalry", "light", armour="0")
bows = unit("Bowmen", "infantry", "missile", "missile_mechanical", armour="0, 3")
horse_bows = unit("Horse Archers", "cavalry", "missile", "missile_mechanical", own=("turks",))
guns = unit("Gunners", "infantry", "missile", "missile_gunpowder", ["sea_faring", "gunpowder_unit"])
catapult = unit("Catapult", "siege", "missile", "artillery_mechanical")
cog = unit("Cog", "ship", "light", "no")
every = [knights, hobilars, bows, horse_bows, guns, catapult, cog]
gets = lambda kw, value=1: [u.type for u in every if not r.why_not(u, kw, value)]

print("\n1) who gets what")
check("heavy_cavalry_bonus: cavalry of class heavy", gets("heavy_cavalry_bonus") == ["Knights"])
check("cavalry_bonus: all cavalry", gets("cavalry_bonus") == ["Knights", "Hobilars", "Horse Archers"])
check("archer_bonus: missile infantry, not horse archers", gets("archer_bonus") == ["Bowmen", "Gunners"])
check("gun_bonus: by the attribute", gets("gun_bonus") == ["Gunners"])
check("navy_bonus: ships", gets("navy_bonus") == ["Cog"])
check("recruits_exp_bonus: all but ships", gets("recruits_exp_bonus") == [u.type for u in every[:-1]])
check("recruits_morale_bonus: everyone", len(gets("recruits_morale_bonus")) == len(every))
check("weapon_missile_mechanical: bows, on foot and mounted", gets("weapon_missile_mechanical") == ["Bowmen", "Horse Archers"])
check("weapon_projectile: guns and all artillery, no bows", gets("weapon_projectile") == ["Gunners", "Catapult"])
check("armour 1: those whose first upgrade is at 1", "Knights" in gets("armour", 1) and "Bowmen" not in gets("armour", 1) and "Hobilars" not in gets("armour", 9))
check("armour 3 reaches the bowmen", "Bowmen" in gets("armour", 3))

print("\n2) why not")
check(str(r.why_not(hobilars, "heavy_cavalry_bonus")), "light" in r.why_not(hobilars, "heavy_cavalry_bonus"))
check(str(r.why_not(bows, "armour", 1)), "3" in r.why_not(bows, "armour", 1))
check(str(r.why_not(bows, "weapon_melee_blade")), "missile_mechanical" in r.why_not(bows, "weapon_melee_blade"))
horse_bows.ownership.append("slave")
mod = NS(faction_cultures={"england": "northern_european", "turks": "middle_eastern", "slave": "northern_european"}, loc={}, edu=NS(units=every))
a = r.affected(mod, "cavalry_bonus", "northern_european")
check("only the culture's own units are asked about, not all the rebels have", [u["type"] for u in a["units"]] == ["Knights", "Hobilars"] and all(u["type"] != "Horse Archers" for u in a["others"]))
check("each of the others has a reason", a["others"] and all(u["why"] for u in a["others"]))
try:
    r.affected(mod, "law_bonus")
    check("a bonus that is not for units is refused", False)
except ValueError as e:
    check(f"a bonus that is not for units is refused: {e}", True)
check("what a unit costs", r.cost_of(knights) == 575)

print("\n3) discounts")
cap = lambda kw, args: NS(keyword=kw, args=args)
line = lambda name, levels=(), **extras: NS(name=name, extras=extras, blocks=[NS(name=n, capabilities=c, faction_capabilities=[]) for n, c in levels])
lines = [line("guild_masons_guild", [("lodge", [cap("construction_cost_bonus_stone", "bonus 15"), cap("construction_time_bonus_other", "bonus 50"), cap("law_bonus", "bonus 1")]),
                                     ("twice", [cap("construction_cost_bonus_stone", "bonus 5"), cap("construction_cost_bonus_stone", "bonus 35")])]),
         line("barracks", [("town_watch", [cap("law_bonus", "bonus 1")])]), line("temple_cat"), line("core_building", classification="military"), line("roads", classification="infrastructure")]
edb = NS(buildings=lines, get=lambda n: next((b for b in lines if b.name == n), None))
d = r.discounts(NS(edb=edb), "barracks", str.title)
check("the levels that take something off, and no other", [(x["level"], x["label"], x["cost"], x["time"]) for x in d["levels"]] == [
    ("lodge", "Lodge", {"stone": 15}, {"other": 50}), ("twice", "Twice", {"stone": 35}, {})])
check("a line's class, by its name or as it says", [r.class_of(b) for b in lines] == ["", "other", "religious", "defensive", "other"])

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
