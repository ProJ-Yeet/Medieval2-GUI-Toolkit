"""Kitbash a skeleton: a new one from a base, slots taken from others, slots cleared.

    python -m tests.test_animkit

The mods here are small: packs holding three of DaC's skeletons and every
animation they play (MTW2_Spear, MTW2_Mace, lotr_troll), and a second mod
holding vanilla's MTW2_Swordsman, so nothing copies DaC's 356 MB pack.

1. A plan: a slot from a skeleton with the same bones (its own bytes, nothing
   appended), a slot from another slot of it (cross slot), a slot cleared, a
   troll's slot forced on with a bone map (bone_E_platform -> bone_pelvis), a
   slot from another mod; the notes say what was carried and what holds still.
2. Refused: default cleared, a name taken, a bad name, a bone map naming bones
   that are not there, a mod that is not there, no changes.
3. The preview is the bytes the plan writes, on the base's bones.
4. Written: the new skeleton is in the pack with the slots pointed where the
   plan said, the cleared slot empty and every other slot the base's; each
   appended animation reads back; descr_skeleton.txt has its block. Undo puts
   the four pack files and the text back byte for byte.
5. The API routes: kit_plan writes nothing, kit_preview gives the viewer's
   shape (a cleared slot refused), kit_apply writes and Undo takes it out.
"""
import hashlib
import math
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import animkit, animpack, casanim, config, skelslots, slotneeds, transfer  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

MODS = _realmod.mods()
GAME = _realmod.game()
DAC = MODS / "Divide_and_Conquer_EUR"
REL = ("export_descr_unit.txt", "text/export_units.txt", "unit_models/battle_models.modeldb",
       "descr_mount.txt", "descr_skeleton.txt")
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return bool(cond)


if not (DAC / "data" / "animations" / "pack.dat").is_file() or not (GAME / "data" / "animations").is_dir():
    print("SKIPPED: needs Divide_and_Conquer_EUR and vanilla's packs installed")
    sys.exit(0)

cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"
animpack.game_running = lambda: []


def mini(name: str, src_data: Path, skeletons, text_from: Path) -> Mod:
    """A mod whose packs hold ``skeletons`` and every animation they play."""
    root = Path(_tmp.mkdtemp(prefix=f"ut_kit_{name}_")) / "mods" / name
    for rel in REL:
        f = text_from / rel
        if f.is_file():
            (root / "data" / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, root / "data" / rel)
    out = root / "data" / "animations"
    out.mkdir(parents=True)
    packs = animpack.for_data(src_data)
    skel_rows, anim_rows, seen = [], [], set()
    for s in skeletons:
        e = packs.skels.first(s)
        skel_rows.append(e)
        sk = packs.skeleton(s)
        for _i, slot in sk.filled():
            hit = animpack.resolve_slot(packs.anims, slot.path, sk.scale)
            if hit is not None and id(hit) not in seen:
                seen.add(id(hit))
                anim_rows.append(hit)
    animpack._write_pack(packs.anims, anim_rows, out / "pack.dat", out / "pack.idx")
    animpack._write_pack(packs.skels, skel_rows, out / "skeletons.dat", out / "skeletons.idx")
    return Mod(root)


def shas(m: Mod) -> dict:
    d = Path(m.data)
    files = [d / "animations" / n for n in animpack.FILES] + [d / "descr_skeleton.txt"]
    return {f.name: hashlib.sha1(f.read_bytes()).hexdigest() for f in files}


def slot(name):
    return skelslots.slots_of(name)[0]


dest = mini("Dest", DAC / "data", ["MTW2_Spear", "MTW2_Mace", "lotr_troll"], DAC / "data")
other = mini("Other", GAME / "data", ["MTW2_Swordsman"], DAC / "data")
sources = {"Other": other}
WALK, IDLE, DEFAULT = slot("walk"), slot("stand_a_idle"), animkit.DEFAULT_SLOT
packs = animpack.for_data(dest.data)
spear, mace, troll = (packs.skeleton(n) for n in ("MTW2_Spear", "MTW2_Mace", "lotr_troll"))
oth = animpack.for_data(other.data).skeleton("MTW2_Swordsman")
filled_spear = [i for i, _s in spear.filled() if i not in (WALK, IDLE, DEFAULT)]
CLEAR = next(i for i in filled_spear if i not in slotneeds.needed(filled_spear + [WALK, IDLE, DEFAULT]))
TROLL = next(i for i, _s in troll.filled() if i not in (WALK, IDLE, DEFAULT, CLEAR))
MACE_X = next(i for i, _s in mace.filled() if i not in (WALK, IDLE, DEFAULT, CLEAR, TROLL))
OTHER = next(i for i, _s in oth.filled()
             if i not in (WALK, IDLE, DEFAULT, CLEAR, TROLL, MACE_X) and spear.slots[i] is not None)
print(f"\n  slots: walk {WALK}, idle {IDLE}, clear {skelslots.label(CLEAR)}, troll {skelslots.label(TROLL)}, "
      f"mace {skelslots.label(MACE_X)} -> idle, other mod {skelslots.label(OTHER)}")

# ---- 1) a plan --------------------------------------------------------------------
print("\n1) a plan")
C = animkit.Change
changes = [C(WALK, skeleton="MTW2_Mace"),
           C(IDLE, skeleton="MTW2_Mace", source_slot=MACE_X),
           C(CLEAR, clear=True),
           C(TROLL, skeleton="lotr_troll", bone_map={"bone_E_platform": "bone_pelvis"}),
           C(OTHER, source="Other", skeleton="MTW2_Swordsman")]
p = animkit.plan_kit(dest, "MTW2_Spear", "Kit_Spear", changes, sources)
check("it plans with no errors: " + "; ".join(p.payload()["errors"]), p.ok)
rows = {r.slot: r for r in p.rows}
w = rows.get(WALK)
check("walk from MTW2_Mace (the same bones): its own bytes, already in the pack, nothing appended",
      w and w.reuse and w.data == packs.anims.read_entry(
          animpack.resolve_slot(packs.anims, mace.slots[WALK].path, mace.scale)))
i = rows.get(IDLE)
check("stand_a_idle takes MTW2_Mace's other slot: its bytes, at its path",
      i and i.reuse and animpack._key(i.new_path) == animpack._key(mace.slots[MACE_X].path))
t = rows.get(TROLL)
check("the troll's slot is carried bone by bone with the map, and appended under animations/kit/",
      t and not t.reuse and "/animations/kit/kitspear/" in t.new_path
      and any("bone by bone" in n for n in t.notes))
cas_t = casanim.read_packed_bytes(t.data, "t", spear.bone_table(), "MTW2_Spear") if t else None
src_t = casanim.read_packed_bytes(packs.anims.read_entry(animpack.resolve_slot(
    packs.anims, troll.slots[TROLL].path, troll.scale)), "s", troll.bone_table(), "lotr_troll")
check("bone_pelvis turns as the troll's bone_E_platform did",
      cas_t is not None and len(cas_t.tracks[1].rot) == len(src_t.tracks[1].rot)
      and all(abs(a - b) < 1e-4 for a, b in zip(cas_t.tracks[1].rot, src_t.tracks[1].rot)))
nomap = animkit.plan_kit(dest, "MTW2_Spear", "Kit_Spear2",
                         [C(TROLL, skeleton="lotr_troll")], sources)
nr = nomap.rows[0] if nomap.rows else None
check("without the map the two are paired by where they sit, and that is said (149i)",
      nr and any("bone_pelvis = bone_E_platform" in n for n in nr.notes) and nr.data == t.data)
held = animkit.plan_kit(dest, "MTW2_Spear", "Kit_Spear2", [C(TROLL, skeleton="lotr_troll", still=["bone_pelvis"])]).rows[0]
check("told to hold still, bone_pelvis does", any("bone_pelvis" in n and "hold" in n for n in held.notes) and dict(held.pairs)["bone_pelvis"] == "")
o = rows.get(OTHER)
check("a slot from the other mod's MTW2_Swordsman is planned, named as from there",
      o and o.data and o.source.startswith("Other:"))
check("the cleared slot is a row of its own", rows.get(CLEAR) and rows[CLEAR].clear)

# ---- 2) refused --------------------------------------------------------------------
print("\n2) refused")


def errs(plan):
    return " ".join(plan.payload()["errors"])


check("default cleared", "default" in errs(animkit.plan_kit(dest, "MTW2_Spear", "K2", [C(DEFAULT, clear=True)])))
check("a name the pack has", "already" in errs(animkit.plan_kit(dest, "MTW2_Spear", "MTW2_Mace", [C(CLEAR, clear=True)])))
check("a bad name", "name" in errs(animkit.plan_kit(dest, "MTW2_Spear", "bad name!", [C(CLEAR, clear=True)])))
check("a bone map naming bones that are not there", "bone map" in errs(animkit.plan_kit(
    dest, "MTW2_Spear", "K3", [C(TROLL, skeleton="lotr_troll", bone_map={"bone_nope": "bone_pelvis"})])))
check("a mod that is not there", "no mod" in errs(animkit.plan_kit(
    dest, "MTW2_Spear", "K4", [C(OTHER, source="Nope", skeleton="x")], sources)))
check("no changes", "no slot" in errs(animkit.plan_kit(dest, "MTW2_Spear", "K5", [])))
check("a slot the source leaves empty", "empty" in errs(animkit.plan_kit(
    dest, "MTW2_Spear", "K6", [C(CLEAR, skeleton="MTW2_Mace", source_slot=next(
        n for n in range(animpack.SKELETON_SLOTS) if mace.slots[n] is None))])))

# ---- 3) preview ---------------------------------------------------------------------
print("\n3) preview")
pv = animkit.preview(dest, "MTW2_Spear", C(TROLL, skeleton="lotr_troll",
                                          bone_map={"bone_E_platform": "bone_pelvis"}), sources)
check("the troll slot's preview is the plan's bytes, on MTW2_Spear's 20 bones",
      [x.name for x in pv.tracks[1:]] == [b.name for b in spear.bones]
      and len(pv.key_times) == animpack.PackedAnimation(t.data).frames
      and all(list(a.rot) == list(b.rot) for a, b in zip(pv.tracks, cas_t.tracks)))
pv2 = animkit.preview(dest, "MTW2_Spear", C(OTHER, source="Other", skeleton="MTW2_Swordsman"), sources)
check("the other mod's slot previews", len(pv2.key_times) > 1)

# ---- 4) written, and undone ---------------------------------------------------------------
print("\n4) written, and Undo")
before = shas(dest)
n_anims = len(packs.anims.entries)
res = animkit.apply_kit(p)
after = animpack.for_data(dest.data)
kit = after.skeleton("Kit_Spear")
check("the pack has Kit_Spear, and MTW2_Spear is as it was",
      kit is not None and after.skeleton("MTW2_Spear").to_bytes() == spear.to_bytes())
check("its slots point where the plan said, the cleared one empty",
      kit and all((kit.slots[r.slot] is None) if r.clear else
                  animpack._key(kit.slots[r.slot].path) == animpack._key(r.new_path) for r in p.rows))
changed = {r.slot for r in p.rows}
check("every other slot is the base's, path and settings",
      kit and all((a is None and b is None) or (a and b and a.to_bytes() == b.to_bytes())
                  for n, (a, b) in enumerate(zip(kit.slots, spear.slots)) if n not in changed))
check("the bones are the base's", kit and [b.name for b in kit.bones] == [b.name for b in spear.bones])
check(f"{len(p.appends)} animation(s) appended, each read back",
      len(after.anims.entries) == n_anims + len(p.appends)
      and all(after.anims.read_entry(animpack.resolve_slot(after.anims, r.new_path, r.scale)) == r.data
              for r in p.appends))
text = (Path(dest.data) / "descr_skeleton.txt").read_bytes().decode("latin-1")
check("descr_skeleton.txt has a type block for Kit_Spear", "Kit_Spear" in text)
check("loose copies were written for the rebuild", any("kit" in f.lower() for f in res["files"]))
transfer.undo(res["id"])
check("Undo: the packs and descr_skeleton.txt are back byte for byte", shas(dest) == before)

# ---- 5) the API ------------------------------------------------------------------------
print("\n5) the API routes")
from unittransfer import server  # noqa: E402


class _Reg:
    def get(self, name):
        return {"Dest": dest, "Other": other}[name]

    def invalidate(self, name):
        pass


h = server.Handler.__new__(server.Handler)
h.registry = _Reg()
body = {"mod": "Dest", "base": "MTW2_Spear", "name": "Kit_Api",
        "changes": [{"slot": TROLL, "skeleton": "lotr_troll", "bone_map": {"bone_E_platform": "bone_pelvis"}},
                    {"slot": CLEAR, "clear": True},
                    {"slot": OTHER, "source": "Other", "skeleton": "MTW2_Swordsman"}]}
r = h._anim_kit("kit_plan", body)
check("kit_plan: a plan of three rows, nothing written", r.get("plan", {}).get("ok") and len(r["plan"]["rows"]) == 3
      and animpack.for_data(dest.data).skeleton("Kit_Api") is None)
r = h._anim_kit("kit_preview", {"mod": "Dest", "base": "MTW2_Spear",
                                "change": {"slot": OTHER, "source": "Other", "skeleton": "MTW2_Swordsman"},
                                "weapons": ["MTW2_Spear_primary"]})
check("kit_preview: the viewer's shape, the base's bones and keys",
      "error" not in r and len(r.get("bones", [])) == 21 and len(r.get("times", [])) > 1)
r = h._anim_kit("kit_preview", {"mod": "Dest", "base": "MTW2_Spear", "change": {"slot": CLEAR, "clear": True}})
check("kit_preview of a cleared slot says there is nothing to play", "nothing to play" in r.get("error", ""))
before = shas(dest)
r = h._anim_kit("kit_apply", body)
check("kit_apply writes Kit_Api", r.get("name") == "Kit_Api" and animpack.for_data(dest.data).skeleton("Kit_Api"))
transfer.undo(r["id"])
check("and Undo takes it out again", shas(dest) == before)
r = h._anim_kit("kit_apply", dict(body, name="MTW2_Mace"))
check("kit_apply refuses a plan with errors and writes nothing",
      "already" in r.get("error", "") and shas(dest) == before)

# ---- 6) 128g: timing, an entry pointed at it, a kit added to -------------------------
print("\n6) 128g: impact frame and turn limits, a model entry, a kit added to")
from unittransfer import animloose  # noqa: E402

idle_frames = animpack.PackedAnimation(packs.anims.read_entry(
    animpack.resolve_slot(packs.anims, spear.slots[IDLE].path, spear.scale))).frames
p = animkit.plan_kit(dest, "MTW2_Spear", "Kit_Time", [C(IDLE, impact_frame=2, turn=(-30, 45))])
check("a slot's own animation retimed: planned, its bytes reused", p.ok and p.rows[0].reuse and not p.appends)
sk_t = animpack.PackedSkeleton(p.skeleton_bytes, "Kit_Time")
check("its impact frame is 2 and its turn limits -30 and 45 degrees",
      sk_t.slots[IDLE].impact_frame == 2 and sk_t.slots[IDLE].min_turn == animkit._turn(-30)
      and sk_t.slots[IDLE].max_turn == animkit._turn(45) and animkit._turn(45) == 8192)
check("the path is the base's", sk_t.slots[IDLE].path == spear.slots[IDLE].path)
p = animkit.plan_kit(dest, "MTW2_Spear", "Kit_Time", [C(IDLE, impact_frame=idle_frames)])
check("an impact frame past the last frame: refused", not p.ok and "outside" in "; ".join(p.payload()["errors"]))
p = animkit.plan_kit(dest, "MTW2_Spear", "Kit_Time", [C(IDLE, turn=(50, -50))])
check("turn limits the wrong way round: refused", not p.ok and "least first" in "; ".join(p.payload()["errors"]))
check("from_dict reads impact_frame and turn",
      animkit.Change.from_dict({"slot": IDLE, "impact_frame": "3", "turn": [-10, 10]}).impact_frame == 3)

entry = next(e.name for e in dest.modeldb.entries if any(s.lower() == "mtw2_spear" for s in e.skeletons()))
db_path = Path(dest.modeldb_path)
db_before = hashlib.sha1(db_path.read_bytes()).hexdigest()
p = animkit.plan_kit(dest, "MTW2_Spear", "Kit_Grow", [C(WALK, skeleton="MTW2_Mace")], entry=entry)
check(f"a kit with {entry} pointed at it: planned, the entry and its old skeleton said",
      p.ok and p.entry == entry and p.entry_skeleton.lower() == "mtw2_spear" and "Kit_Grow" in p.modeldb_text)
before = shas(dest)
res = animkit.apply_kit(p)
dest = Mod(dest.root)
check(f"written: {entry} now names Kit_Grow",
      any(s == "Kit_Grow" for s in dest.modeldb.by_name()[entry.lower()].skeletons()))
check("kit_names lists Kit_Grow", "Kit_Grow" in animkit.kit_names(dest))
grown = shas(dest)
n_skels = len(animpack.for_data(dest.data).skels.entries)
p = animkit.plan_kit(dest, "", "Kit_Grow", [C(OTHER, source="Other", skeleton="MTW2_Swordsman"),
                                            C(IDLE, impact_frame=1)], sources, extend=True)
check("added to: planned, the kit is its own base", p.ok and p.extend and p.base == "Kit_Grow" and p.appends)
types_before = len(re.findall(r"(?im)^\s*type\s+\S+", (Path(dest.data) / "descr_skeleton.txt").read_bytes().decode("latin-1")))
res2 = animkit.apply_kit(p)
after = animpack.for_data(dest.data)
kg = after.skeleton("Kit_Grow")
check("no second Kit_Grow in the skeleton pack", len(after.skels.entries) == n_skels
      and len(after.skels.find("Kit_Grow")) == 1)
check("its new slot plays the appended animation, the walk it had stays",
      animpack._key(kg.slots[OTHER].path) == animpack._key(p.rows[0].new_path)
      and kg.slots[WALK].path == animpack.PackedSkeleton(p.skeleton_bytes, "x").slots[WALK].path
      and kg.slots[IDLE].impact_frame == 1)
text = (Path(dest.data) / "descr_skeleton.txt").read_bytes().decode("latin-1")
check("descr_skeleton.txt still has one Kit_Grow block, naming the new animation",
      len(re.findall(r"(?im)^\s*type\s+Kit_Grow\s*$", text)) == 1
      and animloose.loose_rel(Path(dest.data).parent.name, p.rows[0].new_path).split("/")[-1].lower() in text.lower())
check("and every other type block is still there",
      len(re.findall(r"(?im)^\s*type\s+\S+", text)) == types_before)
transfer.undo(res2["id"])
check("Undo of the addition: back to the kit as it was made", shas(dest) == grown)
p = animkit.plan_kit(dest, "", "Kit_Grow", [C(WALK, skeleton="MTW2_Mace")], extend=True)
check("an addition that changes nothing: refused", not p.ok and "nothing would change" in "; ".join(p.payload()["errors"]))
p = animkit.plan_kit(dest, "", "Kit_Nowhere", [C(WALK, skeleton="MTW2_Mace")], extend=True)
check("adding to a skeleton that is not there: refused", not p.ok)
transfer.undo(res["id"])
dest = Mod(dest.root)
check("Undo of the kit: packs, descr_skeleton.txt and the modeldb back byte for byte",
      shas(dest) == before and hashlib.sha1(db_path.read_bytes()).hexdigest() == db_before)
r = h._anim_kit("kit_plan", {"mod": "Dest", "name": "Kit_Api2", "base": "MTW2_Spear", "entry": entry,
                             "changes": [{"slot": IDLE, "impact_frame": 2, "turn": [-20, 20]}]})
check("kit_plan takes entry, impact_frame and turn", r.get("plan", {}).get("ok") and r["plan"]["entry"] == entry)

# ---- 6b) 149i: slots of a skeleton that is no kit, swapped in place -----------------------
print("\n6b) 149i: a skeleton of the mod's own, changed in place")
before = shas(dest)
EMPTY = next(i for i, _s in mace.filled() if spear.slots[i] is None and skelslots.names(i))
was = (Path(dest.data) / "descr_skeleton.txt").read_bytes().decode("latin-1")
p = animkit.plan_kit(dest, "", "MTW2_Spear", [C(OTHER, source="Other", skeleton="MTW2_Swordsman"), C(CLEAR, clear=True),
                                              C(EMPTY, skeleton="MTW2_Mace")], sources, extend=True)
check("planned, and said to be no kit", p.ok and p.extend and p.in_place)
res = animkit.apply_kit(p)
now = animpack.for_data(dest.data).skeleton("MTW2_Spear")
check("the slots play what was picked, one is empty, the rest are as they were",
      now.slots[CLEAR] is None and now.slots[EMPTY].path == mace.slots[EMPTY].path
      and animpack._key(now.slots[OTHER].path) == animpack._key(p.rows[0].new_path)
      and all((a and a.to_bytes()) == (b and b.to_bytes()) for n, (a, b) in enumerate(zip(now.slots, spear.slots))
              if n not in (OTHER, CLEAR, EMPTY)))
text = (Path(dest.data) / "descr_skeleton.txt").read_bytes().decode("latin-1")
gone, came = [set(x.splitlines()) - set(y.splitlines()) for x, y in ((was, text), (text, was))]
named = {n.lower() for i in (OTHER, CLEAR, EMPTY) for n in skelslots.names(i)}
check(f"descr_skeleton.txt: only those slots' lines differ ({len(gone)} out, {len(came)} in)",
      came and all(x.split()[1].lower() in named for x in gone | came) and any(p.rows[0].new_path in x for x in came))
check("one loose file, the swapped animation's", len([f for f in res["files"] if f.endswith(".cas")]) == 1)
transfer.undo(res["id"])
check("Undo: all of it back byte for byte", shas(dest) == before)
one = "type A\r\n\tanim\t\twalk\t\tx.cas\t-if:3 --id:-0.2,0,1\t-evt:s.evt ; mine\r\nanim run y.cas\r\n\r\ntype B\r\nanim walk z.cas"
check("set_lines: a line's sounds stay, a cleared one goes, a new one comes after the last, another type is not touched",
      animloose.set_lines(one, "a", {slot("walk"): ("n.cas", ["-if:5"]), slot("run"): None, IDLE: ("i.cas", [])})
      == f"type A\r\nanim\t\t{'walk':<32}\t\tn.cas\t\t-if:5\t-evt:s.evt\r\nanim\t\t{'stand_a_idle':<32}\t\ti.cas\r\n\r\ntype B\r\nanim walk z.cas")
check("set_lines: no such type", animloose.set_lines(one, "C", {}) is None)
pv = animkit.preview(dest, "MTW2_Spear", C(TROLL, skeleton="lotr_troll"))
check("a preview says which bone turns which", any("bone_pelvis" in n for n in pv.notes) and dict(pv.pairs)["bone_pelvis"].lower() == "bone_e_platform")
gone = next(i for i in filled_spear if slotneeds.needed(filled_spear + [WALK, IDLE, DEFAULT]).get(i, ("",))[0] == "crash")
p = animkit.plan_kit(dest, "", "MTW2_Spear", [C(gone, clear=True)], extend=True)
check(f"an action the game cannot do without, {skelslots.label(gone)}, is not emptied, and why is said",
      not p.ok and slotneeds.why(slotneeds.needed(filled_spear + [WALK, IDLE, DEFAULT])[gone][1]) in p.payload()["errors"][0] and skelslots.label(gone) in p.payload()["errors"][0])

# ---- 7) the whole pack scaled -----------------------------------------------------------
print("\n7) every action of a skeleton scaled into a new one")
before = shas(dest)
p = animkit.plan_kit(dest, "MTW2_Spear", "MTW2_Spear_troll", [], scale=[2.1, 2.1, 2.1])
filled = [i for i, _s in spear.filled()]
check(f"planned with no changes given: every filled slot ({len(filled)}) scaled",
      p.ok and sorted(r.slot for r in p.rows) == sorted(filled) and p.appends)
res = animkit.apply_kit(p)
pk = animpack.for_data(dest.data)
big, walk0 = pk.skeleton("MTW2_Spear_troll"), pk.skeleton("MTW2_Spear")
check("the base is untouched and the new skeleton plays new entries",
      big.slots[WALK].path != walk0.slots[WALK].path and walk0.slots[WALK].path == spear.slots[WALK].path)
e0 = animpack.resolve_slot(pk.anims, walk0.slots[WALK].path, walk0.scale)
e1 = animpack.resolve_slot(pk.anims, big.slots[WALK].path, big.scale)
from unittransfer import animloose  # noqa: E402
a0 = animloose.to_cas(pk.anims.read_entry(e0), walk0.bone_table(), e0.scale, e0.name, bone_scale=walk0.scale)
a1 = animloose.to_cas(pk.anims.read_entry(e1), big.bone_table(), e1.scale, e1.name, bone_scale=big.scale)
t0 = next(t for t in a0.tracks[1:] if t.pos_keys)
t1 = next(t for t in a1.tracks if t.name == t0.name)
ratio = max(abs(v) for v in t1.pos[:3]) / max(1e-6, max(abs(v) for v in t0.pos[:3]))
check(f"its walk's position keys are 2.1 times the base's ({ratio:.3f})", abs(ratio - 2.1) < 0.05)
# 2026-12-09, a spear troll that stood a man's size in the game: a packed
# action takes every bone's offset from its skeleton, so the skeleton's own
# bones are scaled too (as DaC's troll skeletons are, 2-5x a man's)
bone_ratios = [b1.pos[k] / b0.pos[k] for b0, b1 in zip(walk0.bones, big.bones)
               for k in range(3) if abs(b0.pos[k]) > 0.01]
check(f"the new skeleton's bones are 2.1 times the base's ({min(bone_ratios, default=0):.3f} to "
      f"{max(bone_ratios, default=0):.3f})", bone_ratios and all(abs(r - 2.1) < 1e-3 for r in bone_ratios))


def first_frame(anim):
    """Each bone's place on frame 0, from its parent's: offset plus key."""
    at = {}
    for i, t in enumerate(anim.tracks):
        par = at.get(t.parent, (0.0, 0.0, 0.0)) if t.parent is not None and t.parent >= 0 else (0.0, 0.0, 0.0)
        at[i] = tuple(par[k] + t.pivot[k] + (t.pos[k] if t.pos else 0.0) for k in range(3))
    return {t.name: at[i] for i, t in enumerate(anim.tracks)}


w0, w1 = first_frame(a0), first_frame(a1)
heads = (w0["bone_head"][1], w1["bone_head"][1])
check(f"the whole figure is 2.1 times as tall, not a man lifted by the pelvis (head {heads[0]:.3f} to {heads[1]:.3f})",
      abs(heads[1] / heads[0] - 2.1) < 0.01)
# 2026-12-11 (report R-20261209-B0EB27): a spear troll whose arms stayed a
# man's while the rest grew. Every bone's reach from its parent is 2.1 times
# the base's, in the pack and in the loose file the Armory plays.
row = next(r for r in p.rows if r.slot == WALK)
loose = row.loose_anim


def reach(anim):
    return {t.name.lower(): math.dist((0, 0, 0), t.pivot) for t in anim.tracks}


r0, r1, rl = reach(a0), reach(a1), reach(loose)
short = sorted(n for n, d in r0.items() if d > 0.01 and (abs(r1.get(n, 0) / d - 2.1) > 0.01
                                                        or abs(rl.get(n, 0) / d - 2.1) > 0.01))
print("     reach ratios:", {n: (round(r1.get(n, 0) / r0[n], 3), round(rl.get(n, 0) / r0[n], 3)) for n in short[:8]})
check(f"every bone, arms too, reaches 2.1 times as far in the pack and the loose file ({len(short)} do not: "
      f"{', '.join(short[:6])})", not short)
# 2026-12-12 (the same report, Fit): a man's walk carried onto a skeleton with
# the same bone names but other bone lengths (TAR's MTW2_Spear onto
# Reforged_Troll) was its bytes copied, so the troll walked on a man's bones.
# Carried, every bone keeps its own length and the root moves to its legs.
packs_now = animpack.for_data(dest.data)
fit_row = animkit.carry(dest, packs_now, animkit._base(packs_now, "MTW2_Spear_troll"), WALK,
                        animkit.Change(slot=WALK, skeleton="MTW2_Spear"))
f0, fbig = ({k.lower(): v for k, v in first_frame(x).items()} for x in (a0, fit_row.loose_anim))
arm0 = math.dist(f0["bone_rupperarm"], f0["bone_relbow"])
armf = math.dist(fbig["bone_rupperarm"], fbig["bone_relbow"])
check(f"a man's walk carried onto the same bones 2.1 times as long is not copied byte for byte "
      f"(upper arm {arm0:.3f} to {armf:.3f}, pelvis {f0['bone_pelvis'][1]:.3f} to {fbig['bone_pelvis'][1]:.3f})",
      not fit_row.errors and abs(armf / arm0 - 2.1) < 0.02 and abs(fbig["bone_pelvis"][1] / f0["bone_pelvis"][1] - 2.1) < 0.05)


def qmat(q):
    x, y, z, w = q
    return ((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
            (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
            (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)))


def fk(anim, k):
    """Each bone's world place on key ``k``, rotations and all (v3aPose's way)."""
    mm = lambda a, b: tuple(tuple(sum(a[r][i] * b[i][c] for i in range(3)) for c in range(3)) for r in range(3))
    mv = lambda m, v: tuple(sum(m[r][i] * v[i] for i in range(3)) for r in range(3))
    world, out = [], {}
    for t in anim.tracks:
        j = min(k, t.rot_keys - 1) if t.rot_keys else -1
        q = tuple(t.rot[j * 4:j * 4 + 4]) if j >= 0 else (0.0, 0.0, 0.0, 1.0)
        jp = min(k, t.pos_keys - 1) if t.pos_keys else -1
        p = tuple(t.pivot[i] + (t.pos[jp * 3 + i] if jp >= 0 else 0.0) for i in range(3))
        if t.parent is None or t.parent < 0:
            m, at = qmat(q), p
        else:
            pm, pp = world[t.parent]
            m, at = mm(pm, qmat(q)), tuple(a + b for a, b in zip(pp, mv(pm, p)))
        world.append((m, at))
        out[t.name.lower()] = at
    return out


def aim_error(src, dst, a, b, keys):
    """The worst angle, over ``keys``, between bone a to bone b in each."""
    worst = 0.0
    for k in keys:
        s, d = fk(src, k), fk(dst, k)
        u = [s[b][i] - s[a][i] for i in range(3)]
        v = [d[b][i] - d[a][i] for i in range(3)]
        c = sum(x * y for x, y in zip(u, v)) / (math.hypot(*u) * math.hypot(*v) or 1)
        worst = max(worst, math.degrees(math.acos(max(-1.0, min(1.0, c)))))
    return worst


# 2026-12-12: a troll's bones do not point the way a man's do at rest (its
# arms 10 to 17 degrees off). A man's rotations copied as they are aim its
# limbs that much wrong; turned by each bone's rest difference, they aim
# where the man's do. Here the target's elbow is turned 30 degrees at rest.
import copy  # noqa: E402
skew = copy.deepcopy(animkit._base(packs_now, "MTW2_Spear_troll"))
el = next(b for b in skew.bones if b.name.lower() == "bone_relbow")
c30, s30 = math.cos(math.radians(30)), math.sin(math.radians(30))
el.pos = (el.pos[0] * c30 - el.pos[1] * s30, el.pos[0] * s30 + el.pos[1] * c30, el.pos[2])
skew_row = animkit.carry(dest, packs_now, skew, WALK, animkit.Change(slot=WALK, skeleton="MTW2_Spear"))
frames = range(0, len(a0.key_times), max(1, len(a0.key_times) // 6))
err = aim_error(a0, skew_row.loose_anim, "bone_rupperarm", "bone_relbow", frames)
err_hand = aim_error(a0, skew_row.loose_anim, "bone_relbow", "bone_rhand", frames)
check(f"carried onto bones that point another way at rest, the upper arm and forearm aim where the man's do "
      f"(worst {err:.2f} and {err_hand:.2f} degrees off)", not skew_row.errors and err < 1.0 and err_hand < 1.0)
transfer.undo(res["id"])
check("one Undo takes the whole scaled skeleton out", shas(Mod(dest.root)) == before)
p = animkit.plan_kit(dest, "MTW2_Spear", "MTW2_Spear_one", [], scale=[1, 1, 1])
check("a scale of 1: refused", not p.ok)
r = h._anim_kit("kit_plan", {"mod": "Dest", "name": "Kit_Scaled", "base": "MTW2_Mace", "scale": [0.89, 0.89, 0.89]})
check("kit_plan takes scale with no changes", r.get("plan", {}).get("ok"))

# ---- 7b) a body preset's own shape --------------------------------------------------
# 2026-12-12: the Troll, Dwarf and Goblin presets copy Divide and Conquer EUR's
# own bone lengths (data/body_shapes.json), not one even scale: EUR's troll
# is 3.4 times a man at the thigh and 1.7 at the shin, its dwarf 0.65 at the
# shin and 1.1 at the upper arm. Every limb is aimed as the man's.
print("\n7b) every action carried onto a body preset's own bone lengths")
from unittransfer import animslot  # noqa: E402
for body in ("troll", "dwarf", "goblin"):
    want = animslot.body_shape(body)
    before = shas(Mod(dest.root))
    p = animkit.plan_kit(dest, "MTW2_Spear", f"MTW2_Spear_{body}", [], shape=body)
    res = animkit.apply_kit(p) if p.ok else {}
    pk2 = animpack.for_data(dest.data)
    made = pk2.skeleton(f"MTW2_Spear_{body}")
    got = animslot.rest_of(made) if made else {}
    off = max((math.dist(got[k], v) for k, v in want.items() if k in got), default=1.0)
    walk = next((r for r in p.rows if r.slot == WALK), None)
    loose = walk.loose_anim if walk else None
    worst = max((aim_error(a0, loose, a, b, frames) for a, b in
                 (("bone_rupperarm", "bone_relbow"), ("bone_relbow", "bone_rhand"),
                  ("bone_rthigh", "bone_rlowerleg"), ("bone_rlowerleg", "bone_rfoot"))), default=99) if loose else 99
    depth0 = animslot._leg_depth(spear, len(spear.bones))
    depth1 = animslot._leg_depth(made, len(made.bones)) if made else 0
    h0 = fk(a0, 0)["bone_pelvis"][1]
    h1 = fk(loose, 0)["bone_pelvis"][1] if loose else 0
    check(f"{body}: the new skeleton's bones are EUR's {want and len(want)} offsets ({off * 1000:.2f} mm off), "
          f"each limb aimed as the man's ({worst:.2f} degrees), the pelvis at the new legs' height "
          f"({h0:.3f} to {h1:.3f}, legs {depth1 / max(depth0, 1e-6):.2f} times as deep)",
          p.ok and made is not None and off < 1e-4 and worst < 1.0
          and abs(h1 / h0 - depth1 / depth0) < 0.02)
    if res:
        transfer.undo(res["id"])
    check(f"{body}: one Undo takes it out", shas(Mod(dest.root)) == before)
p = animkit.plan_kit(dest, "MTW2_Spear", "MTW2_Spear_ogre", [], shape="ogre")
check("a shape that is not a body preset: refused", not p.ok)

# ---- 8) the relentless presets ----------------------------------------------------------
print("\n8) the relentless presets (the TWCenter guide's, and DaC's own *_no_stun)")
KB = [skelslots.slots_of(f"knockback_{m}from_{d}")[0]
      for m in ("", "move_") for d in ("front", "right", "back", "left")]
DEF = [skelslots.slots_of(f"eager_defend_{n}")[0] for n in (
    "overhead_stab", "overhead_slashrl", "overhead_slashlr", "hi_stab_med", "hi_slashrl_med", "hi_slashlr_med",
    "mid_stab_med", "mid_slashrl_med", "mid_slashlr_med", "lo_stab", "lo_slashrl", "lo_slashlr")]
menu = animkit.slot_menu()
check("the slot menu still names every slot", len(menu["slots"]) == animpack.SKELETON_SLOTS)
pre = {p["id"]: p["slots"] for p in menu.get("presets", [])}
check("'relentless' clears the eight knockback actions", sorted(pre.get("relentless", [])) == sorted(KB))
check("'relentless_no_defend' adds the twelve blocking reactions",
      sorted(pre.get("relentless_no_defend", [])) == sorted(KB + DEF))
mace_filled = {i for i, _s in mace.filled()}
clears = [C(s, clear=True) for s in pre.get("relentless_no_defend", []) if s in mace_filled]
check(f"MTW2_Mace fills all twenty ({len(clears)})", len(clears) == 20)
before = shas(dest)
p = animkit.plan_kit(dest, "MTW2_Mace", "MTW2_Mace_relentless", clears)
check("the preset plans: " + errs(p), p.ok)
res = animkit.apply_kit(p)
made = animpack.for_data(dest.data).skeleton("MTW2_Mace_relentless")
ref = animpack.for_data(DAC / "data").skeleton("MTW2_Mace_no_stun")
check("it fills exactly the slots DaC's MTW2_Mace_no_stun fills",
      made is not None and ref is not None and {i for i, _s in made.filled()} == {i for i, _s in ref.filled()})
check("every slot it keeps plays what MTW2_Mace plays",
      made is not None and all(made.slots[i].path == mace.slots[i].path for i, _s in made.filled()))

# ---- 9) a kit from before 149m --------------------------------------------------------
# it kept its base's tables of attacks and defends: with this preset the men still reached
# for the blocks it had taken out, and the original game closed in their first fight
print("\n9) a kit made by an earlier version, its tables still the base's")
from unittransfer import modeldb, skeltables  # noqa: E402
pk = animpack.for_data(dest.data)
old = animpack.PackedSkeleton(pk.skels.read_entry(pk.skels.first("MTW2_Mace_relentless")))
good, old.tail = old.to_bytes(), pk.skeleton("MTW2_Mace").tail
animpack.replace_entry(pk.skels, pk.skels.first("MTW2_Mace_relentless"), old.to_bytes())
check("its tables do not know its slots; those of the skeletons beside it do",
      not skeltables.knows(old) and all(skeltables.knows(animpack.for_data(dest.data).skeleton(n)) for n in ("MTW2_Mace", "MTW2_Spear", "lotr_troll")))
stale = shas(dest)
modeldb.MENDED.clear()
running, animpack.game_running = animpack.game_running, lambda: ["medieval2.exe"]
animkit.mend_kits(dest)
check("not while the game holds the packs open", shas(dest) == stale and not modeldb.MENDED)
animpack.game_running = running
Mod(dest.root).modeldb
now = animpack.for_data(dest.data)
check("the next read of the mod puts them right, and that alone",
      now.skels.read_entry(now.skels.first("MTW2_Mace_relentless")) == good
      and all(now.skels.read_entry(now.skels.first(n)) == pk.skels.read_entry(pk.skels.first(n)) for n in ("MTW2_Mace", "MTW2_Spear")))
check("the page is told once, by name", len(modeldb.MENDED) == 1 and "MTW2_Mace_relentless" in " ".join(modeldb.MENDED[0]["notes"])
      and modeldb.MENDED[0]["kits"])
done = shas(dest)
Mod(dest.root).modeldb
check("and there is nothing left to mend", shas(dest) == done and len(modeldb.MENDED) == 1)
transfer.undo(modeldb.MENDED[0]["id"])
check("Undo in the Log puts the old bytes back", shas(dest) == stale)
Mod(dest.root).modeldb
check("and it is not made again after that", shas(dest) == stale and len(modeldb.MENDED) == 1)
back = animpack.for_data(dest.data)
animpack.replace_entry(back.skels, back.skels.first("MTW2_Mace_relentless"), good)
transfer.undo(res["id"])
check("one Undo takes the kit out", [e.name for e in animpack.for_data(dest.data).skels.entries] == [e.name for e in packs.skels.entries]
      or animpack.for_data(dest.data).skels.first("MTW2_Mace_relentless") is None)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
