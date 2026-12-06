"""A model made a flagbearer, rigged and installed as the game rigs one.

Measured 2026-12-06 on Divide and Conquer: 61 officer entries carry a flag
(named flag, banner or standard; 656 officer lines). 60 play a spear skeleton
(MTW2_Spear_new, MTW2_Dwarf_Spear_new) and their flag is part of the officer's
own mesh: no banner attachment, no skeleton of its own. In all 60 the flag,
the bent left forearm and the left hand are weighted 1.0 to bone_Lupperarm,
the bone from the shoulder to the elbow; not one vertex is on bone_Lelbow or
bone_Lhand (a plain Gondor spearman has 1,017 on bone_Lelbow). So the arm never
bends at the elbow or the wrist and the flag stays upright. Covered:
  * flag_weights: the flag objects whole on bone_lupperarm, every left forearm
    and hand weight of the rest of the model moved there, nothing else touched
  * flag_entry: the unit's own flag officer, else the mod's most used one
  * install: a flagbearer takes that entry's skeletons unless one was chosen
"""
import base64
import sys
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import armory, armunit, config, flagbearer, mesh, modeldb
from unittransfer.mod import Mod

TABLE = ["bone_pelvis", "bone_torso", "bone_lupperarm", "bone_lelbow", "bone_lhand",
         "bone_relbow", "bone_rhand"]


def model(rows):
    """``rows``: per vertex ``(bone a, weight a, bone b, weight b)`` by name."""
    m = mesh.MeshFile(source="t", format="mesh")
    m.bones = list(TABLE)
    ids = bytearray()
    for i, (a, wa, b, wb) in enumerate(rows):
        m.positions.extend((0.1 * i, 0.5, 0.0))
        m.weights.extend((wa, wb))
        ids += bytes((0, TABLE.index(b) if b else 0, TABLE.index(a), 0))
    m.bone_ids = bytes(ids)
    return m


def decoded(payload):
    """``(bone a, weight a, bone b, weight b)`` per vertex of a weights payload."""
    raw = base64.b64decode(payload["data"])
    n = payload["n"]
    w = array("f")
    w.frombytes(raw[:n * 8])
    ids = raw[n * 8:]
    bones = payload["bones"]
    out = []
    for v in range(n):
        b = ids[v * 4:v * 4 + 4]
        out.append((bones[b[2]], round(w[v * 2], 3), bones[b[1]] if w[v * 2 + 1] > 0 else None,
                    round(w[v * 2 + 1], 3)))
    return out


BODY = [("bone_torso", 1.0, None, 0.0), ("bone_lelbow", 1.0, None, 0.0),
        ("bone_lhand", 0.7, "bone_lelbow", 0.3), ("bone_lupperarm", 0.6, "bone_lelbow", 0.4),
        ("bone_lhand", 0.5, "bone_torso", 0.5), ("bone_rhand", 1.0, None, 0.0),
        ("bone_relbow", 0.8, "bone_rhand", 0.2)]
FLAG = [("bone_rhand", 1.0, None, 0.0), ("bone_torso", 0.5, "bone_pelvis", 0.5)]
LEGS = [("bone_pelvis", 1.0, None, 0.0)] * 3


class FlagWeights(unittest.TestCase):
    def setUp(self):
        self.meshes = {1: model(BODY), 2: model(FLAG), 3: model(LEGS), 4: model(BODY)}
        self.project = {"objects": [{"id": 1}, {"id": 2}, {"id": 3}, {"id": 4, "hidden": True}]}
        for name, fn in (("object_mesh", lambda o, assets, mod_of: self.meshes[o["id"]]),
                         ("project_assets", lambda p: {})):
            p = patch.object(armory, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def test_the_flag_goes_whole_onto_the_upper_arm(self):
        out = flagbearer.flag_weights(self.project, [2], None)
        self.assertEqual({v[:2] for v in decoded(out["2"])}, {("bone_lupperarm", 1.0)})
        self.assertEqual(out["2"]["mode"], "rig")

    def test_the_left_forearm_and_hand_go_onto_the_upper_arm(self):
        out = flagbearer.flag_weights(self.project, [2], None)
        self.assertEqual(decoded(out["1"]), [
            ("bone_torso", 1.0, None, 0.0),             # the body is left alone
            ("bone_lupperarm", 1.0, None, 0.0),         # the forearm
            ("bone_lupperarm", 1.0, None, 0.0),         # the hand, both its bones
            ("bone_lupperarm", 1.0, None, 0.0),         # the elbow's blend
            ("bone_lupperarm", 0.5, "bone_torso", 0.5),  # a hand blended to the body keeps the body
            ("bone_rhand", 1.0, None, 0.0),             # the right arm still bends
            ("bone_relbow", 0.8, "bone_rhand", 0.2)])

    def test_untouched_and_hidden_objects_are_not_answered(self):
        out = flagbearer.flag_weights(self.project, [2], None)
        self.assertEqual(sorted(out), ["1", "2"])

    def test_no_flag_picked_still_rigs_the_hand(self):
        out = flagbearer.flag_weights(self.project, [], None)
        self.assertEqual(sorted(out), ["1"])

    def test_nothing_to_do_is_refused(self):
        with self.assertRaises(armory.ArmoryError):
            flagbearer.flag_weights({"objects": [{"id": 3}]}, [], None)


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
