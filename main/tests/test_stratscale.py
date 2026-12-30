"""A strat model and its skeleton are scaled apart, and drawn as the game has them.

    python -m tests.test_stratscale

A character's ``.cas`` is full size, and the game multiplies it by the
``scale`` of its descr_model_strat.txt entry. The packed skeleton and its
actions already carry a scale of their own (0.7 on every human one), a loose
action does not. Played as if all were one size, a general's arms came off at
the elbows (Makanyane's question on Discord, 2026-12-29).

1. What the server says: the entry's scale and the skeleton's in the picker,
   the model's own bones in its geometry, a settlement's payload untouched.
2. The page's skinning, under node, against the game's placing: every vertex
   from its own bone, times the entry's scale, on the scaled skeleton. Equal
   scales, scales that differ, a loose action, a model whose own bones are
   not its skeleton's, a bone the skeleton has not got.
3. The same on DaC's own general, on a packed action and on a loose one.
4. Every place the page plays a strat model goes through it.
"""
import json
import math
import shutil
import struct
import subprocess
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import animview, cas, casanim, mesh  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402

JS = ROOT / "web" / "js"
DAC = _realmod.MODS / "Divide_and_Conquer_EUR"
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def head_of(m):
    raw = mesh.geometry_payload(m)
    n, = struct.unpack_from("<I", raw, 4)
    return json.loads(raw[8:8 + n])


# ---- the game's placing, the reference ------------------------------------------
def _mat(q):
    x, y, z, w = q
    return ((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
            (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
            (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)))


def _turn(m, v):
    return tuple(sum(m[r][c] * v[c] for c in range(3)) for r in range(3))


def game(m, bind, anim, t, entry_scale, file_scale=1.0):
    """Each vertex as the game places it: its offset from its own bone in the
    ``.cas`` times the entry's scale, turned and carried by that bone of the
    skeleton. ``file_scale`` is what the game does to a loose action."""
    world = []
    for tr, s in zip(anim.tracks, casanim.sample(anim, t)):
        rot, pos = _mat(s["rot"]), tuple(v * file_scale for v in s["pos"])
        if tr.parent >= 0:
            pm, pp = world[tr.parent]
            pos = tuple(a + b for a, b in zip(pp, _turn(pm, pos)))
            rot = tuple(tuple(sum(pm[r][k] * rot[k][c] for k in range(3)) for c in range(3)) for r in range(3))
        world.append((rot, pos))
    at = {tr.name.lower(): i for i, tr in enumerate(anim.tracks)}
    mine = {n.lower(): i for i, n in enumerate(m.bones)}
    hub = next(tr.name.lower() for tr in anim.tracks if tr.parent == 0)
    out = []
    for v in range(m.vertices):
        name = m.bones[m.bone_ids[v * 4 + 2]].lower()
        name = name if name in at else hub           # held by the pelvis, as the page has it
        rot, pos = world[at[name]]
        off = [(m.positions[v * 3 + k] - bind[mine[name]][k]) * entry_scale for k in range(3)]
        out.extend(a + b for a, b in zip(_turn(rot, off), pos))
    return out


HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const ctx = {console, Math, Float32Array, Uint8Array, Map, Set};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx);
const out = JSON.parse(fs.readFileSync(process.argv[3], 'utf8')).map(k => {
  const g = Object.assign(k.geo, {positions: Float32Array.from(k.geo.positions), normals: null,
    weights: Float32Array.from(k.geo.weights), joints: Uint8Array.from(k.geo.joints)});
  const anim = Object.assign({}, k.anim, {grow: ctx.v3aGrow(k.set, k.sk, k.loose)});
  const pos = new Float32Array(g.vertices * 3);
  ctx.v3aSkin(g, ctx.v3aPose(anim, k.t), ctx.v3aSkinBind(g, anim), ctx.v3aBoneMap(g.bones, anim).map, pos, null, [0, 0, 0]);
  return {pos: Array.from(pos), travel: ctx.v3aTravel(anim), plain: ctx.v3aTravel(k.anim)};
});
fs.writeFileSync(process.argv[4], JSON.stringify(out));
"""


def page(jobs):
    tmp = Path(_tmp.mkdtemp(prefix="ut_stratscale_"))
    (tmp / "h.js").write_text(HARNESS, encoding="utf-8")
    (tmp / "in.json").write_text(json.dumps(jobs), encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp / "h.js"), str(JS / "v3anim.js"),
                        str(tmp / "in.json"), str(tmp / "out.json")], capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-1500:])
        return None
    return json.loads((tmp / "out.json").read_text(encoding="utf-8"))


def job(m, anim, t, set_, sk, loose=False):
    head = head_of(m)
    return {"geo": {"vertices": m.vertices, "positions": list(m.positions), "weights": list(m.weights),
                    "joints": [m.bone_ids[v * 4 + k] for v in range(m.vertices) for k in (2, 1)],
                    "bones": m.bones, "bind": head.get("bind")},
            "anim": anim.view(), "t": t, "set": set_, "sk": sk, "loose": loose}


def worst(got, want, entry_scale):
    """How far the page is off, in the game's own size."""
    return max(abs(a * entry_scale - b) for a, b in zip(got, want))


# ---- 1) the server ---------------------------------------------------------------
print("1) what the server says")
NODES = ["Scene Root", "bone_pelvis", "bone_torso", "bone_Rupperarm", "bone_Relbow", "bone_tail"]
PARENTS = [-1, 0, 1, 2, 3, 1]


def model(pivots):
    """A ``.cas`` of three points on each bone, held as the file holds them."""
    s = cas.CasScene(source="made.cas", nodes=list(NODES), parents=list(PARENTS),
                     pivots=array("f", [v for p in pivots for v in p]))
    pts, bones = [], []
    for b in range(1, len(NODES)):
        for p in ((0.05, 0, 0), (0, 0.08, 0.01), (-0.03, 0.02, 0.06)):
            pts += p
            bones.append(b)
    s.objects = [cas.CasObject(name="body", skinned=True, positions=array("f", pts),
                               normals=array("f", [0, 1, 0] * len(bones)), bones=array("I", bones),
                               indices=array("H", range(len(bones))))]
    return cas.as_mesh(s), cas.bind_world(s)


FULL = [(0, 0, 0), (0, 0, 0), (0, 0.42, 0), (0.18, 0.08, -0.02), (0.3, 0.01, -0.01), (0, -0.1, -0.2)]
OTHER = [(0, 0, 0), (0, 0, 0), (0, 0.30, 0.02), (0.25, 0.05, 0), (0.2, 0, 0), (0, -0.1, -0.2)]
man, man_bind = model(FULL)
head = head_of(man)
check("a skinned .cas sends where its own bones stand, one place a bone",
      [[round(x, 4) for x in p] for p in head.get("bind") or []] == [[round(x, 4) for x in p] for p in man_bind])
still = cas.as_mesh(cas.CasScene(source="town.cas", nodes=["r"], parents=[-1], pivots=array("f", [0, 0, 0]),
                                 objects=[cas.CasObject(name="o", positions=array("f", [1, 1, 1] * 3),
                                                        normals=array("f", [0, 1, 0] * 3), indices=array("H", [0, 1, 2]))]))
check("a settlement's payload says nothing of bones, as before", "bind" not in head_of(still))

# ---- 2) the page against the game ------------------------------------------------
print("\n2) the page's skinning against the game's placing")


def action(scale, travel=0.4):
    """The skeleton at ``scale``, bending every joint; it has no bone_tail."""
    def q(deg, axis):
        s, c = math.sin(math.radians(deg) / 2), math.cos(math.radians(deg) / 2)
        return tuple(s if k == axis else 0.0 for k in range(3)) + (c,)
    a = casanim.Animation(source="made.cas", length=1.0, key_times=array("f", [0.0, 0.5, 1.0]))
    for i, turn in enumerate((None, (10, 1), (20, 0), (-70, 2), (60, 1))):
        piv = tuple(v * scale for v in FULL[i])
        tr = casanim.Track(NODES[i], PARENTS[i], piv)
        if turn:
            tr.rot = array("f", q(*turn) + q(-turn[0], turn[1]) + q(*turn))
        if i == 1:
            tr.pos = array("f", [v * scale for v in (0, 0.96, 0, 0, 0.9, travel / 2, 0, 0.96, travel)])
        a.tracks.append(tr)
    return a


other, other_bind = model(OTHER)
CASES = [("both at 0.7, as nearly every general is", man, man_bind, 0.7, 0.7, False),
         ("the entry at 1.6 on a skeleton at 0.7, vanilla's cardinal", man, man_bind, 1.6, 0.7, False),
         ("a loose action, full size in its file", man, man_bind, 0.7, 0.7, True),
         ("a loose action with the entry at 0.6, vanilla's princess", man, man_bind, 0.6, 0.7, True),
         ("a model whose own bones are not its skeleton's", other, other_bind, 0.7, 0.7, False),
         ("no scale anywhere", man, man_bind, 1.0, 1.0, False)]
if not shutil.which("node"):
    print("  SKIPPED part: the page's skinning - needs node")
else:
    jobs = [job(m, action(1.0 if loose else s), 0.3, {"scale": e}, {"scale": s}, loose)
            for _l, m, _b, e, s, loose in CASES]
    res = page(jobs)
    check("the page's functions run", res is not None)
    for (label, m, bind, e, s, loose), r in zip(CASES, res or []):
        want = game(m, bind, action(1.0 if loose else s), 0.3, e, s if loose else 1.0)
        off = worst(r["pos"], want, e)
        check(f"{label}: every vertex where the game has it (off by {off:.5f})", off < 1e-4)
    if res:
        check("a cycle's travel is taken out at the size it is drawn at",
              abs(res[0]["travel"][1] - 0.4) < 1e-4 and abs(res[0]["plain"][1] - 0.28) < 1e-4)
        check("a battle model, which says no scale, is played as before", page([dict(jobs[-1], set={}, sk={})])[0] == res[-1])

# ---- 3) DaC's own ----------------------------------------------------------------
print("\n3) Divide and Conquer's own")
if _realmod.part("DaC's strat models", DAC):
    dac = Mod(DAC)

    def real(rel, pick, skeleton=""):
        view = animview.cas_view(dac, rel)
        set_ = dict(view["sets"][0], **({"primary": skeleton} if skeleton else {}))
        if skeleton:
            view = animview.sets_view(dac.data, [set_])
        sk = view["skeletons"][set_["primary"].lower()]
        row = next(r for r in sk["actions"] if r["playable"] and pick(r))
        f = dac.data / rel
        scene = cas.read_cas(f)
        skel, _how = cas.pose_of(f, scene)
        m, bind = cas.as_mesh(scene, skel), cas.bind_world(scene, skel)
        anim = animview.read(dac.data, set_["primary"], path="" if row.get("rel") else row["path"], rel=row.get("rel", ""))
        t = anim.length * 0.4
        e, s, loose = set_["scale"], sk["scale"], bool(row.get("rel"))
        got = page([job(m, anim, t, set_, sk, loose)])
        off = worst(got[0]["pos"], game(m, bind, anim, t, e, s if loose else 1.0), e) if got else 9
        return set_, sk, row, off

    set_, sk, row, off = real("models_strat/dale_general.cas", lambda r: r["family"] == "stand")
    check(f"the picker gives the entry's scale and the skeleton's ({set_['scale']:.2f}, {sk['scale']:.2f})",
          abs(set_["scale"] - 0.7) < 1e-6 and abs(sk["scale"] - 0.7) < 1e-6)
    check(f"dale_general's {row['action']}, packed: as the game has it (off by {off:.5f})", off < 1e-3)
    # the one strat skeleton whose actions DaC ships loose too, at full size
    _set, _sk, row, off = real("models_strat/dale_general.cas", lambda r: r["action"] == "walk", "strat_diplomat_fast")
    check(f"the same man on a loose walk ({row.get('rel', 'not loose')}): as the game has it (off by {off:.5f})",
          bool(row.get("rel")) and off < 1e-3)
    g = animview.cas_view(dac, "models_strat/nobody_draws_this.cas")
    check("a model no entry draws is taken at its skeleton's own scale",
          g["guessed"] and all(x["scale"] == g["skeletons"][x["primary"].lower()]["scale"] for x in g["sets"]))

# ---- 4) the callers --------------------------------------------------------------
print("\n4) the places a strat model is played")
v3 = (JS / "v3anim.js").read_text(encoding="utf-8")
m3 = (JS / "map3d.js").read_text(encoding="utf-8")
check("the 3D map's figures", "v3aGrow(" in m3 and "v3aSkinBind(geo, anim)" in m3)
check("the viewer, and the other mod's take beside it", v3.count("= v3aSkinBind(g, ") == 2)
check("an action read, and one read back after an edit", v3.count("v3AnimSized(") >= 4)

print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else f'{len(ok) - sum(ok)} FAILED'}")
sys.exit(0 if all(ok) else 1)
