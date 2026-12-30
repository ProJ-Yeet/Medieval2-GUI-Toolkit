"""A faction's starting armies changed to its own units (2026-12-25).

    python -m tests.test_ownarmies
"""
import http.client
import json
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests import _minimod, _realmod                              # noqa: E402
from tests._tmp import mkdtemp                                    # noqa: E402
from unittransfer import campstrat, config, factionaudit, ownarmies, transfer   # noqa: E402
from unittransfer.mod import Mod                                  # noqa: E402

tmp = Path(mkdtemp(prefix="ut_ownarm_"))
config.SETTINGS_PATH, config.LOG_PATH, config.BACKUP_DIR = tmp / "s.json", tmp / "log.json", tmp / "backups"
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


U = _minimod.unit
GEN = "sea_faring, general_unit"
units = [
    U("Archers", owner="russia"), U("Archers (novgorod)", owner="novgorod"),
    U("Boyars", owner="russia", category="cavalry", cls="heavy"),
    U("Riders", owner="novgorod", category="cavalry", cls="light"),
    U("Lancers", owner="novgorod", category="cavalry", cls="heavy"),
    U("Guard", owner="russia", attributes=GEN), U("Guard (novgorod)", owner="novgorod", attributes=GEN),
    U("Holk", owner="russia", category="ship"), U("Traders", owner="northern"), U("Anyone", owner="all"),
    U("Rams", owner="russia", category="siege"),
]
FACTION = """faction\t\t\t{slot}
culture\t\t\t\t{culture}
symbol\t\t\t\tmodels_strat/symbol_{slot}.CAS
primary_colour\t\t\tred 1, green 2, blue 3
secondary_colour\t\tred 1, green 2, blue 3
"""
PERSON = "character\t{name}, named character, male, {rank}age 30, x {x}, y 5\ntraits Factionleader 1\narmy\n"
STRAT = ("campaign\t\timperial_campaign\nplayable\n\trussia\n\tnovgorod\nend\nunlockable\nend\nnonplayable\n\tslave\nend\n\n"
         "start_date\t1080 summer\nend_date\t1530 winter\ntimescale\t2.00\n\n"
         "faction\trussia, balanced smith\nai_label\t\tdefault\ndenari\t5000\n" + PERSON.format(name="Ivan", rank="leader, ", x=1)
         + "unit\t\tGuard\t\t\t\texp 1 armour 0 weapon_lvl 0\nunit\t\tArchers\t\t\t\texp 0 armour 0 weapon_lvl 0\n\n"
         "faction\tnovgorod, balanced smith\nai_label\t\tdefault\ndenari\t5000\n" + PERSON.format(name="Oleg", rank="leader, ", x=9)
         + "unit\t\tGuard\t\t\t\texp 1 armour 0 weapon_lvl 0\n"
         "unit\t\tArchers\t\t\t\texp 3 armour 1 weapon_lvl 0\t; Archers from Ladoga\nunit\t\tArchers\t\t\t\texp 0 armour 0 weapon_lvl 0\n"
         "unit\t\tBoyars\t\t\t\texp 0 armour 0 weapon_lvl 0\nunit\t\tTraders\t\t\t\texp 0 armour 0 weapon_lvl 0\n"
         "unit\t\tAnyone\t\t\t\texp 0 armour 0 weapon_lvl 0\nunit\t\tRams\t\t\t\texp 0 armour 0 weapon_lvl 0\n\n"
         "faction\tslave, balanced smith\nai_label\t\tdefault\ndenari\t0\n" + PERSON.format(name="Nobody", rank="", x=20)
         + "unit\t\tArchers\t\t\t\texp 0 armour 0 weapon_lvl 0\n")
REL = "world/maps/campaign/imperial_campaign/descr_strat.txt"
root = tmp / "game" / "mods" / "M"
_minimod.write(root, units, [_minimod.entry("swords", factions=("russia", "novgorod"))], {
    "descr_sm_factions.txt": "".join(FACTION.format(slot=s, culture="northern") for s in ("russia", "novgorod", "slave")),
    REL: STRAT})
strat = root / "data" / REL
was = strat.read_bytes()

print("== who fields whose units ==")
mod = Mod(root)
sf = campstrat.read_strat(mod, "imperial_campaign")
found = ownarmies.foreign(mod, sf)
check("four units, five regiments, are not Novgorod's",
      dict(found["novgorod"]["units"]) == {"Guard": 1, "Archers": 2, "Boyars": 1, "Rams": 1} and found["novgorod"]["total"] == 7)
check("its culture's and everybody's units count as its own", "Traders" not in found["novgorod"]["units"]
      and "Anyone" not in found["novgorod"]["units"])
check("Russia's are all its own, and rebels field anybody's", not found["russia"]["units"] and not found["slave"]["units"])
held = campstrat.parse_strat(STRAT.replace("denari\t5000\ncharacter\tOleg", "denari\t5000\nsettlement\n{\n\tlevel town\n\tregion Ladoga\n"
                                           "\tgarrisoned_army\n\tunit\tArchers\t\texp 0 armour 0 weapon_lvl 0\n}\ncharacter\tOleg"))
check("a regiment in a town's own garrison counts too", ownarmies.foreign(mod, held)["novgorod"]["units"]["Archers"] == 3
      and ownarmies.foreign(mod, held)["novgorod"]["total"] == 8 and held.of_kind("settlement")[0].get("region") == "Ladoga")
v = ownarmies.view(mod, "", "novgorod")
to = {r["unit"]: r["to"] for r in v["rows"]}
check("the same unit of its own comes first", to["Archers"] == "Archers (novgorod)" and to["Guard"] == "Guard (novgorod)")
check("else the nearest of its category and class", to["Boyars"] == "Lancers")
check("and none is made up where it has none", to["Rams"] == "")
rows = {f["slot"]: {r["id"]: r for r in f["rows"]}["armies"] for f in factionaudit.audit(mod)["factions"]}
check("the audit says so, with its button", rows["novgorod"]["state"] == "missing" and rows["novgorod"]["fix"] == "armies"
      and rows["novgorod"]["detail"] == "5 of its 7 starting regiments are of a unit it does not own")
check("as a note: it stops no faction from playing", rows["novgorod"]["level"] == "note" and rows["russia"]["state"] == "ok"
      and rows["slave"]["state"] == "ok")

print("\n== what is refused ==")
errors = lambda **swaps: ownarmies.plan(mod, {"faction": "novgorod", "swaps": swaps}).errors   # noqa: E731
check("a unit it does not own", errors(Archers="Boyars"))
check("a bodyguard in an army unit's place, and a ship on land",
      errors(Archers="Guard (novgorod)") and errors(Guard="Archers (novgorod)"))
check("a faction with no block", ownarmies.plan(mod, {"faction": "milan", "swaps": {"Archers": "Anyone"}}).errors)
check("nothing to change", errors())

print("\n== over HTTP: the change and its Undo ==")
config.save_settings(med2_root=str(tmp / "game"))
from unittransfer.server import Handler, Registry, _Server        # noqa: E402
Handler.registry = Registry(tmp / "cache")
srv = _Server(("127.0.0.1", 0), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def ask(verb, path, body=None):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=30)
    c.request(verb, path, json.dumps(body) if body is not None else None)
    r = c.getresponse()
    return json.loads(r.read())


seen = ask("GET", "/api/factions/armies?mod=M&faction=novgorod")
swaps = {r["unit"]: r["to"] for r in seen["rows"]}
body = {"mod": "M", "faction": "novgorod", "campaign": seen["campaign"], "swaps": swaps}
check("a plan writes nothing", ask("POST", "/api/factions/armies/plan", body)["count"] == 4 and strat.read_bytes() == was)
done = ask("POST", "/api/factions/armies/apply", body)
now = strat.read_bytes().decode("latin-1")
changed = [(a, b) for a, b in zip(was.decode("latin-1").split("\n"), now.split("\n")) if a != b]
check("four lines change and no other", done["count"] == 4 and len(changed) == 4 and now.count("\n") == was.decode("latin-1").count("\n"))
check("experience, equipment, spacing and the comment stay",
      "unit\t\tArchers (novgorod)\t\t\t\texp 3 armour 1 weapon_lvl 0\t; Archers from Ladoga" in now)
check("Russia's army is as it was", now.split("faction\tnovgorod")[0] == was.decode("latin-1").split("faction\tnovgorod")[0])
check("the unit it had none for is left, and still named", ask("GET", "/api/factions/armies?mod=M&faction=novgorod")["rows"]
      == [{"unit": "Rams", "n": 1, "role": "land", "to": ""}])
transfer.undo(done["id"])
check("Undo brings the file back byte for byte", strat.read_bytes() == was)
srv.shutdown()

print("\n== every installed campaign ==")
for real in _realmod.installed(need=REL):
    m = Mod(real)
    try:
        f = ownarmies.foreign(m, campstrat.read_strat(m, "imperial_campaign"))
    except (OSError, ValueError) as e:
        print(f"  SKIPPED part: {real.name}: {type(e).__name__}")
        continue
    odd, total = sum(sum(r["units"].values()) for r in f.values()), sum(r["total"] for r in f.values())
    check(f"{real.name}: {odd} of {total:,} regiments, rare enough to be worth saying", total and odd < total / 50)

print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else 'SOME FAILED'}")
sys.exit(0 if all(ok) else 1)
