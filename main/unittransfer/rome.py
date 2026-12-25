"""Rome: Total War, for the screens and the port (the Rome phases, 2026-12-25).

Rome's files go through the readers Medieval II's do (``cas``, ``edu``, ``modeltext``,
``animpack``, ``gamepack``). What is here is the little that has no counterpart there:

* **which game a folder is for** (:func:`game_root`): the Rome install itself, or a mod
  folder beside its ``data/`` (``bi`` is Barbarian Invasion). Read off the files, never
  asked; :attr:`unittransfer.mod.Mod.game` gives it to everything else.
* **the names of a skeleton's bones** (:func:`bone_names`). A Rome skeleton's bones have
  none. Its models do, in the same order less the Scene Root, so the names are taken from
  a model with the same tree. Measured: all 35 skeletons Rome's battle models name and all
  40 of Barbarian Invasion's match one of their own models bone for bone.
* **a soldier as a Medieval II model** (:func:`battle_mesh`), which is what the viewer
  draws and what a port writes, so the one is the check of the other.

**A Rome soldier stands on Medieval II's skeleton as he is.** Sixteen bones carry the same
names at the same places. The shoulders look different (Rome's upper arm hangs from the
torso at 0.179, 0.078, -0.024) and are not: Medieval II puts a collarbone in between, and
its two steps add up to Rome's one to the millimetre. Rome's sword sits in the T-pose
where Medieval II's does, from 0.13 behind the hand to in front of it.

**A mesh with no bone per vertex hangs from one** (a weapon, a shield, a plume, a quiver:
1,000 and more of them in Rome's 811 soldiers): :func:`unittransfer.cas.hung_from`, its
vertices relative to that bone as every other's are. The quaternion and the place beside the
bone's number move nothing: with them a hoplite's crest stands at his knees, and without them
it runs along his helmet, an archer's helmet rim is level and a legionary's sword is where
Medieval II's is.
"""
from __future__ import annotations

from array import array
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import cas, mesh
from . import i18n as _i18n

EXES = ("RomeTW.exe", "RomeTW-BI.exe", "RomeTW-ALX.exe")
#: The mod folders that are Rome's own expansions, by the name of the folder.
EXPANSIONS = {"bi": "Barbarian Invasion", "alexander": "Alexander"}

#: What a mesh's name says it is, as the part Medieval II shows and hides with the weapon
#: in hand. Every other name is a part that is always drawn.
PARTS = {"primary weapon": "primaryactive0", "secondary weapon": "secondaryactive0", "shield": "shield0"}

#: ``(name, parent, place from the parent)``, the shape ``PackedSkeleton.bone_table`` gives
Bones = Sequence[Tuple[str, int, Sequence[float]]]


def game_root(root) -> Optional[Path]:
    """The Rome install ``root`` is, or is a mod folder of; None for anything else."""
    root = Path(root)
    return next((p for p in (root, root.parent) if any((p / e).is_file() for e in EXES)), None)


def folders(install) -> Dict[str, Path]:
    """The game and the mod folders beside its ``data/``, by folder name."""
    install = Path(install)
    if game_root(install) != install or not (install / "data").is_dir():
        return {}
    return {p.name: p for p in [install] + sorted(install.iterdir()) if (p / "data").is_dir()}


def title(root) -> str:
    """The game a folder of Rome's is for, by name, to stand beside the folder's own; ""
    for a folder that is not Rome's."""
    root = Path(root)
    own = root.name.lower() if game_root(root) != root else ""
    return f"Rome: {EXPANSIONS.get(own, 'Total War')}" if game_root(root) is not None else ""


def detect(med2_root) -> Optional[str]:
    """Rome beside Medieval II in the same Steam library, or None."""
    if not med2_root:
        return None
    for p in sorted(Path(med2_root).parent.glob("Rome Total War*")):
        if folders(p):
            return str(p)
    return None


# ---------------------------------------------------------------------------
# the names of a skeleton's bones

#: a data folder -> its trees, ``(the parents, less the root) -> the bones' names``
_TREES: Dict[str, Dict[tuple, List[str]]] = {}


def _trees(data: Path) -> Dict[tuple, List[str]]:
    """One model of every skeleton the model list names, by its tree. The furthest and
    smallest model of an entry carries the whole tree, so that is the one read."""
    from . import modeltext
    key = str(data).lower()
    if key not in _TREES:
        out: Dict[tuple, List[str]] = {}
        seen = set()
        install = game_root(data.parent)
        places = [data] + ([install / "data"] if install else [])
        listed = next((p / modeltext.TEXT_REL for p in places if (p / modeltext.TEXT_REL).is_file()), None)
        text = listed.read_text(encoding=modeltext.ENCODING, errors="replace") if listed else ""
        for e in modeltext.parse(text):
            new = {s.lower() for s in e.skeletons() if s} - seen
            for rel in reversed(e.mesh_files()) if new else ():
                src = next((p / rel for p in places if (p / rel).is_file()), None)
                try:
                    scene = cas.read_cas(src) if src else None
                except cas.CasError:
                    continue
                if scene is not None:
                    out.setdefault(tuple(p - 1 for p in scene.parents[1:]), scene.nodes[1:])
                    seen |= new
                    break
        _TREES[key] = out
    return _TREES[key]


def bone_names(data, parents: Sequence[int]) -> List[str]:
    """The names of the bones of a skeleton with this tree; empty when no model has it (a
    legion's pole, the flag on a square)."""
    return _trees(Path(data)).get(tuple(parents), [])


# ---------------------------------------------------------------------------
# a soldier as a Medieval II model

def _world(bones: Bones) -> List[Tuple[float, float, float]]:
    out: List[Tuple[float, float, float]] = []
    for i, (_name, parent, pos) in enumerate(bones):
        base = out[parent] if 0 <= parent < i else (0.0, 0.0, 0.0)
        out.append(tuple(a + b for a, b in zip(base, pos)))
    return out


def battle_mesh(scene: cas.CasScene, bones: Optional[Bones] = None, scale: float = 1.0,
                units: int = 2) -> mesh.MeshFile:
    """``scene`` on the skeleton ``bones``, laid out as a Medieval II battle model is: the
    vertices in the skeleton's rest pose, two weights each, one group a part, and the one
    texture across both ``units`` of u, as an entry with no attachment sheet has it (1 for
    an entry that names its sheet as the attachment sheet too).

    ``bones`` is the skeleton it is to be played by, Rome's or Medieval II's; without one the
    model's own. A bone of the model's that it has not got (Rome's cloak bones on Medieval
    II's) gives its vertices to its parent, where they are. ``scale`` is the skeleton's: Rome
    draws a horse at 0.875 of its model and the giant elephant at 4 times his."""
    if not bones:
        bones = [(n, p - 1, scene.pivots[3 * i + 3:3 * i + 6])
                 for i, (n, p) in enumerate(zip(scene.nodes[1:], scene.parents[1:]))]
        scale = 1.0
    index = {n.lower(): i for i, (n, _p, _v) in reversed(list(enumerate(bones)))}
    there, here = _world(bones), cas.bind_world(scene)
    # each node's bone, and what to add to a place in the model to stand it on that bone
    onto: List[Tuple[int, Tuple[float, float, float]]] = []
    for n in range(len(scene.nodes)):
        a = n
        while a > 0 and scene.nodes[a].lower() not in index:
            a = scene.parents[a]
        b = index.get(scene.nodes[a].lower(), 0)
        onto.append((b, tuple(t - scale * h for t, h in zip(there[b], here[a] if a > 0 else here[0]))
                     if there else (0.0, 0.0, 0.0)))

    out = mesh.MeshFile(source=scene.source, format="cas")
    out.notes, out.textures, out.bones = list(scene.notes), scene.textures(), [n for n, _p, _v in bones]
    ids = bytearray()
    groups: Dict[str, mesh.MeshGroup] = {}
    base = 0
    for obj in scene.objects:
        node = cas.hung_from(obj)
        node = node if node < len(onto) else 0
        for i in range(obj.vertices):
            n = obj.bones[i] if obj.skinned else node
            v = [a + b for a, b in zip(obj.positions[3 * i:3 * i + 3], here[n])]
            pairs = [(obj.weights[i] if obj.weights else 1.0, n)]
            if obj.weights:
                pairs.append((1.0 - pairs[0][0], obj.other_bones[i]))
            pairs = sorted(((w, *onto[k]) for w, k in pairs), key=lambda p: -p[0]) + [(0.0, 0, (0.0,) * 3)]
            (w1, b1, d1), (w2, b2, d2) = pairs[:2]
            out.positions.extend(scale * v[k] + w1 * d1[k] + w2 * d2[k] for k in range(3))
            out.weights.extend((w1, w2))
            ids += bytes((0, b2, b1, 0))
            out.uvs.extend((units * obj.uvs[2 * i], obj.uvs[2 * i + 1]) if obj.uvs else (0.0, 0.0))
        out.normals.extend(obj.normals)
        name = PARTS.get(obj.name.strip().lower(), obj.name.strip() or "body")
        part = groups.setdefault(name.lower(), mesh.MeshGroup(name=name, texture_group=obj.name, indices=array("H")))
        part.indices.extend(i + base for i in obj.indices)
        base += obj.vertices
        if base > 0xFFFF:
            raise cas.CasError(_i18n.msg("eng.cas.its_meshes_come_to_base_vertices", "{name}: its {objects_n} meshes come to {base:,} vertices, past what 16-bit indices can name", name=Path(scene.source).name, objects_n=len(scene.objects), base=base))
    out.bone_ids = bytes(ids)
    out.groups = list(groups.values())
    mesh._classify_sheets(out)
    return out


def skeleton_of(mod, entry):
    """The packed skeleton the game plays ``entry`` by, or None."""
    from . import animpack
    packs, _whose = animpack.packs_for(mod.data)
    return next((sk for s in entry.skeletons() if s and packs is not None
                 for sk in [packs.skeleton(s)] if sk is not None), None)


def read_model(mod, entry, path) -> mesh.MeshFile:
    """One model file of ``entry``: a ``.mesh``, or one of Rome's on its own skeleton."""
    if Path(path).suffix.lower() != ".cas":
        return mesh.read_mesh(path)
    sk = skeleton_of(mod, entry)
    try:
        scene = cas.read_cas(path)
        named = sk is not None and len(sk.bones) == len(scene.nodes) - 1
        return battle_mesh(scene, [(n, b.parent, b.pos) for n, b in zip(scene.nodes[1:], sk.bones)], sk.scale) \
            if named else battle_mesh(scene)
    except cas.CasError as e:
        raise mesh.MeshError(str(e)) from e


def own_sheet(mod, entry) -> str:
    """The sheet an entry with no ``texture`` line is painted with, which its model names (a
    peasant, a war dog): its path under ``data/``, or ""."""
    from . import factions
    for rel in reversed(entry.mesh_files()):
        src = factions.read_path(mod, rel)
        try:
            names = cas.read_cas(src).textures() if src is not None else []
        except cas.CasError:
            continue
        found = next((t for t in (cas.texture_rel(mod, rel, src, n) for n in names) if t), "")
        if found:
            return found
    return ""
