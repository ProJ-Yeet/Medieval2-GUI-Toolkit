"""The slots a skeleton cannot do without (unittransfer/slotneeds.py, Phase 149i).

    python -m tests.test_slotneeds

1. The rules on made-up skeletons: the core, a group asked for only by one that has
   part of it, a blow and its blocked half, a mount's charge, a weapon's skeleton.
2. Before and after: what a unit did is still asked of it.
3. Held against the installed packs: a rule that a shipped skeleton breaks is a wrong
   rule, but for the gaps known to be real.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod  # noqa: E402
from unittransfer import animpack, skelslots, slotneeds as N  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


S = lambda text: {skelslots.slots_of(n)[0] for n in text.split()}
names = lambda rows, level=None: {skelslots.label(s) for s, (lv, _g) in rows.items() if level in (None, lv)}
MOVE = S("default stand_a_idle walk stand_a_to_walk walk_to_stand_a run stand_a_to_run run_to_stand_a walk_to_run run_to_walk die_forward_1 die_backward_1")

print("\n1) the rules")
check("every slot a rule names is a slot of the game", all(skelslots.slots_of(n) for g in N.GROUPS + N._MOUNTS
      for n in (*[x for w in g.when for x in w], *g.crash, *g.need)))
check("a skeleton that moves and stands lacks nothing", not N.missing(MOVE))
check("no stand_a_idle, no default: the game crashes", names(N.missing(MOVE - S("stand_a_idle default")), N.CRASH) == {"stand_a_idle", "default"})
check("no way to set off walking: it crashes; no walk_to_run: it slides",
      names(N.missing(MOVE - S("stand_a_to_walk")), N.CRASH) == {"stand_a_to_walk"} and N.missing(MOVE - S("walk_to_run")).popitem()[1][0] == N.NEED)
check("nobody has to shoot, but one who readies a bow has to let go of it",
      names(N.missing(MOVE | S("ready stand_a_to_ready ready_to_stand_a attack_missile_ready"))) == {"attack_missile_hold", "attack_missile_release"})
check("a man who charges needs the blow at its end", names(N.missing(MOVE | S("ready stand_a_to_ready ready_to_stand_a ready_to_charge charge charge_to_ready"))) == {"charge_attack"})
check("a horse needs a start, not a blow", names(N.missing(MOVE | S("charge"))) == {"stand_a_to_charge"})
blow = "eager_attack_centre_mid_a_stab"
check("a blow without its other half: never struck, or nothing shows when it is blocked; no crash",
      names(N.missing(MOVE | S(blow + "_success")), N.NEED) == {blow + "_fail"} and names(N.missing(MOVE | S(blow + "_fail")), N.NEED) == {blow + "_success"}
      and N.why("blow") != N.why("blocked") != N.why(""))
check("no walk or no run: he stays where he is, and that is said, not a crash; no way to stop does no harm",
      names(N.missing(MOVE - S("walk walk_to_stand_a run run_to_stand_a"), MOVE), N.CRASH) == {"walk", "run"}
      and N.missing(MOVE - S("walk"), MOVE).popitem()[1] == (N.CRASH, "stuck") and "crash" not in N.why("stuck"))
check("without his walk he is still a man, not a weapon", "stand_a_to_run" in names(N.missing(MOVE - S("walk stand_a_to_run")), N.CRASH))
beast = MOVE | S("charge stand_a_to_charge attack_mid_low_1 attack_mid_centre_1 attack_mid_high_1")
check("an elephant keeps the two blows it has for engines; without its tusks it only strikes less",
      names(N.missing(beast - S("attack_mid_low_1 attack_mid_centre_1 attack_mid_high_1"), beast), N.CRASH) == {"attack_mid_low_1", "attack_mid_high_1"}
      and names(N.missing(beast - S("attack_mid_centre_1"), beast), N.NEED) == {"attack_mid_centre_1"})
check("a horse has the middle one alone, and need not", not N.missing(MOVE | S("charge stand_a_to_charge attack_mid_centre_1")))
check("a crew that loads but has no push slides along beside its engine: nothing the game crashes on",
      {"push", "crew_stand_to_push"} <= names(N.missing(MOVE | S("crew_left crew_right")))
      and not names(N.missing(MOVE | S("push pull carry_walk crew_left")), N.CRASH))
check("a weapon's skeleton only follows: the core is all it needs", not N.missing(S("default stand_a_idle ready charge_attack")))

print("\n2) before and after")
check("the whole charge taken out of a man who charged: still asked for",
      "charge_attack" in names(N.missing(MOVE | S("ready stand_a_to_ready ready_to_stand_a"), S("ready charge_attack")), N.CRASH))
v = N.view(MOVE - S("stand_a_to_run"))
check("the page's list: what is lacking and why, and what must stay", [m["action"] for m in v["missing"]] == ["stand_a_to_run"]
      and v["missing"][0]["level"] == "crash" and v["missing"][0]["family"] == "stand" and v["missing"][0]["why"] and str(S("walk").pop()) in v["required"] and str(S("walk_to_stand_a").pop()) not in v["required"])

print("\n3) every skeleton of the installed packs")
KNOWN = {"mtw2_footman_abstract", "mtw2_hobbit_footman_abstract", "mtw2_ent_mace", "mtw2_ent_fast_mace", "mtw2_ent_slow_mace",
         "eur_dwarf_mace", "eur_dwarf_flail", "eur_dwarf_ballista", "mtw2_g_javelin",
         "eb_short_javelin_prec", "eb_fast_short_javelin_prec", "eb_slow_short_javelin_prec"}
places = [p for p in (_realmod.game(), _realmod.mods() / "Divide_and_Conquer_EUR") if (p / "data" / "animations" / "skeletons.dat").is_file()]
if not places:
    print("  SKIPPED: no installed packs")
for place in places:
    packs = animpack.for_data(place / "data")
    odd, seen = {}, 0
    for e in packs.skels.entries:
        seen += 1
        gone = names(N.missing(i for i, _s in packs.skeleton(e.name).filled()), N.CRASH)
        if gone and e.name.lower() not in KNOWN:
            odd[e.name] = sorted(gone)
    check(f"{place.name}: {seen} skeletons, none breaks a rule but the known gaps {odd or ''}", not odd)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
