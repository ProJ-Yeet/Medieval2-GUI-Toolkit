"""Startup preflight, icon prewarming, and the two-process launch.

The launcher always gives the tool a real console so a failed start is *readable*
instead of a window that flashes and vanishes. This module provides the pieces
that behaviour needs:

  * :func:`preflight` - check everything that can stop the tool booting and report
    each result as a line, so the console says *why* it failed.
  * :func:`prewarm_icons` - decode a mod's unit cards up front with a progress
    line, because a cold cache means hundreds of TGA→PNG conversions and the grid
    otherwise sits there looking broken.
  * :func:`spawn_server` / :func:`follow_until_ready` - run the server as a
    detached child and mirror its log into the console until it reports ready, so
    the console can simply *exit* once startup is done.

Why a detached child rather than hiding our own window: on Windows Terminal (the
default console host since Win11) ``ShowWindow(GetConsoleWindow(), SW_HIDE)`` is a
no-op - the visible window belongs to WindowsTerminal.exe, not to us. Ending the
console *process* is the only thing that reliably closes the window, so the
server has to be a separate process that outlives it.

With "Show console window" ON the server instead runs in the foreground of that
console, so its output keeps streaming and Ctrl+C still stops it.
"""
from __future__ import annotations
import re

import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

from . import config
from .logutil import log

MIN_PYTHON = (3, 9)

#: logged by the server once it is listening, the tab is open and the icons are
#: warm - the launcher waits for this line, then closes the console.
READY_MARKER = "STARTUP-COMPLETE"
#: logged when the server came up fine but no browser could be opened. The
#: launcher must then KEEP its window, because auto-closing it would leave the
#: user with no window and no tab - indistinguishable from "nothing happened".
BROWSER_FAILED_MARKER = "BROWSER-NOT-OPENED"

# ---- how a server started by the toolkit's own window ends (app.py --window) ----
# On from the launcher's codes in app.py. Without the window these three end with 0,
# as they always did: the launcher holds its window open on any other number.
#: This build is on the port already; the window's file says where.
EXIT_RUNNING = 6
#: Its replacement is starting on the same port and writes the same file.
EXIT_RESTARTING = 7
#: An update is being installed, and the new version's server writes the file then.
EXIT_UPDATING = 8


# --------------------------------------------------------------------------
class Check:
    """One preflight result. ``fatal`` means the tool cannot run."""

    def __init__(self, name: str, ok: bool, detail: str = "", fatal: bool = False):
        self.name, self.ok, self.detail, self.fatal = name, ok, detail, fatal

    @property
    def blocking(self) -> bool:
        return self.fatal and not self.ok

    def line(self) -> str:
        mark = "ok  " if self.ok else ("FAIL" if self.fatal else "warn")
        return f"  [{mark}] {self.name}" + (f" - {self.detail}" if self.detail else "")


#: WSAEACCES. Windows answers a bind with it, rather than "address in use", when
#: another program holds the port exclusively (``SO_EXCLUSIVEADDRUSE``, often on
#: 0.0.0.0 and not even listening), when the port sits in a range Hyper-V/WinNAT
#: reserved, or when a firewall or antivirus refuses the program the socket.
WSAEACCES = 10013


def bind_error_hint(port: int, e: OSError, suggest_port: bool = True) -> str:
    """One line saying why binding ``port`` failed, in words a player can act on.

    ``suggest_port`` is off when the caller is about to move to another port by
    itself: telling someone to relaunch with --port, in the same breath as doing
    it for them, reads as an instruction they still have to follow.
    """
    if getattr(e, "winerror", None) == WSAEACCES:
        advice = (f" - relaunch with --port 18756, or allow {sys.executable} in "
                  f"the firewall" if suggest_port else "")
        return (f"Windows refused access to port {port} (WinError 10013). Another "
                f"program has it locked, the port is reserved by Windows, or a "
                f"firewall/antivirus is blocking this program{advice}")
    return ("in use by another program"
            + (f" - relaunch with --port {port + 1}" if suggest_port else ""))


#: Where to go when the wanted port cannot be bound, in order. The neighbours
#: come first so a person who was told "8756" still lands somewhere they can
#: guess, then the far-apart ones, which is what helps when the whole 8000s
#: block is spoken for (Hyper-V reservations come in runs, and so do the ports a
#: security suite claims).
FALLBACK_OFFSETS = (1, 2, 3)
FALLBACK_PORTS = (18756, 28756, 38756, 48756)


def fallback_ports(preferred: int) -> List[int]:
    """Ports to try after ``preferred``, nearest first, without repeats."""
    out = [preferred + n for n in FALLBACK_OFFSETS]
    out += [p for p in FALLBACK_PORTS if p != preferred and p not in out]
    return [p for p in out if 1024 < p < 65536]


def first_bindable(ports: Sequence[int], host: str = "127.0.0.1") -> Optional[int]:
    """The first of ``ports`` this process could actually bind, or None."""
    for p in ports:
        if bind_error(p, host) is None:
            return p
    return None


def bind_error(port: int, host: str = "127.0.0.1") -> Optional[OSError]:
    """What binding ``port`` the way the server does would fail with, if anything.

    Connecting only finds a LISTENER. A port that is bound but not listening,
    held exclusively, reserved, or firewalled refuses the connection just the
    same, and then the server dies on its own bind after a preflight that said
    "free". So the preflight binds as well, with the server's own reuse setting
    (off on Windows, on elsewhere, see ``server._Server``) so the two agree.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError as e:
            return e
    return None


def _port_state(port: int, host: str = "127.0.0.1") -> Tuple[bool, str]:
    """(free, detail). A port held by OUR server is reported as such."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        refused = s.connect_ex((host, port)) != 0
    if refused:
        err = bind_error(port, host)
        return (True, "free") if err is None else (False, bind_error_hint(port, err))
    # something is listening - is it us?
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/ping", timeout=2) as r:
            info = json.loads(r.read().decode("utf-8"))
        if info.get("app") == "unit-transfer":
            # Name the build and the folder it came from, not just "a toolkit".
            # This line is the first place a second install shows up, and "its
            # window will be reopened" is only true when it is the same build -
            # app.py stops rather than reopen somebody else's (_is_this_build).
            return False, (f"already running: {info.get('version') or 'unknown build'}"
                           f" from {info.get('root') or 'unknown folder'}"
                           f" (pid {info.get('pid')})")
    except Exception:
        pass
    return False, "in use by another program - relaunch with --port 8757"


def preflight(port: int, web_dir: Path) -> List[Check]:
    """Everything that can stop the tool booting, each as a reportable line."""
    checks: List[Check] = []

    v = sys.version_info
    checks.append(Check(
        f"Python {v.major}.{v.minor}.{v.micro}", v[:2] >= MIN_PYTHON,
        "" if v[:2] >= MIN_PYTHON else f"need {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer",
        fatal=True))

    try:
        import PIL                                        # noqa: F401
        from PIL import Image                             # noqa: F401
        checks.append(Check("Pillow (unit icons)", True, f"version {PIL.__version__}"))
    except Exception as exc:                              # noqa: BLE001
        checks.append(Check("Pillow (unit icons)", False,
                            f"not importable ({exc}) - run: pip install pillow", fatal=True))

    idx = web_dir / "index.html"
    checks.append(Check("web/index.html", idx.is_file(),
                        str(idx) if not idx.is_file() else "", fatal=True))

    try:
        config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        probe = config.CONFIG_DIR / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        checks.append(Check("config/ writable", True, str(config.CONFIG_DIR)))
    except OSError as exc:
        checks.append(Check("config/ writable", False,
                            f"{config.CONFIG_DIR}: {exc}", fatal=True))

    root = config.get_med2_root()
    if not root:
        checks.append(Check("MED2 root", False, "not set yet - choose it in the UI (⚙)"))
    else:
        rp = Path(root)
        mods = rp / "mods" if (rp / "mods").is_dir() else rp
        if not rp.exists():
            checks.append(Check("MED2 root", False, f"{rp} no longer exists - reset it in the UI (⚙)"))
        else:
            found = sorted(c.name for c in mods.iterdir()
                           if c.is_dir() and (c / "data").is_dir()) if mods.is_dir() else []
            checks.append(Check(
                "MED2 root", bool(found),
                f"{mods} - {len(found)} mod(s): {', '.join(found)}" if found
                else f"{mods} has no folders with a data/ subfolder"))

    free, detail = _port_state(port)
    # A port held by ANOTHER program is fatal - nothing downstream can recover.
    # A port held by our own server is not: that path reopens the running window.
    ours = "already running" in detail
    checks.append(Check(f"port {port}", free, detail, fatal=not ours))
    return checks


def report(checks: List[Check]) -> bool:
    """Log every check; return True when nothing fatal failed."""
    from .logutil import FILE_ONLY
    # every check in the file; on screen only the ones that did not pass, and
    # one line saying the rest did
    log.info("Startup checks:", extra=FILE_ONLY)
    for c in checks:
        if c.ok:
            log.info("%s", c.line(), extra=FILE_ONLY)
        else:
            (log.error if c.fatal else log.warning)("%s%s", c.name, f": {c.detail}" if c.detail else "")
    passed = sum(1 for c in checks if c.ok)
    bad = [c for c in checks if c.blocking]
    if bad:
        log.error("")
        log.error("The toolkit cannot start - %d thing(s) above need fixing first.", len(bad))
        log.error("The whole story is in %s (send it along if you ask for help).",
                  config.CONFIG_DIR / "server.log")
        return False
    if passed == len(checks):
        log.info("✓ Everything it needs is in place (%d checks).", passed)
    return True


# --------------------------------------------------------------------------
def prewarm_icons(registry, mod_names: List[str], every: float = 0.5,
                  should_stop: Optional[Callable[[], bool]] = None) -> int:
    """Decode the unit CARDS of ``mod_names`` to PNG, logging progress.

    A cold icon cache means one TGA→PNG conversion per unit (hundreds per mod),
    which is the slowest part of a first run. Doing it up front - with a progress
    line at most every ``every`` seconds - means the console reports what the tool
    is busy with while the grid fills in. Cached icons are near-free, so a warm
    start passes through in a moment.

    Only the grid's card icons are warmed; the larger info cards are rare enough
    per view that converting them lazily is cheaper than doubling this pass.
    ``should_stop`` lets a shutdown cut the work short. Returns the number
    actually converted.
    """
    converted = 0
    for name in mod_names:
        if not name or (should_stop and should_stop()):
            continue
        try:
            mod = registry.get(name)
        except Exception as exc:                          # noqa: BLE001
            log.warning("icons: skipping %r (%s)", name, exc)
            continue
        units = mod.edu.units
        total = len(units)
        log.info("icons: converting unit cards for %s (%d units)…", name, total)
        hits = misses = 0
        last = time.monotonic()
        started = last
        for i, u in enumerate(units, 1):
            if should_stop and should_stop():
                log.info("icons: %s stopped at %d/%d (shutting down)", name, i, total)
                return converted
            src = mod.find_unit_card(u)
            if src is not None:
                # a cached icon is a file-exists check; a new one is a decode
                if registry.icons.is_cached(src):
                    hits += 1
                else:
                    registry.icons.png_bytes(src)
                    misses += 1
                    converted += 1
            now = time.monotonic()
            if now - last >= every or i == total:
                last = now
                log.info("icons: %s  %d/%d (%d%%) - %d converted, %d already cached",
                         name, i, total, i * 100 // max(total, 1), misses, hits)
        log.info("icons: %s done - %d converted, %d cached, %.1fs",
                 name, misses, hits, time.monotonic() - started)
    return converted


# --------------------------------------------------------------------------
def server_log_path() -> Path:
    """Where the log is actually being written (may not be config/ - see logutil)."""
    from .logutil import log_path
    return log_path() or (config.CONFIG_DIR / "server.log")


def _pythonw() -> str:
    """The windowless interpreter, so the detached server has no console at all.

    Falls back to the current interpreter when ``pythonw.exe`` isn't beside it
    (the server then keeps an invisible console of its own, which is harmless).
    """
    exe = Path(sys.executable)
    if os.name == "nt":
        cand = exe.with_name(exe.name.replace("python", "pythonw"))
        if cand.name != exe.name and cand.exists():
            return str(cand)
    return str(exe)


def _python_console(exe: Optional[str] = None) -> Optional[str]:
    """The console interpreter, or ``None`` when there is none to be had (93a).

    A server started by the normal launch runs on ``pythonw.exe`` (see
    :func:`_pythonw`), so in the server a restart comes from, ``sys.executable``
    is the WINDOWLESS one - and a new console handed to it stays empty, which is
    the report: "Restart now to apply it" came back with no console. The one to
    use is ``python.exe`` beside it.
    """
    p = Path(exe or sys.executable)
    if os.name != "nt":
        return str(p)
    low = p.name.lower()
    if low.startswith("pythonw"):
        cand = p.with_name(p.name[:6] + p.name[7:])     # pythonw.exe -> python.exe
        return str(cand) if cand.exists() else None
    return str(p)


def port_free(port: int, host: str = "127.0.0.1") -> bool:
    """True when this process could BIND ``port`` right now.

    Asked by binding rather than connecting, because connecting cannot answer it.
    With a timeout set, ``connect_ex`` returns ``WSAEWOULDBLOCK`` both for a
    closed port and for a listener whose accept queue is full; and on a machine
    that filters loopback, a *closed* port times out instead of refusing - so
    "the connection failed" means neither free nor held. Binding is the actual
    question a starting server asks, and the OS answers it exactly.

    Deliberately without ``SO_REUSEADDR``: on Windows that would let this bind a
    port another server is still serving, which is the one thing this must never
    report as free.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def wait_for_port(port: int, host: str = "127.0.0.1",
                  timeout: float = 20.0) -> bool:
    """Block until nothing is listening on ``port``. True if it came free.

    Used by a restart in place: the server handing the port over cannot stop
    before it has answered the request asking it to, so its replacement starts
    first and waits here for the handover.
    """
    deadline = time.time() + timeout
    while True:
        if port_free(port, host):
            return True
        if time.time() >= deadline:
            return False
        time.sleep(0.25)


def spawn_server(app_path: Path, args: List[str],
                 console: bool = False) -> subprocess.Popen:
    """Start the server as a child with no window that outlives this console.

    ``console=True`` gives the child a console window of its own, and runs it on
    the console interpreter so its output actually lands there. That is what
    "Keep the console window open" does to a session that is *already* running:
    the setting is read once, at launch, so switching it used to do nothing until
    the next one - which reads as the setting being broken.
    """
    flags = 0
    exe = _pythonw()
    io = subprocess.DEVNULL
    if os.name == "nt":
        group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if console:
            flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) | group
            # 93a: the console interpreter, even from a server on pythonw.exe
            exe = _python_console() or sys.executable
            io = None                   # inherit the new console's own handles
        else:
            # not DETACHED_PROCESS: with no console at all, each console program
            # the server starts would be given a new one, on screen
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | group
    return subprocess.Popen(
        [exe, str(app_path), "--serve", *args],
        cwd=str(app_path.parent), creationflags=flags, close_fds=True,
        stdin=subprocess.DEVNULL, stdout=io, stderr=io)


_FILE_LINE = re.compile(r"^\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d)\s+(DEBUG|INFO|WARNING|ERROR|CRITICAL)\s+(.*)$")


def console_line(line: str) -> str:
    """A line of server.log as the launcher's window shows it while the server
    starts, or "" to leave it out. The server writes everything to the file;
    the window only needs what is wrong and what it is busy with: warnings and
    errors (with a mark, not the level's name) and the card conversion's
    progress. The launcher's own lines say when it is ready."""
    m = _FILE_LINE.match(line.rstrip())
    if not m:
        return line.rstrip() if line.strip() and not line.startswith(" ") else ""
    when, level, msg = m.groups()
    if level in ("WARNING", "ERROR", "CRITICAL"):
        return f"{when}  {'⚠' if level == 'WARNING' else '✗'} {msg}"
    if level == "INFO" and msg.startswith("icons:") and "no remembered mods" not in msg:
        return f"{when}  {msg[len('icons:'):].strip()}"
    return ""


def follow_until_ready(proc: subprocess.Popen, offset: int,
                       timeout: float = 300.0) -> Tuple[bool, str, bool]:
    """Mirror the server's log to this console until it reports ready.

    ``offset`` is the size of ``server.log`` at spawn time, so only the child's
    lines are echoed (not the launcher's own preflight, already on screen).

    Returns (ok, reason, browser_ok). ok=False means the child died or timed out.
    browser_ok=False means the server is fine but nothing opened on screen, which
    the caller must treat as "keep this window" - otherwise the user is left with
    no console and no tab and no idea the tool is running.
    """
    path = server_log_path()
    deadline = time.monotonic() + timeout
    pos = offset
    pending = ""
    browser_ok = True

    def emit(line: str) -> None:
        nonlocal browser_ok
        if BROWSER_FAILED_MARKER in line:
            browser_ok = False
        shown = console_line(line)
        if shown:
            print(shown, flush=True)

    while True:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                fh.seek(pos)
                chunk = fh.read()
                pos = fh.tell()
        except OSError:
            chunk = ""
        if chunk:
            pending += chunk
            *lines, pending = pending.split("\n")
            for line in lines:
                emit(line)
                if READY_MARKER in line:
                    return True, "ready", browser_ok
        rc = proc.poll()
        if rc is not None:
            time.sleep(0.3)                    # let the last lines land
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    fh.seek(pos)
                    for line in fh.read().splitlines():
                        emit(line)
            except OSError:
                pass
            return (rc == 0), f"server exited with code {rc}", browser_ok
        if time.monotonic() > deadline:
            return False, f"server did not report ready within {timeout:.0f}s", browser_ok
        time.sleep(0.15)
