"""The building editor and importing buildings from another mod."""
from __future__ import annotations


from .. import bldreach, buildings, cleaner, config, edbimport, i18n as _i18n
from ..logutil import log
from ..mod import ModDataError
from ..payloads import _building_payload, _log_summary
from ..webstate import _clear_cache, _strings_bin_wanted
from .table import get, post


class BuildingsRoutes:
    """The building editor and importing buildings from another mod."""

    @get(
        "/api/buildings", "/api/building", "/api/buildings/checks",
        "/api/buildings/unit", "/api/buildings/variants",
        "/api/buildings/affected", "/api/buildings/discounts")
    def _get_buildings(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        # which culture's building names to resolve - see buildings.loc_key
        culture = (q.get("culture") or [""])[0]
        if u.path == "/api/buildings":
            return self._json(buildings.overview(mod, culture))
        if u.path == "/api/buildings/checks":
            try:
                return self._json(buildings.checks(mod, (q.get("line") or [""])[0]))
            except KeyError as e:
                return self._err(404, f"no building line {e}")
        if u.path == "/api/buildings/affected":
            # the units a bonus goes to, and why the others get nothing
            try:
                value = int(float((q.get("value") or ["1"])[0] or 0))
                return self._json(bldreach.affected(mod, (q.get("cap") or [""])[0], culture, value))
            except ValueError as e:
                return self._err(400, str(e))
        if u.path == "/api/buildings/discounts":
            # what every building of the mod takes off a price or a build time
            try:
                return self._json(bldreach.discounts(mod, (q.get("line") or [""])[0],
                                                     lambda n: buildings._label(mod, n, "", culture)))
            except KeyError as e:
                return self._err(404, f"no building line {e}")
        if u.path == "/api/buildings/unit":
            return self._json(buildings.unit_instances(
                mod, (q.get("type") or [""])[0], culture))
        if u.path == "/api/buildings/variants":
            # one line beside its city/castle twin, tier by tier
            try:
                return self._json(buildings.variant_compare(
                    mod, (q.get("line") or [""])[0], culture))
            except KeyError as e:
                return self._err(404, f"no building line {e}")
        return self._json(buildings.detail(mod, (q.get("line") or [""])[0],
                                           culture))

    @get("/api/edbimport/lines")
    def _get_edbimport_lines(self, u, q):
        # 76. Two EDBs and the destination's names; nothing written
        name = (q.get("mod") or [None])[0]
        src = (q.get("from") or [None])[0]
        names = self.registry.names()
        if not name or name not in names or not src or src not in names:
            return self._err(404, "unknown mod")
        dst, frm = self.registry.describe(name), self.registry.describe(src)
        return self._json({"mod": name, "from": src,
                           "lines": edbimport.sources(frm, dst),
                           "targets": edbimport.targets(dst)})

    @post("/api/edbimport/plan", "/api/edbimport/apply")
    def _post_edbimport_plan(self, u, body):
        return self._json(self._edbimport(u.path.rsplit("/", 1)[-1], body))

    @post("/api/buildings/plan")
    def _post_buildings_plan(self, u, body):
        mod = self.registry.get(body["mod"])
        return self._json(_building_payload(buildings.plan_edit(mod, body)))

    @post("/api/buildings/apply")
    def _post_buildings_apply(self, u, body):
        return self._json(self._buildings_apply(body))

    @post("/api/buildings/art/plan", "/api/buildings/art/apply", "/api/buildings/art/sources")
    def _post_buildings_art_plan(self, u, body):
        # one level's pictures copied into other cultures, from this mod,
        # another mod or the game's own art (packs included)
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        van = config.get_vanilla_ui_root()
        if u.path.endswith("/sources"):
            return self._json(buildings.art_sources(
                mod, self.registry, str(body.get("other") or ""), van))
        if u.path.endswith("/plan"):
            return self._json(buildings.plan_art_copy(mod, body, self.registry, van))
        try:
            out = buildings.apply_art_copy(mod, body, self.registry, van)
        except ValueError as exc:
            return self._json({"ok": False, "error": str(exc)})
        self.registry.invalidate(name)
        return self._json(out)

    @post("/api/buildings/hidden/plan", "/api/buildings/hidden/apply")
    def _post_buildings_hidden_plan(self, u, body):
        return self._json(self._buildings_hidden(u.path.rsplit("/", 1)[-1], body))

    @post("/api/buildings/ownership")
    def _post_buildings_ownership(self, u, body):
        # asked on demand rather than baked into /api/building: it needs
        # the heavy modeldb parse, and only the clause editor wants it
        mod = self.registry.get(body["mod"])
        return self._json({"rows": buildings.ownership_report(
            mod, body.get("checks"))})

    # ---- what the routes above call ----
    def _buildings_apply(self, body):
        mod = self.registry.get(body["mod"])
        plan = buildings.plan_edit(mod, body)
        if plan.errors:
            return {"error": "; ".join(plan.errors), "plan": _building_payload(plan)}
        if not (plan.edb_text or plan.loc_text or plan.edu_text or plan.eop_texts
                or plan.modeldb_text):
            return {"error": _i18n.msg("eng.server.nothing_to_change", "nothing to change"), "plan": _building_payload(plan)}
        log.info("BUILD  %r in %s (%d change(s))", plan.line, mod.name, len(plan.changes))
        rec = buildings.apply_edit(plan)
        self.registry.invalidate(body["mod"])       # files changed on disk
        _log_summary(plan.summary())
        log.info("BUILD  done id=%s", rec.get("id"))
        out = {"record": rec, "plan": _building_payload(plan)}
        # a renamed building writes text/export_buildings.txt, whose compiled
        # .strings.bin would otherwise keep showing the old name in game
        if plan.loc_text and _strings_bin_wanted(body):
            _clear_cache(mod.root, out, rec, mod.name,
                         cleaner.BUILDINGS_STRINGS_BIN_REL)
        return out

    def _buildings_hidden(self, action, body):
        """Add to or take from the EDB's hidden_resources line (45).

        The plan carries what every removal would darken - the provinces that
        carry the name and the clauses that gate on it - and refuses a removal
        of a name still in use until the page sends it back acknowledged.
        """
        mod = self.registry.get(body["mod"])
        plan = buildings.plan_hidden(mod, body)
        out = {"plan": {**_building_payload(plan), "impact": plan.impact}}
        if plan.errors:
            out["error"] = "; ".join(plan.errors)
            return out
        if action == "plan":
            return out
        if not plan.edb_text:
            out["error"] = "nothing to change"
            return out
        rec = buildings.apply_edit(plan)
        self.registry.invalidate(body["mod"])
        out["record"] = rec
        return out

    def _edbimport(self, action, body):
        """Preview or write building lines of ``from`` into ``mod``. Only ``mod``
        is written, and its compiled building text is brought back in step."""
        try:
            names = self.registry.names()
            name, src = str(body.get("mod") or ""), str(body.get("from") or "")
            if name not in names or src not in names or src == name:
                return {"error": _i18n.msg("eng.server.pick_another_installed_mod_to_bring", "pick another installed mod to bring the lines from")}
            plan = edbimport.plan(self.registry.describe(name),
                                  self.registry.describe(src), body)
        except (KeyError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(edbimport.apply(plan))
        except (ValueError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)
        if plan.loc_text and _strings_bin_wanted(body):
            _clear_cache(plan.dst.root, out, out["record"], name,
                         cleaner.BUILDINGS_STRINGS_BIN_REL)
        return out
