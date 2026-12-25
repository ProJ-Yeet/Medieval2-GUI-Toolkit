"""The unit editor: the unit list, edits, marks, mounts, Unit Sheets, the library."""
from __future__ import annotations

import time

from .. import (
    armtargets, edit, edusort, i18n, i18n as _i18n, logutil, lookalike, marks, unitlib, unittypical, unrecruitable, unusedunits)
from ..logutil import log
from ..payloads import _edit_payload, _log_summary, build_units_response
from ..transfer import unit_model_index
from ..webstate import (
    _clear_cache, _progress_cancelled, _progress_over, _progress_sink,
    _strings_bin_wanted)
from .table import get, post


class UnitsRoutes:
    """The unit editor: the unit list, edits, marks, mounts, Unit Sheets, the library."""

    @get("/api/units")
    def _get_units(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(build_units_response(self.registry.get(name)))

    @get("/api/units/unused")
    def _get_units_unused(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        job = (q.get("job") or [""])[0]
        return self._json(unusedunits.scan(
            self.registry.get(name),
            (q.get("sounds") or ["1"])[0] != "0", _progress_sink(job),
            lambda: _progress_cancelled(job)))

    @get("/api/units/unrecruitable")
    def _get_units_unrecruitable(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(unrecruitable.scan(self.registry.get(name)))

    @get("/api/units/lookalike")
    def _get_units_lookalike(self, u, q):
        names = [n for n in dict.fromkeys(
            [(q.get("mod") or [""])[0]] + (q.get("also") or [""])[0].split("|")) if n]
        if not names or any(n not in self.registry.names() for n in names):
            return self._err(404, "unknown mod")
        return self._json(lookalike.look([self.registry.get(n) for n in names],
                                         progress=_progress_sink((q.get("job") or [""])[0])))

    @get("/api/unit_models")
    def _get_unit_models(self, u, q):
        # Every battle-model entry this unit is affiliated with, and the
        # folder each one's files live in - what the composer's
        # "battle-model entries only" mode ticks off (see
        # transfer.unit_model_index).
        name = (q.get("mod") or [None])[0]
        utype = (q.get("type") or [None])[0]
        if not name or name not in self.registry.names() or not utype:
            return self._err(404, "unknown mod/unit")
        try:
            models = unit_model_index(self.registry.get(name), utype)
        except KeyError as e:
            return self._not_found(e)
        return self._json({"mod": name, "type": utype, "models": models})

    @get("/api/unit_fields")
    def _get_unit_fields(self, u, q):
        name = (q.get("mod") or [None])[0]
        utype = (q.get("type") or [None])[0]
        if not name or name not in self.registry.names() or not utype:
            return self._err(404, "unknown mod/unit")
        m = self.registry.get(name)
        dest = (q.get("dest") or [""])[0]
        if dest in self.registry.names():               # a Rome unit as it would arrive there
            from .transfers import _rome_picks
            m, _port = self._from_rome(m, utype, self.registry.get(dest), _rome_picks(q))
        unit = m.edu.by_type().get(utype)
        if unit is None:
            return self._err(404, "unit not found")
        from .. import edu as _edu
        return self._json({"type": utype, "fields": _edu.block_fields(unit.raw)})

    @get("/api/edu_vocab")
    def _get_edu_vocab(self, u, q):
        # what the guided field editor puts in its drop-downs: the
        # engine's fixed sets plus everything THIS mod defines or uses
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(self.registry.get(name).edu_vocab)

    @get("/api/edit/unit")
    def _get_edit_unit(self, u, q):
        # everything the unit editor needs for one unit: EDU fields,
        # localisation, and each battle-model entry it points at
        name = (q.get("mod") or [None])[0]
        utype = (q.get("type") or [None])[0]
        if not name or name not in self.registry.names() or not utype:
            return self._err(404, "unknown mod/unit")
        mod = self.registry.get(name)
        out = edit.unit_detail(mod, utype)
        # 2026-12-04: a general's bodyguard - the general himself wears his
        # character model (descr_character / descr_strat), not this soldier
        unit = mod.edu.by_type().get(utype)
        if isinstance(out, dict) and unit is not None:       # 135
            out["mark"] = marks.load(mod).get(utype, {})
            out["mark_levels"] = marks.levels_of(unit)
        if isinstance(out, dict) and unit is not None and any(
                a.lower() in ("general_unit", "general_unit_upgrade") for a in unit.attributes):
            own = {f.lower() for f in unit.ownership}
            try:
                out["general_models"] = [r for r in armtargets.character_rows(mod)
                                         if r["faction"].lower() in own and r["kind"] != "captain"]
            except Exception as exc:
                logutil.caught("EDIT   general models of %s not listed: %s", utype, exc)
        return self._json(out)

    @get("/api/units/typical")
    def _get_units_typical(self, u, q):
        # 96f: the usual unit of a kind, to start a new unit from
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(unittypical.typical(self.registry.get(name), (q.get("kind") or [""])[0]))
        except KeyError:
            return self._err(400, "unknown kind")

    @get("/api/edu/order")
    def _get_edu_order(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(edusort.overview(self.registry.get(name)))

    @get("/api/mounts")
    def _get_mounts(self, u, q):
        from .. import mountedit
        name = (q.get("mod") or [""])[0]
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(mountedit.overview(self.registry.get(name)))

    @post(prefix="/api/builder/")
    def _post_builder(self, u, body):
        from .. import builder_designer, builder_contract, unit_sheets
        try:
            mod = self.registry.get(body.get("mod") or "")
            return self._json(builder_designer.service(mod, u.path.rsplit("/", 1)[-1], body))
        except (builder_contract.ContractError, unit_sheets.SheetError, KeyError, ValueError) as e:
            mid = ('builder.project_version' if str(e) == 'project_version' else
                   'builder.project_schema' if str(e) == 'project_schema' else 'builder.invalid')
            return self._err(400, i18n.catalogue('en')[mid],
                             message_id=mid, reason=str(e))

    @post(prefix="/api/unit_sheets/")
    def _post_unit_sheets(self, u, body):
        from .. import unit_sheets
        try:
            mod = self.registry.get(body.get("mod") or "")
            job = body.get('job') or ''
            try:
                result = unit_sheets.service(mod, u.path.rsplit("/",1)[-1], body,
                    cancelled=lambda: _progress_cancelled(job))
            finally:
                _progress_over(job)
            if u.path.endswith(('/native_apply','/balance_apply')):
                self.registry.invalidate(body.get('mod') or '')
            return self._json(result)
        except (unit_sheets.SheetError, KeyError, ValueError) as e:
            return self._err(400, str(e))

    @post("/api/units/bulk_stats/stats")
    def _post_units_bulk_stats_stats(self, u, body):
        from .. import bulkstats
        name = body.get("mod") or ""
        return self._json(bulkstats.choices(self.registry.get(name) if name in self.registry.names() else None))

    @post("/api/units/bulk_stats/plan", "/api/units/bulk_stats/apply")
    def _post_units_bulk_stats_plan(self, u, body):
        # 2026-12-09: the Unit Editor's bulk stats, the ticked units'
        # numeric stats set, added to, multiplied or moved by a percent
        from .. import bulkstats
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        types, ops = body.get("types") or [], body.get("ops") or []
        try:
            if u.path.endswith("/plan"):
                return self._json(bulkstats.plan(mod, types, ops))
            out = bulkstats.apply(mod, types, ops, body.get("token") or "")
            self.registry.invalidate(name)
            return self._json(out)
        except (ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/edit/model_folder")
    def _post_edit_model_folder(self, u, body):
        # "do all this entry's files live in one folder, and who else
        # would a move affect" - answered before the user commits to it.
        mod = self.registry.get(body.get("mod") or "")
        return self._json(edit.model_folder_report(
            mod, body.get("entry") or "", body.get("target") or ""))

    @post("/api/edit/plan")
    def _post_edit_plan(self, u, body):
        return self._json(self._edit_plan(body))

    @post("/api/edit/apply")
    def _post_edit_apply(self, u, body):
        return self._json(self._edit_apply(body))

    @post(
        "/api/library/plan", "/api/library/gather", "/api/library/check",
        "/api/library/remove")
    def _post_library_plan(self, u, body):
        return self._json(self._library(u.path.rsplit("/", 1)[-1], body))

    @post("/api/marks/set", "/api/marks/plan", "/api/marks/apply")
    def _post_marks_set(self, u, body):
        return self._json(self._marks(u.path.rsplit("/", 1)[-1], body))

    @post("/api/units/delete_unused")
    def _post_units_delete_unused(self, u, body):
        return self._json(self._delete_unused_units(body))

    @post("/api/units/delete")
    def _post_units_delete(self, u, body):
        return self._json(self._delete_units(body))

    @post("/api/mounts/plan", "/api/mounts/apply")
    def _post_mounts_plan(self, u, body):
        from .. import mountedit
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return self._json({"error": str(e)})
        plan = mountedit.plan(mod, body)
        out = {"plan": mountedit.payload(plan)}
        if plan.errors:
            out["error"] = "; ".join(plan.errors)
        elif u.path.endswith("/apply"):
            out["record"] = mountedit.apply(plan)
            self.registry.invalidate(body["mod"])
        return self._json(out)

    @post("/api/edu/sort/plan", "/api/edu/sort/apply")
    def _post_edu_sort_plan(self, u, body):
        return self._json(self._edu_sort(u.path.rsplit("/", 1)[-1], body))

    # ---- what the routes above call ----
    def _edit_plan(self, body):
        mod = self.registry.get(body["mod"])
        plan = edit.plan_edit(mod, edit.request_from_dict(body))
        return _edit_payload(plan)

    def _edit_apply(self, body):
        mod = self.registry.get(body["mod"])
        plan = edit.plan_edit(mod, edit.request_from_dict(body))
        log.info("EDIT   %r in %s (%s)", plan.unit_type, mod.name,
                 "delete" if plan.request.delete else "edit")
        rec = edit.apply_edit(plan)
        self.registry.invalidate(body["mod"])       # files changed on disk
        _log_summary(plan.summary())
        log.info("EDIT   done id=%s", rec.get("id"))
        out = {"record": rec, "plan": _edit_payload(plan)}
        if _strings_bin_wanted(body):
            _clear_cache(mod.root, out, rec, mod.name)
        return out

    def _delete_unused_units(self, body):
        """Delete a scan's findings one at a time, then scan again.

        Rebuilding the Mod between deletions is intentional: the ordinary unit
        deletion planner is the authority for every write, and a unit which was
        only referenced by a just-deleted artillery unit becomes a finding on
        the following pass.
        """
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
        sounds = bool(body.get("sounds", True))
        raw_options = body.get("delete_options") or {}
        options = edit.DeleteOptions(
            remove_loc=bool(raw_options.get("remove_loc", True)),
            remove_models=bool(raw_options.get("remove_models", False)),
            remove_assets=bool(raw_options.get("remove_assets", False)),
            remove_icons=bool(raw_options.get("remove_icons", False)))
        deleted, warnings = [], []
        while True:
            mod = self.registry.get(name)
            report = unusedunits.scan(mod, sounds)
            pending = [row["type"] for row in report["units"] if row["unused"]]
            if not pending:
                break
            progressed = False
            for typ in pending:
                mod = self.registry.get(name)
                req = edit.EditRequest(unit=typ, delete=True, delete_options=options)
                plan = edit.plan_edit(mod, req)
                if plan.errors:
                    warnings.append(f"{typ}: " + "; ".join(plan.errors))
                    continue
                edit.apply_edit(plan)
                deleted.append(typ)
                progressed = True
                self.registry.invalidate(name)
            if not progressed:
                break
        self.registry.invalidate(name)
        return {"deleted": deleted, "warnings": warnings,
                "remaining": [row for row in unusedunits.scan(self.registry.get(name), sounds)["units"]
                              if row["unused"]]}

    #: the plan the dialog showed: (mod, when, plan), for the gather that follows
    _library_plan = ("", 0.0, None)

    def _library(self, action: str, body) -> dict:
        """The unit library (136): size a mod up, keep it, check a copy, delete a copy."""
        try:
            if action == "check":
                return unitlib.check(str(body.get("name") or ""))
            if action == "remove":
                name = str(body.get("name") or "")
                self.registry.invalidate(name)
                return unitlib.remove(name)
            name = body.get("mod") or ""
            if name not in self.registry.names() or self.registry.is_pack(name) or self.registry.is_library(name):
                return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
            mod, sink = self.registry.get(name), _progress_sink(body.get("job") or "")
            if action == "plan":
                p = unitlib.plan(mod, sink)
                type(self)._library_plan = (name, time.time(), p)
                return unitlib.payload(mod, p)
            held, when, p = self._library_plan
            type(self)._library_plan = ("", 0.0, None)
            return unitlib.gather(mod, full=body.get("full") is True, progress=sink,
                                  p=p if held == name and time.time() - when < 600 else None)
        except (unitlib.LibraryError, OSError) as e:
            return {"error": str(e)}

    def _marks(self, action: str, body) -> dict:
        """Marks on units (135): set one, look at them all, apply them."""
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
        mod = self.registry.get(name)
        try:
            if action == "set":
                return {"mark": marks.put(mod, str(body.get("unit") or ""), delete=body.get("delete"), note=body.get("note"),
                                          level=body.get("level"), on=body.get("on", True) is not False,
                                          clear=body.get("clear") is True)}
            opts = marks.options(body.get("options"))
            if action == "plan":
                return marks.plan(mod, opts)
            try:
                return marks.apply(mod, opts, str(body.get("token") or ""))
            finally:
                self.registry.invalidate(name)
        except marks.MarkError as e:
            return {"error": str(e)}

    def _delete_units(self, body):
        """Apply the regular unit-delete planner to an explicit selection."""
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
        raw_options = body.get("delete_options") or {}
        options = edit.DeleteOptions(
            remove_loc=bool(raw_options.get("remove_loc", True)),
            remove_models=bool(raw_options.get("remove_models", False)),
            remove_assets=bool(raw_options.get("remove_assets", False)),
            remove_icons=bool(raw_options.get("remove_icons", False)))
        deleted, errors = [], []
        for typ in dict.fromkeys(str(x) for x in (body.get("types") or []) if str(x)):
            mod = self.registry.get(name)
            plan = edit.plan_edit(mod, edit.EditRequest(
                unit=typ, delete=True, delete_options=options))
            if plan.errors:
                errors.append(f"{typ}: " + "; ".join(plan.errors))
                continue
            edit.apply_edit(plan)
            deleted.append(typ)
            self.registry.invalidate(name)
        self.registry.invalidate(name)
        return {"deleted": deleted, "errors": errors}

    def _edu_sort(self, action, body):
        """Preview or write a whole-file cleanup of ``export_descr_unit.txt``.

        One file, so one backup and one undo entry - but the widest single write
        in the toolkit, which is why :func:`edusort.plan` refuses to hand over a
        text that is not purely a reordering of the one it read.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = edusort.plan(
                mod,
                banners=body.get("banners", True), tidy=body.get("tidy", True),
                group=body.get("group", True), tiers=body.get("tiers", True),
                hand=body.get("hand"),
                # the ordering screen's per-unit tier / variant / classification
                marks=body.get("marks"),
                # and how the section banners it writes are drawn
                style=body.get("style"))
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        if not plan.touched():
            out["error"] = "nothing to change"
            return out
        out.update(edusort.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out
