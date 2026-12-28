"""The toolkit's local web server: one request in, one answer out.

Serves the page in ``web/`` and the JSON it talks to, on 127.0.0.1 only and to
that page only (:mod:`unittransfer.origin`). What each address does is in
``routes/``, one module per area; ``docs/API.md`` lists them all.

What is written into a mod is backed up first and recorded in the log with an
Undo; that happens in the module that does the work, never here.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

from . import config, i18n, logutil, modfork, origin
from . import i18n as _i18n
from . import modeldb, rawtext
from .logutil import log, setup as setup_logging
from .mod import ModDataError
from .registry import REVALIDATE_SECONDS, Registry          # noqa: F401 - used by callers
from .routes import ALL, ROUTES
from .webstate import (_LIVENESS, WEB_DIR, _clear_cache,  # noqa: F401 - used by callers
                       _liveness_watchdog, _progress_cancelled, _strings_bin_wanted,
                       _window_watchdog, note_request, page_ever_loaded, web_stamp)


class Handler(*ALL, BaseHTTPRequestHandler):
    registry: Registry = None

    # 2026-11-25: HTTP/1.1, the connection kept for the next request. One
    # connection per request (HTTP/1.0, until now) left a port pair in
    # TIME_WAIT for each, about two minutes; icons, scripts and models switched
    # fast made thousands, Windows ran short of ports and refused the
    # browser's connect (WSAEACCES, "net::ERR_NETWORK_ACCESS_DENIED", "Failed
    # to fetch"): 731 of 3,000 quick connections, measured. Safe because every
    # reply goes through _send with a Content-Length and every POST body is
    # read before the handler runs. tests/test_server_keepalive.py
    protocol_version = "HTTP/1.1"

    # An idle kept connection is let go after this long; the browser drops
    # its own sooner (5 min), so it is normally the one that closes.
    timeout = 600

    #: Requests the page makes by the dozen (scripts, pictures, unit cards, map
    #: tiles) or on a timer (progress polls, heartbeats, the activity batches).
    #: A line for each of these buried everything else in server.log and
    #: rotated the run that went wrong out of it, so only their failures are
    #: written; every other request keeps its line.
    QUIET_PATHS = frozenset({"/favicon.ico", "/icon", "/api/progress",
                             "/api/heartbeat", "/api/ping", "/api/activity"})

    QUIET_PREFIXES = ("/js/", "/vendor/", "/img/", "/i18n/", "/whatsnew/", "/api/osm/tile/")

    #: A model's own texture can be 2048x2048, and the viewer draws it on a
    #: soldier a few hundred pixels tall. Halving the big ones costs nothing to
    #: look at and takes a 16 MB upload down to 4.
    #:
    #: The viewer asks for ``hd=1`` when the "HD textures" toggle is on, and
    #: then the cap is lifted and the sheet is sent at the size the mod ships
    #: it. That is the size the game draws, so it is the only size worth
    #: looking at when the errand is checking a skin's own detail rather than
    #: identifying which model this is. It is off by default because the
    #: default errand is the second one, and because a 2048 sheet is four times
    #: the bytes and the memory of a 1024 one for a soldier on screen at
    #: 300 pixels. Both sizes are cached separately on disk (``max_side`` is
    #: part of the icon cache's key), so toggling back and forth converts each
    #: sheet once and never again.
    MODEL_TEXTURE_MAX = 1024

    def parse_request(self):
        """The request line and headers, and whether to answer them at all."""
        if not super().parse_request():
            return False
        why = origin.refusal(self.headers)
        if why:
            log.warning("REFUSED %s %s: %s", self.command, self.path, why)
            self.close_connection = True         # its body, if any, is not read
            self._err(403, why)
            return False
        return True

    def log_request(self, code="-", size="-"):
        try:
            ok = int(code) < 400
        except (TypeError, ValueError):
            ok = False
        if ok:
            path = getattr(self, "path", "").split("?", 1)[0]
            if path in self.QUIET_PATHS or path.startswith(self.QUIET_PREFIXES):
                return
        super().log_request(code, size)

    def log_message(self, fmt, *args):
        # http.server's per-request line. Icons are dozens per page view, so keep
        # the request log at debug level; real actions are logged explicitly below.
        try:
            log.debug("HTTP %s", fmt % args)
        except Exception:
            pass

    def _send(self, code, body: bytes, ctype: str, headers: Optional[dict] = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if not any(k.lower() == "cache-control" for k in (headers or {})):
            self.send_header("Cache-Control", "no-cache")
        # No "Connection: close" since 2026-11-25: the connection is kept for
        # the next request (HTTP/1.1, see the class). The Content-Length above
        # is what lets the browser tell where this reply ends.
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        try:
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except ConnectionError:
            # The page went away: a closed tab, a picture scrolled past. There is
            # nobody to tell, and it is no fault to fill the log with.
            self.close_connection = True

    def _json(self, obj, code=200):
        # Phase 88: which strings are engine messages with a catalogue ID, so
        # the page can show them in the interface language (i18n.annotate)
        if isinstance(obj, dict) and "_i18n" not in obj:
            marks = i18n.annotate(obj)
            if marks:
                obj = dict(obj, _i18n=marks)
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

    def _err(self, code, msg, **extra):
        log.debug("HTTP %s because: %s", code, msg)      # the request's own line has the number and not the reason
        self._json({"error": msg, **extra}, code)

    def _not_found(self, e: KeyError):
        """A 404 for a name that is not there: ``KeyError('Spearmen')`` says
        ``'Spearmen'`` in quotes and nothing else, which read as a code error."""
        what = e.args[0] if e.args else ""
        what = str(what).strip("'\"")
        if not what or " " in what and len(what) > 60:
            return self._err(404, str(what) or "not found")
        return self._err(404, _i18n.msg("eng.server.not_found", "“{what}” was not found in this mod - it may have been renamed or removed since this screen was opened. Reload the screen to see it as it is now.", what=what))

    def _no_file(self, e: FileNotFoundError):
        """A mod without the file a screen reads: an add-on of a few units has no
        traits. That is an answer and no fault; a missing file that is not a mod's is."""
        parts = Path(str(e.filename or "")).parts
        at = next((i for i, p in enumerate(parts) if p.lower() == "mods"), None)
        if at is None or len(parts) < at + 3:
            log.exception("%s failed: %s", self.path, e)
            return self._fault(e)
        return self._err(404, _i18n.msg("eng.mod.is_not_there", "{name}: {rel} is not there. {missing}",
                                        name=parts[at + 1], rel="/".join(parts[at + 2:]), missing="").strip())

    def _fault(self, e: Exception):
        """A fault in the toolkit's own code, said as a person would: what it
        means for them (anything a save had already written is in the Log, with
        its Undo), and how to get it fixed. The exception's
        own line goes along as ``detail`` for a bug report; the traceback is
        in server.log already (log.exception)."""
        return self._err(500, _i18n.msg(
            "eng.server.fault",
            "Something went wrong inside the toolkit and it stopped. If you were saving, "
            "anything already written is listed in Log and can be undone there. Try again; "
            "if it happens again, use Log > Save diagnostic log and send it to us "
            "(Discord or GitHub) with what you were doing."),
            detail=f"{type(e).__name__}: {e}")

    def _mod_data_err(self, e: ModDataError):
        """409 with the sentence - and, when the parser knows the mend, the offer
        of it, which the page turns into a Repair button, and of the place it stopped
        at, which becomes Show me the place (core.js)."""
        return self._err(409, str(e), **{k: getattr(e, k) for k in ("repair", "spot") if getattr(e, k, None)})

    def _read_body(self) -> dict:
        n = int(self.headers.get("Content-Length", 0))
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def _drain_body(self) -> None:
        """Consume and discard any request body (for beacons we don't parse)."""
        try:
            n = int(self.headers.get("Content-Length", 0))
            if n:
                self.rfile.read(n)
        except (ValueError, OSError):
            pass

    def _raw(self, action, body, via=rawtext):
        """Preview or write one whole text file - see :mod:`unittransfer.rawtext`.

        The plan is the confirmation's content: the lines that change, and what
        the toolkit's own reader makes of the result. The write is one backup
        and one log entry, so the Log's Undo takes it back like any other.
        """
        try:
            mod = self.registry.describe(body["mod"])
            plan = via.plan(mod, body)
        except (KeyError, OSError, rawtext.RawError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(rawtext.apply(plan))
        # any file at all may have changed, so everything cached is suspect
        self.registry.invalidate(body["mod"])
        return out

    # ---- GET ----
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        note_request(u.path)
        try:
            route = ROUTES.find("GET", u.path)
            return route(self, u, q) if route else self._err(404, "not found")
        except ModDataError as e:
            # A file this mod needs is missing or will not parse. The sentence is
            # the whole answer - which file, and where in it - so it goes back as
            # the reply rather than into a traceback nobody reads, and the log
            # keeps one line instead of twenty.
            log.warning("GET %s: %s", u.path, e)
            return self._mod_data_err(e)
        except KeyError as e:
            # an unknown mod / unit / model entry is a 404, not a server fault
            log.warning("GET %s: not found: %s", u.path, e)
            return self._not_found(e)
        except FileNotFoundError as e:
            log.warning("GET %s: %s", u.path, e)
            return self._no_file(e)
        except Exception as e:
            log.exception("GET %s failed: %s", u.path, e)
            return self._fault(e)

    # `_send` already withholds the body for HEAD, so the same routing serves both
    # - without this, BaseHTTPRequestHandler answers every HEAD with a 501.
    do_HEAD = do_GET

    # ---- POST ----
    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        note_request(u.path)
        # liveness signals: no body needed, kept out of the body-parsing path so a
        # sendBeacon (empty/other content-type) can't 500.
        if u.path == "/api/heartbeat":
            _LIVENESS["last_beat"] = time.time()
            _LIVENESS["pending_close"] = None
            self._drain_body()
            mended = [modeldb.MENDED.pop(0) for _ in range(len(modeldb.MENDED))]
            return self._json({"ok": True, **({"mended": mended} if mended else {})})
        if u.path == "/api/bye":
            _LIVENESS["pending_close"] = time.time()
            self._drain_body()
            return self._json({"ok": True})
        try:
            body = self._read_body()
            route = ROUTES.find("POST", u.path)
            return route(self, u, body) if route else self._err(404, "not found")
        except ModDataError as e:
            # see the same handler in do_GET: a mod's own broken or absent file
            # is answered with the sentence, not a stack trace
            log.warning("POST %s: %s", u.path, e)
            return self._mod_data_err(e)
        except KeyError as e:
            log.warning("POST %s: not found: %s", u.path, e)
            return self._not_found(e)
        except Exception as e:
            log.exception("POST %s failed: %s", u.path, e)
            return self._fault(e)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # A freshly rendered page fires dozens of icon requests at once; a bigger
    # listen backlog stops the OS from dropping bursts (which the browser would
    # surface as broken images).
    request_queue_size = 128
    # HTTPServer defaults this to 1, but on Windows SO_REUSEADDR lets a SECOND
    # instance bind a port that is already serving - the two then fight over
    # requests. Off on Windows so a duplicate launch fails loudly instead.
    allow_reuse_address = (os.name != "nt")


def serve(cache_dir: Path, host="127.0.0.1", port=8756, on_ready=None, verbose=False, window_pid=None):
    setup_logging(verbose)
    logutil.banner(port)
    Handler.registry = Registry(cache_dir)
    # 96e7: a save into a hard-linked mod file stays in that mod
    modfork.install_write_guard()
    httpd = _Server((host, port), Handler)     # socket is bound + listening here
    log.info("✓ The toolkit is running at http://%s:%d/", host, port)
    names = Handler.registry.names()
    log.info("  Mods found: %s", (", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")) if names
             else "none yet - pick your Medieval II folder on the Home page")
    log.info("  To stop it: Quit in the toolkit's menu, or Ctrl+C here.")
    log.info("MED2 root: %s", config.get_med2_root() or "(not set)", extra=logutil.FILE_ONLY)
    threading.Thread(target=_liveness_watchdog if window_pid is None else _window_watchdog,
                     args=(httpd,) if window_pid is None else (httpd, window_pid), daemon=True).start()
    from . import updater
    updater.manager().start()
    if on_ready:                               # e.g. open the browser now that we're up
        try:
            on_ready()
        except Exception:
            log.debug("on_ready failed", exc_info=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log.info("interrupted - stopping")
        httpd.shutdown()
    log.info("server stopped")
    return httpd
