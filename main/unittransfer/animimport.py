r"""Animations from other tools onto a battle skeleton (Phase 128d).

A **.glb** (glTF 2.0) is the way in: a skin's joints and their translation and
rotation channels, as Blender or the toolkit's own export write them. A
**.dae** (COLLADA 1.4) and a MilkShape **.ms3d** are read too, for older tools.
:func:`read_any` tells them apart by their first bytes and gives back the
:class:`animconvert.Ms3d` the .ms3d path already turns into a .cas
(:func:`animconvert.ms3d_to_anim`), so a file from any of the three is put
into a slot the same way.

Axes
----
Tools do not agree on axes, and the file does not say enough: the toolkit's
.glb mirrors X (``modelexport``), a .dae made in one tool swaps Y and Z, the
same skeleton round-tripped through Blender comes out turned again. So the
axes are measured, not assumed: every signed permutation of X, Y and Z is
tried, and the one that puts the file's rest pivots nearest the skeleton's
own (the template the slot plays) is used, with a uniform scale if the file is
in other units. A bone's local transform ``M`` becomes ``P M P^T``.

Frames
------
A file whose first frame is the rest pose for every bone (the root at the
origin) and that has more frames after it starts with a rest frame some
exporters add: it is dropped and the times start at 0.
"""
from __future__ import annotations

import base64
import itertools
import json
import math
import struct
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from . import animconvert, casanim
from . import i18n as _i18n
from .animconvert import ConvertError, Joint, Ms3d

Mat = List[List[float]]


# ---------------------------------------------------------------------------
# small matrix helpers (4x4, column vectors, as COLLADA and glTF mean them)

def _ident() -> Mat:
    return [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]


def _mul(a: Mat, b: Mat) -> Mat:
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _trs(t=(0.0, 0.0, 0.0), q=(0.0, 0.0, 0.0, 1.0), s=(1.0, 1.0, 1.0)) -> Mat:
    x, y, z, w = q
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    m = _ident()
    for i in range(3):
        for j in range(3):
            m[i][j] = r[i][j] * s[j]
        m[i][3] = t[i]
    return m


def _quat(r) -> Tuple[float, float, float, float]:
    """The rotation of a 3x3 (columns normalised first, so a scale is dropped)."""
    cols = []
    for j in range(3):
        n = math.sqrt(sum(r[i][j] ** 2 for i in range(3))) or 1.0
        cols.append([r[i][j] / n for i in range(3)])
    m = [[cols[j][i] for j in range(3)] for i in range(3)]
    tr = m[0][0] + m[1][1] + m[2][2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        q = ((m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s, 0.25 * s)
    elif m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        s = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2
        q = (0.25 * s, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s, (m[2][1] - m[1][2]) / s)
    elif m[1][1] > m[2][2]:
        s = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2
        q = ((m[0][1] + m[1][0]) / s, 0.25 * s, (m[1][2] + m[2][1]) / s, (m[0][2] - m[2][0]) / s)
    else:
        s = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2
        q = ((m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, 0.25 * s, (m[1][0] - m[0][1]) / s)
    n = math.sqrt(sum(v * v for v in q)) or 1.0
    return tuple(v / n for v in q)


# ---------------------------------------------------------------------------
# what a file holds, before the axes are known

@dataclass
class Node:
    name: str
    parent: int = -1
    rest: Mat = field(default_factory=_ident)
    #: [(time, local 4x4)], empty when the node is not animated
    keys: List[Tuple[float, Mat]] = field(default_factory=list)


@dataclass
class Clip:
    nodes: List[Node]
    name: str = ""
    notes: List[str] = field(default_factory=list)


# --- .glb ------------------------------------------------------------------

_COMPS = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _glb_json(data: bytes, name: str) -> Tuple[dict, bytes]:
    if len(data) < 20 or data[:4] != b"glTF":
        raise ConvertError(_i18n.msg("eng.animimport.not_glb", "{name}: not a .glb file", name=name))
    jl, = struct.unpack_from("<I", data, 12)
    js = json.loads(data[20:20 + jl].decode("utf-8"))
    at, binary = 20 + jl, b""
    if at + 8 <= len(data):
        bl, = struct.unpack_from("<I", data, at)
        binary = data[at + 8:at + 8 + bl]
    return js, binary


def _buffer(js: dict, binary: bytes, i: int) -> bytes:
    buf = js["buffers"][i]
    if "uri" not in buf:
        return binary
    uri = buf["uri"]
    if uri.startswith("data:") and "," in uri:
        return base64.b64decode(uri.split(",", 1)[1])
    raise ConvertError(_i18n.msg("eng.animimport.glb_external", "the file keeps its data in {uri}: export it as a single .glb", uri=uri))


def _accessor(js: dict, binary: bytes, i: int) -> List[tuple]:
    acc = js["accessors"][i]
    n, comps = acc["count"], _COMPS.get(acc["type"], 1)
    ct = acc.get("componentType", 5126)
    fmt = {5126: ("f", 4, None), 5120: ("b", 1, 127.0), 5121: ("B", 1, 255.0),
           5122: ("h", 2, 32767.0), 5123: ("H", 2, 65535.0)}.get(ct)
    if fmt is None or "bufferView" not in acc:
        raise ConvertError(_i18n.msg("eng.animimport.glb_accessor", "an animation value the file stores in a way this cannot read"))
    view = js["bufferViews"][acc["bufferView"]]
    raw = _buffer(js, binary, view["buffer"])
    base = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = view.get("byteStride") or fmt[1] * comps
    out = []
    for k in range(n):
        vals = struct.unpack_from("<" + fmt[0] * comps, raw, base + k * stride)
        if fmt[2]:
            vals = tuple(max(v / fmt[2], -1.0) for v in vals)
        out.append(tuple(float(v) for v in vals))
    return out


def _sample(times: List[float], vals: List[tuple], t: float, rot: bool, step: bool) -> tuple:
    if t <= times[0]:
        return vals[0]
    if t >= times[-1]:
        return vals[-1]
    for k in range(len(times) - 1):
        if times[k] <= t <= times[k + 1]:
            if step or times[k + 1] - times[k] <= 1e-9:
                return vals[k]
            f = (t - times[k]) / (times[k + 1] - times[k])
            if rot:
                return animconvert._slerp(vals[k], vals[k + 1], f)
            return tuple(a + (b - a) * f for a, b in zip(vals[k], vals[k + 1]))
    return vals[-1]


def read_glb(data: bytes, name: str = "animation.glb") -> Clip:
    js, binary = _glb_json(data, name)
    gnodes = js.get("nodes") or []
    anims = js.get("animations") or []
    if not anims:
        raise ConvertError(_i18n.msg("eng.animimport.no_animation", "{name} has no animation in it", name=name))
    parent = {}
    for i, n in enumerate(gnodes):
        for c in n.get("children") or []:
            parent[c] = i
    nodes = []
    for i, n in enumerate(gnodes):
        if "matrix" in n:
            m = n["matrix"]
            rest = [[m[j * 4 + i2] for j in range(4)] for i2 in range(4)]   # column-major
        else:
            rest = _trs(n.get("translation", (0, 0, 0)), n.get("rotation", (0, 0, 0, 1)), n.get("scale", (1, 1, 1)))
        nodes.append(Node(n.get("name") or f"node{i}", parent.get(i, -1), rest))
    anim = anims[0]
    notes = []
    if len(anims) > 1:
        notes.append(_i18n.msg("eng.animimport.first_of", "{name} has {n} animations; the first, {first}, is read",
                               name=name, n=len(anims), first=anim.get("name") or "1"))
    chans: Dict[int, Dict[str, tuple]] = {}
    for ch in anim.get("channels") or []:
        tgt = ch.get("target") or {}
        node, path = tgt.get("node"), tgt.get("path")
        if node is None or path not in ("translation", "rotation", "scale"):
            continue
        smp = anim["samplers"][ch["sampler"]]
        times = [v[0] for v in _accessor(js, binary, smp["input"])]
        vals = _accessor(js, binary, smp["output"])
        mode = smp.get("interpolation", "LINEAR")
        if mode == "CUBICSPLINE":
            vals = vals[1::3]              # in-tangent, value, out-tangent: the value
        chans.setdefault(node, {})[path] = (times, vals, mode == "STEP")
    for i, ch in chans.items():
        n, g = nodes[i], gnodes[i]
        grid = sorted({round(t, 6) for c in ch.values() for t in c[0]})
        rest = {"translation": tuple(g.get("translation", (0, 0, 0))), "rotation": tuple(g.get("rotation", (0, 0, 0, 1))),
                "scale": tuple(g.get("scale", (1, 1, 1)))}
        for t in grid:
            val = {p: _sample(*ch[p][:2], t, p == "rotation", ch[p][2]) if p in ch else rest[p] for p in rest}
            n.keys.append((t, _trs(val["translation"], val["rotation"], val["scale"])))
    return Clip(nodes, anim.get("name") or "", notes)


# --- .dae ------------------------------------------------------------------

def read_dae(data: bytes, name: str = "animation.dae") -> Clip:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise ConvertError(_i18n.msg("eng.animimport.not_dae", "{name}: not a COLLADA .dae file ({err})", name=name, err=str(e))) from None
    ns = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
    if not root.tag.endswith("COLLADA"):
        raise ConvertError(_i18n.msg("eng.animimport.not_dae", "{name}: not a COLLADA .dae file ({err})", name=name, err=root.tag))

    def mat(text) -> Mat:
        v = [float(x) for x in text.split()]
        return [v[i * 4:i * 4 + 4] for i in range(4)]          # row-major

    nodes: List[Node] = []
    by_id: Dict[str, int] = {}

    def walk(el, par):
        m = el.find(ns + "matrix")
        rest = _ident()
        if m is not None:
            rest = mat(m.text)
        else:
            for tr in el:
                tag = tr.tag[len(ns):]
                v = [float(x) for x in (tr.text or "").split()]
                if tag == "translate" and len(v) == 3:
                    rest = _mul(rest, _trs(v))
                elif tag == "rotate" and len(v) == 4:
                    a, h = math.radians(v[3]) / 2, math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) or 1.0
                    rest = _mul(rest, _trs(q=(v[0] / h * math.sin(a), v[1] / h * math.sin(a), v[2] / h * math.sin(a), math.cos(a))))
                elif tag == "scale" and len(v) == 3:
                    rest = _mul(rest, _trs(s=v))
        i = len(nodes)
        nodes.append(Node(el.get("sid") or el.get("name") or el.get("id") or f"node{i}", par, rest))
        if el.get("id"):
            by_id[el.get("id")] = i
        for c in el.findall(ns + "node"):
            walk(c, i)

    scene = root.find(f".//{ns}library_visual_scenes/{ns}visual_scene")
    if scene is None:
        raise ConvertError(_i18n.msg("eng.animimport.dae_no_scene", "{name} has no skeleton in it", name=name))
    for top in scene.findall(ns + "node"):
        walk(top, -1)

    sources = {}
    for s in root.iter(ns + "source"):
        fa = s.find(ns + "float_array")
        if fa is not None and s.get("id"):
            sources[s.get("id")] = [float(x) for x in (fa.text or "").split()]
    samplers = {}
    for smp in root.iter(ns + "sampler"):
        ins = {i.get("semantic"): (i.get("source") or "").lstrip("#") for i in smp.findall(ns + "input")}
        samplers[smp.get("id")] = ins
    found = 0
    for ch in root.iter(ns + "channel"):
        target = ch.get("target") or ""
        nid, _, what = target.partition("/")
        if nid not in by_id or not what.startswith("transform"):
            continue
        ins = samplers.get((ch.get("source") or "").lstrip("#")) or {}
        times, vals = sources.get(ins.get("INPUT"), []), sources.get(ins.get("OUTPUT"), [])
        if not times or len(vals) < len(times) * 16:
            continue
        nodes[by_id[nid]].keys = [(t, [vals[k * 16 + r * 4:k * 16 + r * 4 + 4] for r in range(4)]) for k, t in enumerate(times)]
        found += 1
    if not found:
        raise ConvertError(_i18n.msg("eng.animimport.dae_no_matrix", "{name} has no bone animated by a whole transform matrix (the kind Blender and most tools export)", name=name))
    return Clip(nodes)


# ---------------------------------------------------------------------------
# onto a skeleton

def _perms():
    for p in itertools.permutations(range(3)):
        for signs in itertools.product((1.0, -1.0), repeat=3):
            m = _ident()
            for i in range(3):
                m[i] = [0.0, 0.0, 0.0, 0.0]
                m[i][p[i]] = signs[i]
            m[3] = [0.0, 0.0, 0.0, 1.0]
            yield m


def _conj(p: Mat, m: Mat, scale: float) -> Mat:
    pt = [[p[j][i] for j in range(4)] for i in range(4)]
    out = _mul(_mul(p, m), pt)
    for i in range(3):
        out[i][3] *= scale
    return out


def to_ms3d(clip: Clip, template: casanim.Animation, name: str = "animation") -> Tuple[Ms3d, List[str]]:
    """The clip's bones that ``template`` has, as MilkShape joints that
    :func:`animconvert.ms3d_to_anim` puts on the template: keys relative to its
    pivots, in its axes. Returns the joints and notes on what was done."""
    want = {t.name.lower(): t for t in template.tracks[1:]}
    picked = [i for i, n in enumerate(clip.nodes) if n.name.lower() in want]
    if not picked:
        # Blender names a .dae's bones Armature_<bone>
        for n in clip.nodes:
            for k in want:
                if n.name.lower().endswith("_" + k):
                    n.name = want[k].name
                    break
        picked = [i for i, n in enumerate(clip.nodes) if n.name.lower() in want]
    if not picked:
        raise ConvertError(_i18n.msg("eng.animimport.no_bone", "{name} has none of this skeleton's bones ({bones}): it was made for another skeleton",
                                     name=name, bones=", ".join(t.name for t in template.tracks[1:4])))
    keep = set(picked)

    def chain(i) -> Tuple[Mat, List[int]]:
        """The rest transforms of the nodes between ``i`` and its nearest
        picked ancestor (all of them for the root), and that ancestor."""
        m, p = _ident(), clip.nodes[i].parent
        while p >= 0 and p not in keep:
            m = _mul(clip.nodes[p].rest, m)
            p = clip.nodes[p].parent
        # an Armature node's own scale (Blender's 0.01 for centimetres) is
        # taken out, so every bone is in the file's units and one scale fits all
        det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
               + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
        s = abs(det) ** (1 / 3) if abs(det) > 1e-12 else 1.0
        if abs(s - 1.0) > 1e-6:
            m = [[v / s for v in row[:4]] for row in m[:3]] + [m[3]]
        return m, p

    pre = {i: chain(i)[0] for i in picked}
    rest = {i: _mul(pre[i], clip.nodes[i].rest) for i in picked}

    # the axes and scale that put the rest pivots on the skeleton's
    pairs = [(rest[i], want[clip.nodes[i].name.lower()].pivot) for i in picked]
    pairs = [(m, pv) for m, pv in pairs if math.sqrt(sum(v * v for v in pv)) > 1e-3]
    best, notes = (None, 1.0, float("inf")), []
    for p in _perms():
        src = [[sum(p[r][c] * m[c][3] for c in range(3)) for r in range(3)] for m, _pv in pairs]
        a = sum(math.sqrt(sum(v * v for v in s)) for s in src)
        b = sum(math.sqrt(sum(v * v for v in pv)) for _m, pv in pairs)
        sc = b / a if a > 1e-9 else 1.0
        err = sum(math.sqrt(sum((s[k] * sc - pv[k]) ** 2 for k in range(3))) for s, (_m, pv) in zip(src, pairs))
        if err < best[2] - 1e-9:
            best = (p, sc, err)
    p, scale, err = best
    if p is None:
        p, scale = _perms().__next__(), 1.0
    if abs(scale - 1.0) > 0.02:
        notes.append(_i18n.msg("eng.animimport.scaled", "the file's lengths are scaled by {scale:.3g} to the skeleton's", scale=scale))

    def local(i, m) -> Mat:
        return _conj(p, _mul(pre[i], m), scale)

    animated = [i for i in picked if clip.nodes[i].keys]
    if not animated:
        raise ConvertError(_i18n.msg("eng.animimport.no_keys", "{name} does not move any of the skeleton's bones", name=name))
    # a first frame at rest, root at the origin, with more after it: an exporter's rest frame
    drop = False
    if all(len(clip.nodes[i].keys) > 1 for i in animated):
        drop = all(max(abs(a - b) for ra, rb in zip(clip.nodes[i].keys[0][1], clip.nodes[i].rest) for a, b in zip(ra, rb)) < 1e-4
                   for i in animated)
    if drop:
        notes.append(_i18n.msg("eng.animimport.rest_frame", "its first frame is the rest pose, left out"))
    t0 = min(clip.nodes[i].keys[1 if drop else 0][0] for i in animated)

    m3 = Ms3d(fps=20.0)
    for i in picked:
        n = clip.nodes[i]
        tr = want[n.name.lower()]
        j = Joint(tr.name)
        keys = n.keys[1:] if drop else n.keys
        if not keys:
            keys = [(t0, n.rest)]
        for t, m in keys:
            l = local(i, m)
            q = _quat([row[:3] for row in l[:3]])
            pos = tuple(l[k][3] - tr.pivot[k] for k in range(3))
            j.rot_keys.append((t - t0, *animconvert.euler_from_quat(animconvert._mirror_q(q))))
            j.pos_keys.append((t - t0, *animconvert._mirror_v(pos)))
        m3.joints.append(j)
    times = sorted({round(k[0], 6) for j in m3.joints for k in j.rot_keys})
    m3.frames = len(times)
    return m3, notes


def read_any(data: bytes, name: str, template: casanim.Animation) -> Tuple[Ms3d, List[str]]:
    """A .glb, .dae or .ms3d, told apart by its first bytes, as MilkShape
    joints on ``template`` (a .ms3d as it is), and notes."""
    head = data[:64].lstrip()
    if data[:4] == b"glTF":
        clip = read_glb(data, name)
    elif head.startswith(b"<") or head.startswith(b"\xef\xbb\xbf<"):
        clip = read_dae(data, name)
    else:
        return animconvert.read_ms3d(data, name), []
    m3, notes = to_ms3d(clip, template, name)
    return m3, clip.notes + notes
