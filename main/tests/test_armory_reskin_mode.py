"""Armory Reskin mode (armreskin.py): a faction's colours, the mesh untouched.

Covers, on a synthetic mod:
  * only the texels under a dyed part change; the rest of the sheet is as it was
  * a faction the entry has no record for gets one: the new texture, the
    source skin's normal; a faction it has is repointed; others keep theirs
  * the mesh file is not written, and Undo restores the modeldb byte-exact
  * refuses with no factions, no dyes, or an entry the mod has not got
"""
import io
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from unittransfer import armbake, armory, armreskin, config, edit, mesh, meshwrite, modeldb, sprites
from unittransfer.mod import Mod
from unittransfer.transfer import undo

RED = (200, 30, 30, 255)
BLUE_DYE = {"color": [20, 40, 220], "blend": "keepshade", "strength": 1, "keepWhite": True,
            "channels": {"cloth": {"on": True, "color": [20, 40, 220]}}}


def s(v):
    return f"{len(v)} {v}"


def texture_bytes(img):
    return sprites.dds_to_texture(armbake.dds_with_mipmaps(img))


def read_texture(path):
    return armbake.default_image_of(str(path)).copy()


class Reskin(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ut_reskin_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "mod"
        data = self.root / "data"
        folder = data / "unit_models/_units/x"
        (folder / "textures").mkdir(parents=True)
        (data / "export_descr_unit.txt").write_text("", encoding="latin-1")
        # two parts: the left half of the sheet and the right half
        m = mesh.MeshFile(source="t", format="mesh")
        m.bones = ["bone_pelvis"]
        m.bone_links = [0]
        quads = [(0.05, 0.45), (0.55, 0.95)]
        for gi, (u0, u1) in enumerate(quads):
            base = m.vertices
            for u, v in ((u0, 0.05), (u1, 0.05), (u1, 0.95), (u0, 0.95)):
                m.positions.extend((u, v, 0.0)); m.normals.extend((0.0, 0.0, 1.0)); m.uvs.extend((u, v))
                m.weights.extend((1.0, 0.0))
            m.groups.append(mesh.MeshGroup(f"part{gi}", f"part{gi}", array("H", [base, base + 1, base + 2, base, base + 2, base + 3]), 0))
        m.bone_ids = bytes(4 * m.vertices)
        meshwrite.write_mesh(m, folder / "hero.mesh")
        self.mesh_bytes = (folder / "hero.mesh").read_bytes()
        (folder / "textures/hero.texture").write_bytes(texture_bytes(Image.new("RGBA", (64, 64), RED)))
        tex, norm = "unit_models/_units/x/textures/hero.texture", "unit_models/_units/x/textures/hero_normal.texture"
        rec = lambda f: f"{s(f)}\n{s(tex)}\n{s(norm)}\n{s('unit_sprites/x.spr')}\n"
        body = (f"{s('hero')}\n1 1\n{s('unit_models/_units/x/hero.mesh')} 6400\n"
                f"2\n{rec('england')}{rec('slave')}0\n1\n{s('none')}\n{s('MTW2_Spear')} {s('')}\n0\n0\n-1\n0 0 0 0 0 0\n")
        (data / "unit_models/battle_models.modeldb").write_text(
            f"{len(modeldb.ARCHIVE_MAGIC)} {modeldb.ARCHIVE_MAGIC} 3 0 0 0 0 2 0 0\n"
            + "5 blank " + " ".join(["0"] * 39) + "\n" + body, encoding=modeldb.ENCODING)
        self.db_bytes = (data / "unit_models/battle_models.modeldb").read_bytes()
        cfg = Path(tmp.name) / "cfg"
        for key, value in {"CONFIG_DIR": cfg, "BACKUP_DIR": cfg / "backups",
                           "SETTINGS_PATH": cfg / "settings.json", "LOG_PATH": cfg / "transfers.json"}.items():
            p = patch.object(config, key, value); p.start(); self.addCleanup(p.stop)
        p = patch.object(armory, "ARMORY_DIR", cfg / "armory"); p.start(); self.addCleanup(p.stop)

    def req(self, **kw):
        return dict(dict(entry="hero", source="england", factions=["france", "slave"], dyes={"0": BLUE_DYE}), **kw)

    def test_plan_apply_undo(self):
        p, facts = armreskin.plan(Mod(self.root), self.req())
        self.assertFalse(p.errors, p.errors)
        self.assertEqual(facts["added"], ["france"])
        edit.apply_edit(p)
        mod = Mod(self.root)
        e = mod.modeldb.by_name()["hero"]
        tex = {t.faction: t for t in e.main_textures}
        self.assertEqual(sorted(tex), ["england", "france", "slave"])
        new = "unit_models/_units/x/textures/hero_france.texture"
        self.assertEqual((tex["france"].texture, tex["slave"].texture), (new, new))
        self.assertEqual(tex["england"].texture, "unit_models/_units/x/textures/hero.texture")
        self.assertEqual(tex["france"].normal, "unit_models/_units/x/textures/hero_normal.texture")
        img = np.asarray(read_texture(mod.data / new))
        left, right = img[32, 16], img[32, 48]
        self.assertGreater(int(left[2]), int(left[0]))          # the dyed part went blue
        self.assertEqual(tuple(int(x) for x in right[:3]), RED[:3])   # the other part did not move
        self.assertEqual((mod.data / "unit_models/_units/x/hero.mesh").read_bytes(), self.mesh_bytes)
        from unittransfer import config as cfg
        undo(cfg.load_log()[-1]["id"])
        self.assertEqual((self.root / "data/unit_models/battle_models.modeldb").read_bytes(), self.db_bytes)
        self.assertFalse((self.root / "data" / new).exists())

    def test_refusals(self):
        for bad in (dict(factions=[]), dict(dyes={}), dict(entry="nope")):
            with self.subTest(bad=bad):
                with self.assertRaises(armreskin.ReskinError):
                    armreskin.plan(Mod(self.root), self.req(**bad))


if __name__ == "__main__":
    unittest.main()
