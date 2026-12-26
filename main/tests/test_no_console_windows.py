"""Phase 144h: nothing the toolkit starts by itself may flash a console window.

    python -m tests.test_no_console_windows

A server with no console of its own gives every console program it starts a new,
visible one, unless it is started with CREATE_NO_WINDOW. Read off the source: each
place that starts a program passes ``creationflags``, or is on the short list of
programs that are windows themselves (the game, Explorer, the person's own editor).
"""
import ast
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import animpack, startup  # noqa: E402

#: file -> how many places in it start a window of somebody's, or a program of another system
WINDOWS = {"armory.py": 2, "folder_dialog.py": 6, "vegtext.py": 1}
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


bare = {}
for f in [*sorted((ROOT / "unittransfer").rglob("*.py")), ROOT / "app.py"]:
    for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
        if not isinstance(n, ast.Call):
            continue
        what = ast.unparse(n.func)
        if what in ("os.system", "os.popen") or what in ("popen", "subprocess.run", "subprocess.Popen", "subprocess.call",
                                                         "subprocess.check_output", "subprocess.check_call"):
            if not any(k.arg in ("creationflags", None) for k in n.keywords):
                bare.setdefault(f.name, []).append(n.lineno)
print("  started without creationflags:", bare)
check("only the known windows are started without it", {k: len(v) for k, v in bare.items()} == WINDOWS)

if sys.platform == "win32":
    seen = {}

    def fake(cmd, **kw):
        seen.update(cmd=cmd, flags=kw.get("creationflags", 0))
        raise OSError("not really starting anything")

    with patch.object(subprocess, "run", fake):
        animpack.game_running()
    check("the look for a running game", seen["cmd"][0] == "tasklist" and seen["flags"] & subprocess.CREATE_NO_WINDOW)
    with patch.object(subprocess, "Popen", fake):
        try:
            startup.spawn_server(ROOT / "app.py", [])
        except OSError:
            pass
    check("the server: no window, and not DETACHED_PROCESS, which gives one to everything it starts",
          seen["flags"] & subprocess.CREATE_NO_WINDOW and not seen["flags"] & subprocess.DETACHED_PROCESS)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
