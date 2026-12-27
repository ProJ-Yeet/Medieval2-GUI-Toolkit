"""Rome 7: one game's animations in the other's pack (:mod:`unittransfer.animcross`).

    python -m tests.test_animcross

The first part needs no game: two small skeletons and an animation written here, converted
both ways, then a copy made, planned, written into a small pack and undone. The rest takes
the installed Rome and Medieval II: a javelinman's throw, the skeletons a hoplite's
phalanx and a legionary's sword and testudo move by, held against what the viewer makes of
the originals; and a legionary ported with his own animations into a small mod.
"""
import math
import struct
import sys
from array import array
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _minimod, _realmod, _tmp  # noqa: E402
from unittransfer import animcross, animpack, animview, casanim, config, mesh, rome, romeport, skelslots, transfer  # noqa: E402
from unittransfer.animedit import _qmul  # noqa: E402
from unittransfer.animslot import _qrot  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_animcross_"))
config.CONFIG_DIR, config.BACKUP_DIR = tmp / "cfg", tmp / "cfg" / "backups"
config.SETTINGS_PATH, config.LOG_PATH = tmp / "cfg" / "settings.json", tmp / "cfg" / "transfers.json"
config._cache_dir = tmp / "cache"
config._cache_dir.mkdir()
animpack.game_running = lambda: []                 # the suite never waits on a real game


# ---------------------------------------------------------------------------
# what the viewer makes of an animation

def world(anim):
    """Per frame, ``{bone: (place, turn)}`` in the world, from the viewer's own sampling."""
    out = []
    for t in anim.key_times:
        got, at = [], {}
        for track, row in zip(anim.tracks, casanim.sample(anim, float(t)) if t < anim.key_times[-1] else last(anim)):
            p, q = row["pos"], row["rot"]
            if track.parent >= 0 and got:
                pp, pq = got[track.parent]
                p, q = tuple(a + b for a, b in zip(pp, _qrot(pq, p))), _qmul(pq, q)
            got.append((p, q))
            at[track.name.lower()] = (p, q)
        out.append(at)
    return out


def last(anim):
    """The last key: :func:`casanim.sample` loops back to the first there."""
    rows = []
    for t in anim.tracks:
        rows.append({"rot": tuple(t.rot[-4:]) if len(t.rot) else (0.0, 0.0, 0.0, 1.0),
                     "pos": tuple(a + b for a, b in zip(t.pivot, t.pos[-3:])) if len(t.pos) else t.pivot})
    return rows


def read(data, skeleton, rescale=1.0):
    return casanim.read_packed_bytes(data, "a.cas", skeleton.bone_table(), rescale=rescale)


def apart(a, b, skip=("scene root",)):
    """The furthest two animations have any bone of both apart, in metres, and in any
    point 1 m from it (so a turn is measured too), over the frames both have."""
    worst = 0.0
    for fa, fb in zip(world(a), world(b)):
        for name in set(fa) & set(fb) - set(skip):
            (pa, qa), (pb, qb) = fa[name], fb[name]
            worst = max(worst, math.dist(pa, pb))
            for v in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)):
                worst = max(worst, math.dist(_qrot(qa, v), _qrot(qb, v)))
    return worst


def travelled(data):
    a = animpack.PackedAnimation(data)
    return tuple(a.control[3 * (a.frames - 1) + k] - a.control[k] for k in range(3))


# ---------------------------------------------------------------------------
# parts written here

def unit_q(*v):
    n = math.sqrt(sum(x * x for x in v))
    return tuple(x / n for x in v)


def skeleton_bytes(bones, slots, romes, speeds=(1.5, 3.0, 4.0)):
    """``bones`` as (name, parent, place), ``slots`` as {index: (path, impact frame)}."""
    head = struct.pack("<fIf" if romes else "<fHf", 1.0, len(bones), 0.5)
    body = b"".join(animpack.Bone(n, 0, p, parent, b"\0\0\0\0", 0, (0.0,) * 12).to_bytes(romes)
                    for n, parent, p in bones)
    out = []
    for i in range(animpack.ROME_SLOTS if romes else animpack.SKELETON_SLOTS):
        if i not in slots:
            out.append(b"\0")
            continue
        s = animpack.Slot()
        s.path, s.impact_frame = slots[i]
        s.delta_rot, s.impact, s.delta_angle, s.delta_length = 0, (0.0, 0.0, 1.0), 0, 0.0
        s.impact_dist, s.min_turn, s.max_turn, s.launch = 0.0, 100, 200, (0.0, 0.0, 1.0)
        s.events = [animpack.Event(1, 2, 4, "SWING", 0, 0, 0)]
        s.evade_parry, s.probability = 1, 50
        out.append(s.to_bytes(romes))
    return head + body + b"".join(out) + struct.pack("<3f", *speeds) + bytes(2 if romes else 4)


def skeleton(bones, slots, romes, **kw):
    sk = animpack.PackedSkeleton(skeleton_bytes(bones, slots, romes, **kw))
    for b, (name, _p, _v) in zip(sk.bones, bones):
        b.name = name
    return sk


#: Rome's arm hangs from the torso; Medieval II puts a collarbone between, and a jaw on the head
ROME_BONES = [("bone_pelvis", -1, (0.0, 0.0, 0.0)), ("bone_torso", 0, (0.0, 0.4, 0.0)),
              ("bone_Rupperarm", 1, (0.179, 0.078, -0.024)), ("bone_Rhand", 2, (0.6, 0.0, 0.0)),
              ("bone_cloak_top", 1, (0.0, -0.1, -0.2))]
M2_BONES = [("bone_pelvis", -1, (0.0, 0.0, 0.0)), ("bone_torso", 0, (0.0, 0.4, 0.0)),
            ("bone_Rclavical", 1, (0.013, 0.13, -0.027)), ("bone_Rupperarm", 2, (0.165, -0.052, 0.003)),
            ("bone_Rhand", 3, (0.6, 0.0, 0.0)), ("bone_jaw", 1, (0.0, 0.3, 0.0))]


def anim_bytes(bones, frames, romes):
    """Every bone turning and moving, the root walking: frame by frame, written out."""
    rot, pos, ctrl = array("f"), array("f"), array("f")
    for f in range(frames):
        ctrl.extend((0.01 * f, 0.9 + 0.005 * f, 0.1 * f))
        for b, (_n, _p, place) in enumerate(bones):
            rot.extend(unit_q(0.1 * b + 0.02 * f, 0.05 * f, 0.03 * b, 1.0))
            pos.extend((0.0, ctrl[3 * f + 1], 0.0) if b == 0 else [v + 0.002 * f for v in place])
    steps = array("f", [0.0] * ((frames - 1) // 2 * 3 if romes else frames * 2))
    left = array("f", [0.0] * ((frames - 1) // 2 if romes else frames))
    return (struct.pack("<HHB", frames, len(bones), len(bones)) + rot.tobytes() + pos.tobytes()
            + steps.tobytes() + left.tobytes() + ctrl.tobytes() + array("f", [0.0] * 8).tobytes()
            + ((1 << len(bones)) - 1).to_bytes(8, "little"))


print("an animation written here, both ways")
r_walk, m_walk = anim_bytes(ROME_BONES, 7, True), anim_bytes(M2_BONES, 7, False)
r_sk, m_sk = skeleton(ROME_BONES, {}, True), skeleton(M2_BONES, {}, False)
out = animcross.convert(r_walk, r_sk, m_sk)
a = animpack.PackedAnimation(out)
check("Rome's becomes Medieval II's, and parses back to its own bytes",
      not a.rome and a.to_bytes() == out and (a.frames, a.rot_bones, a.pos_bones) == (7, 6, 6))
check("every bone both have is where it was, turned as it was", apart(read(r_walk, r_sk), read(out, m_sk)) < 0.001)
check("the collarbone and the jaw rest at their own places",
      all(max(abs(x - y) for x, y in zip(a.rotation(f, b), (0, 0, 0, 1))) < 1e-6 for f in range(7) for b in (2, 5))
      and all(abs(a.positions[(f * 6 + 2) * 3 + k] - M2_BONES[2][2][k]) < 1e-6 for f in range(7) for k in range(3)))
check("the root goes as far, a step a frame", math.dist(travelled(out), travelled(r_walk)) < 0.001
      and abs(a.steps[1] - 0.1) < 1e-6 and len(a.distance_left) == 7 and abs(a.positions[0]) == 0.0)
out = animcross.convert(m_walk, m_sk, r_sk)
a = animpack.PackedAnimation(out)
check("Medieval II's becomes Rome's, and parses back", a.rome and a.to_bytes() == out and a.pos_bones == 5)
check("the collarbone's turn is in the upper arm and the shoulder keeps its place",
      apart(read(m_walk, m_sk), read(out, r_sk)) < 0.001)
check("Rome's steps are two frames long and its pelvis keeps each step",
      len(a.distance_left) == 3 and abs(a.steps[2] - 0.2) < 1e-6 and abs(a.positions[5 * 3 + 2] - 0.1) < 1e-6)
even = animcross.convert(anim_bytes(M2_BONES, 6, False), m_sk, r_sk)
check("an even count of frames is made odd, the last pose held", animpack.PackedAnimation(even).frames == 7)

print("the slot table")
for into_rome in (False, True):
    t = animcross.slot_table(into_rome)
    check(f"{'into Rome' if into_rome else 'into Medieval II'}: {len(t)} actions, no source for two slots",
          len(set(t.values())) == len(t) > 150)
romes = {n for i in range(animpack.ROME_SLOTS) for n in skelslots.names(i, True)}
theirs = {n for i in range(animpack.SKELETON_SLOTS) for n in skelslots.names(i)}
check("each name in the map is one game's and the other's",
      all(k in romes and v in theirs and k not in theirs for k, v in animcross.NAMES.items()))

print("a copy, planned into a small pack, written and undone")


def write_pack(folder, stem, magic, items, version, version2):
    """``items`` as [(name, bytes, scale or None)], laid end to end."""
    entries, at = [], animpack.HEADER_SIZE
    for name, body, scale in items:
        counts = () if scale is None else (scale, *struct.unpack_from("<HHB", body))
        entries.append(animpack.PackEntry(name, at, len(body), *counts))
        at += len(body)
    idx = animpack.PackIndex(magic, entries, version, version2)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stem}.idx").write_bytes(idx.to_bytes())
    (folder / f"{stem}.dat").write_bytes(idx.header() + b"".join(b for _n, b, _s in items))


def packs(data, skeletons, anims, romes):
    folder = Path(data) / "animations"
    write_pack(folder, "pack", animpack.ANIM_MAGIC, [(n, b, 1.0) for n, b in anims.items()], 4 if romes else 9, 0)
    write_pack(folder, "skeletons", animpack.SKEL_MAGIC, [(n, b, None) for n, b in skeletons.items()],
               3 if romes else 14, 0 if romes else 24)


# Rome's bones have no names in the pack: theirs come from a model, which these have not got
real_names = rome.bone_names
rome.bone_names = lambda data, parents: [n for n, _p, _v in ROME_BONES]
# walk and the missile's release in both; the standing pose in the source alone,
# and an eager attack and the default in the destination alone
r_slots = {0: ("data/animations/r_stand.cas", 0), 16: ("data/animations/r_walk.cas", 3),
           85: ("data/animations/r_throw.cas", 5)}
m_slots = {11: ("data/animations/m_walk.cas", 1), 83: ("data/animations/m_throw.cas", 2),
           232: ("data/animations/m_eager.cas", 1), 686: ("data/animations/m_walk.cas", 0)}
rome_data, m2_data = tmp / "rome" / "data", tmp / "m2" / "data"
packs(rome_data, {"fs_man": skeleton_bytes(ROME_BONES, r_slots, True, speeds=(1.8, 5.0, 6.2))},
      {p: anim_bytes(ROME_BONES, 9 + 2 * k, True) for k, (p, _i) in enumerate(r_slots.values())}, True)
packs(m2_data, {"MTW2_Man": skeleton_bytes(M2_BONES, m_slots, False)},
      {p: anim_bytes(M2_BONES, 5 + 2 * k, False) for k, p in enumerate(dict.fromkeys(p for p, _i in m_slots.values()))}, False)
before = {f.name: f.read_bytes() for f in (m2_data / "animations").iterdir()}
made = animcross.build(rome_data, m2_data, "fs_man", "MTW2_Man", "test")
new = animpack.PackedSkeleton(made.skeleton)
base = animpack.for_data(m2_data).skeleton("MTW2_Man")
check("the copy fills every slot the base filled and no other", [s is not None for s in new.slots]
      == [s is not None for s in base.slots] and len(new.slots) == animpack.SKELETON_SLOTS)
check("walk and the throw are the Rome man's, the rest the base's",
      (made.carried, made.filled) == (2, 4) and new.slots[11].path in made.anims and new.slots[83].path in made.anims
      and [new.slots[i].path for i in (232, 686)] == [m_slots[232][0], m_slots[686][0]])
check("with his blow's frame, the base's cue stretched to the new length and its defence",
      new.slots[83].impact_frame == 5 and (new.slots[83].events[0].start, new.slots[83].events[0].end) == (4, 8)
      and (new.slots[83].evade_parry, new.slots[83].probability) == (1, 50))
check("his walking speed, and none for the run and charge the base has not got",
      [round(v, 2) for v in new.speeds] == [1.8, 0.0, 0.0])
animcross.write([made], tmp / "made" / "data", m2_data)
plan = animpack.plan_port(tmp / "made" / "data", m2_data, [made.name], tag="test")
check("the plan adds one skeleton and its two animations, the base's slots left alone",
      plan.ok and [(s.action, s.dest_name) for s in plan.skeletons] == [("add", made.name)]
      and [x.action for x in plan.anims] == ["append", "append"])
manifest = animpack.apply_port(plan, tmp / "backup")
got = animpack.for_data(m2_data)
check("written: the skeleton is there and each of its animations", got.skeleton(made.name) is not None
      and all(x in got.anims for x in got.skeleton(made.name).animation_paths()))
again = animpack.plan_port(tmp / "made" / "data", m2_data, [made.name], tag="test")
check("planned again, it is found there", [s.action for s in again.skeletons] == ["reuse"] and again.appended() == (0, 0))
animpack.undo_appended(m2_data, manifest["appended"])
for rel in manifest["backed_up"]:
    (m2_data / rel).write_bytes((tmp / "backup" / "data" / rel).read_bytes())
check("and Undo puts back every byte", {f.name: f.read_bytes() for f in (m2_data / "animations").iterdir()} == before)

into = animcross.plan_into_rome(SimpleNamespace(name="M2 Test", data=m2_data),
                                SimpleNamespace(name="rome", data=rome_data), "MTW2_Man", "fs_man")
check("the other way: a plan into Rome's packs", into.ok and [s.action for s in into.skeletons] == ["add"]
      and len([x for x in into.anims if x.appends]) == 2)
before = {f.name: f.read_bytes() for f in (rome_data / "animations").iterdir()}
manifest = animpack.apply_port(into, tmp / "backup2")
sk = animpack.for_data(rome_data).skeleton(into.skeletons[0].dest_name)
check("written as Rome's: 300 slots, the base's filled, Rome's animations",
      sk is not None and sk.rome and [i for i, _s in sk.filled()] == sorted(r_slots)
      and animpack.for_data(rome_data).animation(sk.slots[85].path).rome)
animpack.undo_appended(rome_data, manifest["appended"])
for rel in manifest["backed_up"]:
    (rome_data / rel).write_bytes((tmp / "backup2" / "data" / rel).read_bytes())
check("and undone", {f.name: f.read_bytes() for f in (rome_data / "animations").iterdir()} == before)
check("a skeleton that is not there is said", not animcross.plan_into_rome(
    SimpleNamespace(name="M2", data=m2_data), SimpleNamespace(name="rome", data=rome_data), "nobody", "fs_man").ok)
rome.bone_names = real_names


# ---------------------------------------------------------------------------
# the installed games

GAME = _realmod.GAME_FOUND
install = next((p for p in sorted(GAME.parent.glob("Rome Total War*")) if rome.folders(p)), None) if GAME else None
if install is None or not (GAME / "data" / "animations" / "pack.idx").is_file():
    print("SKIPPED part: the games' own animations - no Rome: Total War beside Medieval II")
else:
    R, M = animpack.for_data(install / "data"), animpack.for_data(GAME / "data")

    def originals(packs, sk, slots):
        for i in slots:
            data, factor = packs.animation_for(sk.slots[i].path, sk.scale)
            yield i, data, factor

    def some(sk, *names, every=1):
        """The filled slots whose name starts with one of ``names``, every so many."""
        return [i for i, _s in sk.filled() if any(n.startswith(names) for n in skelslots.names(i, sk.rome))][::every]

    def holds(label, packs, donor, base, slots):
        worst = root = 0.0
        whole = True
        for i, data, factor in originals(packs, donor, slots):
            out = animcross.convert(data, donor, base, factor)
            a = animpack.PackedAnimation(out)
            whole &= a.to_bytes() == out and a.rome == base.rome
            worst = max(worst, apart(read(data, donor, factor), read(out, base)))
            moved = tuple(v * factor for v in travelled(data))
            root = max(root, math.dist(moved, travelled(out)))
        check(f"{label}: {len(slots)} actions, every bone within {worst * 1000:.3f} mm and the root's way "
              f"within {root * 1000:.3f} mm", slots and whole and worst < 0.001 and root < 0.001)

    print("Rome's into Medieval II's form")
    base = M.skeleton("MTW2_Fast_Javelin")
    man = R.skeleton("fs_javelinman")
    holds("a javelinman's throw", R, man, base, some(man, "attack_miss_"))
    spear = R.skeleton("fs_spearman")
    holds("a hoplite's phalanx", R, spear, M.skeleton("MTW2_Spear"), some(spear, "ready", "advance", "attack", every=3))
    sword = R.skeleton("fs_slow_swordsman")
    holds("a legionary's sword", R, sword, M.skeleton("MTW2_Swordsman"), some(sword, "attack", "die", every=4))
    holds("and his testudo", R, sword, M.skeleton("MTW2_Swordsman"), some(sword, "testudo", every=6))

    print("Medieval II's into Rome's form")
    for name, onto in (("MTW2_Fast_Javelin", "fs_javelinman"), ("MTW2_Spear", "fs_spearman")):
        donor = M.skeleton(name)
        holds(name, M, donor, R.skeleton(onto), some(donor, "attack", "walk", "die", "ready", every=6))

    print("the copies")
    for donor, onto in (("fs_javelinman", "MTW2_Fast_Javelin"), ("fs_swordsman", "MTW2_Swordsman")):
        made = animcross.build(install / "data", GAME / "data", donor, onto, "rome")
        new, was = animpack.PackedSkeleton(made.skeleton), M.skeleton(onto)
        check(f"{donor} on {onto}: {made.carried} of {made.filled} actions his, every filled slot filled",
              [s is not None for s in new.slots] == [s is not None for s in was.slots] and made.carried > 60
              and [b.name for b in new.bones] == [b.name for b in was.bones] and new.scale == was.scale)
    made = animcross.build(GAME / "data", install / "data", "MTW2_Swordsman", "fs_swordsman", "m2")
    new, was = animpack.PackedSkeleton(made.skeleton), R.skeleton("fs_swordsman")
    check(f"and into Rome: {made.carried} of {made.filled}", new.rome and made.carried > 60
          and [s is not None for s in new.slots] == [s is not None for s in was.slots])

    print("a legionary with his own animations, into a small mod")
    van = M.skeleton("MTW2_Fast_Javelin")
    skels = {n: M.skels.read_entry(M.skels.first(n)) for n in ("MTW2_Fast_Javelin", "MTW2_Fast_Swordsman")}
    anims = {}
    for n in skels:
        sk = M.skeleton(n)
        for _i, s in sk.filled():
            e = animpack.resolve_slot(M.anims, s.path, sk.scale)
            anims[e.name] = M.anims.read_entry(e)
    source = Mod(install)
    throw = next(p for p in (install / "data").rglob("descr_projectile.txt"))
    root = tmp / "small"
    small = _minimod.write(root, [_minimod.unit("Old Guard", "swords", pri="9, 3, javelin, 35, 2, thrown, missile_mechanical, "
                                                "piercing, spear, 25, 1")],
                           [_minimod.entry("swords", skeleton="MTW2_Fast_Javelin", second="MTW2_Fast_Swordsman")], {
        "descr_sm_factions.txt": "faction\t\tengland\nculture\t\tnorthern_european\n",
        "text/export_units.txt": "¬\r\n{Old_Guard}Old Guard\r\n".encode("utf-16"),
        "descr_projectile.txt": "projectile javelin\r\n\r\ndamage 0\r\n\r\n"})
    packs(small, skels, anims, False)
    files = lambda: {f.relative_to(small).as_posix(): f.read_bytes() for f in small.rglob("*")     # noqa: E731
                     if f.is_file() and not f.name.endswith(".strings.bin")}
    before = files()
    dest = Mod(root)
    plain = romeport.port(source, "roman hastati", dest)
    row = plain.moves[0]
    check("his own are offered, and not chosen for him", row["pick"] != "own" and row["choices"][-1]["id"] == "own")
    ported = romeport.port(source, "roman hastati", dest, {"moves": {m["entry"]: "own" for m in plain.moves}})
    entry = ported.mod.modeldb.by_name()["roman_hastati"]
    name = entry.animations[0].primary_skeleton
    second = entry.animations[0].secondary_skeleton
    check(f"picked, he moves by {name} and draws his sword by {second}", ported.moves[0]["pick"] == "own"
          and name.startswith("fs_javelinman_") and second.startswith("fs_swordsman_"))
    theirs = animpack.for_data(ported.mod.data)
    copy, was = theirs.skeleton(second), M.skeleton("MTW2_Fast_Swordsman")
    his = [i for i, s in copy.filled() if s.path.startswith("data/animations/ported/")]
    check(f"the second is the mod's sword skeleton with {len(his)} of his sword's actions on it",
          [s is not None for s in copy.slots] == [s is not None for s in was.slots] and len(his) > 60
          and all(copy.slots[i].path == was.slots[i].path for i, _s in was.filled() if i not in his)
          and all(theirs.animation_bytes(copy.slots[i].path) for i in his))
    held = lambda q: {g.name: {m.bones[m.bone_ids[4 * v + 2]] for v in g.indices}                   # noqa: E731
                      for m in [mesh.read_mesh(q.mod.data / q.mod.modeldb.by_name()["roman_hastati"].lods[0][0])]
                      for g in m.groups}
    check("his pilum and scutum stay in his hands", held(ported)["primaryactive0"] == {"bone_rhand"}
          and held(ported)["shield0"] == {"bone_lhand"} and held(plain)["primaryactive0"] == {"bone_weapon01"})

    # the point of his pilum from his hand, through the throw: in Rome, and in what is written
    def tip(m, sk):
        at = sorted({v for g in m.groups if g.name == "primaryactive0" for v in g.indices})
        points = [tuple(m.positions[3 * v:3 * v + 3]) for v in at]
        hand = [0.0, 0.0, 0.0]
        i = next(i for i, b in enumerate(sk.bones) if b.name.lower() == "bone_rhand")
        while i >= 0:
            hand = [a + b for a, b in zip(hand, sk.bones[i].pos)]
            i = sk.bones[i].parent
        rel = [tuple(a - b for a, b in zip(p, hand)) for p in points]
        return max(rel, key=lambda p: math.dist(p, (0, 0, 0)))

    from unittransfer import cas, factions
    model = source.modeldb.by_name()["roman_hastati"]
    r_man = R.skeleton(source.modeldb.by_name()["roman_hastati"].animations[0].primary_skeleton)
    r_mesh = rome.battle_mesh(cas.read_cas(factions.read_path(source, model.lods[0][0])), r_man.bone_table())
    m_mesh = mesh.read_mesh(ported.mod.data / entry.lods[0][0])
    theirs = animpack.for_data(ported.mod.data)
    new = theirs.skeleton(name)
    furthest, frames = 0.0, 0
    for i, j in ((83, 81), (84, 82), (85, 83)):                    # ready, hold, release
        there = world(animview.read(install / "data", "fs_javelinman", path=r_man.slots[i].path))
        here = world(read(theirs.animation_bytes(new.slots[j].path), new))
        for fa, fb in zip(there, here):
            ends = []
            for frame, m, sk in ((fa, r_mesh, r_man), (fb, m_mesh, van)):
                p, q = frame["bone_rhand"]
                ends.append(tuple(a + b for a, b in zip(p, _qrot(q, tip(m, sk)))))
            furthest = max(furthest, math.dist(*ends))
            frames += 1
    check(f"the point of his pilum is where Rome has it through {frames} frames of the throw "
          f"({furthest * 1000:.2f} mm)", frames > 20 and furthest < 0.02)

    options = transfer.TransferOptions(include_mount=False, sound_mode="none",
                                       faction_map={f: "england" for f in source.faction_cultures})
    plan = transfer.plan_transfer(ported.mod, "roman hastati", dest, options)
    check("the transfer brings the skeleton and its animations", plan.anim_port is not None and not plan.anim_port_error
          and not plan.missing_skeletons and [s.action for s in plan.anim_port.skeletons] == ["add", "add"])
    rec = transfer.apply_transfer(plan)
    after = animpack.for_data(small)
    sk = after.skeleton(name)
    check("written: the unit, both skeletons and every animation they name",
          Mod(root).edu.by_type().get("roman hastati") is not None and sk is not None and after.skeleton(second) is not None
          and all(x in after.anims for k in (sk, after.skeleton(second)) for x in k.animation_paths()))
    transfer.undo(rec["id"])
    check("and Undo puts back every byte", files() == before)

    one = tmp / "one"                       # a mod whose second skeleton is in no pack
    packs(_minimod.write(one, [_minimod.unit("Old Guard", "swords")],
                         [_minimod.entry("swords", skeleton="MTW2_Fast_Javelin", second="MTW2_Nobody")]),
          {"MTW2_Fast_Javelin": skels["MTW2_Fast_Javelin"]}, anims, False)
    alone = romeport.port(source, "roman hastati", Mod(one), {"moves": {"roman_hastati": "own"}})
    moved = alone.mod.modeldb.by_name()["roman_hastati"].animations[0]
    check("a second that cannot be copied stays the mod's, and the first is still his", alone.moves[0]["pick"] == "own"
          and moved.primary_skeleton.startswith("fs_javelinman_") and moved.secondary_skeleton == "MTW2_Nobody")

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
