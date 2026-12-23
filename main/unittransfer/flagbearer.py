"""A model made a flagbearer: the left forearm bent forward, and installed.

The user's rig (2026-12-08): turn the left hand bone 90 degrees clockwise
about the vertical axis at the elbow, apply that to the mesh, and put the
skeleton back in its T-pose, so the mesh keeps the bent forearm while the
bones stand as before (Blender's "apply pose as rest shape"). Every
``bone_Lelbow`` and ``bone_Lhand`` weight then goes to ``bone_Lupperarm``
("its entirely upperarm": the user's mod flagbearer is painted solid on it,
bent forearm and hand included), so the arm never bends at the elbow or the
wrist and the flag moves with the upper arm. All 60 of Divide and Conquer's
spear-skeleton flag officers are rigged the same way.

Measured on Divide and Conquer's Gondor spearman and its MTW2_Spear_new
skeleton: the bind rotations are all identity, ``bone_Lelbow`` stands at
(-0.48, 0.513, -0.038), and the toes and the face point to +z. So the left
forearm, along -x, turns to +z: (dx, dy, dz) about the elbow becomes
(dz, dy, -dx).

:func:`flag_rig` bends and rigs a model; the page keeps the bend as each
piece's ``pos`` and ``nrm`` (by source vertex, as :func:`armory.object_mesh`
reads them) and the weights as the object's ``weights``. :func:`flag_entry`
is the entry whose skeletons an installed flagbearer plays.
"""
from __future__ import annotations

import base64
import math
import re
from array import array
from collections import Counter
from typing import Dict, List, Optional, Sequence, Tuple

from . import animpack, armory
from . import i18n as _i18n

#: the joint the forearm turns about
ELBOW = "bone_lelbow"
#: the bone the whole arm, the bent forearm, the hand and the flag ride
ARM = "bone_lupperarm"
#: the bones whose share of a vertex turns with the forearm
TURNS = {"bone_lelbow", "bone_lhand"}
#: bone_Lelbow in the vanilla spear skeleton's bind pose, for a model whose
#: skeleton is not known
VANILLA_ELBOW = (-0.48, 0.513, -0.038)

_FLAG_NAME = re.compile(r"flag|banner|standard|bearer", re.I)


def elbow_of(skeleton: Optional[dict], mod_of) -> Tuple[float, float, float]:
    """``bone_Lelbow``'s bind position in ``skeleton`` (``{mod, name}``, the
    one the Armory's animation panel plays), else :data:`VANILLA_ELBOW`."""
    name = (skeleton or {}).get("name") or ""
    if not name or mod_of is None:
        return VANILLA_ELBOW
    try:
        mod = mod_of((skeleton or {}).get("mod") or "")
        packs, _whose = animpack.packs_for(mod.data)
        if packs is None or packs.skels is None or packs.skels.first(name) is None:
            return VANILLA_ELBOW
        bones = packs.skeleton(name).bones
    except (animpack.PackError, OSError, AttributeError, KeyError, ValueError):
        return VANILLA_ELBOW
    world: Dict[int, Tuple[float, float, float]] = {}
    for i, b in enumerate(bones):
        par = world.get(b.parent, (0.0, 0.0, 0.0))
        world[i] = tuple(par[k] + float(b.pos[k]) for k in range(3))
        if (b.name or "").lower() == ELBOW:
            return world[i]
    return VANILLA_ELBOW


def _turn(d):
    """90 degrees about the vertical, the left arm (-x) to the front (+z)."""
    return (d[2], d[1], -d[0])


def _pairs(m, v) -> Dict[str, float]:
    pair: Dict[str, float] = {}
    if len(m.bone_ids) >= (v + 1) * 4:
        b = m.bone_ids[v * 4:v * 4 + 4]
        for k, wt in ((2, m.weights[v * 2]), (1, m.weights[v * 2 + 1])):
            name = (m.bones[b[k]] if b[k] < len(m.bones) else "").lower()
            if wt > 0 and name:
                pair[name] = pair.get(name, 0.0) + wt
    return pair


def _payload(rows: List[Dict[str, float]]) -> dict:
    """A weights payload (as :func:`armory.transfer_for` answers) from each
    vertex's weights by bone: its two heaviest."""
    bones = [ARM]
    w, ids = array("f"), bytearray()

    def slot(name):
        if name not in bones:
            bones.append(name)
        return bones.index(name)

    for pair in rows:
        if not pair:
            w.extend((0.0, 0.0))
            ids += bytes(4)
            continue
        (a, wa), *rest = sorted(pair.items(), key=lambda x: -x[1])
        b, wb = rest[0] if rest else (a, 0.0)
        w.extend((wa, wb))
        ids += bytes((0, slot(b), slot(a), 0))
    return {"n": len(rows), "bones": bones, "mode": "rig",
            "data": base64.b64encode(w.tobytes() + bytes(ids)).decode("ascii")}


def _inv3(a):
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    if abs(det) < 1e-12:
        raise armory.ArmoryError(_i18n.msg("eng.flagbearer.flat", "a part scaled to nothing on one axis cannot be bent"))
    c = lambda i, j: (a[(j + 1) % 3][(i + 1) % 3] * a[(j + 2) % 3][(i + 2) % 3]
                      - a[(j + 1) % 3][(i + 2) % 3] * a[(j + 2) % 3][(i + 1) % 3])
    return [[c(i, j) / det for j in range(3)] for i in range(3)]


def _mul(a, v):
    return tuple(a[i][0] * v[0] + a[i][1] * v[1] + a[i][2] * v[2] for i in range(3))


def _unit(v):
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return tuple(x / ln for x in v)


def _back(o: dict, om, final: List[tuple], moved: Dict[int, tuple], assets, mod_of):
    """The pieces' ``pos`` and ``nrm`` that put the object's vertices at
    ``final`` and ``moved``'s at their new normals, undoing what
    :func:`armory.object_mesh` does after reading a piece: the object's move,
    its scale and turn about the centre of what it holds (the centre moves
    with the bend, so it is worked out again), then the piece's own matrix."""
    t = [float(x) for x in (o.get("t") or [0, 0, 0])]
    s = [float(x) for x in (o.get("s") or [1, 1, 1])]
    r = armory.rotation(*(o.get("r") or [0, 0, 0]))
    a = [[r[i][j] * s[j] for j in range(3)] for i in range(3)]
    ai = _inv3(a)
    flat = om.flat
    c = armory.own_pivot(o) or (
        tuple(sum(final[i][k] for i in flat) / len(flat) - t[k] for k in range(3)) if flat else (0.0, 0.0, 0.0))
    src = o.get("src") or []
    xfi: Dict[int, tuple] = {}
    mesh_of: Dict[int, object] = {}
    pos: Dict[str, Dict[str, list]] = {}
    nrm: Dict[str, Dict[str, list]] = {}
    rt = [[r[j][i] for j in range(3)] for i in range(3)]
    for v, (pi, sv) in enumerate(om.src_of):
        pc = src[pi]
        if pi not in xfi:
            xf = pc.get("xf")
            lin = [[xf[0], xf[4], xf[8]], [xf[1], xf[5], xf[9]], [xf[2], xf[6], xf[10]]] if xf else None
            xfi[pi] = (_inv3(lin), (xf[12], xf[13], xf[14])) if xf else None
            mesh_of[pi] = armory.asset_mesh(assets[pc["asset"]], mod_of)
        q = final[v]
        p = tuple(_mul(ai, tuple(q[k] - t[k] - c[k] for k in range(3)))[k] + c[k] for k in range(3))
        inv = xfi[pi]
        if inv:
            p = _mul(inv[0], tuple(p[k] - inv[1][k] for k in range(3)))
        old = (pc.get("pos") or {}).get(str(sv))
        if old is None:
            m = mesh_of[pi]
            old = m.positions[sv * 3:sv * 3 + 3]
        if v in moved or any(abs(p[k] - float(old[k])) > 1e-6 for k in range(3)):
            pos.setdefault(str(pi), {})[str(sv)] = [round(x, 6) for x in p]
        if v in moved:
            n = _mul(rt, moved[v])
            n = tuple(n[k] * s[k] for k in range(3))
            if inv:
                n = _mul(inv[0], n)
            nrm.setdefault(str(pi), {})[str(sv)] = [round(x, 6) for x in _unit(n)]
    return pos, nrm


def flag_rig(project: dict, flag_ids: Sequence[int], mod_of, skeleton: Optional[dict] = None) -> dict:
    """The page's *Make flagbearer*. In each visible object not bent before,
    every vertex on ``bone_Lelbow`` or ``bone_Lhand`` turns about the elbow
    by that share of its weight, as skinning would turn it, its normal with
    it, and its ``bone_Lelbow`` and ``bone_Lhand`` weights go to
    ``bone_Lupperarm``. Each object in ``flag_ids`` (the flag) goes whole on
    ``bone_Lupperarm`` where it stands, so
    it can be moved into the bent hand first and rigged after.

    Answers ``{"objects": {id: {weights, pos, nrm, bent}}}`` for the objects
    that change: ``pos`` and ``nrm`` per piece index, per source vertex."""
    assets = armory.project_assets(project)
    flags = set(flag_ids or ())
    pivot = elbow_of(skeleton, mod_of)
    out: Dict[str, dict] = {}
    for o in project.get("objects") or []:
        oid = o.get("id")
        if o.get("hidden") and oid not in flags:
            continue
        om = armory.object_mesh(o, assets, mod_of)
        if oid in flags:
            # where a flag belongs depends on how it was modelled: it is
            # rigged where it stands, before the bend or once moved into the
            # bent hand after it; marked done, so a later press never bends it
            out[str(oid)] = {"weights": _payload([{ARM: 1.0}] * om.vertices), "bent": True}
            continue
        if o.get("flagbent"):
            continue
        rows, final, moved = [], [], {}
        for v in range(om.vertices):
            pair = _pairs(om, v)
            share = sum(w for b, w in pair.items() if b in TURNS)
            p = tuple(om.positions[v * 3:v * 3 + 3])
            if share > 0:
                d = tuple(p[k] - pivot[k] for k in range(3))
                td = _turn(d)
                p = tuple(pivot[k] + d[k] + share * (td[k] - d[k]) for k in range(3))
                n = tuple(om.normals[v * 3:v * 3 + 3]) if om.normals else (0.0, 1.0, 0.0)
                tn = _turn(n)
                moved[v] = _unit(tuple(n[k] + share * (tn[k] - n[k]) for k in range(3)))
                merged: Dict[str, float] = {}
                for b, w in pair.items():
                    b = ARM if b in TURNS else b
                    merged[b] = merged.get(b, 0.0) + w
                pair = merged
            rows.append(pair)
            final.append(p)
        if not moved:
            continue
        pos, nrm = _back(o, om, final, moved, assets, mod_of)
        out[str(oid)] = {"weights": _payload(rows), "pos": pos, "nrm": nrm, "bent": True}
    if not out:
        raise armory.ArmoryError(_i18n.msg(
            "eng.flagbearer.nothing",
            "nothing in the model is on the left forearm or hand, and no flag is selected: select the flag first"))
    return {"objects": out}


def flag_entry(mod, unit: str = "") -> str:
    """The flag officer entry a flagbearer installed on ``unit`` plays the
    skeletons of: the unit's own, else the one the mod's units use most; ""
    when the mod has none."""
    by_name = mod.modeldb.by_name()

    def flags(u):
        return [o.lower() for o in (u.officers or []) if _FLAG_NAME.search(o) and o.lower() in by_name]

    own = mod.edu.by_type().get(unit or "")
    if own is not None and flags(own):
        return flags(own)[0]
    used = Counter(o for u in mod.edu.units for o in flags(u))
    return used.most_common(1)[0][0] if used else ""
