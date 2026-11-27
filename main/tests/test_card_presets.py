"""Phase 129: the card maker's presets (unittransfer/cardpreset.py).

  * a preset keeps the card's settings and none of the unit's own, under its
    name, a second save replacing it, and is deleted;
  * the best preset for a unit: its skeleton first, then its faction, then its
    culture, "any" matching all;
  * the mod's skeletons, most units first;
  * a run's plan: all units, a faction's, a culture's or picked ones, a named
    preset only on its skeleton, units with a session left alone;
  * the unit list the card maker reads carries each unit's skeleton and cultures.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import armory, armunit, cardpreset
from tests import _tmp

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_cardpreset_"))
armory.ARMORY_DIR = tmp / "armory"


def entry(skel):
    return NS(animations=[NS(mount_type="", primary_skeleton=skel, secondary_skeleton="", pri_weapons=[], sec_weapons=[])])


def unit(t, model, owners, **kw):
    return NS(type=t, soldier_model=model, ownership=owners, category=kw.get("category", "infantry"), class_type="light",
              armour_ug_models=[], mount="", engine="")


MODELS = {"spear_m": entry("fs_spearman"), "spear_o": entry("fs_spearman"), "sword_m": entry("fs_swordsman"),
          "bow_m": entry("fs_archer")}
mod = NS(edu=NS(units=[unit("Spears A", "spear_m", ["england", "france"]), unit("Spears B", "spear_o", ["mongols"]),
                       unit("Swords", "sword_m", ["england"]), unit("Bows", "bow_m", ["france", "slave"]),
                       unit("Ship", "", ["england"])]),
         modeldb=NS(by_name=lambda: MODELS), mount_model=lambda m: "",
         faction_cultures={"england": "northern_european", "france": "northern_european", "mongols": "eastern_european"})

print("A preset keeps the card's settings, not the unit's")
got = cardpreset.save({"name": " Spear line ", "skeleton": "FS_Spearman", "c": {"cam": {"yaw": 10}, "pose": "rig", "unit": "Spears A",
                       "dups": [1], "texFaction": "england"}, "act": {"action": "stand_idle", "t": 3}})
p = cardpreset.load()[0]
check(f"kept under its trimmed name, a single skeleton read in lower case ({p['name']}, {p['skeletons']})",
      p["name"] == "Spear line" and p["skeletons"] == ["fs_spearman"] and p["culture"] == "" and p["faction"] == "")
check(f"the camera and pose kept, the unit, copies and texture not ({sorted(p['c'])})", sorted(p["c"]) == ["cam", "pose"])
check("the action's time held between 0 and 1", p["act"] == {"action": "stand_idle", "t": 1.0})
cardpreset.save({"name": "Spear line", "skeleton": "fs_spearman", "c": {"cam": {"yaw": 30}}})
check("a second save replaces it", len(cardpreset.load()) == 1 and cardpreset.load()[0]["c"]["cam"]["yaw"] == 30)
for bad in ({"name": "", "c": {}}, {"name": "x"}, "nope"):
    try:
        cardpreset.save(bad)
        check(f"refused: {bad!r}", False)
    except cardpreset.PresetError:
        check(f"refused: {bad!r}", True)
check("the file is JSON a person can read", json.loads((armory.ARMORY_DIR / "card_presets.json").read_text(encoding="utf-8")))

print("\nThe best preset for a unit")
cardpreset.save({"name": "Any", "c": {"a": 1}})
cardpreset.save({"name": "Northern", "culture": "northern_european", "c": {"a": 2}})
cardpreset.save({"name": "English spears", "skeleton": "fs_spearman", "faction": "england", "c": {"a": 3}})
cardpreset.save({"name": "Northern spears", "skeleton": "fs_spearman", "culture": "northern_european", "c": {"a": 4}})
ps = cardpreset.load()
best = lambda *a: (cardpreset.best(ps, *a) or {}).get("name")
check("skeleton and faction beat skeleton and culture", best("fs_spearman", ["england"], ["northern_european"]) == "English spears")
check("skeleton and culture beat culture alone", best("fs_spearman", ["france"], ["northern_european"]) == "Northern spears")
check("a skeleton with nothing else for its faction: the skeleton's own", best("fs_spearman", ["mongols"], ["eastern_european"]) == "Spear line")
check("another skeleton: the culture's", best("fs_swordsman", ["france"], ["northern_european"]) == "Northern")
check("nothing else: Any", best("fs_archer", ["mongols"], ["eastern_european"]) == "Any")
check("no presets: none", cardpreset.best([], "fs_archer") is None)

print("\nSeveral presets for a skeleton, one preset for several")
two = ps + [{"name": "Spear line 2", "skeletons": ["fs_spearman"], "culture": "", "faction": "", "c": {}},
            {"name": "Foot", "skeletons": ["fs_swordsman", "fs_archer"], "culture": "", "faction": "", "c": {}}]
fit = lambda *a: [x["name"] for x in cardpreset.fitting(two, *a)]
check(f"two for one skeleton both fit, in the order saved ({fit('fs_spearman', ['mongols'], ['eastern_european'])})",
      fit("fs_spearman", ["mongols"], ["eastern_european"]) == ["Spear line", "Spear line 2"])
check("one for two skeletons fits either", fit("fs_archer", ["mongols"], []) == ["Foot"] == fit("fs_swordsman", ["mongols"], []))
check("and beats a culture's that names no skeleton", fit("fs_swordsman", ["france"], ["northern_european"]) == ["Foot"])
import random as _r  # noqa: E402
rows = cardpreset.plan(mod, two, {"kind": "units", "units": ["Spears B"]})
check(f"without Random the first saved, both offered ({rows[0]['preset']}, {rows[0]['choices']})",
      rows[0]["preset"] == "Spear line" and rows[0]["choices"] == ["Spear line", "Spear line 2"])
seen = {cardpreset.plan(mod, two, {"kind": "units", "units": ["Spears B"]}, shuffle=True, rng=_r.Random(n))[0]["preset"] for n in range(20)}
check(f"with Random each of them, some of the time ({sorted(seen)})", seen == {"Spear line", "Spear line 2"})
rows = cardpreset.plan(mod, two, {"kind": "all"}, preset="Foot")
check(f"a named preset for two skeletons makes both ({[(r['type'], r['why']) for r in rows]})",
      [r["type"] for r in rows if not r["why"]] == ["Swords", "Bows"])
cardpreset.save({"name": "Many", "skeletons": ["B", "a", "", "a"], "c": {}})
check("saved skeletons in lower case, once each, sorted", next(x for x in cardpreset.load() if x["name"] == "Many")["skeletons"] == ["a", "b"])
cardpreset.delete("Many")

print("\nThe mod's skeletons, most units first")
sk = cardpreset.skeletons(mod)
check(f"{sk}", [(s["skeleton"], s["units"]) for s in sk] == [("fs_spearman", 2), ("fs_archer", 1), ("fs_swordsman", 1)]
      and sk[0]["example"] == "Spears A")

print("\nA run's plan")
rows = cardpreset.plan(mod, ps, {"kind": "faction", "value": "England"})
check(f"a faction's units, for that faction ({[(r['type'], r['faction'], r['preset']) for r in rows]})",
      [(r["type"], r["faction"], r["preset"]) for r in rows] ==
      [("Spears A", "england", "English spears"), ("Swords", "england", "Northern"), ("Ship", "england", "Northern")])
rows = cardpreset.plan(mod, ps, {"kind": "culture", "value": "northern_european"})
check("a culture's units", [r["type"] for r in rows] == ["Spears A", "Swords", "Bows", "Ship"])
check("made for an owner that is not the rebels", [r["faction"] for r in rows][2] == "france")
rows = cardpreset.plan(mod, ps, {"kind": "all"}, preset="Spear line")
check(f"a named preset: only on its skeleton ({[(r['type'], r['why']) for r in rows]})",
      [(r["type"], r["why"]) for r in rows] == [("Spears A", ""), ("Spears B", ""), ("Swords", "skeleton"), ("Bows", "skeleton"), ("Ship", "skeleton")])
rows = cardpreset.plan(mod, ps, {"kind": "all"}, preset="Spear line", same_skeleton=False)
check("or on every unit, unticked", all(r["preset"] == "Spear line" for r in rows))
rows = cardpreset.plan(mod, ps, {"kind": "units", "units": ["Bows", "Spears B"]}, skip=["Bows"])
check(f"picked units, one with a session left alone ({[(r['type'], r['why']) for r in rows]})",
      [(r["type"], r["why"], r["preset"]) for r in rows] == [("Spears B", "", "Spear line"), ("Bows", "session", "")])
rows = cardpreset.plan(mod, [p for p in ps if p["name"] == "English spears"], {"kind": "all"})
check("a unit no preset fits is said to be", [r["why"] for r in rows] == ["", "none", "none", "none", "none"])
try:
    cardpreset.plan(mod, ps, {"kind": "all"}, preset="Gone")
    check("an unknown preset refused", False)
except cardpreset.PresetError:
    check("an unknown preset refused", True)
check("deleted", [p["name"] for p in cardpreset.delete("Any")] == ["Spear line", "Northern", "English spears", "Northern spears"])

print("\nThe card maker's unit list")
cu = armunit.card_units(mod)
check(f"each unit's skeleton and cultures ({cu[0]['skeleton']}, {cu[0]['cultures']})",
      cu[0]["skeleton"] == "fs_spearman" and cu[0]["cultures"] == ["northern_european"] and cu[4]["skeleton"] == "")

print("\nThe gallery's saved card")
import base64, io  # noqa: E402
from PIL import Image  # noqa: E402
buf = io.BytesIO(); Image.new("RGBA", (48, 64), (9, 9, 9, 255)).save(buf, "PNG")
armory.save_card("Spears A", "card", "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())
got = cardpreset.saved_card("Spears A")
check(f"found under the name Save gives it ({got and got.name})", got is not None and got.name == "#Spears_A.png")
tga = cardpreset.saved_card("Spears A", "card", ".tga")
check(f"and the .tga beside it, the one the edit door copies into the mod ({tga and tga.name})", tga is not None and tga.name == "#Spears_A.tga")
check("none for a card never saved, nor an info card not made", cardpreset.saved_card("Bows") is None
      and cardpreset.saved_card("Spears A", "info") is None and cardpreset.saved_card("../..") is None)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
