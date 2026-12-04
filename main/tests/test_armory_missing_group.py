"""A saved Armory project whose piece names a group the model no longer has.

Report R-20261204-C80C27: a project kept ``group 18`` of elves_ballista_crew,
the mod's model had since lost groups, and every lit-maps build and Check died
on an IndexError, so the Armory could neither draw nor export that project.
A piece whose group is gone is now left out (with a warning in the log); the
rest of the object still builds. Covers piece_indices, object_mesh and the
Optimize step, which read the group the same way.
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

m = mesh.MeshFile(source="t", format="mesh")
m.positions = array("f", [0, 0, 0, 1, 0, 0, 0, 1, 0])
m.normals = array("f", [0, 1, 0] * 3)
m.uvs = array("f", [0, 0, 1, 0, 0, 1])
m.groups.append(mesh.MeshGroup("body", "body", array("H", [0, 1, 2]), 0))

check("a group the model has still works",
      armory.piece_indices(m, {"group": 0}) == [0, 1, 2])
check("a group past the end gives no triangles instead of crashing",
      armory.piece_indices(m, {"group": 18}) == [])

real = armory.asset_mesh
armory.asset_mesh = lambda asset, mod_of: m
try:
    assets = {"M|e": {"kind": "entry"}}
    obj = {"id": 1, "name": "spear", "mesh": "spear",
           "src": [{"asset": "M|e", "group": 18}, {"asset": "M|e", "group": 0}]}
    om = armory.object_mesh(obj, assets, None)
    check("object_mesh keeps the pieces that exist", om.triangles == 1)
    gone = {"id": 2, "name": "spear", "mesh": "spear", "src": [{"asset": "M|e", "group": 18}]}
    check("an object made only of missing pieces is empty, not an error",
          armory.object_mesh(gone, assets, None).triangles == 0)
    try:
        changes, counts = armory._optimize_piece(m, {"group": 18}, {"merge": True})
        check("Optimize on a missing piece changes nothing", changes == {})
    except IndexError:
        check("Optimize on a missing piece changes nothing", False)
finally:
    armory.asset_mesh = real

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
