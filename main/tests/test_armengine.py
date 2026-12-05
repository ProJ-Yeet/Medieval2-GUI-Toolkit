"""Siege engines in the Armory (armengine.py), on a synthetic mod.

Covers:
  * an engine mesh's LOD record: its texture slots read and rewritten, the
    material after them byte-exact
  * the Armory opens an engine mesh with the texture the mesh names itself,
    not a sheet guessed from the folder
  * install, repoint: the engine's normal meshes point at the new model, the
    dying and dead ones stay; the new mesh names the new sheets in its slots
  * install, new: a copy of the block as a new engine type; the old untouched
  * Undo takes back descr_engines.txt and every file written
  * refusals: no engine, a name the file has, a name with spaces, no bake
"""
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest.mock import patch

from unittransfer import armengine, armory, config, engines, mesh, meshwrite
from unittransfer.mod import Mod
from unittransfer.transfer import undo

BLOCK = ("type             catapult\r\nculture          all\r\nclass            catapult\r\n"
         "engine_model_group normal\r\nengine_skeleton  catapult\r\n"
         "engine_mesh      siege_engines/catapult.mesh, 40.0\r\n"
         "engine_mesh      siege_engines/catapult.mesh, max\r\n"
         "engine_model_group dying\r\nengine_skeleton  catapult_dying\r\n"
         "engine_mesh      siege_engines/destroyed/catapult_dying.mesh, max\r\n"
         "engine_radius    4\r\n\r\n")


def model(bones=("bone_body", "bone_wheel")):
    m = mesh.MeshFile(source="t", format="mesh")
    m.bones = list(bones)
    m.bone_links = list(range(len(bones)))
    for x in (0.0, 1.0, 0.0):
        m.positions.extend((x, 0.5, 0.0)); m.normals.extend((0.0, 1.0, 0.0)); m.uvs.extend((0.2, 0.3))
        m.weights.extend((1.0, 0.0))
    m.bone_ids = bytes(12)
    m.groups.append(mesh.MeshGroup("body", "body", array("H", [0, 1, 2]), 0))
    return m


class Engine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ut_armengine_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "mod"
        data = self.root / "data"
        (data / "siege_engines/textures").mkdir(parents=True)
        (data / "export_descr_unit.txt").write_text("type Catapults\ndictionary c\nengine catapult\n", encoding="latin-1")
        m = model()
        m.layout = meshwrite.MeshLayout(lod_class=39, lod_name="siegeenginelod0",
                                        lod_body=armengine.retexture(meshwrite.CHARACTER_LOD_BODY, {
                                            0: "siege_engines/textures/catapult.texture",
                                            1: "siege_engines/textures/catapult_bump.texture"}))
        meshwrite.write_mesh(m, data / "siege_engines/catapult.mesh")
        (data / "siege_engines/textures/catapult.texture").write_bytes(b"main")
        (data / "siege_engines/textures/db.texture").write_bytes(b"decoy")
        (data / "descr_engines.txt").write_bytes((";engines\r\n\r\n" + BLOCK).encode("latin-1"))
        self.before = (data / "descr_engines.txt").read_bytes()
        self.bake = Path(tmp.name) / "bake"
        self.bake.mkdir()
        meshwrite.write_mesh(model(), self.bake / "cat2.mesh")
        (self.bake / "cat2.texture").write_bytes(b"newsheet")
        (self.bake / "cat2_normal.texture").write_bytes(b"newnormal")
        cfg = Path(tmp.name) / "cfg"
        for key, value in {"CONFIG_DIR": cfg, "BACKUP_DIR": cfg / "backups",
                           "SETTINGS_PATH": cfg / "settings.json", "LOG_PATH": cfg / "transfers.json"}.items():
            p = patch.object(config, key, value); p.start(); self.addCleanup(p.stop)

    def req(self, **kw):
        return dict(dict(engine="catapult", action="repoint", name="cat2", bake_folder=str(self.bake), stem="cat2"), **kw)

    def test_lod_texture_slots(self):
        body = armengine.retexture(meshwrite.CHARACTER_LOD_BODY, {0: "a.texture", 1: "b.texture"})
        names, end = armengine.lod_textures(body)
        self.assertEqual((len(names), names[0], names[1], names[2]), (17, "a.texture", "b.texture", ""))
        _old, old_end = armengine.lod_textures(meshwrite.CHARACTER_LOD_BODY)
        self.assertEqual(body[end:], meshwrite.CHARACTER_LOD_BODY[old_end:])

    def test_the_armory_opens_it_with_its_own_texture(self):
        armory._EXTERNAL.clear()
        _id, m, tex = armory.read_external(str(self.root / "data/siege_engines/catapult.mesh"))
        self.assertTrue(tex[0].endswith("catapult.texture"), tex)
        rows = armengine.rows(Mod(self.root))
        self.assertEqual([(r["engine"], r["mesh"]) for r in rows], [("catapult", "siege_engines/catapult.mesh")])
        self.assertTrue(rows[0]["path"])

    def test_repoint_apply_undo(self):
        p = armengine.plan(Mod(self.root), self.req())
        self.assertTrue(p.payload()["ok"], p.payload())
        self.assertIn("Catapults", p.warnings[0])
        rec = armengine.apply(p)
        e = Mod(self.root).engine_file.engines[0]
        groups = {g.name: g.meshes for g in e.groups}
        self.assertEqual(groups["normal"], ["siege_engines/cat2.mesh", "siege_engines/cat2.mesh"])
        self.assertEqual(groups["dying"], ["siege_engines/destroyed/catapult_dying.mesh"])
        data = self.root / "data"
        self.assertEqual(engines.mesh_textures(data / "siege_engines/cat2.mesh")[:2],
                         ["siege_engines/textures/cat2.texture", "siege_engines/textures/cat2_normal.texture"])
        self.assertEqual((data / "siege_engines/textures/cat2.texture").read_bytes(), b"newsheet")
        self.assertIn(b", 40.0", (data / "descr_engines.txt").read_bytes())
        undo(rec["id"])
        self.assertEqual((data / "descr_engines.txt").read_bytes(), self.before)
        self.assertFalse((data / "siege_engines/cat2.mesh").exists())
        self.assertFalse((data / "siege_engines/textures/cat2.texture").exists())

    def test_new_engine_type(self):
        p = armengine.plan(Mod(self.root), self.req(action="new", new_name="war_catapult"))
        self.assertTrue(p.payload()["ok"], p.payload())
        armengine.apply(p)
        es = {e.type: e for e in Mod(self.root).engine_file.engines}
        self.assertEqual(sorted(es), ["catapult", "war_catapult"])
        self.assertEqual(es["catapult"].groups[0].meshes[0], "siege_engines/catapult.mesh")
        self.assertEqual(es["war_catapult"].groups[0].meshes[0], "siege_engines/cat2.mesh")

    def test_refusals(self):
        for bad in (dict(engine="nope"), dict(action="new", new_name="catapult"), dict(name="cat 2"),
                    dict(stem="gone"), dict(name="catapult")):
            with self.subTest(bad=bad):
                self.assertFalse(armengine.plan(Mod(self.root), self.req(**bad)).payload()["ok"])


if __name__ == "__main__":
    unittest.main()
