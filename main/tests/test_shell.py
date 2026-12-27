"""The toolkit's own window and its installer (shell/): that they agree with the server and
the updater they rely on, and that the window's program compiles.

What it does on screen is driven by hand or by a script over WebView2's debugging port
(EXE_PLAN.md, phase 145). The compiler is part of Windows; Microsoft's WebView2 files come out
of the build cache, and without them that part is skipped by name.

    python -m tests.test_shell
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev" / "release"))

import build_installer  # noqa: E402

from tests import _tmp  # noqa: E402
from unittransfer import startup, update_worker  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


window = (ROOT / "shell" / "M2GuiKit.cs").read_text(encoding="utf-8")
setup = (ROOT / "shell" / "setup.iss").read_text(encoding="utf-8")

codes = {k: int(v) for k, v in re.findall(r"(\w+) = (\d+)", re.search(r"const int (Quit[^;]+);", window).group(1))}
check(f"how a server ends means the same on both sides {codes}", codes == {
    "Quit": 0, "Running": startup.EXIT_RUNNING, "Restarting": startup.EXIT_RESTARTING, "Updating": startup.EXIT_UPDATING})
check("it starts the server as app.py takes it", '--window " + Process.GetCurrentProcess().Id' in window
      and 'a == "--window"' in (ROOT / "app.py").read_text(encoding="utf-8"))
check("and gives it the user's data folder", 'EnvironmentVariables["UT_DATA_DIR"]' in window
      and "UT_DATA_DIR" in (ROOT / "unittransfer" / "config.py").read_text(encoding="utf-8"))

# A folder of the program is refused by the updater when it holds a file it does not know, so an
# installation over an older one clears every folder a release is made of.
cleared = set(re.findall(r'Type: filesandordirs; Name: "\{app\}\\toolkit\\([\w.]+)"', setup.split("[UninstallDelete]")[0]))
folders = {c for c in update_worker.COMPONENTS if "." not in c and c not in ("LICENSE", "NOTICE", "lua")}
check(f"the installer clears the program's folders before it writes {sorted(cleared)}", folders <= cleared)
check("it asks for no administrator", "PrivilegesRequired=lowest" in setup)
check("and never touches the user's folder", "userprofile" not in setup.lower() and "UT_DATA_DIR" not in setup)

package = build_installer.CACHE / build_installer.WEBVIEW2[0].rsplit("/", 1)[-1]
if build_installer.CSC.is_file() and package.is_file():
    out = Path(_tmp.mkdtemp(prefix="ut_shell_"))
    exe = build_installer.build_shell(out)
    check(f"the window compiles, without a warning ({exe.stat().st_size:,} bytes)", exe.read_bytes()[:2] == b"MZ")
    check("with what it needs beside it", all((out / n).is_file() for n in build_installer.WEBVIEW2_FILES.values()))
else:
    print("  SKIPPED: the window's program is not compiled (no .NET Framework compiler, or no WebView2 package in .cache/build)")

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
