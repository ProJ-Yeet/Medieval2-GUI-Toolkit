"""An added faction gets a town, a leader and an heir in the campaign.

    python -m tests.test_factionstart

On a copy of DaC's imperial campaign, with a faction declared the way Add a
Faction leaves it: in descr_sm_factions.txt and descr_names.txt, owning units,
and in no campaign (Espartan's Jerusalem, 2026-12-30).

1. The towns offered: rebels' first, no capital, none with a governor in it.
2. A rebel town: the block, the town first in it, the leader inside, the heir
   beside, the garrison gone, everybody else as he was, one Undo.
3. Another faction's town; and the refusals.
4. The routes: the list, and Add a Faction doing it in the same press.
"""
import json
import shutil
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests import _realmod, _tmp  # noqa: E402
from unittransfer import (campmap, campstrat, config, factions, factionstart as fs, modflags,  # noqa: E402
                          hordestart, mapquery, mapvocab, ownarmies, stratchar, stratedit, transfer)
from unittransfer.mod import Mod  # noqa: E402

SRC = _realmod.MODS / "Divide_and_Conquer_EUR"
_realmod.need(SRC)
CAMP, ok = "imperial_campaign", []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR, config.BACKUP_DIR = cfg, cfg / "backups"
config.SETTINGS_PATH, config.LOG_PATH = cfg / "settings.json", cfg / "transfers.json"
med2 = Path(_tmp.mkdtemp(prefix="ut_factionstart_"))
data = med2 / "mods" / "StartDaC" / "data"
shutil.copytree(SRC / "data" / campmap.BASE_REL, data / campmap.BASE_REL, ignore=shutil.ignore_patterns("*.rwm", "backup"))
home = data / campstrat.CAMPAIGN_DIR_REL / CAMP
home.mkdir(parents=True)
shutil.copy2(SRC / "data" / campstrat.CAMPAIGN_DIR_REL / CAMP / campstrat.STRAT_NAME, home)
for p in (SRC / "data").glob("*.txt"):
    shutil.copy2(p, data / p.name)
shutil.copytree(SRC / "data" / "text", data / "text")

NEW = "starttest"
mod = Mod(data.parent)
sf0 = campstrat.read_strat(mod, CAMP)
DONOR = next(f.name for f in sf0.of_kind("faction") if len(stratedit.settlements_of(sf0, f)) > 2 and f.name != "slave")
smp = factions.path_for(mod)
text = smp.read_text("latin-1")
rf = factions.parse_text(text)
rec = hordestart._record(rf, DONOR)
smp.write_text(text.rstrip() + "\n\n" + rf.block_text(rec).replace(rec.name, NEW, 1).strip() + "\n", "latin-1", newline="\r\n")
np_ = data / "descr_names.txt"
t = np_.read_text("latin-1")
i = t.lower().index("faction: " + DONOR.lower())
j = t.lower().find("faction:", i + 9)
np_.write_text(t.rstrip() + "\n\nfaction: " + NEW + t[i + 9 + len(DONOR):j if j > 0 else None].rstrip() + "\n", "latin-1", newline="\r\n")
edu = data / "export_descr_unit.txt"
edu.write_text("\n".join(ln.rstrip() + ", " + NEW if ln.startswith("ownership") and DONOR in [x.strip() for x in ln.split(None, 1)[1].split(",")] else ln
                         for ln in edu.read_text("latin-1").splitlines()) + "\n", "latin-1", newline="\r\n")
mod = Mod(data.parent)
facts = lambda: mapquery.Facts(mod, campmap.CampaignMap(mod), CAMP)  # noqa: E731
strat = home / campstrat.STRAT_NAME
before = strat.read_bytes()

print("1) the towns offered")
F = facts()
rows = fs.towns(mod, F)
caps = {stratedit.capital_of(sf0, f).lower() for f in sf0.of_kind("faction") if f.name != "slave"}
tiles, people = fs._tiles(campmap.map_of(F, CAMP)), fs._standing(sf0)
check(f"{len(rows)} towns, the rebels' first", rows and rows[0]["owner"] == "slave"
      and [r["owner"] == "slave" for r in rows] == sorted((r["owner"] == "slave" for r in rows), reverse=True))
check("no faction's capital", not caps & {r["region"].lower() for r in rows if r["owner"] != "slave"})
check("none of a faction's with somebody in it",
      not any(people.get(tiles[r["region"].lower()]) for r in rows if r["owner"] != "slave"))

print("\n2) a rebel town")
town = next((r for r in rows if r["owner"] == "slave" and people.get(tiles[r["region"].lower()])), rows[0])
garrison = len(people.get(tiles[town["region"].lower()], []))
# a garrison in the town's own block, as Espartan's Novgorod had (2026-12-30); DaC writes none
theirs = next(u.type for u in mod.edu.units if u.category == "infantry" and "slave" in u.ownership and NEW not in u.ownership)
node = stratedit.find_settlement(sf0, town["region"])
at = node.field_lines["region"] + 1
strat.write_bytes(sf0.newline.join(
    sf0.lines[:at] + ["\tgarrisoned_army"] + [f"\tunit\t{theirs}\t\texp 0 armour 0 weapon_lvl 0"] * 2 + sf0.lines[at:]
    + ([""] if sf0.trailing_newline else [])).encode("cp1252"))
before, sf0 = strat.read_bytes(), campstrat.read_strat(mod, CAMP)
check("the garrison in the town's block is read",
      [n.name for n in sf0.children_of(stratedit.find_settlement(sf0, town["region"]), "garrison")] == [theirs] * 2)
p = fs.plan(mod, F, {"faction": NEW, "donor": DONOR, "region": town["region"]})
check(f"{town['town']} plans with nothing against it {p.errors[:2]}", not p.errors and strat.read_bytes() == before)
res = hordestart.apply(p) if not p.errors else {}
sf = campstrat.read_strat(mod, CAMP)
me = sf.faction(NEW)
folk = stratchar.characters_of(sf, me) if me else []
check("the faction is in the campaign, among the playable", me is not None and NEW in sf.rosters["playable"])
check("it holds the town and nothing else", me and [fs._region(n) for n in stratedit.settlements_of(sf, me)] == [town["region"]])
check(f"its leader stands in the town and its heir beside it ({', '.join(n.name for n in folk)})",
      len(folk) == 2 and (int(folk[0].get("x")), int(folk[0].get("y"))) == tiles[town["region"].lower()]
      and stratchar.leader_of(sf, me) == folk[0].name and stratchar.heir_of(sf, me) == folk[1].name)
_cm = campmap.map_of(F, CAMP)
_h = _cm.terrain.height
_at = (int(folk[1].get("x")), int(folk[1].get("y")))
_im = next((x, y) for x in [_at[0]] for y in range(_h) if tuple(_cm.game_xy(x, y)) == _at)
check("the heir stands on no river and no mountain", _cm.tiles("features").convert("RGB").getpixel(_im) == (0, 0, 0)
      and not (mapvocab.ground_at(_cm.tiles("ground_types").convert("RGB").getpixel(_im)) or {}).get("code", "").startswith("mountains"))
check(f"each leads an army of several regiments ({len(p.used['army'])})", len(p.used["army"]) > 1 and all(sf.children_of(n) for n in folk))
cat = {u.type: u.category for u in mod.edu.units}
check("and none of them drags an engine along", all((cat.get(u) or "").lower() not in ("siege", "ship") for u in p.used["army"]))
check(f"the {garrison} rebel(s) in the town are gone, and nobody else",
      len(sf.of_kind("character")) == len(sf0.of_kind("character")) - garrison + 2)
mine = sf.lines[me.start:me.end + 1] if me else []
check("the town's own garrison is gone with them", me and theirs not in {n.name for n in sf.descendants_of(me, "garrison")}
      and not any("garrisoned_army" in ln for ln in mine))
check("and nobody else's block moved", not fs._guard(sf0, sf, NEW, town["region"], "slave", garrison, 2))
again = fs.plan(mod, facts(), {"faction": NEW, "donor": DONOR, "region": rows[-1]["region"]})
check("a faction already there is refused", bool(again.errors))
transfer.undo(res["id"]) if res else None
check("one Undo puts the file back byte for byte", strat.read_bytes() == before)

print("\n2b) a town with a garrison is edited like any other")
F, reg = facts(), {"region": town["region"], "campaign": CAMP}
block = sf0.lines[node.start:stratedit.find_settlement(sf0, town["region"]).end + 1]
fewer = [ln for i, ln in enumerate(block) if i != next(j for j, x in enumerate(block) if theirs in x)]
q = stratedit.plan_settlement(mod, F, {**reg, "raw_block": "\n".join(fewer)})
check(f"its text saves with a regiment fewer {q.errors[:1]}", not q.errors and q.text.count(theirs) == before.decode("cp1252").count(theirs) - 1)
q = stratedit.plan_delete_settlement(mod, F, dict(reg))
check(f"it can be taken out {q.errors[:1]}", not q.errors and q.text)
q = stratedit.plan_settlement(mod, F, {**reg, "owner": DONOR})
check(f"it can be given away {q.errors[:1]}", not q.errors and q.text)
units = mod.edu.by_type()
own = next(u.type for u in ownarmies.own_units(mod, DONOR) if ownarmies._role(u) == "land")
alien = next(u.type for u in mod.edu.units if u.category == "infantry" and not ownarmies.owns(mod, u, DONOR)
             and ownarmies._role(u) == "land")
strat.write_bytes(q.text.replace(theirs + "\t\texp", alien + "\t\texp").encode("cp1252"))
check("the new owner is told of the regiments it does not own", ownarmies.foreign(mod, campstrat.read_strat(mod, CAMP))[DONOR.lower()]["units"][alien] >= 2)
q = ownarmies.plan(mod, {"campaign": CAMP, "faction": DONOR, "swaps": {alien: own}})
check(f"and can change them for its own {q.errors[:1]}", not q.errors and q.count >= 2 and f"unit\t{own}\t\texp" in q.text)
strat.write_bytes(before)

print("\n3) another faction's town, and the refusals")
other = next((r for r in rows if r["owner"] not in ("slave", DONOR)), None)
if other:
    q = fs.plan(mod, facts(), {"faction": NEW, "donor": DONOR, "region": other["region"]})
    check(f"{other['town']}, {other['owner']}'s, plans too {q.errors[:2]}", not q.errors)
check("a capital is refused", bool(fs.plan(mod, facts(), {"faction": NEW, "donor": DONOR, "region": stratedit.capital_of(sf0, sf0.faction(DONOR))}).errors))
check("a region that is not one is refused", bool(fs.plan(mod, facts(), {"faction": NEW, "donor": DONOR, "region": "Nowhere"}).errors))

print("\n4) the routes")
from unittransfer.server import Handler, Registry, _Server  # noqa: E402
config.save_settings(med2_root=str(med2), run_full_cleaner=False)
modflags.set_m2ex(Mod(data.parent), True)       # DaC has every one of the 31 slots taken
Handler.registry = Registry(cfg / "icons")
httpd = _Server(("127.0.0.1", 0), Handler)
BASE = f"http://127.0.0.1:{httpd.server_address[1]}"
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def call(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


got = call("/api/factions/start_towns?mod=StartDaC")
check("GET /api/factions/start_towns", [r["region"] for r in got["towns"]] == [r["region"] for r in rows])
made = call("/api/factions/clone_apply", {"mod": "StartDaC", "source": DONOR, "new": "starttwo", "label": "Two", "art": False,
                                          "start_region": town["region"]})
sf = campstrat.read_strat(Mod(data.parent), CAMP)
check(f"Add a Faction with a town puts it there in the same press {made.get('error') or made.get('start_error') or ''}",
      made.get("start") and sf.faction("starttwo") is not None
      and [fs._region(n) for n in stratedit.settlements_of(sf, sf.faction("starttwo"))] == [town["region"]])
none = call("/api/factions/clone_apply", {"mod": "StartDaC", "source": DONOR, "new": "startthree", "label": "Three", "art": False})
check("and without one leaves the campaign alone, as before",
      not none.get("error") and "start" not in none and campstrat.read_strat(Mod(data.parent), CAMP).faction("startthree") is None)
httpd.shutdown()
shutil.rmtree(med2, ignore_errors=True)
print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else f'{len(ok) - sum(ok)} FAILED'}")
sys.exit(0 if all(ok) else 1)
