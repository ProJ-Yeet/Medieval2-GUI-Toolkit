"""The campaign map: view, paint, generate, OpenStreetMap, strat models."""
from __future__ import annotations

import io
from pathlib import Path

from .. import (
    animview, campaint, campfiles, campmap, campstrat, cas, charmodels, climatenew,
    factions, hordestart, i18n as _i18n, manytowns, mapbundle, mapcheck, mapdraw, mapfe,
    mapgen, maphelpers, mapnew, mapquery, mapresize, mapterrain, mercpools, mesh,
    namekeys, osmmap, osmsites, rebelpools, regiondel, spawns, stratcamp,
    stratchar, stratedit, stratmap, stratobj, stratscene, winconds)
from ..logutil import log
from ..mod import ModDataError
from ..payloads import _log_summary, _strat_payload
from ..webstate import _progress_sink, _stat_sig
from .table import get, post


class MapsRoutes:
    """The campaign map: view, paint, generate, OpenStreetMap, strat models."""

    @get("/api/stratmap/entries", "/api/stratmap/entry", "/api/stratmap/audit")
    def _get_stratmap_entries(self, u, q):
        # The strat-map half of the same job: descr_model_strat.txt and
        # data/models_strat, rather than the modeldb and unit_models.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        job = (q.get("job") or [""])[0]
        sink = _progress_sink(job) if job else None
        if sink:
            sink(1, f"reading {name}'s files")
        mod = self.registry.get(name)
        if u.path == "/api/stratmap/entries":
            return self._json(stratmap.overview(mod, progress=sink))
        if u.path == "/api/stratmap/entry":
            out = stratmap.entry_detail(mod, (q.get("name") or [""])[0])
            if not out.get("error"):
                # 69: which character blocks draw it, each one a link
                out["characters"] = charmodels.strat_characters(mod, out["name"])
            return self._json(out)
        log.info("STRAT  audit of %s", name)
        return self._json(stratmap.audit(mod, progress=sink))

    @get("/api/mapdraw", "/api/mapdraw/png")
    def _get_mapdraw(self, u, q):
        # 96f: a faction's select-screen map drawn from the campaign map
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        camp = (q.get("campaign") or [campstrat.DEFAULT_CAMPAIGN])[0]
        fac = (q.get("faction") or [""])[0]
        try:
            if u.path.endswith("/png"):
                img = mapdraw.draw(mod, camp, fac, (q.get("colour") or [""])[0])
                return self._send(200, mapdraw.png(img), "image/png")
            out = mapdraw.view(mod, camp, fac)
            out["write_rel"] = mapdraw.rel_for(camp, fac) if fac else ""
            out["write_exists"] = bool(fac) and (Path(mod.data) / out["write_rel"]).is_file()
            out["campaigns"] = campstrat.campaigns(mod)
            return self._json(out)
        except (mapfe.FeError, campmap.MapError, OSError, ValueError) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})

    @get("/api/map/models", "/api/map/model", "/api/map/model/geometry", "/api/map/model/anims")
    def _get_map_models(self, u, q):
        # 16k, and ahead of _map_route on purpose: a strat model is a
        # file in the mod, not a layer of a map, and a mod that ships
        # models and no map of its own should still preview them.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._strat_model_route(u.path, name, q)

    @get("/api/map/strat_scene")
    def _get_map_strat_scene(self, u, q):
        # 97d: which strat model stands for each character, settlement,
        # fort and watchtower, for the 3D campaign map. No mesh is read
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(stratscene.scene(self.registry.get(name)))

    @get("/api/osm", "/api/osm/search", "/api/osm/chunks")
    def _get_osm(self, u, q):
        return self._json(self._osm_get(u.path, q))

    @get("/api/osm/world")
    def _get_osm_world(self, u, q):
        # 87a. The world picker's search: anywhere, no mod, no box
        try:
            return self._json({"results": osmmap.search_world(
                (q.get("q") or [""])[0])})
        except (OSError, ValueError) as e:
            return self._json({"error": str(e)})

    @get(prefix="/api/osm/tile/")
    def _get_osm_tile(self, u, q):
        return self._osm_tile(u.path, q)

    @get("/api/osm/bundle")
    def _get_osm_bundle(self, u, q):
        return self._osm_bundle(q)

    @get("/api/osm/picture")
    def _get_osm_picture(self, u, q):
        return self._osm_picture(q)

    @get("/api/mapgen")
    def _get_mapgen(self, u, q):
        # 27. Ahead of the /api/map prefix, like /api/mapnew
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(mapgen.view(self.registry.describe(name)))

    @get("/api/mapnew")
    def _get_mapnew(self, u, q):
        # 26b. Ahead of the /api/map prefix, which it also starts with
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(mapnew.view(self.registry.describe(name)))

    @get(prefix="/api/map")
    def _get_map(self, u, q):
        return self._map_route(u.path, q)

    @post("/api/mapdraw/apply")
    def _post_mapdraw_apply(self, u, body):
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            rec = mapdraw.apply(self.registry.get(name),
                                str(body.get("campaign") or campstrat.DEFAULT_CAMPAIGN),
                                str(body.get("faction") or ""), str(body.get("colour") or ""))
            return self._json({"ok": True, "id": rec["id"], "rel": rec["manifest"]})
        except (mapfe.FeError, campmap.MapError, OSError, ValueError) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})

    @post("/api/stratmap/cleanup_plan")
    def _post_stratmap_cleanup_plan(self, u, body):
        mod = self.registry.get(body["mod"])
        return self._json(_strat_payload(stratmap.plan_cleanup(
            mod, stratmap.cleanup_request_from_dict(body))))

    @post("/api/stratmap/cleanup_apply")
    def _post_stratmap_cleanup_apply(self, u, body):
        return self._json(self._strat_cleanup(body))

    @post("/api/map/plan", "/api/map/apply")
    def _post_map_plan(self, u, body):
        return self._json(self._map_write(u.path.rsplit("/", 1)[-1], body))

    @post(
        "/api/map/region_start", "/api/map/region_cancel", "/api/map/region_vocab",
        "/api/map/recolour", "/api/map/recolour_cancel", "/api/map/osm_coast",
        "/api/map/osm_boundary", "/api/map/osm_water", prefix="/api/map/paint")
    def _post_map_region_start(self, u, body):
        return self._json(self._paint(u.path.rsplit("/", 1)[-1], body))

    @post("/api/map/settlement_plan", "/api/map/settlement_apply")
    def _post_map_settlement_plan(self, u, body):
        return self._json(self._settlement(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/settlement_typical")
    def _post_map_settlement_typical(self, u, body):
        # 139: what a settlement of this kind and size starts with here
        try:
            facts = self.registry.map_facts(body["mod"], body.get("campaign") or "")
            return self._json(stratedit.typical_buildings(facts, str(body.get("region") or ""), str(body.get("kind") or "city"),
                                                          str(body.get("level") or ""), str(body.get("owner") or "")))
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return self._json({"error": str(e)})

    @post("/api/map/character_plan", "/api/map/character_apply")
    def _post_map_character_plan(self, u, body):
        return self._json(self._character(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/rebel_fill_plan", "/api/map/rebel_fill_apply")
    def _post_map_rebel_fill_plan(self, u, body):
        return self._json(self._rebel_fill(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/horde_plan", "/api/map/horde_apply")
    def _post_map_horde_plan(self, u, body):
        return self._json(self._horde(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/object_plan", "/api/map/object_apply")
    def _post_map_object_plan(self, u, body):
        return self._json(self._object(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/campaign_plan", "/api/map/campaign_apply")
    def _post_map_campaign_plan(self, u, body):
        return self._json(self._campaign(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/wins_plan", "/api/map/wins_apply")
    def _post_map_wins_plan(self, u, body):
        return self._json(self._wins(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/region_delete_plan", "/api/map/region_delete_apply")
    def _post_map_region_delete_plan(self, u, body):
        return self._json(self._region_delete(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/spawn_export")
    def _post_map_spawn_export(self, u, body):
        return self._json(self._spawn_export(body))

    @post("/api/map/rebel_plan", "/api/map/rebel_apply")
    def _post_map_rebel_plan(self, u, body):
        return self._json(self._rebels(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/climate_plan", "/api/map/climate_apply")
    def _post_map_climate_plan(self, u, body):
        return self._json(self._climate(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/osm/box", "/api/osm/coast", "/api/osm/water")
    def _post_osm_box(self, u, body):
        return self._json(self._osm_post(u.path.rsplit("/", 1)[-1], body))

    @post("/api/osm/historic")
    def _post_osm_historic(self, u, body):
        return self._json(self._osm_historic(body))

    @post("/api/osm/refetch")
    def _post_osm_refetch(self, u, body):
        try:
            return self._json(osmmap.refetch(body.get("kind"), body.get("key"),
                                             body.get("n")))
        except (OSError, ValueError) as e:
            return self._json({"error": str(e)})

    @post("/api/mapnew/plan", "/api/mapnew/apply")
    def _post_mapnew_plan(self, u, body):
        return self._json(self._mapnew(u.path.rsplit("/", 1)[-1], body))

    @post("/api/map/query", "/api/map/export")
    def _post_map_query(self, u, body):
        return self._json(self._mapquery(
            u.path.rsplit("/", 1)[-1], body))

    @post("/api/map/fe_view", "/api/map/fe_export")
    def _post_map_fe_view(self, u, body):
        return self._json(self._mapfe(
            u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/baseline", "/api/map/fix_plan", "/api/map/fix_apply")
    def _post_map_baseline(self, u, body):
        return self._json(self._mapcheck(u.path.rsplit("/", 1)[-1], body))

    @post("/api/map/resize_plan", "/api/map/resize_apply")
    def _post_map_resize_plan(self, u, body):
        return self._json(self._mapresize(u.path.rsplit("_", 1)[-1], body))

    @post("/api/map/gen_area")
    def _post_map_gen_area(self, u, body):
        # the land no region claims, for the generators' rectangle
        try:
            cm = self.registry.map_for(body["mod"], body.get("campaign") or "")
            return self._json(mapgen.unclaimed_rect(cm))
        except (KeyError, campmap.MapError, OSError) as e:
            return self._json({"error": str(e)})

    @post("/api/map/gen_plan", "/api/map/gen_apply")
    def _post_map_gen_plan(self, u, body):
        return self._json(self._mapgen(u.path.rsplit("_", 1)[-1], body))

    # ---- what the routes above call ----
    def _map_write(self, action, body):
        """Preview or write one region of ``descr_regions.txt``.

        The minor-files handler with a different plan in it, and one thing of
        its own: the mod is reached through :meth:`Registry.describe` rather
        than :meth:`get`, for the same reason the map is read that way - a mod
        that ships a map and no roster still has a map to edit.

        A save deletes ``map.rwm``, which is why the answer says so: the game
        reads the compiled binary in preference to the text files, and a mod
        whose regions changed under a stale one loads the old map and shows
        none of the edit.

        The map is :meth:`Registry.map_for`'s, which is 22c's rule and the same
        object :meth:`_region_delete` has always used. This handler did not ask
        for it: it edited the base ``descr_regions.txt`` whatever campaign was
        on the screen, so on Reforged's Fellowship - the one installed campaign
        shipping its own copy, and one that differs from the base in eleven
        records - a save wrote a file that campaign does not read and the
        screen went on showing the old value.
        """
        try:
            mod = self.registry.describe(body["mod"])
            cm = self.registry.map_for(body["mod"], body.get("campaign") or "")
            plan = campmap.plan_region(mod, body, cm)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(campmap.apply_region(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    def _region_delete(self, action, body):
        """Preview or write the delete of one province.

        The map is :meth:`Registry.map_for`'s, which is 22c's rule: a campaign
        that ships its own ``map_regions.tga`` is judged on that one and a
        delete off it reaches that campaign alone.
        :func:`unittransfer.regiondel.campaigns_reading` is what works out which
        those are, from the same object.

        An apply invalidates the mod, because the layer, the record and up to a
        dozen campaign files have all just changed under it.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            camp = body.get("campaign") or ""
            cm = self.registry.map_for(name, camp)
            plan = regiondel.plan(mod, cm, camp, body)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(regiondel.apply(plan))
        except (ValueError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        campaint.drop(name)                  # its map object is now the old one
        self.registry.invalidate(name)       # the files changed on disk
        return out

    def _spawn_export(self, body):
        """Write the spawn list as CSV and say where it went (37a).

        **The one write this phase makes, and it is not to the mod.** The file
        goes into the cache folder beside the query exports; the campaign script
        is read and never touched, which is 19b's refusal kept exactly as it
        was.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            camp = body.get("campaign") or ""
            try:
                cm = self.registry.map_for(name, camp)
            except (campmap.MapError, ModDataError, OSError):
                cm = None
            return spawns.export(mod, cm, camp)
        except (KeyError, ModDataError, OSError, ValueError) as e:
            return {"error": str(e)}

    def _rebels(self, action, body):
        """Preview or write a bulk rebel-faction assignment (35).

        The map is :meth:`Registry.map_for`'s, which decides WHICH
        ``descr_regions.txt`` this edits - the campaign's own copy where it
        ships one. That is 22c's rule, and this phase is where the region save
        beside it was corrected to follow the same one.

        A map that will not read is not a refusal, the same ruling the climate
        handler makes: the plan is a join over two text files and the layers
        decide nothing in it.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            try:
                cm = self.registry.map_for(name, body.get("campaign") or "")
            except (campmap.MapError, ModDataError, OSError):
                cm = None
            plan = rebelpools.plan(mod, cm, body)
        except (KeyError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(rebelpools.apply(plan))
        except (ValueError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)       # descr_regions.txt changed on disk
        return out

    def _climate(self, action, body):
        """Preview or write one climate across the four files that declare it.

        The map object is only ever read here - the tile counts in the plan are
        a census of ``map_climates.tga`` - and nothing writes a pixel, so unlike
        the delete above there is no :func:`unittransfer.campaint.drop`. What
        does change under the registry is the vocabulary every layer legend and
        every probe names a climate colour out of, which is what the invalidate
        is for.

        A map that will not read is not a refusal: the plan is worked out
        without it and the two tile counts stay at zero. That is 30's ruling -
        a mod whose layers this cannot decode is still a mod whose text files
        can be edited - and it is why ``cm`` is passed rather than required.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            camp = body.get("campaign") or ""
            try:
                cm = self.registry.map_for(name, camp)
            except (campmap.MapError, ModDataError, OSError):
                cm = None
            plan = climatenew.plan(mod, cm, body)
        except (KeyError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(climatenew.apply(plan))
        except (ValueError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)       # the climate vocabulary moved
        return out

    def _osm_map(self, name):
        if name not in self.registry.names():
            raise KeyError(_i18n.msg("eng.server.unknown_mod", "unknown mod"))
        return self.registry.campaign_map(name)

    def _osm_get(self, path, q):
        """The panel's state, or a place search. Only the search sends anything,
        and only when the switch is on."""
        name = (q.get("mod") or [""])[0]
        try:
            cm = self._osm_map(name)
            box, where = osmmap.box_for(cm)
            if path == "/api/osm/search":
                if box is None:
                    return {"error": _i18n.msg("eng.server.give_the_map_its_real_world", "give the map its real-world box first")}
                proj = osmmap.Projection(box, cm.terrain.width, cm.terrain.height)
                return {"results": osmmap.search(box, proj, (q.get("q") or [""])[0])}
            if path == "/api/osm/chunks":
                # 87g: read off disk only; nothing is sent
                return {"fetches": osmmap.fetches_for(box) if box else []}
        except (KeyError, campmap.MapError, ModDataError, OSError, ValueError) as e:
            return {"error": str(e)}
        s = osmmap.settings()
        w, h = cm.terrain.width, cm.terrain.height
        return {"mod": name, "settings": s, "width": w, "height": h,
                "historic_tags": osmsites.tags_payload(),
                "box": box.payload() if box else None, "box_from": where,
                "key": osmmap.map_key(cm), "shape": self._osm_shape(box, w, h),
                "file": osmmap.bbox_text(box, w, h) if box else ""}

    @staticmethod
    def _osm_shape(box, w, h):
        """87a: how far the box stretches this map, and how big a tile is."""
        if box is None:
            return None
        ew, ns = osmmap.Projection(box, w, h).km_per_tile()
        return {"stretch": osmmap.stretch(box, w, h), "km": [ew, ns]}

    def _osm_tile(self, path, q=None):
        """``/api/osm/tile/Z/X/Y`` (the standard style) or, 87b,
        ``/api/osm/tile/STYLE/Z/X/Y`` with ``?year=`` for the historical map."""
        try:
            parts = path[len("/api/osm/tile/"):].strip("/").split("/")
            style = parts.pop(0) if len(parts) == 4 else "osm"
            z, x, y = (int(v) for v in parts)
            year = ((q or {}).get("year") or [None])[0]
            raw = osmmap.tile(z, x, y, style, year)
        except osmmap.OsmOff as e:
            return self._err(403, str(e))
        except (ValueError, OSError) as e:
            return self._err(404, str(e))
        return self._send(200, raw, "image/png")

    def _osm_picture(self, q):
        """87b: the box's real world as a PNG or an SVG in the map's own frame,
        to keep beside the map. Sends tiles' worth of requests, so it is under
        the switch like the backdrop."""
        name = (q.get("mod") or [""])[0]
        style = (q.get("style") or ["osm"])[0]
        fmt = (q.get("format") or ["png"])[0]
        try:
            cm = self._osm_map(name)
            box, _ = osmmap.box_for(cm)
            if box is None:
                return self._err(400, "give the map its real-world box first")
            w, h = cm.terrain.width, cm.terrain.height
            img = osmmap.picture(box, w, h, style, (q.get("year") or [None])[0],
                                 int((q.get("width") or ["2048"])[0]))
        except osmmap.OsmOff as e:
            return self._err(403, str(e))
        except (KeyError, campmap.MapError, ModDataError, OSError, ValueError) as e:
            return self._err(400, str(e))
        stem = f"reference_{style}_{w}x{h}"
        if fmt == "svg":
            body = osmmap.picture_svg(img, box, w, h, style).encode("utf-8")
            return self._send(200, body, "image/svg+xml",
                              {"Content-Disposition": f'attachment; filename="{stem}.svg"'})
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        return self._send(200, buf.getvalue(), "image/png",
                          {"Content-Disposition": f'attachment; filename="{stem}.png"'})

    def _osm_bundle(self, q):
        """87h: the map bundle. Sends nothing unless a reference picture is
        asked for, and that only under the switch."""
        name = (q.get("mod") or [""])[0]
        pic = (q.get("picture") or [""])[0] or None
        try:
            cm = self._osm_map(name)
            got = mapbundle.build(cm, pic, (q.get("year") or [None])[0],
                                  int((q.get("width") or ["2048"])[0]))
        except osmmap.OsmOff as e:
            return self._err(403, str(e))
        except (KeyError, campmap.MapError, ModDataError, OSError, ValueError) as e:
            return self._err(400, str(e))
        notes = "; ".join(got["notes"]).encode("ascii", "replace").decode("ascii")
        return self._send(200, got["data"], "application/zip",
                          {"Content-Disposition": f'attachment; filename="{got["name"]}"',
                           "X-Bundle-Files": str(len(got["files"])),
                           "X-Bundle-Notes": notes})

    def _osm_post(self, action, body):
        name = str(body.get("mod") or "")
        try:
            cm = self._osm_map(name)
            if action == "box":
                if body.get("clear"):
                    osmmap.keep_box(cm, None)
                else:
                    src = body.get("text") if body.get("text") else body.get("box")
                    b = osmmap.parse_bbox(src or {})
                    if body.get("fit") in ("width", "height"):
                        # 87a: given the map's own shape, so nothing stretches
                        b = osmmap.fit(b, cm.terrain.width, cm.terrain.height,
                                       body["fit"])
                    osmmap.keep_box(cm, b)
                box, where = osmmap.box_for(cm)
                w, h = cm.terrain.width, cm.terrain.height
                return {"box": box.payload() if box else None, "box_from": where,
                        "shape": self._osm_shape(box, w, h),
                        "file": osmmap.bbox_text(box, w, h) if box else ""}
            box, _ = osmmap.box_for(cm)
            if box is None:
                return {"error": _i18n.msg("eng.server.give_the_map_its_real_world", "give the map its real-world box first")}
            report = _progress_sink(str(body.get("job") or ""))
            proj = osmmap.Projection(box, cm.terrain.width, cm.terrain.height)
            # the painted state: an unsaved stroke is part of the map being judged
            held = campaint.peek(name)
            sea = (held.cm if held is not None and held.cm is cm else cm).sea
            if action == "water":
                # 87c: OSM's seas, lagoons and lakes over the map; nothing written
                kinds, size = osmmap._water_args(body)
                return {"water": osmmap.water_tiles(osmmap.water(box, kinds, report),
                                                    proj, sea, size).payload()}
            ways = osmmap.coastline(box, report)
            return {"coast": osmmap.analyse(ways, proj, sea).payload()}
        except (KeyError, campmap.MapError, ModDataError, OSError, ValueError) as e:
            return {"error": str(e)}

    def _osm_historic(self, body):
        """87f: historic sites over a map's kept box, or over a box sent with
        no mod (the world picker, before the map exists). Nothing written."""
        report = _progress_sink(str(body.get("job") or ""))
        try:
            if body.get("mod"):
                return osmsites.for_map(self._osm_map(str(body["mod"])),
                                        body.get("tags"), report)
            return osmsites.for_box(osmmap.parse_bbox(body.get("box") or {}),
                                    body.get("tags"), report)
        except (KeyError, campmap.MapError, ModDataError, OSError, ValueError) as e:
            return {"error": str(e)}

    def _mapnew(self, action, body):
        """26b: a new campaign on a map made from nothing. A folder operation
        like :meth:`_campnew`, with the map written into the folder."""
        try:
            mod = self.registry.describe(body["mod"])
            plan = mapnew.plan(mod, body)
        except (KeyError, ModDataError, OSError, ValueError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(mapnew.apply(plan))
        except (ValueError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        out.pop("record", None)
        self.registry.invalidate(body["mod"])
        return out

    def _paint(self, action, body):
        """Every stroke, undo and save of the paint tool (16e).

        One session per mod, and it is fetched rather than created here so the
        one thing that can lose work says so: the session holds the
        :class:`~unittransfer.campmap.CampaignMap` it painted, and
        :meth:`Registry.campaign_map` hands back a different object once a file
        the map was read from changes on disk. When that happens the strokes are
        gone, and every answer from then on carries ``reset`` saying why -
        rather than a fresh session appearing silently under somebody's hand.

        A save invalidates the mod, which drops the map, which is what makes the
        next request re-read the layers this one just wrote.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            camp = body.get("campaign") or ""
            # R-20261205-7BF35F: the brush paints the map on the screen, a
            # campaign's own copy when it ships one. Undo, redo, save and
            # discard act on the map the held strokes were made on, whichever
            # campaign is open now.
            held = campaint.peek(name)
            if (held is not None and held.has_work() and action not in campaint.PAINTS
                    and getattr(held, "campaign", None) is not None):
                camp = held.campaign
            cm = self.registry.map_for(name, camp)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        refused = campaint.paints_for(mod, camp, action)
        if refused:
            return {"error": refused}
        if (held is not None and held.has_work() and action in campaint.PAINTS
                and held.cm.home != cm.home):
            return {"error": _i18n.msg(
                "eng.server.paint_strokes_on_another_map",
                "the paint tool has unsaved strokes on {files}, another map than this campaign's - save or discard them first",
                files=", ".join(held.state()["files"])), "state": held.state()}
        sess, reset = campaint.session(name, mod, cm)
        sess.campaign = camp
        try:
            if action == "paint":
                out = campaint.paint(sess, body)
            elif action == "paint_undo":
                out = campaint.undo_stroke(sess)
            elif action == "paint_redo":
                out = campaint.redo_stroke(sess)
            elif action == "paint_state":
                out = {"ok": True, "state": sess.state()}
            elif action == "paint_discard":
                campaint.drop(name)
                self.registry.invalidate(name)      # re-read, the strokes go
                # the state AFTER, like every other answer here: an empty one,
                # because that is what the next request will build
                out = {"ok": True, "discarded": True,
                       "state": campaint.PaintSession(mod, cm).state()}
            elif action == "region_start":
                out = campaint.start_region(sess, body)
            elif action == "region_cancel":
                out = campaint.cancel_region(sess)
            elif action == "region_vocab":
                out = campaint.wizard_vocab(sess)
            elif action == "recolour":
                out = campaint.recolour(sess, body)
            elif action == "recolour_cancel":
                out = campaint.cancel_recolour(sess)
            elif action == "osm_coast":
                out = osmmap.paint_coast(sess)
            elif action == "osm_boundary":
                out = osmmap.paint_boundary(sess, body)
            elif action == "osm_water":
                out = osmmap.paint_water(sess, body)
            elif action == "paint_reach":                  # 139: the map helpers
                out = maphelpers.unreachable(sess)
            elif action == "paint_give":
                out = maphelpers.give_away(sess, body)
            elif action == "paint_carve":
                out = maphelpers.carve(sess, body)
            elif action == "paint_coast":
                out = maphelpers.smooth_coast(sess, body)
            elif action in ("paint_plan", "paint_apply"):
                plan = campaint.plan_paint(sess)
                out = {"plan": plan.payload(), "state": sess.state()}
                if action == "paint_plan" or plan.errors:
                    if plan.errors:
                        out["error"] = "; ".join(plan.errors)
                else:
                    out.update(campaint.apply_paint(plan))
                    campaint.drop(name)
                    self.registry.invalidate(name)  # the files changed on disk
                    # the state in `out` was taken before the write and says
                    # there are unsaved strokes, which stopped being true a line
                    # ago - the screen reads this to decide whether to offer a
                    # save, so it has to be the state after
                    out["state"] = campaint.PaintSession(mod, cm).state()
            else:
                return {"error": _i18n.msg("eng.server.no_such_paint_action", "no such paint action {action}", action=repr(action))}
            # Marker icons must follow pending pixels as well as saved files.
            # Reuse the map's index, including its port/dock ownership rules.
            changed_layers = set(out.get("changed", {})) | set(out.get("restored", {}))
            if changed_layers & {"regions", "heights", "features"}:
                out["map_markers"] = {
                    r.name: {"settlement": list(r.settlement) if r.settlement else None,
                             "port": list(r.port) if r.port else None,
                             "dock": list(r.dock) if r.dock else None}
                    for r in sess.cm.index.regions if r.name
                }
        except (campmap.MapError, ValueError, OSError) as e:
            # osmmap.OsmError is a ValueError, so a refusal from the network
            # half lands here too, with the session state beside it
            return {"error": str(e), "state": sess.state()}
        if reset:
            out["reset"] = ("the map was re-read from disk, so the strokes that "
                            "had not been saved are gone")
        return out

    def _mapquery(self, action, body):
        """Run a set of filters over the map, or write a picture of one.

        The browser sends which filters to run and what is picked in each; it
        never sends what matched. Every rule is Python's, the same division the
        validator and the paint tool make, so there is no second copy of
        "has a port" on the far side to drift out of step with this one.

        An export writes into the cache rather than into the mod - it is
        derived data about somebody else's files - and answers with the folder,
        which the browser then reveals.
        """
        try:
            name = body["mod"]
            facts = self.registry.map_facts(name, body.get("campaign") or "")
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}

        rules = body.get("rules") or []
        match = body.get("match") or "all"
        if action == "query":
            return mapquery.run_query(facts, rules, match).payload(facts)

        what = str(body.get("what") or "")
        try:
            if what == "factions":
                out = mapquery.export_factions(facts)
            elif what == "tiles":
                # 70, T6: every tile as a row, or only the query's provinces
                out = mapquery.export_tiles(
                    facts, mapquery.run_query(facts, rules, match) if body.get("only_query") else None,
                    bool(body.get("extended")), bool(body.get("land_only")))
            elif what == "query":
                out = mapquery.export_query(
                    facts, mapquery.run_query(facts, rules, match),
                    bool(body.get("borders")),
                    str(body.get("border_position") or "edge"),
                    bool(body.get("border_every")))
            else:
                # 23b, T12: the frontiers the panel is drawing, so the file and
                # the screen are the same picture. `borders` omitted means the
                # colouring's own default, which is what every caller before
                # this one got.
                out = mapquery.export_colouring(
                    facts, str(body.get("code") or ""),
                    None if body.get("borders") is None else bool(body["borders"]),
                    str(body.get("border_position") or "edge"),
                    bool(body.get("border_every")))
        except (campmap.MapError, OSError, ValueError) as e:
            return {"error": str(e)}
        got = out.payload()
        if not got["count"]:
            got["error"] = "; ".join(f"{s['what']}: {s['why']}"
                                     for s in out.skipped) or "nothing to write"
        elif body.get("reveal") and out.folder:
            from ..folder_dialog import reveal
            got["revealed"] = bool(reveal(str(Path(out.folder)
                                              / out.files[0]["name"])))
        return got

    def _mapfe(self, action, body):
        """What ``map_FE.tga`` is, or the frame composed at its size.

        The frame arrives from the browser because it is the author's - see
        :mod:`unittransfer.mapfe` for why it cannot be derived from the picture
        - and is checked here before anything is composed. ``view`` is sent no
        frame at all and answers with the default.

        The map is :meth:`Registry.map_for`'s, so a picture traced off this
        screen is traced off the paint the screen is showing, unsaved strokes
        and all - the same rule the query and the validator follow.
        """
        try:
            name = body["mod"]
            campaign = body.get("campaign") or ""
            cm = self.registry.map_for(name, campaign)
            mod = self.registry.describe(name)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}

        if action == "view":
            try:
                return mapfe.view(mod, campaign, cm)
            except (mapfe.FeError, campmap.MapError, OSError) as e:
                return {"error": str(e)}

        f = body.get("frame") or {}
        try:
            fr = mapfe.Frame(x=float(f.get("x", 0)), y=float(f.get("y", 0)),
                             w=float(f.get("w", 0)), h=float(f.get("h", 0)))
        except (TypeError, ValueError):
            return {"error": _i18n.msg("eng.server.the_frame_is_not_four_numbers", "the frame is not four numbers")}
        size = body.get("size")
        try:
            wanted = (int(size[0]), int(size[1])) if size else None
        except (TypeError, ValueError, IndexError):
            return {"error": _i18n.msg("eng.server.the_size_is_not_two_numbers", "the size is not two numbers")}
        try:
            out = mapfe.export(mod, campaign, cm, fr,
                               body.get("layers") or [], wanted,
                               str(body.get("name") or ""))
        except (mapfe.FeError, campmap.MapError, OSError, ValueError) as e:
            return {"error": str(e)}
        got = out.payload()
        if not got["count"]:
            got["error"] = "nothing to write"
        elif body.get("reveal") and out.folder:
            from ..folder_dialog import reveal
            got["revealed"] = bool(reveal(str(Path(out.folder)
                                              / out.files[0]["name"])))
        return got

    def _settlement(self, action, body):
        """Preview or write one settlement block of ``descr_strat.txt``.

        Two objects go in and they are not interchangeable. The fact table is
        the vocabulary - which factions there are, which building levels the
        EDB declares, what ``settlement_min`` each one wants - and it is a
        cache. The file the plan splices is read from disk inside
        :func:`~unittransfer.stratedit.plan_settlement`, so a save writes over
        the file as it is now rather than over the copy this process happened
        to be holding.

        A save invalidates the mod, which drops the map and the fact table with
        it, so the next request reads the file this one just wrote.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            facts = self.registry.map_facts(name, body.get("campaign") or "")
            what = str(body.get("action") or "edit")
            if what == "delete":                  # B2, Phase 61
                plan = stratedit.plan_delete_settlement(mod, facts, body)
            elif what == "create":
                plan = stratedit.plan_create_settlement(mod, facts, body)
            elif what == "towns":                 # 96e4: many at once, garrisoned
                plan = manytowns.plan_towns(mod, facts, body)
            elif what == "copy":
                # from this mod's campaign into another mod's: the write is there
                dest = str(body.get("to_mod") or "")
                if dest not in self.registry.names() or dest == name:
                    return {"error": _i18n.msg("eng.server.is_not_another_installed_mod", "{x} is not another installed mod", x=dest or 'no mod')}
                dmod = self.registry.describe(dest)
                dfacts = self.registry.map_facts(dest, body.get("to_campaign") or "")
                plan = stratedit.plan_copy_settlement(mod, facts, dmod, dfacts, body)
                name = dest
            else:
                plan = stratedit.plan_settlement(mod, facts, body)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(stratedit.apply_settlement(plan))
        except (OSError, ValueError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)              # the file changed on disk
        return out

    def _character(self, action, body):
        """Preview or write one character block of ``descr_strat.txt``.

        The settlement handler above with a different plan in it, and the same
        division of labour: the fact table is the vocabulary and the map the
        coordinates are checked against, and the file the plan splices is read
        from disk inside
        :func:`~unittransfer.stratchar.plan_character`.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            facts = self.registry.map_facts(name, body.get("campaign") or "")
            plan = stratchar.plan_character(mod, facts, body)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(stratchar.apply_character(plan))
        except (OSError, ValueError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)              # the file changed on disk
        return out

    def _rebel_fill(self, action, body):
        """Preview or write all missing rebel settlement generals at once."""
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            facts = self.registry.map_facts(name, body.get("campaign") or "")
            plan = stratchar.plan_rebel_fill(mod, facts, body)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(stratchar.apply_rebel_fill(plan))
        except (OSError, ValueError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)
        return out

    def _horde(self, action, body):
        """Preview or write a horde start: up to three files, one Undo.

        16i's handler with 72's plan in it. The fact table is the vocabulary
        and the map the tiles are judged on; every file is read from disk
        inside :func:`~unittransfer.hordestart.plan`.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            facts = self.registry.map_facts(name, body.get("campaign") or "")
            plan = hordestart.plan(mod, facts, body)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(hordestart.apply(plan))
        except (OSError, ValueError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)              # the files changed on disk
        return out

    def _object(self, action, body):
        """Preview or write one fort, watchtower or resource line of
        ``descr_strat.txt``.

        16h's and 16i's handler with 22a's plan in it: the fact table's map is
        where the tile is judged, unless the campaign ships its own map files
        (:func:`~unittransfer.campmap.campaign_map`), and the file the plan
        splices is read from disk inside :func:`~unittransfer.stratobj.plan`.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            facts = self.registry.map_facts(name, body.get("campaign") or "")
            plan = stratobj.plan(mod, facts, body)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(stratobj.apply(plan))
        except (OSError, ValueError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)              # the file changed on disk
        return out

    def _campaign(self, action, body):
        """Preview or write the campaign header, a roster or a diplomacy row.

        The character handler above with a different plan in it, and the same
        division of labour: the fact table is the vocabulary - which factions
        this mod declares and what they are called - and the file the plan
        splices is read from disk inside
        :func:`~unittransfer.stratcamp.plan_campaign`.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            facts = self.registry.map_facts(name, body.get("campaign") or "")
            plan = stratcamp.plan_campaign(mod, facts, body)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(stratcamp.apply_campaign(plan))
        except (OSError, ValueError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)              # the file changed on disk
        return out

    def _wins(self, action, body):
        """Preview or write one faction's ``descr_win_conditions.txt`` record.

        The campaign handler above with a different file under it. The fact
        table is the vocabulary - which provinces this map declares and which
        factions this campaign runs - and the file the plan splices is read from
        disk inside :func:`~unittransfer.winconds.plan_win`.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            facts = self.registry.map_facts(name, body.get("campaign") or "")
            plan = winconds.plan_win(mod, facts, body)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(winconds.apply_win(plan))
        except (OSError, ValueError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)              # the file changed on disk
        return out

    def _mapcheck(self, action, body):
        """The baseline stamp and the campaign-map repair actions.

        The plan re-runs the rules rather than trusting the finding list the
        browser is holding, so a fix acts on the map as it is now. What the
        browser sends is which fixes to run and, optionally, which findings of
        them - never what to change. With Write it also sends the digest of
        the plan it showed, and a plan that would now write something else is
        refused.

        A fix that writes a layer invalidates the mod, which drops the map,
        which is what makes the next request read the file this one wrote. A
        paint session over the same map is dropped with it: the strokes were
        never on disk, and silently reapplying them over a fixed layer would be
        the one way a fix could make a map worse.
        """
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            campaign = body.get("campaign") or ""
            cm = self.registry.map_for(name, campaign)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        try:
            if action == "baseline":
                if body.get("action") == "clear":
                    mapcheck.clear_baseline(mod)
                    stamp = {"taken": "", "keys": []}
                else:
                    stamp = mapcheck.take_baseline(
                        mod, mapcheck.run(mod, cm, campaign, use_baseline=False))
                rep = mapcheck.run(mod, cm, campaign)
                return {"ok": True, "baseline": {"taken": stamp.get("taken", ""),
                                                 "keys": len(stamp.get("keys") or ())},
                        "report": rep.payload(cm)}
            # keys as sent: an empty list or mapping chooses nothing, which
            # is not the same as leaving keys out and choosing everything
            plan = mapcheck.plan_fix(mod, body.get("fixes") or [], cm, campaign,
                                     body.get("keys"))
            out = {"plan": plan.payload()}
            if action == "fix_plan" or plan.errors:
                if plan.errors:
                    out["error"] = "; ".join(plan.errors)
                return out
            out.update(mapcheck.apply_fix(plan, body.get("expect")))
            campaint.drop(name)
            self.registry.invalidate(name)          # the files changed on disk
            fresh = self.registry.map_for(name, campaign)
            out["report"] = mapcheck.run(mod, fresh, campaign).payload(fresh)
            return out
        except (campmap.MapError, ValueError, OSError) as e:
            return {"error": str(e)}

    def _mapresize(self, action, body):
        """Plan or write a resize. Refused over unsaved paint strokes: they are
        pixels of the old size, and neither keeping nor dropping them quietly
        is right."""
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
        except (KeyError, ModDataError, OSError) as e:
            return {"error": str(e)}
        held = campaint.peek(name)
        if held is not None and held.unsaved:
            return {"error": _i18n.msg("eng.server.paint_tool_has_unsaved_strokes", "the paint tool has unsaved strokes on {files} - save or discard them on the Paint tab first", files=", ".join(held.state()["files"]))}
        try:
            plan = mapresize.plan(mod, body)
            out = {"plan": plan.payload()}
            if action == "plan" or plan.errors:
                if plan.errors:
                    out["error"] = "; ".join(plan.errors)
                return out
            out.update(mapresize.apply(plan))
            out.pop("record", None)
            campaint.drop(name)
            self.registry.invalidate(name)          # every layer changed size
            return out
        except (campmap.MapError, ValueError, OSError) as e:
            return {"error": str(e)}

    def _mapgen(self, action, body):
        """Plan or write one generated layer onto the map this campaign reads.

        Refused over unsaved paint strokes for the reason a resize is: a layer
        written under them would be overwritten by them on the next save."""
        try:
            name = body["mod"]
            mod = self.registry.describe(name)
            campaign = body.get("campaign") or ""
            cm = self.registry.map_for(name, campaign)
        except (KeyError, campmap.MapError, ModDataError, OSError) as e:
            return {"error": str(e)}
        held = campaint.peek(name)
        if held is not None and held.unsaved:
            return {"error": _i18n.msg("eng.server.paint_tool_has_unsaved_strokes", "the paint tool has unsaved strokes on {files} - save or discard them on the Paint tab first", files=", ".join(held.state()["files"]))}
        try:
            plan = mapgen.plan(mod, cm, body)
            out = {"plan": plan.payload()}
            if action == "plan" or plan.errors:
                if plan.errors:
                    out["error"] = "; ".join(plan.errors)
                return out
            out.update(mapgen.apply(plan))
            out.pop("record", None)
            campaint.drop(name)
            self.registry.invalidate(name)
            return out
        except (campmap.MapError, ValueError, OSError) as e:
            return {"error": str(e)}

    def _strat_cleanup(self, body):
        sink = _progress_sink(body.get("job") or "")
        if sink:
            sink(1, "working out what moves")
        mod = self.registry.get(body["mod"])
        plan = stratmap.plan_cleanup(mod, stratmap.cleanup_request_from_dict(body))
        log.info("STRAT  cleanup %s -> %s (%d entries, %d files)", mod.name,
                 plan.target, len(plan.entry_deletes), len(plan.exports))
        rec = stratmap.apply_cleanup(plan, progress=sink)
        self.registry.invalidate(body["mod"])
        _log_summary(plan.summary())
        return {"record": rec, "plan": _strat_payload(plan)}

    def _strat_model_route(self, path: str, name: str, q):
        """The three things the strat preview asks for, 16k.

        ``/api/map/models`` is the picker - every ``.cas`` in the mod, grouped.
        ``/api/map/model`` is one scene's facts: its meshes, its materials and
        anything the decoder could not read. ``/api/map/model/geometry`` is the
        same scene as the binary payload Phase 15's viewer already draws, which
        is the whole reason :func:`unittransfer.cas.as_mesh` exists.

        A model that will not decode answers 400 with the decoder's sentence,
        for the reason ``/api/model/geometry`` does: that sentence is the useful
        part, and the viewer puts it on screen instead of an empty box.
        """
        mod = self.registry.get(name)
        if path == "/api/map/models":
            return self._json({"mod": name, "models": cas.list_models(mod.data)})

        rel = (q.get("rel") or [""])[0]
        # `rel` came out of the list we just served, but it is still a path from
        # a query string, so it is resolved and checked to be under data/ - the
        # rule every `rel` route in this server follows.
        src = factions.read_path(mod, rel)
        if src is None or not src.is_file():
            return self._err(404, f"{rel!r} is not a file in {name}")
        try:
            scene = cas.read_cas(src)
        except cas.CasError as exc:
            return self._err(400, str(exc))
        if path == "/api/map/model/anims":
            # 80b: a strat model's skeleton, from descr_model_strat.txt, and its actions
            return self._json(animview.cas_view(mod, rel))
        # 75: a skinned model is placed by its bones, or by a skeleton beside it
        skeleton, how = cas.pose_of(src, scene)
        if path == "/api/map/model":
            view = cas.scene_view(scene)
            if skeleton is not None:
                view["pose"] = "skeleton"
                view["notes"] = list(view["notes"]) + [how]
            for row, mat in zip(view["materials"], scene.materials):
                row["rel"] = cas.texture_rel(mod, rel, src, mat.texture)
            view["skins"] = stratscene.skins(mod, rel)
            return self._json(view)
        try:
            geometry = cas.as_mesh(scene, skeleton)
        except cas.CasError as exc:
            return self._err(400, str(exc))
        return self._send(200, mesh.geometry_payload(geometry),
                          "application/octet-stream")

    def _map_route(self, path: str, q):
        """Everything the campaign map screen reads.

        ``/api/map`` is the manifest - the tile grid, the ten layers with what
        is wrong with each, and the region table the browser picks against.
        ``/api/map/layer`` is one layer as PNG. 16d adds three more, all of
        them small and all of them on a click rather than on the pointer:
        ``/api/map/legend`` is one layer's colours named, ``/api/map/probe`` is
        one tile named by all ten layers, and ``/api/map/region`` is one
        region's record, its pixels, its neighbours and the pickers its boxes
        need.

        A mod with no map of its own answers 404 with that sentence rather than
        an empty screen, because it is the ordinary case: most mods ship units
        and let the game's own map stand.
        """
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")

        if path == "/api/map/campaigns":
            # 20b, D14. Before the map is read, deliberately: a campaign list
            # is a folder walk and a parse of each descr_strat.txt, and none of
            # it needs the ten layers. It is also the one map route that still
            # answers for a mod whose layers will not decode, which is exactly
            # when knowing the mod has two campaigns is worth something.
            return self._json(campfiles.browse(self.registry.describe(name)))

        if path == "/api/map/spawns":
            # 37a. Ahead of the map read, like the two beside it: the scan is a
            # text file and the map is only what resolves a coordinate to a
            # province, so a mod whose layers will not decode still gets its
            # list - with the province column empty, which is the honest answer.
            try:
                scm = self.registry.map_for(
                    name, (q.get("campaign") or [""])[0])
            except (campmap.MapError, ModDataError, OSError):
                scm = None
            return self._json(spawns.view(
                self.registry.describe(name), scm,
                (q.get("campaign") or [""])[0]))

        if path == "/api/map/rebels":
            # 35. Ahead of the map read for the same reason the climates are:
            # this is a join over two TEXT files and the layer is not one of
            # them. A mod whose layers will not decode still gets its reverse
            # list - the map is asked for so the campaign's own copy of
            # descr_regions.txt wins, and never required.
            try:
                rcm = self.registry.map_for(
                    name, (q.get("campaign") or [""])[0])
            except (campmap.MapError, ModDataError, OSError):
                rcm = None
            return self._json(rebelpools.view(
                self.registry.describe(name), rcm))
        if path == "/api/map/mercs":
            # 32b. Both directions of descr_mercenaries.txt with every gate
            # resolved, for one faction or for nobody. Text files only, so like
            # the rebels it needs no map read.
            try:
                return self._json(mercpools.hire_view(
                    self.registry.describe(name), (q.get("campaign") or [""])[0],
                    (q.get("faction") or [""])[0]))
            except mercpools.MercError as e:
                return self._json({"error": e.message, "pools": [], "units": []})
            except ValueError as e:
                return self._err(404, str(e))

        if path == "/api/map/climates":
            # 34. Ahead of the map read for the same reason the campaign list
            # is: a climate is declared in four TEXT files under data/ and not
            # one of them is a map layer. The layer is read for the tile counts
            # alone, so it is asked for and never required - a mod whose layers
            # will not decode still gets its twelve slots, its donors and the
            # state of its lookup, which is the whole panel bar two numbers.
            try:
                ccm = self.registry.map_for(
                    name, (q.get("campaign") or [""])[0])
            except (campmap.MapError, ModDataError, OSError):
                ccm = None
            return self._json(climatenew.view(
                self.registry.describe(name), ccm))

        # The campaign whose map is on the screen (22b's follow-up). A campaign
        # that ships its own map files is drawn, probed and checked on those; the
        # palette and the brush follow it: the brush paints the map on the screen.
        camp = (q.get("campaign") or [""])[0]
        try:
            base = self.registry.campaign_map(name)
            cm = self.registry.map_for(name, camp)
        except campmap.MapError as exc:
            return self._err(404, str(exc))
        except (ModDataError, OSError) as exc:
            return self._err(404, f"{name}'s campaign map could not be read: {exc}")

        if path == "/api/map":
            man = campmap.view(cm, name)
            mod = self.registry.describe(name)
            # a picture the campaign ships its own copy of is drawn from it
            # even on the base map's object - DaC's front-end map - so its row
            # says which file that is
            man["layers"] = [campmap.layer_view(campmap.layer_map(
                                 mod, camp, cm, ly["code"]), ly["code"])
                             for ly in man["layers"]]
            man["campaign_map"] = campmap.home_view(mod, camp, cm)
            return self._json(man)

        if path == "/api/map/palette":
            # Everything the brush may write, in one call: eight small tables
            # and the three sea colours measured off this mod's own map. Read
            # once when the paint panel opens, like /api/map itself. The map
            # on the screen's, which is the one the brush paints.
            return self._json(campaint.palettes(cm))

        if path == "/api/map/terrain":
            # 23a, D7 and T1. Two answers off one plan: the facts, which the
            # panel and the ✓ Check panel read, and the picture, which is the
            # whole cost and is built once behind the disk cache. The key is
            # mapterrain.signature - the four layers, the two text files and
            # every texture the aerial file names - because a texture swapped
            # in the folder changes the picture and nothing else here notices.
            season = (q.get("season") or ["summer"])[0]
            mod = self.registry.describe(name)
            if (q.get("format") or [""])[0] != "png":
                return self._json(mapterrain.view(mod, cm, camp, season))
            try:
                p = mapterrain.plan(mod, cm, camp, season)
            except (mapterrain.TerrainError, campmap.MapError, OSError) as exc:
                return self._err(404, str(exc))
            # 30: which colour goes under a gap. It has to be in the token or
            # two colours share one cached picture and you get whichever was
            # asked for first - the whole reason the choice is baked in Python
            # rather than being a CSS rule over the <img>.
            gap = (q.get("gap") or [mapterrain.GAP_DEFAULT])[0]
            if gap not in mapterrain.GAP_FILLS:
                gap = mapterrain.GAP_DEFAULT
            # the plan's own key, so the picture served is of the pixels the
            # facts beside it were measured on - an unsaved stroke included
            token = f"mapterrain|{p.key}|gap|{gap}"
            try:
                data = self.registry.icons.cached_png(
                    token, lambda: mapterrain.png(mod, p, mapterrain.SCALE, gap))
            except Exception as exc:
                # Said out loud, like a layer that will not decode: a blank
                # backdrop reads as a map with no terrain on it, which is the
                # one thing this picture exists to disprove.
                log.debug("terrain composite failed", exc_info=True)
                return self._err(500, f"the terrain composite could not be "
                                      f"built: {exc}")
            return self._send(200, data, "image/png",
                              {"X-Map-Scale": str(mapterrain.SCALE),
                               "X-Map-Season": season,
                               "X-Map-Gap": gap})

        if path == "/api/map/legend":
            code = (q.get("code") or [""])[0]
            if code not in campmap.LAYER_BY_CODE:
                return self._err(404, f"no such layer {code!r}")
            try:
                return self._json(campmap.layer_legend(cm, code))
            except campmap.MapError as exc:
                return self._err(400, str(exc))

        if path == "/api/map/probe":
            # One tile, named by every layer at once. It is a click rather than
            # a hover - the browser answers the hover itself off the region
            # layer it already has - so one small request per pick is the right
            # trade for having the vocabularies stay on this side.
            try:
                x = int((q.get("x") or ["-1"])[0])
                y = int((q.get("y") or ["-1"])[0])
            except ValueError:
                return self._err(400, "x and y must be whole numbers")
            out = cm.probe_pixel(x, y)
            if not out:
                return self._err(404, f"{x},{y} is off the {cm.terrain.width}x"
                                      f"{cm.terrain.height} tile grid")
            return self._json(out)

        if path == "/api/map/region":
            try:
                out = campmap.region_detail(cm, (q.get("name") or [""])[0])
            except campmap.MapError as exc:
                return self._err(404, str(exc))
            # 18a, G3. The mercenary pool is a campaign fact and the record is
            # not, so it rides along rather than going into campmap.py: the
            # region panel is one screen and this is one more picker on it. A
            # campaign with no descr_mercenaries.txt comes back `have:false`
            # with the reason, which is what the picker shows instead of itself.
            camp = (q.get("campaign") or [""])[0] or campstrat.DEFAULT_CAMPAIGN
            out["campaign"] = camp
            out["mercenaries"] = campfiles.mercs_view(cm.mod, camp, out["name"])
            # 19a, D4. The two words the player reads for this province, out of
            # the file campmap has parsed since 16f and never written. It rides
            # along for the same reason the pool above does - one more thing the
            # panel shows about this region - and saves on its own, because it
            # is one more file.
            try:
                out["names"] = namekeys.region_names(cm.mod, out["name"])
            except namekeys.NameKeyError as exc:
                out["names"] = {"have": False, "problem": str(exc), "rows": []}
            # 33, G2. Which music this province plays. It rides along for the
            # third time and for the third time saves on its own - and unlike
            # the two above it is a fact about the MAP rather than about one
            # campaign, so no campaign is passed.
            out["music"] = mapquery.music_view(cm.mod, out["name"])
            return self._json(out)

        if path == "/api/map/region_delete":
            # 24, G1. What the delete panel asks before anything is chosen: who
            # can inherit the land, what stands on it, and which campaigns this
            # map belongs to. The plan is what says exactly what would be
            # written, and it costs a whole-mod scan; this is the question that
            # has to be askable in a click.
            return self._json(regiondel.view(
                self.registry.describe(name), cm, camp,
                (q.get("name") or [""])[0]))

        if path in ("/api/map/query/vocab", "/api/map/colouring"):
            # 16g. Both go through the fact table, which is where every filter,
            # theme and information map reads from; building it is the whole
            # cost and it is cached per (mod, campaign) on the registry.
            try:
                facts = self.registry.map_facts(name, (q.get("campaign") or [""])[0])
            except (campmap.MapError, ModDataError, OSError) as exc:
                return self._err(404, str(exc))
            if path == "/api/map/query/vocab":
                return self._json(mapquery.vocab(facts))
            code = (q.get("code") or [""])[0]
            try:
                return self._json(mapquery.colouring(facts, code).payload(facts))
            except campmap.MapError as exc:
                return self._err(404, str(exc))

        if path == "/api/map/settlement":
            # 16h. Through the fact table like the query panel, because the
            # form's pickers are the same joined sentences the filters are:
            # who owns this province, what is standing in it, and which
            # export_descr_buildings.txt line each of those belongs to.
            try:
                facts = self.registry.map_facts(name, (q.get("campaign") or [""])[0])
                return self._json(stratedit.settlement_detail(
                    facts, (q.get("region") or [""])[0]))
            except (campmap.MapError, ModDataError, OSError) as exc:
                return self._err(404, str(exc))

        if path == "/api/map/settlements_check":
            # Every settlement of the campaign through the form's own checks,
            # after Mylae's validation tab; read out of the same fact table.
            try:
                facts = self.registry.map_facts(name, (q.get("campaign") or [""])[0])
                return self._json(stratedit.check_all_settlements(facts))
            except (campmap.MapError, ModDataError, OSError) as exc:
                return self._err(404, str(exc))

        if path == "/api/map/faction":
            # 16i. Through the fact table for the same reason 16h's settlement
            # form is: the parse of descr_strat.txt is already done and cached,
            # so opening a faction's people costs nothing.
            try:
                facts = self.registry.map_facts(name, (q.get("campaign") or [""])[0])
                return self._json(stratchar.faction_detail(
                    facts, (q.get("faction") or [""])[0]))
            except (campmap.MapError, ModDataError, OSError) as exc:
                return self._err(404, str(exc))

        if path == "/api/map/horde":
            # 72, D13. The fact table's parse, and a dry plan of each mode.
            try:
                facts = self.registry.map_facts(name, (q.get("campaign") or [""])[0])
                return self._json(hordestart.view(
                    self.registry.describe(name), facts,
                    (q.get("faction") or [""])[0]))
            except (campmap.MapError, ModDataError, OSError) as exc:
                return self._err(404, str(exc))

        if path == "/api/map/objects":
            # 22a. Out of the fact table's parse, like the two routes above.
            try:
                facts = self.registry.map_facts(name, (q.get("campaign") or [""])[0])
                return self._json(stratobj.view(facts))
            except (campmap.MapError, ModDataError, OSError) as exc:
                return self._err(404, str(exc))

        if path == "/api/map/markers":
            # 17d. Everything in descr_strat.txt that stands on a tile, in one
            # call, through the same fact table - 855 markers on Third Age
            # Reforged and about 110 KB of JSON, fetched when the layer is first
            # turned on and never per frame.
            try:
                facts = self.registry.map_facts(name, (q.get("campaign") or [""])[0])
                return self._json(mapquery.marker_view(facts))
            except (campmap.MapError, ModDataError, OSError) as exc:
                return self._err(404, str(exc))

        if path == "/api/map/campaign":
            # 16j. Through the fact table for the reason 16h and 16i are: the
            # parse of descr_strat.txt is already done and cached, so opening
            # the campaign's settings costs nothing.
            try:
                facts = self.registry.map_facts(name, (q.get("campaign") or [""])[0])
                return self._json(stratcamp.campaign_detail(facts))
            except (campmap.MapError, ModDataError, OSError) as exc:
                return self._err(404, str(exc))

        if path == "/api/map/wins":
            # 16j-2. Off the disk rather than out of the fact table, unlike
            # every other detail route here: `facts` carries the parsed
            # conditions but not the file's own lines, and this panel edits
            # lines.
            try:
                facts = self.registry.map_facts(name, (q.get("campaign") or [""])[0])
                return self._json(winconds.win_detail(facts))
            except (campmap.MapError, ModDataError, OSError) as exc:
                return self._err(404, str(exc))

        if path == "/api/map/check":
            # Run against `cm`, which is the object the paint session has been
            # painting, so an unsaved stroke is checked rather than the file it
            # has not been written to yet. That is the whole reason the
            # validator takes a map instead of a mod.
            mod = self.registry.describe(name)
            rep = mapcheck.run(mod, cm, camp)
            return self._json(rep.payload(cm))

        if path != "/api/map/layer":
            return self._err(404, f"no such map route {path}")

        code = (q.get("code") or [""])[0]
        fit = (q.get("fit") or ["tile"])[0]
        if code not in campmap.LAYER_BY_CODE:
            return self._err(404, f"no such layer {code!r}")
        cm = campmap.layer_map(self.registry.describe(name), camp, cm, code)
        src = cm.path(code)
        if not src.exists():
            return self._err(404, f"{name} has no {campmap.LAYER_BY_CODE[code]['file']}")
        # The mtime is in the cache key, so a layer repainted underneath us -
        # by 16e, or by the user in Photoshop - is a miss rather than a stale
        # picture that outlives the edit.
        token = f"maplayer|{src}|{_stat_sig(src)}|{fit}"
        if (q.get("format") or [""])[0] == "rgb":
            # the bytes the screen READS - see campmap.layer_rgb for why a
            # picture is not good enough for that. Not cached: it is one
            # resample of a layer the map object already holds decoded.
            try:
                w, h, data = campmap.layer_rgb(cm, code, fit)
            except campmap.MapError as exc:
                return self._err(400, str(exc))
            except Exception as exc:
                log.debug("map layer failed", exc_info=True)
                return self._err(500, f"{campmap.LAYER_BY_CODE[code]['file']} "
                                      f"could not be decoded: {exc}")
            return self._send(200, data, "application/octet-stream",
                              {"X-Map-Fit": fit, "X-Map-Layer": code,
                               "X-Map-Width": str(w), "X-Map-Height": str(h)})
        try:
            data = self.registry.icons.cached_png(
                token, lambda: campmap.layer_png(cm, code, fit))
        except campmap.MapError as exc:
            return self._err(400, str(exc))
        except Exception as exc:
            # Said out loud rather than served as a blank: a layer is the
            # picture, and a silently empty one reads as a map with nothing on
            # it. /icon's never-raise rule is for the dozens of small pictures
            # in a grid, which is a different problem.
            log.debug("map layer failed", exc_info=True)
            return self._err(500, f"{campmap.LAYER_BY_CODE[code]['file']} "
                                  f"could not be decoded: {exc}")
        return self._send(200, data, "image/png",
                          {"X-Map-Fit": fit, "X-Map-Layer": code})
