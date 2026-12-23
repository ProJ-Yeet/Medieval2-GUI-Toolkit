"""2026-12-23: a pivot of its own in the bake, and the install's texture names and folders."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_armory_install import InstallTests as Base
from unittransfer import armory, armunit, edit, flagbearer, mesh
from unittransfer.mod import Mod


def piece_mesh():
    m = mesh.MeshFile(source="t", format="mesh")
    m.positions.extend([0, 0, 0, 2, 0, 0, 0, 2, 0])
    m.normals.extend([0, 0, 1] * 3)
    m.uvs.extend([0, 0, 1, 0, 0, 1])
    m.weights.extend([1, 0] * 3)
    m.bone_ids = bytes(12)
    m.bones = ["bone_head"]
    m.groups.append(mesh.MeshGroup("g", "g", [0, 1, 2], 0))
    return m


class PivotTests(unittest.TestCase):
    def build(self, **kw):
        o = {"id": 1, "name": "g", "src": [{"asset": "a", "group": 0}], **kw}
        with patch.object(armory, "asset_mesh", lambda a, m: piece_mesh()):
            return o, armory.object_mesh(o, {"a": {}}, None)

    def at(self, m, v):
        return [round(x, 4) for x in m.positions[v * 3:v * 3 + 3]]

    def test_turn_and_scale_leave_the_pivot_where_it_is(self):
        _, m = self.build(r=[0, 0, 90], s=[3, 3, 3], pivot=[2, 0, 0])
        self.assertEqual(self.at(m, 1), [2, 0, 0])
        self.assertEqual(self.at(m, 0), [2, -6, 0])

    def test_without_one_the_middle_still_holds(self):
        _, m = self.build(r=[0, 0, 90])
        mid = [sum(m.positions[v * 3 + k] for v in range(3)) / 3 for k in range(3)]
        for got, want in zip(mid, (2 / 3, 2 / 3, 0)):
            self.assertAlmostEqual(got, want, 4)

    def test_the_flagbearers_way_back_uses_it(self):
        o, m = self.build(r=[10, 20, 30], s=[1, 2, 1], t=[.1, .2, .3], pivot=[2, 0, 0])
        final = [tuple(m.positions[v * 3:v * 3 + 3]) for v in range(3)]
        with patch.object(armory, "asset_mesh", lambda a, mo: piece_mesh()):
            pos, _ = flagbearer._back(o, m, final, {}, {"a": {}}, None)
        self.assertEqual(pos, {})        # nothing moved, so nothing is written


class SheetTests(unittest.TestCase):
    setUp = Base.setUp

    def bake(self, factions=False):
        d = Path(self.tmp.name) / "bake"
        d.mkdir(exist_ok=True)
        for n in ("m.mesh", "m.texture", "m_normal.texture", "m_attach.texture", "m_attach_normal.texture"):
            (d / n).write_bytes(b"x")
        if factions:
            for n in ("m_england", "m_england_attach", "mine"):
                (d / f"{n}.texture").write_bytes(b"x")
                (d / f"{n}_normal.texture").write_bytes(b"x")
            (d / "m.factions.json").write_text('{"variants": [{"factions": ["england"], "sheets": '
                                               '{"main": "m_england", "attach": "m_england_attach"}},'
                                               '{"factions": ["france"], "sheets": {"main": "mine"}}]}')
        return dict(choice="skip", name="new_one", clone_from="old", bake_folder=str(d), stem="m")

    def copies(self, req):
        nm = armunit._new_model(req, {})
        plan = edit.plan_bmdb(Mod(self.root), edit.bmdb_request_from_dict({"new_models": [nm]}))
        self.assertEqual(plan.errors, [])
        return {Path(s).name: r for s, r in plan.copies}, plan

    def test_blank_boxes_change_nothing(self):
        got, _ = self.copies(self.bake())
        base = "unit_models/_units/armory/new_one"
        self.assertEqual(got, {"m.mesh": f"{base}/m.mesh", **{
            n: f"{base}/textures/{n}" for n in ("m.texture", "m_normal.texture", "m_attach.texture", "m_attach_normal.texture")}})

    def test_names_and_folders_reach_the_copies_and_the_entry(self):
        got, plan = self.copies(dict(self.bake(), texture_name="gondor_diff.texture", normal_name="gondor_norm",
                                     texture_folder="unit_models/tex", attach_name="att gondor", attach_folder="unit_models\\AttachmentSets\\"))
        self.assertEqual(got["m.texture"], "unit_models/tex/gondor_diff.texture")
        self.assertEqual(got["m_normal.texture"], "unit_models/tex/gondor_norm.texture")
        self.assertEqual(got["m_attach.texture"], "unit_models/AttachmentSets/att_gondor.texture")
        self.assertEqual(got["m_attach_normal.texture"], "unit_models/AttachmentSets/att_gondor_normal.texture")
        self.assertEqual(got["m.mesh"], "unit_models/_units/armory/new_one/m.mesh")

    def test_a_factions_own_sheet_follows_unless_the_user_named_it(self):
        got, _ = self.copies(dict(self.bake(True), texture_name="gd", attach_name="ga", attach_folder="unit_models/att"))
        base = "unit_models/_units/armory/new_one/textures"
        self.assertEqual(got["m_england.texture"], f"{base}/gd_england.texture")
        self.assertEqual(got["m_england_normal.texture"], f"{base}/gd_normal_england.texture")
        self.assertEqual(got["m_england_attach.texture"], "unit_models/att/ga_england.texture")
        self.assertEqual(got["mine.texture"], f"{base}/mine.texture")

    def test_two_sheets_never_land_on_one_file(self):
        with self.assertRaises(armunit.InstallError):
            armunit._new_model(dict(self.bake(), texture_name="same", attach_name="same"), {})
        with self.assertRaises(armunit.InstallError):
            armunit._new_model(dict(self.bake(), texture_name="m_attach"), {})
        armunit._new_model(dict(self.bake(), texture_name="same", attach_name="same", attach_folder="unit_models/att"), {})

    def test_a_folder_outside_data_is_refused(self):
        nm = armunit._new_model(dict(self.bake(), attach_folder="../../elsewhere"), {})
        plan = edit.plan_bmdb(Mod(self.root), edit.bmdb_request_from_dict({"new_models": [nm]}))
        self.assertTrue(plan.errors)

    def test_the_path_warning_counts_the_names_given(self):
        self.assertEqual(armunit._path_note({"name": "a"}), "")
        self.assertIn("characters", armunit._path_note({"name": "a", "attach_folder": "unit_models/" + "x" * 120}))


del Base          # its own tests run in its own suite
if __name__ == "__main__":
    unittest.main()
