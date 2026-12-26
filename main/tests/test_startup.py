"""Startup: preflight checks, icon prewarm progress, and the two-process launch.

Covers:
  * every preflight check passes on a healthy install
  * each failure is reported, and only the ones that really block are fatal:
      - Pillow / web/index.html / unwritable config / old Python  -> fatal
      - MED2 root unset or moved                                  -> warning
      - port held by ANOTHER program -> fatal; held by OUR server -> warning
  * `report()` returns False only when something fatal failed
  * `prewarm_icons` converts on a cold cache, reuses on a warm one, tells the two
    apart in its progress, and stops when asked
  * a real detached launch: the launcher exits, the server outlives it, the log
    is mirrored, and STARTUP-COMPLETE is reached
  * a second launch reuses the running server instead of starting another - but
    only when it is the SAME build: another install's server on the port is
    reported, not reopened
  * the log falls back out of an unwritable config/ instead of vanishing
  * "did a browser really load?" is answered by the page heartbeat, not by
    webbrowser.open()'s unreliable Windows return value

    python -m tests.test_startup
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp
from unittransfer import config, server, startup
from unittransfer.logutil import setup as setup_logging

#: The real install, or a path that is not one: the launch and preflight checks
#: below need no game, and the ones that do say so and skip.
GAME = _realmod.game(required=False)
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def by_name(checks, prefix):
    return next(c for c in checks if c.name.startswith(prefix))


setup_logging()
real_cfg = config.CONFIG_DIR
cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"
config.BACKUP_DIR = cfg / "backups"

# ---- healthy install ----------------------------------------------------
print("== preflight: healthy install ==")
port = free_port()
config.save_settings(med2_root=str(GAME))
checks = startup.preflight(port, ROOT / "web")
for c in checks:
    print("   ", c.line())
check("nothing fatal failed", startup.report(checks))
if _realmod.GAME_FOUND:
    detail = by_name(checks, "MED2 root").detail
    check("MED2 root check lists the installed mods",
          all(m.name in detail for m in _realmod.installed()))
else:
    print("  SKIPPED part: the list of installed mods - no Medieval II install found")
check("free port reported free", by_name(checks, f"port {port}").ok)

# ---- MED2 root problems are warnings, not fatal -------------------------
print("\n== preflight: MED2 root problems are non-fatal ==")
config.SETTINGS_PATH.unlink(missing_ok=True)
# Unset means unset everywhere: on a machine whose registry names the game,
# get_med2_root() would otherwise find it there and the root is not unset.
real_detect, config.detect_med2_root = config.detect_med2_root, lambda: None
c = by_name(startup.preflight(port, ROOT / "web"), "MED2 root")
config.detect_med2_root = real_detect
check("unset root: reported, not fatal", not c.ok and not c.fatal and "not set" in c.detail)
config.save_settings(med2_root=r"C:\nope\definitely\gone")
c = by_name(startup.preflight(port, ROOT / "web"), "MED2 root")
check("missing root: reported, not fatal", not c.ok and not c.fatal and "no longer exists" in c.detail)
check("a non-fatal failure still lets startup proceed",
      startup.report(startup.preflight(port, ROOT / "web")))

# ---- fatal checks -------------------------------------------------------
print("\n== preflight: fatal checks ==")
c = by_name(startup.preflight(port, ROOT / "no_such_web"), "web/index.html")
check("missing web/index.html is fatal", c.blocking)
check("report() fails when something fatal fails",
      not startup.report(startup.preflight(port, ROOT / "no_such_web")))

bad_cfg = Path(_tmp.mkdtemp(prefix="ut_ro_")) / "a_file_not_a_dir"
bad_cfg.write_text("x")
config.CONFIG_DIR = bad_cfg / "config"      # can't mkdir under a file
c = by_name(startup.preflight(port, ROOT / "web"), "config/ writable")
check("unwritable config/ is fatal", c.blocking)
config.CONFIG_DIR = cfg

# ---- port: ours vs someone else's --------------------------------------
print("\n== preflight: port in use ==")
squatter = socket.socket()
squatter.bind(("127.0.0.1", 0))
squatter.listen(1)
sq_port = squatter.getsockname()[1]
c = by_name(startup.preflight(sq_port, ROOT / "web"), f"port {sq_port}")
check("port held by another program is FATAL",
      c.blocking and "another program" in c.detail)
squatter.close()

# Bound but NOT listening: a connect is refused just as on a free port, so the
# preflight used to call this "free" and the server then died on its own bind.
squatter = socket.socket()
squatter.bind(("127.0.0.1", 0))
sq_port = squatter.getsockname()[1]
c = by_name(startup.preflight(sq_port, ROOT / "web"), f"port {sq_port}")
check("port bound without a listener is FATAL, not 'free'", c.blocking)
squatter.close()

if sys.platform == "win32":
    # The WinError 10013 case from a player's log: another program holds the
    # port exclusively on 0.0.0.0, and binding 127.0.0.1 is refused, not "in use".
    squatter = socket.socket()
    squatter.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    squatter.bind(("0.0.0.0", 0))
    sq_port = squatter.getsockname()[1]
    c = by_name(startup.preflight(sq_port, ROOT / "web"), f"port {sq_port}")
    check("exclusively held port is FATAL and named as 10013",
          c.blocking and "10013" in c.detail and "--port" in c.detail)
    squatter.close()

# ---- a blocked port moves the tool, it does not stop it ------------------
print("\n== falling back to another port ==")
check("fallbacks are nearest-first and never repeat the port asked for",
      startup.fallback_ports(8756)[:3] == [8757, 8758, 8759]
      and 8756 not in startup.fallback_ports(8756))

squatter = socket.socket()
squatter.bind(("127.0.0.1", 0))
squatter.listen(1)
sq_port = squatter.getsockname()[1]
alt = startup.first_bindable(startup.fallback_ports(sq_port))
check("first_bindable skips the held port and finds a free one",
      alt is not None and alt != sq_port)

# End to end: --check on a port somebody else holds still passes, on another port.
r = subprocess.run([sys.executable, str(ROOT / "app.py"), "--check",
                    "--port", str(sq_port)], capture_output=True, text=True)
out = r.stdout + r.stderr
check("a held port does not stop startup any more", r.returncode == 0)
check("…it says which port it moved to instead",
      f"Using port {alt}" in out and f"port {alt}:" not in out)
check("…and it stops telling the player to relaunch with --port",
      "relaunch with --port" not in out)
squatter.close()

# The detached child must be told the port, or it starts its own search.
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("ut_app", ROOT / "app.py")
_app = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_app)
check("the child is handed the port that was settled on",
      _app._with_port(["--port", "8756", "--no-browser"], 18756)
      == ["--port", "18756", "--no-browser"])
check("…even when nobody passed --port at all",
      _app._with_port(["--no-browser"], 18756) == ["--port", "18756", "--no-browser"])

# ---- icon prewarm -------------------------------------------------------
print("\n== icon prewarm ==")
icon_cache = Path(_tmp.mkdtemp(prefix="ut_icons_"))
#: a full-sized mod's cards to convert; a small add-on has too few to time
CARDS = next((n for n in ("Third_Age_Reforged", "Divide_and_Conquer_EUR")
              if (_realmod.MODS / n / "data").is_dir()), None)
if CARDS:
    config.save_settings(med2_root=str(GAME))
    reg = server.Registry(icon_cache)
    t0 = time.monotonic()
    cold = startup.prewarm_icons(reg, [CARDS])
    cold_s = time.monotonic() - t0
    check(f"cold cache converted {cold} cards in {cold_s:.1f}s", cold > 300)
    check("PNGs actually written", len(list(icon_cache.glob("*.png"))) >= cold)
    t0 = time.monotonic()
    warm = startup.prewarm_icons(reg, [CARDS])
    warm_s = time.monotonic() - t0
    check(f"warm cache converted nothing ({warm_s:.2f}s)", warm == 0)
    check("warm pass is much faster than cold", warm_s < cold_s / 3)
    check("unknown mod is skipped, not raised",
          startup.prewarm_icons(reg, ["No_Such_Mod"]) == 0)
    shutil.rmtree(icon_cache, ignore_errors=True)
else:
    print("  SKIPPED part: icon prewarm timing - no full-sized mod is installed")

stop = {"v": False}
icon_cache2 = Path(_tmp.mkdtemp(prefix="ut_icons2_"))
reg2 = server.Registry(icon_cache2)


def stopper():
    # stop almost immediately: the pass must bail out, not run to completion
    stop["v"] = True
    return True


check("should_stop cuts the prewarm short",
      startup.prewarm_icons(reg2, [CARDS or "No_Such_Mod"], should_stop=stopper) == 0)
shutil.rmtree(icon_cache2, ignore_errors=True)

# ---- log always lands somewhere, even when config/ is unwritable --------
print("\n== log location fallback ==")
from unittransfer import logutil

blocker = Path(_tmp.mkdtemp(prefix="ut_ro_")) / "not_a_dir"
blocker.write_text("x")
saved_cfg = config.CONFIG_DIR
config.CONFIG_DIR = blocker / "config"          # cannot mkdir under a file
# reset the one-shot logging setup so it re-resolves a location
for h in list(logutil.log.handlers):
    logutil.log.removeHandler(h)
logutil.log._ut_configured = False
logutil._log_path = None
logutil.setup()
logutil.log.info("fallback probe line")
lp = logutil.log_path()
check("a log file is created even when config/ is unwritable",
      lp is not None and lp.exists())
check("the fallback is NOT under the unwritable config/",
      lp is not None and lp.parent != config.CONFIG_DIR)
check("startup.server_log_path() points at the real location", startup.server_log_path() == lp)
# clean up the fallback we just created, and restore normal logging
if lp is not None and "UnitTransfer" in str(lp):
    try:
        lp.unlink()
        lp.parent.rmdir()
    except OSError:
        pass
config.CONFIG_DIR = saved_cfg
for h in list(logutil.log.handlers):
    logutil.log.removeHandler(h)
logutil.log._ut_configured = False
logutil._log_path = None
setup_logging()

# ---- browser-loaded detection uses the heartbeat, not webbrowser's lie ---
print("\n== browser-loaded detection ==")
server._LIVENESS["last_beat"] = None
check("page_ever_loaded() is False before any heartbeat", not server.page_ever_loaded())
server._LIVENESS["last_beat"] = time.time()
check("page_ever_loaded() is True once a heartbeat arrives", server.page_ever_loaded())
server._LIVENESS["last_beat"] = None
check("BROWSER_FAILED_MARKER is defined for the launcher to key on",
      bool(getattr(startup, "BROWSER_FAILED_MARKER", "")))

# ---- the real two-process launch ---------------------------------------
# Uses the project's own config dir (the launcher child reads it), so restore it.
config.CONFIG_DIR = real_cfg
config.SETTINGS_PATH = real_cfg / "settings.json"
config.LOG_PATH = real_cfg / "transfers.json"
config.BACKUP_DIR = real_cfg / "backups"
saved_settings = config.load_settings()
config.save_settings(show_console=False, open_browser=True)
# the launch warms the remembered mods' cards: remember one that is installed
if CARDS:
    config.save_settings(last_source=CARDS, last_dest=CARDS)

print("\n== detached launch ==")
lport = free_port()


def run_launcher():
    # The real launch, reuse path and all, but no tab in the default browser:
    # two per run piled up in the user's browser (UT_NO_BROWSER, app.py)
    return subprocess.run([sys.executable, str(ROOT / "app.py"), "--port", str(lport)],
                          cwd=str(ROOT), capture_output=True, text=True, timeout=300,
                          encoding="utf-8", errors="replace",
                          env={**os.environ, "UT_NO_BROWSER": "1",
                               "PYTHONIOENCODING": "utf-8"})


def ping(p):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{p}/api/ping", timeout=2) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


r1 = run_launcher()
out1 = r1.stdout + r1.stderr
check("launcher exited 0", r1.returncode == 0)
check("launcher returned instead of blocking on the server", True)
# the window shows what a player needs - the passing checks and the
# environment block stay in server.log - and one plain "Ready" line
check("console keeps the passing checks out of the window", "Startup checks:" not in out1
      and "[ok  ]" not in out1 and "Environment:" not in out1)
check("console mirrored the TGA->PNG icon progress",
      "converting unit cards" in out1)
check("console says it is ready, in plain words", "✓ Ready" in out1)
info = ping(lport)
check(f"server outlived the launcher (pid {info and info.get('pid')})",
      info is not None and info.get("app") == "unit-transfer")
# The reuse path turns on this: "a toolkit is on the port" is not "the build
# that was just double-clicked is on the port", and only the second one makes
# reopening that window the right answer.
check("ping names the build and the folder it was started from",
      bool(info) and bool(info.get("version"))
      and Path(info.get("root") or "").resolve() == ROOT)

r2 = run_launcher()
out2 = r2.stdout + r2.stderr
check("second launch exits 0", r2.returncode == 0)
check("second launch reuses the running server",
      "already running" in out2 and "opening that window" in out2)
check("second launch did NOT start another server",
      ping(lport) and ping(lport)["pid"] == info["pid"])

try:
    urllib.request.urlopen(urllib.request.Request(
        f"http://127.0.0.1:{lport}/api/quit", data=b"{}",
        headers={"Content-Type": "application/json"}), timeout=5).read()
except Exception:
    pass
time.sleep(2)
check("Quit stopped the detached server", ping(lport) is None)

# ---- restart in place (Phase 14c) ---------------------------------------
print("\n== handing the port over to a replacement server ==")
# "Keep the console window open" is read once, at launch, so a running session
# could never grow a console - which read as the setting being broken. A restart
# in place applies it, and it turns on this handover: the replacement starts
# first and waits, because the server it replaces cannot stop before it has
# answered the request that asked it to.
spare = free_port()
check("a port nothing holds is free at once", startup.port_free(spare))
check("…and wait_for_port says so immediately",
      startup.wait_for_port(spare, timeout=1.0))

held = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
held.bind(("127.0.0.1", 0))
held.listen(8)
held_port = held.getsockname()[1]
check("a port with a listener on it is NOT free", not startup.port_free(held_port))

# The question is "could a server bind this?", and only binding answers it: with a
# timeout set, connect_ex returns WSAEWOULDBLOCK for a closed port AND for a
# listener whose accept queue is full, and this machine times out on a closed
# loopback port rather than refusing. Both of those used to read as "free".
stuck = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
stuck.bind(("127.0.0.1", 0))
stuck.listen(1)
stuck_port = stuck.getsockname()[1]
for _ in range(4):
    try:
        socket.create_connection(("127.0.0.1", stuck_port), timeout=0.2)
    except OSError:
        pass
check("a listener that has stopped answering is still NOT free",
      not startup.port_free(stuck_port))
stuck.close()

t0 = time.time()
check("waiting on a held port gives up rather than handing it over",
      not startup.wait_for_port(held_port, timeout=1.0) and time.time() - t0 >= 0.9)

threading.Thread(target=lambda: (time.sleep(1.0), held.close()), daemon=True).start()
t0 = time.time()
check("and it returns as soon as the port is let go",
      startup.wait_for_port(held_port, timeout=10.0) and time.time() - t0 < 5)

# a console child must run on the console interpreter, or its output has nowhere
# to go - pythonw.exe would swallow the very thing the setting asks to see
if sys.platform == "win32":
    import subprocess as _sp
    seen = {}

    def _fake_popen(cmd, **kw):
        seen.update(cmd=cmd, flags=kw.get("creationflags"), out=kw.get("stdout"))
        raise OSError("not really starting anything")

    real_popen = _sp.Popen
    _sp.Popen = _fake_popen
    try:
        for want_console in (True, False):
            try:
                startup.spawn_server(ROOT / "app.py", ["--port", "1", "--wait-port"],
                                     console=want_console)
            except OSError:
                pass
            if want_console:
                check("a console restart runs python.exe, not pythonw.exe",
                      "pythonw" not in seen["cmd"][0].lower())
                check("…with a console of its own, inheriting its handles",
                      bool(seen["flags"] & _sp.CREATE_NEW_CONSOLE) and seen["out"] is None)
            else:
                check("a windowless restart has no window and is silenced",
                      bool(seen["flags"] & _sp.CREATE_NO_WINDOW)
                      and seen["out"] == _sp.DEVNULL)
            check(f"either way it passes --wait-port (console={want_console})",
                  "--wait-port" in seen["cmd"])
        # 93a: the case the report hit. A server from the normal launch runs on
        # pythonw.exe, so sys.executable there is the windowless interpreter.
        pyw = Path(sys.executable).with_name("pythonw.exe")
        if pyw.exists():
            real_exe = sys.executable
            sys.executable = str(pyw)
            try:
                try:
                    startup.spawn_server(ROOT / "app.py", ["--port", "1"], console=True)
                except OSError:
                    pass
                check("93a: from a server on pythonw.exe, a console restart runs python.exe",
                      Path(seen["cmd"][0]).name.lower() == "python.exe")
            finally:
                sys.executable = real_exe
        check("93a: no python.exe beside a pythonw.exe means no console interpreter",
              startup._python_console(r"C:/nowhere/pythonw.exe") is None
              and startup._python_console(r"C:/x/python.exe").endswith("python.exe"))
    finally:
        _sp.Popen = real_popen


# ---- the exit code the launcher reads (Phase 14c) -----------------------
print("\n== a failed check exits with its own code, so the .bat can say so ==")
import app as app_mod                                                # noqa: E402

_real_preflight = startup.preflight
startup.preflight = lambda port, web: [
    startup.Check("pretend check", False, "failed on purpose", fatal=True)]
try:
    rc_fail = app_mod.main(["--check"])
finally:
    startup.preflight = _real_preflight
check("a failed startup check exits EXIT_PREFLIGHT (2), not 1",
      rc_fail == app_mod.EXIT_PREFLIGHT == 2)
check("a passing run still exits 0", app_mod.main(["--check"]) == 0)
original_launch = app_mod._launch_detached
settings_before_browser_test = config.load_settings()
try:
    config.save_settings(open_browser=False, show_console=False)
    captured = {}
    app_mod._launch_detached = lambda log, port, args: captured.update(args=args) or 0
    check("disabling automatic browser opening forwards --no-browser to the detached server",
          app_mod.main(["--port", str(free_port())]) == 0
          and "--no-browser" in captured.get("args", []))
finally:
    app_mod._launch_detached = original_launch
    config._write_json(config.SETTINGS_PATH, settings_before_browser_test)
# The launcher branches on that number: it used to print "Pillow is missing" for
# every non-zero code, right underneath the real reason. It sits at the TOP of
# the repo, beside Install-Dependencies.bat and the README, because those three
# are what a person double-clicks; everything else is under this ROOT (main/).
bat = (ROOT.parent / "Launch-Medieval2-GUI-Toolkit.bat").read_text(encoding="utf-8",
                                                                   errors="replace")
check("the launcher has a branch for code 2", '"%RC%"=="2"' in bat)
check("…and no longer guesses at the cause",
      "Common causes" not in bat and "Pillow is missing      -" not in bat)
check("it points at the printed checks instead",
      "marked FAIL" in bat and "config\\server.log" in bat)
# One launcher serves two layouts: main/ in the repo, flat in the release zip.
# The build copies this same file into the zip, so a hard `cd %~dp0main` would
# break every download.
check("it steps into main/ when that is where app.py is",
      'if exist "main\\app.py" cd /d "%~dp0main"' in bat)
check("…and still runs app.py from beside itself when it is not (the zip)",
      bat.count('cd /d "%~dp0"') >= 1 and "%PY% app.py %*" in bat)

# ---- a DIFFERENT build on the port is not a window to reopen ---------------
# The bug this closes: the server is detached, so it outlives its console and
# keeps running unseen. Launch a beta beside a 2.x build left running from
# yesterday and the launcher used to hand over the 2.x window - same port, same
# app, same everything except a Campaign Map that 2.x hides on purpose. The
# build you opened was never the build you were looking at.
print("\n== which build is on the port ==")
mine = {"app": "unit-transfer", "pid": 1, "version": app_mod.__version__,
        "root": str(ROOT)}
check("the same folder at the same version is the window to reopen",
      app_mod._is_this_build(mine))
check("a different folder is not, even at the same version",
      not app_mod._is_this_build({**mine, "root": str(ROOT.parent)}))
check("the same folder at another version is not either (files swapped under it)",
      not app_mod._is_this_build({**mine, "version": "0.0.0-other"}))
check("a server too old to say where it came from is not assumed to be this one",
      not app_mod._is_this_build({k: v for k, v in mine.items() if k != "root"})
      and not app_mod._is_this_build({**mine, "root": ""}))
msg = app_mod._other_build_message({**mine, "version": "2.3.0",
                                    "root": r"C:\Downloads\old"}, 8756)
check("the refusal names both builds and both folders",
      "2.3.0" in msg and app_mod.__version__ in msg
      and r"C:\Downloads\old" in msg and str(ROOT) in msg)
check("…and says how to get out of it, both ways",
      "Quit" in msg and "--port 8757" in msg)
check("its exit code is its own, not the preflight's",
      app_mod.EXIT_OTHER_BUILD == 4
      and len({app_mod.EXIT_PREFLIGHT, app_mod.EXIT_NO_BROWSER,
               app_mod.EXIT_OTHER_BUILD}) == 3)
check("the launcher has a branch for code 4", '"%RC%"=="4"' in bat)
check("…and the portable launcher the zip ships has one too",
      '"%RC%"=="4"' in (ROOT / "dev" / "release" / "build_release.py").read_text(
          encoding="utf-8", errors="replace"))
check("both launchers keep the URL visible when browser opening is disabled",
      '"%RC%"=="5"' in bat
      and '"%RC%"=="5"' in (ROOT / "dev" / "release" / "build_release.py").read_text(
          encoding="utf-8", errors="replace"))

# ---------------------------------------------------------------------------
print("\nthe release's own check that the instructions name real files")

# The guard that stops a build naming a .bat the zip does not contain. It
# caught the real fault it was written for (v2.3.4 shipped an
# Install-Dependencies.bat pointing at a launcher under its old spaced name)
# and then blocked v2.3.5 on a false one, which is what these cover.
sys.path.insert(0, str(ROOT / "dev" / "release"))
import build_release as br  # noqa: E402

_stage = Path(_tmp.mkdtemp(prefix="ut_relchk_"))
(_stage / "Launch-Medieval2-GUI-Toolkit.bat").write_text("echo hi\n", encoding="utf-8")


def _docs_ok(**files) -> bool:
    """Write these files into the stage and say whether the guard passes."""
    made = []
    for name, text in files.items():
        p = _stage / name.replace("__", " ").replace("_bat", ".bat").replace("_txt", ".txt")
        p.write_text(text, encoding="utf-8")
        made.append(p)
    try:
        br.assert_docs_name_real_files(_stage)
        return True
    except SystemExit:
        return False
    finally:
        for p in made:
            p.unlink(missing_ok=True)


check("a README naming the launcher that IS there passes",
      _docs_ok(README_txt="Double-click Launch-Medieval2-GUI-Toolkit.bat to start."))
check("a README naming a .bat that is NOT there is refused",
      not _docs_ok(README_txt="Run Setup-Everything.bat first."))
check("the retired spaced launcher name is caught too, though the pattern cannot see it",
      not _docs_ok(README_txt="Double-click 'Launch-Medieval 2 GUI Toolkit.bat'."))

# The false positive that blocked v2.3.5: `Full Cleaner.bat` is a payload, not
# prose. Every line of it deletes a file IF PRESENT, so the names in it are the
# opposite of names that have to exist.
check("Full Cleaner.bat is not read as instructions",
      _docs_ok(**{"Full__Cleaner_bat": "if exist dac.bat del /F /S /Q dac.bat\n"}))
check("…and a real doc naming that same missing file still is refused",
      not _docs_ok(README_txt="Now run dac.bat.\n"))

shutil.rmtree(_stage, ignore_errors=True)

config._write_json(config.SETTINGS_PATH, saved_settings)
shutil.rmtree(cfg, ignore_errors=True)
print(f"\n{sum(ok)}/{len(ok)} checks - " + ("ALL PASSED" if all(ok) else "SOME FAILED"))
sys.exit(0 if all(ok) else 1)
