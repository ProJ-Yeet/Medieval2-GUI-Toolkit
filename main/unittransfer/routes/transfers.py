"""Moving things between mods: unit transfer, traits and ancillaries, unit packs."""
from __future__ import annotations

import json
from pathlib import Path

from .. import i18n as _i18n, portrecords, romeback, romeport
from ..logutil import log
from ..mod import ModDataError
from ..payloads import _log_summary, _options_from, _plan_payload
from ..transfer import (
    apply_transfer, base_field_groups_for, compose_with_base, mount_base_import,
    officer_base_import, plan_picked, plan_transfer)
from ..webstate import _clear_cache, _strings_bin_wanted
from .table import get, post


def _rome_picks(q) -> dict:
    """The composer's picks for a Rome unit, sent as JSON beside a GET."""
    try:
        return json.loads((q.get("rome") or ["{}"])[0])
    except ValueError:
        return {}


class TransfersRoutes:
    """Moving things between mods: unit transfer, traits and ancillaries, unit packs."""

    @get("/api/base_fields")
    def _get_base_fields(self, u, q):
        # Fields the unit would have AFTER inheriting from a destination
        # base unit - so the editor shows what will actually be written.
        return self._json(self._base_fields(q))

    @get("/api/port")
    def _get_port(self, u, q):
        return self._json(self._port_overview(q))

    @post("/api/port/plan", "/api/port/apply")
    def _post_port_plan(self, u, body):
        return self._json(self._port(u.path.rsplit("/", 1)[-1], body))

    @post(prefix="/api/pack/")
    def _post_pack(self, u, body):
        return self._json(self._pack(u.path.rsplit("/", 1)[-1], body))

    @post("/api/plan")
    def _post_plan(self, u, body):
        return self._json(self._plan(body))

    @post("/api/apply")
    def _post_apply(self, u, body):
        return self._json(self._apply(body))

    # ---- what the routes above call ----
    def _from_rome(self, source, unit, dest, picks):
        """The mod a unit is taken from: ``source`` itself, or the unit made into a small mod
        of the other game (:mod:`unittransfer.romeport`, :mod:`unittransfer.romeback`) and
        that port."""
        if source.game == dest.game:
            return source, None
        got = (romeport if source.game == "rome" else romeback).port(source, unit, dest, picks if isinstance(picks, dict) else {})
        return got.mod, got

    def _plan_of(self, body):
        """A unit's plan, or (no `unit`) the plan of the `entries` or the
        `mount` picked in the Model entries / Mounts galleries."""
        src = self.registry.get(body["source"])
        dest = self.registry.get(body["dest"])
        opts = _options_from(body.get("options", {}))
        if src.game != dest.game and ("unit" not in body or opts.mode == "mount"):
            raise ModDataError(_i18n.msg("eng.romeport.only_units", "Between the two games a model comes with its unit: pick it in the Units list. Mounts stay where they are so far."))
        if "unit" not in body:
            return plan_picked(src, dest, entries=body.get("entries") or [],
                               mount=str(body.get("mount") or ""), options=opts)
        src, port = self._from_rome(src, body["unit"], dest, (body.get("options") or {}).get("rome"))
        if port is not None:
            opts.include_mount = False                  # it rides one of the destination's
        plan = plan_transfer(src, body["unit"], dest, opts)
        plan.rome = port.payload() if port is not None else None
        if port is not None:
            things = "; ".join(port.left)
            plan.warnings.insert(0, _i18n.msg("eng.romeback.stays_behind", "INTO ROME: what does not come along: {things}", things=things) if dest.game == "rome"
                                 else _i18n.msg("eng.romeport.stays_behind", "FROM ROME: what does not come along: {things}", things=things))
            plan.warnings[1:1] = port.warn
            owners = sorted({f for f in plan.faction_map.values() if f}) or ["slave"]
            plan.give_skins = romeport.dress(dest, port.mount["pick"], owners) if port.mount else {}
            if plan.give_skins:
                plan.warnings.insert(1, _i18n.msg("eng.romeport.dressed_mount", "MOUNT SKIN: {mount} has no skin for {factions}, and the game would not draw it for them. Its first skin is given to them as well.", mount=port.mount["pick"], factions=", ".join(sorted({f for v in plan.give_skins.values() for f in v}))))
        return plan

    def _plan(self, body):
        return _plan_payload(self._plan_of(body))

    def _apply(self, body):
        plan = self._plan_of(body)
        log.info("APPLY  %r  %s -> %s%s", plan.unit_type, body["source"], body["dest"],
                 f" (base={plan.options.base_type})" if plan.options.base_type else "")
        rec = apply_transfer(plan)
        self.registry.invalidate(body["dest"])   # dest files changed on disk
        _log_summary(plan.summary())
        log.info("APPLY  done id=%s  (%s)", rec.get("id"),
                 "skipped" if plan.skipped else f"type={plan.resolved_type!r}")
        out = {"record": rec, "plan": _plan_payload(plan)}
        # Clear the localisation cache so the new unit's text actually shows up.
        # A batch asks for it on its final unit and no earlier.
        if _strings_bin_wanted(body) and not plan.skipped:
            _clear_cache(plan.dest.root, out, rec, plan.dest.name)
        return out

    def _port_overview(self, q):
        """Every record the source mod has, marked with what the destination has.

        The only GET in the toolkit that names two mods, because it is the only
        answer that depends on both: "which of these 799 traits does the other
        mod already have" is the question the picker opens on.
        """
        names = self.registry.names()
        src = (q.get("source") or [""])[0]
        dst = (q.get("dest") or [""])[0]
        if src not in names or dst not in names:
            return {"error": _i18n.msg("eng.server.pick_two_mods_this_toolkit_can", "pick two mods this toolkit can see")}
        try:
            return portrecords.overview(self.registry.get(src),
                                        self.registry.get(dst),
                                        (q.get("kind") or ["traits"])[0])
        except (portrecords.PortError, OSError, ValueError) as e:
            return {"error": str(e)}

    def _port(self, action, body):
        """Preview or write a port: the blocks, their triggers and their text.

        Same plan-then-apply shape as every other editor, and the same backup
        set - one job, because a definition that lands without its text keys is
        a crash the first time anyone gets the record.
        """
        names = self.registry.names()
        src, dst = body.get("source") or "", body.get("dest") or ""
        if src not in names or dst not in names:
            return {"error": _i18n.msg("eng.server.pick_two_mods_this_toolkit_can", "pick two mods this toolkit can see")}
        try:
            plan = portrecords.plan(
                self.registry.get(src), self.registry.get(dst),
                body.get("kind") or "traits",
                [str(n) for n in (body.get("names") or [])],
                with_triggers=body.get("with_triggers", True),
                overwrite=bool(body.get("overwrite")))
        except (portrecords.PortError, KeyError, OSError, ValueError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        if not plan.text and not plan.loc_writes:
            out["error"] = "nothing to change"
            return out
        out.update(portrecords.apply(plan))
        self.registry.invalidate(dst)               # the files changed on disk
        return out

    def _pack(self, action, body):
        """Export units to a zip, or mount someone else's zip as a source mod.

        There is no "import" action: mounting is the import. Once a pack is a
        registered mod, the ordinary transfer endpoints move units out of it with
        every check, option and undo step they always had.
        """
        from .. import pack as pack_mod
        try:
            if action in ("plan", "write"):
                mod = self.registry.get(body["mod"])
                units = [str(t) for t in (body.get("units") or []) if str(t).strip()]
                plan = pack_mod.plan_pack(mod, units)
                out = {"units": [u.type for u in plan.units],
                       "missing": plan.missing, "models": plan.models,
                       "assets": len(plan.assets), "icons": len(plan.icons),
                       "mounts": plan.mounts, "projectiles": plan.projectiles,
                       "engines": plan.engines, "bytes": plan.bytes,
                       "warnings": plan.warnings, "summary": plan.summary()}
                if action == "plan":
                    return out
                dest = (body.get("path") or "").strip()
                if not dest:
                    return {"error": _i18n.msg("eng.server.no_destination_file_chosen", "no destination file chosen")}
                out["record"] = pack_mod.write_pack(plan, Path(dest))
                return out
            if action == "open":                 # what the import dialog previews
                return pack_mod.pack_overview(Path(body.get("path") or ""))
            if action == "mount":                # …and what makes it importable
                return self.registry.mount_pack(Path(body.get("path") or ""))
            if action == "unmount":
                return {"unmounted": self.registry.unmount_pack(body.get("name") or "")}
        except pack_mod.PackError as e:
            return {"error": str(e)}
        except (OSError, ValueError) as e:
            return {"error": f"{type(e).__name__}: {e}"}
        return {"error": _i18n.msg("eng.server.unknown_pack_action", "unknown pack action {action}", action=repr(action))}

    def _base_fields(self, q):
        """EDU fields of ``unit`` after applying ``base``'s stat template.

        Also serves replace mode (``mode=replace``), where the "base" is the unit
        being replaced: the same composition, plus the icon-folder pins, so the
        editor's rows are exactly the block that will be written and each B button
        switches a field the transfer engine will actually honour.
        """
        from .. import edu as _edu
        sname = (q.get("source") or [None])[0]
        dname = (q.get("dest") or [None])[0]
        utype = (q.get("unit") or [None])[0]
        btype = (q.get("base") or [None])[0]
        replacing = (q.get("mode") or [""])[0] == "replace"
        what = "unit to replace" if replacing else "base"
        names = self.registry.names()
        if not (sname in names and dname in names and utype and btype):
            return {"error": _i18n.msg("eng.server.bad_params", "bad params")}
        dest = self.registry.get(dname)
        src, _port = self._from_rome(self.registry.get(sname), utype, dest, _rome_picks(q))
        unit = src.edu.by_type().get(utype)
        base = dest.edu.by_type().get(btype)
        if unit is None or base is None:
            return {"error": _i18n.msg("eng.server.unit_or_not_found", "unit or {what} not found", what=what)}
        if base.kind() != unit.kind():
            return {"error": _i18n.msg("eng.server.is_unit_is", "{what} is {x}, unit is {x2}", what=what, x=base.kind() or '?', x2=unit.kind() or '?')}
        # mirror the real transfer exactly, including whole groups taken from the base
        body = {k: (q.get(k) or ["source"])[0]
                for k in ("soldier_from", "officer_from", "mount_from",
                          "crew_from", "upgrade_from")}
        for k in ("import_mount_with_base", "import_officers_with_base"):
            body[k] = (q.get(k) or ["1"])[0] not in ("0", "false", "")
        opts = _options_from(body)
        keys = _edu.REPLACE_COPY_KEYS if replacing else _edu.BASE_COPY_KEYS
        groups = base_field_groups_for(opts)
        # a group goes back to the source when its models are being imported over
        # the base's (only their animations are borrowed) - the composed preview
        # has to show the same block the transfer will actually write
        if mount_base_import(base, dest, unit, opts)[0]:
            groups = [g for g in groups if g != "mount"]
        if officer_base_import(base, dest, unit, opts)[0]:
            groups = [g for g in groups if g != "officer"]
        composed = compose_with_base(unit.raw, base.raw, groups, copy_keys=keys)
        return {"unit": utype, "base": btype,
                "fields": _edu.block_fields(composed),
                "inherited": list(keys) + groups,
                "base_field_groups": groups}
