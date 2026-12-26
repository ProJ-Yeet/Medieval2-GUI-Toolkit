"""A Medieval II unit into a Rome: Total War mod (phase Rome 5).

The way back of :mod:`unittransfer.romeport`, built the same: the unit is made into a small
Rome mod in the toolkit's cache and the ordinary transfer takes it from there, so names that
clash, the faction map, backups and Undo are the transfer's own.

Rome holds less, so this is where the choices are:

* **one body for every man.** A Medieval II model carries several heads, helmets and shields
  and deals them out; Rome's draws one man. One of each part is taken, and which is the
  user's (``picks["look"]``, counted from 0);
* **one bone a vertex** (:func:`_scene`): the bone with the greater share. Rome's own exporter
  did the same but at the shoulders, and there it is done here too: the skin that a torso and
  an upper arm share keeps both (``.cas`` chunk 3);
* **one sheet a man.** The figure's and the attachments' are put side by side into one, as
  Medieval II itself reads them, twice as wide as high;
* **his movements** are a soldier's of the destination, offered and scored as the port the
  other way does (:func:`unittransfer.romeport._moves`), or on foot his own, in a mod with
  animation packs of its own (:mod:`unittransfer.animcross`). With those he holds his things
  as he did at home;
* **his weapons** hang from the hands as Rome's do. A sword, a spear and a bow lie in the
  T-pose where Rome's do; a javelin is turned over, and a shield is taken off the forearm and
  put into the fist as a man of the destination holds his (:func:`_grip`);
* **no armour levels, no normal map, no far sprites**: said in :attr:`Port.left`.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import threading
from array import array
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import animcross, animpack, armbake, cas, config, edu, factions, localization, mesh, modeldb, modeltext, rome, romeport, sprites, vocab
from . import i18n as _i18n
from .mod import Mod, ModDataError
from .romeport import Port, _stamp, _weapon, _write

#: Part of the cache's key: a change to what is written makes every unit anew.
VERSION = 4
#: the widest sheet written: Medieval II's own two of 1024 side by side
WIDEST = 2048
#: Rome's pictures, in its own sizes
CARD, INFO = (48, 64), (160, 210)

#: Medieval II's bones on Rome's: what Rome has not got goes to the bone it hangs from.
_BONE = {"bone_rclavical": "bone_torso", "bone_lclavical": "bone_torso", "bone_jaw": "bone_head", "bone_eyebrow": "bone_head",
         "bone_weapon01": "bone_rhand", "bone_weapon": "bone_rhand", "bone_weapon02": "bone_rhand", "bone_weapon03": "bone_rhand",
         "bone_bowoffset": "bone_lhand", "bone_bowstring": "bone_lhand", "bone_sling": "bone_rhand",
         "bone_shield": "bone_lelbow"}
#: the two bones a shoulder's skin is shared by, in Rome's soldiers too
_SHOULDER = (("bone_rupperarm", "bone_torso"), ("bone_lupperarm", "bone_torso"))
_ACTIVE = (("primaryactive", "primary weapon"), ("secondaryactive", "secondary weapon"), ("shield", "shield"))

#: ``stat_pri``'s two words that Medieval II says otherwise
_TECH = {"melee_blade": "blade", "melee_simple": "simple", "missile_mechanical": "archery", "missile_gunpowder": "archery",
         "artillery_mechanical": "siege", "artillery_gunpowder": "siege"}
_SHOT = {"bolt": ("crossbow", "arrow"), "gun": ("bullet", "stone")}


# ---------------------------------------------------------------------------
# the model

def looks(m: mesh.MeshFile) -> int:
    """How many different men a model can deal out: the most kinds any one part has."""
    count: Dict[str, int] = {}
    for g in m.groups:
        count[g.name.lower()] = count.get(g.name.lower(), 0) + 1
    return max(count.values(), default=1)


def _one_man(m: mesh.MeshFile, look: int) -> List[mesh.MeshGroup]:
    """One group of every part, the ``look``-th where there are that many."""
    of: Dict[str, List[mesh.MeshGroup]] = {}
    for g in m.groups:
        # a weapon while another is in hand: Rome shows none
        if g.indices and "passive" not in g.name.lower():
            of.setdefault(g.name.lower(), []).append(g)
    return [gs[look % len(gs)] for gs in of.values()]


#: what :func:`_pattern` found, a mod's data folder, a skeleton and a part
_PATTERNS: Dict[Tuple[str, str, str], tuple] = {}


def _pattern(dest: Mod, skeleton: str, part: str) -> Tuple[Optional[cas.CasScene], Optional[cas.CasObject]]:
    """A model of the destination's that moves by ``skeleton``, one with that part when there
    is one: his bones are the ones to write, and how he holds the part is how to hold it."""
    key = (str(dest.data).lower(), skeleton.lower(), part)
    if key not in _PATTERNS:
        _PATTERNS[key] = _find_pattern(dest, skeleton, part)
    return _PATTERNS[key]


def _find_pattern(dest: Mod, skeleton: str, part: str) -> tuple:
    best = None
    for wanted in (True, False):
        for e in dest.modeldb.entries:
            if any((a.primary_skeleton or "").lower() == skeleton.lower() for a in e.animations) or not wanted:
                src = factions.read_path(dest, e.lods[0][0]) if e.lods else None
                try:
                    scene = cas.read_cas(src) if src is not None else None
                except cas.CasError:
                    continue
                if scene is None or "bone_rhand" not in [n.lower() for n in scene.nodes]:
                    continue
                held = next((o for o in scene.objects if o.name.strip().lower() == part and o.kind == cas.STATIC_MESHES), None) if part else None
                if held is not None or (not part and wanted):
                    return scene, held
                best = best or scene
    return best, None


def _box(p: np.ndarray) -> np.ndarray:
    return (p.min(axis=0) + p.max(axis=0)) / 2


def _grip(dest: Mod, skeleton: str, at: np.ndarray) -> Tuple[np.ndarray, np.ndarray, str]:
    """How a shield strapped to a Medieval II forearm is turned and where it goes to be held
    as the destination's men hold theirs: a turn, the place of its middle, the bone it hangs
    from. ``at`` are its vertices.

    :func:`unittransfer.romeport._hold` the other way: which way a Rome man's shield faces
    and which way it is up are read off one of them as he stands ready."""
    scene, held = _pattern(dest, skeleton, "shield")
    if held is None:
        return np.eye(3), _box(at), "bone_Lelbow"
    node = cas.hung_from(held)
    p = np.array(held.positions).reshape(-1, 3) + np.array(cas.bind_world(scene)[node])
    turned = romeport._stance(dest, skeleton, scene.nodes[node].lower())
    face = np.linalg.svd(p - p.mean(axis=0))[2][2]
    face = face if (turned @ face)[2] > 0 else -face
    up = turned[1] - face * float(turned[1] @ face)
    up /= np.linalg.norm(up)
    return np.array([np.cross(face, up), face, up]).T, _box(p), scene.nodes[node]


def _rest(mod: Mod, skeleton: str) -> Dict[str, np.ndarray]:
    """Where a skeleton's bones are in its T-pose, by name; empty when no pack has it."""
    packs, _whose = animpack.packs_for(mod.data)
    sk = packs.skeleton(skeleton) if packs is not None and skeleton else None
    table = sk.bone_table() if sk is not None else []
    return {n.lower(): np.array(w) for (n, _p, _v), w in zip(table, rome._world(table))}


def _scene(dest: Mod, skeleton: str, m: mesh.MeshFile, look: int, thrown: bool, rest: Dict[str, np.ndarray], keeps: bool) -> cas.CasScene:
    """A Medieval II model as one Rome man on that skeleton's bones. ``rest`` is where the
    bones of the skeleton it was made for are: a dwarf's are not where a man's are. A man who
    ``keeps`` his own animations keeps his shield on his forearm."""
    base, _held = _pattern(dest, skeleton, "")
    if base is None:
        raise ModDataError(_i18n.msg("eng.romeback.no_pattern", "no soldier of {mod} could be read to take his bones from", mod=dest.name))
    nodes = [n.lower() for n in base.nodes]
    world = [np.array(w) for w in cas.bind_world(base)]
    out = cas.CasScene(m.source, version=3.2, nodes=list(base.nodes), parents=list(base.parents), pivots=array("f", base.pivots))
    out.materials = [cas.CasMaterial(texture="textures\\man.tga", diffuse=(1.0, 0.0, 0.0, 0.0), specular=(1.0, 1.0, 1.0))]
    lay = cas._layout(3.2)

    pos = np.array(m.positions, dtype=np.float64).reshape(-1, 3)
    normals = np.array(m.normals, dtype=np.float64).reshape(-1, 3)
    uvs = np.array(m.uvs, dtype=np.float64).reshape(-1, 2) * (0.5, 1.0)       # both sheets on one
    made_for = [rest.get(n, w) for n, w in zip(nodes, world)]
    onto = [_BONE.get(b.lower(), b.lower()) for b in m.bones]
    to = np.array([nodes.index(b) if b in nodes else 0 for b in onto] or [0])
    ids = np.frombuffer(m.bone_ids, dtype=np.uint8).reshape(-1, 4) if m.bone_ids else np.zeros((len(pos), 4), np.uint8)
    share = np.array(m.weights, dtype=np.float64).reshape(-1, 2) if len(m.weights) else np.tile([1.0, 0.0], (len(pos), 1))
    first, second = to[np.minimum(ids[:, 2], len(to) - 1)], to[np.minimum(ids[:, 1], len(to) - 1)]
    swap = share[:, 1] > share[:, 0]
    first, second = np.where(swap, second, first), np.where(swap, first, second)
    own = np.where(first == second, 1.0, share.max(axis=1) / np.maximum(share.sum(axis=1), 1e-6))
    shoulder = {frozenset((nodes.index(a), nodes.index(b))) for a, b in _SHOULDER if a in nodes and b in nodes}

    def add(name: str, tri: np.ndarray, kind: int, node: int = 0) -> None:
        if not len(tri):
            return
        used, back = np.unique(tri.reshape(-1), return_inverse=True)
        o = cas.CasObject(name, skinned=kind != cas.STATIC_MESHES, material=0)
        rel = np.array(made_for)[first[used]] if o.skinned else made_for[node]
        o.positions, o.normals = array("f", (pos[used] - rel).reshape(-1)), array("f", normals[used].reshape(-1))
        o.uvs, o.indices = array("f", uvs[used].reshape(-1)), array("H", back.astype(np.uint16).reshape(-1))
        if o.skinned:
            o.bones = array("I", [int(b) for b in first[used]])
        if kind == cas.JOINT_MESHES:
            o.weights, o.other_bones = array("f", own[used]), array("I", [int(b) for b in second[used]])
        if kind == cas.STATIC_MESHES:
            # the group's name, the bone it hangs from, no turn, no place
            o._wire = {"layout": lay, "header": struct.pack("<IBI7f", 1, 0, node, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0),
                       "tail": b"\0" * lay.tail}
        out.objects.append(o)

    body: List[np.ndarray] = []
    hung: Dict[Tuple[str, int], List[np.ndarray]] = {}
    for g in _one_man(m, look):
        low, tri = g.name.lower(), np.array(g.indices, dtype=np.int64).reshape(-1, 3)
        part = next((rome_name for start, rome_name in _ACTIVE if low.startswith(start)), "")
        if not part:
            body.append(tri)
            continue
        verts = np.unique(tri)
        node = int(np.bincount(first[verts], minlength=len(nodes)).argmax())
        if part == "shield" and not keeps:
            turn, middle, bone = _grip(dest, skeleton, pos[verts])
            node = out.nodes.index(bone) if bone in out.nodes else node
            pos[verts] = (pos[verts] - _box(pos[verts])) @ turn.T + middle - world[node] + made_for[node]
            normals[verts] = normals[verts] @ turn.T
        elif part == "primary weapon" and thrown and not keeps:
            hand = np.array([pos[verts][:, 0].mean(), pos[verts][:, 1].mean(), 0.0])
            pos[verts] = (pos[verts] - hand) * (1.0, -1.0, -1.0) + hand
            normals[verts] = normals[verts] * (1.0, -1.0, -1.0)
        hung.setdefault((part, node), []).append(tri)
    if body:
        tri = np.concatenate(body)
        blend = np.array([own[v] < 0.95 and frozenset((int(first[v]), int(second[v]))) in shoulder for v in range(len(pos))])
        joint = blend[tri].any(axis=1)
        if joint.any() and not all(first[v] == second[v] or blend[v] for v in np.unique(tri[joint])):
            # a triangle's other corners keep one bone: the second is that one again
            second = np.where(blend, second, first)
            own = np.where(blend, own, 1.0)
        add("body", tri[~joint], cas.SKINNED_MESHES)
        add("shoulders", tri[joint], cas.JOINT_MESHES)
    for (part, node), tris in hung.items():
        add(part, np.concatenate(tris), cas.STATIC_MESHES, node)
    return out


def _model(source: Mod, dest: Mod, entry, own: str, row: dict, mounted: str, look: int, thrown: bool, data: Path,
           name: str, owners: Sequence[str]) -> Tuple[modeldb.ModelEntry, int]:
    """One battle model's files under ``data`` and its entry, and the triangles of the
    nearest level. ``entry`` is what he wears, ``own`` the skeleton he moved by at home and
    ``row`` what he moves by now."""
    skeleton = romeport._base(row, mounted)
    lods, sheets, most, rest = [], [], 0, _rest(source, own)
    for i, (rel, distance) in enumerate(entry.lods):
        src = factions.read_path(source, rel)
        if src is None:
            raise ModDataError(_i18n.msg("eng.mod.is_not_there", "{name}: {rel} is not there. {missing}", name=source.name, rel=rel, missing=""))
        try:
            scene = _scene(dest, skeleton, mesh.read_mesh(src), look, thrown, rest, "own" in row)
        except mesh.MeshError as e:
            raise ModDataError(str(e)) from e
        most = most or scene.triangles
        rel_to = f"models_unit/{name}_lod{i}.cas"
        first = next((t for t in entry.main_textures if t.faction.lower() in {o.lower() for o in owners}), next(iter(entry.main_textures), None))
        scene.materials[0].texture = f"textures\\{_sheet_name(first.texture)}.tga" if first else ""
        _write(data / rel_to, cas.write_cas(scene))
        lods.append((rel_to, int(distance)))
    pair = {t.faction.lower(): t for t in entry.attach_textures}
    worn = [t for t in entry.main_textures if t.faction.lower() in {o.lower() for o in owners} | {"slave", "merc"}] or entry.main_textures[:1]
    for t in worn:
        rel_to = f"models_unit/textures/{_sheet_name(t.texture)}.tga.dds"
        if not (data / rel_to).is_file():
            main, other = factions.read_path(source, t.texture), pair.get(t.faction.lower())
            if main is None:
                continue
            _write(data / rel_to, _sheet(main, factions.read_path(source, other.texture) if other else None))
        sheets.append(modeldb.Texture(t.faction, rel_to, "", ""))
    e = modeldb.ModelEntry(name, 1.0, lods, sheets, [], row["animations"], -1, [0.0] * 6)
    return e, most


def _sheet_name(rel: str) -> str:
    return re.sub(r"\W+", "_", Path(rel.replace("\\", "/")).name.split(".")[0])


def _sheet(main: Path, other: Optional[Path]) -> bytes:
    """The figure's sheet and the attachments' side by side, as the model's u runs over them.

    Both games' pictures are the same 4x4 blocks, so the two are laid together block by block
    and nothing is compressed again. Two of unlike shape are drawn and compressed."""
    halves = [_levels(p) for p in (main, other or main)]
    tall = min(WIDEST // 2, *(max(lv) if lv else 0 for lv in halves))
    sizes = [tall >> i for i in range(12) if tall >> i] if tall else []
    if sizes and all(n in lv for n in sizes for lv in halves):
        body = []
        for n in sizes:
            left, right = (lv[n] for lv in halves)
            side = max(1, n // 4)
            body.append(np.concatenate([left.reshape(side, side, 16), right.reshape(side, side, 16)], axis=1).tobytes() if n > 2 else left.tobytes())
        return _dds_head(tall * 2, tall, len(sizes)) + b"".join(body)
    from io import BytesIO
    from PIL import Image
    pair = [np.asarray(armbake.default_image_of(str(p)).convert("RGBA")) if p else None for p in (main, other)]
    im = Image.fromarray(armbake._glue(*pair).astype(np.uint8), "RGBA")
    tall = min(WIDEST // 2, max(128, 2 ** round(np.log2(im.height))))
    body, n = [], tall
    while n:
        got = BytesIO()
        im.resize((2 * n, n), Image.LANCZOS).save(got, "DDS", pixel_format="DXT5")
        body.append(got.getvalue()[128:])
        n //= 2
    return _dds_head(tall * 2, tall, len(body)) + b"".join(body)


def _dds_head(wide: int, tall: int, levels: int) -> bytes:
    return (struct.pack("<4s7I44x", b"DDS ", 124, 0xA1007, tall, wide, max(1, wide // 4) * max(1, tall // 4) * 16, 0, levels)
            + struct.pack("<2I4s5I4I4x", 32, 4, b"DXT5", 0, 0, 0, 0, 0, 0x401008, 0, 0, 0))


def _levels(path: Path) -> Dict[int, np.ndarray]:
    """A square DXT picture's sizes, each its blocks as DXT5; empty for any other."""
    raw = Path(path).read_bytes()
    dds = sprites.texture_to_dds(raw) if Path(path).suffix.lower() == ".texture" else raw
    kind = dds[84:88]
    tall, wide = struct.unpack_from("<2I", dds, 12)
    if tall != wide or tall & (tall - 1) or kind not in (b"DXT1", b"DXT3", b"DXT5"):
        return {}
    dds = romeport._dxt5(dds)
    out, at, step = {}, 128, 8 if kind == b"DXT1" else 16
    for i in range(max(1, struct.unpack_from("<I", dds, 28)[0])):
        n = tall >> i
        size = max(1, (n + 3) // 4) ** 2 * step
        if not n or at + size > len(dds):
            break
        blocks = np.frombuffer(dds, np.uint8, size, at).reshape(-1, step)
        out[n] = blocks if step == 16 else _opaque(blocks)
        at += size
    return out


def _opaque(blocks: np.ndarray) -> np.ndarray:
    """DXT1 blocks as DXT5: solid, but for the ones that use DXT1's one clear colour."""
    ends, codes = blocks[:, :4].copy().view("<u2"), blocks[:, 4:].copy().view("<u4")[:, 0]
    alpha = np.zeros((len(blocks), 8), np.uint8)
    alpha[:, 0] = alpha[:, 1] = 255
    three = ends[:, 0] <= ends[:, 1]
    if three.any():
        # colours 0, 1, half way and clear: with the ends changed over, 1, 0, 2 and nothing
        pick = (codes[three, None] >> np.arange(0, 32, 2, dtype=np.uint32)) & 3
        ends[three] = ends[three][:, ::-1]
        codes[three] = (np.array([1, 0, 2, 0], np.uint32)[pick] << np.arange(0, 32, 2, dtype=np.uint32)).sum(axis=1).astype(np.uint32)
        clear = (pick == 3).astype(np.uint64)
        bits = (clear << np.arange(0, 48, 3, dtype=np.uint64)).sum(axis=1)      # 255 and 0: index 1 is 0
        alpha[three, 1] = 0
        alpha[three, 2:] = bits[:, None].view(np.uint8).reshape(-1, 8)[:, :6]
    return np.concatenate([alpha, ends.view(np.uint8).reshape(-1, 4), codes[:, None].view(np.uint8).reshape(-1, 4)], axis=1)


# ---------------------------------------------------------------------------
# the unit's own lines

def _stat(value: str, missile: str) -> str:
    v = [x.strip() for x in value.split(",")]
    if len(v) > 11:                 # Medieval II's optional effect of a shot, before the last two
        del v[9:len(v) - 2]
    v += [""] * (11 - len(v))
    if v[2].lower() != "no":
        v[2] = missile or "no"
    v[6] = "no" if v[5].lower() == "no" else "simple" if v[5].lower() == "melee" and v[6].startswith("artillery") else _TECH.get(v[6].lower(), v[6])
    v[10] = "1"                     # how much its own animations are sped up by
    if v[5].lower() == "no":
        v[7] = "no"
    return ", ".join(v)


def _block(unit, model: str, officers: Sequence[str], owners: Sequence[str], mount: str, missiles: Dict[str, str], left: List[str],
           crew: str, engine: str, gunner: Optional[Dict[str, str]]) -> str:
    get = dict(edu.block_fields(unit.raw))
    words = lambda key: [w.strip() for w in get.get(key, "").split(",") if w.strip()]              # noqa: E731
    known, gone = set(vocab.ROME_STATIC["unit_attr"]), []
    attributes = []
    for w in words("attributes"):
        (attributes if w.lower() in known and not w.lower().startswith("general_unit") else gone).append(w)
    hints = set(vocab.AI_ATTR) | {"can_withdraw", "general_unit", "general_unit_upgrade", "free_upkeep_unit", "knight", "gunpowder_unit",
                                    "gunpowder_artillery_unit"}
    said = [w for w in gone if w.lower() not in hints]
    if said:
        left.append(_i18n.msg("eng.romeback.left_attributes", "what Rome's units have no word for: {names}", names=", ".join(said)))
    shape = words("formation")
    special = [w for w in shape[5:] if w in ("schiltrom", "shield_wall")]
    if special:                     # Barbarian Invasion's, which Rome itself stops at
        shape = [w for w in shape if w not in special]
        left.append(_i18n.msg("eng.romeback.left_formation", "its formation, which only Barbarian Invasion has: {names}", names=", ".join(special)))
    soldier = words("soldier") + ["40", "0", "1"]
    weapon = set(vocab.ROME_STATIC["weapon_attr"])
    attr = lambda key: ", ".join(w for w in words(key) if w.lower() in weapon) or "no"              # noqa: E731
    cost = (words("stat_cost") + ["1", "500", "200", "50", "50", "500"])[:6]
    effects = [w for w in words("mount_effect") if w.split()[0].lower() in ("horse", "camel", "elephant", "chariot")]
    mental = words("stat_mental")[:3]
    voice = {"heavy": "Heavy_1", "general": "General_1"}.get(get.get("voice_type", "").strip().lower(), "Light_1")
    lines = [
        ("type", unit.type), ("dictionary", unit.dictionary), ("category", unit.category),
        ("class", {"skirmish": "missile"}.get(unit.class_type, unit.class_type)), ("voice_type", voice),
        ("soldier", crew or ", ".join([model, soldier[1], soldier[2] if engine else "0", soldier[3] if len(soldier) > 6 else "1"])),
        *[("officer", o) for o in officers], ("engine", engine), ("mount", mount), ("mount_effect", ", ".join(effects)),
        ("attributes", ", ".join(dict.fromkeys(["sea_faring"] + attributes))), ("formation", ", ".join(shape)),
        ("stat_health", get.get("stat_health", "1, 0")),
        ("stat_pri", _stat(get.get("stat_pri", ""), missiles.get("stat_pri", ""))), ("stat_pri_attr", attr("stat_pri_attr")),
        ("stat_sec", gunner["stat_sec"] if gunner else _stat(get.get("stat_sec", ""), missiles.get("stat_sec", ""))),
        ("stat_sec_attr", gunner.get("stat_sec_attr", "no") if gunner else attr("stat_sec_attr")),
        ("stat_pri_armour", get.get("stat_pri_armour", "")), ("stat_sec_armour", get.get("stat_sec_armour", "")),
        ("stat_heat", get.get("stat_heat", "0")), ("stat_ground", get.get("stat_ground", "0, 0, 0, 0")),
        ("stat_mental", ", ".join(mental)), ("stat_charge_dist", get.get("stat_charge_dist", "30")),
        ("stat_fire_delay", get.get("stat_fire_delay", "0")), ("stat_food", get.get("stat_food", "60, 300")),
        ("stat_cost", ", ".join(cost)), ("ownership", ", ".join(owners))]
    clean = lambda v: re.sub(r"[ \t]+", " ", v.split(";")[0]).strip()                               # noqa: E731
    return "\r\n".join(f"{k:<16} {clean(v)}" for k, v in lines if v) + "\r\n\r\n"


# ---------------------------------------------------------------------------

_LOCK = threading.Lock()
_MADE: Dict[str, Tuple[Mod, int]] = {}


def port(source: Mod, unit_type: str, dest: Mod, picks: Optional[dict] = None) -> Port:
    """``unit_type`` of a Medieval II mod as a Rome mod to transfer into ``dest`` from.

    ``picks`` are the user's, as :func:`unittransfer.romeport.port` has them, and ``look``."""
    picks = picks or {}
    unit = source.edu.by_type().get(unit_type)
    if unit is None:
        raise KeyError(_i18n.msg("eng.transfer.unit_not_found_in", "unit {unit_type} not found in {name}", unit_type=repr(unit_type), name=source.name))
    ridden = source.mount_file.get(unit.mount) if unit.mount else None
    kind = (ridden.mount_class or "").lower() if ridden is not None else ""
    if unit.mounted_engine:
        raise ModDataError(_i18n.msg("eng.romeback.no_guns", "{unit} carries guns on its mounts ({engine}), and Rome has nothing that shoots from one, so it stays in Medieval II.", unit=unit.type, engine=unit.mounted_engine))
    if unit.category not in ("infantry", "cavalry", "siege") or (unit.mount and kind not in romeport._MOUNTS) or (unit.category == "siege") != bool(unit.engine):
        raise ModDataError(_i18n.msg(
            "eng.romeback.not_yet", "{unit} cannot go into a Rome mod ({kind}): men on foot, on horses, camels and elephants and siege engines can.",
            unit=unit.type, kind=kind or unit.category))
    out = Port(mod=None)
    mount = engine = crew = ""
    if unit.engine:
        out.engine = romeport._engines(dest, unit.engine, str(picks.get("engine") or ""))
        engine = out.engine["pick"]
        if not engine:
            raise ModDataError(_i18n.msg("eng.romeport.no_engine", "{unit} has a siege engine, and no unit of {mod} has one to give it.", unit=unit.type, mod=dest.name))
    if unit.mount:
        out.mount = romeport._mounts(dest, unit, kind, str(picks.get("mount") or ""))
        if not out.mount["choices"] and kind == "camel":
            out.mount, kind = romeport._mounts(dest, unit, "horse", str(picks.get("mount") or "")), "horse"
        mount = out.mount["pick"]
        if not mount:
            raise ModDataError(_i18n.msg("eng.romeport.no_mount", "{unit} rides an animal ({kind}) that no unit of {mod} rides.", unit=unit.type, kind=kind, mod=dest.name))
    sets, by = romeport._sets(dest), source.modeldb.by_name()
    armour = [v.strip() for v in dict(edu.block_fields(unit.raw)).get("stat_pri_armour", "").split(",")]
    shield = len(armour) > 2 and armour[2] not in ("", "0")

    def entry_of(name: str):
        if by.get(name.lower()) is None:
            raise ModDataError(_i18n.msg("eng.bmdb.model_entry_not_found_in", "model entry {name} not found in {name2}", name=repr(name), name2=source.name))
        return by[name.lower()]

    # what the men wear is their first armour level's; what they move by is the soldier line's
    worn = [(unit.soldier_model, (unit.upgrade_models or [unit.soldier_model])[0])] + [(o, o) for o in unit.officers]
    chosen: Dict[str, tuple] = {}
    for i, (moves, wears) in enumerate(worn):
        name = re.sub(r"\W+", "_", wears.lower())
        if name in chosen:
            continue
        mounted = kind or "none"
        row, shown = romeport._moves(sets, entry_of(moves), mounted, shield, str((picks.get("moves") or {}).get(moves.lower()) or ""), engine)
        if mounted == "none" and not engine:
            row = romeport._own(source, dest, entry_of(moves), sets, shown, str((picks.get("moves") or {}).get(moves.lower()) or ""), _folder(source)) or row
        first = entry_of(moves).animations[0].primary_skeleton if entry_of(moves).animations else ""
        chosen[name] = (entry_of(wears), row, mounted, first)
        out.moves.append(shown)
    missiles: Dict[str, str] = {}
    for key, stat in (("stat_pri", unit.stat_pri), ("stat_sec", unit.stat_sec)):
        name = stat[2].strip() if len(stat) > 5 else "no"
        if name.lower() != "no" and stat[5].strip().lower() != "siege_missile":
            low, thrown = name.lower(), stat[5].strip().lower() == "thrown"
            wanted = ("javelin", "pilum") if thrown else _SHOT["bolt"] if "bolt" in low or "crossbow" in low else \
                _SHOT["gun"] if "gunpowder" in stat[6] and kind != "elephant" else ("arrow",)
            shot = _missile(dest, name, wanted, thrown, str((picks.get("missiles") or {}).get(name) or ""))
            missiles[key] = shot["pick"]
            out.missiles.append(shot)
    if any("gunpowder" in s[6] for s in (unit.stat_pri, unit.stat_sec) if len(s) > 6 and s[5].strip().lower() != "no"):
        out.left.append(_i18n.msg("eng.romeback.left_gun", "its gunpowder, which Rome has none of: it shoots what a man of Rome's does"))
    model = next(iter(chosen))
    nearest = factions.read_path(source, chosen[model][0].lods[0][0])
    many = looks(mesh.read_mesh(nearest)) if nearest is not None else 1
    look = int(picks.get("look") or 0) % max(many, 1)
    out.looks = {"pick": look, "of": many} if many > 1 else None
    owners = unit.ownership
    officers = [re.sub(r"\W+", "_", o.lower()) for o in unit.officers]
    if kind == "elephant":
        crew = romeport.crewed(dest, model, mount, [v.strip() for v in dict(edu.block_fields(unit.raw))["soldier"].split(",")])
    gunner = romeport._gunner(dest, engine) if engine else None
    block = _block(unit, model, officers, owners, mount, missiles, out.left, crew, engine, gunner)
    his = next((r["own"] for _e, r, _m, _t in chosen.values() if "own" in r), [])
    if his:
        out.left.append(_i18n.msg("eng.romeback.left_own", "his own animations fill {carried} of the {filled} actions of the Rome set they are copied onto; the rest stay the set's", carried=sum(m.carried for m in his), filled=sum(m.filled for m in his)))
    if len(unit.upgrade_models) > 1 and len(set(x.lower() for x in unit.upgrade_models)) > 1:
        out.left.append(_i18n.msg("eng.romeback.left_armour", "its looks for better armour: Rome's units have one"))
    out.left.append(_i18n.msg("eng.romeback.left_far", "its normal maps and its far sprites: the simplest model is drawn at every distance instead"))

    theirs = {"descr_mount.txt": [dest.mount_def(mount)] if mount else [],
              "descr_projectile_new.txt": [dest.projectile_def(m) for m in dict.fromkeys([*missiles.values(), *romeport._shots(gunner)]) if m],
              "descr_engines.txt": dest.engine_defs(engine) if engine else []}
    borrowed = {rel: "\r\n\r\n".join(b.raw.strip("\r\n") for b in blocks if b is not None) + "\r\n" for rel, blocks in theirs.items()}
    made_of = [VERSION, str(source.root), str(dest.root), unit.raw, block, borrowed, look, [(n, e.name, r["id"], m, t, [x.name for x in r.get("own", ())]) for n, (e, r, m, t) in chosen.items()],
               [[_stamp(factions.read_path(source, rel)) for rel in e.mesh_files() + e.texture_files()] for e, *_x in chosen.values()]]
    key = hashlib.sha1(json.dumps(made_of, default=str).encode("utf-8")).hexdigest()[:16]
    folder = _folder(source)
    with _LOCK:
        root = config.cache_dir("romeback") / key / folder
        if not (root / "data").is_dir():
            shutil.rmtree(root.parent, ignore_errors=True)
            _make(source, dest, unit, chosen, look, {**borrowed, "export_descr_unit.txt": block}, root.with_name(folder + ".part") / "data")
            config.replace(root.with_name(folder + ".part"), root)
            _MADE.pop(key, None)
        if key not in _MADE:
            if len(_MADE) > 32:
                _MADE.clear()
            _MADE[key] = as_rome(Mod(root), dest)
        out.mod = _MADE[key]
    heavy = max(int(n) for n in (out.mod.data / "triangles.txt").read_text().split())
    if heavy > 5000:
        out.left.append(_i18n.msg("eng.romeback.heavy", "nothing of his {triangles} triangles: Rome's own men have 400 to 900, so many of these on the field will be slow", triangles=heavy))
    return out


def _folder(source: Mod) -> str:
    return "Medieval_" + re.sub(r"\W+", "_", source.name)


def as_rome(mod: Mod, dest: Mod) -> Mod:
    """A mod in the cache, taken for one beside the destination's game."""
    mod.rome_root = dest.rome_root
    return mod


def _missile(dest: Mod, name: str, wanted: Sequence[str], thrown: bool, pick: str) -> dict:
    row = romeport._missile(dest, wanted[0], thrown, pick)
    have = [r["id"].lower() for r in row["choices"]]
    if not pick:
        row["pick"] = next((row["choices"][have.index(w)]["id"] for w in wanted if w in have), row["pick"])
    return {**row, "rome": name}


def _make(source: Mod, dest: Mod, unit, chosen: Dict[str, tuple], look: int, texts: Dict[str, str], data: Path) -> None:
    for rel, body in texts.items():
        _write(data / rel, body.encode("latin-1", "replace"))
    loc = source.loc.get(unit.dictionary) or localization.LocEntry(unit.type)
    text = localization.upsert_record(f"{localization.NOT}\r\n", unit.dictionary, loc.name or unit.type, loc.descr or "", loc.descr_short or "")
    _write(data / "text" / "export_units.txt", text.encode("utf-16"))
    entries, heavy = [], []
    for name, (entry, row, mounted, own) in chosen.items():
        e, triangles = _model(source, dest, entry, own, row, mounted, look, _weapon(own) == "javelin", data, name, unit.ownership)
        entries.append(e)
        heavy.append(triangles)
    mades = [m for _e, row, _m, _o in chosen.values() for m in row.get("own", ())]
    if mades:
        animcross.write(mades, data, dest.data)
    listed = "\r\n".join(modeltext.rome_fit("", modeltext.from_modeldb(e)) for e in entries)
    for e in entries:
        for rel, _d in e.lods:          # the shared skin is drawn on a level that says so, seen in the game
            if any(o.kind == cas.JOINT_MESHES for o in cas.read_cas(data / rel).objects):
                listed = re.sub(r"^model_flexi(\s+data/" + re.escape(rel) + ",)", r"model_flexi_m\1", listed, flags=re.M)
    _write(data / modeltext.TEXT_REL, listed.encode("latin-1", "replace"))
    _write(data / "triangles.txt", " ".join(map(str, heavy)).encode())
    # what the faction map reads: the source's factions, their cultures and their names
    path = source.game_or(source.data / "descr_sm_factions.txt")
    if path.is_file():
        _write(data / "descr_sm_factions.txt", path.read_bytes())
    names = "".join(f"{{{f.upper()}}}\t{source.faction_names.get(f.lower(), '')}\r\n" for f in source.faction_cultures if source.faction_names.get(f.lower()))
    _write(data / "text" / "expanded_bi.txt", names.encode("utf-16"))
    from PIL import Image
    import io
    for faction in unit.ownership:
        for folder, name, path, size in (("units", f"#{unit.dictionary}.tga", source.find_unit_card(unit, faction), CARD),
                                         ("unit_info", f"{unit.dictionary}_info.tga", source.find_unit_info(unit, faction), INFO)):
            if path is None:
                continue
            body = path.read_bytes()
            im = Image.open(io.BytesIO(body))
            if im.size != size or path.suffix.lower() != ".tga":
                got = io.BytesIO()
                im.convert("RGBA").resize(size, Image.LANCZOS).save(got, "TGA")
                body = got.getvalue()
            _write(data / "ui" / folder / faction / name, body)
