"""Factions: the roster, adding and auditing one, families, hero abilities."""
from __future__ import annotations

from base64 import b64decode as _b64decode

from .. import (
    areaeffects, campmap, campstrat, charmodels, culturechange, factionaudit,
    factionbring, factionclone, factions, factionsites, factionstart, heroabilities,
    hordestart, ownarmies, stratfamily)
from .table import get, post


class FactionsRoutes:
    """Factions: the roster, adding and auditing one, families, hero abilities."""

    @get("/api/family", "/api/portraits")
    def _get_family(self, u, q):
        # 96e3: a faction's family tree; a culture's portrait pool
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path == "/api/family":
                return self._json(stratfamily.read(mod, (q.get("campaign") or ["imperial_campaign"])[0],
                                                   (q.get("faction") or [""])[0]))
            culture = (q.get("culture") or [""])[0] or stratfamily.culture_of(mod, (q.get("faction") or [""])[0])
            return self._json(stratfamily.library(mod, culture))
        except stratfamily.FamilyError as e:
            return self._json({"error": e.message})

    @get("/api/factions/export_zip")
    def _get_factions_export_zip(self, u, q):
        # 56, M12: every faction file, and the art of the slots asked for
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        art = [x for x in (q.get("art") or [""])[0].split(",") if x.strip()]
        if (q.get("list") or ["0"])[0] == "1":
            return self._json({"files": factionclone.export_files(mod, art)})
        blob, _rels = factionclone.export_zip(mod, art)
        fname = f"{name}_factions.zip"
        return self._send(200, blob, "application/zip",
                          {"Content-Disposition": f'attachment; filename="{fname}"'})

    @get("/api/factions/bring_list")
    def _get_factions_bring_list(self, u, q):
        # 96f: what another mod has to bring, and what each is made on here
        name = (q.get("mod") or [None])[0]
        other = (q.get("from") or [None])[0]
        names = self.registry.names()
        if not name or name not in names or not other or other not in names:
            return self._err(404, "unknown mod")
        mod, src = self.registry.get(name), self.registry.get(other)
        rows = factionbring.factions_of(src)
        for r in rows:
            r["frame"] = factionbring.frame_for(mod, r["culture"])
        return self._json({"factions": rows})

    @get("/api/factions/start_towns")
    def _get_factions_start_towns(self, u, q):
        # the towns Add a Faction may start its faction in (factionstart.towns)
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            facts = self.registry.map_facts(name, "")
            return self._json({"campaign": facts.campaign,
                               "towns": factionstart.towns(self.registry.get(name), facts)})
        except (OSError, ValueError) as e:       # no campaign of its own, or a map that will not read
            return self._json({"campaign": "", "towns": [], "why": str(e)})

    def _faction_start(self, body, out, donor):
        """The town picked in Add a Faction: written once the faction is in the
        mod, its own names and units with it. A start that cannot be written
        does not take the faction back out; it is said beside it."""
        region = str(body.get("start_region") or "")
        if not region:
            return
        name = body["mod"]
        try:
            p = factionstart.plan(self.registry.get(name), self.registry.map_facts(name, ""),
                                  {"faction": out["faction"], "donor": donor, "region": region})
            if p.errors:
                out["start_error"] = "; ".join(p.errors)
                return
            out["start"] = hordestart.apply(p)
            out["start"]["changes"] = p.changes
        except (OSError, ValueError) as e:
            out["start_error"] = str(e)
        finally:
            self.registry.invalidate(name)

    @get("/api/radar", "/api/radar/png")
    def _get_radar(self, u, q):
        from .. import radar
        name = (q.get("mod") or [""])[0]
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        camp = (q.get("campaign") or [""])[0] or campstrat.DEFAULT_CAMPAIGN
        try:
            if u.path == "/api/radar":
                return self._json(radar.view(self.registry.get(name), camp))
            pic = radar.pictures(self.registry.get(name), camp)[(q.get("n") or ["2"])[0] != "1"]
            return self._send(200, radar.png(radar.draw(self.registry.map_facts(name, camp), pic["size"])),
                              "image/png")
        except (campmap.MapError, OSError, ValueError) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})

    @get("/api/factions/culture_preview")
    def _get_factions_culture_preview(self, u, q):
        # 96f: the units gained and lost, and the buildings in its towns
        # no longer buildable, if this faction's culture changes
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(culturechange.preview(
            self.registry.get(name), (q.get("name") or [""])[0],
            (q.get("culture") or [""])[0]))

    @get("/api/factions/audit")
    def _get_factions_audit(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        # warmed when it can be: the census reads the EDU and the modeldb
        # off the Mod, and those must be parsed inside the registry's lock
        # (see Registry.describe). A mod whose EDU will not read is still
        # audited - that row just says so.
        try:
            mod = self.registry.get(name)
        except Exception:
            mod = self.registry.describe(name)
        return self._json(factionaudit.audit(
            mod, (q.get("campaign") or [""])[0]))

    @get("/api/factions", "/api/faction")
    def _get_factions(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        if u.path == "/api/factions":
            return self._json(factions.overview(mod))
        try:
            return self._json(factions.detail(mod, (q.get("name") or [""])[0]))
        except KeyError as e:
            return self._not_found(e)

    @get("/api/charmodels")
    def _get_charmodels(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(charmodels.faction_models(
            self.registry.get(name), (q.get("faction") or [""])[0]))

    @get("/api/heroabilities", "/api/areaeffects")
    def _get_heroabilities(self, u, q):
        # 66 and 67. descr_hero_abilities.xml and descr_area_effects.xml
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        m = heroabilities if u.path == "/api/heroabilities" else areaeffects
        return self._json(m.overview(self.registry.get(name)))

    @get("/api/factionsites")
    def _get_factionsites(self, u, q):
        # 63. descr_lbc_db.txt and descr_offmap_models.txt, read whole
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(factionsites.overview(self.registry.get(name)))

    @post("/api/radar/apply")
    def _post_radar_apply(self, u, body):
        from .. import radar
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        camp = str(body.get("campaign") or campstrat.DEFAULT_CAMPAIGN)
        try:
            rec = radar.apply(self.registry.get(name), self.registry.map_facts(name, camp), camp)
            return self._json({"ok": True, "id": rec["id"]})
        except (campmap.MapError, OSError, ValueError) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})

    @post("/api/family/plan", "/api/family/apply", "/api/family/portrait", "/api/portraits/add")
    def _post_family_plan(self, u, body):
        # 96e3: family edits, a portrait of one's own, new portraits for a pool
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        camp, fac = str(body.get("campaign") or "imperial_campaign"), str(body.get("faction") or "")
        try:
            if u.path == "/api/family/plan":
                p = stratfamily.plan(mod, camp, fac, body.get("ops") or [])
                p.pop("text", None)
                return self._json(p)
            if u.path == "/api/family/apply":
                rec = stratfamily.apply(mod, camp, fac, body.get("ops") or [])
            elif u.path == "/api/family/portrait":
                rec = stratfamily.set_portrait(mod, camp, fac, str(body.get("name") or ""),
                                               _b64decode(body.get("b64") or ""))
            else:
                rec = stratfamily.add_to_library(mod, str(body.get("culture") or ""), str(body.get("group") or ""),
                                                 [_b64decode(x) for x in (body.get("files") or [])])
            self.registry.invalidate(name)
            return self._json({"ok": True, "id": rec["id"]})
        except (stratfamily.FamilyError, ValueError) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})

    @post("/api/factions/plan", "/api/factions/apply")
    def _post_factions_plan(self, u, body):
        return self._json(self._factions(u.path.rsplit("/", 1)[-1], body))

    @post("/api/factions/clone_plan", "/api/factions/clone_apply")
    def _post_factions_clone_plan(self, u, body):
        return self._json(
            self._faction_clone(u.path.rsplit("/", 1)[-1], body))

    @post("/api/factions/repair_plan", "/api/factions/repair_apply")
    def _post_factions_repair_plan(self, u, body):
        return self._json(
            self._faction_repair(u.path.rsplit("/", 1)[-1], body))

    @post(
        "/api/heroabilities/plan", "/api/heroabilities/apply",
        "/api/areaeffects/plan", "/api/areaeffects/apply")
    def _post_heroabilities_plan(self, u, body):
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return self._json({"error": str(e)})
        m = heroabilities if u.path.startswith("/api/hero") else areaeffects
        plan = m.plan(mod, body)
        out = {"plan": plan.payload()}
        if u.path.endswith("/plan") or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return self._json(out)
        out.update(m.apply(plan))
        self.registry.invalidate(body["mod"])
        return self._json(out)

    @post("/api/factionsites/plan", "/api/factionsites/apply")
    def _post_factionsites_plan(self, u, body):
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return self._json({"error": str(e)})
        plan = factionsites.plan(mod, body)
        out = {"plan": plan.payload()}
        if u.path.endswith("/plan") or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return self._json(out)
        out.update(factionsites.apply(plan))
        self.registry.invalidate(body["mod"])
        return self._json(out)

    @get("/api/factions/armies")
    def _get_factions_armies(self, u, q):
        """The starting regiments of units a faction does not own, and its own unit for each."""
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(ownarmies.view(self.registry.get(name), (q.get("campaign") or [""])[0],
                                         (q.get("faction") or [""])[0]))

    @post("/api/factions/armies/plan", "/api/factions/armies/apply")
    def _post_factions_armies(self, u, body):
        """Those regiments changed to the faction's own units, one Undo for all of them."""
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        p = ownarmies.plan(self.registry.get(name), body)
        out = {"plan": p.payload(), "count": p.count}
        if p.errors:
            out["error"] = "; ".join(p.errors)
        elif u.path.endswith("/apply"):
            out.update(ownarmies.apply(p))
            self.registry.invalidate(name)
        return self._json(out)

    # ---- what the routes above call ----
    def _factions(self, action, body):
        """Preview or write one faction and its shown name together.

        Editing only, and the refusal is the format's: a faction slot lives in
        thirteen files at once, so one that exists only in this file is a
        mod that will not load - see :data:`factions.REFUSED`.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = factions.plan(mod, body)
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
        out.update(factions.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    def _faction_clone(self, action, body):
        """Preview or write a whole new faction slot copied from an existing one.

        The other half of :meth:`_factions`' refusal. That one will not create a
        slot because a slot lives in thirteen files; this one creates it *in* all
        thirteen - see :mod:`unittransfer.factionclone`, which also says why
        ``descr_strat.txt`` is reported rather than written.

        One transfer id covers every file and every copied picture, so undo puts
        the whole faction back out of existence in one go.
        """
        try:
            mod = self.registry.get(body["mod"])
            if isinstance(body.get("rows"), list):
                # several at once (56, M12): one plan per row, one write, one undo
                bp = factionclone.plan_many(mod, body)
                out = {"batch": bp.payload()}
                if action == "clone_plan" or not out["batch"]["ok"]:
                    if bp.errors:
                        out["error"] = "; ".join(bp.errors)
                    return out
                out.update(factionclone.apply_many(bp))
                self.registry.invalidate(body["mod"])
                return out
            if body.get("from_mod"):
                return self._faction_bring(action, mod, body)
            plan = factionclone.plan(mod, body)
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        if body.get("start_region"):
            plan.notes = [n for n in plan.notes if n != factionclone.STRAT_NOTE]
        out = {"plan": plan.payload()}
        if action == "clone_plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        if not plan.touched():
            out["error"] = "nothing to change"
            return out
        out.update(factionclone.apply(plan))
        # thirteen files and a folder of art changed: everything cached about this
        # mod is now stale, the faction roster most of all
        self.registry.invalidate(body["mod"])
        self._faction_start(body, out, plan.source)
        return out

    def _faction_bring(self, action, mod, body):
        """96f: a faction of another mod, made on a faction of this one and
        its own laid over it; its units come by transfer once the slot exists,
        each planned against the mod as the one before it left it."""
        src = self.registry.get(body["from_mod"])
        bp = factionbring.plan(mod, src, body)
        out = {"plan": bp.payload()}
        if action == "clone_plan" or not out["plan"]["ok"]:
            if out["plan"]["errors"]:
                out["error"] = "; ".join(out["plan"]["errors"])
            return out
        name = body["mod"]

        def reload():
            self.registry.invalidate(name)
            return self.registry.get(name)
        out.update(factionbring.apply(bp, reload))
        self.registry.invalidate(name)
        self._faction_start(body, out, bp.frame)
        return out

    def _faction_repair(self, action, body):
        """Preview or write the records one faction is missing, copied out of
        another - see :mod:`unittransfer.factionaudit`.

        The clone's handler over the clone's plan and the clone's write, pointed
        at a slot that already exists, so it is one backup set and one undo for
        however many files the repair touches.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = factionaudit.repair_plan(mod, body)
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "repair_plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(factionclone.apply(plan))
        self.registry.invalidate(body["mod"])
        return out
