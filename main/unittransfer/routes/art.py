"""Pictures: unit cards, building art, symbols, banners and flags."""
from __future__ import annotations

from base64 import b64decode as _b64decode
from pathlib import Path

from .. import (
    ancillaries, artbrowse, artrecolour, bannermaker, banners, cards, config, emblem,
    factions, folderimport, images, menusheets, modlogo, rome)
from ..logutil import log
from ..payloads import _cards_payload, _log_summary
from ..webstate import _NO_ART_LOGGED, _progress_sink
from .table import get, post


class ArtRoutes:
    """Pictures: unit cards, building art, symbols, banners and flags."""

    @get("/api/mod_logo")
    def _get_mod_logo(self, u, q):
        # the picture on a mod's Home card (modlogo.py); 404 where it has none
        name = (q.get("mod") or [""])[0]
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.describe(name)
        app = modlogo.MEDIEVAL if self.registry.is_base(name) else modlogo.ROME if rome.is_own(mod.root) else ""
        data = modlogo.png(mod, app)
        return self._send(200, data, "image/png", {"Cache-Control": "max-age=600"}) if data else self._err(404, "no logo")

    @get("/api/cards/audit")
    def _get_cards_audit(self, u, q):
        # Every unit card and info card in the mod, grouped by the
        # dictionary they belong to - see :mod:`unittransfer.cards`.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        job = (q.get("job") or [""])[0]
        sink = _progress_sink(job) if job else None
        if sink:
            sink(1, f"reading {name}'s files")
        log.info("CARDS  audit of %s", name)
        return self._json(cards.audit(self.registry.get(name), progress=sink))

    @get("/api/artbrowse", "/api/artbrowse/files")
    def _get_artbrowse(self, u, q):
        # 96f: every picture in the mod, kind by kind
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        if u.path.endswith("/files"):
            try:
                off, lim = int((q.get("offset") or ["0"])[0]), int((q.get("limit") or ["120"])[0])
            except ValueError:
                return self._err(400, "bad offset")
            return self._json(artbrowse.files(mod, (q.get("kind") or [""])[0],
                                              (q.get("q") or [""])[0], off, lim))
        if (q.get("refresh") or [""])[0]:
            artbrowse.forget(mod)
        return self._json(artbrowse.overview(mod))

    @get("/api/menusheets", "/api/menusheets/page")
    def _get_menusheets(self, u, q):
        # 96f: the menus' sprite sheets, page by page and culture by culture
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        if u.path.endswith("/page"):
            try:
                blob, where = menusheets.page_png(mod, (q.get("culture") or [""])[0],
                                                  (q.get("page") or [""])[0])
            except menusheets.MenuSheetError as e:
                return self._err(404, str(e))
            return self._send(200, blob, "image/png", {"X-Picture": where, "Cache-Control": "no-store"})
        return self._json(menusheets.overview(mod))

    @get("/api/battleflags")
    def _get_battleflags(self, u, q):
        # 65. descr_banners_new.xml, read whole
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(banners.overview(self.registry.get(name)))

    @get("/building_icon")
    def _get_building_icon(self, u, q):
        return self._building_icon(q)

    @get("/icon")
    def _get_icon(self, u, q):
        return self._icon(q)

    @post("/api/image/plan", "/api/image/replace", "/api/image/reveal")
    def _post_image_plan(self, u, body):
        # "Replace this picture" for any art the page shows. The body
        # carries the very URL the <img> was given, because that is the
        # only thing the page reliably knows about a picture it did not
        # resolve itself; `images.parse_url` refuses anything that is
        # not one of the two image routes, and every path it hands back
        # is resolved under the mod's own data folder.
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        van = config.get_vanilla_ui_root()
        try:
            fit, frame = bool(body.get("fit")), bool(body.get("frame"))
            if u.path == "/api/image/plan":
                return self._json(images.plan(
                    mod, body.get("url") or "", body.get("src") or "", van,
                    fit, frame))
            if u.path == "/api/image/reveal":
                spot = images.reveal_target(mod, body.get("url") or "", van)
                if spot["ok"]:
                    from ..folder_dialog import reveal
                    spot["ok"] = reveal(spot["path"])
                    if not spot["ok"]:
                        spot["error"] = "that folder could not be opened"
                return self._json(spot)
            out = images.apply(
                mod, body.get("url") or "", body.get("src") or "", van,
                fit, frame)
        except ValueError as exc:
            return self._json({"ok": False, "error": str(exc)})
        self.registry.invalidate(name)  # the art on disk changed under us
        return self._json(out)

    @post("/api/emblem/plan", "/api/emblem/apply")
    def _post_emblem_plan(self, u, body):
        # 96e6: a faction's whole emblem set from one picture
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            raw = _b64decode(body.get("b64") or "")
            if u.path.endswith("/plan"):
                return self._json(emblem.plan(mod, str(body.get("faction") or ""), raw))
            rec = emblem.apply(mod, str(body.get("faction") or ""), raw, body.get("only"))
            return self._json({"ok": True, "id": rec["id"]})
        except (emblem.EmblemError, ValueError) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})

    @post("/api/menusheets/replace")
    def _post_menusheets_replace(self, u, body):
        # 96f: a picture painted into one sprite's box on one culture's page
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            rec = menusheets.replace(mod, str(body.get("sheet") or ""), str(body.get("culture") or ""),
                                     str(body.get("name") or ""), _b64decode(body.get("b64") or ""),
                                     str(body.get("fit") or "stretch"))
            return self._json({"ok": True, "id": rec["id"]})
        except (menusheets.MenuSheetError, ValueError) as e:
            return self._json({"error": str(e)})

    @post("/api/bannermaker/plan", "/api/bannermaker/apply")
    def _post_bannermaker_plan(self, u, body):
        # 96e6: a faction's battle banners painted new
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path.endswith("/plan"):
                return self._json(bannermaker.plan(mod, body))
            rec = bannermaker.apply(mod, body)
            return self._json({"ok": True, "id": rec["id"]})
        except (bannermaker.BannerError, OSError) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})

    @post("/api/artrecolour/plan", "/api/artrecolour/apply", "/api/artrecolour/sample")
    def _post_artrecolour_plan(self, u, body):
        # 96e6: a faction's pictures moved from one pair of colours to another
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path.endswith("/plan"):
                return self._json(artrecolour.plan(mod, body))
            if u.path.endswith("/sample"):
                # 96f: one picture again with its touch-ups (an area clicked)
                return self._json(artrecolour.sample(mod, body))
            rec = artrecolour.apply(mod, body)
            self.registry.invalidate(name)
            return self._json({"ok": True, "id": rec["id"], "changed": rec["changed"],
                               "own": rec["own"], "skipped": rec["skipped"]})
        except (artrecolour.RecolourError, OSError) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})

    @post("/api/cards/plan")
    def _post_cards_plan(self, u, body):
        mod = self.registry.get(body["mod"])
        return self._json(_cards_payload(cards.plan_cleanup(
            mod, cards.cleanup_request_from_dict(body))))

    @post("/api/cards/apply")
    def _post_cards_apply(self, u, body):
        return self._json(self._cards_cleanup(body))

    @post("/api/battleflags/plan", "/api/battleflags/apply")
    def _post_battleflags_plan(self, u, body):
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return self._json({"error": str(e)})
        plan = banners.plan(mod, body)
        out = {"plan": plan.payload()}
        if u.path.endswith("/plan") or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return self._json(out)
        out.update(banners.apply(plan))
        self.registry.invalidate(body["mod"])
        return self._json(out)

    # ---- what the routes above call ----
    def _cards_cleanup(self, body):
        sink = _progress_sink(body.get("job") or "")
        if sink:
            sink(1, "working out what moves")
        mod = self.registry.get(body["mod"])
        plan = cards.plan_cleanup(mod, cards.cleanup_request_from_dict(body))
        log.info("CARDS  cleanup %s -> %s (%d removed, %d consolidated, %d files)",
                 mod.name, plan.target, plan.removed, plan.consolidated,
                 len(plan.deletes))
        rec = cards.apply_cleanup(plan, progress=sink)
        self.registry.invalidate(body["mod"])
        _log_summary(plan.summary())
        return {"record": rec, "plan": _cards_payload(plan)}

    #: Native sizes of M2TW building art - the small browser icon and the big
    #: "constructed" picture. Used only for the placeholder, so a missing icon
    #: occupies exactly the space the real one would.
    BUILDING_ICON_SIZE = {"small": (78, 62), "large": (300, 245)}

    def _building_icon(self, q):
        """Serve one building icon as PNG, or a placeholder if there is none.

        Never 500s, for the same reason as :meth:`_icon`: a failed response
        paints a broken-image glyph across the grid. The ``X-Icon-Source``
        header says where the art came from (``mod`` / ``vanilla`` /
        ``placeholder``) so the UI can badge borrowed art.
        """
        kind = (q.get("kind") or ["small"])[0]
        source = "placeholder"
        data = None
        try:
            name = (q.get("mod") or [None])[0]
            culture = (q.get("culture") or [""])[0]
            level = (q.get("level") or [""])[0]
            if name and culture and level and name in self.registry.names():
                mod = self.registry.get(name)
                src, source = mod.find_building_icon(
                    culture, level, kind, config.get_vanilla_ui_root(),
                    # `any=1`: the caller is not showing a culture, so a level
                    # only one of them draws is still that level's art
                    (q.get("any") or [""])[0] == "1")
                if src is not None:
                    data = self.registry.icons.png_bytes(src)
                else:
                    source = "placeholder"
        except Exception:
            log.debug("building icon failed", exc_info=True)
            data = None
        try:
            if data is None:
                w, h = self.BUILDING_ICON_SIZE.get(kind, self.BUILDING_ICON_SIZE["small"])
                data = self.registry.icons.placeholder_png(w, h)
            self._send(200, data, "image/png", {"X-Icon-Source": source})
        except Exception:
            pass

    def _icon(self, q):
        # Icons must NEVER 500: a failed response paints a broken-image glyph in
        # the grid. On any trouble, fall back to a blank PNG with 200 instead.
        try:
            name = (q.get("mod") or [None])[0]
            utype = (q.get("type") or [None])[0]
            kind = (q.get("kind") or ["card"])[0]
            src = None
            if kind == "ancillary" and name and name in self.registry.names():
                # An ancillary names a file under data/ui/ancillaries rather than
                # a unit, so it is looked up by image name; a mod that keeps a
                # stock picture without shipping it falls through to vanilla's.
                src = ancillaries.image_path(self.registry.get(name),
                                             (q.get("image") or [""])[0])
                self._send(200, self.registry.icons.png_bytes(src), "image/png")
                return
            if kind == "folder":
                # a picture in a folder the Models Editor opened, offered as a card
                src = folderimport.picture_path((q.get("root") or [""])[0], (q.get("rel") or [""])[0])
                self._send(200, self.registry.icons.png_bytes(src), "image/png")
                return
            if kind in ("faction", "modfile") and name and name in self.registry.names():
                # A picture the page already knows the path of: a faction symbol
                # (named by convention, not by any field) or one of a unit's card
                # variants. `picture_path` is what keeps `rel` inside data/.
                src = factions.picture_path(self.registry.get(name),
                                            (q.get("rel") or [""])[0])
                self._send(200, self.registry.icons.png_bytes(src), "image/png")
                return
            if name and utype and name in self.registry.names():
                m = self.registry.get(name)
                unit = m.edu.by_type().get(utype)
                if unit is not None:
                    src = m.find_unit_info(unit) if kind == "info" else \
                        m.find_unit_card(unit, (q.get("fac") or [""])[0])
                    if src is None:
                        # Said here rather than in the icon cache, which only ever
                        # sees a path: a blank card is normal (the mod ships no art
                        # and the game falls back to its own), and the log has to
                        # tell that apart from a conversion that failed.
                        # Once per unit and kind: the grid asks again on every
                        # view, and the answer does not change.
                        seen = (name, utype, kind)
                        if seen not in _NO_ART_LOGGED:
                            _NO_ART_LOGGED.add(seen)
                            log.debug("ICON   %s has no %s art in %s", utype, kind, name)
                    # 96f: whose picture this is, for the hover card - the path
                    # under the mod's data/, `game` for one the game's own data
                    # supplies, or nothing when there is none
                    where = ""
                    if src is not None:
                        try:
                            where = Path(src).resolve().relative_to(Path(m.data).resolve()).as_posix()
                        except (ValueError, OSError):
                            where = "game"
                    return self._send(200, self.registry.icons.png_bytes(src), "image/png",
                                      {"X-Picture": where})
            self._send(200, self.registry.icons.png_bytes(src), "image/png")
        except ConnectionError:
            # the page dropped the request (scrolled past, switched screen):
            # nobody is left to answer, and it is not a fault
            log.debug("ICON   %s: the page closed the connection", self.path)
        except Exception:
            # still a blank card on screen, but no longer a silent one
            log.debug("ICON   %s failed", self.path, exc_info=True)
            try:
                self._send(200, self.registry.icons.png_bytes(None), "image/png")
            except Exception:
                pass
