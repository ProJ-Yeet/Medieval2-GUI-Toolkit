"""Phase 144e: the server as the toolkit's own window starts it (``app.py --window``).

    python -m tests.test_window_mode

Real servers, each on a free port and with a data folder of its own (``UT_DATA_DIR``).

1. It says where it is in the window's file, and does without what a browser
   session needs: no tab, no console settings, no stopping when a tab closes.
2. Each way it ends has its own exit code: Quit, a restart, an update that is
   being installed, already running, another build, a failed check. Without the
   flag they stay as they are, because the .bat holds its window open on them.
3. A restart, and an update, start the next server for the same window.
4. The window's process gone, however it went, the server goes too.
5. What stopped it is in the file, for the window to show; no message box.
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _tmp  # noqa: E402

tmp = Path(_tmp.mkdtemp(prefix="ut_window_"))
os.environ.update(UT_DATA_DIR=str(tmp / "own"), UT_NO_UPDATES="1", UT_NO_BROWSER="1")
import app  # noqa: E402
from unittransfer import startup, updater  # noqa: E402

ok = []
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
started = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def call(port, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))
    except OSError:
        return None


def read(file: Path) -> dict:
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def until(what, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = what()
        if got:
            return got
        time.sleep(0.2)
    return None


def window():
    """Something that lives as the window would: only its process id matters."""
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"], creationflags=HIDDEN)
    started.append(p)
    return p


def start(name, port, pid, data=None, settings=None):
    data = data or tmp / name / "data"
    if settings is not None:
        data.mkdir(parents=True)
        (data / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    p = subprocess.Popen([sys.executable, str(ROOT / "app.py"), "--port", str(port), "--window", str(pid),
                          str(tmp / name / "window.json")], cwd=ROOT, env={**os.environ, "UT_DATA_DIR": str(data)},
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN)
    started.append(p)
    return p, tmp / name / "window.json"


def ended(p, seconds=30):
    try:
        return p.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return None


print("1) where it is, and what it does without")
win, port, port2 = window(), free_port(), free_port()
one, file1 = start("one", port, win.pid, settings={"show_console": True, "open_browser": True})
win2 = window()
two, file2 = start("two", port2, win2.pid, settings={})
at = until(lambda: read(file1).get("port") and read(file1)) or {}
until(lambda: read(file2).get("port"))
check("the file names its port, its process and the build", at.get("port") == port and at.get("pid") == one.pid
      and at.get("version") == app.__version__ and Path(at.get("root") or ".") == ROOT)
check("which answers by then", (call(port, "/api/ping") or {}).get("pid") == one.pid)
check("the page is told it is in a window", (call(port, "/api/settings") or {}).get("window") is True
      and (call(port, "/api/settings", {"look": "x"}) or {}).get("window") is True)
check("and that is not saved as a setting", "window" not in read(tmp / "one" / "data" / "settings.json"))
call(port, "/api/heartbeat", {})
call(port, "/api/bye", {})
closed = time.monotonic()

print("\n2) already running, a failed check, an update")
again, file3 = start("three", port, win.pid)
check("a second one for the same build ends with its own code", ended(again) == startup.EXIT_RUNNING)
check("and its file names the server that is there", read(file3).get("pid") == one.pid and read(file3).get("port") == port)
(tmp / "a_file").write_text("x")
broken, file4 = start("four", free_port(), win.pid, data=tmp / "a_file" / "data")
check("a failed check ends with the launcher's code, and no message box waits for a click", ended(broken) == app.EXIT_PREFLIGHT)
check("and the reason is in the file", "config/ writable" in read(file4).get("error", ""))
args = ["--port", str(free_port())]
file5 = tmp / "five.json"
seen = {}


def applying(root, port, no_browser=False, extra=()):
    seen.update(no_browser=no_browser, extra=list(extra))
    return True


with patch.object(updater, "apply_on_launch", applying):
    check("an update being installed: its own code", app.main(args + ["--window", "1", str(file5)]) == startup.EXIT_UPDATING)
    check("and what installs it starts the next server for the same window",
          seen["no_browser"] and seen["extra"] == ["--window", "1", str(file5)])
    check("without the flag it ends with 0 as before", app.main(["--serve"] + args) == 0 and seen["extra"] == [])
codes = {0, 1, app.EXIT_PREFLIGHT, app.EXIT_NO_BROWSER, app.EXIT_OTHER_BUILD, app.EXIT_BROWSER_DISABLED,
         startup.EXIT_RUNNING, startup.EXIT_RESTARTING, startup.EXIT_UPDATING}
check("no two codes are the same", len(codes) == 9)

print("\n3) Restart, and the window gone")
call(port2, "/api/restart", {"console": True})
check("a restart ends with its own code", ended(two) == startup.EXIT_RESTARTING)
new = until(lambda: read(file2).get("pid") != two.pid and read(file2)) or {}
check("the next server is on the same port and in the same file", new.get("port") == port2
      and (call(port2, "/api/ping") or {}).get("pid") == new.get("pid"))
check("and still belongs to the window", (call(port2, "/api/settings") or {}).get("window") is True)
win2.kill()
check("the window killed: the server stops by itself", until(lambda: call(port2, "/api/ping") is None, 20))

print("\n4) a closed tab and Quit")
time.sleep(max(0.0, closed + 12 - time.monotonic()))
check("twelve seconds after a page said goodbye it still runs", one.poll() is None and call(port, "/api/ping"))
call(port, "/api/quit", {})
check("Quit ends with 0", ended(one) == 0)
said = (tmp / "one" / "data" / "server.log").read_text(encoding="utf-8")
check("it opened no tab, and took no console for its own", "UT_NO_BROWSER is set" not in said and "in your default browser" not in said
      and "Ctrl+C here, or Quit" not in said)

for p in started:
    if p.poll() is None:
        p.kill()
print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
