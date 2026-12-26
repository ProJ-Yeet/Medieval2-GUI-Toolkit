"""What the server's parts share: where the page is, whether anybody still has it
open, how far the long jobs have got, and the compiled text cache after a save."""
from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

from . import cleaner, config
from .logutil import log

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def web_stamp() -> str:
    """One short hash of the UI's own files (name, size, time), for ?v= on scripts.

    index.html is never stored and names every script with this stamp, so a
    stamped script may be kept for good: a new build, or a file edited in
    place, gives a new stamp and the browser fetches that one fresh.
    """
    h = hashlib.sha1()
    for f in sorted((WEB_DIR / "js").glob("*.js")):
        st = f.stat()
        h.update(f"{f.name}:{st.st_size}:{st.st_mtime_ns};".encode())
    return h.hexdigest()[:12]

# Liveness: the page sends /api/heartbeat every few seconds and /api/bye when its
# tab closes, so the (often windowless) server shuts down instead of lingering and
# holding the port. A watchdog thread does the actual shutdown.
#: ``last_beat`` is the page's own heartbeat and is what proves a browser really
#: rendered the UI; ``last_seen`` is any other request from it. The watchdog
#: takes the later of the two, so a page that is busy fetching cannot be
#: mistaken for a page that has gone away.
_LIVENESS: Dict[str, Optional[float]] = {"last_beat": None, "pending_close": None,
                                         "last_seen": None}


#: What a replacement for this server is started with besides its port, so that it is
#: the same kind of server: ``--no-browser``, or the toolkit's own window it belongs to.
RELAUNCH: List[str] = []

#: What the process ends with (app.py), 0 unless a restart in a window says otherwise.
EXIT_CODE = 0


def in_window() -> bool:
    """Whether the toolkit's own window started this server (``app.py --window``)."""
    return "--window" in RELAUNCH


def page_ever_loaded() -> bool:
    """True once a browser has actually rendered the UI and started heartbeating.

    The one trustworthy "did a browser really open?" signal. ``webbrowser.open()``
    returns True on Windows even when nothing opens (no default browser, a broken
    file association, a blocked handler), so the launcher can't rely on it - but a
    heartbeat can only come from a real page that really loaded.
    """
    return _LIVENESS["last_beat"] is not None
_BYE_GRACE = 8.0          # seconds after a tab-close beacon before we stop (survives a refresh)
#: Seconds of total silence before we stop. Generous on purpose: the cost of
#: waiting too long is a server holding a port nobody wanted; the cost of firing
#: too early is killing the tool under someone who is still using it.
_DEAD_MAN = 300.0

#: Paths that must NOT count as a sign of life. ``/api/ping`` is how a second
#: launch asks "are you already running", and answering it is not evidence that
#: anyone still has the page open.
_NOT_ALIVE = ("/api/ping", "/api/bye")

#: (mod, unit, kind) whose missing card art the log has already noted
_NO_ART_LOGGED: set = set()


def note_request(path: str) -> None:
    """Any request from the page is proof the page is alive - not just heartbeats.

    The heartbeat used to be the only thing keeping the server up, and it is a
    ``setInterval`` in the tab: the browser throttles those in a background tab,
    and it shares the origin's ~6 connections with every unit-card request the
    grid is making. Both happened at once here - hundreds of slow icon reads out
    of a cloud-synced cache filled the connection pool, no heartbeat got through
    for two and a half minutes, and the watchdog shut down a server that was busy
    serving that very page. From the browser: black unit cards, "TypeError:
    Failed to fetch", a grey composer and a dead Settings button, all at once.

    Traffic *is* liveness, so every request now says so. The heartbeat stays as
    the proof of life for a page that is merely sitting there being read.
    """
    if path in _NOT_ALIVE:
        return
    _LIVENESS["last_seen"] = time.time()


def _restart_into(httpd, console: bool) -> None:
    """Hand this port to a fresh server, then get out of the way.

    Order matters and there is only one that works: the replacement cannot bind
    the port while we still hold it, and we cannot answer the request after we
    have stopped. So the reply goes out first, then this thread stops serving,
    closes the socket, spawns the replacement and ends the process. The page
    waits for the new server on the same address and reloads itself.
    """
    global EXIT_CODE
    from . import startup
    app = Path(__file__).resolve().parent.parent / "app.py"
    port = httpd.server_address[1]
    # Spawn BEFORE stopping. Stopping first ends serve_forever, which unwinds
    # main() and takes the whole process with it - including this thread, before
    # it ever got to the spawn. The child is told to wait for the port instead.
    try:
        startup.spawn_server(app, ["--port", str(port), "--wait-port", *RELAUNCH],
                             console=console and not in_window())
        log.info("RESTART replacement server starting%s - handing over port %d",
                 " with a console" if console else "", port)
    except Exception:
        log.error("restart: could not start the replacement - staying up",
                  exc_info=True)
        return
    if in_window():
        EXIT_CODE = startup.EXIT_RESTARTING  # main() may be out before this thread is
    try:
        httpd.shutdown()                     # stop serving (blocks until it has)
        httpd.server_close()                 # …and let go of the port
    except Exception:
        log.warning("restart: could not stop cleanly", exc_info=True)
    # This process must actually end: two servers on one port is the one outcome
    # worse than none.
    os._exit(EXIT_CODE)


def should_stop(now: float, liveness: Optional[dict] = None) -> str:
    """'' to keep serving, otherwise why we are stopping. Pure, so it is testable.

    Two ways a server outlives its page: the tab was closed (it said so), or the
    tab went away without saying so (a crash, a killed browser). The second is a
    guess, and it used to be a bad one - see :func:`note_request`.
    """
    lv = _LIVENESS if liveness is None else liveness
    lb, pc, ls = lv["last_beat"], lv["pending_close"], lv.get("last_seen")
    alive = max(x for x in (lb, ls, 0.0) if x is not None)
    if pc is not None and now - pc > _BYE_GRACE and alive < pc:
        return "tab closed"
    if lb is not None and now - alive > _DEAD_MAN:
        return f"idle >{int(_DEAD_MAN)}s"
    return ""


def _liveness_watchdog(httpd) -> None:
    while True:
        time.sleep(2)
        why = should_stop(time.time())
        if why:
            log.info("browser %s - shutting down", why)
            threading.Thread(target=httpd.shutdown, daemon=True).start()
            return


def _window_watchdog(httpd, pid: int) -> None:
    """In a window there is no tab to say goodbye: the server goes when the window's
    process does, also one that was killed and told nobody."""
    from .update_worker import wait_for_pid
    while True:
        try:
            wait_for_pid(pid, 3600)
            break
        except TimeoutError:
            continue
        except OSError as exc:
            log.warning("cannot watch the window's process %d (%s): Quit stops the server", pid, exc)
            return
    log.info("the window is gone - shutting down")
    httpd.shutdown()


# ---------------------------------------------------------------------------
# progress for the long jobs (the BMDB audit and the cleanup)
#
# Both are a single request that can run for many seconds, and a bar parked at a
# made-up width tells the user nothing. The page makes up a job id, passes it with
# the request and polls /api/progress?job=ID beside it; the job writes where it is
# under that id from its own thread (ThreadingHTTPServer serves the poll meanwhile).
_PROGRESS: Dict[str, dict] = {}
_PROGRESS_LOCK = threading.Lock()
_PROGRESS_TTL = 300.0        # seconds a finished job's last report is kept
_CANCELLED_JOBS = set()


def _progress_sink(job: str):
    """A ``(percent, label)`` callback the poller can read back, or ``None``."""
    job = (job or "").strip()
    if not job:
        return None

    def report(pct: int, label: str) -> None:
        now = time.time()
        with _PROGRESS_LOCK:
            for k, v in list(_PROGRESS.items()):
                if now - v["when"] > _PROGRESS_TTL:
                    _PROGRESS.pop(k, None)      # a page that never polled again
            _PROGRESS[job] = {"pct": pct, "label": label, "when": now}
    return report


def _progress_read(job: str) -> dict:
    with _PROGRESS_LOCK:
        rec = _PROGRESS.get((job or "").strip())
        return {"pct": rec["pct"], "label": rec["label"]} if rec else {}


def _progress_cancel(job: str) -> None:
    with _PROGRESS_LOCK:
        _CANCELLED_JOBS.add((job or "").strip())


def _progress_cancelled(job: str) -> bool:
    with _PROGRESS_LOCK:
        return (job or "").strip() in _CANCELLED_JOBS


def _progress_over(job: str) -> None:
    """The job has ended: a cancel asked of it is not the next one's."""
    with _PROGRESS_LOCK:
        _CANCELLED_JOBS.discard((job or "").strip())


def _strings_bin_wanted(body: dict) -> bool:
    """Whether to clear ``export_units.txt.strings.bin`` after this job.

    One setting, ``clear_strings_bin`` (on by default), decides it for every
    transfer / edit / voice change / cleanup - the game keeps showing the OLD
    unit text until that cache is gone, and it writes a fresh one on the next
    launch, so there is nothing to lose by clearing it every time.

    A job body may still say ``clear_strings_bin`` explicitly to override the
    setting for that one call (a batch transfer asks for it on its last unit
    only, and the tests switch it off).
    """
    if body.get("clear_strings_bin") is not None:
        return bool(body.get("clear_strings_bin"))
    return config.load_settings().get("clear_strings_bin", True)


def _clear_cache(mod_root, out: dict, rec: dict, mod_name: str,
                 rel: str = cleaner.STRINGS_BIN_REL) -> None:
    """Refresh the compiled cache for a finished job and record what it did.

    Recompiles it from the ``.txt`` the job just wrote where it can, and falls
    back to the old delete-and-let-the-game-rebuild where it cannot - see
    :func:`cleaner.refresh_strings_bin`.
    """
    cleaner.keep_compiled(mod_root, rec, rel)
    res = cleaner.refresh_strings_bin(mod_root, rel)
    out["strings_bin"] = res
    if res.get("rebuilt"):
        log.info("CACHE  rebuilt %s in %s (%d entries)", rel, mod_name,
                 res.get("entries", 0))
    elif res.get("deleted"):
        log.info("CACHE  cleared %s in %s", rel, mod_name)
    elif res.get("missing"):
        log.info("CACHE  %s not present in %s - nothing to clear", rel, mod_name)
    else:
        log.warning("CACHE  not cleared: %s", res.get("error"))
    config.update_log(rec.get("id", ""), strings_bin=res)


def _stat_sig(path: Path) -> tuple:
    """(name, size, mtime) of one file, or a miss that compares unequal to none.

    A file that is not there and a file that is are different states, and both
    have to be noticed: a layer added to a mod while the tool is open must
    invalidate what was read without it.
    """
    try:
        st = path.stat()
        return (path.name, st.st_size, int(st.st_mtime_ns))
    except OSError:
        return (path.name, -1, -1)


def _safe_stem(name: str) -> str:
    """A mod name reduced to something safe to use as a folder name."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", (name or "pack").strip()).strip("._") or "pack"
