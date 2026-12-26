"""The running toolkit: settings, updates, progress, restart, reports, file dialogs."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from .. import changesets, config, gamelog, i18n as _i18n, kept, logutil, modreport, report
from ..logutil import log
from ..webstate import _progress_cancel, _progress_read, _restart_into, in_window, WEB_DIR
from .table import get, post


class SystemRoutes:
    """The running toolkit: settings, updates, progress, restart, reports, file dialogs."""

    @get("/api/ping")
    def _get_ping(self, u, q):
        # Identifies an already-running instance to a second launch -
        # and identifies WHICH build it is. "A toolkit is answering on
        # this port" and "it is the copy that was just double-clicked"
        # are different questions, and answering only the first is how
        # launching the beta reopens the window of a 2.x build that was
        # left running: same port, same app, a menu without the map.
        # `root` is the folder that instance was started from, `version`
        # the build in it; app.py compares both before it reuses this.
        import os as _os
        from .. import __version__ as _ver
        return self._json({"app": "unit-transfer", "pid": _os.getpid(),
                           "version": _ver, "root": str(WEB_DIR.parent)})

    @get("/api/updates")
    def _get_updates(self, u, q):
        from .. import updater
        return self._json(updater.manager().snapshot())

    @get("/api/settings")
    def _get_settings(self, u, q):
        s = config.load_settings()
        # unsaved yet -> offer the registry-detected install as a prefill
        s["med2_root"] = s.get("med2_root") or config.detect_med2_root()
        return self._json({**s, "window": in_window()})

    @get("/api/kept")
    def _get_kept(self, u, q):
        """What the page remembers between visits, all of it: ``{key: text}``."""
        return self._json({"kept": kept.read()})

    @post("/api/kept")
    def _post_kept(self, u, body):
        """Remember what is in ``set``: a text under its key, or null to forget it."""
        change = body.get("set")
        if not isinstance(change, dict) or not all(v is None or isinstance(v, str) for v in change.values()):
            return self._err(400, "set: an object of texts")
        kept.write(change)
        return self._json({"ok": True})

    @get("/api/progress")
    def _get_progress(self, u, q):
        return self._json(_progress_read((q.get("job") or [""])[0]))

    @get("/api/gamelog", "/api/modreport", "/api/modreport/files", "/api/rehearse/sets")
    def _get_gamelog(self, u, q):
        # 96e2: the game's own log explained; the mod's contents in one
        # report; the change sets a deep check can rehearse
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.describe(name)
        if u.path == "/api/gamelog":
            return self._json(gamelog.read(mod))
        if u.path == "/api/modreport/files":
            return self._send(200, modreport.files_list(mod).encode("utf-8"),
                              "text/plain; charset=utf-8",
                              {"Content-Disposition": 'attachment; filename="mod_files.txt"'})
        if u.path == "/api/modreport":
            rep = modreport.build(mod, (q.get("campaign") or [""])[0])
            rep["text"] = modreport.text(rep)
            return self._json(rep)
        return self._json({"sets": [{"name": x.get("name"), "mod": x.get("mod")}
                                    for x in changesets.sets()]})

    @get("/api/report")
    def _get_report(self, u, q):
        s = config.load_settings()
        return self._json({"can_send": report.can_send(), "relay": bool(report.relay()),
                           "folder": str(report.REPORTS), "contact": s.get("report_contact") or "",
                           "hide": s.get("report_hide") or "", "sent": len(report.sent_list())})

    @get("/api/graphics")
    def _get_graphics(self, u, q):
        # the cards and their drivers, for a 3D view that stayed blank (gl3d.js)
        return self._json({"cards": report.graphics_cards()})

    @get("/api/report/answers")
    def _get_report_answers(self, u, q):
        try:
            return self._json({"reports": report.answers()})
        except report.ReportError as e:
            return self._json({"reports": report.sent_list(), "error": str(e)})

    @get("/api/diag")
    def _get_diag(self, u, q):
        return self._diag()

    @post("/api/activity")
    def _post_activity(self, u, body):
        return self._json({"ok": self._activity(body)})

    @post("/api/updates/check", "/api/updates/settings")
    def _post_updates_check(self, u, body):
        from .. import updater
        if u.path.endswith("/settings"):
            if not isinstance(body.get("enabled"), bool):
                return self._err(400, "enabled must be true or false")
            config.save_settings(auto_updates=body["enabled"])
            if body["enabled"]:
                updater.manager().start()
            else:
                return self._json(updater.manager().snapshot())
        return self._json(updater.manager().check(force=True))

    @post("/api/settings")
    def _post_settings(self, u, body):
        s = config.save_settings(**body)
        return self._json({**s, "window": in_window()})

    @post("/api/browse_folder")
    def _post_browse_folder(self, u, body):
        # a browser page can't hand back a real filesystem path from its
        # own file input, so pop the OS's native folder dialog instead -
        # the server IS this machine, unlike a normal web app.
        from ..folder_dialog import browse_for_folder
        path = browse_for_folder(body.get("title") or "Select a folder", initial_dir=body.get("dir") or "")
        return self._json({"path": path})

    @post("/api/reveal")
    def _post_reveal(self, u, body):
        # "Open file location". The page sends the mod and a path
        # RELATIVE to that mod's data folder, never an absolute one, so
        # a reveal cannot be aimed at anything the mod does not own.
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        root = mod.data.resolve()
        try:
            target = (mod.data / str(body.get("rel") or "")).resolve()
            target.relative_to(root)
        except (ValueError, OSError):
            return self._json({"ok": False,
                               "error": _i18n.msg("eng.server.that_path_is_not_inside_the", "that path is not inside the mod")})
        if not target.exists():
            return self._json({"ok": False,
                               "error": _i18n.msg("eng.server.that_file_is_not_there_any", "that file is not there any more")})
        from ..folder_dialog import reveal
        return self._json({"ok": reveal(str(target)),
                           "path": str(target)})

    @post("/api/open_at")
    def _post_open_at(self, u, body):
        # "Open in editor" on a Lua line a trait or ancillary screen
        # lists. Same guard as /api/reveal, but against the mod's ROOT:
        # the scripts live in eopData/, beside data/ rather than in it.
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        root = Path(mod.root).resolve()
        try:
            target = (root / str(body.get("rel") or "")).resolve()
            target.relative_to(root)
        except (ValueError, OSError):
            return self._json({"ok": False,
                               "error": _i18n.msg("eng.server.that_path_is_not_inside_the", "that path is not inside the mod")})
        if not target.is_file():
            return self._json({"ok": False,
                               "error": _i18n.msg("eng.server.that_file_is_not_there_any", "that file is not there any more")})
        from ..folder_dialog import open_at_line
        try:
            line = int(body.get("line") or 0)
        except (TypeError, ValueError):
            line = 0
        return self._json(dict(open_at_line(str(target), line),
                               path=str(target)))

    @post("/api/report")
    def _post_report(self, u, body):
        # a problem report or an idea, saved, and sent where an address
        # is set (report.py); `preview` only says what would go
        mods = []
        for n in body.get("mods") or []:
            try:
                mods.append(self.registry.get(n))
            except Exception:                    # noqa: BLE001
                pass
        notes, kind = str(body.get("notes") or ""), str(body.get("kind") or "bug")
        contact = str(body.get("contact") or "").strip()
        hide = [w.strip() for w in str(body.get("hide") or "").split(",") if w.strip()]
        name, data = report.build(notes, body.get("log") or [], body.get("project"),
                                  str(body.get("where") or ""), kind=kind, contact=contact,
                                  mods=mods, pictures=body.get("pictures") or [], hide=hide,
                                  logs=body.get("logs", True) is not False, graphics=body.get("graphics"))
        if body.get("preview"):
            return self._json({"files": report.show(data), "bytes": len(data)})
        if body.get("remember") is not None:
            config.save_settings(report_contact=contact if body.get("remember") else "",
                                 report_hide=str(body.get("hide") or "") if body.get("remember") else "")
        out = report.save(name, data)
        sent, why, rid = False, "", ""
        if body.get("send"):
            try:
                if report.relay():
                    rid = report.send_relay(data, notes, kind, contact, str(body.get("where") or ""),
                                            [m.name for m in mods], hide).get("id", "")
                else:
                    report.send(name, data, notes)
                sent = True
            except report.ReportError as e:
                why = str(e)
        return self._json({"path": str(out), "sent": sent, "error": why, "id": rid,
                           "bytes": len(data)})

    @post("/api/report/reply")
    def _post_report_reply(self, u, body):
        data = None
        if body.get("logs") or body.get("pictures"):
            mods = []
            for n in body.get("mods") or []:
                try:
                    mods.append(self.registry.get(n))
                except Exception:                # noqa: BLE001
                    pass
            _n, data = report.build(str(body.get("message") or ""), body.get("log") or [], None,
                                    str(body.get("where") or ""), kind="reply", mods=mods,
                                    pictures=body.get("pictures") or [], logs=bool(body.get("logs")),
                                    graphics=body.get("graphics"))
        try:
            report.reply(str(body.get("id") or ""), str(body.get("message") or ""), data)
        except report.ReportError as e:
            return self._json({"ok": False, "error": str(e)})
        return self._json({"ok": True})

    @post("/api/report/seen")
    def _post_report_seen(self, u, body):
        report.mark_seen(str(body.get("id") or ""))
        return self._json({"ok": True})

    @post("/api/browse_file")
    def _post_browse_file(self, u, body):
        # same reason as browse_folder: the editor needs a real path to
        # the .mesh/.texture being imported, which a file input can't give.
        from ..folder_dialog import browse_for_file
        path = browse_for_file(body.get("title") or "Select a file",
                               body.get("filter") or "",
                               body.get("dir") or "")
        return self._json({"path": path})

    @post("/api/browse_save")
    def _post_browse_save(self, u, body):
        # …and the other direction, for writing a unit pack out
        from ..folder_dialog import browse_for_save
        path = browse_for_save(body.get("title") or "Save as",
                               body.get("filter") or "",
                               body.get("dir") or "",
                               body.get("name") or "",
                               body.get("ext") or "")
        return self._json({"path": path})

    @post("/api/progress/cancel")
    def _post_progress_cancel(self, u, body):
        _progress_cancel(body.get("job") or "")
        return self._json({"ok": True})

    @post("/api/restart")
    def _post_restart(self, u, body):
        # "Keep the console window open" is read once, at launch, so a
        # session that is already running cannot grow a console - which
        # is why ticking the box looked like it did nothing. This puts the
        # setting into effect now: reply first, then let go of the port
        # and start a replacement, with or without a console as asked.
        want_console = bool(body.get("console"))
        log.info("RESTART requested from the UI (console=%s)", want_console)
        # 93a: a console needs the console interpreter; with none beside
        # this one a restart would come back just as it is, so it is not
        # done, and the page says the setting waits for the next launch
        from .. import startup
        if want_console and startup._python_console() is None:
            log.info("RESTART skipped: no console interpreter beside %s", startup.sys.executable)
            return self._json({"ok": True, "console": True, "console_later": True})
        self._json({"ok": True, "console": want_console})
        threading.Thread(target=_restart_into, args=(self.server, want_console),
                         daemon=True).start()
        return None

    @post("/api/quit")
    def _post_quit(self, u, body):
        log.info("QUIT requested from the UI - shutting down")
        # Silent mode has no console to Ctrl+C, so the UI can stop us.
        # shutdown() blocks until serve_forever returns, so it must not
        # run on this handler's thread.
        threading.Thread(target=self.server.shutdown, daemon=True).start()
        return self._json({"ok": True, "message": _i18n.msg("eng.server.server_stopping", "server stopping")})

    # ---- what the routes above call ----
    #: One batch of UI events may not turn into a thousand log lines.
    ACTIVITY_MAX = 60

    #: How much of one event's text is kept. A field's new value can be a whole
    #: EDU line; the record of the save has the rest.
    ACTIVITY_CHARS = 300

    def _activity(self, body: dict) -> int:
        """Write what the person did into the same log as what the tool did.

        Half of "what happened" was missing: the log recorded every file the tool
        wrote and nothing at all about the clicks that led there, so reading it
        back meant inferring intent from effects. The page reports its own actions
        here - mode opened, mod picked, record opened, field changed from X to Y,
        dialog closed with edits still pending - batched, so a burst of typing is
        one request rather than one per keystroke.

        Never trusted, only recorded: each line is truncated, the whole batch is
        capped, and it is written as text at DEBUG (the file's level) rather than
        interpreted. The UI cannot make the server do anything through here.
        """
        events = body.get("events")
        if not isinstance(events, list):
            return 0
        written = 0
        for ev in events[:self.ACTIVITY_MAX]:
            if not isinstance(ev, dict):
                continue
            what = str(ev.get("what") or "")[:60].replace("\n", " ")
            detail = str(ev.get("detail") or "")[:self.ACTIVITY_CHARS].replace("\n", " ")
            if not what:
                continue
            log.debug("UI     %-16s %s", what, detail)
            written += 1
        if len(events) > self.ACTIVITY_MAX:
            log.debug("UI     (%d more events in that batch were dropped)",
                      len(events) - self.ACTIVITY_MAX)
        return written

    def _diag(self):
        """The diagnostic log as a download.

        Served rather than merely pointed at, because "send me your log file"
        fails at the first step for most people: ``config/`` is next to the app,
        the app was unzipped somewhere they don't remember, and the log may not
        even be there (see :func:`unittransfer.logutil.setup`). A button that
        hands them the file removes every one of those steps.
        """
        # Flush first - a diagnostic download that stops one line short of the
        # thing that went wrong is worse than useless.
        for h in log.handlers:
            try:
                h.flush()
            except Exception:
                pass
        text = logutil.tail()
        path = logutil.log_path()
        if not text:
            text = (f"(no log file - logutil found nowhere writable)\n"
                    f"Expected location: {path or config.CONFIG_DIR / 'server.log'}\n")
        name = f"unit-transfer-log-{time.strftime('%Y%m%d-%H%M%S')}.txt"
        log.info("DIAG   log downloaded from the UI (%d bytes from %s)", len(text), path)
        return self._send(200, text.encode("utf-8", errors="replace"),
                          "text/plain; charset=utf-8",
                          {"Content-Disposition": f'attachment; filename="{name}"'})
