r"""The motion of a testudo, made from a unit's own animations.

Nothing here is a recording. The legs, the march and the step into it are the
unit's own skeleton's (``ready``, ``stand_a_idle``, ``advance``,
``ready_to_advance``, ``advance_to_ready``, ``combat_jog``); the shield arm,
the back and the head are placed by arithmetic, to the size of the man and of
the shield and helmet his model has. The weapon arm is bent as in his ``ready``
and moved from there only as far as it takes to miss the shields and men about
him. So it suits any man of the usual twenty bones who carries a shield: a man,
a dwarf, a spear or a sword.

What each rank plays, by the names the clips go by here:

* ``front``: the shield upright before him, the weapon beside it;
* ``cover``: the second rank, his shield over the front man's head;
* ``roof``: everyone behind, the shield flat over his own head.

``left``, ``right``, ``rear`` and ``second`` are the sides, for an engine that
tells men apart by their place in the block.

Axes: x to the man's right, y up, z ahead; metres; quaternions x y z w. A
:class:`Clip` is what a packed animation holds, bone turns and the hips' path.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

import numpy as np

from . import animpack, i18n as _i18n, skelslots

BONES = 20
NAMES = ("pelvis", "abs", "torso", "head", "lclavical", "lupperarm", "lelbow", "lhand",
         "rclavical", "rupperarm", "relbow", "rhand", "lthigh", "llowerleg", "lfoot",
         "rthigh", "rlowerleg", "rfoot")
FLAT = np.array([1.0, 0.0, 1.0])
#: a man's hips when he stands at ease, which the measures below are for
MAN = 0.97


class MotionError(ValueError):
    pass


# ---------------------------------------------------------------- quaternions
def _unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def qmul(a, b):
    ax, ay, az, aw = np.moveaxis(np.asarray(a, float), -1, 0)
    bx, by, bz, bw = np.moveaxis(np.asarray(b, float), -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def qinv(q):
    return np.asarray(q, float) * [-1.0, -1.0, -1.0, 1.0]


def mat(q):
    x, y, z, w = np.moveaxis(_unit(q), -1, 0)
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
                     np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
                     np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2)


def quat(m):
    """Rotation matrices as quaternions, the largest part taken first."""
    m = np.asarray(m, float)
    flat = m.reshape(-1, 3, 3)
    out = np.empty((len(flat), 4))
    d = np.stack([flat[:, 0, 0], flat[:, 1, 1], flat[:, 2, 2]], 1)
    four = np.concatenate([1 + 2 * d - d.sum(1)[:, None], 1 + d.sum(1)[:, None]], 1)
    pick = four.argmax(1)
    for k in range(4):
        n = np.nonzero(pick == k)[0]
        if not len(n):
            continue
        r, s = flat[n], 2 * np.sqrt(np.maximum(four[n, k], 1e-12))
        if k == 3:
            out[n] = np.stack([(r[:, 2, 1] - r[:, 1, 2]) / s, (r[:, 0, 2] - r[:, 2, 0]) / s,
                               (r[:, 1, 0] - r[:, 0, 1]) / s, s / 4], 1)
        else:
            i, j, l = k, (k + 1) % 3, (k + 2) % 3
            q = np.empty((len(n), 4))
            q[:, i] = s / 4
            q[:, j] = (r[:, j, i] + r[:, i, j]) / s
            q[:, l] = (r[:, l, i] + r[:, i, l]) / s
            q[:, 3] = (r[:, l, j] - r[:, j, l]) / s
            out[n] = q
    return _unit(out).reshape(m.shape[:-2] + (4,))


def turn(axis, deg):
    """The turn of ``deg`` degrees (a number or one a frame) about ``axis``."""
    h = np.radians(np.asarray(deg, float))[..., None] / 2
    return np.concatenate([_unit(axis) * np.sin(h), np.cos(h)], -1)


def slerp(a, b, t):
    a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
    t = np.asarray(t, float)[..., None]
    dot = (a * b).sum(-1, keepdims=True)
    b = np.where(dot < 0, -b, b)
    th = np.arccos(np.clip(abs(dot), 0, 1))
    s = np.sin(th)
    near = s < 1e-6
    s = np.where(near, 1, s)
    return _unit(np.where(near, a + (b - a) * t, (np.sin((1 - t) * th) * a + np.sin(t * th) * b) / s))


def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _aim(a, b):
    """The least turn taking direction ``a`` to ``b``, as matrices."""
    a, b = _unit(a), _unit(b)
    c = np.cross(a, b)
    s = np.linalg.norm(c, axis=-1)
    ang = np.degrees(np.arctan2(s, (a * b).sum(-1)))
    ax = np.where(s[..., None] > 1e-9, c, [1.0, 0.0, 0.0])
    return mat(turn(ax, ang))


def yaw_of(r):
    return np.degrees(np.arctan2(r[..., 0, 2], r[..., 2, 2]))


# ----------------------------------------------------------------- the skeleton
class Clip:
    """``rot`` (frames, 20, 4), each bone in its parent; ``root`` (frames, 3)."""

    def __init__(self, rot, root):
        self.rot, self.root = np.array(rot, float), np.array(root, float)

    @property
    def frames(self) -> int:
        return len(self.root)

    def at(self, f: int) -> "Clip":
        f %= self.frames
        return Clip(self.rot[f:f + 1], self.root[f:f + 1])

    def copy(self) -> "Clip":
        return Clip(self.rot, self.root)

    def hold(self, n: int) -> "Clip":
        return Clip(np.repeat(self.rot[:1], n, 0), np.repeat(self.root[:1], n, 0))

    def sample(self, at) -> "Clip":
        """Read at fractional frames."""
        at = np.clip(np.asarray(at, float), 0, self.frames - 1)
        lo = np.minimum(np.floor(at).astype(int), max(self.frames - 2, 0))
        hi = np.minimum(lo + 1, self.frames - 1)
        u = at - lo
        return Clip(slerp(self.rot[lo], self.rot[hi], np.repeat(u[:, None], self.rot.shape[1], 1)),
                    self.root[lo] * (1 - u[:, None]) + self.root[hi] * u[:, None])

    def length(self, n: int) -> "Clip":
        return self.sample(np.linspace(0, self.frames - 1, n))

    def tidy(self) -> "Clip":
        """No turn's sign flips between frames, which would spin the bone."""
        for f in range(1, self.frames):
            flip = (self.rot[f] * self.rot[f - 1]).sum(-1) < 0
            self.rot[f][flip] *= -1
        return self


class Body:
    """The twenty bones of a skeleton, by the names used here."""

    def __init__(self, skeleton: animpack.PackedSkeleton):
        rows = skeleton.bones[:BONES]
        low = [b.name.lower() for b in rows]
        missing = [n for n in NAMES if "bone_" + n not in low]
        if missing or len(rows) < BONES:
            raise MotionError(_i18n.msg("eng.testudomotion.not_a_man",
                                        "this skeleton does not have a man's bones: {names} missing",
                                        names=", ".join("bone_" + n for n in missing[:6]) or "twenty"))
        self.i = {n: low.index("bone_" + n) for n in NAMES}
        self.parent = [b.parent for b in rows]
        self.pivot = np.array([b.pos for b in rows], float)
        rest = np.zeros((BONES, 3))
        for k in range(1, BONES):
            rest[k] = rest[self.parent[k]] + self.pivot[k]
        self.rest = rest                      # from the hips, every bone unturned
        self.low = low

    def world(self, c: Clip, travel: bool = True):
        """Every bone's turn (frames, 20, 3, 3) and place (frames, 20, 3)."""
        local = mat(c.rot)
        r, t = np.empty_like(local), np.empty(c.rot.shape[:2] + (3,))
        for k in range(BONES):
            p = self.parent[k]
            if p < 0:
                r[:, k], t[:, k] = local[:, k], c.root if travel else c.root * [0, 1, 0]
            else:
                r[:, k] = r[:, p] @ local[:, k]
                t[:, k] = t[:, p] + r[:, p] @ self.pivot[k]
        return r, t

    def set_world(self, c: Clip, name: str, r) -> None:
        """Bone ``name`` turned to ``r`` as the world sees it."""
        k = self.i[name]
        p = self.parent[k]
        c.rot[:, k] = quat(r if p < 0 else np.swapaxes(self.world(c)[0][:, p], -1, -2) @ r)

    def limb(self, c: Clip, upper: str, lower: str, end: str, target, end_r=None) -> np.ndarray:
        """The limb bent as it was bent before, its end put at ``target`` and
        turned to ``end_r``. Returns how far short it falls, a frame."""
        u, l, e = self.i[upper], self.i[lower], self.i[end]
        r, t = self.world(c)
        if end_r is None:
            end_r = r[:, e]
        a, b = np.linalg.norm(self.pivot[l]), np.linalg.norm(self.pivot[e])
        s, knee, foot = t[:, u], t[:, l], t[:, e]
        full = np.linalg.norm(target - s, axis=1)
        d = np.clip(full, abs(a - b) + 0.03, (a + b) * 0.997)
        x, y = _unit(s - knee), _unit(foot - knee)
        # the joint is a hinge: one line across the limb for the whole move, as
        # a nearly straight frame does not say which way it bends
        n = np.cross(x, y)
        hinge = np.einsum("nji,nj->i", r[:, u], n)
        n = r[:, u] @ _unit(hinge) if np.linalg.norm(hinge) > 1e-4 else r[:, u, :, 0]
        now = np.degrees(np.arccos(np.clip((x * y).sum(1), -1, 1)))
        want = np.degrees(np.arccos(np.clip((a * a + b * b - d * d) / (2 * a * b), -1, 1)))
        rl = mat(turn(n, want - now)) @ r[:, l]
        foot = knee + rl @ self.pivot[e]
        g = _aim(foot - s, target - s)
        ru, rl = g @ r[:, u], g @ rl
        up = r[:, self.parent[u]]
        c.rot[:, u] = quat(np.swapaxes(up, -1, -2) @ ru)
        c.rot[:, l] = quat(np.swapaxes(ru, -1, -2) @ rl)
        c.rot[:, e] = quat(np.swapaxes(rl, -1, -2) @ end_r)
        return np.maximum(full - d, 0)

    def feet(self, c: Clip) -> Dict[str, tuple]:
        r, t = self.world(c)
        return {k: (t[:, self.i[k]].copy(), r[:, self.i[k]].copy()) for k in ("lfoot", "rfoot")}

    def plant(self, c: Clip, feet: Dict[str, tuple]) -> None:
        for k in ("lfoot", "rfoot"):
            self.limb(c, k[0] + "thigh", k[0] + "lowerleg", k, *feet[k])


def read_clip(packs: animpack.Packs, skeleton: animpack.PackedSkeleton, action: str) -> Optional[Clip]:
    """What ``skeleton`` plays for ``action``, or None."""
    for n in skelslots.slots_of(action):
        s = skeleton.slots[n] if n < len(skeleton.slots) else None
        if s is None:
            continue
        a = animpack.PackedAnimation(packs.animation_for(s.path, skeleton.scale)[0])
        if a.rot_bones < BONES:
            continue
        return Clip(np.array(a.rotations).reshape(a.frames, a.rot_bones, 4)[:, :BONES],
                    np.array(a.control).reshape(-1, 3))
    return None


# -------------------------------------------------------------------- the model
#: a part, or a piece of one, that hangs on the shield arm by this much, and is this wide of the man's height and no
#: thicker, is a shield whatever the mod calls it; one with "shield" in its name may be a buckler. In two mods the
#: narrowest such shield is .29 and the widest strap or trimming on that arm .21; a troll's scythe there is .27 thick
ON_ARM, WIDE, NAMED, THICK = 0.97, 0.25, 0.16, 0.20
#: the ordinary shield, across and high, and its middle from the elbow (out from the body, up off the arm, along it),
#: for a man whose head is a metre over his feet: the middle one of 277 models in DaC
USUAL, USUAL_AT = (0.46, 0.60), (-0.17, 0.03, -0.01)


def is_shield(kind: str) -> bool:
    k = kind.lower()
    return k.startswith("shield") and "strap" not in k and "belt" not in k


def _pieces(points: np.ndarray, tri: np.ndarray) -> List[np.ndarray]:
    """The triangles by what hangs together, points in one place taken as one."""
    if not len(tri):
        return []
    _at, of = np.unique(np.round(points[tri.ravel()], 4), axis=0, return_inverse=True)
    of = of.reshape(-1, 3)
    mark = np.arange(of.max() + 1)
    while True:
        new = mark.copy()
        np.minimum.at(new, of.ravel(), np.repeat(mark[of].min(1), 3))
        new = new[new]
        if (new == mark).all():
            return [np.flatnonzero(mark[of[:, 0]] == k) for k in np.unique(mark[of[:, 0]])]
        mark = new


class Gear:
    """The man's model on his bones: the shield on his left arm, his helmet
    and his weapon, as points, triangles and measures."""

    def __init__(self, body: Body, model):
        self.body = body
        p = np.array(model.positions, float).reshape(-1, 3)
        ids = np.frombuffer(model.bone_ids, np.uint8).reshape(-1, 4)
        wt = np.array(model.weights, float).reshape(-1, 2).copy()
        if not len(ids) or not len(wt):
            raise MotionError(_i18n.msg("eng.testudomotion.no_skin", "the model has no bones to move it by"))
        wt[wt.sum(1) < 0.01] = [1, 0]
        self.points, self.weights = p, wt / wt.sum(1)[:, None]

        def bone(name: str) -> int:
            n = name.lower()
            if n in body.low:
                return body.low.index(n)
            return body.i["lhand"] if "shield" in n else body.i["rhand"] if "weapon" in n else 0
        table = np.array([bone(n) for n in model.bones] or [0])
        self.bone = table[np.minimum(ids[:, [2, 1]], len(table) - 1)]
        parts: Dict[str, List[np.ndarray]] = {}
        named = any(is_shield(g.name) for g in model.groups)
        #: what the model calls its shields' parts, in small letters
        self.held = set()
        for g in model.groups:
            kind, tri = g.name.lower(), np.array(g.indices, int).reshape(-1, 3)
            if is_shield(kind) if named else not kind.startswith(("primary", "secondary")) and self._on_shield_arm(
                    tri, NAMED if "shield" in (g.name + g.texture_group).lower() else WIDE):
                self.held.add(kind)
                kind = kind if named else "shield0"
            parts.setdefault(kind, []).append(tri)
        if not named and not self.held:
            self._take_out_shield(parts)
        self.parts = parts
        shields = [t for n, ts in parts.items() if is_shield(n) for t in ts]
        #: the model has none: he is posed as if he held the ordinary one, which is only thought of here
        self.bare = not shields
        if self.bare:
            shields = [self._usual_shield()]
        self.shield = max(shields, key=lambda t: float(np.sort(np.ptp(self.points[t.ravel()], axis=0))[1:].prod()))
        first = [ts for n, ts in sorted(parts.items()) if n.startswith("primaryactive")]
        self.weapon = first[0][0] if first else np.zeros((0, 3), int)
        head = body.i["head"]
        used = np.unique(np.concatenate([t for n, ts in parts.items() for t in ts
                                         if not n.startswith(("shield", "primary", "secondary"))] or [self.shield]))
        self.head = used[self.bone[used, 0] == head]
        self.trunk = np.concatenate([ts[0] for n, ts in parts.items()
                                     if not n.startswith(("shield", "primary", "secondary", "scab", "cloak"))] or [self.shield])
        self._crown()
        self._shield_frame()
        self._weapon_size()

    def _arm_share(self) -> np.ndarray:
        """How much of each point hangs on the left forearm and hand."""
        return (np.isin(self.bone, (self.body.i["lelbow"], self.body.i["lhand"])) * self.weights).sum(1)

    def _on_shield_arm(self, tri: np.ndarray, least: float) -> bool:
        """Whether what no one calls a shield is one: all of it on the left
        forearm or hand, too wide for a strap and flat."""
        v = np.unique(tri)
        if not len(v) or self._arm_share()[v].mean() < ON_ARM:
            return False
        thick, wide, _long = np.sort(np.ptp(self.points[v], axis=0)) / np.ptp(self.points[:, 1])
        return bool(wide >= least and thick <= THICK)

    def _take_out_shield(self, parts: Dict[str, List[np.ndarray]]) -> None:
        """A shield made one part with the axe or the body, put in a part of its
        own: a piece that hangs together and would be a shield alone."""
        on, found = self._arm_share() >= ON_ARM, []
        for kind, variants in parts.items():
            if kind.startswith("secondary"):
                continue
            for n, tri in enumerate(variants):
                own = np.flatnonzero(on[tri].all(1))
                shield = [own[x] for x in _pieces(self.points, tri[own]) if self._on_shield_arm(tri[own[x]], WIDE)]
                if shield:
                    self.held.add(kind)
                    found += [tri[x] for x in shield]
                    variants[n] = np.delete(tri, np.concatenate(shield), axis=0)
        if found:
            parts["shield0"] = found

    def _usual_shield(self) -> np.ndarray:
        at, i, n = self.body.rest, self.body.i, len(self.points)
        k = float(at[i["head"]][1] - min(at[i["lfoot"]][1], at[i["rfoot"]][1]))
        across, high = USUAL[0] / 2, USUAL[1] / 2
        plate = np.array([[-across, 0, -high], [across, 0, -high], [across, 0, high], [-across, 0, high]])
        self.points = np.concatenate([self.points, at[i["lelbow"]] + k * (plate + USUAL_AT)])
        self.weights = np.concatenate([self.weights, np.tile([1.0, 0.0], (4, 1))])
        self.bone = np.concatenate([self.bone, np.full((4, 2), i["lelbow"])])
        return np.array([[0, 1, 2], [0, 2, 3]]) + n

    def _crown(self) -> None:
        """The top of his head or helmet. A crest or a plume does not count:
        it is thin, and may stand up between two shields."""
        p = self.points[self.head]
        if not len(p):
            raise MotionError(_i18n.msg("eng.testudomotion.no_head", "the model has no head on its head bone"))
        tall = np.ptp(p[:, 1])
        top = p[:, 1].max()
        for y in np.arange(p[:, 1].max(), p[:, 1].max() - 0.6 * tall, -0.01):
            level = p[abs(p[:, 1] - y) < 0.03]
            if len(level) and min(np.ptp(level[:, 0]), np.ptp(level[:, 2])) > 0.1 * min(1.0, tall / 0.25):
                top = y + 0.02
                break
        self.crown = self.head[(p[:, 1] <= top) & (p[:, 1] > top - 0.16)]
        if len(self.crown) < 3:
            self.crown = self.head

    def _shield_frame(self) -> None:
        """The shield as the bent-out arm of the rest pose carries it: its
        face, its top, its middle and size, measured from the elbow."""
        v = self.points[np.unique(self.shield)] - self.body.rest[self.body.i["lelbow"]]
        mid = (v.min(0) + v.max(0)) / 2
        _w, axes = np.linalg.eigh(np.cov((v - v.mean(0)).T))
        face = axes[:, 0] * (1 if axes[1, 0] >= 0 else -1)
        # a shield near enough square to the arm is taken as square to it
        self.face = np.array([0.0, 1.0, 0.0]) if face[1] > np.cos(np.radians(12)) else face
        top = np.array([0.0, 0.0, 1.0])
        top = _unit(top - (top @ self.face) * self.face)
        side = np.cross(self.face, top)
        self.frame = np.stack([side, self.face, top], 1)      # columns: across, out, up
        w = (v - mid) @ self.frame
        self.width, self.height = float(np.ptp(w[:, 0])), float(np.ptp(w[:, 2]))
        self.middle = mid

    def _weapon_size(self) -> None:
        self.reach, self.butt = 0.0, 0.0
        if len(self.weapon):
            z = (self.points[np.unique(self.weapon)] - self.body.rest[self.body.i["rhand"]])[:, 2]
            self.reach, self.butt = float(z.max()), float(-z.min())

    @property
    def long(self) -> bool:
        """A spear, not a sword, a mace or an axe."""
        return self.reach + self.butt > 1.5

    def skin(self, c: Clip, f: int = 0) -> np.ndarray:
        """Every point of the model on frame ``f``, the man on the spot."""
        r, t = self.body.world(c.at(f), travel=False)
        r, t, o = r[0], t[0], 0.0
        for k in (0, 1):
            b = self.bone[:, k]
            o = o + self.weights[:, k, None] * (np.einsum("nij,nj->ni", r[b], self.points - self.body.rest[b]) + t[b])
        return o


# ------------------------------------------------------------------- the poses
def shield_way(top, out) -> np.ndarray:
    """A shield's turn: its top and its face pointing these ways."""
    z = _unit(top)
    y = np.asarray(out, float)
    y = _unit(y - (y @ z) * z)
    return np.stack([np.cross(y, z), y, z], 1)


def upright(lean: float, whole: bool = False) -> np.ndarray:
    """Before him, its top ``lean`` degrees back."""
    a = np.radians(lean)
    return shield_way([0, np.cos(a), -np.sin(a)], [0, np.sin(a) if whole else 0, np.cos(a) if whole else 1])


def flat(pitch: float, roll: float = 12.0) -> np.ndarray:
    """Face up over the head, the front edge ``pitch`` degrees low, tipped to
    the left so each shield laps the next man's."""
    a, b = np.radians(pitch), np.radians(roll)
    return shield_way([0, np.sin(a), -np.cos(a)], [-np.sin(b), np.cos(b), 0])


def outward(lean: float = 4.0, out: float = 9.0) -> np.ndarray:
    """Face to the man's left, its front edge outside the next man's back one."""
    a = np.radians(lean)
    return mat(turn([0, 1, 0], out)) @ shield_way([np.sin(a), np.cos(a), 0], [-np.cos(a), np.sin(a), 0])


class Style:
    """How a rank stands. Measures are a man's, scaled to the skeleton."""

    def __init__(self, shield, arm, hand, point, height, hips, chest, look=0.0, up=6.0, gaze=6.0, shrug=0.0,
                 feet=(0.17, -0.20), eased=True):
        self.shield, self.arm, self.hand, self.point = shield, arm, hand, point
        self.eased = eased                      # the weapon arm let down, not as he holds it to fight
        self.height, self.hips, self.chest, self.look = height, hips, chest, look
        self.up, self.gaze, self.shrug, self.feet = up, gaze, shrug, feet

    def but(self, **kw) -> "Style":
        s = Style.__new__(Style)
        s.__dict__.update(self.__dict__)
        s.__dict__.update(kw)
        return s


class Maker:
    """Every clip of one unit's testudo, on its own skeleton and model."""

    def __init__(self, packs: animpack.Packs, skeleton: animpack.PackedSkeleton, model, tiers: int = 2):
        self.tiers = tiers
        self.body = b = Body(skeleton)
        self.gear = Gear(b, model)
        need = {n: read_clip(packs, skeleton, n) for n in
                ("ready", "stand_a_idle", "advance", "ready_to_advance", "advance_to_ready", "combat_jog")}
        gone = [n for n, c in need.items() if c is None]
        if gone:
            raise MotionError(_i18n.msg("eng.testudomotion.no_action",
                                        "its skeleton has no {actions}, which the testudo is made from",
                                        actions=", ".join(gone)))
        self.src = need
        self.k = float(need["stand_a_idle"].root[0, 1]) / MAN
        self.ready, self.ease = need["ready"].at(0), need["stand_a_idle"].at(0)
        #: the triangles a weapon should miss: the shield's, then the body's
        self._solid = np.concatenate([self.gear.shield, self.gear.trunk[::3]])
        self._shield_count = len(self.gear.shield)
        self._natural()
        self._styles()

    # ---- fitting
    def _natural(self) -> None:
        """How the unit holds its weapon when it is ready to fight: the arm's
        own turns, where the hand is from the shoulder as the chest has it, and
        where the weapon points."""
        b, i = self.body, self.body.i
        r, t = b.world(self.ready, travel=False)
        chest = mat(turn([0, 1, 0], -yaw_of(r[:, i["torso"]])))[0]
        self.arm = {n: self.ready.rot[0, i[n]].copy() for n in ("rclavical", "rupperarm", "relbow", "rhand")}
        self.hold = chest @ (t[0, i["rhand"]] - t[0, i["rupperarm"]]) / self.k
        if self.hold[1] > -0.12:                # overarm: under a roof it is held low
            self.hold = np.array([0.26, -0.34, 0.12])
        way = r[0, i["rhand"], :, 2]
        self.aim = _unit([min(0.3, max(-0.1, way[0])), min(0.12, max(-0.1, way[1])), max(0.6, way[2])])

    def _ready_arm(self, style: "Style") -> "Style":
        """The rank with its weapon held so."""
        hand = mat(turn([0, 1, 0], float(style.chest))) @ self.hold
        return style.but(hand=tuple(hand), point=tuple(self.aim), eased=False)

    def _styles(self) -> None:
        long = self.gear.long
        ahead = (0.05, 0.09, 1) if long else (0.04, -0.08, 1)
        low = dict(hand=(0.16, -0.49, -0.08), point=(0.2, 0.0, 1) if long else (0.12, -0.22, 1))
        self.front = Style(upright(3), (-0.10, -0.80, 0.59), (0.45, -0.33, 0.02), ahead, 0.91, 30, 30, up=7,
                           feet=(0.08, -0.27))
        self.front_march = self.front.but(shield=upright(8), arm=(-0.10, -0.74, 0.66), height=0.86)
        self.roof = Style(flat(8), (-0.05, 0.79, 0.61), height=0.94, hips=24, chest=14, up=6, **low)
        self.cover = self.roof.but(shield=flat(1), arm=(-0.05, 0.69, 0.73), up=8, height=0.93)
        self.left = Style(outward(), (-0.60, -0.68, -0.42), (0.20, -0.47, -0.02), (0.10, 0.08 if long else 0.02, 1),
                          0.92, 14, 0, look=-10, up=5, gaze=5)
        self.front, _top = self._fit_front(self.front) if self.tiers == 2 else (self.front, None)
        base = self.stance(self.roof)
        self.roof = self._fit_roof(base, self.roof, 0.0)
        self.cover = self._fit_roof(self.stance(self.cover), self.cover, 0.26)
        self.roof_b = self.roof
        self.roof_march = self.roof.but(height=0.86)
        if self.tiers == 3:
            self._three_tiers(ahead)
        # the ranks of the wall are ready to fight; under the roof a long spear is let down along the leg
        eased = ("roof", "roof_b", "roof_march") + (("cover",) if self.tiers == 2 else ()) if long else ()
        for name in ("front", "cover", "roof_b", "roof", "front_march", "roof_march"):
            if name not in eased:
                setattr(self, name, self._ready_arm(getattr(self, name)))
        self._clear_weapons()

    def _three_tiers(self, ahead) -> None:
        """The front man on his knee, his shield's foot near the ground; the
        second's shield standing on the top of it, leaning back till it meets
        the roof; the third's flat one on the top of that."""
        deep = self.spacing()[1]
        kneel = Style(upright(7, True), (-0.10, -0.36, 0.92), (0.45, -0.19, 0.03), ahead, 0.58, 34, 34, up=8,
                      feet=(-0.12, -0.55))
        self.front, top = self._fit_front(kneel)
        stack = Style(upright(50, True), (-0.10, 0.30, 0.95), (0.42, 0.03, 0.03), (0.04, 0.17, 1), 0.95, 28, 24,
                      up=12, gaze=4, shrug=15)
        self.cover = self._fit_stack(stack, top + [0, 0, deep], deep)
        self.roof_b = self._fit_roof(self.stance(self.roof), self.roof, 0.12)

    def _edges(self, style: Style):
        """The shield at that turn, from the elbow: its points, the middles of
        its lower and upper edges, and the shoulder it hangs from."""
        g, b = self.gear, self.body
        pose = self.stance(style)
        _r, t = b.world(pose, travel=False)
        rim = (g.points[np.unique(g.shield)] - b.rest[b.i["lelbow"]]) @ (style.shield @ g.frame.T).T
        up = rim @ style.shield[:, 2]
        return pose, rim, rim[up <= up.min() + 0.02].mean(0), rim[up >= up.max() - 0.02].mean(0), \
            t[0, b.i["lupperarm"]]

    def _clear_weapons(self) -> None:
        """Each rank's weapon hand and point moved, as little as will do, to
        where the weapon goes past the men and shields about it, standing and
        marching. Looked for close by first, and wider only when it has to be."""
        g, b = self.gear, self.body
        if not len(g.weapon):
            return
        dx, dz = self.spacing()
        march = self.march()
        some = march.sample(np.linspace(0, march.frames - 1, 5)[:4])

        still = self.stance
        ranks = [("front", None, []), ("cover", None, ["front"]), ("roof_b", None, ["cover", "front"]),
                 ("roof", None, ["roof_b", "cover"]),
                 ("front_march", some, ["front_march"]), ("roof_march", some, ["roof_march", "front_march"])]
        solid: Dict[str, list] = {}
        self.crossing: Dict[str, float] = {}
        for name, src, ahead in ranks:
            style = getattr(self, name)
            src = still(style) if src is None else src
            posed = self._posed(src, style)
            solid[name] = mine = [g.skin(posed, f)[self._solid] for f in range(posed.frames)]
            shoulder = b.world(posed, travel=False)[1][:, b.i["rupperarm"]]
            about = []
            for f in range(posed.frames):
                near = [mine[f] + [s * dx, 0, 0] for s in (-1, 1)]
                for n, who in enumerate(ahead, 1):
                    near += [solid[who][f % len(solid[who])] + [s * dx, 0, n * dz] for s in (-1, 0, 1)]
                about.append(np.concatenate(near))
            for xs, ys, sides, nods in (((0, -.06, .06, .12), (0, -.05), (0, -.08, .08, -.16), (0, -.1)),
                                        ((0, -.08, .08, -.16, .16, .24), (0, .08, .04, -.06, -.12),
                                         (0, -.1, .1, -.2, .2), (0, -.1, .08, -.2))):
                # the hand to the side and up or down (not far down: the arm
                # would hang straight), the point to the side and up or down
                tries = np.array([(x, y, s, d) for x in xs for y in ys for s in sides for d in nods], float)
                hands = np.array(style.hand) + tries[:, [0, 1, 0]] * [1, 1, 0]
                points = _unit(np.array(style.point, float) + tries[:, [2, 3, 0]] * [1, 1, 0])
                at = shoulder.mean(0) + hands * self.k
                a, z = at - points * g.butt, at + points * g.reach
                bad = np.zeros(len(tries))
                for f in range(posed.frames):
                    bad += 10 * crossed(a, z, mine[f][:self._shield_count]) + crossed(a, z, about[f])
                best = (bad / posed.frames + abs(tries) @ [0.8, 0.8, 0.4, 0.4]).argmin()
                if not bad[best]:
                    break
            self.crossing[name] = float(bad[best] / posed.frames)
            setattr(self, name, style.but(hand=tuple(hands[best]), point=tuple(points[best])))

    def _posed(self, src: Clip, style: Style) -> Clip:
        return self.arms(self.trunk(src, style), style)

    def march(self) -> Clip:
        return _odd(self.src["advance"])

    def _fit_front(self, style: Style):
        """The arm that brings the shield as near the ground as it can without
        the man coming through it. Returns the style and where its top is."""
        g, b = self.gear, self.body
        pose, rim, low, top, shoulder = self._edges(style)
        length = np.linalg.norm(b.pivot[b.i["lelbow"]])
        body = g.skin(pose)[np.isin(g.bone[:, 0], [b.i[n] for n in NAMES if n[1:] not in
                                                   ("clavical", "upperarm", "elbow", "hand")])]
        flat_ = np.unique(g.shield, return_inverse=True)[1].reshape(-1, 3)
        to = style.shield
        body = _some(body, 500) @ to
        best = None
        for up in range(-80, 11, 3):
            way = _unit([-0.10, np.sin(np.radians(up)), np.cos(np.radians(up))])
            v = (rim + shoulder + way * length) @ to
            gap = clearance(v, flat_, body, least=0.0)
            lift = (shoulder + way * length + low)[1] / self.k
            cost = 6 * max(0.0, 0.02 - (gap if gap is not None else 1)) + abs(lift - 0.05)
            if best is None or cost < best[0]:
                best = (cost, way)
        return style.but(arm=tuple(best[1])), shoulder + best[1] * length + top

    def _fit_stack(self, style: Style, on, deep: float) -> Style:
        """The arm and lean that stand the shield's lower edge on the place
        ``on`` and keep it off his own head and the front man's."""
        g, b = self.gear, self.body
        his = g.skin(self.stance(style))[g.crown]
        front = g.skin(self.stance(self.front))[g.crown] + [0, 0, deep]
        heads = [_some(h, 110) for h in (his, front)]
        flat_ = np.unique(g.shield, return_inverse=True)[1].reshape(-1, 3)
        length = np.linalg.norm(b.pivot[b.i["lelbow"]])
        best = None
        for lean in range(36, 79, 6):
            tried = style.but(shield=upright(lean, True))
            _p, rim, low, _top, shoulder = self._edges(tried)
            for up in range(-20, 81, 5):
                way = _unit([-0.10, np.sin(np.radians(up)), np.cos(np.radians(up))])
                v = (rim + shoulder + way * length) @ tried.shield
                gaps = [clearance(v, flat_, h @ tried.shield, least=0.0) for h in heads]
                at = shoulder + way * length + low
                cost = (sum(3 * max(0.0, 0.02 - x) for x in gaps if x is not None)
                        + float(np.hypot(at[1] - on[1], 0.6 * (at[2] - on[2]))) + 0.002 * abs(lean - 50))
                if best is None or cost < best[0]:
                    best = (cost, tried.but(arm=tuple(way)))
        return best[1]

    def _fit_roof(self, base: Clip, style: Style, forward: float, least: float = 0.5) -> Style:
        """The arm and tilt that lay the shield just over his own helmet, its
        middle ``forward`` of his head, without the arm asked for more than it
        has. Tried over a grid: each try is one rigid shield."""
        g, b = self.gear, self.body
        ids = np.unique(g.shield)
        tri = np.searchsorted(ids, g.shield)
        best = None
        for shrug in (0.0, 10.0, 20.0, 30.0):
            pose = self.trunk(base, style.but(shrug=shrug))
            r, t = b.world(pose, travel=False)
            shoulder = t[0, b.i["lupperarm"]]
            head = (g.points[g.head] - b.rest[b.i["head"]]) @ r[0, b.i["head"]].T + t[0, b.i["head"]]
            crown = _some((g.points[g.crown] - b.rest[b.i["head"]]) @ r[0, b.i["head"]].T + t[0, b.i["head"]], 110)
            for pitch in range(-8, 11, 2):
                turn_ = flat(pitch) @ g.frame.T
                rim = (g.points[ids] - b.rest[b.i["lelbow"]]) @ turn_.T
                for up in range(20, 81, 4):
                    way = _unit([-0.05, np.sin(np.radians(up)), np.cos(np.radians(up))])
                    v = rim + shoulder + way * np.linalg.norm(b.pivot[b.i["lelbow"]])
                    gap = clearance(v, tri, crown, least)
                    if gap is None:
                        continue
                    mid = (v.min(0) + v.max(0)) / 2 - head.mean(0)
                    cost = (30 * max(0.0, 0.03 - gap) + 1.5 * abs(gap - 0.04) + (3 if forward else 1) * abs(mid[2] - forward * self.k)
                            + 0.5 * abs(mid[0]) + 0.006 * abs(pitch) + 0.002 * shrug + 0.01 * max(0, up - 64))
                    if best is None or cost < best[0]:
                        best = (cost, style.but(shield=flat(pitch), arm=tuple(way), shrug=shrug), gap)
        if best is None and least > 0.2:       # a small round one: over most of the crown will do
            return self._fit_roof(base, style, forward, 0.2)
        if best is None:
            raise MotionError(_i18n.msg("eng.testudomotion.small_shield",
                                        "the shield is too small to be held over the man's head"))
        return best[1]

    # ---- posing
    def stance(self, style: Style) -> Clip:
        """He stands: the feet of the ready stance drawn in, the back of a man
        at ease, the hips where the rank has them."""
        b, k = self.body, self.k
        c = self.ease.copy()
        c.root[:] = [0, style.height * MAN * k, 0]
        a, z = b.feet(self.ease), b.feet(self.ready)
        want = {}
        for f, x, ahead in (("lfoot", -0.12, style.feet[0]), ("rfoot", 0.11, style.feet[1])):
            y = a[f][0][:, 1] * 0.6 + z[f][0][:, 1] * 0.4
            want[f] = (np.array([[x * k, float(y[0]), ahead * k]]),
                       mat(slerp(quat(a[f][1]), quat(z[f][1]), np.array([0.4]))))
        c = self.trunk(c, style)
        b.plant(c, want)
        return c

    def trunk(self, src: Clip, style: Style) -> Clip:
        """The hips at the rank's height and turn, the back upright, the head
        looking ahead; what the source moves them by is kept."""
        b = self.body
        c = src.copy()
        mean = c.root[:-1, 1].mean() if c.frames > 2 else c.root[:, 1].mean()
        c.root[:, 1] += style.height * MAN * self.k - mean
        r, _t = b.world(c)
        i = b.i
        up = np.array([0.0, 1.0, 0.0])
        was = {n: r[:, i[n]].copy() for n in ("pelvis", "abs", "torso", "head")}

        def facing(m, deg):
            y = np.unwrap(yaw_of(m), period=360)
            return mat(turn(up, np.full(len(y), deg - y.mean()))) @ m
        hips = facing(was["pelvis"], style.hips)
        belly = facing(was["abs"], (style.hips + style.chest) / 2)
        chest = facing(was["torso"], style.chest)
        right = np.array([1.0, 0.0, 0.0])
        for _ in range(4):                      # the line from the hips to the head
            line = (hips @ b.pivot[i["abs"]] + belly @ b.pivot[i["torso"]] + chest @ b.pivot[i["head"]]).mean(0)
            off = style.up - np.degrees(np.arctan2(line[2], line[1]))
            belly = mat(turn(right, off * 0.55)) @ belly
            chest = mat(turn(right, off * 1.1)) @ chest
        q = quat(was["head"])
        q = np.where((q * q[:1]).sum(1, keepdims=True) < 0, -q, q)
        middle = mat(_unit(q.mean(0)))
        look = mat(turn(up, style.look)) @ mat(turn(right, style.gaze))
        head = was["head"] @ middle.T @ look
        for n, m in (("pelvis", hips), ("abs", belly), ("torso", chest), ("head", head)):
            b.set_world(c, n, m)
        if style.shrug:
            c.rot[:, i["lclavical"]] = qmul(c.rot[:, i["lclavical"]], turn([0, 0, 1], -style.shrug))
        return c

    def arms(self, c: Clip, style: Style, steady: float = 0.45) -> Clip:
        """The shield held still in front of the breathing chest, or over it;
        the weapon hand beside him, the weapon pointing where it should."""
        b, g, i = self.body, self.gear, self.body.i
        n = c.frames
        _r, t = b.world(c, travel=False)
        # the shield arm
        sh = t[:, i["lupperarm"]]
        length = np.linalg.norm(b.pivot[i["lelbow"]])
        elbow = sh.mean(0) + (sh - sh.mean(0)) * steady + _unit(style.arm) * length
        beat = np.sin(2 * np.pi * np.arange(n) / max(n - 1, 1))
        fore = mat(turn([1, 0, 0], 0.4 * beat)) @ (style.shield @ g.frame.T)
        parent = _r[:, b.parent[i["lupperarm"]]]
        way = _unit(elbow - sh)
        upper = _aim(np.einsum("nij,j->ni", parent @ mat(c.rot[:, i["lupperarm"]]), _unit(b.pivot[i["lelbow"]])), way) \
            @ parent @ mat(c.rot[:, i["lupperarm"]])
        upper = _least_twist(upper, fore, way) @ upper
        c.rot[:, i["lupperarm"]] = quat(np.swapaxes(parent, -1, -2) @ upper)
        c.rot[:, i["lelbow"]] = quat(np.swapaxes(upper, -1, -2) @ fore)
        c.rot[:, i["lhand"]] = [0, 0, 0, 1]
        # the weapon arm
        rs = t[:, i["rupperarm"]]
        hand = rs.mean(0) + (rs - rs.mean(0)) * 0.5 + np.array(style.hand) * self.k
        sway = np.array([0.004, 0.006, 0.0]) * np.sin(2 * np.pi * np.arange(n) / max(n - 1, 1) + 0.7)[:, None]
        point = _unit(np.array(style.point, float) + sway)
        still = Clip(c.rot, c.root * [0, 1, 0])
        if style.eased:
            c.rot[:, i["rupperarm"]] = quat(np.swapaxes(_r[:, b.parent[i["rupperarm"]]], -1, -2)
                                            @ mat(turn([0, 0, 1], -75)))
            c.rot[:, i["relbow"]] = turn([0, 1, 0], -40)
            still.rot = c.rot
            b.limb(still, "rupperarm", "relbow", "rhand", hand)
            fa = b.world(still)[0][:, i["relbow"], :, 0]
            x = _unit(fa - (fa * point).sum(1, keepdims=True) * point)
            b.set_world(still, "rhand", np.stack([x, np.cross(point, x), point], -1))
            return Clip(still.rot, c.root).tidy()
        for name, q in self.arm.items():        # bent as when he is ready to fight, and moved from there
            c.rot[:, i[name]] = q
        still.rot = c.rot
        rs = b.world(still)[1][:, i["rupperarm"]]
        hand = rs.mean(0) + (rs - rs.mean(0)) * 0.5 + np.array(style.hand) * self.k
        b.limb(still, "rupperarm", "relbow", "rhand", hand)
        still.rot[:, i["rhand"]] = self.arm["rhand"]
        held = b.world(still)[0][:, i["rhand"]]
        b.set_world(still, "rhand", _aim(held[:, :, 2], point) @ held)
        return Clip(still.rot, c.root).tidy()

    def on(self, src: Clip, style: Style, steady: float = 0.45) -> Clip:
        """``src``'s legs under a rank's back and arms."""
        feet = self.body.feet(src)
        c = self.trunk(src, style)
        self.body.plant(c, feet)
        return self.arms(c, style, steady)

    # ---- what the ranks do
    def stand(self, style: Style, n: int, side: int = 1, peek: float = 4.0) -> Clip:
        """Breathing, two breaths of unequal depth, the weight moved once from
        foot to foot, and a glance. Starts and ends on the pose."""
        b = self.body
        pose = self.stance(style)
        feet = {k: (np.repeat(v[0], n, 0), np.repeat(v[1], n, 0)) for k, v in b.feet(pose).items()}
        c = pose.hold(n)
        x = np.arange(n) / (n - 1)
        breath = np.where(x < 0.52, (1 - np.cos(2 * np.pi * np.clip(x, 0, 0.52) / 0.52)) / 2,
                          0.72 * (1 - np.cos(2 * np.pi * (np.clip(x, 0.52, 1) - 0.52) / 0.48)) / 2)
        s = 1.4 * np.sin(2 * np.pi * x)
        glance = np.where(abs(x - 0.36) < 0.2, (1 + np.cos(np.pi * (x - 0.36) / 0.2)) / 2, 0.0)
        c.root += self.k * np.stack([0.009 * side * s, -0.010 * breath - 0.006 * abs(s), 0.004 * s], 1)
        for name, axis, deg in (("pelvis", [0, 1, 0], 0.8 * side * s), ("abs", [1, 0, 0], -1.1 * breath),
                                ("torso", [1, 0, 0], 2.2 * breath), ("head", [1, 0, 0], -1.4 * breath),
                                ("head", [0, 1, 0], 1.2 * side * s + peek * side * glance)):
            k = b.i[name]
            c.rot[:, k] = qmul(c.rot[:, k], turn(axis, deg))
        b.plant(c, feet)
        return self.arms(c, style)

    def change(self, a: Clip, z: Clip, n: int, dip: float = 0.02) -> Clip:
        """From pose ``a`` to pose ``z``: the hips and back lead, the feet
        step one after the other, the arms go from joint to joint with the
        weapon kept pointing ahead."""
        b, i = self.body, self.body.i
        a, z = a.at(0), z.at(0)
        x = np.linspace(0, 1, n)
        lead, late = smooth(x / 0.9), smooth((x - 0.08) / 0.92)
        fa, fz = b.feet(a), b.feet(z)
        c = a.hold(n)
        c.root = a.root + (z.root - a.root) * [0, 1, 0] * lead[:, None]
        c.root[:, 1] -= dip * self.k * np.sin(np.pi * lead)
        slow = {i[k] for k in ("lclavical", "lupperarm", "lelbow", "lhand", "rclavical", "rupperarm", "relbow", "rhand", "head")}
        for k in range(BONES):
            c.rot[:, k] = slerp(a.rot[0, k], z.rot[0, k], late if k in slow else lead)
        feet = {}
        for k, start in (("lfoot", 0.05), ("rfoot", 0.47)):
            u = smooth((x - start) / 0.46)
            p, q = fa[k][0][0] - a.root[0] * FLAT, fz[k][0][0] - z.root[0] * FLAT
            path = p + (q - p) * u[:, None]
            far = float(np.linalg.norm(q - p))
            if far > 0.03:
                path[:, 1] += min(0.10, 0.03 + 0.2 * far) * np.sin(np.pi * u)
            feet[k] = (path + a.root[0] * FLAT, mat(slerp(quat(fa[k][1][0]), quat(fz[k][1][0]), u)))
        b.plant(c, feet)
        return self.lead_weapon(c, a, z)

    def lead_weapon(self, c: Clip, a: Clip, z: Clip, arc: float = 0.05) -> Clip:
        b, i = self.body, self.body.i
        n = c.frames
        e = smooth(np.linspace(0, 1, n))
        (ra, ta), (rz, tz) = b.world(a.at(0)), b.world(z.at(0))
        h, u = i["rhand"], i["rupperarm"]
        d0, d1 = ta[0, h] - ta[0, u], tz[0, h] - tz[0, u]
        _r, t = b.world(c)
        target = t[:, u] + d0 + (d1 - d0) * e[:, None]
        target[:, 0] += arc * self.k * np.sin(np.pi * e)
        b.limb(c, "rupperarm", "relbow", "rhand", target, mat(slerp(quat(ra[0, h]), quat(rz[0, h]), e)))
        return c.tidy()

    def into(self, src: Clip, a: Optional[Clip], z: Optional[Clip]) -> Clip:
        """A move of the unit's own, made to start on pose ``a`` and end on
        pose ``z``. A foot takes up its share only while it is moving."""
        b, i = self.body, self.body.i
        n = src.frames
        x = np.linspace(0, 1, n)
        feet = b.feet(src)
        c = src.copy()
        ws, we = 1 - smooth(x / 0.9), smooth((x - 0.1) / 0.9)
        first, last = src.at(0), src.at(-1)
        a, z = a.at(0) if a is not None else first, z.at(0) if z is not None else last
        c.root[:, 1] += (a.root[0, 1] - first.root[0, 1]) * ws + (z.root[0, 1] - last.root[0, 1]) * we
        arm = {i[k] for k in ("lclavical", "lupperarm", "lelbow", "lhand")}
        for k in range(BONES):
            if k in arm:                         # joint to joint: a short arm snaps when aimed past its shoulder
                c.rot[:, k] = slerp(a.rot[0, k], z.rot[0, k], smooth((x - 0.04) / 0.92))
                continue
            c.rot[:, k] = _pull(src.rot[:, k], a.rot[0, k], z.rot[0, k], ws, we)
        fa, fz = b.feet(a), b.feet(z)
        for k, (p, r) in feet.items():
            go = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
            u = go / go[-1] if go[-1] > 0.14 * self.k else smooth(x)
            d0 = (fa[k][0][0] - a.root[0] * FLAT) - (p[0] - src.root[0] * FLAT)
            d1 = (fz[k][0][0] - z.root[0] * FLAT) - (p[-1] - src.root[-1] * FLAT)
            q = quat(r)
            turned = _pull(q, quat(fa[k][1][0]), quat(fz[k][1][0]), 1 - u, u, left=True)
            feet[k] = (p + d0 * (1 - u)[:, None] + d1 * u[:, None], mat(turned))
        b.plant(c, feet)
        return self.lead_weapon(c, a, z)

    def step(self, pose: Clip, way: Sequence[float], n: int = 15) -> Clip:
        """One shuffling step in place in the ranks, the near foot first."""
        b = self.body
        d = np.array([way[0], 0.0, way[1]]) * self.k
        x = np.linspace(0, 1, n)
        go = smooth(x)
        fa = b.feet(pose)
        c = pose.hold(n)
        c.root += d * go[:, None]
        c.root[:, 1] -= 0.012 * self.k * np.sin(np.pi * x)
        first = max(("lfoot", "rfoot"), key=lambda k: float((fa[k][0][0] - pose.root[0] * FLAT) @ d))
        feet = {}
        for k in ("lfoot", "rfoot"):
            u = smooth((x - (0.02 if k == first else 0.5)) / 0.48)
            p = fa[k][0] + d * u[:, None]
            p[:, 1] += 0.05 * self.k * np.sin(np.pi * u)
            feet[k] = (p, np.repeat(fa[k][1], n, 0))
        lean = turn([d[2], 0, -d[0]], 2.0 * np.sin(np.pi * x))
        r, _t = b.world(c)
        b.set_world(c, "torso", mat(lean) @ r[:, b.i["torso"]])
        b.plant(c, feet)
        return c.tidy()

    def spin(self, pose: Clip, deg: float, n: int) -> Clip:
        """A turn on the spot, the feet stepping round one after the other."""
        b = self.body
        x = np.linspace(0, 1, n)
        y = deg * smooth(x)
        fa = b.feet(pose)
        c = pose.hold(n)
        c.rot[:, b.i["pelvis"]] = qmul(turn([0, 1, 0], y), c.rot[:, b.i["pelvis"]])
        c.root[:, 1] -= 0.012 * self.k * np.sin(np.pi * x) * min(1, abs(deg) / 20)
        middle = pose.root[0] * FLAT
        feet = {}
        for k in ("lfoot", "rfoot"):
            u = smooth((x - (0.05 if (k == "lfoot") == (deg < 0) else 0.45)) / 0.5)
            m = mat(turn([0, 1, 0], deg * u))
            p = middle + np.einsum("nij,j->ni", m, fa[k][0][0] - middle)
            p[:, 1] += 0.055 * self.k * np.sin(np.pi * u)
            feet[k] = (p, m @ fa[k][1][0])
        b.plant(c, feet)
        return c.tidy()

    def stride(self, src: Clip, k: float, n: int) -> Clip:
        """A march at a longer stride, path and feet alike so nothing slides."""
        feet = self.body.feet(src)
        c = src.copy()
        z0 = c.root[0, 2]
        off = c.root[:, 2] - (z0 + (c.root[-1, 2] - z0) * np.linspace(0, 1, c.frames))
        for p in (c.root, feet["lfoot"][0], feet["rfoot"][0]):
            p[:, 2] = z0 + (p[:, 2] - z0) * k
        c.root[:, 2] -= off * (k - 1) * 0.5
        self.body.plant(c, feet)
        return c.length(n)

    def _phase(self, c: Clip) -> float:
        f = self.body.feet(c)
        d = (f["lfoot"][0] - f["rfoot"][0])[:-1, 2]
        return float(np.angle(np.sum((d - d.mean()) * np.exp(-2j * np.pi * np.arange(len(d)) / len(d))))) / 2 / np.pi

    def _run(self, c: Clip, phase) -> Clip:
        """A loop read at any phase, its travel carried from cycle to cycle."""
        whole = np.floor(phase + 1e-9)
        o = c.sample((phase - whole) * (c.frames - 1))
        o.root += whole[:, None] * (c.root[-1] - c.root[0]) * FLAT
        return o

    def join(self, a: Clip, z: Clip) -> Clip:
        """From the start of loop ``a`` to the start of loop ``z``, in step."""
        lag = (1 - (self._phase(z) - self._phase(a)) % 1.0) % 1.0
        run = lag if lag > 0.55 else lag + 1.0
        n = int(round(run * (a.frames + z.frames - 2) / 2)) + 1
        n += (n + 1) % 2
        x = np.linspace(0, 1, n)
        w = smooth(x)
        pa = run * x
        ca, cz = self._run(a, pa), self._run(z, pa - run + np.ceil(run))
        fa, fz = self.body.feet(ca), self.body.feet(cz)
        c = Clip(slerp(ca.rot, cz.rot, np.repeat(w[:, None], BONES, 1)), ca.root * (1 - w[:, None]) + cz.root * w[:, None])
        m = (w[1:] + w[:-1])[:, None] / 2
        path = np.vstack([ca.root[0], ca.root[0] + np.cumsum(np.diff(ca.root, axis=0) * (1 - m) + np.diff(cz.root, axis=0) * m, 0)])
        c.root[:, 0], c.root[:, 2] = path[:, 0], path[:, 2]
        feet = {}
        for k in fa:
            p = (fa[k][0] - ca.root * FLAT) * (1 - w[:, None]) + (fz[k][0] - cz.root * FLAT) * w[:, None]
            feet[k] = (p + c.root * FLAT, mat(slerp(quat(fa[k][1]), quat(fz[k][1]), w)))
        self.body.plant(c, feet)
        return c.tidy()

    # ---- the lot
    def clips(self) -> Dict[str, Clip]:
        """Every clip of the block, by name."""
        s = self.src
        o: Dict[str, Clip] = {}
        o["front_stand"] = self.stand(self.front, 61)
        o["cover_stand"] = self.stand(self.cover, 69, side=-1, peek=2)
        o["roof_stand_b"] = self.stand(self.roof_b, 73, peek=2)
        o["roof_stand_c"] = self.stand(self.roof, 81, side=-1, peek=2)
        march = self.march()
        o["front_advance"] = fa = self.on(march, self.front_march, 0.35)
        o["roof_advance"] = ra = self.on(march, self.roof_march, 0.35)
        jog = self.stride(march, 1.2, int(march.frames * 0.4) * 2 + 1)
        o["roof_jog"] = rj = self.on(jog, self.roof_march, 0.35)
        f, v, b, c = (o[n].at(0) for n in ("front_stand", "cover_stand", "roof_stand_b", "roof_stand_c"))
        rd, sa, cj = self.ready, self.ease, s["combat_jog"]
        for n, a, z, k in (("ready_to_front", rd, f, 25), ("front_to_ready", f, rd, 17),
                           ("ready_to_cover", rd, v, 27), ("cover_to_ready", v, rd, 19),
                           ("ready_to_roof_b", rd, b, 27), ("roof_b_to_ready", b, rd, 21),
                           ("ready_to_roof_c", rd, c, 27), ("roof_c_to_ready", c, rd, 21),
                           ("front_to_roof", f, c, 19), ("roof_to_front", c, f, 21),
                           ("cover_to_roof", v, c, 15), ("roof_to_cover", c, v, 15),
                           ("roof_b_to_c", b, c, 11), ("roof_c_to_b", c, b, 11),
                           ("stand_a_to_roof", sa, c, 27), ("roof_to_stand_a", c, sa, 25)):
            o[n] = self.change(a, z, k)
        go, halt = _odd(s["ready_to_advance"]), _odd(s["advance_to_ready"])
        o["ready_to_advance"] = self.into(go, None, fa)
        o["advance_to_ready"] = self.into(halt, fa, None)
        o["roof_b_to_advance"], o["roof_c_to_advance"] = self.into(go, b, ra), self.into(go, c, ra)
        o["roof_advance_to_stand"] = self.into(halt, ra, c)
        o["roof_stand_to_jog"], o["roof_jog_to_stand"] = self.into(go, c, rj), self.into(halt, rj, c)
        for n, a, z in (("front_advance_to_roof_advance", fa, ra), ("roof_advance_to_front_advance", ra, fa),
                        ("roof_advance_to_jog", ra, rj), ("roof_jog_to_advance", rj, ra),
                        ("roof_jog_to_combat_jog", rj, cj), ("combat_jog_to_roof_jog", cj, rj),
                        ("advance_to_combat_jog", fa, cj), ("combat_jog_to_advance", cj, fa)):
            o[n] = self.lead_weapon(self.join(a, z), a, z) if (cj in (a, z)) else self.join(a, z)
        for w, way in (("forward", (0, 0.44)), ("back", (0, -0.32)), ("left", (-0.5, 0)), ("right", (0.4, 0))):
            for n, p in (("front", f), ("roof_b", b), ("roof_c", c)):
                o[f"{n}_step_{w}"] = self.step(p, way)
        for w, sign in (("cw", 1), ("ccw", -1)):
            o["front_turn_15_" + w] = self.spin(f, 15 * sign, 11)
            o["roof_b_turn_15_" + w] = self.spin(b, 15 * sign, 11)
            o["roof_c_turn_45_" + w] = self.spin(c, 45 * sign, 19)
        return o

    def sides(self, o: Dict[str, Clip]) -> Dict[str, Clip]:
        """The men at the sides, under the roof and behind the front rank, for
        an engine that gives each place its own: every clip as long as the one
        it stands in for, so nobody falls out of step."""
        x: Dict[str, Clip] = {}
        s = self.src
        n = o["cover_stand"].frames
        go, halt = _odd(s["ready_to_advance"]), _odd(s["advance_to_ready"])
        march = self.march()
        stands = {"left": self.stand(self.left, n), "rear": o["roof_stand_b"].length(n)}
        marches = {"left": self.on(march, self.left.but(height=0.86, hips=20), 0.35), "rear": o["roof_advance"],
                   "second": self.on(march, self.cover.but(height=0.86), 0.35)}
        for p, m in marches.items():
            x[p + "_advance"] = m
            x[p + "_set_off"], x[p + "_halt"] = self.into(go, None, m), self.into(halt, m, None)
        for p, st in stands.items():
            x[p + "_stand"] = st
            x[p + "_from_ready"] = self.change(self.ready, st, o["ready_to_cover"].frames)
            x[p + "_to_ready"] = self.change(st, self.ready, o["cover_to_ready"].frames)
        for k in [k for k in x if k.startswith("left_")]:
            x["right_" + k[5:]] = self.mirror(x[k])
        return x

    def mirror(self, c: Clip) -> Clip:
        """The man seen in a looking glass."""
        b = self.body
        pair = []
        for k, n in enumerate(b.low):
            s = n[5:]
            o = "bone_" + {"l": "r", "r": "l"}.get(s[:1], s[:1]) + s[1:]
            pair.append(b.low.index(o) if o in b.low else k)
        m = np.diag([-1.0, 1.0, 1.0])
        r = m @ b.world(c)[0][:, pair] @ m
        out = Clip(c.rot, c.root * [-1, 1, 1])
        for k in range(BONES):
            p = b.parent[k]
            out.rot[:, k] = quat(r[:, k] if p < 0 else np.swapaxes(r[:, p], -1, -2) @ r[:, k])
        return out.tidy()

    # ---- the block
    def spacing(self) -> tuple:
        """How far apart the men stand, side by side and front to back: close
        enough for the shields to lap, and never closer than a man is thick."""
        g = self.gear
        across = min(max(1.03 * g.width, 0.70), 1.10)
        deep = min(max((0.80 if self.tiers == 2 else 0.56) * g.height, 0.45), 0.62)
        return round(across, 2), round(deep, 2)


def _some(points, n: int):
    return points[::max(1, -(-len(points) // n))]


def _odd(c: Clip) -> Clip:
    return c if c.frames % 2 else c.length(c.frames + 1)


def _pull(q, a, z, ws, we, left: bool = False):
    """Turns ``q`` drawn onto ``a`` where ``ws`` is 1 and ``z`` where ``we`` is."""
    one = np.array([0.0, 0.0, 0.0, 1.0])
    if left:                                    # as the world sees it, for a foot
        d0, d1 = qmul(a, qinv(q[0])), qmul(z, qinv(q[-1]))
        return qmul(slerp(one, d1, we), qmul(slerp(one, d0, ws), q))
    d0, d1 = qmul(qinv(q[0]), a), qmul(qinv(q[-1]), z)
    return qmul(q, qmul(slerp(one, d0, ws), slerp(one, d1, we)))


def _least_twist(upper, fore, way):
    """The turn of the upper arm about its own length that bends the elbow
    least, as matrices."""
    m = upper @ np.swapaxes(fore, -1, -2)
    tr = np.trace(m, axis1=-2, axis2=-1)
    along = np.einsum("ni,nij,nj->n", way, m, way)
    skew = (way[:, 0] * (m[:, 1, 2] - m[:, 2, 1]) + way[:, 1] * (m[:, 2, 0] - m[:, 0, 2])
            + way[:, 2] * (m[:, 0, 1] - m[:, 1, 0]))
    return mat(turn(way, np.degrees(np.arctan2(skew, tr - along))))


def crossed(a, b, tri) -> np.ndarray:
    """How many of the triangles each line, from ``a`` to ``b``, goes through."""
    lo, hi = np.minimum(a, b).min(0), np.maximum(a, b).max(0)
    tri = tri[((tri.max(1) >= lo) & (tri.min(1) <= hi)).all(1)]
    p, e, f = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    n = np.cross(e, f)
    out = np.zeros(len(a))
    for i in range(len(a)):
        d, s = b[i] - a[i], a[i] - p
        det = -(n @ d)
        ok = abs(det) > 1e-10
        q = 1 / np.where(ok, det, 1)
        k = np.cross(s, d)
        t, u, v = q * (n * s).sum(1), q * (f * k).sum(1), -q * (e * k).sum(1)
        out[i] = (ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)).sum()
    return out


def clearance(points, triangles, under, least: float = 0.5) -> Optional[float]:
    """How far the surface is above the points straight under it at its
    closest; None when it covers no more than ``least`` of them."""
    a, b, c = (points[triangles[:, k]][None] for k in range(3))
    x, z = under[:, 0, None], under[:, 2, None]
    d = (b[..., 2] - c[..., 2]) * (a[..., 0] - c[..., 0]) + (c[..., 0] - b[..., 0]) * (a[..., 2] - c[..., 2])
    ok = abs(d) > 1e-9
    d = np.where(ok, d, 1)
    p = ((b[..., 2] - c[..., 2]) * (x - c[..., 0]) + (c[..., 0] - b[..., 0]) * (z - c[..., 2])) / d
    q = ((c[..., 2] - a[..., 2]) * (x - c[..., 0]) + (a[..., 0] - c[..., 0]) * (z - c[..., 2])) / d
    ok = ok & (p >= 0) & (q >= 0) & (p + q <= 1)
    if ok.any(1).mean() <= least:
        return None
    y = p * a[..., 1] + q * b[..., 1] + (1 - p - q) * c[..., 1]
    return float((np.where(ok, y, 99.0) - under[:, 1, None]).min())
