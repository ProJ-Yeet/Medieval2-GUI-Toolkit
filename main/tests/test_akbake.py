"""Phase 149c: what the keyframe editor made, put into an animation and saved.

    python -m tests.test_akbake

1. ``baked`` in :func:`animedit.apply_edits`: every frame anew, a bone not
   named still; refused when a bone's frames are not whole.
2. On a small mod with one of DaC's skeletons: every action the page opens and
   gives back untouched (akcore.js under node) packs to what the pack plays.
3. Saved over its action, onto another one and into an empty slot; the hit and
   the sounds; what is packed read back is what was posed; Undo byte for byte.
4. The sounds placed by hand; a weapon's own action, its hand left as it was.
5. The page's calls, and the projects kept as files.
"""
import hashlib
import json
import math
import shutil
import subprocess
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import animedit, animloose, animpack, animslot, casanim, config, skelslots, transfer  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def refused(edits, anim):
    try:
        animedit.apply_edits(anim, edits)
    except animedit.EditError:
        return True
    return False


# ---- 1) the edit ---------------------------------------------------------------
print("\n1) every frame anew")
still = [0.0, 0.0, 0.0, 1.0]
a = casanim.Animation(source="t", version=3.2, key_times=array("f", [0, .05, .1, .15, .2]), length=.2)
a.tracks = [casanim.Track("Scene Root", -1, (0.0, 0.0, 0.0)),
            casanim.Track("bone_pelvis", 0, (0.0, 0.0, 0.0), rot=array("f", still * 5), pos=array("f", [0, 1, 0] * 5)),
            casanim.Track("bone_head", 1, (0.0, 0.6, 0.0), rot=array("f", [0, 1, 0, 0] + still * 4))]
s = math.sin(math.radians(45))
new = {"frames": 9, "bones": {"bone_Pelvis": {"rot": [[0, 0, 0, 2]] * 8 + [[0, s, 0, s]], "pos": [[0, 1, k / 8] for k in range(9)]}}}
b = animedit.apply_edits(a, {"baked": new})
check("nine frames, twenty a second", len(b.key_times) == 9 and abs(b.length - .4) < 1e-6 and abs(b.key_times[1] - .05) < 1e-6)
check("the bone named has them, its turns whole", b.tracks[1].rot_keys == 9 and list(b.tracks[1].rot[:4]) == still and abs(b.tracks[1].pos[-1] - 1) < 1e-6)
check("a bone not named keeps its first key", list(b.tracks[2].rot) == [0, 1, 0, 0] and len(a.key_times) == 5)
check("the other edits go on from it", abs(animedit.apply_edits(a, {"baked": new, "speed": 2}).length - .2) < 1e-6)
at = animedit.moments(a.key_times, {"baked": new})
check("a moment halfway through stays halfway through", abs(at(2) - .2) < 1e-6 and abs(at(4) - .4) < 1e-6)
cut = animedit.moments(a.key_times, {"baked": {**new, "frames": 3, "map": [0, 1, 2]}})
check("cut off at the end, what is left stays on its frame and the rest is at the end", abs(cut(1) - .05) < 1e-6 and abs(cut(4) - .1) < 1e-6)
slow = animedit.moments(a.key_times, {"baked": {**new, "map": [k / 2 for k in range(9)]}})
check("at half the speed it comes twice as late", abs(slow(1) - .1) < 1e-6 and abs(slow(4) - .4) < 1e-6)
bone = lambda **k: {"baked": {"frames": 3, "bones": {"bone_head": k}}}
check("refused: too few frames, no such bone, a number that is none, a turn of nothing, too long",
      refused(bone(rot=[still] * 2), a) and refused({"baked": {"frames": 3, "bones": {"bone_x": {"rot": [still] * 3}}}}, a)
      and refused(bone(rot=[still, still, [0, 0, float("nan"), 1]]), a) and refused(bone(rot=[still, still, [0, 0, 0, 0]]), a)
      and refused({"baked": {"frames": 5000, "bones": {"bone_head": {"rot": [still] * 5000}}}}, a)
      and refused(bone(rot=[still] * 3, pos=[[0, 0, 0]]), a))

wa = casanim.Animation(source="w", version=3.2, key_times=array("f", [0, .05, .1]), length=.1)
wa.tracks = [casanim.Track("Scene Root", -1, (0.0, 0.0, 0.0)),
             casanim.Track("bone_Rhand", 0, (0.0, 0.0, 0.0), rot=array("f", still * 3), pos=array("f", [0, 0, 0, 1, 0, 0, 2, 0, 0])),
             casanim.Track("bone_weapon01", 1, (0.0, 0.0, 0.5), rot=array("f", still * 3))]
arm = {"frames": 5, "keep": True, "map": [0, .5, 1, 2, 3], "bones": {"bone_weapon01": {"rot": [[0, s, 0, s]] * 5, "pos": [[0, 0, .1]] * 5}}}
w = animedit.apply_edits(wa, {"baked": arm})
check("a weapon's action: its hand moves on by its own keys, on the frames it is made from, round again past its end",
      [round(v, 3) for v in w.tracks[1].pos[::3]] == [0, .5, 1, 2, 1] and w.tracks[2].rot_keys == 5)
from unittransfer import animview  # noqa: E402
kept = [p + q for p, q in zip(w.tracks[2].pos[:3], w.tracks[2].pivot)]
check("its place is kept the way the game turns it: x and z for the first bone, y and z for the next",
      max(abs(x - y) for x, y in zip(kept, (.6, 0, 0))) < 1e-6 and max(abs(x - y) for x, y in zip(animview.weapon_place(kept, 1), (0, 0, .6))) < 1e-6
      and animview.weapon_place((1, 2, 3), 1) == (-3, 2, 1) and animview.weapon_place((1, 2, 3), 2) == (-1, 3, 2)
      and all(animview.weapon_place(animview.weapon_place((1, 2, 3), b, keep=True), b) == (1, 2, 3) for b in (1, 2)))
check("the moment an action ends on is its last key, not its first", casanim.sample_to_end(wa, .1)[1]["pos"][0] > 1.99 and casanim.sample_to_end(wa, 0)[1]["pos"][0] == 0 and abs(casanim.sample_to_end(wa, .05)[1]["pos"][0] - 1) < 1e-5)

real = _realmod.mods(required=False)
dac = real / "Divide_and_Conquer_EUR" if real else None
if dac is None or not (dac / "data/animations/pack.dat").is_file():
    print("SKIPPED: the rest needs Divide_and_Conquer_EUR installed")
    print(f"\n{sum(ok)}/{len(ok)} checks passed")
    sys.exit(0 if all(ok) else 1)

cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"
animpack.game_running = lambda: []

SKEL = "MTW2_Swordsman"
root = Path(_tmp.mkdtemp(prefix="ut_akbake_")) / "mods" / "Small"
data = root / "data"
(data / "animations").mkdir(parents=True)
for rel in ("export_descr_unit.txt", "descr_mount.txt", "descr_skeleton.txt", "unit_models/battle_models.modeldb"):
    if (dac / "data" / rel).is_file():
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dac / "data" / rel, data / rel)
packs = animpack.for_data(dac / "data")
anims, seen = [], set()
for _i, slot in packs.skeleton(SKEL).filled():
    hit = animpack.resolve_slot(packs.anims, slot.path, 1.0)
    if hit is not None and id(hit) not in seen:
        seen.add(id(hit))
        anims.append(hit)
ARM = "MTW2_Sword_Primary"
for _i, slot in packs.skeleton(ARM).filled():
    hit = animpack.resolve_slot(packs.anims, slot.path, 1.0)
    if hit is not None and id(hit) not in seen:
        seen.add(id(hit))
        anims.append(hit)
animpack._write_pack(packs.anims, anims, data / "animations/pack.dat", data / "animations/pack.idx")
animpack._write_pack(packs.skels, [packs.skels.first(SKEL), packs.skels.first(ARM)], data / "animations/skeletons.dat", data / "animations/skeletons.idx")
mod = Mod(root)
FILES = [f for f in data.rglob("*") if f.is_file()]
shas = lambda: {str(f): hashlib.sha1(f.read_bytes()).hexdigest() for f in FILES}
before = shas()


def played(slot):
    """What the page is given for a slot."""
    p = animpack.for_data(data)
    sk = p.skeleton(SKEL)
    path = sk.slots[slot].path
    got = p.animation_for(path, sk.scale)
    return casanim.read_packed_bytes(got[0], path, sk.bone_table(), SKEL, rescale=got[1])


# ---- 2) the page's untouched clip ------------------------------------------------
print("\n2) opened and given back untouched")
sk = animpack.for_data(data).skeleton(SKEL)
slots = [i for i, _s in sk.filled()]
walk, swing = skelslots.slots_of("walk")[0], next(i for i, s in sk.filled() if s.impact_frame > 4 and s.events and "attack" in skelslots.label(i))
some = sorted({walk, swing, *slots[::12]})
node = shutil.which("node")
if not node:
    print("  SKIPPED: node is not on PATH")
else:
    tmp = Path(_tmp.mkdtemp(prefix="ut_ak_node_"))
    (tmp / "job.json").write_text(json.dumps([animedit.view(played(i)) for i in some]), encoding="utf-8")
    (tmp / "h.js").write_text("""
const fs = require('fs'), vm = require('vm'), c = {document: {}, tt: x => x}; vm.createContext(c);
for(const f of process.argv.slice(3, 5)) vm.runInContext(fs.readFileSync(f, 'utf8'), c);
c.job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = vm.runInContext(`job.map(d => {
  const clip = akOpen(d, []); clip.hold = {legR: true, legL: true};
  const bones = {}; akBake(clip).bones.forEach((b, i) => { if(i) bones[b.name] = {rot: b.rot, pos: b.pos}; });
  const loop = akOpen(d, []); loop.hold = {legR: true, legL: true}; akLoop(loop, akCloses(loop));
  akKeyPoses(loop, .02, loop.n);
  let far = 0; const H = akHolds(loop);
  for(let f = 0; f < loop.n; f++){ const A = v3aPoseOf(loop.bones, akPoseAt(loop, f, H)), B = v3aPoseOf(loop.bones, akSrc(loop, f)); A.forEach((x, i) => { far = Math.max(far, akLen(akSub(x.p, B[i].p))); }); }
  return {frames: clip.n, bones, keys: akFrames(loop).length, far};
})`, c);
fs.writeFileSync(process.argv[5], JSON.stringify(out));
""", encoding="utf-8")
    subprocess.run([node, str(tmp / "h.js"), str(tmp / "job.json"), str(ROOT / "web/js/v3anim.js"), str(ROOT / "web/js/akcore.js"), str(tmp / "out.json")],
                   check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    made = json.loads((tmp / "out.json").read_text(encoding="utf-8"))
    pk = animpack.for_data(data)
    worst = 0.0
    for i, m in zip(some, made):
        e = animpack.resolve_slot(pk.anims, sk.slots[i].path, sk.scale)
        base = animloose.to_cas(pk.anims.read_entry(e), sk.bone_table(), e.scale, sk.slots[i].path, bone_scale=sk.scale)
        got = casanim.read_packed_bytes(animslot.pack_for(pk, sk, i, animedit.apply_edits(base, {"baked": m})), "x", sk.bone_table(), SKEL)
        want = played(i)
        assert len(got.key_times) == len(want.key_times), skelslots.label(i)
        for g, w in zip(got.tracks, want.tracks):
            for k in range(0, len(w.rot), 4):
                worst = max(worst, 1 - abs(sum(x * y for x, y in zip(g.rot[k:k + 4], w.rot[k:k + 4]))))
            worst = max([worst] + [abs(x - y) for x, y in zip(g.pos, w.pos)])
    check(f"{len(some)} of the skeleton's actions pack back to what the pack plays ({worst:.1e} off at worst)", worst < 1e-4)
    check(f"as key poses each follows its action within 2 cm, with {sum(m['keys'] for m in made)} keys for {sum(m['frames'] for m in made)} frames",
          all(m["far"] < .0205 for m in made) and sum(m["keys"] for m in made) < .7 * sum(m["frames"] for m in made))

# ---- 3) saved ---------------------------------------------------------------------
print("\n3) saved into the pack")
src = played(swing)
n = len(src.key_times)
view = animedit.view(src)
frames = 2 * n - 1                                    # twice as slow
bones = {b["name"]: {"rot": [b["rot"][min(f // 2, len(b["rot"]) - 1)] for f in range(frames)]} for b in view["bones"][1:]}
bones["bone_pelvis"]["pos"] = [view["bones"][1]["pos"][min(f // 2, len(view["bones"][1]["pos"]) - 1)] for f in range(frames)]
bones["bone_head"]["rot"] = [[0, 0, math.sin(.2), math.cos(.2)]] * frames
edits = {"baked": {"frames": frames, "bones": bones}}
was = sk.slots[swing]
p = animslot.plan_edit(mod, SKEL, swing, edits, name="slow_swing")
check("planned over its own action: the hit and the sounds as far through it as they were",
      p.ok and p.new_slot.impact_frame == min(frames - 1, was.impact_frame * 2) and [e.start for e in p.new_slot.events] == [min(frames - 1, e.start * 2) for e in was.events])
check("the hit moved by hand", animslot.plan_edit(mod, SKEL, swing, {"baked": {**edits["baked"], "impact": 7}}).new_slot.impact_frame == 7)
empty = next(i for i in range(len(sk.slots)) if sk.slots[i] is None)
other = next(i for i in slots if i not in (swing, walk) and sk.slots[i].path != was.path and sk.slots[i].events)
done = [animslot.apply(p)]
p2 = animslot.plan_edit(mod, SKEL, walk, edits, name="new_one", into=empty)
check("planned into an empty slot, which says which", p2.ok and p2.slot == empty and p2.action == skelslots.label(empty) and p2.old_path == "")
done.append(animslot.apply(p2))
p3 = animslot.plan_edit(mod, SKEL, swing, edits, name="onto_another", into=other)
check("onto another action: that one keeps its own hit and sounds", p3.new_slot.impact_frame == min(sk.slots[other].impact_frame, frames - 1) and len(p3.new_slot.events) == len(sk.slots[other].events))
done.append(animslot.apply(p3))
now = animpack.for_data(data).skeleton(SKEL)
check("each slot plays its new file, the one it was made from its own",
      "slow_swing" in now.slots[swing].path and now.slots[empty].path and now.slots[walk].path == sk.slots[walk].path and now.slots[other].path == p3.new_path)
back = played(empty)
head = next(t for t in back.tracks if t.name == "bone_head")
check("read back it is what was posed", len(back.key_times) == frames and abs(head.rot[2] - math.sin(.2)) < 1e-5 and abs(back.key_times[-1] - (frames - 1) * .05) < 1e-4)
check("a slot there is not", any("no slot" in e for e in animslot.plan_edit(mod, SKEL, swing, edits, into=9999).errors))
for d in reversed(done):
    transfer.undo(d["id"])
check("undone, every file is as it was", shas() == before)

# ---- 4) the sounds, and a weapon --------------------------------------------------------
print("\n4) the sounds placed by hand, and a weapon's own action")
cued = lambda cues, **k: animslot.plan_edit(mod, SKEL, swing, {"baked": {**edits["baked"], "cues": cues}}, **k)
c0 = was.events[0]
p4 = cued([{"slot": swing, "i": 0, "at": 3}, {"slot": other, "i": 0, "at": 9999}])
check("one of its own moved, one of another action's brought, held inside the frames",
      p4.ok and [(e.name, e.start) for e in p4.new_slot.events] == [(c0.name, 3), (sk.slots[other].events[0].name, frames - 1)]
      and p4.new_slot.events[0].end == (3 + c0.end - c0.start if c0.end > 0 else c0.end) and was.events[0].start == c0.start)
check("none left when none is given; into an empty slot they go along, onto a full one they do not",
      cued([]).new_slot.events == [] and [e.start for e in cued([{"slot": swing, "i": 0, "at": 3}], into=empty).new_slot.events] == [3]
      and [e.name for e in cued([], into=other).new_slot.events] == [e.name for e in sk.slots[other].events])
check("a sound that is not there is refused", cued([{"slot": swing, "i": 99, "at": 3}]).errors and cued([{"slot": swing}]).errors)
arms = animpack.for_data(data).skeleton(ARM)
hung = casanim.read_packed_bytes(*(lambda g: (g[0], "x"))(animpack.for_data(data).animation_for(arms.slots[-1].path, arms.scale)), arms.bone_table(), ARM)
turned = {"baked": {"frames": frames, "keep": True, "map": [f / 2 for f in range(frames)], "bones": {"bone_weapon01": {"rot": [[math.sin(.3), 0, 0, math.cos(.3)]] * frames, "pos": [[0, 0, .2]] * frames}}}}
free = animpack.SKELETON_SLOTS - 1
p5 = animslot.plan_edit(mod, ARM, free, turned, name="arm", into=swing)
check("the weapon's default made into an action of its own for the slot", p5.ok and p5.slot == swing and arms.slots[swing] is None)
r5 = animslot.apply(p5)
now = animpack.for_data(data).skeleton(ARM)
got = animpack.for_data(data).animation_for(now.slots[swing].path, now.scale)
back = casanim.read_packed_bytes(got[0], "x", now.bone_table(), ARM, rescale=got[1])
check("read back the weapon is where it was put, its hand as in the default, and the default is as it was",
      len(back.key_times) == frames and abs(back.tracks[2].rot[0] - math.sin(.3)) < 1e-5
      and max(abs(x - y) for x, y in zip(animview.weapon_place([p + q for p, q in zip(back.tracks[2].pos[:3], back.tracks[2].pivot)], 1), (hung.tracks[2].pivot[0], hung.tracks[2].pivot[1], hung.tracks[2].pivot[2] + .2))) < 1e-5
      and max(abs(x - y) for x, y in zip(back.tracks[1].rot[:4], hung.tracks[1].rot[:4])) < 1e-5 and now.slots[free].path == arms.slots[free].path)
shown = played(swing)
rep = animview.add_weapons(data, shown, [ARM], swing)
check("and it is what is shown with the man's action now", rep[0]["slot"] == swing and abs(next(t for t in shown.tracks if t.name.lower() == "bone_weapon01").rot[0] - math.sin(.3)) < 1e-5
      and max(abs(x - y) for x, y in zip(next(t for t in shown.tracks if t.name.lower() == "bone_weapon01").pos[:3], (0, 0, .2))) < 1e-5)
transfer.undo(r5["id"])
check("undone, every file is as it was", shas() == before)

# ---- 5) the page's calls -------------------------------------------------------------
print("\n5) the page's calls")
from unittransfer import server  # noqa: E402


class Reg:
    def get(self, _name):
        return mod

    def invalidate(self, _name):
        pass


h = server.Handler.__new__(server.Handler)
type(h).registry = Reg()
body = {"mod": "Small", "skeleton": SKEL, "slot": swing, "edits": edits, "name": "slow_swing", "into": empty}
r = h._anim_pack("pack_plan", body)
check("a plan names the slot it goes into", r["plan"]["ok"] and r["plan"]["slot"] == empty)
v = h._anim_pack("pack_preview", {**body, "weapons": []})
check("the preview is the frames given", v["keys"] == frames)

from unittransfer import animproj  # noqa: E402
sent = []
h._json = sent.append


class Url:
    def __init__(self, path):
        self.path = path


call = lambda path, body: (h._post_anim_project(Url("/api/anim/project/" + path), body), sent.pop())[1]
ask = lambda path, **q: (h._get_anim_projects(Url("/api/anim/" + path), {k: [v] for k, v in q.items()}), sent.pop())[1]
keys = {"skeleton": SKEL, "action": "walk", "mod": "Small", "clip": {"n": 3}, "name": "Marsch \u00fcber"}
check("a project is kept, listed and read back as it was", call("save", {"name": "my walk: 2/3", "project": keys})["name"] == "my walk_ 2_3"
      and [(p["name"], p["skeleton"], p["action"]) for p in ask("projects")["projects"]] == [("my walk_ 2_3", SKEL, "walk")] and ask("project", name="my walk_ 2_3")["project"] == keys)
call("save", {"name": "my walk_ 2_3", "project": {**keys, "clip": {"n": 5}}})
check("kept again under its name it is one file", len(animproj.names()) == 1 and animproj.load("my walk_ 2_3")["clip"]["n"] == 5 and not list(animproj.folder().glob("*.part")))
beside = set(cfg.parent.glob("out*"))                # the temp folder has files of others that start like it
check("refused: no name, no keys, a name that climbs out of the folder, one there is not",
      call("save", {"name": " . ", "project": keys})["error"] and call("save", {"name": "x", "project": {}})["error"] and call("save", {"name": "../../out", "project": keys})["name"] == "_.._out"
      and set(cfg.parent.glob("out*")) == beside and ask("project", name="nothing")["error"])
call("delete", {"name": "_.._out"})
check("and deleted", [p["name"] for p in call("delete", {"name": "my walk_ 2_3"})["projects"]] == [])

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
