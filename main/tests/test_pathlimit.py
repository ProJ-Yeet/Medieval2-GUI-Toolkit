"""Health's check, and the Armory install's warning, for a modeldb path long
enough to crash a battle (measured on Divide and Conquer, 2026-12-09: 127
characters crashed, 120 loaded).

Run:  python -m tests.test_pathlimit

What has to hold:

* a 127 character path is fatal, 121 to 126 a warning, 120 and under nothing;
* the rule finds the long paths in battle_models.modeldb, at their lines,
  and passes the short ones and the lines that are not paths;
* the rule is one Health runs (it is in crashrules' RULES);
* the install warns about a long entry name, and not about a short one.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import _tmp  # noqa: E402
from unittransfer import armunit, crashrules                       # noqa: E402
from unittransfer.mod import Mod                                    # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def path(n, ext=".texture"):
    head = "unit_models/_units/"
    return head + "x" * (n - len(head) - len(ext)) + ext


check("127 characters is fatal", crashrules.path_severity(path(127)) == "fatal")
check("126 is a warning", crashrules.path_severity(path(126)) == "warn")
check("121 is a warning", crashrules.path_severity(path(121)) == "warn")
check("120 is safe", crashrules.path_severity(path(120)) == "")

lines = ["", "30 some_model", "1 1",
         f"127 {path(127)}",                       # line 4
         f"120 {path(120)}",                       # line 5: loads
         f"123 {path(123, '.mesh')} 14000",        # line 6
         "27 MTW2_Fast_Longbowman_String 15 MTW2_Non_Shield"]
tmp = Path(_tmp.mkdtemp(prefix="ut_pathlimit_"))
db = tmp / "M" / "data" / "unit_models" / "battle_models.modeldb"
db.parent.mkdir(parents=True)
db.write_bytes("\r\n".join(lines).encode("latin-1"))
mod = Mod(tmp / "M")

found = crashrules._modeldb_path_long(mod)
check("two long paths found", [(f.line, f.severity) for f in found] == [(4, "fatal"), (6, "warn")])
check("  naming the path and its length", path(127) in found[0].message and "127" in found[0].message)
check("the rule is one Health runs", any(r.code == "modeldb.path_long" for r in crashrules.RULES))

long_req = {"name": "mordor_t3_morgul_archer_ug2_v1",
            "folder": "unit_models/_units/keyforce/mordor/mordor_t3_morgul_archer_ug2_v1"}
short_req = {"name": "t3_mgl_arc_ug2_v1", "folder": "unit_models/_units/keyforce/mordor/t3_mgl_arc_ug2_v1"}
note = armunit._path_note(long_req)
check("the install warns about the name that crashed", "127" in note and "attach_normal" in note)
check("  and not about the short one", armunit._path_note(short_req) == "")
check("  nor about a name in the default folder",
      armunit._path_note({"name": "black_num_key_a1"}) == "")

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
