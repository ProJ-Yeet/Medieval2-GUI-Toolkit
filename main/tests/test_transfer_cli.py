"""The command-line transfer, on two made-up mods: it plans, asks, writes and is undone (2026-12-23)."""
import contextlib
import io
import sys
import unittest
from unittest.mock import patch

import transfer_cli
from tests import test_armory_install as fixture
from unittransfer.mod import Mod
from unittransfer.transfer import undo


class CliTests(unittest.TestCase):
    def setUp(self):
        fixture.InstallTests.setUp(self)                # the destination: a mod with one unit, Guard
        self.dst = self.root
        fixture.InstallTests.setUp(self)
        self.src = self.root
        edu = self.src / "data/export_descr_unit.txt"
        edu.write_text(edu.read_text().replace("type Guard", "type Pikes").replace("dictionary guard", "dictionary pikes"))
        (self.src / "data/text/export_units.txt").write_text("{pikes}Pikes\n", encoding="utf-16")

    def run_cli(self, *args, answer=None):
        out = io.StringIO()
        with patch.object(sys, "argv", ["transfer_cli.py", "--from", str(self.src), "--to", str(self.dst), *args]), \
                patch("builtins.input", side_effect=[answer] if answer is not None else EOFError), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = transfer_cli.main()
        return code, out.getvalue()

    def files(self):
        return {p.relative_to(self.dst).as_posix(): p.read_bytes() for p in self.dst.rglob("*") if p.is_file()}

    def test_list_dry_run_and_no_write_nothing(self):
        before = self.files()
        self.assertEqual(self.run_cli("--list"), (0, "Pikes\n"))
        self.assertEqual(self.run_cli("--unit", "Pikes", "--dry-run")[0], 0)
        self.assertEqual(self.run_cli("--unit", "Pikes", answer="n")[0], 1)
        self.assertEqual(self.run_cli("--unit", "Pikes")[0], 1)      # nobody to ask
        self.assertEqual(self.run_cli("--unit", "Nobody", "--yes")[0], 2)
        self.assertEqual(self.files(), before)

    def test_yes_writes_the_unit_and_the_log_undoes_it(self):
        before = self.files()
        code, said = self.run_cli("--unit", "Pikes", "--yes")
        self.assertEqual(code, 0, said)
        self.assertIn("Pikes", Mod(self.dst).edu.by_type())
        tid = said.split("Transfer id: ")[1].split()[0]
        undo(tid)
        self.assertEqual({k: v for k, v in self.files().items() if k in before}, before)
        self.assertNotIn("Pikes", Mod(self.dst).edu.by_type())


if __name__ == "__main__":
    unittest.main()
