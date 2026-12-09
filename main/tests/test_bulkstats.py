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
        self.assertEqual(p["skipped"], [{"unit": "Horse", "stat": "sec_attack"}])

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
