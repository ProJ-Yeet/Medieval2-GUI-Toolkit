"""Phase 143a: M2EX's newer lines, read right and written back.

    python -m tests.test_m2ex_lines

1. ``fort <x> <y> [<type>] [faction <f>] [culture <c>] [permanent] [name <n>]``:
   every form reads, re-renders byte for byte, edits one line, and is only
   written on a mod marked as M2EX.
2. The campaign header: the three price multipliers and the permanent forts'
   free upkeep, and a new line of any kind put where the game's fixed order
   reads it.
3. The five ``requires`` conditions about a governor or a faction leader.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp
from unittransfer import buildings, campstrat, stratcamp, stratobj
from unittransfer.keyblock import write_text

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


CR = "\r\n"
CAMP = "imperial_campaign"
HEAD = ["campaign\t\timperial_campaign", "playable", "\tengland", "end",
        "unlockable", "end", "nonplayable", "\tslave", "end", ""]
TAIL = ["", "faction\tengland, balanced smith", "ai_label\t\tcatholic",
        "denari\t10000", "", "faction\tslave, default", "", "region London_Province",
        "farming_level 0", "famine_threat 0"]
DATES = ["start_date\t1080 summer", "end_date\t1530 winter", "timescale\t2.00"]
tmp = Path(_tmp.mkdtemp(prefix="ut_m2exlines_"))
made = 0


class FakeMod:
    def __init__(self, root, m2ex):
        self.root, self.data = root, root / "data"
        self.name, self.m2ex = root.name, m2ex


class Facts:
    def __init__(self, mod):
        self.mod, self.campaign, self.cm = mod, CAMP, None
        self.strat_rel = f"{campstrat.CAMPAIGN_DIR_REL}/{CAMP}/{campstrat.STRAT_NAME}"
        self.strat = campstrat.read_strat(mod, CAMP)


def make(header, forts=(), m2ex=True):
    global made
    made += 1
    root = tmp / f"mod{made}"
    d = root / "data" / campstrat.CAMPAIGN_DIR_REL / CAMP
    d.mkdir(parents=True)
    text = CR.join(HEAD + list(header) + TAIL + list(forts) + ["", "script",
                                                              "campaign_script.txt"]) + CR
    write_text(d / campstrat.STRAT_NAME, text, campstrat.ENCODING)
    mod = FakeMod(root, m2ex)
    return mod, Facts(mod), text


def lines(text):
    return text.split(CR)


# ---- 1) forts -----------------------------------------------------------------
print("\n1) the fort line")
FORTS = [
    "fort 1 2",
    "fort \t3 4 stone_fort_a culture northern_european ; a note",
    "fort 5 6 stone_fort_a culture northern_european permanent",
    "fort 7 8 stone_fort_a culture northern_european permanent name Black Gate",
    "fort 9 10 culture greek name Rauros",
    "fort 11 12 stone_fort_b faction england",
    "watchtower 13 14",
]
mod, facts, text = make(DATES, FORTS)
sf = facts.strat
f = [stratobj.read_spec(n) for n in sf.of_kind("fort")]
check("every form reads with no problem",
      len(f) == 6 and not any(n.problems for n in sf.of_kind("fort")))
check("permanent and the name are read",
      [(s.permanent, s.fort_name) for s in f]
      == [(False, ""), (False, ""), (True, ""), (True, "Black Gate"),
          (False, "Rauros"), (False, "")])
check("a culture with no type, and a faction in its place",
      (f[4].type, f[4].culture, f[5].type, f[5].faction)
      == ("", "greek", "stone_fort_b", "england"))
check("vanilla's two forms carry no new field",
      all(not {"permanent", "fort_name", "faction"} & set(n.fields)
          for n in sf.of_kind("fort")[:2]))
check("each renders back byte for byte",
      all(stratobj.render_line(sf.lines[n.start], s, s) == sf.lines[n.start]
          for n, s in zip(sf.of_kind("fort"), f)))


def plan(mod, facts, **body):
    return stratobj.plan(mod, facts, {"campaign": CAMP, "kind": "fort", **body})


def differ(text, p):
    a, b = lines(text), lines(p.text)
    return [(x, y) for x, y in zip(a, b) if x != y] if len(a) == len(b) else None


p = plan(mod, facts, at=[3, 4], permanent=True, fort_name="Black Gate")
check("made permanent and named: one line, its spacing and comment kept",
      not p.errors and differ(text, p) == [
          (FORTS[1], "fort \t3 4 stone_fort_a culture northern_european"
                     " permanent name Black Gate ; a note")])
p = plan(mod, facts, at=[7, 8], permanent=False, fort_name="")
check("and taken off again",
      not p.errors and differ(text, p) == [
          (FORTS[3], "fort 7 8 stone_fort_a culture northern_european")])
p = plan(mod, facts, at=[1, 2], permanent=True)
check("with neither type nor culture the type is written out, or the game "
      "would take `permanent` for the type",
      not p.errors and differ(text, p) == [
          (FORTS[0], "fort 1 2 wooden_fort permanent")])
p = plan(mod, facts, at=[11, 12], x=15)
check("a move leaves the faction form as it was",
      not p.errors and differ(text, p) == [
          (FORTS[5], "fort 15 12 stone_fort_b faction england")])
p = plan(mod, facts, at=[11, 12], permanent=True)
check("a faction runs to the end of the line, so permanent after it is refused",
      bool(p.errors))
p = plan(mod, facts, at=[11, 12], culture="greek", permanent=True)
check("a culture picked takes the faction's place",
      not p.errors and differ(text, p) == [
          (FORTS[5], "fort 11 12 stone_fort_b culture greek permanent")])
p = plan(mod, facts, at=[3, 4], fort_name="Gate, the Black")
check("a comma would cut the name short, so it is refused", bool(p.errors))
p = plan(mod, facts, action="add", x=20, y=21, region="London_Province",
         type="stone_fort_a", culture="greek", permanent=True, fort_name="New")
check("a new one is written with both",
      not p.errors and "fort 20 21 stone_fort_a culture greek permanent name New"
      in lines(p.text))

row = stratobj.view(facts)["rows"][3]
check("the panel gets both", row["permanent"] is True
      and row["fort_name"] == "Black Gate")

half = dict(action="add", x=20, y=21, region="London_Province", culture="greek")
check("M2EX reads a fort with a culture and no type, so nothing is said of it",
      not any(x["code"] == "fort.half" for x in plan(mod, facts, **half).findings))

old, oldfacts, oldtext = make(DATES, FORTS, m2ex=False)
check("not M2EX: that one is still pointed out",
      any(x["code"] == "fort.half" for x in plan(old, oldfacts, **half).findings))
check("not M2EX: adding either is refused",
      bool(plan(old, oldfacts, at=[3, 4], permanent=True).errors)
      and bool(plan(old, oldfacts, at=[3, 4], fort_name="x").errors))
p = plan(old, oldfacts, at=[7, 8], x=30)
check("not M2EX: one that is there is said and still moves",
      not p.errors and any(x["code"] == "fort.m2ex" for x in p.findings))
check("not M2EX: vanilla's forms are saved with no word about M2EX",
      not any(x["code"] == "fort.m2ex"
              for x in plan(old, oldfacts, at=[3, 4], x=31).findings))

swapped = campstrat.parse_strat(CR.join(HEAD + DATES + TAIL + [
    "fort 1 2 england northern_european stone_fort_a"]) + CR)
n = swapped.of_kind("fort")[0]
check("words the game does not read are named, and the place is still read",
      n.problems and (n.get("x"), n.get("y")) == (1, 2)
      and "northern_european stone_fort_a" in str(n.problems[0]))

# ---- 2) the header --------------------------------------------------------------
print("\n2) the campaign header")
#: the order the game reads the header in; a line out of it is not read
ORDER = ("start_date", "end_date", "timescale", "marian_reforms_disabled",
         "rebelling_characters_active", "gladiator_uprising_disabled",
         "night_battles_enabled", "show_date_as_turns", "brigand_spawn_value",
         "pirate_spawn_value", "restrict_autoresolve", "free_upkeep_forts",
         "free_upkeep_forts_permanent")
MULTS = ("unit_cost_multiplier", "unit_upkeep_multiplier", "building_cost_multiplier")


def words(text):
    return [w for _i, w in stratcamp.header_words(campstrat.parse_strat(text))
            if w in ORDER + MULTS]


def in_order(text):
    w = [ORDER.index(x) if x in ORDER else len(ORDER) for x in words(text)]
    return w == sorted(w)


def save(mod, facts, values=None, flags=()):
    return stratcamp.plan_campaign(mod, facts, {
        "campaign": CAMP, "what": "globals", "values": values or {},
        "flags": list(flags)})


FULL = DATES + ["night_battles_enabled", "brigand_spawn_value 20",
                "pirate_spawn_value 28", "restrict_autoresolve",
                "free_upkeep_forts 3"]
mod, facts, text = make(FULL)
p = save(mod, facts, {"unit_cost_multiplier": "1.5", "building_cost_multiplier": "0.75",
                      "free_upkeep_forts_permanent": "5"}, ["night_battles_enabled"])
check("three new lines, under free_upkeep_forts and in order",
      not p.errors and in_order(p.text)
      and words(p.text)[-4:] == ["free_upkeep_forts", "free_upkeep_forts_permanent",
                                 "unit_cost_multiplier", "building_cost_multiplier"])
check("and nothing else moved",
      not p.errors and [x for x in lines(p.text) if "_multiplier" not in x
                        and "_permanent" not in x] == lines(text))
p = save(mod, facts, {}, ["night_battles_enabled", "show_date_as_turns"])
check("a flag turned on goes above the spawn values, where the game reads it",
      not p.errors and "show_date_as_turns" in words(p.text) and in_order(p.text))
p = save(mod, facts, {}, ["night_battles_enabled", "marian_reforms_disabled",
                          "rebelling_characters_active"])
check("and above the flags that come after it",
      not p.errors and len(words(p.text)) == len(words(text)) + 2
      and in_order(p.text))
mod2, facts2, text2 = make(DATES + ["pirate_spawn_value 28", "restrict_autoresolve"])
p = save(mod2, facts2, {"brigand_spawn_value": "9", "free_upkeep_forts": "2",
                        "unit_upkeep_multiplier": "2"})
check("each new value goes to its own place", not p.errors and words(p.text) == [
    "start_date", "end_date", "timescale", "brigand_spawn_value",
    "pirate_spawn_value", "restrict_autoresolve", "free_upkeep_forts",
    "unit_upkeep_multiplier"])
early, efacts, etext = make(DATES + ["unit_cost_multiplier 1.25",
                                     "brigand_spawn_value 20"])
p = save(early, efacts, {}, ["night_battles_enabled"])
check("multipliers written right under timescale stay in front of a new flag",
      not p.errors and words(p.text)[2:] == ["timescale", "unit_cost_multiplier",
                                             "night_battles_enabled",
                                             "brigand_spawn_value"])
p = save(early, efacts, {"unit_cost_multiplier": "1.50"})
check("one is changed in place", not p.errors and differ(etext, p) == [
    ("unit_cost_multiplier 1.25", "unit_cost_multiplier 1.50")])
p = save(early, efacts, {"unit_cost_multiplier": ""})
check("and blank takes the line out", not p.errors
      and [x for x in lines(etext) if "_multiplier" not in x] == lines(p.text))
check("one that is not a number is refused, one below zero is warned",
      bool(save(early, efacts, {"unit_cost_multiplier": "lots"}).errors)
      and not save(early, efacts, {"unit_cost_multiplier": "-1"}).errors
      and bool(save(early, efacts, {"unit_cost_multiplier": "-1"}).warnings))
vals = stratcamp.campaign_detail(efacts)
check("the panel gets the value and whether the mod is M2EX",
      vals["values"]["unit_cost_multiplier"] == "1.25" and vals["m2ex"] is True)
plain, pfacts, ptext = make(FULL, m2ex=False)
check("not M2EX: a new multiplier is refused, the rest saves",
      bool(save(plain, pfacts, {"unit_cost_multiplier": "2"},
                ["night_battles_enabled"]).errors)
      and not save(plain, pfacts, {"brigand_spawn_value": "21"},
                   ["night_battles_enabled"]).errors)

# ---- 3) the conditions ----------------------------------------------------------
print("\n3) the requires conditions")
CLAUSE = ("factions { england, } and governor_trait GoodCommander >= 2 or not "
          "governor_ancillary Smith and governor_attribute Chivalry > 3 and "
          "faction_leader_trait Brave = 1 and faction_leader_attribute Piety <= 4")
terms = buildings.parse_clause(CLAUSE)
check("each reads as its own kind",
      [t.kind for t in terms] == ["factions", "governor_trait", "governor_ancillary",
                                  "governor_attribute", "faction_leader_trait",
                                  "faction_leader_attribute"])
check("with its name, comparison and number",
      terms[1].values == ["GoodCommander", ">=", "2"]
      and terms[2].values == ["Smith"] and terms[2].negate)
check("and the clause comes back byte for byte",
      buildings.clause_text(terms) == CLAUSE)
odd = buildings.parse_clause("governor_trait GoodCommander 2")
check("one with a word missing is kept as it was written",
      odd[0].kind == "raw" and buildings.clause_text(odd)
      == "governor_trait GoodCommander 2")
check("every one has a tooltip", all(buildings.CONDITION_HELP.get(k)
                                     for k in buildings.M2EX_CONDITIONS))


# ---- 4) a campaign taken to a mod that is not M2EX --------------------------------
print("\n4) a campaign imported into a mod that is not M2EX")
from types import SimpleNamespace  # noqa: E402

from unittransfer import campimport  # noqa: E402

src, sfacts, stext = make(FULL + ["free_upkeep_forts_permanent 5",
                                  "unit_cost_multiplier 1.5"], FORTS)


def imported(m2ex):
    d = SimpleNamespace(units={}, trade=set(), cultures=set(), levels={}, traits={},
                        ancillaries={}, abilities=set(), models=set(), ai_labels={"catholic", "default"},
                        guard_for=lambda s: "", label_for=lambda s: "default")
    p = campimport.ImportPlan.__new__(campimport.ImportPlan)
    p.__dict__.update(name="imperial_campaign", folder="x", dst=SimpleNamespace(
        name="Dst", m2ex=m2ex), units=[], warnings=[], errors=[], changes=[], texts={},
        labels={})
    return campimport._plan_strat(p, sfacts.strat, d, {}, {}, {}), p


try:
    out, p = imported(False)
    check("the multipliers stay behind, and the forts go back to the original form",
          not p.errors and "multiplier" not in out and "permanent" not in out
          and "Black Gate" not in out and len(campstrat.parse_strat(out).of_kind("fort")) == 6)
    out, p = imported(True)
    check("into an M2EX mod every line but the campaign's name comes as it was",
          lines(out)[1:] == lines(stext)[1:])
except AttributeError as exc:
    check(f"the import runs ({exc})", False)

print()
print("ALL PASSED" if all(ok) else f"{ok.count(False)} FAILED", f"({len(ok)} checks)")
sys.exit(0 if all(ok) else 1)
