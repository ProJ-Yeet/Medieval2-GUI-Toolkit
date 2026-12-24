"""The Unit Editor's bulk stats (2026-12-09): the ticked units' numeric stats
set, added to, multiplied or moved by a percent, straight into the EDU.

    python -m tests.test_bulkstats

Planning writes nothing; applying writes one Log entry whose Undo puts the
EDU back byte for byte; a stat a unit lacks is skipped and said so; whole
numbers round half up and never go below 0; an old token is refused.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from unittransfer import bulkstats, config
from unittransfer import unit_sheets as sheets
from unittransfer.mod import Mod
from unittransfer.transfer import undo

EDU = '''type Guard
category infantry
class heavy
soldier guard, 60, 0, 1
stat_pri 5, 2, no, 0, 0, melee, simple, piercing, sword, 20, 1
stat_sec 3, 1, no, 0, 0, melee, simple, piercing, knife, 20, 1
stat_pri_armour 4, 6, 3, metal
stat_cost 1, 500, 150, 50, 60, 500, 4, 0

type Horse
category cavalry
class heavy
soldier horse, 30, 0, 1
stat_pri 7, 5, no, 0, 0, melee, simple, piercing, spear, 20, 1
stat_pri_armour 3, 4, 0, metal
stat_cost 1, 700, 210, 50, 60, 700, 4, 0
'''

# The suggestion this covers: every unit with `prec` on its primary weapon,
# their charge distance set in one go.
ARMED = '''type Javelins
category infantry
soldier javelins, 40, 0, 1
attributes sea_faring, hardy
formation 1.2, 1.2, 2.4, 2.4, 5, square
stat_pri 8, 3, javelin, 60, 2, thrown, missile_mechanical, piercing, spear, 25, 1
stat_pri_attr\t\tprec, thrown ; keep this note
stat_sec 5, 2, no, 0, 0, melee, melee_blade, slashing, sword, 25, 1
stat_sec_attr no
stat_mental 6, normal, trained
stat_charge_dist 10
stat_fire_delay 0

type Pikes
category infantry
soldier pikes, 60, 0, 1
formation 1.2, 1.2, 2.4, 2.4, 5, phalanx, square
stat_pri 6, 2, no, 0, 0, melee, melee_simple, piercing, spear, 25, 1
stat_pri_attr no
stat_sec 0, 0, no, 0, 0, no, melee_simple, blunt, none, 25, 1
stat_sec_attr no
stat_mental 8, disciplined, trained, lock_morale
stat_fire_delay 0
'''


class SuggestionTests(unittest.TestCase):
    def setUp(self):
        BulkStatsTests.setUp(self)
        self.original = ARMED.replace("\n", "\r\n").encode("latin-1")
        (self.mod.data / "export_descr_unit.txt").write_bytes(self.original)
        self.mod = Mod(self.mod.root)

    edu = lambda self: self.mod.edu_path.read_bytes()

    def write(self, types, ops):
        p = bulkstats.plan(self.mod, types, ops)
        return p, bulkstats.apply(self.mod, types, ops, p["plan_token"])

    def test_prec_units_charge_distance_written_and_undone(self):
        prec = [u.type for u in self.mod.edu.units if "prec" in u.stat_pri_attr]
        self.assertEqual(prec, ["Javelins"])
        p, rec = self.write(prec, [{"stat": "charge_dist", "op": "set", "value": 35}])
        self.assertEqual(p["rows"], [{"unit": "Javelins", "stat": "charge_dist", "before": 10, "after": 35}])
        self.assertEqual(self.edu(), self.original.replace(b"stat_charge_dist 10", b"stat_charge_dist 35"))
        undo(rec["id"])
        self.assertEqual(self.edu(), self.original)

    def test_charge_distance_line_added_in_its_place_only_when_set(self):
        p = bulkstats.plan(self.mod, ["Pikes"], [{"stat": "charge_dist", "op": "add", "value": 5}])
        self.assertEqual((p["rows"], p["units"]), ([], 0))
        self.assertEqual(p["skipped"][0]["reason"], "the unit has no such value")
        self.write(["Pikes"], [{"stat": "charge_dist", "op": "set", "value": 30}])
        lines = self.edu().decode("latin-1").split("type Pikes")[1].split()
        self.assertLess(lines.index("stat_mental"), lines.index("stat_charge_dist"))
        self.assertLess(lines.index("stat_charge_dist"), lines.index("stat_fire_delay"))

    def test_weapon_attributes_added_and_removed(self):
        _p, rec = self.write(["Javelins"], [{"stat": "pri_attributes", "op": "add", "value": "ap"},
                                            {"stat": "sec_attributes", "op": "add", "value": "bp"}])
        self.assertIn(b"stat_pri_attr\t\tprec, thrown, ap ; keep this note", self.edu())
        self.assertIn(b"stat_sec_attr bp\r\n", self.edu())        # `no` replaced
        self.write(["Javelins"], [{"stat": "sec_attributes", "op": "remove", "value": "bp"}])
        self.assertIn(b"stat_sec_attr no\r\n", self.edu())        # and written back

    def test_no_secondary_weapon_and_no_change_are_skipped_with_the_reason(self):
        p = bulkstats.plan(self.mod, ["Javelins", "Pikes"],
                           [{"stat": "sec_attributes", "op": "add", "value": "ap"},
                            {"stat": "attributes", "op": "remove", "value": "hardy"}])
        self.assertEqual([(s["unit"], s["stat"], str(s["reason"])) for s in p["skipped"]],
                         [("Pikes", "sec_attributes", "no secondary weapon"),
                          ("Pikes", "attributes", "nothing would change")])
        self.assertEqual([(r["stat"], r["after"]) for r in p["rows"]],
                         [("sec_attributes", ["ap"]), ("attributes", ["sea_faring"])])

    def test_formation_words_discipline_and_training(self):
        ops = [{"stat": "formation_shape", "op": "set", "value": "horde"},
               {"stat": "formation_special", "op": "set", "value": "wedge"},
               {"stat": "discipline", "op": "set", "value": "impetuous"},
               {"stat": "training", "op": "set", "value": "highly_trained"}]
        _p, rec = self.write(["Javelins", "Pikes"], ops)
        text = self.edu().decode("latin-1")
        self.assertIn("5, horde, wedge\r\n", text)        # Javelins gains a second word
        self.assertIn("5, wedge, horde\r\n", text)        # Pikes keeps its order
        self.assertIn("stat_mental 8, impetuous, highly_trained, lock_morale", text)
        self.write(["Javelins"], [{"stat": "formation_special", "op": "set", "value": ""}])
        self.assertIn("5, horde\r\n", self.edu().decode("latin-1"))

    def test_values_come_from_the_known_lists(self):
        known = bulkstats.choices(self.mod)
        self.assertIn("prec", known["lists"]["pri_attributes"])
        self.assertIn("", known["words"]["formation_special"])
        self.assertNotIn("square", known["words"]["formation_special"])
        for stat, op, value in [("pri_attributes", "add", "nonsense"), ("pri_attributes", "set", "ap"),
                                ("discipline", "set", "brave"), ("training", "add", "trained")]:
            with self.assertRaises(bulkstats.BulkError):
                bulkstats.plan(self.mod, ["Javelins"], [{"stat": stat, "op": op, "value": value}])


class BulkStatsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        data = root / "mods/fixture/data"
        data.mkdir(parents=True)
        self.original = EDU.replace("\n", "\r\n").encode("latin-1")
        (data / "export_descr_unit.txt").write_bytes(self.original)
        for key, value in [("CONFIG_DIR", root / "config"), ("BACKUP_DIR", root / "config/backups"),
                           ("LOG_PATH", root / "config/transfers.json"),
                           ("SETTINGS_PATH", root / "config/settings.json")]:
            p = patch.object(config, key, value)
            p.start()
            self.addCleanup(p.stop)
        self.mod = Mod(data.parent)

    def edu(self):
        return self.mod.edu_path.read_bytes()

    def test_plan_writes_nothing_and_lists_each_change(self):
        p = bulkstats.plan(self.mod, ["Guard", "Horse"], [{"stat": "recruit_cost", "op": "percent", "value": 10}])
        self.assertEqual(self.edu(), self.original)
        self.assertEqual(p["units"], 2)
        self.assertEqual(sorted((r["unit"], r["before"], r["after"]) for r in p["rows"]),
                         [("Guard", 500, 550), ("Horse", 700, 770)])

    def test_apply_is_one_log_entry_and_undo_puts_it_back(self):
        ops = [{"stat": "attack", "op": "add", "value": 2}, {"stat": "upkeep", "op": "multiply", "value": 1.5}]
        p = bulkstats.plan(self.mod, ["Guard", "Horse"], ops)
        rec = bulkstats.apply(self.mod, ["Guard", "Horse"], ops, p["plan_token"])
        text = self.edu().decode("latin-1")
        self.assertIn("stat_pri 7, 2, no", text)            # Guard 5 + 2
        self.assertIn("stat_pri 9, 5, no", text)            # Horse 7 + 2
        self.assertIn("stat_cost 1, 500, 225, 50", text)    # 150 x 1.5
        self.assertIn("stat_cost 1, 700, 315, 50", text)
        self.assertIn("\r\n", text)                         # the file's own line ends kept
        self.assertEqual(rec["mode"], "edit")
        undo(rec["id"])
        self.assertEqual(self.edu(), self.original)

    def test_a_stat_the_unit_lacks_is_skipped_not_added(self):
        p = bulkstats.plan(self.mod, ["Guard", "Horse"], [{"stat": "sec_attack", "op": "set", "value": 9}])
        self.assertEqual([r["unit"] for r in p["rows"]], ["Guard"])
        self.assertEqual(p["skipped"], [{"unit": "Horse", "stat": "sec_attack", "reason": "the unit has no such value"}])

    def test_rounds_half_up_and_stops_at_zero(self):
        p = bulkstats.plan(self.mod, ["Guard"], [{"stat": "attack", "op": "multiply", "value": 0.5},
                                                 {"stat": "shield", "op": "add", "value": -10}])
        got = {r["stat"]: r["after"] for r in p["rows"]}
        self.assertEqual(got, {"attack": 3, "shield": 0})   # 2.5 up to 3; 3 - 10 held at 0

    def test_two_changes_on_one_stat_compound(self):
        p = bulkstats.plan(self.mod, ["Guard"], [{"stat": "defense", "op": "add", "value": 4},
                                                 {"stat": "defense", "op": "multiply", "value": 2}])
        self.assertEqual([(r["before"], r["after"]) for r in p["rows"]], [(6, 20)])

    def test_refusals(self):
        for types, ops in [([], [{"stat": "attack", "op": "set", "value": 1}]),
                           (["Guard"], []),
                           (["Guard"], [{"stat": "category", "op": "set", "value": 1}]),
                           (["Guard"], [{"stat": "attack", "op": "divide", "value": 2}]),
                           (["Guard"], [{"stat": "attack", "op": "set", "value": "x"}]),
                           (["Nobody"], [{"stat": "attack", "op": "set", "value": 1}])]:
            with self.assertRaises(ValueError):
                bulkstats.plan(self.mod, types, ops)

    def test_an_old_token_is_refused(self):
        ops = [{"stat": "attack", "op": "set", "value": 12}]
        p = bulkstats.plan(self.mod, ["Guard"], ops)
        self.mod.edu_path.write_bytes(self.original.replace(b"stat_cost 1, 500", b"stat_cost 2, 500"))
        with self.assertRaises(sheets.SheetError):
            bulkstats.apply(self.mod, ["Guard"], ops, p["plan_token"])


if __name__ == "__main__":
    unittest.main()
