"""Bows rigged two ways, made to fit the skeleton they are installed on.

Measured 2026-12-05: every vanilla bow (126 entries: Bowman, Fast_Bowman,
HR_Bow, CR_Bow) is a rigid piece on bone_weapon01 in a 26-bone table. The
``_String`` skeletons mods use (Longbowman_String, Goblin_*_String; 167 of
DaC's 248 bow entries) add bone_bowoffset, bone_bowstring and bone_sling at
slots 20-22, and their bows hang from the left hand and the string.

The Sherwood archers report (a longbow copied onto a 26-bone archer): the bake
kept the body's table, which has no string bones, and 1,574 of the bow's
2,708 vertices went to the pelvis. Covered:
  * the bake takes a source table that holds every bone the pieces use
  * with no such table, a string bow goes rigid on bone_weapon01, not the pelvis
  * to_rigid: a string bow made a vanilla one, positions untouched
  * install: a string skeleton keeps the string bow; a plain bow skeleton
    gets the rigid copy; any other skeleton is warned about
"""
import sys
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import armbake, armory, armunit, bowbones, config, mesh, meshwrite, modeldb
from unittransfer.mod import Mod

STRING = list(bowbones.STRING_BONES)
PLAIN = list(armbake.STANDARD_BONES)


def model(table, rows, groups=None):
    """``rows``: per vertex ``(bone a, weight a, bone b, weight b)`` by name."""
    m = mesh.MeshFile(source="t", format="mesh")
    m.bones = [n for n, _ in table]
    m.bone_links = [s for _, s in table]
    ids = bytearray()
    for i, (a, wa, b, wb) in enumerate(rows):
        m.positions.extend((0.1 * i, 0.5, 0.0))
        m.normals.extend((0.0, 1.0, 0.0))
        m.uvs.extend((0.0, 0.0))
        m.weights.extend((wa, wb))
        ids += bytes((0, m.bones.index(b) if b else 0, m.bones.index(a), 0))
    m.bone_ids = bytes(ids)
    n = len(rows)
    for name, ix in (groups or [("primaryactive0", list(range(n - n % 3)))]):
        m.groups.append(mesh.MeshGroup(name, name, array("H", ix), 0))
    return m


def bone_of(m, v):
    """``(first bone name, weight, second bone name, weight)`` of a vertex."""
    b = m.bone_ids[v * 4:v * 4 + 4]
    return (m.bones[b[2]], round(m.weights[v * 2], 3), m.bones[b[1]], round(m.weights[v * 2 + 1], 3))


BOW = [("bone_lhand", 0.6, "bone_bowstring", 0.4), ("bone_lhand", 1.0, None, 0.0),
       ("bone_bowoffset", 1.0, None, 0.0), ("bone_sling", 1.0, None, 0.0),
       ("bone_pelvis", 0.35, "bone_lthigh", 0.65), ("bone_lhand", 0.98, "bone_bowstring", 0.02)]
BODY = [("bone_torso", 1.0, None, 0.0)] * 30


class BakeTable(unittest.TestCase):
    def setUp(self):
        self.meshes = {"A|body": model(PLAIN, BODY), "B|bow": model(STRING, BOW)}
        p = patch.object(armory, "asset_mesh", lambda a, mod_of: self.meshes[a["key"]])
        p.start(); self.addCleanup(p.stop)
        self.assets = {k: {"key": k} for k in self.meshes}

    def test_the_table_that_holds_every_bone_wins(self):
        objs = [{"id": 1, "src": [{"asset": "A|body", "group": 0}]},
                {"id": 2, "src": [{"asset": "B|bow", "group": 0}]}]
        table = armbake.bone_table(objs, self.assets, None)
        self.assertEqual([n for n, _ in table], [n for n, _ in STRING])

    def test_most_vertices_still_win_when_both_hold_every_bone(self):
        objs = [{"id": 1, "src": [{"asset": "A|body", "group": 0}]}]
        self.assertEqual(armbake.bone_table(objs, self.assets, None), PLAIN)

    def test_a_string_bow_with_no_source_table_takes_the_string_table(self):
        # a .glb from Blender brings no table: the string bow must not go rigid
        bow = model(STRING, BOW)
        bow.bone_links = []
        self.meshes["C|glb"] = bow
        self.assets["C|glb"] = {"key": "C|glb"}
        objs = [{"id": 3, "src": [{"asset": "C|glb", "group": 0}]}]
        self.assertEqual(armbake.bone_table(objs, self.assets, None), STRING)
        body = model(PLAIN, BODY)
        body.bone_links = []
        self.meshes["D|glb"] = body
        self.assets["D|glb"] = {"key": "D|glb"}
        self.assertEqual(armbake.bone_table([{"id": 4, "src": [{"asset": "D|glb", "group": 0}]}],
                                            self.assets, None), PLAIN)

    def test_a_string_bow_on_a_plain_table_goes_rigid_not_to_the_pelvis(self):
        bow = self.meshes["B|bow"]
        out = armbake.assemble([{"id": 2, "name": "primaryactive0", "mesh": "bow"}], {2: bow}, {}, PLAIN)
        self.assertEqual(bone_of(out, 0), ("bone_weapon01", 1.0, "bone_weapon01", 0.0))
        self.assertEqual(bone_of(out, 2), ("bone_weapon01", 1.0, "bone_weapon01", 0.0))
        self.assertEqual(bone_of(out, 5), ("bone_weapon01", 1.0, "bone_weapon01", 0.0))
        self.assertEqual(bone_of(out, 1)[:2], ("bone_lhand", 1.0))      # the grip keeps its hand
        self.assertEqual(bone_of(out, 3)[:2], ("bone_pelvis", 1.0))     # the slung bow at the hip
        self.assertEqual(bone_of(out, 4), ("bone_pelvis", 0.35, "bone_lthigh", 0.65))
        self.assertEqual(out.notes, [])                                 # nothing lost


class ToRigid(unittest.TestCase):
    def test_a_string_bow_becomes_a_vanilla_one(self):
        m = model(STRING, BOW)
        before = list(m.positions)
        n = bowbones.to_rigid(m)
        self.assertEqual(list(zip(m.bones, m.bone_links)), PLAIN)
        self.assertEqual(n, 4)
        self.assertEqual(bone_of(m, 0)[0], "bone_weapon01")
        self.assertEqual(bone_of(m, 3)[0], "bone_pelvis")
        self.assertEqual(bone_of(m, 4), ("bone_pelvis", 0.35, "bone_lthigh", 0.65))
        self.assertEqual(list(m.positions), before)

    def test_a_rigid_bow_is_left_alone(self):
        m = model(PLAIN, [("bone_weapon01", 1.0, None, 0.0)] * 3)
        self.assertEqual(bowbones.to_rigid(m), 0)
        self.assertEqual(list(zip(m.bones, m.bone_links)), PLAIN)

    def test_kinds_by_name_when_there_are_no_packs(self):
        self.assertEqual(bowbones.skeleton_kind(None, "MTW2_Longbowman_String"), "string")
        self.assertEqual(bowbones.skeleton_kind(None, "MTW2_Fast_Bowman"), "bow")
        self.assertEqual(bowbones.skeleton_kind(None, "MTW2_HR_Bow"), "bow")
        self.assertEqual(bowbones.skeleton_kind(None, "MTW2_Pavise_Crossbow"), "other")
        self.assertEqual(bowbones.skeleton_kind(None, "MTW2_Swordsman"), "other")


def entry(name, primary, secondary=""):
    s = lambda v: f"{len(v)} {v}"
    return (f"{s(name)}\n1 1\n{s('unit_models/' + name + '.mesh')} 6400\n"
            f"0\n0\n1\n{s('none')}\n{s(primary)} {s(secondary)}\n"
            "0\n0\n-1\n0 0 0 0 0 0\n")


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ut_bowbones_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "mod"
        data = self.root / "data"
        (data / "unit_models").mkdir(parents=True)
        (data / "export_descr_unit.txt").write_text("", encoding="latin-1")
        rows = [("string_archer", "MTW2_Longbowman_String", "MTW2_Swordsman"),
                ("plain_archer", "MTW2_Fast_Bowman", "MTW2_Swordsman"),
                ("melee", "MTW2_Swordsman", "")]
        (data / "unit_models/battle_models.modeldb").write_text(
            f"{len(modeldb.ARCHIVE_MAGIC)} {modeldb.ARCHIVE_MAGIC} 3 0 0 0 0 {len(rows) + 1} 0 0\n"
            + "5 blank " + " ".join(["0"] * 39) + "\n"
            + "\n".join(entry(*r) for r in rows), encoding=modeldb.ENCODING)
        self.bake = Path(tmp.name) / "bake"
        self.bake.mkdir()
        meshwrite.write_mesh(model(STRING, BODY[:3] + BOW), self.bake / "hero.mesh")
        cfg = Path(tmp.name) / "cfg"
        for key, value in {"CONFIG_DIR": cfg, "BACKUP_DIR": cfg / "backups",
                           "SETTINGS_PATH": cfg / "settings.json", "LOG_PATH": cfg / "transfers.json"}.items():
            p = patch.object(config, key, value)
            p.start(); self.addCleanup(p.stop)
        p = patch.object(armunit.animpack, "packs_for", lambda data: (None, ""))
        p.start(); self.addCleanup(p.stop)

    def plan(self, clone):
        req = dict(choice="skip", name="hero", clone_from=clone, bake_folder=str(self.bake), stem="hero")
        planned = armunit.plan_install(Mod(self.root), req)
        return planned, armunit.payload(planned)

    def test_a_string_skeleton_keeps_the_string_bow(self):
        planned, shown = self.plan("string_archer")
        self.assertTrue(shown["ok"], shown)
        self.assertNotIn("mesh_src", planned["req"])
        self.assertFalse(any("bone_weapon01" in w for s in shown["steps"] for w in s["warnings"]))

    def test_a_plain_bow_skeleton_gets_the_rigid_bow(self):
        planned, shown = self.plan("plain_archer")
        self.assertTrue(shown["ok"], shown)
        src = Path(planned["req"]["mesh_src"])
        self.assertEqual(src.name, "hero.mesh")
        self.assertNotEqual(src.parent, self.bake)
        rigid = mesh.read_mesh(src)
        self.assertEqual(list(zip(rigid.bones, rigid.bone_links)), PLAIN)
        self.assertEqual(bone_of(rigid, 3)[0], "bone_weapon01")
        self.assertEqual(mesh.read_mesh(self.bake / "hero.mesh").bones, [n for n, _ in STRING])
        self.assertTrue(any("bone_weapon01" in w for s in shown["steps"] for w in s["warnings"]))

    def test_any_other_skeleton_is_warned_about(self):
        planned, shown = self.plan("melee")
        self.assertTrue(any("MTW2_Swordsman" in w for s in shown["steps"] for w in s["warnings"]), shown)


if __name__ == "__main__":
    unittest.main()
