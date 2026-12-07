"""A piece finds its own group again after the file under it changes.

User report 2026-12-07 (lindon_bladesmen): an export came out with names on
the wrong geometry - three ``primaryactive0`` swords that were a pauldron, a
helmet and a crest, a ``horn`` that was a pair of legs. A piece pointed at its
source group by position alone, so once that file was saved again with its
groups in another order (an export over the same entry, or a Blender re-save
after renaming parts, which exports objects in name order) every piece read a
neighbour's triangles. A piece now remembers the group it was taken from
(``was``: type, mesh name, triangles, fingerprint) and is found again by it,
or left out; it never takes another part's geometry.
"""
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import armory, mesh

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def model(parts):
    """parts: (type, mesh name, x offset, triangles) each; one fan per part."""
    m = mesh.MeshFile(source="t", format="mesh")
    for gtype, gmesh, x, n in parts:
        base = m.vertices
        for k in range(n + 2):
            m.positions.extend((x + k * 0.1, (k % 2) * 0.1, 0.0))
            m.normals.extend((0.0, 1.0, 0.0))
            m.uvs.extend((0.0, 0.0))
        idx = array("H")
        for k in range(n):
            idx.extend((base, base + k + 1, base + k + 2))
        m.groups.append(mesh.MeshGroup(gtype, gmesh, idx, 0))
    return m


def positions(m, ix):
    return sorted(tuple(round(m.positions[i * 3 + k], 4) for k in range(3)) for i in set(ix))


old = model([("body", "body_1", 0.0, 3), ("primaryactive0", "sword_01", 5.0, 2),
             ("Legs", "legs1", 9.0, 4)])
sword = {"asset": "M|e", "group": 1, "was": armory.piece_was(old, 1)}
legs = {"asset": "M|e", "group": 2, "was": armory.piece_was(old, 2)}
want_sword = positions(old, old.groups[1].indices)
want_legs = positions(old, old.groups[2].indices)

check("a piece's record names its group",
      sword["was"]["name"] == "primaryactive0" and sword["was"]["mesh"] == "sword_01" and sword["was"]["tris"] == 2)
check("an unchanged file reads the piece where it was",
      positions(old, armory.piece_indices(old, sword)) == want_sword)

# the same parts saved again in another order, with one more in front
moved = model([("horn", "horn1", 20.0, 5), ("Legs", "legs1", 9.0, 4),
               ("primaryactive0", "sword_01", 5.0, 2), ("body", "body_1", 0.0, 3)])
check("the sword is found where it went, not the legs now at its old place",
      positions(moved, armory.piece_indices(moved, sword)) == want_sword)
check("the legs are found where they went, not the sword at their old place",
      positions(moved, armory.piece_indices(moved, legs)) == want_legs)

# renamed in the file (Blender), same triangles: found by its fingerprint
renamed = model([("Legs", "legs1", 9.0, 4), ("weapon", "blade", 5.0, 2), ("body", "body_1", 0.0, 3)])
check("a part renamed in its file is found by its triangles",
      positions(renamed, armory.piece_indices(renamed, sword)) == want_sword)

# moved in the file (an export with the object shifted), same names
shifted = model([("Legs", "legs1", 9.5, 4), ("body", "body_1", 0.0, 3), ("primaryactive0", "sword_01", 6.0, 2)])
check("a part moved in its file is found by its names",
      armory.piece_group(shifted, sword) is shifted.groups[2])

# gone from the file: left out, never a neighbour's triangles
gone = model([("body", "body_1", 0.0, 3), ("horn", "horn1", 20.0, 2)])
check("a part the file lost gives no triangles",
      armory.piece_indices(gone, sword) == [])

# a piece from before the record: read by position, as before
check("a piece with no record still reads by position",
      positions(moved, armory.piece_indices(moved, {"group": 1})) == want_legs)

# the same triangles twice (identical variants): the names decide
twins = model([("face", "face1", 0.0, 3), ("face", "face2", 0.0, 3)])
f2 = {"group": 1, "was": armory.piece_was(twins, 1)}
swapped = model([("face", "face2", 0.0, 3), ("face", "face1", 0.0, 3)])
check("of two identical parts, the one of the same name is taken",
      armory.piece_group(swapped, f2) is swapped.groups[0])

# the export path reads pieces through object_mesh
real = armory.asset_mesh
armory.asset_mesh = lambda asset, mod_of: moved
try:
    obj = {"id": 1, "name": "primaryactive0", "mesh": "sword_01", "src": [dict(sword)]}
    om = armory.object_mesh(obj, {"M|e": {"kind": "entry"}}, None)
    check("object_mesh (the export) takes the sword's triangles", om.triangles == 2)
finally:
    armory.asset_mesh = real

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
