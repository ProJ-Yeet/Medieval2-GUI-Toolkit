r"""Decode M2TW strat-map models (``.cas``) to plain geometry the web UI can draw.

Phase 15 read the battle models and said, at the bottom of :mod:`unittransfer.mesh`,
that a ``.cas`` is not a variation on the ``.mesh`` format but a different one, and
handed it to the campaign map. This is that job. Nothing describes the format:
upstream's ``src/lib/casCodec.js`` documents a ``.cas`` as "uint32 numVerts, uint32
numFaces, no magic header", and every real file opens with a float, so its spec
matches no file that exists. The layout below was read out of the bytes of the 484
strat, terrain, effect and missile models installed here and checked against every
one of them. The ones that do not decode say why by name: Third Age Reforged
settlements whose own chunk size points past the end of a chunk, files of zero
bytes, a material chunk one byte short of what it claims.

**Rome: Total War writes the same format** (phase Rome 1), its soldiers included:
a unit's model there is a skinned ``.cas``. Its files are older, 2.17 to 3.2, and
the exporter added fields on the way, so what a version writes is :func:`_layout`.
Measured on 1,176 of Rome's models, 856 of Barbarian Invasion's and on Medieval II's few
old ones. Sixteen of Barbarian Invasion's (3.22, four of its last fixes) put the exporter's
log before the node count, a chunk of kind 13 like the ones after the pivots.

What a ``.cas`` is
------------------
A **3ds-max scene export**, and it is laid out as a scene rather than as a model:
a frame rate and a table of key times, a node hierarchy with a parent table, then
a **chunk list**, and the meshes are one kind of chunk among several. So there is
no single vertex pool and no single object - a settlement is several named meshes
with a material each, all in one file.

The file, in order::

    float32  version - 3.2 for most, and 2.17 to 3.21 across the installed set
    uint32   38, uint32 9, uint32 0        - constant in every file measured
    float32  the scene's length in seconds
    uint32   1, uint32 0                   - constant
    22 bytes scene settings: two RGB triples (light and ambient) and a count
    uint32   node count, uint16 pad          - one byte before 3.05
    uint32   parent index, one per node after the root
    uint32   key count, then that many float32 key times, starting at 0.0
    per node: uint32 length, name with its NUL, then 5 uint32 (rotation and
              position key counts, their offsets into the key block, 0) and
              the bone's properties string - 25 bytes when it is empty,
              and no such string before 3.16
    the key block, when a node has keys: 16 bytes a rotation, 12 a position
    per node: 3 float32 - the node's pivot, relative to its parent
    then chunks to the end of the file:
        uint32 size (the whole chunk, header included), uint32 kind, payload

**The two RGB triples are why the header looks misaligned.** Six bytes of colour
in the middle of a run of 32-bit fields puts everything after them two bytes off
the grid, which is why the node count sits at 0x32 and not at 0x30, and why two
pad bytes follow it to put the parent table back on the grid. Nothing here is
guesswork: :data:`NODE_COUNT_AT` is where the count is in every file.

**The parent table is one index per node except the root**, and it reads exactly
as a skeleton: on ``shadow_staff.cas`` it gives bone_pelvis the Scene Root,
bone_Rlowerleg the bone_RThigh, and the three cloak bones a chain of their own.
That is the check that the header is being read correctly rather than plausibly.

The chunk kinds
---------------
The same kinds turn up in every file, empty ones included, which is what makes
the chain checkable::

    1  static meshes      2  skinned meshes      5  materials
    3  the skin over a joint: Rome's officers, generals and heavy infantry
       have it at the shoulders. A skinned object whose vertices sit between two
       bones. To 3.05 the mesh names one bone before its 28 header bytes, and a
       float32 per vertex after the positions is that bone's share, the rest its
       parent's. From 3.12 that float is the other bone's share, and the other
       bone and the bone follow it, a uint32 each per vertex. In both the
       positions are relative to the bone, not to the other one
    8, 10                 empty in every file measured
    7                     only in some files, and its few contents not decoded

An empty mesh chunk is 16 or 18 bytes - the 8-byte header, a zero object count,
and the chunk's own trailer - so a static model still carries an empty *skinned*
chunk and a skinned model still carries an empty *static* one. That is the tell
for which of the two a model is, and it is also how the trailer lengths below
were pinned down.

An object, in either mesh chunk::

    uint32 length, name with its NUL
    uint32 length, 3ds-max user properties with their NUL - usually just the NUL;
                   from 3.05
    uint32 length, the object's group with its NUL - static only, from 3.0
    32 bytes (static: a number, the quaternion, the place) or 28 (skinned)
    uint16 vertices, uint16 triangles, uint8 has UVs, uint8 has colours
    uint32 bone index per vertex          - skinned objects only
    float32 position, 3 per vertex
    float32 normal,   3 per vertex
    uint16  index triples
    uint32  the material this object is painted with, or -1 for none
    float32 u, v per vertex               - only when the UV flag is set
    uint32  colour per vertex             - only when the colour flag is set
    uint32  0                             - one byte before 3.18

**The material index is the field that was nearly missed.** It sits between the
indices and the UVs, reads 0 in three quarters of all objects, and would have
passed for padding - except that a settlement has three meshes and three
materials, and reading it as padding leaves nothing saying which wall gets which
texture. On ``evil_men_huge_city.cas`` it hands its four objects materials 2, 1,
3 and 0, in that order, which is not an order anything else in the file would
have produced. 31 objects across the installed set write -1, which is a real
value: they have no material at all.

**A model is painted from ONE texture, named in the file.** This is the plain
difference from a ``.mesh``, which addresses a pair of sheets glued side by side
and needs its modeldb entry to say which two. A ``.cas`` material carries its own
path - ``textures\#banner_symbol_wales.tga`` - so a renderer needs the file and
nothing else. UVs are stored as the renderer wants them, and are not doubled.

What is measured and not decoded
--------------------------------
The 25 bytes after a node's name, the 32 or 28 bytes after an object's strings
beyond the quaternion, and the per-material tail past the two colours. They are
constant or near-constant across every file here, they are counted so that a
file that disagrees is caught rather than mis-read, and they are reported in
:attr:`CasScene.notes` when they do.

**A chunk that goes wrong loses that chunk and not the file.** Chunk sizes are
absolute, so the next chunk's offset survives whatever happens inside this one,
and :func:`_read_meshes` uses that: a mesh it cannot read stops that chunk's
list, writes the sentence into the notes, and the walk carries on. That is what
makes ``se_fort.cas`` name its problem instead of dying on it: it opens with a
``CaozSceneCustomAttribNode``, a 3ds-max attribute holder rather than a mesh,
whose record runs to a length nothing in the file states, so the fort behind it
is lost - but the file still says so, in one sentence, with its three materials
and its node read. **This is the one place a note means geometry is missing**,
and it is why :func:`as_mesh` hands the notes on to the page.

The animation tracks are a separate job (:mod:`unittransfer.casanim`), but a
model can carry one: **Phase 75 found 53 of ROCSS's models, its diplomat among
them, with a baked animation's key block between the node records and the
pivots.** Read as a fixed 25 bytes a node, their pivots came out of the keys
and the chunk list read as a size in the billions; they now decode, and every
file that read before reads exactly as it did.

The pivots place a skinned model's vertices (:func:`bind_world`): drawn as
stored, a character is its pieces piled on the origin.
"""
from __future__ import annotations

import struct
import math
import pickle
import sys
from array import array
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, NamedTuple, Optional, Sequence, Tuple

from unittransfer import mesh
from . import i18n as _i18n

#: Where the node count sits. Two RGB triples earlier in the header push every
#: field after them two bytes off the 32-bit grid; see the module docstring.
NODE_COUNT_AT = 0x32

#: Exporter versions seen across the installed set. A file outside this range is
#: refused by number rather than parsed into nonsense.
MIN_VERSION, MAX_VERSION = 2.0, 4.0

STATIC_MESHES, SKINNED_MESHES, JOINT_MESHES, MATERIALS = 1, 2, 3, 5
MESHES = (STATIC_MESHES, SKINNED_MESHES, JOINT_MESHES)


class _Layout(NamedTuple):
    """What one exporter version writes: see :func:`_layout`."""

    pad: int                    #: bytes between the node count and the parents
    node_props: bool            #: a node ends in a properties string
    object_props: bool          #: an object's name is followed by its properties
    group: bool                 #: and a static one's by the name of its group
    header: Tuple[int, int]     #: bytes before the vertex count: static, skinned
    joint_each: bool            #: a joint's skin names its bones per vertex
    tail: int                   #: bytes after an object
    trailer: Tuple[int, int]    #: bytes after the last object: static, skinned


#: ``(up to this version, layout)``. The bounds sit between the versions seen
#: (2.17-2.2, 2.21-2.23, 3.0-3.02, 3.05-3.12, 3.16, 3.18-3.21), clear of the
#: float32 each is stored as.
_LAYOUTS = (
    (2.205, _Layout(1, False, False, False, (4, 0), False, 1, (4, 4))),
    (2.9, _Layout(1, False, False, False, (4, 0), False, 1, (6, 4))),
    (3.04, _Layout(1, False, False, True, (32, 28), False, 1, (6, 4))),
    (3.1, _Layout(2, False, True, True, (32, 28), False, 1, (6, 4))),
    (3.14, _Layout(2, False, True, True, (32, 28), True, 1, (6, 4))),
    (3.17, _Layout(2, True, True, True, (32, 28), True, 1, (6, 4))),
    (math.inf, _Layout(2, True, True, True, (32, 28), True, 4, (6, 4))),
)


def _layout(version: float) -> _Layout:
    return next(lay for upto, lay in _LAYOUTS if version < upto)


#: Chunk kinds that are empty in every file measured. Named so that a file that
#: puts something in one says so instead of being walked past.
ALWAYS_EMPTY = (8, 10)

#: Bytes a key takes in the key block: a rotation is a quaternion, a position
#: three floats (the layout :mod:`unittransfer.casanim` reads).
ROT_BYTES, POS_BYTES = 16, 12

#: A material with this index is no material at all - 31 objects write it.
NO_MATERIAL = 0xFFFFFFFF

#: Bytes a material writes after its diffuse and specular colours: three more
#: float triples and a scalar. Measured, not decoded.
MATERIAL_TAIL = 29

#: A ceiling on any count read out of the file, so a corrupt uint32 cannot make
#: us allocate gigabytes before we notice it is nonsense.
MAX_COUNT = 4_000_000


class CasError(Exception):
    """A strat model could not be read. Carries a sentence, not a traceback."""


# ---------------------------------------------------------------------------
# result types


@dataclass
class CasMaterial:
    """One material: the texture a mesh is painted with, and its two colours."""

    #: Compatibility field for legacy decoded data. External texture entries
    #: have an embedded-image flag, not a material name; writers require "".
    name: str = ""
    #: the path as the file writes it, backslashes and all:
    #: ``textures\\#banner_symbol_wales.tga``. Some mods lead with a backslash.
    texture: str = ""
    diffuse: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    specular: Tuple[float, float, float] = (0.0, 0.0, 0.0)

    @property
    def texture_name(self) -> str:
        """Just the file name, for looking the texture up next to the model."""
        return self.texture.replace("\\", "/").rsplit("/", 1)[-1]


@dataclass
class CasObject:
    """One named mesh in the scene, with its own vertices and its own material."""

    name: str
    #: 3ds-max user properties, verbatim. Usually empty; ``barrel.cas`` writes
    #: 227 bytes of ``Mass = 0.000000`` and friends.
    properties: str = ""
    skinned: bool = False
    #: index into :attr:`CasScene.materials`, or ``None`` where the file says -1
    material: Optional[int] = None
    positions: array = field(default_factory=lambda: array("f"))
    normals: array = field(default_factory=lambda: array("f"))
    #: two per vertex, or empty when the object's UV flag is clear
    uvs: array = field(default_factory=lambda: array("f"))
    #: one per vertex, ``0xAABBGGRR`` as the file writes it, or empty
    colours: array = field(default_factory=lambda: array("I"))
    #: one node index per vertex on a skinned object, empty otherwise
    bones: array = field(default_factory=lambda: array("I"))
    #: only on the skin over a joint (chunk 3): each vertex's second bone, and
    #: the share, 0 to 1, that is :attr:`bones`' own; the rest is this one's
    other_bones: array = field(default_factory=lambda: array("I"))
    weights: array = field(default_factory=lambda: array("f"))
    indices: array = field(default_factory=lambda: array("H"))

    @property
    def kind(self) -> int:
        """The chunk this mesh is written in."""
        return JOINT_MESHES if self.weights else SKINNED_MESHES if self.skinned else STATIC_MESHES

    @property
    def vertices(self) -> int:
        return len(self.positions) // 3

    @property
    def triangles(self) -> int:
        return len(self.indices) // 3


@dataclass
class CasScene:
    """A decoded strat model: its nodes, its meshes and its materials."""

    source: str
    version: float = 0.0
    #: seconds the scene's animation runs for, from the header
    length: float = 0.0
    #: node names in file order, ``Scene Root`` first
    nodes: List[str] = field(default_factory=list)
    #: parent node index per node; the root's is ``-1``
    parents: List[int] = field(default_factory=list)
    #: each node's pivot, 3 floats per node
    pivots: array = field(default_factory=lambda: array("f"))
    #: the animation's key times in seconds, starting at 0.0
    key_times: array = field(default_factory=lambda: array("f"))
    #: bytes of baked animation keys between the node records and the pivots;
    #: 0 for the plain model every settlement is (Phase 75)
    baked_keys: int = 0
    objects: List[CasObject] = field(default_factory=list)
    materials: List[CasMaterial] = field(default_factory=list)
    #: anything read but not understood, said out loud rather than swallowed
    notes: List[str] = field(default_factory=list)

    @property
    def vertices(self) -> int:
        return sum(o.vertices for o in self.objects)

    @property
    def triangles(self) -> int:
        return sum(o.triangles for o in self.objects)

    def textures(self) -> List[str]:
        """Every texture the scene names, in material order, without repeats."""
        out: List[str] = []
        for m in self.materials:
            if m.texture and m.texture not in out:
                out.append(m.texture)
        return out

    def summary(self) -> str:
        return (f"{Path(self.source).name}: {len(self.objects)} meshes, "
                f"{self.vertices} vertices, {self.triangles} triangles, "
                f"{len(self.nodes)} nodes, {len(self.materials)} materials")


# ---------------------------------------------------------------------------
# the cursor


class _Reader:
    """A bounded cursor over the file, so a bad count is a sentence not a crash."""

    def __init__(self, data: bytes, source: str):
        self.d = data
        self.p = 0
        self.source = source

    def fail(self, why: str) -> "CasError":
        return CasError(f"{Path(self.source).name}: {why}")

    def need(self, n: int) -> None:
        if n < 0 or self.p + n > len(self.d):
            raise self.fail(_i18n.msg("eng.cas.ran_off_the_end_at_byte", "ran off the end at byte {p:,} wanting {n:,} more of {d_n:,}", p=self.p, n=n, d_n=len(self.d)))

    def u16(self) -> int:
        self.need(2)
        v, = struct.unpack_from("<H", self.d, self.p)
        self.p += 2
        return v

    def u32(self) -> int:
        self.need(4)
        v, = struct.unpack_from("<I", self.d, self.p)
        self.p += 4
        return v

    def f32(self) -> float:
        self.need(4)
        v, = struct.unpack_from("<f", self.d, self.p)
        self.p += 4
        return v

    def u8(self) -> int:
        self.need(1)
        v = self.d[self.p]
        self.p += 1
        return v

    def count(self, what: str) -> int:
        n = self.u32()
        if n > MAX_COUNT:
            raise self.fail(_i18n.msg("eng.cas.says_n_which_is_not_a", "{what} says {n:,}, which is not a real count", what=what, n=n))
        return n

    def floats(self, n: int) -> array:
        self.need(n * 4)
        a = array("f")
        a.frombytes(self.d[self.p:self.p + n * 4])
        self.p += n * 4
        return a

    def u16s(self, n: int) -> array:
        self.need(n * 2)
        a = array("H")
        a.frombytes(self.d[self.p:self.p + n * 2])
        self.p += n * 2
        return a

    def u32s(self, n: int) -> array:
        self.need(n * 4)
        a = array("I")
        a.frombytes(self.d[self.p:self.p + n * 4])
        self.p += n * 4
        return a

    def text(self) -> str:
        """A length-prefixed string. The length counts the NUL it ends with."""
        n = self.count("a string length")
        if n == 0:
            return ""
        self.need(n)
        raw = self.d[self.p:self.p + n]
        self.p += n
        return raw.rstrip(b"\x00").decode("latin-1")

    def cstring(self) -> str:
        """A bare NUL-terminated string - how a material writes its two."""
        end = self.d.find(b"\x00", self.p)
        if end < 0:
            raise self.fail(_i18n.msg("eng.cas.a_string_starting_at_byte_p", "a string starting at byte {p:,} never ends", p=self.p))
        out = self.d[self.p:end].decode("latin-1")
        self.p = end + 1
        return out

    def skip(self, n: int) -> bytes:
        self.need(n)
        out = self.d[self.p:self.p + n]
        self.p += n
        return out


def _remember(r, owner, key, read):
    """Retain spelling/padding and float bits alongside a decoded value."""
    start = r.p
    value = read()
    owner._wire[key] = (pickle.dumps(value), r.d[start:r.p])
    return value


def _signature(scene):
    values = asdict(scene)
    values.pop("source", None)
    values.pop("notes", None)
    return pickle.dumps(values)


# ---------------------------------------------------------------------------
# the header and the node hierarchy


def _read_header(r: _Reader, out: CasScene) -> None:
    """Version, scene length, node hierarchy and key times."""
    out._wire = {"nodes": [], "chunks": [], "partial": False}
    out.version = r.f32()
    if not MIN_VERSION <= out.version <= MAX_VERSION:
        raise r.fail(_i18n.msg("eng.cas.opens_with_version_g_which_is", "opens with {version:g}, which is not a .cas version (the installed set runs {MIN_VERSION:g} to {MAX_VERSION:g})", version=out.version, MIN_VERSION=MIN_VERSION, MAX_VERSION=MAX_VERSION))
    r.skip(8)                                   # 38 and 9, constant everywhere
    r.skip(4)                                   # 0, constant everywhere
    out.length = r.f32()
    r.p = NODE_COUNT_AT - 8                     # over the two RGB triples
    while r.u32() and r.u32():                  # a chunk's size and its kind: the nodes are kind 0
        size, _log = struct.unpack_from("<II", r.d, r.p - 8)
        r.skip(max(size, 8) - 8)
    node_at = r.p
    out._wire["prefix"] = r.d[:node_at]
    nodes = r.count("the node count")
    lay = _layout(out.version)
    out._wire["pad"] = r.skip(lay.pad)           # preserve exporter padding
    out.parents = [-1] + [r.u32() for _ in range(max(nodes - 1, 0))]
    keys = r.count("the key count")
    out.key_times = r.floats(keys)

    # Phase 75. A node's record after its name is what casanim reads in an
    # animation: rotation and position key counts, their offsets into one key
    # block, a zero, and the bone's properties string (the "25 bytes" when that
    # string is empty). A model with a baked animation - ROCSS's diplomat and
    # 79 more - fills them in, and the key block then sits between the node
    # records and the pivots. Read as a fixed 25 bytes, the pivots came out of
    # the keys and the chunk list after them read as a size in the billions.
    block = 0
    for _ in range(nodes):
        name_start = r.p
        out.nodes.append(r.text())
        name_end = r.p
        nrot, npos, roff, poff, zero = struct.unpack_from("<5I", r.skip(20), 0)
        if lay.node_props:
            r.text()                            # the bone's properties
        out._wire["nodes"].append((out.nodes[-1], r.d[name_start:name_end], r.d[name_end:r.p]))
        if nrot > len(out.key_times) or npos > len(out.key_times) or zero:
            raise r.fail(_i18n.msg("eng.cas.node_has_rotation_and_position_keys", "node {nodes} has {nrot} rotation and {npos} position keys of the file's {key_times_n}", nodes=repr(out.nodes[-1]), nrot=nrot, npos=npos, key_times_n=len(out.key_times)))
        block += nrot * ROT_BYTES + npos * POS_BYTES
    out._wire["keys"] = r.skip(block)
    if block:
        out.baked_keys = block
    out.pivots = r.floats(nodes * 3)
    out._wire["skeleton_size"] = r.p - (node_at - 8)

    bad = [p for p in out.parents[1:] if not 0 <= p < nodes]
    if bad:
        raise r.fail(_i18n.msg("eng.cas.the_parent_table_points_at_nodes", "the parent table points at nodes {bad} of {nodes} - the header is not being read where it really is", bad=bad[:4], nodes=nodes))


# ---------------------------------------------------------------------------
# the chunks


def _read_object(r: _Reader, kind: int, out: CasScene) -> CasObject:
    """One mesh: its name, its counts, and the arrays those counts size."""
    obj = CasObject(name="", skinned=(kind != STATIC_MESHES))
    obj._wire = {}
    obj.name = _remember(r, obj, "name", r.text)
    lay = _layout(out.version)
    if lay.object_props:
        obj.properties = _remember(r, obj, "properties", r.text)
    header_at = r.p
    if lay.group and not obj.skinned:
        r.text()
    if kind == JOINT_MESHES and not lay.joint_each:
        joint = r.u32()
        header_at = r.p
    r.skip(lay.header[obj.skinned])
    obj._wire["header"] = r.d[header_at:r.p]
    obj._wire["layout"] = lay
    verts = r.u16()
    faces = r.u16()
    has_uvs = r.u8()
    has_colours = r.u8()
    obj._wire["flags"] = (has_uvs, has_colours)
    if has_uvs > 1 or has_colours > 1:
        raise r.fail(_i18n.msg("eng.cas.mesh_says_its_uv_flag_is", "mesh {name} says its UV flag is {has_uvs} and its colour flag is {has_colours}; both are 0 or 1 in every file measured, so the record is not where we think", name=repr(obj.name), has_uvs=has_uvs, has_colours=has_colours))

    if kind == SKINNED_MESHES:
        obj.bones = r.u32s(verts)
    obj.positions = r.floats(verts * 3)
    if kind == JOINT_MESHES and lay.joint_each:
        obj.weights = _remember(r, obj, "weights", lambda: array("f", [1 - w for w in r.floats(verts)]))
        obj.other_bones = r.u32s(verts)
        obj.bones = r.u32s(verts)
    elif kind == JOINT_MESHES:
        if joint >= len(out.nodes):
            raise r.fail(_i18n.msg("eng.cas.mesh_weights_vertices_to_node_of", "mesh {name} weights vertices to node {stray} of {nodes_n}", name=repr(obj.name), stray=joint, nodes_n=len(out.nodes)))
        obj.weights = r.floats(verts)
        obj.other_bones = array("I", [max(out.parents[joint], 0)]) * verts
        obj.bones = array("I", [joint]) * verts
    obj.normals = r.floats(verts * 3)
    obj.indices = r.u16s(faces * 3)
    material = r.u32()
    obj.material = None if material == NO_MATERIAL else material
    if has_uvs:
        obj.uvs = r.floats(verts * 2)
    if has_colours:
        obj.colours = r.u32s(verts)
    obj._wire["tail"] = r.skip(lay.tail)          # exporter object terminator

    if verts and obj.indices and max(obj.indices) >= verts:
        raise r.fail(_i18n.msg("eng.cas.mesh_indexes_vertex_of", "mesh {name} indexes vertex {max} of {verts}", name=repr(obj.name), max=max(obj.indices), verts=verts))
    if obj.bones:
        stray = [b for b in obj.bones if b >= len(out.nodes)]
        if stray:
            out.notes.append(_i18n.msg("eng.cas.mesh_weights_vertices_to_node_of", "mesh {name} weights vertices to node {stray} of {nodes_n}", name=repr(obj.name), stray=stray[0], nodes_n=len(out.nodes)))
    return obj


def _read_meshes(r: _Reader, kind: int, end: int, out: CasScene) -> None:
    """Every mesh in one chunk, and what to do when one of them will not read.

    **A chunk that goes wrong loses that chunk and not the file.** Chunk sizes
    are absolute, so the next chunk's offset is known whatever happens inside
    this one: a mesh that will not parse stops this list, puts the decoder's
    own sentence in :attr:`CasScene.notes`, and the walk carries on at the
    chunk's end. Four settlement models in Third Age Reforged need that -
    ``se_fort`` and the three dwarven cities each open with a
    ``CaozSceneCustomAttribNode``, a 3ds-max scene-attribute holder rather than
    a mesh, whose record is a length nothing in the file states. Refusing the
    whole file over it would lose the meshes that did read and the materials
    after them, which is a worse answer than a named warning.
    """
    count = r.count("an object count")
    for i in range(count):
        try:
            obj = _read_object(r, kind, out)
            obj._chunk = len(out._wire["chunks"])
            out.objects.append(obj)
        except CasError as exc:
            out._wire["partial"] = True
            out.notes.append(_i18n.msg("eng.cas.mesh_of_in_the_chunk_and", "{split} - mesh {x} of {count} in the {kind_name} chunk and every mesh after it was left out", split=str(exc).split(': ', 1)[-1], x=i + 1, count=count, kind_name=_kind_name(kind)))
            r.p = end
            return
    want = _layout(out.version).trailer[kind != STATIC_MESHES]
    if r.p + want != end:
        out._wire["partial"] = True
        out.notes.append(_i18n.msg("eng.cas.the_chunk_ends_at_byte_end", "the {kind_name} chunk ends at byte {end:,} and its {count} meshes end at {p:,}, {x:+,} bytes out - what was read may not be the whole of it", kind_name=_kind_name(kind), end=end, count=count, p=r.p, x=end - r.p - want))
    out._wire["chunk_tail"] = r.d[r.p:end]
    r.p = end


def _kind_name(kind: int) -> str:
    return "static mesh" if kind == STATIC_MESHES else "skinned mesh"


def _looks_like_path(text: str) -> bool:
    """Whether a material's second string is a file path and not raw bytes."""
    return (text.isprintable() and len(text) > 4
            and text.lower().rsplit(".", 1)[-1] in ("tga", "dds", "png", "bmp"))


def _read_materials(r: _Reader, end: int, out: CasScene) -> None:
    """The material list: a name, a texture path, and two colours each.

    The leading uint32 says whether texture data follows. For an external
    sheet it is followed by a zero embedded-image byte and the NUL-terminated
    texture path. The compatibility ``name`` string consumes that zero byte;
    it is not a writable material name. Embedded data remains opaque, and
    partially decoded material records can only be serialized unchanged.
    A clear leading flag goes straight to the colours, with no texture bytes.

    The 29 bytes past the two colours are three more triples and a scalar, and
    are not decoded. They are skipped by length and the chunk is required to
    close on them, so a file that writes something else says so.
    """
    count = r.count("a material count")
    for _ in range(count):
        named = r.u32()
        mat = CasMaterial()
        mat._wire = {"named": named}
        mat._chunk = len(out._wire["chunks"])
        if named:
            mat.name = _remember(r, mat, "name", r.cstring)
            mat.texture = _remember(r, mat, "texture", r.cstring)
            if mat.texture and not _looks_like_path(mat.texture):
                # The 22 tree models in Reference/ EMBED their bitmap in this
                # chunk - one of them is 262,253 bytes for a 256x256 sheet -
                # instead of naming a file, and the strings around it do not
                # read as a name and a path. Their geometry is fine and their
                # texture is not a path at all, so it is dropped by name rather
                # than handed to a renderer that would go looking for it.
                out.notes.append(_i18n.msg("eng.cas.material_names_which_is_not_a", "material {materials_n} names {texture}, which is not a texture path - this material's sheet is inside the file rather than beside it", materials_n=len(out.materials), texture=repr(mat.texture[:24])))
                out._wire["partial"] = True
                mat.texture = ""
        mat.diffuse = _remember(r, mat, "diffuse", lambda: tuple(r.floats(4)))
        mat.specular = _remember(r, mat, "specular", lambda: tuple(r.floats(3)))
        mat._wire["tail"] = r.skip(MATERIAL_TAIL)
        out.materials.append(mat)
    if r.p != end:
        out._wire["partial"] = True
        out.notes.append(_i18n.msg("eng.cas.the_material_chunk_has_x_bytes", "the material chunk has {x:+,} bytes after its {count} materials that this reader does not read", x=end - r.p, count=count))
    out._wire["chunk_tail"] = r.d[r.p:end]
    r.p = end


def _read_chunks(r: _Reader, out: CasScene) -> None:
    while r.p < len(r.d):
        start = r.p
        if start + 8 > len(r.d):
            out._wire["trailing"] = r.d[start:]
            out.notes.append(_i18n.msg("eng.cas.bytes_after_the_last_chunk_too", "{x} bytes after the last chunk, too few to be another one", x=len(r.d) - start))
            return
        size = r.u32()
        kind = r.u32()
        if size < 8 or start + size > len(r.d):
            raise r.fail(_i18n.msg("eng.cas.the_chunk_at_byte_start_says", "the chunk at byte {start:,} says it is {size:,} bytes of the {d_n:,} in the file", start=start, size=size, d_n=len(r.d)))
        end = start + size
        out._wire["chunk_tail"] = b""
        if kind in MESHES:
            _read_meshes(r, kind, end, out)
        elif kind == MATERIALS:
            _read_materials(r, end, out)
        else:
            if kind not in ALWAYS_EMPTY and (kind != 7 or size > 12):
                out.notes.append(_i18n.msg("eng.cas.chunk_kind_at_byte_start_is", "chunk kind {kind} at byte {start:,} is not one of the five this format writes; {size:,} bytes skipped", kind=kind, start=start, size=size))
            elif size > 20:
                out.notes.append(_i18n.msg("eng.cas.chunk_kind_is_size_bytes_and", "chunk kind {kind} is {size:,} bytes and is empty in every file measured", kind=kind, size=size))
            r.p = end
        out._wire["chunks"].append((kind, r.d[start:end], out._wire.pop("chunk_tail", b"")))
        r.p = end


# ---------------------------------------------------------------------------
# the front door


def read_cas(path) -> CasScene:
    """Decode a strat-map model. Raises :class:`CasError` with a sentence."""
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise CasError(_i18n.msg("eng.cas.could_not_be_read", "{name} could not be read: {exc}", name=path.name, exc=exc)) from exc
    return read_cas_bytes(data, str(path))


def read_cas_bytes(data: bytes, source: str) -> CasScene:
    """The same, from bytes already in hand - which is what the tests hold."""
    if mesh.probe_bytes(data) != "cas":
        found = mesh.probe_bytes(data)
        if found == "mesh":
            raise CasError(_i18n.msg("eng.cas.is_a_battle_mesh_not_a", "{name} is a battle .mesh, not a strat-map .cas - unittransfer.mesh reads that one", name=Path(source).name))
        raise CasError(_i18n.msg("eng.cas.is_not_a_medieval_ii_model", "{name} is not a Medieval II model file (first bytes: {x})", name=Path(source).name, x=data[:8].hex(' ') or 'empty'))
    out = CasScene(source=source)
    r = _Reader(data, source)
    _read_header(r, out)
    _read_chunks(r, out)
    for obj in out.objects:
        if obj.material is not None and obj.material >= len(out.materials):
            out.notes.append(_i18n.msg("eng.cas.mesh_asks_for_material_of", "mesh {name} asks for material {material} of {materials_n}", name=repr(obj.name), material=obj.material, materials_n=len(out.materials)))
            out._wire["partial"] = True
            obj.material = None
    out._wire["original"] = bytes(data)
    out._wire["baseline"] = _signature(out)
    out._wire["hierarchy"] = (list(out.nodes), list(out.parents), out.key_times.tobytes())
    return out


# ---------------------------------------------------------------------------
# lossless model serialization


def _numbers(values, code):
    """Pack arrays explicitly little endian, including on big endian hosts."""
    result = array(code, values)
    if sys.byteorder != "little":
        result.byteswap()
    return result.tobytes()


def _encoded(owner, key, value, encode):
    old = getattr(owner, "_wire", {}).get(key)
    if old is not None and old[0] == pickle.dumps(value):
        return old[1]
    return encode(value)


def _text_bytes(value, counted=True):
    if not isinstance(value, str) or "\x00" in value:
        raise CasError(_i18n.msg("eng.cas.w_text_nul", "a name in a .cas is text with no NUL in it"))
    try:
        raw = value.encode("latin-1") + b"\x00"
    except UnicodeEncodeError as exc:
        raise CasError(_i18n.msg("eng.cas.w_text_latin1", "{value} has a character a .cas cannot hold (it is written in Latin-1)", value=repr(value))) from exc
    if len(raw) > MAX_COUNT:
        raise CasError(_i18n.msg("eng.cas.w_text_long", "a name of {n:,} characters is longer than the reader takes", n=len(value)))
    return (struct.pack("<I", len(raw)) if counted else b"") + raw


def _validate_write(scene):
    """Refuse a scene the game, or this module's own reader, could not open."""
    def require(condition, message):
        if not condition:
            raise CasError(message)

    def integer(value, low, high):
        return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high

    def floats(values, label):
        try:
            valid = all(math.isfinite(v) and abs(v) <= 3.4028234663852886e38 for v in values)
        except (TypeError, ValueError, OverflowError):
            valid = False
        require(valid, _i18n.msg("eng.cas.w_float_out_of_range", "{label} holds a number that is not finite or does not fit a 32-bit float", label=label))

    version = scene.version or 3.2
    require(math.isfinite(version) and struct.unpack('<f', struct.pack('<f', 3.02))[0] <= version <= MAX_VERSION,
            _i18n.msg("eng.cas.w_version", "version {version:g} cannot be written: the writer knows the 3.02 to {MAX_VERSION:g} layout", version=version, MAX_VERSION=MAX_VERSION))
    floats([scene.length], "the scene length")
    n = len(scene.nodes)
    require(0 < n <= MAX_COUNT, _i18n.msg("eng.cas.w_node_count", "a model needs at least one node, and has {n:,}", n=n))
    require(len(scene.parents) == n and scene.parents[0] == -1,
            _i18n.msg("eng.cas.w_parent_table", "the parent table needs one entry per node, the root's -1"))
    for i, parent in enumerate(scene.parents[1:], 1):
        require(integer(parent, 0, n - 1) and parent != i,
                _i18n.msg("eng.cas.w_parent_index", "node {node} names parent {parent}, which is not another node", node=repr(scene.nodes[i]), parent=parent))
    for start in range(n):
        visited, cursor = set(), start
        while cursor != -1:
            require(cursor not in visited, _i18n.msg("eng.cas.w_parent_cycle", "the parent table goes round in a circle at node {node}", node=repr(scene.nodes[cursor])))
            visited.add(cursor)
            cursor = scene.parents[cursor]
    require(len(scene.pivots) == n * 3, _i18n.msg("eng.cas.w_pivots", "{pivots_n} pivot numbers for {n} nodes; each node takes three", pivots_n=len(scene.pivots), n=n))
    floats(scene.pivots, "the pivots")
    require(len(scene.key_times) <= MAX_COUNT, _i18n.msg("eng.cas.w_key_count", "{key_times_n:,} key times is more than the reader takes", key_times_n=len(scene.key_times)))
    floats(scene.key_times, "the key times")
    require(all(b >= a for a, b in zip(scene.key_times, scene.key_times[1:])),
            _i18n.msg("eng.cas.w_key_order", "the key times go backwards"))
    require(len(scene.objects) <= MAX_COUNT and len(scene.materials) <= MAX_COUNT,
            _i18n.msg("eng.cas.w_too_many", "{objects_n:,} meshes and {materials_n:,} materials is more than the reader takes", objects_n=len(scene.objects), materials_n=len(scene.materials)))
    for obj in scene.objects:
        name = repr(obj.name)
        require(len(obj.positions) % 3 == 0, _i18n.msg("eng.cas.w_positions", "mesh {name} has positions that are not whole triples", name=name))
        v = obj.vertices
        require(v <= 65535, _i18n.msg("eng.cas.w_vertex_limit", "mesh {name} has {v:,} vertices; a .cas mesh holds 65,535", name=name, v=v))
        require(len(obj.indices) % 3 == 0 and obj.triangles <= 65535,
                _i18n.msg("eng.cas.w_triangles", "mesh {name} has more than 65,535 triangles, or a triangle short of its three corners", name=name))
        require(len(obj.normals) == v * 3, _i18n.msg("eng.cas.w_normals", "mesh {name} needs one normal per vertex", name=name))
        require(len(obj.uvs) in (0, v * 2), _i18n.msg("eng.cas.w_uvs", "mesh {name} has UVs for some of its vertices and not others", name=name))
        require(len(obj.colours) in (0, v), _i18n.msg("eng.cas.w_colour_count", "mesh {name} has colours for some of its vertices and not others", name=name))
        require(all(integer(c, 0, 0xffffffff) for c in obj.colours),
                _i18n.msg("eng.cas.w_colour_value", "mesh {name} has a vertex colour that is not a 32-bit number", name=name))
        require(all(integer(i, 0, v - 1) for i in obj.indices), _i18n.msg("eng.cas.w_index", "mesh {name} has a triangle on a vertex it has not got", name=name))
        require(len(obj.bones) == (v if obj.skinned else 0) and len(obj.weights) in (0, len(obj.bones))
                and len(obj.other_bones) == len(obj.weights), _i18n.msg("eng.cas.w_bone_count", "mesh {name} needs one bone per vertex when skinned and none when not", name=name))
        require(all(integer(b, 0, n - 1) for b in (*obj.bones, *obj.other_bones)), _i18n.msg("eng.cas.w_bone", "mesh {name} ties a vertex to a node the model has not got", name=name))
        require(obj.material is None or integer(obj.material, 0, len(scene.materials) - 1),
                _i18n.msg("eng.cas.w_material", "mesh {name} names material {material} of {materials_n}", name=name, material=obj.material, materials_n=len(scene.materials)))
        for values, label in ((obj.positions, "positions"), (obj.normals, "normals"), (obj.uvs, "UVs"), (obj.weights, "weights")):
            floats(values, _i18n.msg("eng.cas.w_mesh_label", "mesh {name}'s {label}", name=name, label=label))
    for mat in scene.materials:
        require(not mat.name, _i18n.msg("eng.cas.w_material_name", "external CAS textures have no material-name field; keep the material name empty"))
        require(len(mat.diffuse) == 4 and len(mat.specular) == 3,
                _i18n.msg("eng.cas.w_material_colours", "material {name} needs four diffuse and three specular numbers", name=repr(mat.name)))
        floats(mat.diffuse, "a diffuse colour")
        floats(mat.specular, "a specular colour")


def _write_object(obj, lay):
    wire = getattr(obj, "_wire", {})
    # what was read is written back to the version it was read from only
    same = wire.get("layout") == lay
    header = wire["header"] if same else b""
    if not same:
        # Static objects carry an identity quaternion after a zero field;
        # skinned objects' transform block is zero in the measured exporter.
        if lay.group and not obj.skinned:
            header = _text_bytes("")
        header += (b"\0" * 16 + struct.pack("<f", 1.0) + b"\0" * 12 if lay.header[obj.skinned] == 32
                   else b"\0" * lay.header[obj.skinned])
    joint, blend = b"", b""
    if obj.weights and lay.joint_each:
        blend = (_encoded(obj, "weights", obj.weights, lambda v: _numbers([1 - w for w in v], "f"))
                 + _numbers(obj.other_bones, "I") + _numbers(obj.bones, "I"))
    elif obj.weights:
        joint, blend = _numbers(obj.bones[:1], "I"), _numbers(obj.weights, "f")
    flags = wire.get("flags", (0, 0)) if obj.vertices == 0 else (bool(obj.uvs), bool(obj.colours))
    out = [_encoded(obj, "name", obj.name, _text_bytes),
           _encoded(obj, "properties", obj.properties, _text_bytes) if lay.object_props else b"",
           joint, header,
           struct.pack("<HHBB", obj.vertices, obj.triangles, *flags)]
    if obj.skinned and not obj.weights:
        out.append(_numbers(obj.bones, "I"))
    out += [_numbers(obj.positions, "f"), blend, _numbers(obj.normals, "f"),
            _numbers(obj.indices, "H"), struct.pack("<I", NO_MATERIAL if obj.material is None else obj.material),
            _numbers(obj.uvs, "f"), _numbers(obj.colours, "I"),
            wire["tail"] if same else b"\0" * lay.tail]
    return b"".join(out)


def _write_material(mat):
    wire = getattr(mat, "_wire", {})
    named = wire.get("named", 1 if mat.name or mat.texture else 0)
    if mat.name or mat.texture:
        named = named or 1
    out = [struct.pack("<I", named)]
    if named:
        out += [_encoded(mat, "name", mat.name, lambda v: _text_bytes(v, False)),
                _encoded(mat, "texture", mat.texture, lambda v: _text_bytes(v, False))]
    out += [_encoded(mat, "diffuse", mat.diffuse, lambda v: _numbers(v, "f")),
            _encoded(mat, "specular", mat.specular, lambda v: _numbers(v, "f")),
            wire.get("tail", b"\0" * 28 + b"\1")]
    return b"".join(out)


def write_cas(scene: CasScene) -> bytes:
    """Serialize a CAS model without writing a file or touching ``source``.

    Parsed scenes retain exporter settings, animation records, opaque object
    and material fields, unknown chunks and padding. Known geometry, strings,
    pivots and material fields are encoded afresh; unchanged spellings and
    float bit patterns survive exactly. A partially decoded scene can only be
    written unchanged, because editing its visible subset could destroy data
    whose layout is unknown. Baked animation tracks are preserved, not edited;
    their hierarchy/key-time table cannot change here (use casanim for that).

    Fresh scenes use version 3.2 when ``version`` is zero and the measured
    static/skinned exporter defaults. Positions remain in CAS coordinates and
    skinned vertices remain relative to their single weighted bone.
    """
    wire = getattr(scene, "_wire", {})
    unchanged = wire.get("baseline") == _signature(scene)
    if wire.get("partial"):
        if not unchanged:
            raise CasError(_i18n.msg("eng.cas.w_partial", "{name} was only partly read, so it can be written back unchanged and not edited: the part not understood would be lost", name=Path(scene.source).name or "the model"))
        # No reconstruction of a partial record is possible. This is the only
        # passthrough path; complete scenes always serialize their records.
        return wire["original"]
    if not unchanged:
        _validate_write(scene)
    keys = wire.get("keys", b"")
    if scene.baked_keys != len(keys):
        raise CasError(_i18n.msg("eng.cas.w_baked_keys", "the model writer keeps the baked animation keys as they were read; it cannot add or resize them"))
    if keys and wire.get("hierarchy") != (list(scene.nodes), list(scene.parents), _numbers(scene.key_times, "f")):
        raise CasError(_i18n.msg("eng.cas.w_baked_hierarchy", "this model carries baked animation, so its nodes and key times cannot change here (casanim edits those)"))
    try:
        version = scene.version or 3.2
        lay = _layout(version)
        prefix = bytearray(wire.get("prefix", bytes.fromhex(
            "000000002600000009000000000000000000000001000000000000000000000100000000000000000000f107000000000000")))
        struct.pack_into("<f", prefix, 0, version)
        struct.pack_into("<f", prefix, 16, scene.length)
        out = [bytes(prefix), struct.pack("<I", len(scene.nodes)), wire.get("pad", b"").ljust(lay.pad, b"\0")[:lay.pad],
               _numbers(scene.parents[1:], "I"), struct.pack("<I", len(scene.key_times)), _numbers(scene.key_times, "f")]
        old_nodes = wire.get("nodes", [])
        for i, name in enumerate(scene.nodes):
            old = old_nodes[i] if i < len(old_nodes) else None
            out += [old[1] if old and old[0] == name else _text_bytes(name),
                    (old[2] if old else b"\0" * 20)[:None if lay.node_props else 20]]
            if lay.node_props and (not old or len(old[2]) == 20):
                out.append(_text_bytes(""))
        out += [keys, _numbers(scene.pivots, "f")]
        # The last eight prefix bytes start the skeleton chunk (size, kind 0).
        # Preserve a noncanonical original declaration unless its layout grows.
        skeleton_size = sum(map(len, out)) - (len(prefix) - 8)
        if not wire or skeleton_size != wire.get("skeleton_size", skeleton_size):
            struct.pack_into("<I", prefix, len(prefix) - 8, skeleton_size)
            out[0] = bytes(prefix)
        chunks = list(wire.get("chunks", []))
        kinds = [c[0] for c in chunks]
        for kind in (*MESHES, MATERIALS):
            needed = (any(o.kind == kind for o in scene.objects)
                      if kind != MATERIALS else bool(scene.materials))
            if kind not in kinds and (not wire or needed):
                # Keep even empty categories in fresh scene exports.
                tail = b"\0" * lay.trailer[kind != STATIC_MESHES] if kind != MATERIALS else b""
                chunks.append((kind, b"", tail))
                kinds.append(kind)
        if not wire:
            chunks += [(kind, struct.pack("<II", 16, kind) + b"\0" * 8, b"") for kind in ALWAYS_EMPTY]
            rank = {kind: i for i, kind in enumerate((1, 2, 3, 8, 10, 5))}
            chunks.sort(key=lambda item: rank[item[0]])
        last = {kind: i for i, (kind, _, _) in enumerate(chunks)}
        material_members = {}
        material_cursor = 0
        for i, (kind, raw, _tail) in enumerate(chunks):
            if kind != MATERIALS:
                continue
            count = (len(scene.materials) - material_cursor if i == last[MATERIALS]
                     else struct.unpack_from('<I', raw, 8)[0])
            material_members[i] = scene.materials[material_cursor:material_cursor + count]
            material_cursor += len(material_members[i])
        def belongs(item, kind, i):
            original = getattr(item, "_chunk", -1)
            target = original if 0 <= original < len(chunks) and chunks[original][0] == kind else last[kind]
            return target == i
        for i, (kind, raw, tail) in enumerate(chunks):
            if kind in MESHES:
                members = [o for o in scene.objects if o.kind == kind and belongs(o, kind, i)]
                # A version change may alter the known static trailer width.
                if len(tail) != lay.trailer[kind != STATIC_MESHES]:
                    tail = b"\0" * lay.trailer[kind != STATIC_MESHES]
                # Known exporter trailers repeat the mesh count. The shorter
                # static ones and unrecognized source bytes remain opaque.
                count_at = 2 if kind == STATIC_MESHES else 0
                if len(tail) == count_at + 4:
                    old_count = struct.unpack_from("<I", raw, 8)[0] if raw else None
                    if not raw or struct.unpack_from("<I", tail, count_at)[0] == old_count:
                        tail = tail[:count_at] + struct.pack("<I", len(members))
                payload = struct.pack("<I", len(members)) + b"".join(_write_object(o, lay) for o in members) + tail
            elif kind == MATERIALS:
                members = material_members[i]
                payload = struct.pack("<I", len(members)) + b"".join(_write_material(m) for m in members) + tail
            else:
                out.append(raw)
                continue
            out.append(struct.pack("<II", len(payload) + 8, kind) + payload)
        out.append(wire.get("trailing", b""))
        return b"".join(out)
    except (ValueError, TypeError, OverflowError, struct.error) as exc:
        raise CasError(_i18n.msg("eng.cas.w_encode", "the model could not be written: {exc}", exc=exc)) from exc


# ---------------------------------------------------------------------------
# what the viewer asks for


# ---------------------------------------------------------------------------
# the bind pose (Phase 75)
#
# A skinned mesh's vertices are stored around 0,0,0, each one relative to the
# bone it is weighted to, and "moved to position by the skeleton" (Wilddog,
# IWTE's author, 2026-09-23). Drawn as stored, a character is its pieces piled
# on the origin. Every node's pivot is its position relative to its parent, so
# the bone's place is its pivots chained from the Scene Root, and a vertex's is
# that plus its own. Measured on every character model installed: ROCSS's
# assassin goes from 0.66 x 0.69 of pile to a figure 1.85 tall with a 1.81 arm
# span, the T-pose the animations start from; all 66 skinned models in ROCSS
# and 195 in DaC carry pivots of their own. Every static model - the
# settlements, the resources, the banners - has all its pivots at zero and
# no bone per vertex, so nothing here moves one of them.


def bind_world(scene: CasScene, skeleton: Optional[CasScene] = None
               ) -> List[Tuple[float, float, float]]:
    """Each node's position, its pivots chained from the root.

    ``skeleton`` is another scene to take the pivots from, by node name, for a
    model whose own hierarchy carries none (a unit's skeleton is often in a
    ``.cas`` of its own); a node it does not name keeps the model's own.
    A parent table that loops is cut where it loops rather than followed.
    """
    n = len(scene.nodes)
    piv = [tuple(scene.pivots[3 * i:3 * i + 3]) if 3 * i + 2 < len(scene.pivots)
           else (0.0, 0.0, 0.0) for i in range(n)]
    if skeleton is not None:
        theirs = {name.lower(): i for i, name in enumerate(skeleton.nodes)}
        for i, name in enumerate(scene.nodes):
            j = theirs.get(name.lower())
            if j is not None and 3 * j + 2 < len(skeleton.pivots):
                piv[i] = tuple(skeleton.pivots[3 * j:3 * j + 3])
    world: List[Optional[Tuple[float, float, float]]] = [None] * n
    for start in range(n):
        chain, i = [], start
        while i >= 0 and world[i] is None and i not in chain:
            chain.append(i)
            i = scene.parents[i] if i < len(scene.parents) else -1
        base = world[i] if i >= 0 and world[i] is not None else (0.0, 0.0, 0.0)
        for j in reversed(chain):
            p = piv[j]
            base = (base[0] + p[0], base[1] + p[1], base[2] + p[2])
            world[j] = base
    return [w or (0.0, 0.0, 0.0) for w in world]


def has_pivots(scene: CasScene) -> bool:
    """Whether any node sits anywhere but the origin."""
    return any(abs(v) > 1e-6 for v in scene.pivots)


def is_skinned(scene: CasScene) -> bool:
    return any(o.skinned and o.bones for o in scene.objects)


def find_skeleton(path: Path, scene: CasScene) -> Optional[Tuple[Path, CasScene]]:
    """A ``.cas`` beside a skinned model with no pivots of its own that has the
    same bones and does carry them: the "actual skeleton in another .cas".

    Looked for in the model's own folder only, and taken only when it names
    every bone the model's vertices are weighted to."""
    used = {scene.nodes[b].lower() for o in scene.objects for b in set(o.bones)
            if b < len(scene.nodes)}
    folder = Path(path).parent
    try:
        others = sorted(p for p in folder.iterdir()
                        if p.suffix.lower() == ".cas" and p != Path(path))
    except OSError:
        return None
    for p in others:
        try:
            s = read_cas(p)
        except CasError:
            continue
        if has_pivots(s) and used <= {n.lower() for n in s.nodes}:
            return p, s
    return None


def hung_from(obj: CasObject) -> int:
    """The node a static mesh hangs from: a weapon from a hand, a crest from the head, its
    vertices relative to that bone. 0, the Scene Root, for everything that stands by itself.
    The turn and the place after it in the header are how the part lay in the artist's scene
    and move nothing (phase Rome 2)."""
    header = getattr(obj, "_wire", {}).get("header", b"")
    return struct.unpack_from("<I", header, len(header) - 32)[0] if not obj.skinned and len(header) >= 32 else 0


def posed_positions(obj: CasObject, world: Sequence[Tuple[float, float, float]]) -> array:
    """An object's vertices moved to their bones; one that hangs from none as it is."""
    bones = obj.bones if obj.skinned else [hung_from(obj)] * obj.vertices
    if not any(bones):
        return obj.positions
    out = array("f", obj.positions)
    for i, b in enumerate(bones):
        if b < len(world):
            x, y, z = world[b]
            out[3 * i] += x
            out[3 * i + 1] += y
            out[3 * i + 2] += z
    return out


def as_mesh(scene: CasScene, skeleton: Optional[CasScene] = None,
            pose: bool = True) -> mesh.MeshFile:
    """The scene as a :class:`~unittransfer.mesh.MeshFile`, so one viewer draws both.

    With ``pose`` (the default) a skinned object's vertices are placed by their
    bones (:func:`bind_world`, Phase 75), from ``skeleton`` when given; a
    static object is handed over as stored, which is every settlement.

    A ``.cas`` gives every mesh its own vertices and a ``.mesh`` gives all its
    groups one pool, so the objects are laid end to end and each one's indices
    are shifted by where its vertices landed. That is the only difference the
    page ever sees, and it is why :func:`unittransfer.mesh.geometry_payload`
    serves a settlement without knowing what a ``.cas`` is.

    An object with no UVs of its own gets zeros rather than being left out: the
    payload's UV array is one run over the whole pool, so a hole in it would
    slide every mesh after it onto the wrong corner of the texture.
    """
    out = mesh.MeshFile(source=scene.source, format="cas")
    out.notes = list(scene.notes)
    out.bones = list(scene.nodes)
    out.textures = scene.textures()
    any_uvs = any(o.uvs for o in scene.objects)
    world = bind_world(scene, skeleton) if pose and is_skinned(scene) else []
    if world and not has_pivots(scene) and skeleton is None:
        out.notes.append(_i18n.msg("eng.cas.its_bones_all_sit_at_the", "its bones all sit at the origin and no skeleton was found beside it, so it is drawn as stored, its pieces on top of one another"))
    # 80b: a placed skinned model carries its skin, one bone a vertex at weight
    # 1, so the viewer can play it; the four bytes a vertex are laid out as a
    # .mesh lays them (the first weight's bone third). An object with no bones
    # hangs off one node, mostly the Scene Root, which never moves. A node past 255 cannot be
    # named in a byte, so such a model is served unskinned, as before.
    skin = bool(world) and len(scene.nodes) <= 0xFF
    ids = bytearray()
    base = 0
    for obj in scene.objects:
        if skin:
            out.weights.extend((1.0, 0.0) * obj.vertices)
            bones = obj.bones if obj.skinned and len(obj.bones) == obj.vertices else [hung_from(obj)] * obj.vertices
            for b in bones:
                ids += bytes((0, 0, b if b < len(scene.nodes) else 0, 0))
        out.positions.extend(posed_positions(obj, world) if world else obj.positions)
        out.normals.extend(obj.normals)
        if any_uvs:
            out.uvs.extend(obj.uvs if obj.uvs else array("f", [0.0]) * (obj.vertices * 2))
        texture = ""
        if obj.material is not None and obj.material < len(scene.materials):
            texture = scene.materials[obj.material].texture
        out.groups.append(mesh.MeshGroup(
            name=obj.name,
            texture_group=texture,
            indices=array("H", (i + base for i in obj.indices)),
            texture=texture,
            sheets="main",
        ))
        base += obj.vertices
    if skin:
        out.bone_ids = bytes(ids)
        out.bind = world
    if base > 0xFFFF:
        raise CasError(_i18n.msg("eng.cas.its_meshes_come_to_base_vertices", "{name}: its {objects_n} meshes come to {base:,} vertices, past what 16-bit indices can name", name=Path(scene.source).name, objects_n=len(scene.objects), base=base))
    return out


#: Where a mod keeps the models the campaign map draws. ``residences`` is the
#: settlements and ``faction_variants`` under it the per-faction versions of
#: them; everything loose in ``models_strat`` is a character, a resource or a
#: faction banner.
STRAT_MODELS = "models_strat"


def list_models(data: Path) -> List[dict]:
    """Every strat model in a mod, as the picker needs it.

    Sorted so the settlements come first and the loose models after, because
    that is the order a map editor wants them: a settlement is the thing on the
    map, and a character is the thing standing next to it.
    """
    root = data / STRAT_MODELS
    if not root.is_dir():
        return []
    out = []
    for src in root.rglob("*"):
        if not src.is_file() or src.suffix.lower() != ".cas":
            continue
        rel = src.relative_to(data).as_posix()
        parts = src.relative_to(root).parts
        out.append({
            "rel": rel,
            "name": src.stem,
            "group": "/".join(parts[:-1]) or "characters and banners",
            "bytes": src.stat().st_size,
        })
    return sorted(out, key=lambda r: (r["group"] == "characters and banners",
                                      r["group"], r["name"].lower()))


def texture_path(model: Path, texture: str) -> Optional[Path]:
    """Where a material's texture really is, or ``None``.

    A ``.cas`` writes its texture the way 3ds-max saw it -
    ``textures\\NE_stone_castle.tga``, and some mods lead with a backslash -
    and it is relative to the folder the model is in, not to ``data/``. Three
    things then have to be forgiven, all of them measured on the installed set:

    * **case.** The castle names ``NE_stone_castle.tga`` and the folder holds
      ``ne_stone_castle.tga``. NTFS does not care and a zip on another machine
      would, so the lookup is case-insensitive by hand.
    * **the extension.** The game reads ``.tga`` or ``.dds`` and mods ship
      whichever; the vanilla strat folder holds both for nearly every texture.
      The game's own order is ``<name>.dds`` first, so ``walls.tga.dds``,
      and then the name as written. It never swaps the extension, so a bare
      ``walls.dds`` is not the texture and is not taken.
    * **nothing at all**, which is not an error: 31 objects have no material.

    And one thing has to be *preferred*, which is Phase 29's root. A mod's
    packer converts each ``.tga`` to a DDS named ``<name>.tga.dds`` and leaves
    the original truncated to nothing rather than deleting it, so the named
    file is there, is first in the candidate list, and is zero bytes. Measured
    on both installed mods: Divide and Conquer has 1,172 of them under
    ``data/models_strat`` and Third Age Reforged two, and 1,171 of the 1,174
    have their real DDS beside them under exactly that name. The three that do
    not are all named ``XXXX...``, the modders' own mark for a file they have
    switched off.

    So an empty candidate never wins over a later one that has bytes in it -
    taking the stub is how the strat viewer ended up drawing a bare cube. An
    empty file is still returned when it is the ONLY thing there, because
    "present and unreadable" is a fault the layers above now report and
    "absent" is not, and collapsing the two is the mistake this phase undid.

    **``<name>.tga.dds`` comes before ``<stem>.dds``**, and it used to come
    after. Four materials installed here have both, with different pictures
    in them: DaC's Amroth general drew plain steel grey because a bare
    ``amroth_general.dds`` that nothing names was taken over the
    ``amroth_general.tga.dds`` beside the stub. The model's own UVs say which
    one it was painted for: 16.7% of its triangles land on empty background
    in the bare ``.dds`` and 1.0% in the ``.tga.dds``, and Umbar's captain is
    27.3% against 1.9%. The other two (Umbar's general, ROCSS's Bulgarian
    banner) fit both alike. That is the engine's own rule for a stubbed
    ``.tga``, the name with ``.dds`` after it, and it is what
    :func:`unittransfer.icons` already calls a file's partner. Every one of
    the 7,927 materials that resolve to a file in the two mods paints.

    **And then the whole order became the game's**, the same day. A named
    ``.tga`` that is a real picture used to be taken ahead of the
    ``.tga.dds`` beside it, and the game takes the ``.tga.dds``: 864
    materials installed here have both with bytes in each (696 in Divide
    and Conquer, 168 in ROCSS, the francisca among them), and the viewer drew
    the one the game does not. The bare ``<stem>.dds`` is gone from the list
    too, because the game never looks there; one DaC material leaned on it,
    a Tauriel strat model in a stray ``models_missile/models_strat`` folder,
    and it now shows unpainted, as it does in the game.
    """
    if not texture:
        return None
    rel = texture.replace("\\", "/").lstrip("/")
    folder = model.parent
    target = folder / rel
    wanted = [target.name + ".dds", target.name]
    here = target.parent
    if not here.is_dir():
        return None
    have = {p.name.lower(): p for p in here.iterdir() if p.is_file()}
    empty = None
    for name in wanted:
        hit = have.get(name.lower())
        if hit is None:
            continue
        if _has_bytes(hit):
            return hit
        if empty is None:
            empty = hit
    return empty


def texture_rel(mod, model_rel: str, model: Path, texture: str) -> str:
    """A material's texture as a path under ``data/``, or ``""``.

    :func:`texture_path` beside the model when the model is the mod's own file.
    A model read out of the base game (98f) sits in the toolkit's cache, where
    its textures are not, so then the same two names - ``<name>.dds`` first,
    as written second - are looked for the way the game looks for any file: the
    mod, the game's loose ``data/``, its packs.
    """
    import posixpath
    data = Path(mod.data)
    try:
        in_mod = data.resolve() in Path(model).resolve().parents
    except OSError:
        in_mod = False
    if in_mod:
        found = texture_path(model, texture)
        if found is not None:
            return found.relative_to(data).as_posix()
    if not texture:
        return ""
    from . import gamepack
    folder = posixpath.dirname((model_rel or "").replace("\\", "/"))
    want = posixpath.normpath(posixpath.join(folder, texture.replace("\\", "/").lstrip("/")))
    if want.startswith(".."):
        return ""
    for cand in (want + ".dds", want):
        if gamepack.exists(cand, mod):
            return cand
    return ""


def _has_bytes(path: Path) -> bool:
    """Is there anything in this file at all?

    One stat, and it is the whole of the stub test. Nothing tries to decode
    here: this module's errand is to say which file a material means, and
    whether the bytes in it are a picture is :mod:`unittransfer.icons`'s
    question, asked once and cached.
    """
    try:
        return path.stat().st_size > 0
    except OSError:
        return False


def scene_view(scene: CasScene) -> dict:
    """What the picker shows before anything is drawn: the meshes and textures."""
    return {
        "source": Path(scene.source).name,
        # The viewer's picker is shaped for a modeldb entry - a list of LODs and
        # a list of skins - and a .cas has neither: one model at one detail,
        # naming its own textures. The two lists are here and empty so the panel
        # that reads them draws nothing rather than throwing. A character's
        # sheets are its descr_model_strat.txt entry's: the route puts them in
        # `skins` (stratscene.skins).
        "lods": [],
        "skins": [],
        "version": round(scene.version, 3),
        "length": round(scene.length, 4),
        "nodes": scene.nodes,
        "parents": scene.parents,
        "keys": len(scene.key_times),
        "vertices": scene.vertices,
        "triangles": scene.triangles,
        "meshes": [{
            "name": o.name,
            "vertices": o.vertices,
            "triangles": o.triangles,
            "skinned": o.skinned,
            "uvs": bool(o.uvs),
            "colours": bool(o.colours),
            "material": o.material,
            "texture": (scene.materials[o.material].texture
                        if o.material is not None and o.material < len(scene.materials)
                        else ""),
            "properties": o.properties,
        } for o in scene.objects],
        "materials": [{"name": m.name, "texture": m.texture,
                       "diffuse": list(m.diffuse), "specular": list(m.specular)}
                      for m in scene.materials],
        "skinned": any(o.skinned for o in scene.objects),
        #: Phase 75: how the viewer places it - "bones" (its own pivots),
        #: "skeleton" (another .cas's, see pose_of), "stored" (no bones to place
        #: it by, or none worth the name), or "static" (a settlement)
        "pose": "stored" if is_skinned(scene) and not has_pivots(scene)
                else "bones" if is_skinned(scene) else "static",
        "notes": scene.notes,
    }


def pose_of(path: Path, scene: CasScene) -> Tuple[Optional[CasScene], str]:
    """``(skeleton or None, the sentence saying which)`` for the viewer.

    A skinned model with pivots of its own is placed by them; one without is
    placed by a skeleton ``.cas`` beside it when one names its bones
    (:func:`find_skeleton`), and drawn as stored otherwise."""
    if not is_skinned(scene) or has_pivots(scene):
        return None, ""
    got = find_skeleton(path, scene)
    if got is None:
        return None, ""
    return got[1], (f"placed by the skeleton in {got[0].name}, since its own bones "
                    f"all sit at the origin")
