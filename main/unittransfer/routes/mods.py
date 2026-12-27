"""Mods as a whole: the list, their folders, health, the change log and Undo."""
from __future__ import annotations

import base64
import re

from .. import (
    changesets, config, edit, eop as _eop, fileswap, health, i18n as _i18n, launchcheck,
    modeldb, modeltext, modfiles, modflags, modfork, packfiles, projectzip, rehearse, rome,
    unitlib, vegtext)
from ..logutil import log
from ..mod import ModDataError
from ..payloads import log_page, LOG_PAGE
from ..animpack import PackError
from ..transfer import revert_to, undo, UndoRefused
from ..webstate import _progress_cancelled, _progress_over, _progress_sink
from .table import get, post


class ModsRoutes:
    """Mods as a whole: the list, their folders, health, the change log and Undo."""

    @get("/api/detect_med2_root")
    def _get_detect_med2_root(self, u, q):
        # explicit re-lookup for the Settings "Auto-detect" button, on
        # demand rather than only as an initial prefill.
        return self._json({"path": config.detect_med2_root()})

    @get("/api/detect_rome_root")
    def _get_detect_rome_root(self, u, q):
        return self._json({"path": rome.detect(config.get_med2_root())})

    @get("/api/mods")
    def _get_mods(self, u, q):
        # `m2ex` comes off the settings table by path, not off a parsed
        # mod: this list is the header dropdown and it has to answer
        # before anything is read.
        return self._json([{"name": n, "root": str(p),
                            # the base game is not a destination either, unless unlocked
                            "library": unitlib.info(p) if self.registry.is_library(n) else None,
                            "pack": self.registry.is_pack(n) or self.registry.is_library(n) or (self.registry.is_base(n)
                                                                 and self.registry.base_locked())
                                    or rome.is_own(p),
                            "game": "rome" if rome.game_root(p) is not None else "med2",
                            "game_title": rome.title(p),
                            "base": self.registry.is_base(n),
                            "m2ex": modflags.is_m2ex(p),
                            "eop": modflags.is_eop(p),
                            # the file each is found by, "" where nothing says so
                            "runs_by": modflags.found(p),
                            # 92a: reads descr_model_battle.txt, not the .modeldb
                            "text_models": modeltext.reads_text(p),
                            # and descr_vegetation.txt (vegtext.py)
                            "veg_text": vegtext.vegetation_text(p)}
                           for n, p in self.registry.discover().items()])

    @get("/api/dirs")
    def _get_dirs(self, u, q):
        return self._json(self._dirs(q))

    @get("/api/health")
    def _get_health(self, u, q):
        # Phase 54: every fast validator, one list. `map=1` only when the
        # build offers the map screen, so a 2.x build never pays for it.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            mod = self.registry.get(name)
        except Exception:
            mod = self.registry.describe(name)
        use_map = (q.get("map") or [""])[0] == "1"
        return self._json(health.run(
            mod, (lambda c: self.registry.map_for(name, c)) if use_map else None,
            (q.get("campaign") or [""])[0]))

    @get("/api/changes")
    def _get_changes(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(changesets.summary(self.registry.describe(name),
                                             (q.get("set") or [""])[0]))

    @get("/api/changes/export")
    def _get_changes_export(self, u, q):
        sname = (q.get("set") or [""])[0]
        try:
            blob = changesets.export_bytes(sname)
        except changesets.ChangeSetError as e:
            return self._err(404, str(e))
        fname = re.sub(r"[^A-Za-z0-9_.\-]+", "_", sname) + ".m2changes"
        return self._send(200, blob, "application/zip",
                          {"Content-Disposition": f'attachment; filename="{fname}"'})

    @get("/api/project/campaign")
    def _get_project_campaign(self, u, q):
        # 71, D12: one campaign's map project, at its data/ paths
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        camp = (q.get("campaign") or [""])[0]
        try:
            blob, man = projectzip.export_campaign(
                self.registry.get(name), camp, (q.get("everything") or ["0"])[0] == "1")
        except projectzip.ProjectError as e:
            return self._err(404, str(e))
        fname = re.sub(r"[^A-Za-z0-9_.\-]+", "_", f"{name}_{man['campaign']}") + ".zip"
        return self._send(200, blob, "application/zip",
                          {"Content-Disposition": f'attachment; filename="{fname}"'})

    @get("/api/changes/files")
    def _get_changes_files(self, u, q):
        # the changed files themselves, at their data/ paths, for anyone
        sname = (q.get("set") or [""])[0]
        try:
            blob, _ = changesets.export_files_bytes(sname)
        except changesets.ChangeSetError as e:
            return self._err(404, str(e))
        fname = re.sub(r"[^A-Za-z0-9_.\-]+", "_", sname) + "_changed_files.zip"
        return self._send(200, blob, "application/zip",
                          {"Content-Disposition": f'attachment; filename="{fname}"'})

    @get("/api/file")
    def _get_file(self, u, q):
        # 62, B3: any one file under data/, as it is on disk
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        rel = (q.get("rel") or [""])[0]
        try:
            blob = fileswap.export(self.registry.describe(name), rel)
        except fileswap.SwapError as e:
            return self._err(404, str(e))
        fname = rel.replace("\\", "/").rsplit("/", 1)[-1] or "file"
        return self._send(200, blob, "application/octet-stream",
                          {"Content-Disposition": f'attachment; filename="{fname}"'})

    @get("/api/mod_files")
    def _get_mod_files(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        desc = self.registry.describe(name)
        rep = modfiles.report(desc)
        # 58: whether the GAME will start it, beside what the toolkit can do
        try:
            rep["launch"] = launchcheck.check(desc)
        except OSError as e:
            rep["launch"] = {"verdict": "unknown", "routes": [], "error": str(e)}
        return self._json(rep)

    @get("/api/log")
    def _get_log(self, u, q):
        return self._json(log_page(
            mode=(q.get("mode") or [""])[0],
            offset=int((q.get("offset") or ["0"])[0] or 0),
            limit=int((q.get("limit") or [str(LOG_PAGE)])[0] or LOG_PAGE)))

    @post("/api/eop_dirs")
    def _post_eop_dirs(self, u, body):
        return self._json(self._eop_dirs(body))

    @post("/api/m2ex")
    def _post_m2ex(self, u, body):
        return self._json(self._m2ex(body))

    @post("/api/rehearse")
    def _post_rehearse(self, u, body):
        # 96e2: a change set's port rehearsed on a copy, every check run
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(rehearse.run(self.registry.describe(name),
                                           str(body.get("set") or ""), body.get("picks")))
        except rehearse.RehearseError as e:
            return self._json({"error": e.message})

    @post("/api/modfork/plan", "/api/modfork")
    def _post_modfork_plan(self, u, body):
        # 96e7: a new mod folder, its unchanged files hard links
        return self._json(self._modfork(body, u.path.endswith("/plan")))

    @post("/api/project/load_plan", "/api/project/load_apply")
    def _post_project_load_plan(self, u, body):
        # 71, D12: any zip laid out under data/, into the mod, one Undo
        import base64
        try:
            mod = self.registry.describe(body["mod"])
            raw = base64.b64decode(str(body.get("data") or ""), validate=True)
        except (KeyError, ValueError) as e:
            return self._json({"error": str(e)})
        plan = projectzip.plan_load(mod, raw, body.get("replace", True) is not False)
        out = {"plan": plan.payload()}
        if u.path.endswith("_plan") or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return self._json(out)
        out.update(projectzip.apply_load(plan))
        self.registry.invalidate(body["mod"])
        return self._json(out)

    @post("/api/file/put_plan", "/api/file/put_apply")
    def _post_file_put_plan(self, u, body):
        # 62, B3: one file into the mod, replacing or adding, one Undo
        import base64
        try:
            mod = self.registry.describe(body["mod"])
            raw = base64.b64decode(str(body.get("data") or ""), validate=True)
        except (KeyError, ValueError) as e:
            return self._json({"error": str(e)})
        plan = fileswap.plan_put(mod, str(body.get("rel") or ""), raw,
                                 bool(body.get("replace")))
        out = {"plan": plan.payload()}
        if u.path.endswith("_plan") or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return self._json(out)
        out.update(fileswap.apply_put(plan))
        self.registry.invalidate(body["mod"])
        return self._json(out)

    @post(prefix="/api/changes/")
    def _post_changes(self, u, body):
        return self._json(self._changes(u.path.rsplit("/", 1)[-1], body))

    @post("/api/undo")
    def _post_undo(self, u, body):
        log.info("UNDO   id=%s", body.get("id"))
        try:
            rec = undo(body["id"])
        except (UndoRefused, PackError) as e:
            return self._json({"error": str(e)})
        if rec.get("dest"):
            self.registry.invalidate(rec["dest"])   # dest files changed on disk
        log.info("UNDO   restored %r in %s", rec.get("resolved_type"), rec.get("dest"))
        return self._json(rec)

    @post("/api/repair_file")
    def _post_repair_file(self, u, body):
        # the mend a 409 offered (Mod._read_required): only the modeldb
        # knows one so far
        m = self.registry.get(body["mod"])
        res = modeldb.apply_repair(m)
        self.registry.invalidate(body["mod"])
        return self._json(res)

    @post("/api/revert")
    def _post_revert(self, u, body):
        log.info("REVERT to id=%s", body.get("id"))
        try:
            res = revert_to(body["id"])
        except (UndoRefused, PackError) as e:
            return self._json({"error": str(e)})
        if res.get("dest"):
            self.registry.invalidate(res["dest"])
        log.info("REVERT %s: undid %d newer transfer(s)",
                 res.get("dest"), res.get("count", 0))
        return self._json(res)

    @get("/api/packfiles/list")
    def _get_packfiles_list(self, u, q):
        """The files in the archives a mod reads, a page at a time."""
        return self._json(packfiles.service(self.registry, "list", {k: v[0] for k, v in q.items()}))

    @post("/api/packfiles/plan", "/api/packfiles/apply", "/api/packfiles/file")
    def _post_packfiles(self, u, body):
        """Files out of the archives, into the mod (one Undo) or a folder.

        ``file`` is one named file, and the textures a ``.cas`` names."""
        job = str(body.get("job") or "")
        try:
            return self._json(packfiles.service(self.registry, u.path.rsplit("/", 1)[-1], body,
                                                _progress_sink(job), lambda: _progress_cancelled(job)))
        finally:
            _progress_over(job)

    # ---- what the routes above call ----
    def _changes(self, action, body):
        """Plan, apply, import, adopt or forget - see :mod:`unittransfer.changesets`.

        The apply re-plans rather than trusting ids from the page: the picks
        name records by file and key, so a file that moved between the preview
        and the click is compared again instead of written from a stale list.
        """
        try:
            if action == "import":
                raw = base64.b64decode(str(body.get("data") or ""))
                return {"set": changesets.import_bytes(raw, str(body.get("name") or ""))}
            if action == "forget":
                changesets.forget(str(body.get("set") or ""))
                return {"ok": True}
            if action == "adopt":
                mod = self.registry.describe(body["mod"])
                return {"files": changesets.adopt(str(body.get("set") or ""), mod)}
            if action == "rename":
                return {"set": changesets.rename(str(body.get("set") or ""),
                                                 str(body.get("name") or ""))}
            if action in ("switchplan", "switch"):
                mod = self.registry.describe(body["mod"])
                sw = changesets.plan_switch(mod, body.get("to") or None)
                if action == "switchplan" or sw.blocked:
                    out = {"switch": sw.payload()}
                    if sw.blocked:
                        out["error"] = (f"{len(sw.blocked)} record(s) would conflict, "
                                        "so the switch is refused - port instead")
                    return out
                out = changesets.apply_switch(sw)
                self.registry.invalidate(body["mod"])
                return out
            if action not in ("plan", "apply"):
                return {"error": _i18n.msg("eng.server.unknown_action", "unknown action {action}", action=action)}
            target = self.registry.describe(body["target"])
            port = changesets.plan_port(str(body.get("set") or ""), target)
            if action == "plan":
                return {"plan": port.payload()}
            want = {(str(p.get("rel")), str(p.get("key"))) for p in body.get("picks") or []}
            picks = {i.id: "mine" for i in port.items if (i.rel, i.key) in want}
            out = changesets.apply_port(port, picks)
            self.registry.invalidate(body["target"])
            return out
        except (changesets.ChangeSetError, KeyError, OSError, ValueError) as e:
            return {"error": str(e)}

    def _m2ex(self, body):
        """Read or set what one mod runs on: ``flag`` is ``m2ex`` or ``eop``.

        A POST with no ``on`` key only reads. Setting it drops the mod's caches:
        the mark decides which findings its editors report, and those are built
        from the parsed file the registry is holding.
        """
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod_2", "unknown mod {name}", name=repr(name))}
        mod = self.registry.describe(name)
        if "on" in body:
            flag = "eop" if body.get("flag") == "eop" else "m2ex"
            (modflags.set_eop if flag == "eop" else modflags.set_m2ex)(mod, bool(body.get("on")))
            self.registry.invalidate(name)
            log.info("FLAG   %s: %s=%s", name, flag, bool(body.get("on")))
        return {"mod": mod.name, "root": str(mod.root),
                "m2ex": modflags.is_m2ex(mod), "eop": modflags.is_eop(mod)}

    def _modfork(self, body, dry: bool):
        if body.get("game"):
            # 96f: a mod of one's own on the plain game, its data hard links
            root = config.get_med2_root()
            if not root:
                return {"error": _i18n.msg("eng.server.no_game_root", "the game's folder is not set in Settings")}
            if dry:
                return {"plan": modfork.plan(root, body.get("name") or "", game=True)}
            try:
                out = modfork.create(root, body.get("name") or "", copy_all=bool(body.get("copy_all")), game=True)
            except (modfork.ForkError, OSError) as e:
                return {"error": getattr(e, "message", None) or str(e)}
            log.info("FORK   the game -> %s: %d linked, %d copied", out["name"], out["linked"], out["copied"])
            return out
        name = body.get("mod") or ""
        if name not in self.registry.names() or self.registry.is_pack(name):
            return {"error": _i18n.msg("eng.server.unknown_mod_2", "unknown mod {name}", name=repr(name))}
        mod = self.registry.describe(name)
        if dry:
            return {"plan": modfork.plan(mod.root, body.get("name") or "")}
        try:
            out = modfork.create(mod.root, body.get("name") or "",
                                 copy_all=bool(body.get("copy_all")))
        except (modfork.ForkError, OSError) as e:
            return {"error": getattr(e, "message", None) or str(e)}
        log.info("FORK   %s -> %s: %d linked, %d copied", name, out["name"],
                 out["linked"], out["copied"])
        modflags.copy_marks(mod, self.registry.describe(out["name"]))
        return out

    def _eop_dirs(self, body):
        """Read or set one mod's M2TWEOP unit folders.

        A POST with no ``dirs`` key only reads (so the settings panel can show the
        auto-detected folders without saving them as an explicit choice); a POST
        that carries ``dirs`` saves it, and an empty list clears the setting and
        goes back to detection.
        """
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod_2", "unknown mod {name}", name=repr(name))}
        # Folders on disk, so nothing has to be parsed to answer - which matters
        # for the one mod this panel is most likely to be opened on: the one
        # whose roster the toolkit just refused to read.
        mod = self.registry.describe(name)
        if "dirs" in body:
            _eop.set_configured_dirs(mod, [str(d) for d in (body.get("dirs") or [])])
            edit._invalidate(mod)             # units move between files as this changes
        out = {
            "mod": mod.name,
            "configured": [str(p) for p in _eop.configured_dirs(mod)],
            "detected": [str(p) for p in _eop.detect_dirs(mod)],
            "dirs": [str(p) for p in mod.eop_dirs],
            "files": [_eop.rel_to_root(mod, p) for p in _eop.unit_files(mod)],
        }
        try:
            out["eop_count"] = len(mod.edu.eop_units)
            out["edu_count"] = len(mod.edu.main_units)
        except ModDataError as e:
            # The folder list is the point of this panel and it is still true, so
            # an unreadable roster costs the two counts and says why - not the
            # whole answer.
            out["note"] = str(e)
        return out

    def _dirs(self, q):
        """List sub-folders under a mod's data/ dir, for the reroute browser.

        Always resolves inside data/ (never escapes it) and defaults to the folder of the
        battle models.
        """
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
        top = "models_unit" if self.registry.is_rome(name) else "unit_models"
        rel = (q.get("path") or [top])[0] or top
        data = self.registry.get(name).data.resolve()
        rel = rel.replace("\\", "/").strip("/")
        target = (data / rel).resolve()
        try:                                   # refuse anything outside data/
            target.relative_to(data)
        except ValueError:
            target, rel = data / top, top
        if not target.is_dir():
            target, rel = data / top, top
        dirs = sorted((p.name for p in target.iterdir() if p.is_dir()),
                      key=str.lower) if target.is_dir() else []
        parent = "/".join(rel.split("/")[:-1]) if "/" in rel else ""
        return {"path": rel, "parent": parent, "dirs": dirs,
                "can_up": rel.lower() != top and bool(rel)}
