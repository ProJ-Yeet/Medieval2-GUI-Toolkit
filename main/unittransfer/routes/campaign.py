"""Campaigns: creating and importing them, events, mercenaries, settlements."""
from __future__ import annotations


from .. import (
    campdb, campevents, campfiles, campimport, campmap, campnew, campscript, campstrat,
    i18n as _i18n, mercpools, settlemech, settlemodel)
from ..mod import ModDataError
from .table import get, post


class CampaignRoutes:
    """Campaigns: creating and importing them, events, mercenaries, settlements."""

    @get("/api/campscript")
    def _get_campscript(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(campscript.view(self.registry.describe(name),
                                          (q.get("campaign") or [""])[0]))

    @get("/api/mercpools")
    def _get_mercpools(self, u, q):
        # 32a. Per campaign, like every campaign-folder file.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        camp = (q.get("campaign") or [campstrat.DEFAULT_CAMPAIGN])[0]
        try:
            return self._json(mercpools.overview(self.registry.get(name), camp))
        except (mercpools.MercError, ValueError) as e:
            return self._err(404, getattr(e, "message", str(e)))

    @get("/api/campdb")
    def _get_campdb(self, u, q):
        # 38. One small file, read whole: the page builds its form off
        # the types the file itself declares.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(campdb.overview(self.registry.get(name)))
        except campdb.CampDbError as e:
            return self._err(404, e.message)

    @get("/api/settlemech")
    def _get_settlemech(self, u, q):
        # 59. descr_settlement_mechanics.xml, read whole
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(settlemech.overview(self.registry.get(name)))
        except settlemech.SettleError as e:
            return self._err(404, e.message)

    @get("/api/campfiles/descriptions", "/api/campfiles/movies", "/api/campfiles/mercenaries")
    def _get_campfiles_descriptions(self, u, q):
        # 18a. The campaign folder's three small files. All three are
        # per campaign, so all three take `campaign` and default to the
        # one campstrat defaults to.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        camp = (q.get("campaign") or [campfiles.DEFAULT_CAMPAIGN])[0]
        what = u.path.rsplit("/", 1)[-1]
        try:
            if what == "descriptions":
                return self._json(campfiles.descr_view(mod, camp))
            if what == "movies":
                return self._json(campfiles.movies_view(mod, camp))
            return self._json(campfiles.mercs_view(
                mod, camp, (q.get("region") or [""])[0]))
        except (campfiles.CampFileError, OSError) as e:
            return self._err(404, getattr(e, "message", str(e)))

    @get("/api/campevents/events", "/api/campevents/disasters")
    def _get_campevents_events(self, u, q):
        # 18b. Events are per campaign; disasters are not - that file is
        # under world/maps/base with the layers, and one map has one set
        # of them however many campaigns are painted on it. So only the
        # first route takes `campaign`, and passing it to the other one
        # would be a lie the URL told.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path.endswith("/disasters"):
                return self._json(campevents.disasters_view(mod))
            return self._json(campevents.events_view(
                mod, (q.get("campaign") or [campevents.DEFAULT_CAMPAIGN])[0]))
        except (campevents.CampEventError, OSError) as e:
            return self._err(404, getattr(e, "message", str(e)))

    @get("/api/settlemodel", "/api/settlemodel/models")
    def _get_settlemodel(self, u, q):
        # 74. Files and one text file; no map read
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.describe(name)
        if u.path.endswith("/models"):
            return self._json({"mod": name, "models": settlemodel.sources(mod)})
        return self._json(settlemodel.view(mod))

    @get("/api/campimport")
    def _get_campimport(self, u, q):
        # 73, M7. A folder question like /api/campnew, between two mods
        name = (q.get("mod") or [None])[0]
        src = (q.get("from") or [None])[0]
        names = self.registry.names()
        if not name or name not in names or not src or src not in names:
            return self._err(404, "unknown mod")
        return self._json(campimport.view(self.registry.describe(src),
                                          self.registry.describe(name)))

    @get("/api/campnew")
    def _get_campnew(self, u, q):
        # 24, M15. A folder question, so it is ahead of _map_route and
        # outside it: making a campaign needs no map read at all, and a
        # mod whose layers will not decode can still be given one.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(campnew.view(self.registry.describe(name)))

    @post("/api/campscript/plan", "/api/campscript/apply")
    def _post_campscript_plan(self, u, body):
        return self._json(self._raw(u.path.rsplit("/", 1)[-1], body, campscript))

    @post("/api/mercpools/plan", "/api/mercpools/apply")
    def _post_mercpools_plan(self, u, body):
        return self._json(self._mercpools(u.path.rsplit("/", 1)[-1], body))

    @post("/api/settlemech/plan", "/api/settlemech/apply")
    def _post_settlemech_plan(self, u, body):
        return self._json(self._settlemech(u.path.rsplit("/", 1)[-1], body))

    @post("/api/campdb/plan", "/api/campdb/apply")
    def _post_campdb_plan(self, u, body):
        return self._json(self._campdb(u.path.rsplit("/", 1)[-1], body))

    @post("/api/campfiles/plan", "/api/campfiles/apply")
    def _post_campfiles_plan(self, u, body):
        return self._json(self._campfiles(u.path.rsplit("/", 1)[-1], body))

    @post("/api/campevents/plan", "/api/campevents/apply")
    def _post_campevents_plan(self, u, body):
        return self._json(self._campevents(u.path.rsplit("/", 1)[-1], body))

    @post("/api/settlemodel/plan", "/api/settlemodel/apply")
    def _post_settlemodel_plan(self, u, body):
        return self._json(self._settlemodel(u.path.rsplit("/", 1)[-1], body))

    @post("/api/campimport/plan", "/api/campimport/apply")
    def _post_campimport_plan(self, u, body):
        return self._json(self._campimport(
            u.path.rsplit("/", 1)[-1], body))

    @post("/api/campnew/plan", "/api/campnew/apply")
    def _post_campnew_plan(self, u, body):
        return self._json(self._campnew(
            u.path.rsplit("/", 1)[-1], body))

    # ---- what the routes above call ----
    def _mercpools(self, action, body):
        """Preview or write one edit to a campaign's descr_mercenaries.txt."""
        try:
            mod = self.registry.get(body["mod"])
            plan = mercpools.plan(mod, body)
        except (KeyError, OSError, ValueError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(mercpools.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    def _campdb(self, action, body):
        """Preview or write descr_campaign_db.xml - the guilds handler's shape."""
        try:
            mod = self.registry.get(body["mod"])
            plan = campdb.plan(mod, body)
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(campdb.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    def _settlemech(self, action, body):
        """Preview or write descr_settlement_mechanics.xml (59) - campdb's shape."""
        try:
            mod = self.registry.get(body["mod"])
            plan = settlemech.plan(mod, body)
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(settlemech.apply(plan))
        self.registry.invalidate(body["mod"])
        return out

    def _campfiles(self, action, body):
        """Preview or write one of the three: descriptions, movies, mercenaries.

        One handler over three files because a save is the same shape for all
        three - ``what`` says which - and because two of them can be edited from
        the same faction screen, where two handlers would mean two undo entries
        for one visible action.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = campfiles.plan(mod, body)
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        if not plan.text and not plan.loc_writes:
            out["error"] = "nothing to change"
            return out
        out.update(campfiles.apply(plan))
        self.registry.invalidate(body["mod"])       # the files changed on disk
        return out

    def _campevents(self, action, body):
        """Preview or write one block of descr_events or descr_disasters.

        The campfiles handler's shape over two files instead of three, and for
        the same reason: a save is the same shape for both, ``what`` says which,
        and one handler means one undo entry per visible action.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = campevents.plan(mod, body)
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        if not plan.text:
            out["error"] = "nothing to change"
            return out
        out.update(campevents.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    def _settlemodel(self, action, body):
        """Preview or write one model onto one culture line. ``from`` is another
        installed mod, or ``disk`` with the files in the body."""
        try:
            names = self.registry.names()
            name, src = str(body.get("mod") or ""), str(body.get("from") or "")
            if name not in names:
                return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
            if src != "disk" and (src not in names or src == name):
                return {"error": _i18n.msg("eng.server.pick_another_installed_mod_or_a", "pick another installed mod, or a model on disk")}
            plan = settlemodel.plan(self.registry.describe(name),
                                    None if src == "disk" else self.registry.describe(src),
                                    body)
        except (KeyError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(settlemodel.apply(plan))
        except (ValueError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)
        return out

    def _campimport(self, action, body):
        """Preview or write a campaign of ``from`` as a new campaign of ``mod``.

        Only ``mod`` is written, so only it is invalidated after an apply.
        """
        try:
            names = self.registry.names()
            name, src = str(body.get("mod") or ""), str(body.get("from") or "")
            if name not in names or src not in names:
                return {"error": _i18n.msg("eng.server.pick_two_installed_mods", "pick two installed mods")}
            plan = campimport.plan(self.registry.describe(src),
                                   self.registry.describe(name), body)
        except (KeyError, ModDataError, OSError, campmap.MapError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(campimport.apply(plan))
        except (ValueError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)
        return out

    def _campnew(self, action, body):
        """Preview or write a new campaign folder copied from an existing one.

        No map object and no fact table: this is a folder operation, and the
        campaign it copies is read off disk by name. An apply invalidates the
        mod so that every campaign list on every screen picks the new one up.
        """
        try:
            mod = self.registry.describe(body["mod"])
            plan = campnew.plan(mod, body)
        except (KeyError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(campnew.apply(plan))
        except (ValueError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(body["mod"])
        return out
