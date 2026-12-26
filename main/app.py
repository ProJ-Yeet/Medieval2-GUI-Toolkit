"""Medieval 2 GUI Toolkit - launch the local web UI.

Usage:
  python app.py                 # use the remembered MED2 root (choose it in the UI if unset)
  python app.py <med2_root>     # set/point to the Medieval II install root (has a 'mods' folder)
  python app.py --port 9000
  python app.py --check         # run the startup checks and exit (no server)
  python app.py --serve         # run the server in THIS process (no launcher wrapper)
  python app.py --no-browser    # start the server but open no tab (scripts, tests, agents)
  python app.py --window N FILE # the server for the toolkit's own window: where it is, or
                                # why it did not start, goes in FILE as JSON; it stops with
                                # process N, and ends with the codes in unittransfer/startup.py

In Settings, "Open browser automatically" controls the same behaviour for
ordinary launcher runs.  When it is off, the launcher leaves its window open
with the local URL so it can be copied.

Startup, as the launcher does it:

  1. A console always opens, so a failed start is readable instead of a window
     that flashes and vanishes.
  2. The preflight checks run and print - Python, Pillow, web/, config/, the MED2
     root, the port. Anything fatal stops here with the reason on screen, and the
     launcher holds the window open.
  3. "Show console window" ON  -> the server runs right here: output keeps
     streaming and Ctrl+C stops it.
     "Show console window" OFF -> the server is started as a DETACHED child and
     this console mirrors its log (port, browser, TGA→PNG icon progress) until it
     reports ready, then exits and the window closes. The server keeps running;
     stop it with Quit in the UI.

The browser tab opens in the system DEFAULT browser - whatever Windows has
registered. The tool never picks a specific one.
"""
from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional, Tuple

from unittransfer import __version__, config, startup, webstate
from unittransfer.logutil import setup as setup_logging
from unittransfer.webstate import WEB_DIR

APP_PATH = Path(__file__).resolve()

# ---- what our exit codes mean, for Launch-Medieval2-GUI-Toolkit.bat ----
#: A startup check failed. The console already carries the reason, check by check.
EXIT_PREFLIGHT = 2
#: The server IS running, but no browser opened by itself - so the launcher keeps
#: its window, because the address in it is the user's only way in.
EXIT_NO_BROWSER = 3
#: Browser opening was deliberately disabled, so the launcher keeps its window
#: up with the URL available to copy.
EXIT_BROWSER_DISABLED = 5
#: The port is held by a DIFFERENT build of the toolkit, so nothing was started
#: and no window was opened: reusing it would have shown a build nobody asked
#: for. :func:`_is_this_build` says why that is worth stopping for.
EXIT_OTHER_BUILD = 4
#: Decoded icons. Not next to the app - see :func:`config.cache_dir` for why a
#: cache must not sit in a folder OneDrive or Dropbox is syncing.
CACHE_DIR = config.cache_dir("icons")


def _parse(argv):
    port, root, verbose, mode = 8756, None, False, "launch"
    wait_port = False
    no_browser = False
    window = None                 # (the window's process id, the file it reads)
    passthrough = []
    it = iter(argv)
    for a in it:
        if a == "--wait-port":
            # Set by a restart-in-place: the server that asked for us is still
            # holding the port for another moment. Only ever passed by us.
            wait_port = True
        elif a in ("--port", "-p"):
            port = int(next(it))
            passthrough += ["--port", str(port)]
        elif a in ("--verbose", "-v"):
            verbose = True          # also log every HTTP request
            passthrough.append(a)
        elif a in ("--check", "--startup-check"):
            mode = "check"
        elif a == "--serve":
            mode = "serve"          # internal: the detached child, or a manual run
        elif a == "--window":
            window, mode = (int(next(it)), Path(next(it))), "serve"
        elif a == "--no-browser":
            # Serve, but hijack nobody's browser. For anything driving the UI
            # itself - a test, a script, an agent with its own browser - where a
            # tab thrown at the user's default browser is an interruption, not a
            # convenience.
            no_browser = True
            passthrough.append(a)
        else:
            root = a
            passthrough.append(a)
    return port, root, verbose, mode, passthrough, wait_port, no_browser, window


def _tell_window(window: Tuple[int, Path], **said) -> None:
    """The file the toolkit's own window reads: where its server is, or the reason
    there is none (``error``)."""
    config._write_json(window[1], {"pid": os.getpid(), "version": __version__,
                                "root": str(APP_PATH.parent), **said})


def _give_up(window, msg: str) -> None:
    """Say why there is no server, in the window when there is one."""
    if window:
        _tell_window(window, error=msg)
    else:
        _alert(msg)


def main(argv):
    port, root, verbose, mode, passthrough, wait_port, no_browser, window = _parse(argv)
    if window:
        webstate.RELAUNCH[:] = ["--window", str(window[0]), str(window[1])]
    else:
        webstate.RELAUNCH[:] = ["--no-browser"] if no_browser else []

    if root:
        config.save_settings(med2_root=str(Path(root)))

    # Logs go to the console (when there is one) and always to config/server.log,
    # so the detached server still leaves a full trail.
    log = setup_logging(verbose)
    from unittransfer import __version__ as _ver
    from unittransfer.logutil import FILE_ONLY
    if mode == "serve":
        # the launcher already said hello; the server's own line is for the file
        log.info("Medieval 2 GUI Toolkit %s (%s) - %s", _ver, mode, APP_PATH.parent, extra=FILE_ONLY)
    else:
        log.info("Medieval 2 GUI Toolkit %s", _ver)
        log.info("(%s) %s", mode, APP_PATH.parent, extra=FILE_ONLY)

    # A restart-in-place starts us while the server being replaced still holds the
    # port: it cannot answer the request that asked for the restart *after* it has
    # stopped, so it replies, spawns us, and only then lets go. Waiting here - and
    # before the preflight port check - is what makes that order work.
    if wait_port and not startup.wait_for_port(port):
        log.error("Port %d never came free - the server being replaced is still "
                  "holding it. Nothing was started.", port)
        if window:
            _tell_window(window, error=f"Port {port} never came free.")
        return EXIT_PREFLIGHT

    # ---- the wanted port may not be available: move rather than refuse ----
    port, moved_from = _resolve_port(log, port)
    if moved_from is not None:
        passthrough = _with_port(passthrough, port)

    # ---- preflight: say WHY a launch fails instead of dying silently ----
    checks = startup.preflight(port, WEB_DIR)
    if not startup.report(checks):
        if mode == "serve":
            # detached: no console of ours to read, so put it on screen
            _give_up(window, "Medieval 2 GUI Toolkit could not start.\n\n"
                     + "\n".join(f"• {c.name}: {c.detail}" for c in checks if c.blocking)
                     + f"\n\nDetails: {startup.server_log_path()}")
        # EXIT_PREFLIGHT, not 1: report() has just printed which check failed and
        # why, so the launcher must point at that instead of listing guesses. It
        # used to say "Pillow is missing -> pip install pillow" on every failure,
        # Pillow installed or not, which is how a wrong reason ends up on screen
        # directly underneath the right one.
        return EXIT_PREFLIGHT
    if mode == "check":
        log.info("Startup checks passed (--check: not starting the server).")
        return 0

    # The command-line switch is an immediate override; the remembered setting
    # makes the normal .bat launcher behave the same way on future runs.
    settings = config.load_settings()
    no_browser = no_browser or bool(window) or settings.get("open_browser", True) is False
    if no_browser and "--no-browser" not in passthrough:
        # The detached child parses its own arguments, so carry the remembered
        # preference over instead of reopening a tab there.
        passthrough.append("--no-browser")

    # Already running on this port? Show that window rather than start a second
    # server only to have it fail to bind - but only when it is THIS build.
    # Another install's server answers here just the same, and reopening it
    # silently swaps the build under the person who launched this one.
    running = _running_instance(port) if mode != "serve" or window else None
    if window and running:
        if _is_this_build(running):
            _tell_window(window, port=port, pid=running.get("pid"))
            return startup.EXIT_RUNNING
        _tell_window(window, error=_other_build_message(running, port))
        return EXIT_OTHER_BUILD
    if running and _is_this_build(running):
        log.info("The Medieval 2 GUI Toolkit is already running on port %d - %s", port,
                 "leaving it alone (--no-browser)." if no_browser
                 else "opening that window instead of starting a second one.")
        if not no_browser:
            _open_browser(log, port)
        return 0
    if running:
        # Printed, not a message box: this path always has a console - the
        # launcher's own, which the .bat holds open on code 4 - and a modal on
        # top of it would only be one more thing to dismiss. The detached child
        # has no console, so the same refusal in _run_server does use one.
        log.error("Port %d is held by a DIFFERENT build: %s from %s (pid %s). "
                  "This launcher is %s from %s. Nothing was started and no "
                  "window was opened.",
                  port, running.get("version"), running.get("root"),
                  running.get("pid"), __version__, APP_PATH.parent)
        print("\n" + _other_build_message(running, port) + "\n")
        return EXIT_OTHER_BUILD

    # Install only after the prior server is gone and all preflight checks pass.
    # The helper waits for this process to exit, so even bundled DLLs are free.
    from unittransfer import updater
    if updater.apply_on_launch(APP_PATH.parent, port, no_browser, webstate.RELAUNCH if window else ()):
        log.info("Installing the downloaded update; the toolkit will reopen automatically.")
        return startup.EXIT_UPDATING if window else 0

    keep_console = bool(settings.get("show_console", False)) and not window
    if mode == "launch" and not keep_console:
        return _launch_detached(log, port, passthrough)
    return _run_server(log, port, verbose, keep_console, no_browser, window)


def _with_port(passthrough, port: int):
    """``passthrough`` with its --port set to ``port`` (added if it had none).

    The detached child re-runs every check for itself, so it has to be told the
    port this process settled on - otherwise it starts from 8756 again, walks to
    a fallback of its own, and the launcher waits for a window that opened
    somewhere else.
    """
    out, it = [], iter(passthrough)
    for a in it:
        if a in ("--port", "-p"):
            next(it, None)          # drop the old value with its flag
            continue
        out.append(a)
    return ["--port", str(port)] + out


def _resolve_port(log, port: int):
    """(port to use, port we moved off). Falls back only when nothing answers.

    A blocked port is the common case on Windows - a reserved range, a security
    suite, or a program holding it exclusively - and none of that is the
    player's doing, so the tool moves instead of stopping with an error they
    cannot act on. It does NOT move when something on the port *answers* as a
    toolkit: that is either our own window to reopen or another build to refuse,
    and both are decided further down with the whole story in hand.
    """
    err = startup.bind_error(port)
    if err is None:
        return port, None
    if _running_instance(port):
        return port, None           # a toolkit is there - let the caller handle it
    alt = startup.first_bindable(startup.fallback_ports(port))
    if alt is None:
        return port, None           # nothing worked; fail on the port asked for
    log.warning("Port %d is not available: %s", port,
                startup.bind_error_hint(port, err, suggest_port=False))
    log.warning("Using port %d instead. The window will open on "
                "http://127.0.0.1:%d/ - bookmark that, not %d.", alt, alt, port)
    return alt, port


def _launch_detached(log, port: int, passthrough) -> int:
    """Start the server as a child, mirror its startup, then close this console."""
    log.info("Starting… this window closes by itself once the toolkit is open in your browser.")
    # Take the offset AFTER our own lines are written: launcher and server share
    # server.log, and mirroring from an earlier point would echo them back.
    try:
        offset = startup.server_log_path().stat().st_size
    except OSError:
        offset = 0
    try:
        proc = startup.spawn_server(APP_PATH, passthrough)
    except OSError as exc:
        log.error("Could not start the server process: %s", exc)
        return 1
    ok, reason, browser_ok = startup.follow_until_ready(proc, offset)
    if not ok:
        log.error("The toolkit did not start (%s).", reason)
        log.error("The lines above say why; the whole story is in %s.", startup.server_log_path())
        return 1
    log.info("✓ Ready - the toolkit is open at http://127.0.0.1:%d/", port)
    log.info("  To stop it, use Quit in the toolkit's menu.")
    if "--no-browser" in passthrough:
        log.info("Browser opening is disabled - copy this address: http://127.0.0.1:%d/", port)
        return EXIT_BROWSER_DISABLED
    if not browser_ok:
        log.error("No browser opened - leaving this window up so the address "
                  "above stays readable.")
        return EXIT_NO_BROWSER
    return 0


def _run_server(log, port: int, verbose: bool, keep_console: bool,
                no_browser: bool = False,
                window: Optional[Tuple[int, Path]] = None) -> int:
    """Actually serve. Used by the detached child and by --serve / show-console."""
    # Imported here, not at the top: the launcher that starts the detached child
    # needs none of it, and it is some 400 files for Windows to open.
    from unittransfer.server import Handler, serve
    settings = config.load_settings()
    stopping = threading.Event()

    def open_browser():
        if no_browser:
            log.info("Browser opening is disabled - copy this address: http://127.0.0.1:%d/",
                     port)
            return
        _open_browser(log, port)

    def on_ready():
        """Listening: open the tab now, then warm the icons behind it.

        The tab comes first so the UI is usable immediately - a cold cache for a
        big mod is ~30s of conversions and the grid fills in as they land. The
        console mirrors that progress; only when it finishes do we declare
        startup complete (which is what lets the launcher window close).
        """
        if window:
            _tell_window(window, port=port)
        else:
            open_browser()

        def work():
            try:
                names = [n for n in (settings.get("last_source"),
                                     settings.get("last_dest")) if n]
                if names:
                    startup.prewarm_icons(Handler.registry, names,
                                          should_stop=stopping.is_set)
                else:
                    log.info("icons: no remembered mods yet - they'll convert as you "
                             "pick a source and destination.")
            except Exception:
                log.warning("icon prewarm failed (continuing)", exc_info=True)
            if stopping.is_set():
                return
            # Nobody was sent to the page, so "no page loaded" is the expected
            # outcome rather than the failure that check exists to shout about.
            if not (no_browser or os.environ.get("UT_NO_BROWSER")):
                _watch_for_page(log, port, stopping)
            log.info("%s - server ready on port %d.%s", startup.READY_MARKER, port,
                     "  Ctrl+C here, or Quit in the UI, to stop."
                     if keep_console else "  Stop it with Quit in the UI.")
        threading.Thread(target=work, name="icon-prewarm", daemon=True).start()

    try:
        try:
            serve(CACHE_DIR, port=port, on_ready=on_ready, verbose=verbose,
                  window_pid=window[0] if window else None)
        finally:
            stopping.set()          # stop the prewarm logging past shutdown
    except OSError as e:
        # Almost always "address already in use" (the preflight usually catches it
        # first, but a race is possible). If the port is OUR server, just show it.
        log.error("Could not start on port %d: %s", port, e)
        running = _running_instance(port)
        if running and _is_this_build(running):
            if window:
                _tell_window(window, port=port, pid=running.get("pid"))
                return startup.EXIT_RUNNING
            log.info("The Medieval 2 GUI Toolkit is already running on port %d - "
                     "opening that window instead.", port)
            open_browser()
            log.info("%s - reused the running instance.", startup.READY_MARKER)
            return 0
        if running:
            # Same reasoning as the launch path above, reached the other way: the
            # preflight said the port was free and it was taken by the time we
            # bound it. A different build's window is still not this one's.
            log.error("Port %d is held by a DIFFERENT build: %s from %s (pid %s).",
                      port, running.get("version"), running.get("root"),
                      running.get("pid"))
            _give_up(window, _other_build_message(running, port))
            return EXIT_OTHER_BUILD
        hint = startup.bind_error_hint(port, e)
        log.error("Port %d: %s", port, hint)
        _give_up(window, f"Medieval 2 GUI Toolkit could not start on port {port}.\n\n{e}\n\n"
               f"{hint[0].upper()}{hint[1:]}.\n\nDetails: {startup.server_log_path()}")
        return 1
    except Exception:
        log.exception("Medieval 2 GUI Toolkit crashed:")
        _give_up(window, f"Medieval 2 GUI Toolkit crashed.\n\nSee {startup.server_log_path()} "
                 "for the traceback.")
        return 1
    return webstate.EXIT_CODE


def _watch_for_page(log, port: int, stopping: threading.Event,
                    wait: float = 8.0) -> None:
    """Give the browser a moment to actually load, and shout if it never does.

    The UI heartbeats within a few seconds of loading. If none arrives, no page
    is on screen - almost always a browser that didn't open - so we emit the
    marker that tells the launcher to KEEP its window (the address there is then
    the user's only way in). Emitted BEFORE the ready marker so the launcher sees
    it in the same batch.
    """
    from unittransfer.webstate import page_ever_loaded
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if stopping.is_set() or page_ever_loaded():
            return
        time.sleep(0.25)
    if page_ever_loaded() or stopping.is_set():
        return
    url = f"http://127.0.0.1:{port}/"
    log.error("%s - no browser has loaded the tool. It IS running; open this "
              "address yourself: %s", startup.BROWSER_FAILED_MARKER, url)


def _open_browser(log, port: int) -> None:
    """Open the UI in the system DEFAULT browser.

    ``webbrowser.open()`` hands the URL to whatever Windows has registered
    (Brave, Edge, Firefox...). The tool never picks a specific browser.

    Its return value is NOT trustworthy on Windows - it reports success even when
    no browser appears - so whether a page really loaded is confirmed separately
    by waiting for the UI's heartbeat (see ``_watch_for_page``).
    """
    url = f"http://127.0.0.1:{port}/"
    # The test suites launch the real thing, reuse path included; this keeps
    # them from opening a tab each time (see dev/checks/run_suites.py)
    if os.environ.get("UT_NO_BROWSER"):
        log.info("UT_NO_BROWSER is set: serving %s and opening no tab.", url)
        return
    log.info("Opening %s in your default browser…", url)
    try:
        webbrowser.open(url)
    except Exception:
        log.debug("webbrowser.open raised", exc_info=True)


def _running_instance(port: int):
    """The toolkit already answering on ``port``, as its ``/api/ping``, or None.

    What comes back names the build: ``version`` and ``root``, the folder it was
    started from. Both matter - see :func:`_is_this_build`.
    """
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping",
                                    timeout=2) as r:
            info = json.loads(r.read().decode("utf-8"))
    except Exception:
        return None
    return info if isinstance(info, dict) and info.get("app") == "unit-transfer" else None


def _is_this_build(info: dict) -> bool:
    """Is the instance holding the port the copy THIS launcher sits next to?

    The reuse path exists for one thing: double-clicking the launcher twice
    should raise the window that is already up rather than start a second server
    that cannot bind. It was written as "is anything of ours on this port", and
    that answers a different question - two installs on one PC are both "ours".

    What that cost, and why this check is here: the server is detached, so its
    console closes and it keeps running unseen. Download the beta beside a 2.x
    build left running from yesterday, launch it, and the launcher hands you the
    2.x window - same address, same app, and a menu with no Campaign Map in it,
    because 2.x ships with that mode off. Nothing looks broken, so the build you
    opened is never the build you are looking at.

    Same folder AND same version: a plain second double-click, reuse it. A
    different folder is a different install; the same folder at a different
    version is this folder's own files replaced under a server still serving the
    old ones. Neither is the window that was asked for.
    """
    import os as _os
    root = info.get("root") or ""
    # No `root` at all means a server older than this check, and one that cannot
    # say which folder it came from cannot be identified as this one. Saying so
    # is right either way: it IS a different build from the one being launched.
    # (Path("").resolve() is the working directory, so this guard is also what
    # keeps an empty root from matching by accident.)
    if not root:
        return False
    try:
        same_root = (_os.path.normcase(str(Path(root).resolve()))
                     == _os.path.normcase(str(APP_PATH.parent)))
    except OSError:
        same_root = False
    return same_root and (info.get("version") or "") == __version__


def _other_build_message(info: dict, port: int) -> str:
    """Why this launch stopped, and the two ways out of it.

    Long, and deliberately so: this is a message box with one OK button, and the
    thing it has to overturn is the reasonable belief that the tool on screen is
    the tool that was just launched.
    """
    lines = [
        f"A different build of the Medieval 2 GUI Toolkit is already running on "
        f"port {port}, so this one was not started.",
        "",
        f"Running now:  {info.get('version') or 'unknown build'}",
        f"    from:  {info.get('root') or 'unknown folder'}",
        f"    (pid {info.get('pid')}, at http://127.0.0.1:{port}/)",
        "",
        f"You launched:  {__version__}",
        f"    from:  {APP_PATH.parent}",
        "",
        "The two are not the same tool - a 2.x release keeps the Campaign Map "
        "editor off the menu and a beta has it on - so opening the address above "
        "would have shown you a build you did not ask for, looking perfectly "
        "healthy with a module missing.",
        "",
        "To use the build you just launched, stop the running one first: open "
        f"http://127.0.0.1:{port}/ and press Quit in its Settings, then launch "
        "this one again.",
        "",
        "To run both at once, give this one its own port: launch it with "
        f"--port {port + 1}. Two toolkits editing one mod at the same time keep "
        "separate backups and undo history, so prefer stopping the other one.",
    ]
    return "\n".join(lines)


def _alert(msg: str) -> None:
    """Message box - the only feedback the DETACHED server can give (it has no
    console). The launcher prints to its own console instead."""
    print(msg)
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "Medieval 2 GUI Toolkit", 0x10)
    except Exception:
        pass


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
