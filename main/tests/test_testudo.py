"""A testudo for any shield unit: its motion made from the unit's own (unittransfer/testudo.py, testudomotion.py).

    python -m tests.test_testudo

The mod is small: DaC's text files, the packs of three of its skeletons
(MTW2_Spear, MTW2_Mace, MTW2_Dwarf_Mace) and the models of the units used.

1. The motion of a man and of a dwarf, two tiers and three: every clip there,
   turns whole and unbroken, no joint thrown about, stands and marches that
   loop, the moves between them starting and ending on them, the feet neither
   sinking nor flying, the shield over the man's own head. The weapon arm bent
   as the unit has it when it is ready to fight, through nobody; a long spear
   let down under the roof.
2. Who may have one: refused with the reason for an archer, a rider, a man
   with no shield, a unit that has one. A shield filed under another part's
   name is found by where it hangs and how wide it is; a strap is none. A man
   whose model has no shield may have one, posed as if he held an ordinary one.
3. Each way to have it, written and undone byte for byte: Spear Wall's place;
   an ability with a second entry; Shield Wall's place; M2EX's own, with and
   without side shields. What each needs, refused when it is not there. The
   unit file keeps its line ends, without which the game stops reading it, and
   a man is no wider than his ranks let him be. Two ranks for one unit and
   three for another are one job, each with its own name.
4. The script's settings keep what they had; a second job adds to them; the
   script itself, run on a stand-in for M2TWEOP, reads names and numbers.
5. The preview: matrices that put the model where the motion has it.
"""
import hashlib
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import animkit, animpack, animslot, config, mesh, skelslots, testudo, transfer  # noqa: E402
from unittransfer import edu as edu_mod  # noqa: E402
from unittransfer import testudomotion as motion  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

DAC = _realmod.mods() / "Divide_and_Conquer_EUR"
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return bool(cond)


if not (DAC / "data" / "animations" / "pack.dat").is_file():
    print("SKIPPED: needs Divide_and_Conquer_EUR installed")
    sys.exit(0)

cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"
animpack.game_running = lambda: []

real = Mod(DAC)
SKELETONS = ("MTW2_Spear", "MTW2_Mace", "MTW2_Swordsman", "MTW2_Dwarf_Mace", "MTW2_Dwarf_Spear", "MTW2_Pike")
by = real.modeldb.by_name()
may = [u for u in real.edu.units if not testudo._brace_ready(u) and not testudo._has(u)]


def fits(u, *kinds):
    e = by.get(u.soldier_model.lower())
    return e is not None and e.skeletons() and e.skeletons()[0] in kinds and all(
        (DAC / "data" / by[m.lower()].lods[0][0]).is_file() for m in [u.soldier_model] + u.armour_ug_models if m.lower() in by)


man = next(u for u in may if fits(u, "MTW2_Spear"))
dwarf = next(u for u in may if fits(u, "MTW2_Dwarf_Mace", "MTW2_Dwarf_Spear"))
print(f"  a man: {man.type}; a dwarf: {dwarf.type}")

# ---- 0) the small mod -------------------------------------------------------------
game = Path(_tmp.mkdtemp(prefix="ut_testudo_"))
root = game / "mods" / "Small"
data = root / "data"
wear = {m.lower() for u in (man, dwarf) for m in [u.soldier_model] + u.armour_ug_models}
for rel in ["descr_mount.txt"] + [by[m].lods[0][0] for m in wear if m in by]:
    f = DAC / "data" / rel
    if f.is_file():
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, data / rel)
# a dozen units and their models, so reading the mod again and again is quick
few = [man, dwarf, next(u for u in real.edu.units if u.category == "cavalry"),
       next(u for u in real.edu.units if u.kind() == "Infantry_Archer")] + real.edu.units[40:48]
few = [u for u in real.edu.units if u in few]
small_edu = (real.edu.preamble + "".join(u.raw for u in few)).replace("\r\n", "\n")
(data / "export_descr_unit.txt").write_bytes(small_edu.replace("\n", "\r\n").encode("latin-1"))     # as every mod's is
db = real.modeldb
was, need = list(db.entries), {n for u in few for n in u.model_names()} | wear
db.entries = [e for i, e in enumerate(was) if i == 0 or e.name.lower() in need]
(data / "unit_models").mkdir(exist_ok=True)
(data / "unit_models" / "battle_models.modeldb").write_bytes(db.to_text().encode("latin-1"))
db.entries = was
(data / "descr_skeleton.txt").write_bytes(b"; skeletons\r\n")
(data / "battle_config.xml").write_bytes(b"<config>\r\n    <combat-balancing>\r\n        <x>1</x>\r\n    </combat-balancing>\r\n</config>\r\n")
(data / "text").mkdir(exist_ok=True)
(data / "text" / "battle.txt").write_bytes("\ufeff{BMT_PHALANX}Special Ability: Spearwall formation\r\n".encode("utf-16-le"))
packs = animpack.for_data(DAC / "data")
skels, anims, seen = [], [], set()
for name in SKELETONS:
    e = packs.skels.first(name)
    if e is None:
        continue
    skels.append(e)
    for _i, slot in packs.skeleton(name).filled():
        hit = animpack.resolve_slot(packs.anims, slot.path, 1.0)
        if hit is not None and id(hit) not in seen:
            seen.add(id(hit))
            anims.append(hit)
(data / "animations").mkdir()
animpack._write_pack(packs.anims, anims, data / "animations" / "pack.dat", data / "animations" / "pack.idx")
animpack._write_pack(packs.skels, skels, data / "animations" / "skeletons.dat", data / "animations" / "skeletons.idx")


def shas():
    return {str(f.relative_to(game)): hashlib.sha1(f.read_bytes()).hexdigest() for f in game.rglob("*") if f.is_file()}


# ---- 1) the motion ----------------------------------------------------------------
print("\n1) the motion")
own = animpack.for_data(data)
LOOPS = ("front_stand", "cover_stand", "roof_stand_b", "roof_stand_c", "front_advance", "roof_advance", "roof_jog")
ENDS = {"ready_to_front": (None, "front_stand"), "roof_c_to_ready": ("roof_stand_c", None),
        "front_to_roof": ("front_stand", "roof_stand_c"), "ready_to_advance": (None, "front_advance"),
        "roof_c_to_advance": ("roof_stand_c", "roof_advance"), "roof_advance_to_stand": ("roof_advance", "roof_stand_c"),
        "front_advance_to_roof_advance": ("front_advance", "roof_advance"), "cover_to_roof": ("cover_stand", "roof_stand_c")}


def places(b, c, f):
    r, t = b.world(c.at(f), travel=False)
    return t[0]


def weapon_arm(b, c, k):
    """The weapon hand from its shoulder, as the chest has it, and the elbow's bend."""
    r, t = (x[0] for x in b.world(c.at(0), travel=False))
    s, e, h = (t[b.i[n]] for n in ("rupperarm", "relbow", "rhand"))
    yaw = np.radians(motion.yaw_of(r[b.i["torso"]]))
    turned = np.array([[np.cos(yaw), 0, -np.sin(yaw)], [0, 1, 0], [np.sin(yaw), 0, np.cos(yaw)]])
    bend = np.degrees(np.arccos(np.clip(motion._unit(s - e) @ motion._unit(h - e), -1, 1)))
    return turned @ (h - s) / k, float(bend)


for u, tiers in ((man, 2), (man, 3), (dwarf, 2), (dwarf, 3)):
    m = testudo.Made(Mod(root), own, u, tiers, "auto", True)
    b, every = m.maker.body, {**m.clips, **m.places}
    who = f"{u.type}, {tiers} tiers"
    check(f"{who}: every action has its clip", set(testudo.SLOTS.values()) <= set(m.clips))
    fast = {}
    for n, c in every.items():
        d = np.degrees(2 * np.arccos(np.clip(abs((c.rot[1:] * c.rot[:-1]).sum(-1)), 0, 1)))
        fast[n] = float(d.max())
    whole = all(np.isfinite(c.rot).all() and np.allclose(np.linalg.norm(c.rot, axis=-1), 1) and c.frames % 2 for c in every.values())
    check(f"{who}: whole turns, an odd count of frames", whole)
    top = max(fast, key=fast.get)
    check(f"{who}: no joint thrown about ({top} {fast[top]:.0f} degrees a frame)", fast[top] < 45)
    gap = max(float(abs(places(b, m.clips[n], 0) - places(b, m.clips[n], -1)).max()) for n in LOOPS)
    check(f"{who}: stands and marches loop ({gap * 100:.1f} cm)", gap < 0.01)
    ends = [(n, float(abs(places(b, m.clips[n], f) - (places(b, m.maker.ready, 0) if at is None else places(b, m.clips[at], 0))).max()))
            for n, pair in ENDS.items() for f, at in zip((0, -1), pair)]
    worst = max(ends, key=lambda x: x[1])
    check(f"{who}: the moves meet what they join ({worst[0]} {worst[1] * 100:.1f} cm)", worst[1] < 0.015)
    base = min(float(b.feet(m.maker.ready)[k][0][:, 1].min()) for k in ("lfoot", "rfoot"))
    low = min(float(x[0][:, 1].min()) for c in m.clips.values() for x in b.feet(c).values())
    check(f"{who}: the feet stay out of the ground ({(low - base) * 100:.1f} cm)", low > base - 0.04)
    g = m.maker.gear
    ids, inv = np.unique(g.shield, return_inverse=True)
    v = g.skin(m.clips["roof_stand_c"])
    over = motion.clearance(v[ids], inv.reshape(-1, 3), v[g.crown], 0.0)
    check(f"{who}: the roof is over his head ({over if over is None else round(over * 100, 1)} cm)", over is not None and over > -0.03)
    hold, bend = weapon_arm(b, m.maker.ready, m.maker.k)
    wall = ["front_stand", "front_advance"] + (["cover_stand"] if tiers == 3 else [])
    roof = [n for n in ("cover_stand", "roof_stand_b", "roof_stand_c", "roof_advance") if n not in wall]
    off = {n: (float(np.linalg.norm(weapon_arm(b, m.clips[n], m.maker.k)[0] - hold)), abs(weapon_arm(b, m.clips[n], m.maker.k)[1] - bend))
           for n in wall + ([] if g.long else roof)}
    far = max(off, key=lambda n: max(off[n][0] / 0.2, off[n][1] / 45))
    check(f"{who}: the weapon held as he fights ({far}: {off[far][0] * 100:.0f} cm and {off[far][1]:.0f} degrees off)",
          all(d < 0.2 and a < 45 for d, a in off.values()))
    if g.long:
        drop = min(float(hold[1] - weapon_arm(b, m.clips[n], m.maker.k)[0][1]) for n in roof)
        check(f"{who}: the spear let down under the roof ({drop * 100:.0f} cm)", drop > 0.1)
    # ten for his own shield; one for each of the sampled faces of the men and shields about him
    through = m.maker.crossing
    rank = max(through, key=through.get)
    check(f"{who}: no weapon through his shield, or more than brushing a neighbour ({rank} {through[rank]:.1f})", through[rank] < 3)
    if tiers == 3:
        a, z = (m.clips[n].root[0, 1] for n in ("front_stand", "cover_stand"))
        check(f"{who}: the front man kneels ({a:.2f} under {z:.2f})", a < 0.75 * z)

# ---- 2) who may have one ----------------------------------------------------------
print("\n2) who may have one")
o = testudo.overview(Mod(root))
rows = {r["type"]: r for r in o["units"]}
check("the man and the dwarf may", not rows[man.type]["why"] and not rows[dwarf.type]["why"])
for what, u in (("a rider", next(u for u in real.edu.units if u.category == "cavalry")),
                ("an archer", next(u for u in real.edu.units if u.kind() == "Infantry_Archer"))):
    try:
        testudo.plan(Mod(root), [u.type], testudo.options_of({"how": "vanilla"}))
        check(f"{what} is refused", False)
    except testudo.TestudoError as e:
        check(f"{what} is refused: {e}", rows[u.type]["why"] and u.type in str(e))

# reported 2026-12-27 of ago_beta: "the unit's model has no shield part" of men who carry one
def worn(mod, u):
    names = [n.lower() for n in u.armour_ug_models[:1] + [u.soldier_model]]
    return testudo._mesh_of(mod, next(by[n] for n in names if n in by).lods[0][0])


def gear_of(body, model):
    g = motion.Gear(body, model)
    return None if g.bare else g


bodies = {u.type: testudo.Made(Mod(root), own, u, 2, "auto", False).maker.body for u in (man, dwarf)}
for u in (man, dwarf):
    plain = gear_of(bodies[u.type], worn(real, u))
    for kind, part in (("handatt1", "shield1"), ("cloak", "shield_1"), ("Oval", "oval_01"), ("orcshield", "x")):
        m = worn(real, u)
        for g in m.groups:
            if motion.is_shield(g.name):
                g.name, g.texture_group = kind, part
        got = gear_of(bodies[u.type], m)
        check(f"{u.type}: his shield is found as {kind} / {part}", got is not None and len(got.shield) == len(plain.shield) and got.held == {kind.lower()})
    m = worn(real, u)
    m.groups = [g for g in m.groups if not motion.is_shield(g.name)]
    check(f"{u.type}: without it nothing else he wears is taken for one", gear_of(bodies[u.type], m) is None)
    m = worn(real, u)
    arms = next(g for g in m.groups if g.name.lower() == "primaryactive0")
    for g in m.groups:
        if motion.is_shield(g.name):
            arms.indices = arms.indices + g.indices
    m.groups = [g for g in m.groups if not motion.is_shield(g.name)]
    got = gear_of(bodies[u.type], m)
    check(f"{u.type}: one part with his weapon it is found too, and is no longer the weapon", got is not None and got.held == {"primaryactive0"}
          and abs(got.width - plain.width) < 0.02 and abs(got.reach - plain.reach) < 0.02)
for name, kind in (("Lorien Warders", "handatt1"), ("Liadan Spearmen", "oval"), ("Cardolan Men-at-Arms", "cloak"), ("Angmar Wretches", "orcshield"),
                   ("Watchmen Axeguard", "kite"), ("Mithril Bodyguard", "primaryactive0"), ("Armoured Half-Trolls", "bodies")):
    u = next((u for u in real.edu.units if u.type == name), None)
    if u is not None:
        got = gear_of(bodies[man.type], worn(real, u))
        check(f"{name}: the shield its model calls {kind}", got is not None and got.held == {kind})
for name in ("Mordor Trolls", "Savage Half-Trolls", "Troll Avengers"):
    u = next((u for u in real.edu.units if u.type == name), None)
    if u is not None:
        check(f"{name}: a shield in the stats and none in the model", gear_of(bodies[man.type], worn(real, u)) is None)
# the user, 2026-12-28: "make it so that users can add testudo if they want"
for u in (man, dwarf):
    m = testudo.Made(Mod(root), own, u, 2, "auto", False)
    bare = worn(real, u)
    bare.groups = [g for g in bare.groups if not motion.is_shield(g.name)]
    maker = motion.Maker(own, m.skeleton, bare, 2)
    clips, b = maker.clips(), maker.body
    hand = {n: float(places(b, clips[n], 0)[b.i["lhand"]][1]) for n in ("front_stand", "roof_stand_c")}
    his = {n: float(places(b, m.clips[n], 0)[b.i["lhand"]][1]) for n in hand}
    head = float(places(b, clips["roof_stand_c"], 0)[b.i["head"]][1])
    check(f"{u.type}: with no shield in the model he forms up as if he had one (hands {hand}, with his own {his})",
          maker.gear.bare and set(clips) == set(m.clips) and hand["roof_stand_c"] > head and all(abs(hand[n] - his[n]) < 0.25 * maker.k for n in hand))
    check(f"{u.type}: whole turns, and nothing put on the model", all(np.isfinite(c.rot).all() for c in clips.values()) and len(bare.positions) == 3 * bare.vertices)

# ---- 3) each way, written and undone -----------------------------------------------
print("\n3) each way, written and undone")


def refused(how, why):
    try:
        testudo.plan(Mod(root), [man.type], testudo.options_of({"how": how}))
        return check(f"{how} is refused without {why}", False)
    except testudo.TestudoError as e:
        return check(f"{how} is refused without {why}: {e}", True)


refused("eop_new", "M2TWEOP's script")
refused("eop_wall", "M2TWEOP's script")
refused("eop_shield", "M2TWEOP's script")
(game / "M2EX.exe").write_bytes(b"MZ an engine without")
refused("ex", "an engine that has one")
(game / "M2EX_own.exe").write_bytes(b"MZ combat-balancing/testudo/roof-only/top")
check("the engine with a testudo is found by what it reads", testudo.ex_engine(Mod(root)) == "M2EX_own.exe" and not testudo.closes_ranks(Mod(root)))
(game / "M2EX_own.exe").write_bytes(b"MZ combat-balancing/testudo/roof-only/top testudo_spacing")
check("and so is one that closes the ranks only while formed", testudo.closes_ranks(Mod(root)))
plan = dict(testudo.plan(Mod(root), [man.type], testudo.options_of({"how": "ex"})).extra_files)["export_descr_unit.txt"].decode("latin-1")
check("which the whole job then writes for", plan.count("testudo_spacing") == 1)
(game / "M2EX_own.exe").write_bytes(b"MZ combat-balancing/testudo/roof-only/top")
scripts = root / "eopData" / "eopScripts"
scripts.mkdir(parents=True)
(scripts / "luaPluginScript.lua").write_bytes(b"function draw(device)\r\nend\r\n")


def fields(text, name):
    block = next(u for u in Mod(root).edu.units if u.type == name)
    return block, testudo._field(block.raw, "formation").split(", ")[5:], testudo._field(block.raw, "soldier").split(", ")


before = shas()
for how, tiers, sides in (("vanilla", 2, False), ("eop_new", 2, False), ("eop_shield", 3, False), ("eop_wall", 3, False), ("ex", 2, False), ("ex", 2, True)):
    who = [man.type, dwarf.type] if how in testudo.OWN else [man.type]
    mod = Mod(root)
    p = testudo.plan(mod, who, testudo.options_of({"how": how, "tiers": tiers, "sides": sides, "name": "Shell",
                                                   "missiles": {"phalanx_missiles": 7, "shield_wall_missiles": 6, "sides_flank": 15}}))
    label = f"{how}{' with sides' if sides else ''}"
    if not check(f"{label}: planned ({testudo.payload(p)['errors'][:2]}), nothing written", p.ok and shas() == before):
        continue
    said = [] if how == "ex" else [s["code"] for s in testudo.explained(mod, man.type, testudo.options_of({"how": how, "tiers": tiers}), sides) if s["step"] in ("model", "spear", "wall", "own", "second", "second_shield")]
    done = animkit.apply_kit(p)
    u, form, soldier = fields("", man.type)
    m2 = Mod(root)
    if said:
        wrote = {x.type: x.raw for x in m2.edu.units}
        lines = [(re.search(r"(?m)^type +(.+)$", s).group(1), *line.split(None, 1)) for s in said[1:] for line in s.splitlines()]
        off = [(t, k, v, testudo._field(wrote.get(t, ""), k)) for t, k, v in lines if testudo._field(wrote.get(t, ""), k) != v]
        check(f"{label}: explained as it is written, {len(lines)} lines {off[:2]}", not off and {"soldier", "formation"} <= {k for _t, k, _v in lines} and said[0].split("\n")[0] == soldier[0])
    e = m2.modeldb.by_name()[soldier[0]]
    sk = animpack.for_data(data).skeleton(e.skeletons()[0])
    check(f"{label}: the unit has a model of its own on the new skeleton", soldier[0].endswith("_testudo") and sk is not None)
    slot = lambda a: sk.slots[skelslots.slots_of(a)[0]]  # noqa: E731
    clip = motion.read_clip(animpack.for_data(data), sk, "kneeling_brace")
    check(f"{label}: the brace actions play its clips", slot("kneeling_brace").path.endswith("/front_stand.cas")
          and slot("intermediate_brace_turn_45_ccw").delta_rot == -8192 and clip.frames == 61)
    check(f"{label}: the second rank covers the front man, whichever brace its wall gives it",
          slot("overhead_brace" if how in testudo.SHIELDS else "ready_brace").path.endswith("/cover_stand.cas")
          and slot("overhead_brace").path.endswith("/cover_stand.cas") == (how in testudo.SHIELDS))
    check(f"{label}: formation {form}", form == ["square", "shield_wall" if how.startswith("eop") else "phalanx"])
    raw = (data / "export_descr_unit.txt").read_bytes()
    check(f"{label}: the unit file's line ends as they were", raw.count(b"\n") == raw.count(b"\r\n") > 0)
    wide = {}
    for x in m2.edu.units:
        if x.type in who or x.type.endswith(" Testudo"):
            ranks, thick = testudo._field(x.raw, "formation").split(","), testudo._field(x.raw, "soldier").split(",")[4]
            wide[x.type] = 2 * float(thick) + 0.2 - min(float(ranks[0]), float(ranks[1]))
    check(f"{label}: a man no wider than his ranks let him be",
          wide and max(wide.values()) < 1e-6)
    names = [x.type for x in m2.edu.units]
    attrs = set(u.attributes) & {"testudo", "testudo_wall"}
    check(f"{label}: attribute {attrs or 'none'}", attrs == {"vanilla": set(), "eop_new": {"testudo"}, "eop_shield": {"testudo"}, "eop_wall": {"testudo_wall"}, "ex": {"testudo"}}[how])
    check(f"{label}: the mod is known to have it that way", testudo.used(m2) == ([how] if how != "vanilla" else []))
    if how in testudo.OWN:
        second = next(x for x in m2.edu.units if x.type == man.type + " Testudo")
        check(f"{label}: a second entry each, a spear wall, for nobody", testudo._field(second.raw, "formation").endswith("square, phalanx")
              and (testudo.STAYS in second.attributes) == (how == "eop_shield") and testudo.STAYS not in u.attributes and dwarf.type + " Testudo" in names and second.ownership == ["slave"]
              and "no_custom" in second.attributes and "testudo" not in second.attributes)
    else:
        check(f"{label}: no other entry", len(names) == len(few))
    others = [x.raw for x in m2.edu.units if x.type not in who and not x.type.endswith(" Testudo")]
    check(f"{label}: every other unit as it was", others == [x.raw for x in few if x.type not in who and not x.type.endswith(" Testudo")])
    now = testudo.numbers_now(m2).get(how, {})
    check(f"{label}: the next job starts from its numbers {now}", all(now[k] == v for k, v in {
        "eop_new": {"phalanx_missiles": 7}, "eop_shield": {"shield_wall_missiles": 6}, "eop_wall": {"shield_wall_missiles": 6}, "ex": {"sides_flank": 15, "roof_top": 12}}.get(how, {}).items()))
    if how.startswith("eop"):
        text = (scripts / "testudo" / "testudo_settings.lua").read_text(encoding="utf-8")
        want = "phalanx_missiles = 7" if how == "eop_new" else "shield_wall_missiles = 6"
        check(f"{label}: the script, its settings and its line", want in text and f'["{man.type}"] = "Shell"' in text
              and b'require("testudo/testudo")' in (scripts / "luaPluginScript.lua").read_bytes()
              and (root / "eopData" / "images" / "testudo_on.png").is_file())
    if how == "ex":
        xml = (data / "battle_config.xml").read_bytes().decode()
        check(f"{label}: the numbers and the words", "<flank>15</flank>" in xml and xml.count("<testudo>") == 1
              and "{BMT_TURTLE}Special Ability: Shell" in (data / "text" / "battle.txt").read_bytes().decode("utf-16"))
        own2 = animpack.for_data(data)
        there = [s for s in ("left", "right", "rear", "second") if own2.skels.first(f"{e.skeletons()[0]}_{s}")]
        check(f"{label}: places {there}", there == (["left", "right", "rear", "second"] if sides else ["rear", "second"]))
        parts = {g.name for g in mesh.read_mesh(data / m2.modeldb.by_name()[Mod(root).edu.units[names.index(man.type)].armour_ug_models[0]].lods[0][0]).groups} \
            if man.armour_ug_models else set()
        check(f"{label}: a shield for the other hand {'there' if sides else 'not needed'}", ("ShieldMirrored0" in parts) == sides)
    try:
        testudo.plan(m2, [man.type], testudo.options_of({"how": how}))
        check(f"{label}: may be given another in its place", how != "ex")
    except testudo.TestudoError as e2:
        check(f"{label}: not given twice: {e2}", how == "ex")
    transfer.undo(done["id"])
    after = shas()
    check(f"{label}: Undo puts every file back {[k for k in set(after) ^ set(before)][:3]}", after == before)

ranks, called = {man.type: 2, dwarf.type: 3}, {dwarf.type: 'Iron "Bulwark"'}
for how in ("eop_new", "ex"):
    p = testudo.plan(Mod(root), list(ranks), testudo.options_of({"how": how, "ranks": ranks, "names": called, "name": "Shell" if how == "ex" else ""}))
    done = animkit.apply_kit(p)
    m2 = Mod(root)
    if how == "eop_new":
        text = (scripts / "testudo" / "testudo_settings.lua").read_text(encoding="utf-8")
        check("eop_new: each has its own name on the button", f'["{man.type}"] = "Testudo"' in text and re.search(rf'\["{dwarf.type}"\] = "Iron Bulwark"', text))
    else:
        check("ex: one name for all, and a later job keeps it when none is typed in", testudo.name_ex(m2) == "Shell"
              and testudo.overview(m2)["name_ex"] == "Shell" and testudo.shape_of(testudo.options_of({"how": "ex"}), man.type) == (2, "Testudo"))
    check(f"{how}: one job for both", testudo.last_job(m2)["id"] == done["id"])
    if how == "eop_new":
        check(f"eop_new: the unit file says how many ranks {[testudo.now_of(u) for u in m2.edu.units if u.type in ranks]}",
              {u.type: testudo.now_of(u)["ranks"] for u in m2.edu.units if u.type in ranks} == ranks)
        half = shas()
        again = animkit.apply_kit(testudo.plan(m2, [man.type], testudo.options_of({"how": how, "ranks": {man.type: 3}})))
        m3 = Mod(root)
        u3 = next(u for u in m3.edu.units if u.type == man.type)
        check(f"eop_new: switched to three ranks in place, from its own model {u3.soldier_model}", testudo.now_of(u3)["ranks"] == 3
              and [u.type for u in m3.edu.units].count(man.type + " Testudo") == 1 and len(m3.edu.units) == len(m2.edu.units)
              and "_testudo_testudo" not in u3.soldier_model.lower())
        transfer.undo(again["id"])
        again = animkit.apply_kit(testudo.plan(m2, [man.type], testudo.options_of({"how": "eop_shield", "ranks": {man.type: 2}, "rules": {"clone_morale": 4}})))
        m3 = Mod(root)
        by = {u.type: u for u in m3.edu.units}
        check(f"eop_new: one switched to a Shield Wall beside one that is a Spear Wall {testudo.used(m3)}", testudo.used(m3) == ["eop_new", "eop_shield"]
              and [testudo.STAYS in by[t + " Testudo"].attributes for t in (man.type, dwarf.type)] == [True, False] and len(m3.edu.units) == len(m2.edu.units)
              and testudo._morale(by[man.type + " Testudo"].raw) == testudo._morale(by[man.type].raw) + 4)
        check("both numbers are in the script's settings", all(k in (scripts / "testudo" / "testudo_settings.lua").read_text(encoding="utf-8") for k in ("phalanx_missiles", "shield_wall_missiles")))
        transfer.undo(again["id"])
        check("eop_new: Undo of the switch leaves the first one", shas() == half)
    transfer.undo(done["id"])
    check(f"{how}: one Undo puts both back", shas() == before)
shapes = [testudo.shape_of(testudo.options_of({"how": "eop_new", "ranks": ranks, "names": called, "tiers": 2}), k) for k in (man.type, dwarf.type, "Another")]
check(f"ranks and names by unit {shapes}", shapes == [(2, "Testudo"), (3, "Iron Bulwark"), (2, "Testudo")])

names = {m.lower(): m for m in [man.soldier_model] + man.armour_ug_models}
for ranks, want in (((0.7, 0.62), 0.21), ((0.7, 0.45), 0.12), ((0.5, 0.62), 0.15)):
    thick = {float(testudo._field(x, "soldier").split(",")[4]) for x in testudo._entry_for(man, "eop_new", names, ranks)[::2]}
    check(f"ranks {ranks} apart: a man counts {thick} wide, as the game lets none closer than twice that and 0.2", thick == {want})

# he stands as far apart as he did until he is formed (Discord, 2026-12-28); one whose ranks an older testudo closed gets them back
apart = lambda raw: testudo._field(raw, "formation").split(", ")[:2]  # noqa: E731
his, tight = apart(man.raw), ["0.7", "0.62"]
for how, want in (("vanilla", (tight, None)), ("ex", (tight, None)), ("eop_wall", (his, None)), ("eop_shield", (his, his)), ("eop_new", (his, tight))):
    raw, _notes, second = testudo._entry_for(man, how, names, (0.7, 0.62))
    got = (apart(raw), apart(second) if second else None)
    check(f"{how}: apart {got}, his own {his}", [float(x) for x in his] != [0.7, 0.62] and got == want)
raw, _notes, _second = testudo._entry_for(man, "ex", names, (0.7, 0.62), True)
check(f"ex, on an engine that closes them only while formed: his own {apart(raw)}, and {testudo._field(raw, 'testudo_spacing')} for the testudo",
      apart(raw) == his and testudo._field(raw, "testudo_spacing") == "0.7, 0.62" and testudo._field(raw, "soldier") == testudo._field(testudo._entry_for(man, "ex", names, (0.7, 0.62))[0], "soldier"))
again = edu_mod.parse_text(raw).units[0]
again_names = {**names, again.soldier_model.lower(): again.soldier_model}
for how, closes, want in (("ex", True, (his, "0.7, 0.62")), ("ex", False, (tight, "")), ("eop_wall", False, (his, ""))):
    r = testudo._entry_for(again, how, again_names, (0.7, 0.62), closes)[0]
    check(f"given one again, {how}{', closing' if closes else ''}: {apart(r)} {testudo._field(r, 'testudo_spacing') or 'no line'}", (apart(r), testudo._field(r, "testudo_spacing")) == want)
for loose, want in (("2.6, 2.4", ["1.3", "1.2"]), ("2, 2", ["1", "1"]), ("1.2, 1.2", ["1", "1"]), ("0.9, 0.9", ["0.9", "0.9"])):
    old = edu_mod.parse_text(re.sub(r"(?m)^(formation[ \t]+)[^\r\n]*", rf"\g<1>0.8, 0.62, {loose}, 5, square, shield_wall", edu_mod.add_attribute(man.raw, "testudo"))).units[0]
    got = apart(testudo._entry_for(old, "eop_new", {**names, old.soldier_model.lower(): old.soldier_model}, (0.7, 0.62))[0])
    check(f"one with an older testudo, loose ranks {loose}: half of them, and a metre at least {got}", got == want)

(data / "export_descr_unit.txt").write_bytes(small_edu.encode("latin-1"))
bare = dict(testudo.plan(Mod(root), [man.type], testudo.options_of({"how": "eop_new"})).extra_files)["export_descr_unit.txt"]
check("a unit file with bare line ends keeps those", b"\r" not in bare and bare.count(b"\n") > small_edu.count("\n"))
(data / "export_descr_unit.txt").write_bytes(small_edu.replace("\n", "\r\n").encode("latin-1"))

# ---- 4) the settings and the script ------------------------------------------------
print("\n4) the settings and the script")
one = testudo._settings_lua("", {'A "b"': "Shell"}, {"shield_wall_missiles": 9})
two = testudo._settings_lua(one, {"C": "Testudo"}, {"phalanx_missiles": 5})
check("a second job keeps the first's", all(x in two for x in ('["A \\"b\\""] = "Shell"', '["C"] = "Testudo"', "phalanx_missiles = 5", "shield_wall_missiles = 9")))
try:
    from lupa import lua51
except ImportError:
    lua51 = None
    print("  (no lupa here: the script is not run)")
if lua51:
    lua = lua51.LuaRuntime()
    lua.execute("""
      M2TWEOP={setShieldWallMissileDefense=function(n) wall=n end,setPhalanxMissileDefense=function(n) phalanx=n end}
      unitBattleProperties={guardMode=1}
      local function E(t,a,i) return {eduType=t,index=i,canPhalanx=1,hasAttribute=function(_,x) return x==a end} end
      edu={E("C","testudo",0),E("C Testudo","",1),E('A "b"',"testudo_wall",2)}
      M2TWEOPDU={getEduEntryNum=function() return 3 end,getEduEntry=function(i) return edu[i+1] end,
        getEduEntryByType=function(t) for _,e in ipairs(edu) do if e.eduType==t then return e end end end,
        getEopEduEntryByID=function() return {} end}
      sel={}; M2TW={battle={battleState=3,sidesNum=0},uiCardManager=setmetatable({getSelectedUnitCard=function(_,i) return sel[i+1] end},{__index=function() return #sel end})}
    """)
    lua.globals().settings = two
    lua.execute('package.loaded["testudo/testudo_settings"]=loadstring(settings)()')
    lua.globals().script = (testudo.ART / "testudo.lua").read_text(encoding="utf-8")
    lua.execute('loadstring(script)("testudo/testudo"); onBattleDeploymentPhaseCommenced()')
    g = lua.globals()
    check(f"the numbers are set as a battle starts (wall {g.wall}, spear wall {g.phalanx})", g.wall == 9 and g.phalanx == 5)
    lua.execute('U=function(e,f) return {eduEntry=e,getFormation=function() return f end} end')
    lua.execute('sel={{eduEntry=edu[3]}}; z=onCreateTooltip("Special Ability: Shield wall")')
    check(f"a unit that cannot be asked how it stands does not stop the tooltip ({g.z})", g.z == "Special Ability: Shell")
    lua.execute('sel={U(edu[3],2)}; a=onCreateTooltip("Special Ability: Shield wall"); sel={U(edu[1],2)}; b=onCreateTooltip("Special Ability: Shield wall"); '
                'sel={U(edu[1],2),U(edu[3],2)}; c=onCreateTooltip("Special Ability: Shield wall")')
    check(f"the button says each unit's name ({g.a}; {g.b}; both {g.c})", (g.a, g.b, g.c) == (
        "Special Ability: Shell", "Special Ability: Testudo", "Special Ability: Testudo"))
    # one left standing in its Shield Wall (7) on its second entry, whose ability is a Spear Wall it is not in
    lua.execute('sel={U(edu[2],7)}; d=onCreateTooltip("Special Ability: Spearwall formation"); sel={U(edu[2],7),U(edu[1],2)}; e=onCreateTooltip("Special Ability: Spearwall formation")')
    check(f"formed as a Shield Wall its button says it leaves ({g.d}), but not while another selected is not formed ({g.e})", (g.d, g.e) == (
        "Disable Special Ability: Leave the Testudo", "Special Ability: Testudo"))
    lua.execute('edu[2]=(function(e) e.hasAttribute=function(_,x) return x=="testudo_shield" end return e end)(edu[2]); table.remove(edu,3); wall=nil; '
                'M2TWEOPDU.getEduEntryNum=function() return 2 end; onBattleFinished=nil; onCreateTooltip=nil; loadstring(script)("testudo/testudo"); onBattleDeploymentPhaseCommenced()')
    check(f"a mod whose only Shield Wall is a testudo of its own has the number set too ({g.wall})", g.wall == 9)

# ---- 5) the preview ----------------------------------------------------------------
print("\n5) the preview")
head, blob, _model = testudo.preview(Mod(root), man.type, testudo.options_of({"how": "ex", "sides": True, "tiers": 2}))
m = testudo.Made(Mod(root), own, man, 2, "auto", True)
raw = np.frombuffer(blob, "<f4")
g = m.maker.gear
c = head["clips"]["left_advance"]
f = 5
mats = raw[c["start"] + f * 240:c["start"] + (f + 1) * 240].reshape(20, 3, 4)
pts = np.concatenate([g.points, np.ones((len(g.points), 1))], 1)
drawn = sum(g.weights[:, k, None] * np.einsum("nij,nj->ni", mats[g.bone[:, k]], pts) for k in (0, 1))
check("its matrices put the model where the motion does", np.allclose(drawn, g.skin(m.places["left_advance"], f), atol=1e-4))
check("the men at the sides have their own", head["use"]["stand"]["left"] == "left_stand" and head["use"]["march"]["right"] == "right_advance")

shutil.rmtree(game, ignore_errors=True)
print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
