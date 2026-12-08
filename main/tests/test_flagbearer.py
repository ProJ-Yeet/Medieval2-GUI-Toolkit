"""A model made a flagbearer: the left forearm bent forward, and installed.

The user's rig (2026-12-08): the left hand bone turned 90 degrees clockwise
about the vertical axis at the elbow, the turn applied to the mesh, and the
skeleton put back in its T-pose, so the mesh keeps the bent forearm while the
bones stand as before (Blender's "apply pose as rest shape"). Every
bone_Lelbow and bone_Lhand weight then goes to bone_Lupperarm ("its entirely
upperarm": the user's mod flagbearer is painted solid on it), so the arm never
bends at the elbow or the wrist, as all 60 of DaC's spear flag officers are rigged.

Measured on Divide and Conquer's Gondor spearman and its MTW2_Spear_new
skeleton: the bind rotations are all identity, bone_Lelbow stands at
(-0.48, 0.513, -0.038), and the toes and the face point to +z, so the left
forearm (along -x) turns to +z: (dx, dy, dz) about the elbow becomes
(dz, dy, -dx). Covered:
  * flag_rig: each vertex moved by its bone_Lelbow + bone_Lhand share, as
    skinning would, its normal turned too; bone_Lelbow and bone_Lhand merged
    into bone_Lupperarm; the selected flag put whole on bone_Lupperarm where it stands,
    before the bend or after it, once it is moved into the bent hand
  * the bend kept as per-piece position and normal overrides that
    object_mesh reads, right through a part's own move and turn
  * the elbow read from the skeleton the model plays, the vanilla one without
  * flag_entry: the unit's own flag officer, else the mod's most used one
  * install: a flagbearer takes that entry's skeletons unless one was chosen
"""
import base64
import math
import sys
import tempfile
import unittest
from array import array
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import armory, armunit, config, flagbearer, mesh, modeldb
from unittransfer.mod import Mod

TABLE = ["bone_pelvis", "bone_torso", "bone_lupperarm", "bone_lelbow", "bone_lhand",
         "bone_relbow", "bone_rhand"]
ELBOW = (-0.48, 0.513, -0.038)


def model(rows):
    """``rows``: per vertex ``((x, y, z), bone a, weight a, bone b, weight b)``;
    every vertex points to -x, and the rows are one group of triangles."""
    m = mesh.MeshFile(source="t", format="mesh")
    m.bones = list(TABLE)
    ids = bytearray()
    for pos, a, wa, b, wb in rows:
        m.positions.extend(pos)
        m.normals.extend((-1.0, 0.0, 0.0))
        m.uvs.extend((0.0, 0.0))
        m.weights.extend((wa, wb))
        ids += bytes((0, TABLE.index(b) if b else 0, TABLE.index(a), 0))
    m.bone_ids = bytes(ids)
    n = len(rows) - len(rows) % 3
    m.groups.append(mesh.MeshGroup("part", "part", array("H", range(n)), 0))
    return m


def decoded(payload):
    """``(bone a, weight a, bone b, weight b)`` per vertex of a weights payload."""
    raw = base64.b64decode(payload["data"])
    n = payload["n"]
    w = array("f")
    w.frombytes(raw[:n * 8])
    ids = raw[n * 8:]
    bones = payload["bones"]
    return [(bones[ids[v * 4 + 2]], round(w[v * 2], 3), bones[ids[v * 4 + 1]] if w[v * 2 + 1] > 0 else None,
             round(w[v * 2 + 1], 3)) for v in range(n)]


def bent(p, share=1.0):
    """Where a point goes when ``share`` of it turns with the elbow."""
    d = [p[k] - ELBOW[k] for k in range(3)]
    t = (d[2], d[1], -d[0])
    return tuple(round(ELBOW[k] + d[k] + share * (t[k] - d[k]), 4) for k in range(3))


BODY = [((0.0, 0.3, 0.0), "bone_torso", 1.0, None, 0.0),
        ((-0.6, 0.513, -0.038), "bone_lelbow", 1.0, None, 0.0),           # the forearm
        ((-0.764, 0.51, -0.012), "bone_lhand", 0.7, "bone_lelbow", 0.3),  # the hand
        ((-0.5, 0.513, -0.038), "bone_lupperarm", 0.6, "bone_lelbow", 0.4),  # the elbow's blend
        ((-0.8, 0.5, 0.0), "bone_lhand", 0.5, "bone_torso", 0.5),
        ((0.6, 0.513, -0.038), "bone_rhand", 1.0, None, 0.0)]             # the right arm
FLAG = [((-0.75, 0.3, 0.1), "bone_rhand", 1.0, None, 0.0), ((-0.75, 1.5, 0.1), "bone_torso", 0.5, "bone_pelvis", 0.5),
        ((-0.75, 1.5, 0.4), "bone_torso", 1.0, None, 0.0)]
LEGS = [((0.1, -0.5, 0.0), "bone_pelvis", 1.0, None, 0.0)] * 3


class FlagRig(unittest.TestCase):
    def setUp(self):
        self.meshes = {"m|body": model(BODY), "m|flag": model(FLAG), "m|legs": model(LEGS)}
        p = patch.object(armory, "asset_mesh", lambda a, mod_of: self.meshes[armory.asset_key(a)])
        p.start()
        self.addCleanup(p.stop)
        assets = [{"kind": "entry", "mod": "m", "entry": e} for e in ("body", "flag", "legs")]
        piece = lambda e: [{"asset": "m|" + e, "group": 0}]
        self.project = {"assets": assets, "objects": [
            {"id": 1, "src": piece("body")}, {"id": 2, "src": piece("flag")}, {"id": 3, "src": piece("legs")},
            {"id": 4, "src": piece("body"), "hidden": True}]}

    def worn(self, out, project=None):
        """The project with the answer put on as the page does, each object
        read back the way the export reads it."""
        project = project or self.project
        for k, got in out["objects"].items():
            o = next(x for x in project["objects"] if str(x["id"]) == k)
            o["weights"] = got["weights"]
            for i, pc in enumerate(o["src"]):
                for part in ("pos", "nrm"):
                    if (got.get(part) or {}).get(str(i)):
                        pc[part] = dict(pc.get(part) or {}, **got[part][str(i)])
            if got.get("bent"):
                o["flagbent"] = True
        assets = armory.project_assets(project)
        return {o["id"]: armory.object_mesh(o, assets, None) for o in project["objects"]}

    def at(self, m, v):
        return tuple(round(m.positions[v * 3 + k], 4) for k in range(3))

    def test_the_forearm_and_hand_turn_forward_about_the_elbow(self):
        body = self.worn(flagbearer.flag_rig(self.project, [2], None))[1]
        self.assertEqual(self.at(body, 0), (0.0, 0.3, 0.0))                     # the torso stays
        self.assertEqual(self.at(body, 1), bent(BODY[1][0]))                    # the forearm, whole
        self.assertEqual(self.at(body, 1), (-0.48, 0.513, 0.082))               # now out in front
        self.assertEqual(self.at(body, 2), bent(BODY[2][0]))                    # the hand, whole
        self.assertEqual(self.at(body, 3), bent(BODY[3][0], 0.4))               # the blend, by its share
        self.assertEqual(self.at(body, 4), bent(BODY[4][0], 0.5))
        self.assertEqual(self.at(body, 5), BODY[5][0])                          # the right arm stays
        self.assertEqual(tuple(round(body.normals[3 + k], 4) for k in range(3)), (0.0, 0.0, 1.0))

    def test_the_forearm_and_hand_go_to_the_upper_arm(self):
        out = flagbearer.flag_rig(self.project, [2], None)
        self.assertEqual(decoded(out["objects"]["1"]["weights"]), [
            ("bone_torso", 1.0, None, 0.0),
            ("bone_lupperarm", 1.0, None, 0.0),              # the forearm
            ("bone_lupperarm", 1.0, None, 0.0),              # 0.7 hand + 0.3 elbow, merged
            ("bone_lupperarm", 1.0, None, 0.0),              # 0.6 upper arm + 0.4 elbow, merged
            ("bone_lupperarm", 0.5, "bone_torso", 0.5),
            ("bone_rhand", 1.0, None, 0.0)])                  # the right arm still bends
        self.assertTrue(out["objects"]["1"]["bent"])

    def test_nothing_is_left_on_the_elbow_or_the_hand(self):
        out = flagbearer.flag_rig(self.project, [2], None)
        for got in out["objects"].values():
            used = {b for v in decoded(got["weights"]) for b in (v[0], v[2]) if b}
            self.assertFalse(used & {"bone_lelbow", "bone_lhand"}, used)

    def test_the_flag_rides_the_elbow_where_it_was_put(self):
        # where a flag belongs depends on how it was modelled (DaC's banner
        # sits 0.4 in front of the arm): it is rigged where it stands
        out = flagbearer.flag_rig(self.project, [2], None)
        self.assertEqual({v[:2] for v in decoded(out["objects"]["2"]["weights"])}, {("bone_lupperarm", 1.0)})
        self.assertFalse(out["objects"]["2"].get("pos"))
        self.assertTrue(out["objects"]["2"]["bent"])                # a later press leaves it be
        flag = self.worn(out)[2]
        self.assertEqual(self.at(flag, 1), FLAG[1][0])

    def test_a_flag_put_in_the_bent_hand_afterwards_is_rigged_alone(self):
        # bend first, move the flag into the hand, select it, press again
        self.worn(flagbearer.flag_rig(self.project, [], None))
        again = flagbearer.flag_rig(self.project, [2], None)
        self.assertEqual(sorted(again["objects"]), ["2"])

    def test_only_moved_vertices_are_stored(self):
        out = flagbearer.flag_rig(self.project, [2], None)
        self.assertEqual(sorted(out["objects"]["1"]["pos"]["0"], key=int), ["1", "2", "3", "4"])

    def test_a_part_moved_and_turned_still_bends_about_the_elbow(self):
        o = self.project["objects"][0]
        o.update(t=[0.0, 0.0, 0.05], r=[0, 30, 0], s=[1, 1, 1])
        before = armory.object_mesh(o, armory.project_assets(self.project), None)
        want = [bent(self.at(before, v), sh) for v, sh in ((1, 1.0), (2, 1.0), (3, 0.4))]
        body = self.worn(flagbearer.flag_rig(self.project, [], None))[1]
        for (v, _sh), w in zip(((1, 1.0), (2, 1.0), (3, 0.4)), want):
            for k in range(3):
                self.assertAlmostEqual(body.positions[v * 3 + k], w[k], places=4)
        for k in range(3):
            self.assertAlmostEqual(body.positions[k], before.positions[k], places=4)  # the torso stays

    def test_untouched_hidden_and_bent_objects_are_not_answered(self):
        out = flagbearer.flag_rig(self.project, [2], None)
        self.assertEqual(sorted(out["objects"]), ["1", "2"])
        self.worn(out)
        with self.assertRaises(armory.ArmoryError):                  # bent once is enough
            flagbearer.flag_rig(self.project, [], None)

    def test_nothing_to_do_is_refused(self):
        with self.assertRaises(armory.ArmoryError):
            flagbearer.flag_rig({"assets": self.project["assets"], "objects": [self.project["objects"][2]]}, [], None)

    def test_the_elbow_comes_from_the_skeleton_played(self):
        self.assertEqual(flagbearer.elbow_of(None, None), ELBOW)
        bones = [SimpleNamespace(name="bone_pelvis", parent=-1, pos=(0.0, 0.1, 0.0)),
                 SimpleNamespace(name="bone_Lupperarm", parent=0, pos=(-0.2, 0.5, 0.0)),
                 SimpleNamespace(name="bone_Lelbow", parent=1, pos=(-0.4, 0.0, 0.01))]
        packs = SimpleNamespace(skels=SimpleNamespace(first=lambda n: n == "Troll_Spear" or None),
                                skeleton=lambda n: SimpleNamespace(bones=bones))
        mod_of = lambda name: SimpleNamespace(data=Path("x"))
        with patch.object(flagbearer.animpack, "packs_for", lambda _d: (packs, "mod")):
            got = flagbearer.elbow_of({"mod": "m", "name": "Troll_Spear"}, mod_of)
            self.assertEqual(tuple(round(v, 4) for v in got), (-0.6, 0.6, 0.01))
            self.assertEqual(flagbearer.elbow_of({"mod": "m", "name": "Nope"}, mod_of), ELBOW)


def entry(name, skeleton="MTW2_Spear_new"):
    s = lambda v: f"{len(v)} {v}"
    return (f"{s(name)}\n1 1\n{s('unit_models/' + name + '.mesh')} 6400\n"
            f"0\n0\n1\n{s('none')}\n{s(skeleton)} {s('MTW2_Spear_primary_new')}\n"
            "0\n0\n-1\n0 0 0 0 0 0\n")


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ut_flagbearer_")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "mod"
        data = self.root / "data"
        (data / "unit_models").mkdir(parents=True)
        (data / "text").mkdir()
        units = [("Guard", "old", "old"), ("Sentinels", "old", "gondor_captain_flag"),
                 ("Riders", "old", "gondor_captain_flag"), ("Khand", "old", "khand_flag")]
        (data / "export_descr_unit.txt").write_text("\n".join(
            f"type {t}\ndictionary {t.lower()}\ncategory infantry\nclass spearmen\n"
            f"soldier {s}, 40, 0, 1\nofficer {o}\nownership england\n" for t, s, o in units),
            encoding="latin-1")
        (data / "text/export_units.txt").write_text(
            "".join(f"{{{t.lower()}}}{t}\n" for t, _s, _o in units), encoding="utf-16")
        (data / "descr_sm_factions.txt").write_text("faction england\nculture northern_european\n")
        names = ("old", "gondor_captain_flag", "khand_flag", "fresh")
        (data / "unit_models/battle_models.modeldb").write_text(
            f"{len(modeldb.ARCHIVE_MAGIC)} {modeldb.ARCHIVE_MAGIC} 3 0 0 0 0 {len(names) + 1} 0 0\n"
            + "5 blank " + " ".join(["0"] * 39) + "\n"
            + "\n".join(entry(n, "MTW2_Swordsman" if n == "old" else "MTW2_Spear_new") for n in names),
            encoding=modeldb.ENCODING)
        cfg = self.tmp / "cfg"
        for key, value in {"CONFIG_DIR": cfg, "BACKUP_DIR": cfg / "backups",
                           "SETTINGS_PATH": cfg / "settings.json", "LOG_PATH": cfg / "transfers.json"}.items():
            p = patch.object(config, key, value)
            p.start()
            self.addCleanup(p.stop)
        bake = self.tmp / "bake"
        bake.mkdir()
        (bake / "fresh.mesh").write_bytes(b"fixture")
        self.req = dict(choice="add", unit="Guard", name="baked", bake_folder=str(bake), stem="fresh",
                        assign_to="officer#2", flagbearer=True)

    def test_the_units_own_flag_officer_first_else_the_most_used(self):
        mod = Mod(self.root)
        self.assertEqual(flagbearer.flag_entry(mod, "Khand"), "khand_flag")
        self.assertEqual(flagbearer.flag_entry(mod, "Guard"), "gondor_captain_flag")
        self.assertEqual(flagbearer.flag_entry(mod, ""), "gondor_captain_flag")

    def test_a_flagbearer_plays_the_flag_officers_skeletons(self):
        p = armunit.plan_install(Mod(self.root), self.req)
        shown = armunit.payload(p)
        self.assertTrue(shown["ok"], shown)
        self.assertEqual(p["req"]["clone_from"], "gondor_captain_flag")
        self.assertTrue(any("gondor_captain_flag" in w for w in shown["steps"][-1]["warnings"]))

    def test_a_chosen_entry_or_role_is_kept(self):
        p = armunit.plan_install(Mod(self.root), dict(self.req, clone_from="old"))
        self.assertEqual(p["req"]["clone_from"], "old")

    def test_not_a_flagbearer_is_left_alone(self):
        p = armunit.plan_install(Mod(self.root), dict(self.req, flagbearer=False))
        self.assertNotEqual(p["req"].get("clone_from"), "gondor_captain_flag")

    def test_a_mod_with_no_flag_officer_is_warned_about(self):
        edu_path = self.root / "data/export_descr_unit.txt"
        edu_path.write_text(edu_path.read_text(encoding="latin-1").replace("officer gondor_captain_flag", "officer old")
                            .replace("officer khand_flag", "officer old"), encoding="latin-1")
        p = armunit.plan_install(Mod(self.root), self.req)
        shown = armunit.payload(p)
        self.assertEqual(flagbearer.flag_entry(Mod(self.root), "Guard"), "")
        self.assertTrue(any("flag" in w for w in shown["steps"][-1]["warnings"]))


if __name__ == "__main__":
    unittest.main()
