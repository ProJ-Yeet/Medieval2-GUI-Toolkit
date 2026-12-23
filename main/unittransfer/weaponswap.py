"""A weapon from one model into another's hands (138).

The new model is the body's own mesh, with every primary weapon part holding
the other model's weapon, and that weapon's art packed into sheet space the
body leaves empty. The body's art is not repacked and not re-encoded for the
sheets nothing is painted on, so each faction keeps its own look.

What the game wants, and what this keeps to:

* **No mesh group is added or taken away.** A part that should not show is one
  flat triangle under a type the game does not fill (``noshield0``).
* **The bone table is the one of the skeleton the model will play** (measured
  2026-12-23: the game reads a bone by its slot, and slot 20 is the weapon on a
  plain skeleton and the bow on a string one). The new entry moves as the
  weapon's model does, so it takes that model's table, and the body's vertices
  find their bones in it by name.
* What a hand holds goes along with the hand: bodies differ by a centimetre in
  SSHIM and by far more in Divide and Conquer, with its dwarves and trolls.

A second weapon, for a new primary that comes with one: the body's own if it
has one; else the weapon it held before, moved into the shield parts; else what
the donor carries. Shields go unless the donor has them too.

The recipe is M2EX Total Mod's (``build_gunmen.py``, MIT); its gunmen were
tried in the game. Different here: the bone table, every LOD and every
faction's sheets, and room that the parts taken off leave behind.
"""
from __future__ import annotations

import re
import shutil
from array import array
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw

from . import armbake, armory, armunit, bowbones, edit, edu, factions, mesh, modeldb, sprites, weaponsounds
from . import i18n as _i18n

#: texels left round a weapon's art, and kept clear of the body's
PAD, CLEAR = 3, 6
#: how far its art may shrink before there is "no room"
SCALES = (1.0, 0.75, 0.6, 0.5)
#: how far apart two bodies' right hands may be, arms out, and be one size:
#: Divide and Conquer's men are within 3 cm, a goblin is 11 cm short, a dwarf
#: 13 and a hobbit 20, a half-troll 25 cm longer and a troll 1.6 m
REACH = 0.1
#: what a hand holds: the bones that go with each hand
HELD = {"r": ("bone_rhand", "bone_weapon01", "bone_weapon"),
        "l": ("bone_lhand", "bone_bowoffset", "bone_bowstring")}
#: the EDU lines that are a unit's weapons, and what a missile unit needs with them
FIRST, SECOND = ("stat_pri", "stat_pri_attr"), ("stat_sec", "stat_sec_attr")
_PLACE = re.compile(r"shields?(active)?\d*$")


class SwapError(ValueError):
    """Why a swap cannot be made, in a sentence."""


def role(kind: str) -> str:
    """What a part is, by its group type."""
    k = (kind or "").lower()
    if k.startswith("primaryactive"):
        return "primary"
    if k.startswith("secondaryactive"):
        return "secondary"
    if k.startswith("shield"):
        return "shield" if _PLACE.match(k) else "slung" if "passive" in k else "strap"
    return ""


def _entry(mod, name: str):
    e = mod.modeldb.by_name().get((name or "").strip().lower())
    if e is None:
        raise SwapError(_i18n.msg("eng.weaponswap.no_entry", "{mod} has no model entry {entry}", mod=mod.name, entry=name or "-"))
    return e


def _lods(mod, e) -> List[mesh.MeshFile]:
    out: Dict[str, mesh.MeshFile] = {}
    for i, (rel, _d) in enumerate(e.lods):
        if rel.lower() not in out:
            out[rel.lower()] = armory._read_entry_mesh(mod, e, i)[0]
    if not out:
        armory._read_entry_mesh(mod, e)                    # says that it names no model file
    return list(out.values())


def weapons(mod, entry: str) -> List[dict]:
    """The weapon parts a model can give away, and what else it could hide."""
    m = _lods(mod, _entry(mod, entry))[0]
    return [{"index": i, "role": role(g.name), "type": g.name, "name": g.texture_group, "triangles": g.triangles}
            for i, g in enumerate(m.groups) if role(g.name) in ("primary", "secondary")]


def parts(mod, entry: str) -> List[str]:
    """The group types of a model that are neither weapon nor shield."""
    m = _lods(mod, _entry(mod, entry))[0]
    return list(dict.fromkeys(g.name for g in m.groups if not role(g.name)))


# ---------------------------------------------------------------------------
# meshes


def _main_bone(m: mesh.MeshFile) -> List[str]:
    """Each vertex's heavier bone, lower case."""
    if not m.weights or not m.bone_ids:
        return [""] * m.vertices
    ids = np.frombuffer(m.bone_ids, "u1").reshape(-1, 4)
    w = np.array(m.weights, "f4").reshape(-1, 2)
    names = [b.lower() for b in m.bones]
    return [names[i] if i < len(names) else "" for i in np.where(w[:, 1] > w[:, 0], ids[:, 1], ids[:, 2]).tolist()]


def _hand(m: mesh.MeshFile, bones: Sequence[str], side: str) -> Optional[np.ndarray]:
    """The middle of a hand: the vertices on its bone, weapons left out."""
    armed = {i for g in m.groups if role(g.name) for i in g.indices}
    at = [i for i, b in enumerate(bones) if b == HELD[side][0] and i not in armed]
    return np.array(m.positions, "f4").reshape(-1, 3)[at].mean(0) if len(at) > 20 else None


def _table(m: mesh.MeshFile) -> List[Tuple[str, int]]:
    """A model's bone table, once: a merged one repeats it from the pelvis on."""
    if not armbake._real_table(m):
        return list(armbake.STANDARD_BONES)
    out: List[Tuple[str, int]] = []
    for name, link in zip(m.bones, m.bone_links):
        if out and name.lower() == out[0][0].lower():
            break
        out.append((name, link))
    return out


def _bones_into(m: mesh.MeshFile, table: Sequence[Tuple[str, int]], ids: bytes) -> bytes:
    """``ids`` of ``m``'s vertices as places in ``table``, found by name."""
    slot: Dict[str, int] = {}
    for i, (n, _l) in enumerate(table):
        slot.setdefault(n.lower(), i)
    pelvis = slot.get("bone_pelvis", 0)
    to = np.full(256, pelvis, "u1")
    for i, b in enumerate(m.bones[:256]):
        to[i] = slot.get(b.lower(), slot.get(bowbones.rigid_slot(b) or "", pelvis))
    a = np.frombuffer(ids, "u1").reshape(-1, 4).copy()
    a[:, 1], a[:, 2] = to[a[:, 1]], to[a[:, 2]]
    return a.tobytes()


@dataclass
class _Lod:
    """One level of detail of the new model, on its way."""
    body: mesh.MeshFile
    donor: mesh.MeshFile
    #: per part of the body: ("own", indices) | ("new", corners) | ("hide", )
    plan: List[tuple] = field(default_factory=list)
    names: List[Tuple[str, str]] = field(default_factory=list)


def _tris(ix) -> List[Tuple[int, int, int]]:
    return [tuple(ix[i:i + 3]) for i in range(0, len(ix), 3)]


def _same_part(m: mesh.MeshFile, first: mesh.MeshFile, index: int) -> mesh.MeshGroup:
    """The part of a lower LOD that is part ``index`` of the first one."""
    want = first.groups[index]
    like = [g for g in m.groups if g.name.lower() == want.name.lower()] or \
           [g for g in m.groups if role(g.name) == role(want.name)]
    named = [g for g in like if g.texture_group.lower() == want.texture_group.lower()]
    if not like:
        raise LookupError
    nth = [g for g in first.groups if g.name.lower() == want.name.lower()].index(want)
    return (named or like[nth:nth + 1] or like)[0]


def _arrange(body: mesh.MeshFile, donor: mesh.MeshFile, gun: mesh.MeshGroup, own2: Optional[mesh.MeshGroup],
             req: dict, shields: bool) -> _Lod:
    """Which part of the body holds what."""
    lod = _Lod(body, donor)
    b_bone, d_bone = _main_bone(body), _main_bone(donor)
    hide = {str(h).lower() for h in req.get("hide") or []}
    roles = [("hide" if g.name.lower() in hide or g.texture_group.lower() in hide else role(g.name)) for g in body.groups]
    if "primary" not in roles:
        raise SwapError(_i18n.msg("eng.weaponswap.no_primary", "the body holds no primary weapon, so there is no part to put the new one in"))
    held = [t for t in _tris(gun.indices) if req.get("carried", True) or not all(d_bone[i] == "bone_pelvis" for i in t)]
    if not held:
        raise SwapError(_i18n.msg("eng.weaponswap.nothing_held", "nothing of that weapon is held in the hand"))
    side = req.get("sidearm") or "auto"
    places = [i for i, r in enumerate(roles) if r == "shield"]
    if places:                                             # one type of shield part: a man draws one of each type
        kind = body.groups[places[0]].name.lower()
        places = [i for i in places if body.groups[i].name.lower() == kind]
    second = [i for i, r in enumerate(roles) if r == "secondary"]
    was = [body.groups[i] for i, r in enumerate(roles) if r == "primary"]
    if side == "auto":
        side = "own" if second else "old" if places and own2 is not None and not shields else "none"
    if side == "donor" and own2 is None:
        raise SwapError(_i18n.msg("eng.weaponswap.no_donor_sidearm", "the weapon's model carries no second weapon"))
    into = second or ([] if shields and side == "auto" else places)
    if side in ("old", "donor") and not into:
        raise SwapError(_i18n.msg("eng.weaponswap.no_place", "the body has no shield or second weapon part to hold a second weapon"))
    n1 = n2 = 0
    for i, g in enumerate(body.groups):
        r, name = roles[i], (g.name, g.texture_group)
        if r == "primary":
            n1 += 1
            step, name = ("new", held), ("primaryactive0", f"weapon_{n1}")
        elif side in ("old", "donor") and i in into:
            step = ("new", _tris(own2.indices)) if side == "donor" else ("own", _tris(was[n2 % len(was)].indices))
            n2 += 1
            name = ("secondaryactive0", f"secondary_{n2}")
        elif r == "secondary" and side == "own":
            # one that also shows the old weapon slung on the back leaves it off
            keep = [t for t in _tris(g.indices) if not all(b_bone[v] in ("bone_torso", "bone_abs", bowbones.SLING) for v in t)]
            step = ("own", keep) if keep else ("hide",)
        elif r in ("hide", "secondary") or (r in ("shield", "slung", "strap") and not shields):
            step = ("hide",)
        else:
            step = ("own", _tris(g.indices))
        if step[0] == "hide":
            name = ("no" + g.name, g.texture_group)
        lod.plan.append(step)
        lod.names.append(name)
    return lod


# ---------------------------------------------------------------------------
# sheets


@dataclass
class _Island:
    """A piece of the weapon's art: a rectangle of its own glued pair (u 0..2)."""
    x0: float
    y0: float
    x1: float
    y1: float
    at: Tuple[int, float, float, float, float] = (0, 0, 0, 0, 0)       # sheet, x, y, w, h in 0..1


def _shift(uvs) -> Tuple[float, float]:
    """What brings a triangle into the first pair: the sheets repeat."""
    return 2.0 * np.floor(sum(u for u, _v in uvs) / 6.0), float(np.floor(sum(v for _u, v in uvs) / 3.0))


def _islands(lods: Sequence[_Lod], size: Tuple[int, int]) -> Tuple[List[_Island], Dict[tuple, int]]:
    """The art every LOD's new parts need, merged where it touches, and which
    piece each corner ``(lod, vertex, shift)`` is on."""
    w, h = size                                            # one sheet of the weapon's
    parent: Dict[tuple, tuple] = {}

    def find(k):
        while parent.setdefault(k, k) != k:
            parent[k] = k = parent[parent[k]]
        return k

    where: Dict[tuple, Tuple[float, float]] = {}
    for n, lod in enumerate(lods):
        uv = lod.donor.uvs
        for step in lod.plan:
            for t in (step[1] if step[0] == "new" else ()):
                s = _shift([(uv[i * 2], uv[i * 2 + 1]) for i in t])
                keys = [(n, i, s) for i in t]
                for k, i in zip(keys, t):
                    where[k] = ((uv[i * 2] - s[0]) * w, (uv[i * 2 + 1] - s[1]) * h)
                    parent[find(k)] = find(keys[0])
    boxes: Dict[tuple, list] = {}
    for k, (x, y) in where.items():
        b = boxes.setdefault(find(k), [x, y, x, y, []])
        b[:4] = [min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)]
        b[4].append(k)
    todo, done = list(boxes.values()), []
    while todo:
        b = todo.pop()
        hit = next((c for c in todo if not (c[0] > b[2] + 2 or c[2] < b[0] - 2 or c[1] > b[3] + 2 or c[3] < b[1] - 2)), None)
        if hit is None:
            done.append(b)
            continue
        todo.remove(hit)
        todo += done                                       # a bigger box may reach one that was clear
        done = []
        todo.append([min(b[0], hit[0]), min(b[1], hit[1]), max(b[2], hit[2]), max(b[3], hit[3]), b[4] + hit[4]])
    done.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    isl = [_Island(np.floor(b[0]) - PAD, np.floor(b[1]) - PAD, np.ceil(b[2]) + PAD, np.ceil(b[3]) + PAD) for b in done]
    return isl, {k: n for n, b in enumerate(done) for k in b[4]}


def _taken(lods: Sequence[_Lod], half: int, size: Tuple[int, int]) -> np.ndarray:
    """The texels of one sheet that what is left of the body is painted from."""
    w, h = size
    im = Image.new("L", size, 0)
    draw = ImageDraw.Draw(im)
    for lod in lods:
        uv = lod.body.uvs
        for step in lod.plan:
            for t in (step[1] if step[0] == "own" else ()):
                pts = [(uv[i * 2], uv[i * 2 + 1]) for i in t]
                su, sv = _shift(pts)
                pts = [(u - su - half, v - sv) for u, v in pts]
                lo_u, hi_u = min(p[0] for p in pts), max(p[0] for p in pts)
                lo_v, hi_v = min(p[1] for p in pts), max(p[1] for p in pts)
                for du in (-2, 0, 2):                      # art over an edge comes back in on the other side
                    for dv in (-1, 0, 1):
                        if hi_u + du >= 0 and lo_u + du <= 1 and hi_v + dv >= 0 and lo_v + dv <= 1:
                            draw.polygon([((u + du) * w, (v + dv) * h) for u, v in pts], fill=255, outline=255)
    return armbake.grow(np.asarray(im) > 0, CLEAR)


def _room(taken: np.ndarray, w: int, h: int) -> Optional[Tuple[int, int]]:
    """The first free ``w`` x ``h`` rectangle from the bottom right, or None."""
    H, W = taken.shape
    if w > W or h > H:
        return None
    s = np.zeros((H + 1, W + 1), "i4")
    s[1:, 1:] = taken.cumsum(0, dtype="i4").cumsum(1, dtype="i4")
    free = (s[h:, w:] - s[:-h, w:] - s[h:, :-w] + s[:-h, :-w]) == 0
    at = np.flatnonzero(free)
    return None if not len(at) else (int(at[-1] % free.shape[1]), int(at[-1] // free.shape[1]))


def _place(isl: List[_Island], lods: Sequence[_Lod], sizes: Dict[int, Tuple[int, int]]) -> float:
    """Gives every piece its place, the attachment sheet first; the smallest
    scale one was put in at."""
    taken = {half: _taken(lods, half, size) for half, size in sizes.items()}
    least = 1.0
    for b in isl:
        for s in SCALES:
            w, h = int(np.ceil((b.x1 - b.x0) * s)), int(np.ceil((b.y1 - b.y0) * s))
            hit = next(((half, got) for half in sorted(sizes, reverse=True) for got in [_room(taken[half], w, h)] if got), None)
            if hit:
                break
        else:
            raise SwapError(_i18n.msg("eng.weaponswap.no_room", "the body's sheets have no free space for the weapon's art ({w} x {h} texels, even at half size)",
                                      w=int(b.x1 - b.x0), h=int(b.y1 - b.y0)))
        half, (x, y) = hit
        W, H = sizes[half]
        taken[half][y:y + h, x:x + w] = True
        b.at = (half, x / W, y / H, w / W, h / H)
        least = min(least, s)
    return least


def _resized(px: np.ndarray, w: int, h: int) -> np.ndarray:
    """Resized channel by channel: an RGBA resize would weigh colour by alpha,
    which in a normal map is a direction."""
    if px.shape[1] == w and px.shape[0] == h:
        return px
    bands = [Image.fromarray(px[..., c]).resize((w, h), Image.LANCZOS) for c in range(4)]
    return np.stack([np.asarray(b) for b in bands], axis=2)


def _paint(sheet: np.ndarray, half: int, isl: Sequence[_Island], art: np.ndarray, unit: Tuple[int, int]) -> np.ndarray:
    """``sheet`` with the pieces of ``art`` (the weapon's glued pair) that go on it.
    ``unit`` is the size of one sheet the islands were measured in."""
    out, (H, W) = sheet.copy(), sheet.shape[:2]
    fx, fy = art.shape[1] / 2 / unit[0], art.shape[0] / unit[1]
    for b in isl:
        if b.at[0] != half:
            continue
        _h, x, y, w, h = b.at
        cut = armbake._crop_wrapped(art, round(b.x0 * fx), round(b.y0 * fy), max(1, round((b.x1 - b.x0) * fx)),
                                    max(1, round((b.y1 - b.y0) * fy)))
        x0, y0 = round(x * W), round(y * H)
        cut = _resized(cut, max(1, min(W - x0, round(w * W))), max(1, min(H - y0, round(h * H))))
        out[y0:y0 + cut.shape[0], x0:x0 + cut.shape[1]] = cut
    return out


def _image(mod, rel: str) -> Optional[np.ndarray]:
    if not rel or rel == "0":
        return None
    p = factions.read_path(mod, rel)
    if p is None:
        return None
    try:
        return np.asarray(armbake.default_image_of(str(p)))
    except (OSError, ValueError):
        return None


def _pair(mod, e, faction: str, attr: str) -> Optional[np.ndarray]:
    """A model's main and attachment sheet side by side, for one faction."""
    def of(rows):
        t = next((t for t in rows if t.faction == faction), rows[0] if rows else None)
        return _image(mod, getattr(t, attr)) if t else None
    main, att = of(e.main_textures), of(e.attach_textures)
    if main is None and att is None:
        return None
    if main is None:
        main = np.zeros_like(att)
    if att is not None and att.shape[0] > main.shape[0]:   # glued at the finer one's size: most weapons are on it
        main = _resized(main, att.shape[1], att.shape[0])
    return armbake._glue(main, att)


# ---------------------------------------------------------------------------
# the model


def _write_lod(lod: _Lod, n: int, isl: Sequence[_Island], on: Dict[tuple, int], unit: Tuple[int, int],
               table: Sequence[Tuple[str, int]]) -> bytes:
    body, donor = lod.body, lod.donor
    out = mesh.MeshFile(source="weaponswap", format="mesh", lod_name=body.lod_name or "characterlod0")
    out.bones, out.bone_links = [b for b, _l in table], [l for _b, l in table]
    for name in ("positions", "normals", "uvs", "weights"):
        getattr(out, name).extend(getattr(body, name))
    ids = bytearray(_bones_into(body, table, body.bone_ids))
    d_ids = _bones_into(donor, table, donor.bone_ids)
    b_bone, d_bone = _main_bone(body), _main_bone(donor)
    move = {}
    for side, bones in HELD.items():
        there, here = _hand(body, b_bone, side), _hand(donor, d_bone, side)
        if there is not None and here is not None:
            move.update({b: there - here for b in bones})
    at: Dict[tuple, int] = {}

    def corner(i: int, s) -> int:
        k = (n, i, s)
        if k not in at:
            at[k] = out.vertices
            b = isl[on[k]]
            half, x, y, w, h = b.at
            px = ((donor.uvs[i * 2] - s[0]) * unit[0] - b.x0) / (b.x1 - b.x0)
            py = ((donor.uvs[i * 2 + 1] - s[1]) * unit[1] - b.y0) / (b.y1 - b.y0)
            out.positions.extend(float(v) for v in np.array(donor.positions[i * 3:i * 3 + 3]) + move.get(d_bone[i], 0.0))
            out.normals.extend(donor.normals[i * 3:i * 3 + 3])
            out.uvs.extend((float(half + x + px * w), float(y + py * h)))
            out.weights.extend(donor.weights[i * 2:i * 2 + 2])
            ids.extend(d_ids[i * 4:i * 4 + 4])
        return at[k]

    for g, step, (kind, name) in zip(body.groups, lod.plan, lod.names):
        if step[0] == "hide":
            v = g.indices[0] if g.indices else 0
            ix = array("H", (v, v, v))
        elif step[0] == "own":
            ix = array("H", (i for t in step[1] for i in t))
        else:
            ix = array("H")
            for t in step[1]:
                s = _shift([(donor.uvs[i * 2], donor.uvs[i * 2 + 1]) for i in t])
                spots = [corner(i, s) for i in t]
                if out.vertices > 0xFFFF + 1:
                    raise SwapError(_i18n.msg("eng.weaponswap.too_many", "the model would have more than the 65,536 vertices a .mesh can hold"))
                ix.extend(spots)
        out.groups.append(mesh.MeshGroup(kind, name, ix, g.flag, byte=g.byte))
    out.bone_ids = bytes(ids)
    return mesh.write_mesh(out)


_NAME = re.compile(r"[a-z0-9_][a-z0-9_\-]*$")


def build(mod, req: dict, mod_of: Callable, look: bool = False) -> dict:
    """Makes the model's files in the Armory's own folder; writes no mod.
    ``look`` makes only what the viewer needs, in a second or two: the first
    LOD and one faction's sheets (``skin``), uncompressed.

    ``req``: ``entry`` (the body), ``from_mod`` and ``from_entry`` (whose
    weapon), ``weapon`` (the part's index, else its first primary), ``name``
    (the new entry), ``sidearm`` (auto, own, old, donor, none), ``carried``
    (keep what the part also hangs at the hip), ``shields`` (auto, keep, hide),
    ``moves`` (the entry it moves as, else ``from_entry``: a unit's soldier
    line animates the man, whatever its armour models look like),
    ``hide`` (more types or parts), ``faction`` (the weapon's skin), ``folder``
    (under ``data/``)."""
    name = str(req.get("name") or "").strip().lower()
    if look:
        name = re.sub(r"[^a-z0-9_\-]", "_", str(req.get("entry") or "look").lower())
    elif not _NAME.match(name):
        raise SwapError(_i18n.msg("eng.weaponswap.bad_name", "give the new model a name of letters, digits, - and _"))
    if not look and name in mod.modeldb.by_name():
        raise SwapError(_i18n.msg("eng.weaponswap.name_taken", "{mod} already has a model entry {entry}", mod=mod.name, entry=name))
    home = mod_of(req["from_mod"]) if req.get("from_mod") else mod
    e, d = _entry(mod, req.get("entry") or ""), _entry(home, req.get("from_entry") or "")
    moves = _entry(home, req["moves"]).animations if req.get("moves") else d.animations
    have = {s.lower() for s in mod.modeldb.all_skeletons()}
    lost = [s for a in moves for s in a.skeletons() if s.lower() not in have] if home is not mod else []
    if lost:
        raise SwapError(_i18n.msg("eng.weaponswap.no_skeleton", "{mod} has no model that moves by {skeletons}. Bring a unit that uses it over with Unit Transfer first.",
                                  mod=mod.name, skeletons=", ".join(dict.fromkeys(lost))))
    bodies, donors = _lods(mod, e), _lods(home, d)
    first = donors[0]
    want = req.get("weapon")
    want = next((i for i, g in enumerate(first.groups) if role(g.name) == "primary"), -1) if want in (None, "") else int(want)
    if not 0 <= want < len(first.groups) or role(first.groups[want].name) not in ("primary", "secondary"):
        raise SwapError(_i18n.msg("eng.weaponswap.no_weapon", "{entry} has no such weapon part", entry=d.name))
    spare = next((i for i, g in enumerate(first.groups) if role(g.name) == "secondary" and i != want), None)
    shields = {"keep": True, "hide": False}.get(req.get("shields") or "auto",
                                                any(role(g.name) == "shield" for g in first.groups))
    lods: List[_Lod] = []
    for i, body in enumerate(bodies[:1] if look else bodies):
        dn = donors[min(i, len(donors) - 1)]
        try:
            gun, own2 = _same_part(dn, first, want), None if spare is None else _same_part(dn, first, spare)
        except LookupError:
            dn, gun, own2 = first, first.groups[want], None if spare is None else first.groups[spare]
        lods.append(_arrange(body, dn, gun, own2, req, shields))

    # the weapon's art, and the sheets it could go on
    faction = str(req.get("faction") or "").lower()
    art = _pair(home, d, faction, "texture")
    if art is None:
        raise SwapError(_i18n.msg("eng.weaponswap.no_art", "the sheets of {entry} cannot be read", entry=d.name))
    bumps = _pair(home, d, faction, "normal")
    if bumps is None:                                      # flat: straight out of the surface
        bumps = np.full((8, 16, 4), (128, 128, 255, 128), "u1")
    unit = (art.shape[1] // 2, art.shape[0])
    rows = {0: e.main_textures, 1: e.attach_textures}
    seen: Dict[Tuple[str, str], np.ndarray] = {}
    sizes: Dict[int, Tuple[int, int]] = {}
    for half, group in rows.items():
        for t in group:
            key = ("texture", t.texture.lower())
            if key not in seen:
                seen[key] = _image(mod, t.texture)
            if seen[key] is not None and half not in sizes:
                sizes[half] = (seen[key].shape[1], seen[key].shape[0])
    if not sizes:
        raise SwapError(_i18n.msg("eng.weaponswap.no_art", "the sheets of {entry} cannot be read", entry=e.name))
    isl, on = _islands(lods, unit)
    scale = _place(isl, lods, sizes)
    used = sorted({b.at[0] for b in isl})

    folder = str(req.get("folder") or "").strip().replace("\\", "/").strip("/") or f"unit_models/_units/armory/{name}"
    if ".." in folder.split("/") or ":" in folder:
        raise SwapError(_i18n.msg("eng.armunit.outside_data", "choose a folder inside this mod's data folder"))
    out = armory.ARMORY_DIR / ("swap_look" if look else "swap") / name
    shutil.rmtree(out, ignore_errors=True)
    (out / "textures").mkdir(parents=True)
    said = {"name": name, "sheets": ["attach" if h else "main" for h in used], "scale": scale, "warnings": [],
            "sidearm": any(k == "secondaryactive0" and s[0] != "hide" for k, s in
                           ((nm[0], st) for nm, st in zip(lods[0].names, lods[0].plan))),
            "old_first": any(s[0] == "own" and nm[1].startswith("secondary_") for nm, s in zip(lods[0].names, lods[0].plan))}
    if scale < 1:
        said["warnings"].append(_i18n.msg("eng.weaponswap.shrunk", "little free space on the sheets: part of the weapon's art went in at {n}% size", n=int(scale * 100)))
    here, there = (_hand(m, _main_bone(m), "r") for m in (bodies[0], first))
    if here is not None and there is not None and abs(here[0] - there[0]) > REACH:
        said["warnings"].append(_i18n.msg("eng.weaponswap.other_size", "{donor} is built for a body of another size than {entry}: he will move as that body does and be pulled out of shape. Take the weapon from someone his own size",
                                          donor=d.name, entry=e.name))
    if look:
        return dict(said, **_look(e, moves, lods[0], str(req.get("skin") or "").lower(), out, name, seen,
                                  lambda img, half: _paint(img, half, isl, art, unit), _write_lod(lods[0], 0, isl, on, unit, _table(first))))
    files: Dict[str, str] = {}
    names: List[str] = []
    for i, lod in enumerate(lods):
        # it plays the donor's skeleton, so it carries that model's table
        fname = f"{name}_lod{i}.mesh"
        (out / fname).write_bytes(_write_lod(lod, i, isl, on, unit, _table(first)))
        files[f"{folder}/{fname}"] = str(out / fname)
        names.append(f"{folder}/{fname}")
    by_rel = {rel.lower(): i for i, rel in enumerate(dict.fromkeys(r.lower() for r, _d in e.lods))}
    lod_rows = [(names[by_rel[rel.lower()]], dist) for rel, dist in e.lods]

    # one new file for each sheet painted on, named after the first to wear it
    jobs: Dict[Tuple[int, str, str], Tuple[str, np.ndarray]] = {}
    skipped: List[str] = []
    new_rows: Dict[int, List[modeldb.Texture]] = {}
    for half, group in rows.items():
        new_rows[half] = []
        for t in group:
            got = {}
            for attr in ("texture", "normal"):
                rel = getattr(t, attr)
                key = (half, attr, rel.lower())
                if half not in used or not rel or rel == "0":
                    got[attr] = rel
                    continue
                if key not in jobs:
                    img = seen[("texture", rel.lower())] if attr == "texture" else _image(mod, rel)
                    if img is None:
                        skipped.append(rel)
                        got[attr] = rel
                        continue
                    many = len({getattr(x, attr).lower() for x in group}) > 1
                    stem = name + ("_attach" if half else "") + ("_normal" if attr == "normal" else "") + (f"_{t.faction}" if many else "")
                    jobs[key] = (f"{folder}/textures/{stem}.texture", img)
                got[attr] = jobs[key][0]
            new_rows[half].append(modeldb.Texture(t.faction, got["texture"], got["normal"], t.sprite))

    def write(item):
        (half, attr, _rel), (rel, img) = item
        px = _paint(img, half, isl, art if attr == "texture" else bumps, unit)
        dst = out / "textures" / Path(rel).name
        dst.write_bytes(sprites.dds_to_texture(armbake.dds_with_mipmaps(Image.fromarray(px, "RGBA"), normal=attr == "normal")))
        return rel, str(dst)
    with ThreadPoolExecutor(4) as ex:
        files.update(ex.map(write, jobs.items()))

    new = modeldb.ModelEntry(name, e.scale, lod_rows, new_rows[0], new_rows[1], moves, e.torch_index, e.torch)
    warnings = said["warnings"]
    if skipped:
        warnings.append(_i18n.msg("eng.weaponswap.sheet_missing", "{files}: not found, so the factions that wear it see the weapon in the wrong colours",
                                  files=", ".join(dict.fromkeys(skipped))))
    return dict(said, mesh=str(out / f"{name}_lod0.mesh"), files=files, entry_text=modeldb.entry_text(new),
                vertices=mesh.read_mesh(out / f"{name}_lod0.mesh").vertices)


def _look(e, moves, lod: _Lod, skin: str, out: Path, name: str, seen: Dict[tuple, np.ndarray], paint: Callable, data: bytes) -> dict:
    """The model as a folder the viewer opens (:mod:`meshfolder`): one mesh,
    one skin and the entry that names its skeletons."""
    (out / f"{name}.mesh").write_bytes(data)
    rows = []
    for half, group in ((0, e.main_textures), (1, e.attach_textures)):
        t = next((t for t in group if t.faction == skin), group[0] if group else None)
        img = seen.get(("texture", t.texture.lower())) if t else None
        if img is None:
            rows.append([])
            continue
        rel = f"textures/{name}{'_attach' if half else ''}.tga"
        Image.fromarray(paint(img, half), "RGBA").save(out / rel)
        rows.append([modeldb.Texture(t.faction, rel, t.normal, t.sprite)])
    row = modeldb.ModelEntry(name, e.scale, [(f"{name}.mesh", 6400)], rows[0], rows[1], moves, e.torch_index, e.torch)
    (out / f"{name}_bmdb.txt").write_text(modeldb.entry_text(row), encoding=modeldb.ENCODING)
    return {"folder": str(out), "mesh": f"{name}.mesh", "vertices": mesh.read_mesh(out / f"{name}.mesh").vertices}


#: the last model made in full, so that writing it does not make it again
_MADE: Dict[str, tuple] = {}
_SHAPE = ("entry", "from_mod", "from_entry", "moves", "weapon", "name", "sidearm", "carried", "shields", "hide", "faction", "folder")


def _build_once(mod, req: dict, mod_of: Callable) -> dict:
    home = mod_of(req["from_mod"]) if req.get("from_mod") else mod
    key = [req.get(k) for k in _SHAPE]
    hit = _MADE.get("last")
    if hit and hit[0] is mod and hit[1] is home and hit[2] == key and all(Path(p).is_file() for p in hit[3]["files"].values()):
        return hit[3]
    made = build(mod, req, mod_of)
    _MADE["last"] = (mod, home, key, made)
    return made


# ---------------------------------------------------------------------------
# into the mod


def carriers(mod, entry: str) -> List[str]:
    """The units whose soldiers are ``entry``: whose numbers go with its weapon."""
    low = entry.lower()
    return [u.type for u in mod.edu.units if low in [m.lower() for m in [u.soldier_model, *u.upgrade_models] if m]]


def _fields(unit, like, old_first: bool, sidearm: bool) -> Dict[str, str]:
    """The weapon lines of ``like`` for ``unit``. Its sword, when it keeps the
    one it had, keeps its own numbers."""
    mine, theirs = dict(edu.block_fields(unit.raw)), dict(edu.block_fields(like.raw))
    out = {k: theirs[k] for k in FIRST + ("class",) if k in theirs}
    source, take = (mine, FIRST) if old_first else (mine, SECOND) if mine.get("stat_sec", "0").split(",")[0].strip() not in ("", "0") \
        else (theirs, SECOND)
    if sidearm:
        out.update({to: source[k] for to, k in zip(SECOND, take) if k in source})
    return out


def plan(mod, req: dict, mod_of: Callable) -> dict:
    """The install as ``armunit`` plans one: ``choice`` (skip, add, new),
    ``unit``, ``new_type``, ``new_name``; ``stats`` takes the weapon lines of
    ``like`` (else the first unit wearing the weapon's model)."""
    made = _build_once(mod, req, mod_of)
    home = mod_of(req["from_mod"]) if req.get("from_mod") else mod
    inst = {"choice": req.get("choice") or "skip", "name": made["name"], "clone_from": req["entry"].strip().lower(),
            "raw_entry": made["entry_text"], "files": made["files"], "unit": req.get("unit") or "",
            "new_type": req.get("new_type") or "", "new_name": req.get("new_name") or ""}
    warnings = list(made["warnings"])
    like = req.get("like") or next(iter(carriers(home, req["from_entry"])), "")
    unit = mod.edu.by_type().get(inst["unit"])
    donor = home.edu.by_type().get(like)
    if unit is not None and req.get("stats") and donor is not None:
        inst["fields"] = _fields(unit, donor, made["old_first"], made["sidearm"])
        shot = (donor.stat_pri[2:3] or ["no"])[0]
        if home is not mod and shot != "no" and mod.projectile_def(shot) is None:
            raise SwapError(_i18n.msg("eng.weaponswap.no_shot", "{mod} has no projectile {name}, which {unit} fires", mod=mod.name, name=shot, unit=like))
    if unit is not None and unit.armour_ug_models:         # what a man looks like at each armour level
        looks = len({m.lower() for m in unit.armour_ug_models})
        inst.setdefault("fields", {})["armour_ug_models"] = ", ".join([made["name"]] * len(unit.armour_ug_models))
        if looks > 1:
            warnings.append(_i18n.msg("eng.weaponswap.one_look", "{unit} has {n} looks for its armour levels; all of them become this model", unit=unit.type, n=looks))
    if inst["choice"] != "skip" and unit is not None:
        why = _misfit(mod, unit, modeldb.parse_entry_text(made["entry_text"]), inst.get("fields") or {})
        if why:
            raise SwapError(why)
    planned = armunit.plan_install(mod, inst)
    planned["made"], planned["inst"], planned["warnings"] = made, inst, warnings
    return planned


def _misfit(mod, unit, e, fields: Dict[str, str]) -> str:
    """:func:`edit.skeleton_misfit` for the entry and the numbers to come."""
    from types import SimpleNamespace
    block = unit.raw
    for k, v in fields.items():
        block = edu.set_field(block, k, v)
    would = edu.parse_text(block).units[0]
    entries = dict(mod.modeldb.by_name())
    entries[e.name] = e
    stand = SimpleNamespace(modeldb=SimpleNamespace(by_name=lambda: entries), edu=mod.edu)
    return edit.skeleton_misfit(stand, would, e.name)


def payload(planned: dict) -> dict:
    out = armunit.payload(planned)
    made = planned["made"]
    out["warnings"] = planned["warnings"]
    out["made"] = {k: made[k] for k in ("name", "mesh", "sheets", "scale", "vertices")}
    return out


def apply(mod_of: Callable, mod_name: str, req: dict, invalidate: Callable) -> dict:
    """The install as one Log entry: the model, the unit, the weapon's sound."""
    from . import luaapi, transfer
    mod = mod_of(mod_name)
    planned = plan(mod, req, mod_of)
    records: List[dict] = []
    try:
        done = armunit.apply_install(mod_of, mod_name, planned["inst"], invalidate)
        records += done["records"]
        unit = done.get("new_type") or planned["inst"]["unit"]
        if planned["inst"]["choice"] != "skip" and req.get("sounds", True):
            mod = mod_of(mod_name)
            rec = weaponsounds.apply(mod, mod.edu.by_type()[unit])
            records += [rec] if rec else []
    except Exception:
        for rec in reversed(records):
            transfer.undo(rec["id"])
        invalidate(mod_name)
        raise
    mod = mod_of(mod_name)
    said = [f"weapon of {req['from_entry']} on {req['entry']}: {planned['made']['name']}"]
    said += [f"  {ln}" for st in payload(planned)["steps"] for ln in st["lines"]]
    rec = luaapi._fold(mod, records, "", [], planned["warnings"], head={
        "mode": "edit", "action": "weapon swap", "options": {}, "summary": "\n".join(said)})
    invalidate(mod_name)
    return {"id": rec["id"], "entry": planned["made"]["name"], "unit": unit}
