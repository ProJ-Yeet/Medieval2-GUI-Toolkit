"""Battle models: the modeldb, the 3D viewer, animations, textures, sprites."""
from __future__ import annotations

import base64

from .. import (
    animedit, animkit, animpack, animproj, animslot, animview, bmdb, casanim, charmodels, config,
    dupes, edit, engines as engines_mod, factions, folderimport, i18n as _i18n, icons,
    loosemesh, mesh, meshfolder, modelexport, modeltext, packdupes, packhouse, rome, sprites)
from ..logutil import log
from ..payloads import (
    _cleanup_payload, _edit_payload, _log_summary, _sprite_convert_payload,
    _sprite_prep_payload)
from ..webstate import (
    _CANCELLED_JOBS, _clear_cache, _progress_cancelled, _PROGRESS_LOCK, _progress_sink,
    _strings_bin_wanted)
from .table import get, post


class ModelsRoutes:
    """Battle models: the modeldb, the 3D viewer, animations, textures, sprites."""

    @get(
        "/api/bmdb/entries", "/api/bmdb/entry", "/api/bmdb/audit",
        "/api/bmdb/skeletons", "/api/bmdb/ownership", "/api/bmdb/recheck",
        "/api/bmdb/dupes")
    def _get_bmdb_entries(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        # reported before the mod is resolved: parsing its EDU is already
        # a second or two, and the page is showing a bar by then
        job = (q.get("job") or [""])[0]
        sink = _progress_sink(job) if job else None
        if sink:
            sink(1, f"reading {name}'s files")
        mod = self.registry.get(name)
        if u.path == "/api/bmdb/entries":
            return self._json(bmdb.overview(mod, progress=sink))
        if u.path == "/api/bmdb/entry":
            entry_name = (q.get("name") or [""])[0]
            out = bmdb.entry_detail(mod, entry_name)
            out["characters"] = charmodels.entry_characters(mod, entry_name)
            entry = mod.modeldb.by_name().get(entry_name.lower())
            out["character_horse"] = bool(entry and any(a.mount_type.lower() == "horse" for a in entry.animations))
            return self._json(out)
        if u.path == "/api/bmdb/skeletons":
            return self._json(bmdb.skeleton_index(mod))
        if u.path == "/api/bmdb/ownership":
            # which entries have no texture record for a faction that
            # fields a unit drawn with them (mode=units), or for every
            # faction in the roster (mode=all)
            return self._json(bmdb.ownership_audit(
                mod, (q.get("mode") or ["units"])[0], progress=sink))
        if u.path == "/api/bmdb/dupes":
            # names the file carries more than once. The game reads the
            # first block and ignores the rest, so the later ones are
            # models the mod cannot reach - see unittransfer.dupes
            log.info("BMDB   duplicate scan of %s", name)
            return self._json(dupes.audit(mod))
        if u.path == "/api/bmdb/recheck":
            # what PAST cleanups of this mod took out that today's wider
            # nets would have refused to touch - see bmdb.recheck
            log.info("BMDB   recheck of %s", name)
            return self._json(bmdb.recheck(mod, progress=sink))
        log.info("BMDB   audit of %s", name)
        return self._json(bmdb.audit(mod, progress=sink))

    @get("/api/testudo")
    def _get_testudo(self, u, q):
        from .. import testudo
        name = (q.get("mod") or [""])[0]
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(testudo.overview(self.registry.get(name)))

    @get("/api/packs/housekeeping")
    def _get_packs_housekeeping(self, u, q):
        # 85: what the mod's animation packs hold that nothing plays
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        return self._json(packhouse.report(mod.data, mod).payload())

    @get("/api/packs/duplicates", "/api/packs/duplicates/compare")
    def _get_packs_duplicates(self, u, q):
        # 101h: one path holding different animations, one animation
        # under several paths; and a path's copies side by side
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        if u.path.endswith("/compare"):
            try:
                scale = float((q.get("scale") or ["1"])[0])
            except ValueError:
                return self._err(400, "scale is not a number")
            return self._json(packdupes.compare(mod.data, (q.get("path") or [""])[0], scale))
        return self._json(packdupes.find(mod.data))

    @get("/api/sprites")
    def _get_sprites(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(sprites.overview(self.registry.get(name)))

    @get(
        "/api/model", "/api/model/geometry", "/model_texture", "/api/model/anims",
        "/api/model/anim", "/api/model/export", "/api/model/mounts",
        "/api/model/compare", "/api/model/loose", "/api/model/loose/textures",
        "/api/model/folder", "/api/model/engine", "/api/model/engine_geometry")
    def _get_model(self, u, q):
        return self._model_route(u.path, q)

    @get("/api/model/skeleton_names")
    def _get_model_skeleton_names(self, u, q):
        # 86: the skeletons another mod's pack holds, to port one
        packs, whose = animpack.packs_for(self.registry.get((q.get("mod") or [""])[0]).data)
        return self._json({"packs": whose, "names": packs.skeleton_names()
                           if packs is not None and packs.skels is not None else []})

    @get("/api/model/foot_set")
    def _get_model_foot_set(self, u, q):
        # 2026-11-25: a rider off his horse, on the foot skeleton that
        # carries his weapon (animview.foot_skeleton), as a set to play
        data = self.registry.get((q.get("mod") or [""])[0]).data
        foot = animview.foot_skeleton(data, (q.get("skel") or [""])[0])
        if not foot:
            return self._json({"set": None, "skeletons": {}})
        return self._json(dict(animview.sets_view(data, [{"mount": "none", "primary": foot, "secondary": ""}]),
                               set={"mount": "none", "primary": foot, "secondary": "", "foot": True}))

    @get("/api/model/weapon_rest/parts")
    def _get_model_weapon_rest_parts(self, u, q):
        # 128h: a model entry's parts, the bone each follows, its weapon skeletons
        from .. import weaponrest
        try:
            mod = self.registry.get((q.get("mod") or [""])[0])
            return self._json(weaponrest.parts(mod, (q.get("entry") or [""])[0]))
        except (KeyError, OSError, weaponrest.RestError, ValueError) as e:
            return self._json({"error": str(e)})

    @get("/api/model/skeleton_bones")
    def _get_model_skeleton_bones(self, u, q):
        # 128g: a skeleton's bones, for the kitbash panel's bone map
        packs, whose = animpack.packs_for(self.registry.get((q.get("mod") or [""])[0]).data)
        sk = packs.skeleton((q.get("skeleton") or [""])[0]) if packs is not None and packs.skels is not None else None
        return self._json({"bones": [b.name for b in sk.bones] if sk is not None else []})

    @get("/api/model/kit_names")
    def _get_model_kit_names(self, u, q):
        # 128g: the kits made in this mod, to add to
        return self._json({"names": animkit.kit_names(self.registry.get((q.get("mod") or [""])[0]))})

    @get("/api/model/slot_names")
    def _get_model_slot_names(self, u, q):
        # every action slot a skeleton has, named, and the presets, for the kitbash panel
        return self._json(animkit.slot_menu())

    @get("/api/anim/projects", "/api/anim/project")
    def _get_anim_projects(self, u, q):
        # 149g: the keyframe editor's keys, kept as files; every one, or one by name
        if u.path == "/api/anim/projects":
            return self._json({"projects": animproj.names()})
        try:
            return self._json({"project": animproj.load((q.get("name") or [""])[0])})
        except animproj.ProjectError as e:
            return self._json({"error": str(e)})

    @post("/api/anim/project/save", "/api/anim/project/delete")
    def _post_anim_project(self, u, body):
        name = str(body.get("name") or "")
        try:
            if u.path.endswith("/save"):
                name = animproj.save(name, body.get("project"))
            else:
                animproj.delete(name)
        except (animproj.ProjectError, OSError) as e:
            return self._json({"error": str(e)})
        return self._json({"name": name, "projects": animproj.names()})

    @post("/api/bmdb/organise_suggest", "/api/bmdb/organise_plan", "/api/bmdb/organise_apply")
    def _post_bmdb_organise_suggest(self, u, body):
        # 130h part two: battle model files put into folders, by faction or by hand
        from .. import bmdborganise
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path.endswith("_suggest"):
                return self._json(bmdborganise.suggest(mod))
            if u.path.endswith("_plan"):
                return self._json(bmdborganise.plan(mod, body.get("groups") or []))
            out = bmdborganise.apply(mod, body.get("groups") or [])
            self.registry.invalidate(name)
            return self._json(out)
        except (bmdborganise.OrganiseError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/bmdb/texture_dupes_plan", "/api/bmdb/texture_dupes_apply")
    def _post_bmdb_texture_dupes_plan(self, u, body):
        # 130h: the modeldb's byte-identical textures made one
        from .. import bmdbdedupe
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path.endswith("_plan"):
                return self._json(bmdbdedupe.plan(mod))
            out = bmdbdedupe.apply(mod, delete=body.get("delete", True) is not False)
            self.registry.invalidate(name)
            return self._json(out)
        except (ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/normals/plan", "/api/normals/apply")
    def _post_normals_plan(self, u, body):
        # 130g: an entry's normal maps made again from its colour sheets
        from .. import normalregen
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path.endswith("/plan"):
                return self._json(normalregen.plan(mod, body.get("entries") or []))
            return self._json(normalregen.apply(mod, body.get("entries") or [], body.get("setting") or {}))
        except normalregen.NormalError as e:
            return self._err(400, str(e))

    @post("/api/texconv/plan", "/api/texconv/apply")
    def _post_texconv_plan(self, u, body):
        # 130k: a folder of pictures to .texture, or .texture back
        from .. import texconv
        args = (body.get("folder") or "", body.get("to") or "",
                bool(body.get("sub")), body.get("out") or "")
        try:
            if u.path.endswith("/plan"):
                return self._json(texconv.plan(*args))
            return self._json(texconv.apply(*args, overwrite=bool(body.get("overwrite"))))
        except texconv.TexConvError as e:
            return self._err(400, str(e))

    @post("/api/modeltext/convert")
    def _post_modeltext_convert(self, u, body):
        # an M2EX mod's battle models from its .modeldb into
        # descr_model_battle.txt, and its caps line switched to it
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(modeltext.convert(self.registry.get(name)))
        except (ValueError, OSError) as e:
            return self._json({"error": str(e)})

    @post(
        "/api/model/folder/import/scan", "/api/model/folder/import/plan",
        "/api/model/folder/import/apply")
    def _post_model_folder_import_scan(self, u, body):
        # a Blender export's models into a mod (folderimport.py), one
        # edit record, so My Changes shows it and Undo takes it back
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            mod = self.registry.get(name)
            if u.path.endswith("/scan"):
                return self._json(folderimport.scan(mod, body.get("path") or "",
                                                    fresh=bool(body.get("fresh"))))
            if u.path.endswith("/plan"):
                return self._json(folderimport.payload(folderimport.plan_import(mod, body)))
            out = folderimport.apply_import(mod, body)
            self.registry.invalidate(name)
            log.info("FOLDER imported %s into %s", ", ".join(out["names"]), name)
            return self._json(out)
        except (folderimport.FolderImportError, KeyError, ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/model/folder/cards")
    def _post_model_folder_cards(self, u, body):
        try:
            return self._json({"pictures": folderimport.card_pictures(
                body.get("path") or "", [str(n) for n in body.get("names") or []])})
        except (ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/bmdb/plan")
    def _post_bmdb_plan(self, u, body):
        mod = self.registry.get(body["mod"])
        return self._json(_edit_payload(
            edit.plan_bmdb(mod, edit.bmdb_request_from_dict(body))))

    @post("/api/bmdb/apply")
    def _post_bmdb_apply(self, u, body):
        return self._json(self._bmdb_apply(body))

    @post("/api/bmdb/ownership_plan", "/api/bmdb/ownership_apply")
    def _post_bmdb_ownership_plan(self, u, body):
        return self._json(self._bmdb_ownership(
            body, apply=u.path.endswith("apply")))

    @post("/api/bmdb/dupes_plan", "/api/bmdb/dupes_apply")
    def _post_bmdb_dupes_plan(self, u, body):
        return self._json(self._bmdb_dupes(
            body, apply=u.path.endswith("apply")))

    @post("/api/bmdb/cleanup_plan")
    def _post_bmdb_cleanup_plan(self, u, body):
        mod = self.registry.get(body["mod"])
        return self._json(_cleanup_payload(bmdb.plan_cleanup(
            mod, bmdb.cleanup_request_from_dict(body))))

    @post("/api/bmdb/cleanup_apply")
    def _post_bmdb_cleanup_apply(self, u, body):
        return self._json(self._bmdb_cleanup(body))

    @post("/api/bmdb/recheck_revert")
    def _post_bmdb_recheck_revert(self, u, body):
        return self._json(self._bmdb_recheck_revert(body))

    @post("/api/convert/texture")
    def _post_convert_texture(self, u, body):
        # 57b: a local file in, the other format out - nothing touches a mod
        try:
            raw = base64.b64decode(str(body.get("data") or ""), validate=True)
            out = (modelexport.texture_to_dds(raw) if body.get("to") == "dds"
                   else modelexport.dds_to_texture(raw))
        except (ValueError, modelexport.ExportError, sprites.SpriteError) as e:
            return self._json({"error": str(e)})
        return self._json({"data": base64.b64encode(out).decode("ascii"),
                           "bytes": len(out)})

    @post("/api/model/anim/preview", "/api/model/anim/save_plan", "/api/model/anim/save_apply")
    def _post_model_anim_preview(self, u, body):
        return self._json(self._anim_edit(u.path.rsplit("/", 1)[-1], body))

    @post(
        "/api/model/anim/pack_preview", "/api/model/anim/pack_plan",
        "/api/model/anim/pack_apply", "/api/model/anim/bring_plan",
        "/api/model/anim/bring_apply", "/api/model/skeleton/port_plan",
        "/api/model/skeleton/port_apply")
    def _post_model_anim_pack_preview(self, u, body):
        # 86: an edit saved into the pack, another mod's animation put
        # in a slot, and a skeleton ported on its own
        return self._json(self._anim_pack(u.path.rsplit("/", 1)[-1], body))

    @post("/api/model/weapon_rest/plan", "/api/model/weapon_rest/apply")
    def _post_model_weapon_rest_plan(self, u, body):
        # 128h: a weapon part hidden at rest, shown where its actions bring it back
        return self._json(self._weapon_rest(u.path.rsplit("/", 1)[-1], body))

    @post("/api/model/anim/own_packs_plan", "/api/model/anim/own_packs_apply")
    def _post_model_anim_own_packs_plan(self, u, body):
        # 2026-12-14: a mod on the base game's packs given its own, so an
        # action can be edited and saved into them
        try:
            mod = self.registry.get(body["mod"])
            if u.path.endswith("_plan"):
                return self._json(animpack.own_copy_plan(mod))
            rec = animpack.apply_own_copy(mod)
        except (KeyError, animpack.PackError, OSError) as e:
            return self._json({"error": str(e)})
        self.registry.invalidate(body["mod"])
        return self._json({"ok": True, "id": rec["id"], "summary": rec["summary"]})

    @post(
        "/api/model/skeleton/kit_plan", "/api/model/skeleton/kit_preview",
        "/api/model/skeleton/kit_apply")
    def _post_model_skeleton_kit_plan(self, u, body):
        # a new skeleton kitbashed from a base, other skeletons' slots and cleared slots
        return self._json(self._anim_kit(u.path.rsplit("/", 1)[-1], body))

    @post("/api/stretch/plan", "/api/stretch/start", "/api/stretch/status", "/api/stretch/stop")
    def _post_stretch_plan(self, u, body):
        # 141: battle settlements made wider, built first, then written as one job
        from .. import settlestretch
        try:
            if u.path.endswith("/status"):
                return self._json(settlestretch.status(body.get("job") or ""))
            if u.path.endswith("/stop"):
                return self._json(settlestretch.stop(body.get("job") or ""))
            name = body.get("mod") or ""
            if name not in self.registry.names():
                return self._err(404, "unknown mod")
            mod = self.registry.get(name)
            if u.path.endswith("/plan"):
                return self._json(settlestretch.plan(mod))
            return self._json(settlestretch.start(mod, body.get("names") or [], body.get("scale") or 0,
                                                  body.get("settings") is not False))
        except (settlestretch.StretchError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/battle_settlements/view", "/api/battle_settlements/plan", "/api/battle_settlements/apply")
    def _post_battle_settlements_view(self, u, body):
        # whose towns and castles each faction fights in, and giving it another's
        from .. import settlefaction
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path.endswith("/view"):
                return self._json(settlefaction.view(mod))
            p = settlefaction.plan(mod, body.get("changes") or {}, body.get("looks") is not False)
            return self._json(settlefaction.apply(p) if u.path.endswith("/apply") else p.payload())
        except (settlefaction.LookError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/boiling_oil/plan", "/api/boiling_oil/apply")
    def _post_boiling_oil_plan(self, u, body):
        # boiling oil over the gates, for a mod that has none
        from .. import boilingoil
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            p = boilingoil.plan(self.registry.get(name), bool(body.get("auto", True)))
            if u.path.endswith("/plan"):
                return self._json(p.payload())
            out = boilingoil.apply(p)
            self.registry.invalidate(name)
            return self._json(out)
        except (boilingoil.OilError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/testudo/plan", "/api/testudo/apply", "/api/testudo/preview")
    def _post_testudo_plan(self, u, body):
        # a shield wall and a roof of shields for the units picked, one job
        from .. import testudo
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            mod = self.registry.get(name)
            opt = testudo.options_of(body)
            if u.path.endswith("/preview"):
                return self._send(200, testudo.preview_payload(mod, str(body.get("unit") or ""), opt),
                                  "application/octet-stream")
            if opt["how"] == "ex" and testudo.reads_words(mod):
                picks = body.get("picks") or {}
                p = testudo.assign(mod, picks, opt)
                if u.path.endswith("/plan"):
                    return self._json({"plan": {"ok": True, "notes": p.notes, "files": [p.display(f) for f in p.writes], "clips": 0, "bytes": 0}})
                rec = p.run("testudo", "ex", testudo.headline(mod, list(picks), "M2EX's own"))
                self.registry.invalidate(name)
                return self._json({"id": rec["id"], "summary": rec["summary"], "notes": p.notes})
            plan = testudo.plan(mod, [str(x) for x in body.get("units") or []], opt)
            out = {"plan": testudo.payload(plan)}
            if u.path.endswith("/apply"):
                out.update(animkit.apply_kit(plan))
                self.registry.invalidate(name)
            return self._json(out)
        except (testudo.TestudoError, animkit.KitError, animslot.SlotError, animpack.PackError,
                mesh.MeshError, casanim.AnimError, OSError, ValueError) as e:
            return self._err(400, str(e))

    @post("/api/testudo/explained")
    def _post_testudo_explained(self, u, body):
        # how it is done that way, with the lines and the script, to read or to do by hand
        from .. import testudo
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            steps = testudo.explained(self.registry.get(name), str(body.get("unit") or ""), testudo.options_of(body), bool(body.get("sides")))
        except (testudo.TestudoError, animkit.KitError, animslot.SlotError, animpack.PackError, mesh.MeshError, casanim.AnimError, OSError, ValueError) as e:
            return self._err(400, str(e))
        return self._json({"steps": steps})

    @post("/api/testudo/settings")
    def _post_testudo_settings(self, u, body):
        # the numbers every testudo of the mod shares, for the units that have one already
        from .. import testudo
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            mod = self.registry.get(name)
            opt = testudo.options_of(body)
            rec = testudo.settings(mod, opt).run("testudo settings", opt["how"], f"testudo settings in {mod.name}")
        except (testudo.TestudoError, OSError, ValueError) as e:
            return self._err(400, str(e))
        self.registry.invalidate(name)
        return self._json({"id": rec["id"], "summary": rec["summary"]})

    @post("/api/packs/duplicates/apply")
    def _post_packs_duplicates_apply(self, u, body):
        # 101h: the chosen copies and merged paths, one logged job
        try:
            mod = self.registry.get(body["mod"])
            rec = packdupes.apply(mod, body.get("choices") or [], body.get("merges") or [])
        except (KeyError, animpack.PackError, OSError) as e:
            return self._json({"error": str(e)})
        return self._json({"ok": True, "id": rec["id"], "summary": rec["summary"]})

    @post("/api/packs/compact", "/api/packs/forget")
    def _post_packs_compact(self, u, body):
        # 85: the animation packs written again holding only what is
        # played, as a logged job; or that job's kept packs deleted
        return self._json(self._pack_house(u.path.rsplit("/", 1)[-1], body))

    @post(prefix="/api/sprites/")
    def _post_sprites(self, u, body):
        return self._json(self._sprites(u.path.rsplit("/", 1)[-1], body))

    # ---- what the routes above call ----
    def _pack_house(self, action, body):
        """85: ``compact`` a mod's animation packs as one logged, undoable job,
        or ``forget`` a compaction's kept packs (the space back, the Undo gone)."""
        if action == "forget":
            rec = next((e for e in config.load_log() if e.get("id") == body.get("id")), None)
            block = ((rec or {}).get("manifest") or {}).get("compacted")
            if not block:
                return {"error": _i18n.msg("eng.server.no_compaction_with_that_id", "no compaction with that id")}
            if rec.get("undone"):
                return {"error": _i18n.msg("eng.server.that_compaction_is_undone_there_is", "that compaction is undone; there is nothing kept to forget")}
            freed = packhouse.forget_backup(rec["dest_root"], block)
            config.update_log(rec["id"], backup_forgotten=True,
                              note=(rec.get("note") or "") + " (its kept packs were deleted; it cannot be undone)")
            return {"ok": True, "freed": freed}
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        try:
            rec = packhouse.compact(mod)
        except (animpack.PackError, OSError) as e:
            return {"error": str(e)}
        return {"ok": True, "id": rec["id"], "summary": rec["summary"]}

    def _anim_edit(self, action, body):
        """Preview, plan or write an edited animation - see
        :mod:`unittransfer.animedit`. The preview is the edited keys, played by
        the viewer exactly as a file's would be; nothing is written until
        ``save_apply``, which backs up and records like every other write."""
        if body.get("target") == "pack":
            return self._anim_pack({"preview": "pack_preview", "save_plan": "pack_plan",
                                    "save_apply": "pack_apply"}[action], body)
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        rel = str(body.get("rel") or "")
        edits = body.get("edits") if isinstance(body.get("edits"), dict) else {}
        if action == "preview":
            src = factions.picture_path(mod, rel)
            if src is None or not src.is_file():
                return {"error": _i18n.msg("eng.server.is_not_a_file_in", "{rel} is not a file in {name}", rel=repr(rel), name=mod.name)}
            try:
                anim = animedit.apply_edits(
                    casanim.read_anim(src, str(body.get("skeleton") or ""), mod.data), edits)
                # with the weapon skeletons' bones it was opened with: the page's
                # model is already tied to them
                weapons = [w for w in (body.get("weapons") or []) if isinstance(w, str) and w]
                added = animview.add_weapons(mod.data, anim, weapons, body.get("slot")) if weapons else []
                return {**animedit.view(anim), "weapons": added}
            except (casanim.AnimError, animedit.EditError, ValueError, TypeError) as e:
                return {"error": str(e)}
        plan = animedit.plan_save(mod, rel, edits, str(body.get("save_as") or ""),
                                  body.get("assign") if isinstance(body.get("assign"), dict) else None,
                                  skeleton=str(body.get("skeleton") or ""))
        out = {"plan": plan.payload()}
        if action == "save_plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(animedit.apply_save(plan))
        self.registry.invalidate(body["mod"])
        return out

    def _anim_pack(self, action, body):
        """Phase 86, :mod:`unittransfer.animslot`: the editor's edit saved into
        the mod's own pack (``pack_*``), another mod's animation put in one
        slot (``bring_*``), and a skeleton ported on its own (``port_*``).
        Each plan writes nothing; each apply is one logged, undoable job."""
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        skel = str(body.get("skeleton") or "")
        try:
            slot = int(body.get("slot"))
        except (TypeError, ValueError):
            slot = -1
        keep = bool(body.get("keep_rebuildable", True))
        # 128f: a MilkShape animation dropped on the slot, as base64
        ms3d, ms3d_name = b"", str(body.get("ms3d_name") or "")
        if body.get("ms3d"):
            import base64
            try:
                ms3d = base64.b64decode(str(body["ms3d"]), validate=True)
            except ValueError as e:
                return {"error": str(e)}
        try:
            if action == "pack_preview":
                anim = animslot.preview_edit(
                    mod, skel, slot, body.get("edits") if isinstance(body.get("edits"), dict) else {},
                    rel=str(body.get("rel") or ""), ms3d=ms3d, ms3d_name=ms3d_name)
                # the weapon skeletons hung on the hands, as the action was played
                weapons = [w for w in (body.get("weapons") or []) if isinstance(w, str) and w]
                added = animview.add_weapons(mod.data, anim, weapons, slot) if weapons else []
                out = animedit.view(anim)
                out["weapons"] = added
                return out
            if action in ("pack_plan", "pack_apply"):
                plan = animslot.plan_edit(
                    mod, skel, slot, body.get("edits") if isinstance(body.get("edits"), dict) else {},
                    name=str(body.get("name") or ""), rel=str(body.get("rel") or ""), keep_rebuildable=keep,
                    ms3d=ms3d, ms3d_name=ms3d_name,
                    into=int(body["into"]) if body.get("into") is not None else None)
            elif action in ("bring_plan", "bring_apply"):
                plan = animslot.plan_bring(mod, skel, slot, self.registry.get(str(body.get("source") or "")),
                                           str(body.get("source_skeleton") or ""), keep_rebuildable=keep)
            else:
                source = self.registry.get(str(body.get("source") or ""))
                sp = animslot.plan_skeleton(mod, source, skel, entry=str(body.get("entry") or ""),
                                            entry_skeleton=str(body.get("entry_skeleton") or ""),
                                            keep_rebuildable=keep)
                out = {"plan": sp.payload()}
                if sp.errors:
                    out["error"] = "; ".join(sp.errors)
                if action == "port_plan" or sp.errors:
                    return out
                out.update(animslot.apply_skeleton(sp, mod, source))
                self.registry.invalidate(body["mod"])
                return out
        except (KeyError, animslot.SlotError, animpack.PackError, casanim.AnimError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if plan.errors:
            out["error"] = "; ".join(plan.errors)
        if action.endswith("_plan") or plan.errors:
            return out
        try:
            out.update(animslot.apply(plan))
        except (animslot.SlotError, animpack.PackError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(body["mod"])
        return out

    def _weapon_rest(self, action, body):
        """:mod:`unittransfer.weaponrest`: ``{mod, entry, weapon_skeleton,
        parts, families, engaged, offset, name}``; ``plan`` writes nothing,
        ``apply`` is one logged, undoable job."""
        from .. import weaponrest
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        entry = str(body.get("entry") or "")
        fams = [str(f) for f in (body.get("families") or []) if f in weaponrest.SHOW_FAMILIES]
        try:
            show = weaponrest.show_slots(mod, entry, fams, weaponrest.SHOW_NAMES if body.get("engaged", True) else "")
            off = body.get("offset") or weaponrest.OFFSET
            plan = weaponrest.plan(mod, entry, str(body.get("weapon_skeleton") or ""),
                                   [str(x) for x in body.get("parts") or []], show,
                                   name=str(body.get("name") or ""), offset=[float(v) for v in off][:3])
        except (weaponrest.RestError, animkit.KitError, animslot.SlotError, animpack.PackError,
                casanim.AnimError, ValueError, TypeError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload(), "shown": len(show)}
        if not plan.ok:
            out["error"] = "; ".join(plan.payload()["errors"]) or "nothing planned"
        if action == "plan" or not plan.ok:
            return out
        try:
            out.update(animkit.apply_kit(plan))
        except (animkit.KitError, animpack.PackError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(body["mod"])
        return out

    def _anim_kit(self, action, body):
        """:mod:`unittransfer.animkit`: a new skeleton made from ``base``,
        ``changes`` (``[{slot, clear, source, skeleton, source_slot,
        bone_map}]``) made to it. ``kit_preview`` plays one change as the game
        would get it, with ``weapons`` hung on the hands; ``kit_plan`` writes
        nothing; ``kit_apply`` is one logged, undoable job."""
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        raw = body.get("changes") if action != "kit_preview" else [body.get("change") or {}]
        try:
            changes = [animkit.Change.from_dict(c) for c in (raw or []) if isinstance(c, dict)]
            sources = {}
            for c in changes:
                if c.source and c.source not in sources:
                    try:
                        sources[c.source] = self.registry.get(c.source)
                    except (KeyError, OSError):
                        pass
            base = str(body.get("base") or "")
            if action == "kit_preview":
                if not changes:
                    return {"error": _i18n.msg("eng.server.no_kit_change_to_preview", "no change to preview")}
                anim = animkit.preview(mod, base, changes[0], sources)
                weapons = [w for w in (body.get("weapons") or []) if isinstance(w, str) and w]
                added = animview.add_weapons(mod.data, anim, weapons, changes[0].slot) if weapons else []
                out = animedit.view(anim)
                out["weapons"] = added
                out["pairs"] = getattr(anim, "pairs", [])
                return out
            plan = animkit.plan_kit(mod, base, str(body.get("name") or ""), changes, sources,
                                    keep_rebuildable=bool(body.get("keep_rebuildable", True)),
                                    extend=bool(body.get("extend")), entry=str(body.get("entry") or ""),
                                    entry_skeleton=str(body.get("entry_skeleton") or ""),
                                    scale=body.get("scale"), shape=str(body.get("shape") or ""))
        except (animkit.KitError, animslot.SlotError, animpack.PackError, casanim.AnimError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if not plan.ok:
            out["error"] = "; ".join(plan.payload()["errors"]) or "nothing planned"
        if action == "kit_plan" or not plan.ok:
            return out
        try:
            out.update(animkit.apply_kit(plan))
        except (animkit.KitError, animpack.PackError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(body["mod"])
        return out

    def _sprites(self, action, body):
        """Dispatch one sprite action. Split out because the five endpoints share
        a mod lookup and the same "SpriteError means the user can fix it" rule."""
        try:
            if action == "revert_cfg":              # no mod needed, just the CFG
                return sprites.revert_prep(body.get("cfg") or "")

            mod = self.registry.get(body["mod"])

            if action in ("prep_plan", "prep_apply"):
                req = sprites.PrepRequest(
                    models=[str(m) for m in (body.get("models") or [])],
                    method=(body.get("method") or "eop").lower(),
                    cfg_path=body.get("cfg_path") or "")
                plan = sprites.plan_prep(mod, req)
                out = _sprite_prep_payload(plan)
                if action == "prep_apply":
                    out["record"] = sprites.apply_prep(plan)
                return out

            if action in ("convert_plan", "convert_apply"):
                req = sprites.ConvertRequest(
                    stems=[str(s) for s in (body.get("stems") or [])],
                    mipmaps=bool(body.get("mipmaps", False)),
                    dedup=bool(body.get("dedup", True)),
                    install=bool(body.get("install", True)),
                    cleanup=bool(body.get("cleanup", True)))
                plan = sprites.plan_convert(mod, req)
                out = _sprite_convert_payload(plan)
                if action == "convert_apply":
                    sink = _progress_sink(body.get("job") or "")
                    log.info("SPRITE convert %d set(s) in %s", len(plan.sets), mod.name)
                    out["record"] = sprites.apply_convert(plan, progress=sink)
                    self.registry.invalidate(body["mod"])   # data/ changed on disk
                return out

            if action == "mark":
                # a toggle, not a replace: the page sends the models whose mark
                # changed, so two tabs can't wipe each other's marks
                cur = set(sprites.marked_done(mod))
                names = {str(n).strip().lower()
                         for n in (body.get("models") or []) if str(n).strip()}
                cur |= names if body.get("done") else set()
                cur -= set() if body.get("done") else names
                return {"marked": sprites.set_marked_done(mod, cur)}

            if action == "wire":
                # reuse bmdb mode's planner so the modeldb write inherits its
                # backups + undo rather than us hand-rolling a second writer
                edits = sprites.wire_model_edits(
                    mod, {str(k): [str(f) for f in v]
                          for k, v in (body.get("models") or {}).items()},
                    body.get("duplicates") or {})
                if not edits:
                    return {"error": _i18n.msg("eng.server.nothing_to_wire_up", "nothing to wire up")}
                return self._bmdb_apply({"mod": body["mod"], "model_edits": edits})
        except sprites.SpriteError as e:
            return {"error": str(e)}
        return {"error": _i18n.msg("eng.server.unknown_sprite_action", "unknown sprite action {action}", action=repr(action))}

    def _bmdb_apply(self, body):
        mod = self.registry.get(body["mod"])
        plan = edit.plan_bmdb(mod, edit.bmdb_request_from_dict(body))
        log.info("BMDB   edit %s in %s",
                 ", ".join(sorted(plan.entry_updates) + [n for n, _r, _p in plan.new_entries])
                 or "(nothing)", mod.name)
        rec = edit.apply_edit(plan)
        self.registry.invalidate(body["mod"])
        log.info("BMDB   done id=%s", rec.get("id"))
        return {"record": rec, "plan": _edit_payload(plan)}

    def _bmdb_ownership(self, body, apply: bool):
        """Add the missing faction texture records, through the ordinary edit path.

        The ``model_edits`` are built HERE rather than in the page - see
        :func:`unittransfer.bmdb.ownership_edits` - and then handed to the same
        planner the model card's faction checklist uses, so the write inherits
        its backup, its undo record and its guards instead of getting its own.
        """
        sink = _progress_sink(body.get("job") or "")
        if sink:
            sink(1, "working out which records are missing")
        mod = self.registry.get(body["mod"])
        mode = str(body.get("mode") or "units")
        only = body.get("entries")
        edits = bmdb.ownership_edits(
            mod, mode, only if isinstance(only, list) else None)
        if not edits:
            return {"plan": {"changes": ["no changes"], "warnings": [], "errors": [],
                             "summary": _i18n.msg("eng.server.nothing_to_add", "nothing to add")}, "empty": True}
        if sink:
            sink(20, f"planning {len(edits)} entr"
                     f"{'y' if len(edits) == 1 else 'ies'}")
        payload = {"mod": body["mod"], "model_edits": edits}
        if not apply:
            plan = edit.plan_bmdb(mod, edit.bmdb_request_from_dict(payload))
            return {"plan": _edit_payload(plan), "entries": len(edits),
                    "records": sum(len(e["factions"]) for e in edits)}
        log.info("BMDB   ownership fix (%s) on %s: %d entries", mode, mod.name,
                 len(edits))
        if sink:
            sink(45, "writing battle_models.modeldb")
        out = self._bmdb_apply(payload)
        out["entries"] = len(edits)
        if sink:
            sink(100, "done")
        return out

    def _bmdb_dupes(self, body, apply: bool):
        """Preview or write a tidy-up of the names the modeldb carries twice.

        One method for both because the preview IS the plan: the page shows
        exactly the object that gets applied, and the apply re-plans from the
        mod rather than trusting what the page was shown, so a file that
        changed underneath cannot be written from a stale set of block indices.
        """
        mod = self.registry.get(body["mod"])
        plan = dupes.plan(mod, dupes.request_from_dict(body))
        payload = {"plan": {"changes": plan.changes, "warnings": plan.warnings,
                            "errors": plan.errors, "summary": plan.summary()},
                   "removes": plan.removes, "renames": plan.renames}
        if not apply or plan.errors:
            return payload
        log.info("BMDB   duplicates in %s: %d remove(s), %d rename(s)",
                 mod.name, len(plan.removes), len(plan.renames))
        out = dupes.apply(plan)
        self.registry.invalidate(body["mod"])
        payload["record"] = out["record"]
        payload["removed"] = out["removed"]
        payload["renamed"] = out["renamed"]
        return payload

    def _bmdb_cleanup(self, body):
        sink = _progress_sink(body.get("job") or "")
        if sink:
            sink(1, "working out what moves")
        mod = self.registry.get(body["mod"])
        plan = bmdb.plan_cleanup(mod, bmdb.cleanup_request_from_dict(body))
        log.info("BMDB   cleanup %s -> %s (%d entries, %d mounts, %d files)", mod.name,
                 plan.target, len(plan.entry_deletes), len(plan.mount_deletes),
                 len(plan.exports))
        job = body.get("job") or ""
        try:
            rec = bmdb.apply_cleanup(plan, progress=sink,
                                     cancelled=lambda: _progress_cancelled(job))
        finally:
            with _PROGRESS_LOCK:
                _CANCELLED_JOBS.discard(job)
        if rec.get("cancelled"):
            # stopped during the copy-out: the mod was never touched
            return rec
        self.registry.invalidate(body["mod"])
        _log_summary(plan.summary())
        out = {"record": rec, "plan": _cleanup_payload(plan)}
        if _strings_bin_wanted(body):
            if sink:
                sink(99, "clearing the unit-text cache")
            _clear_cache(mod.root, out, rec, mod.name)
        return out

    def _bmdb_recheck_revert(self, body):
        """Put back the rows the recheck dialog ticked."""
        sink = _progress_sink(body.get("job") or "")
        if sink:
            sink(1, "reading the cleanup log")
        mod = self.registry.get(body["mod"])
        picks = [p for p in (body.get("picks") or [])
                 if p.get("kind") in ("file", "entry") and p.get("name")]
        if not picks:
            return {"error": _i18n.msg("eng.server.nothing_was_ticked", "nothing was ticked")}
        out = bmdb.revert_recheck(mod, picks, progress=sink)
        self.registry.invalidate(body["mod"])
        return out

    def _model_route(self, path: str, q):
        """The things the 3D viewer asks for.

        ``/api/model`` is the picker: which LODs and skins the entry has and
        which of them are actually in this mod. ``/api/model/geometry`` is one
        decoded LOD as the binary payload :func:`mesh.geometry_payload` builds.
        ``/model_texture`` is a skin as a PNG. ``/api/model/anims`` lists the
        actions the entry's skeletons name and which of them are loose, and
        ``/api/model/anim`` is one of those as keys (Phase 55b).

        A model that will not decode answers 400 with the decoder's own
        sentence, because that sentence is the useful part - the viewer puts it
        on screen rather than showing an empty box.
        """
        if path == "/api/model/folder":
            # A folder that is not a mod - a Blender export, a data folder made
            # to be pasted into one - opened to look at, read only. Its name on
            # every route below is meshfolder.PREFIX + its path.
            try:
                src = meshfolder.open_folder((q.get("path") or [""])[0],
                                             fresh=(q.get("fresh") or ["0"])[0] == "1")
            except (ValueError, OSError) as e:
                return self._err(404, str(e))
            return self._json(src.listing())
        name = (q.get("mod") or [None])[0]
        if meshfolder.is_folder(name):
            try:
                mod = meshfolder.open_folder(name)
            except (ValueError, OSError) as e:
                return self._err(404, str(e))
            if path not in ("/api/model", "/api/model/geometry", "/model_texture",
                            "/api/model/loose", "/api/model/loose/textures"):
                # the skeletons, actions and mounts are a mod's, and it has none
                return self._err(400, "a folder outside a mod can be looked at, "
                                      "not animated or exported")
        elif not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        else:
            mod = self.registry.get(name)

        if path == "/model_texture":
            # `rel` comes from the entry we just served, but it is still a path
            # out of a mod's own file, so it is resolved and then checked to be
            # under data/ - the same rule /icon's `rel` routes follow.
            src = factions.read_path(mod, (q.get("rel") or [""])[0])
            hd = (q.get("hd") or ["0"])[0] == "1"
            # 95a: a gallery tile is a couple of hundred pixels across, and a
            # sheet for it at 256 is a sixteenth of the bytes
            small = (q.get("small") or ["0"])[0] == "1"
            # `strict`, which is Phase 29. A sheet that is there and will not
            # decode used to come back 200 with a 1x1 transparent PNG in it,
            # the viewer's `Image` loaded it happily, and the cut-out shader
            # then discarded every group that named a texture - a settlement
            # drawn as the one box that had no material. The viewer already
            # has a path for "no sheet"; this is what makes it run, and 415
            # carries the measured sentence so the panel can say which file
            # and why rather than showing a grey model and no explanation.
            # A sheet the mod simply does not ship is still a blank 200: that
            # is ordinary, and every other `png_bytes` caller is unchanged.
            try:
                data = self.registry.icons.png_bytes(
                    src, 256 if small else 0 if hd else self.MODEL_TEXTURE_MAX, strict=True)
            except icons.ArtUnreadable as exc:
                return self._err(415, str(exc))
            # the viewer puts the served size on the facts panel, so "HD" can be
            # seen to have done something rather than taken on trust
            return self._send(200, data, "image/png",
                              {"X-Texture-Full-Size": "1" if hd else "0"})

        # 80b: the weapon skeletons to hang off the body, and the body's slot,
        # which picks each weapon skeleton's action
        weapons = [w for w in (q.get("weapons") or [""])[0].split(",") if w.strip()]
        slot_q = (q.get("slot") or [""])[0]
        slot = int(slot_q) if slot_q.lstrip("-").isdigit() else None

        def anim_json(anim):
            out = animedit.view(anim)
            out["weapons"] = getattr(anim, "weapons", [])
            return self._json(out)

        # A model out of a folder that is not a mod (meshfolder.py) is animated
        # out of THIS mod's packs: `folder` names the folder, `entry` or
        # `loose` the model in it, and `skel` a skeleton picked by hand.
        folder_q = (q.get("folder") or [""])[0]
        if folder_q and path in ("/api/model/anims", "/api/model/mounts"):
            try:
                src = meshfolder.open_folder(folder_q)
            except (ValueError, OSError) as e:
                return self._err(404, str(e))
            fentry = src.modeldb.by_name().get((q.get("entry") or [""])[0].lower())
            if path == "/api/model/mounts":
                return self._json(animview.mounts_for(mod, fentry) if fentry is not None
                                  else {"mounts": [], "classes": []})
            skel = (q.get("skel") or [""])[0].strip()
            packs, _whose = animpack.packs_for(mod.data)
            known = packs.skeleton_names() if packs is not None and packs.skels is not None else []
            if skel:
                found = {"why": "hand", "from": "", "sets": [
                    {"mount": "none", "primary": skel, "secondary": "",
                     "primary_weapons": [], "secondary_weapons": []}]}
            elif fentry is not None:
                found = {"why": "entry", "from": fentry.name, "sets": [
                    {"mount": a.mount_type, "primary": a.primary_skeleton,
                     "secondary": a.secondary_skeleton,
                     "primary_weapons": list(a.pri_weapons),
                     "secondary_weapons": list(a.sec_weapons)} for a in fentry.animations]}
            else:
                found = src.skeleton_sets((q.get("loose") or [""])[0], known)
            out = animview.sets_view(mod.data, found["sets"])
            out["found"] = {"why": found["why"], "from": found["from"]}
            out["known"] = known
            return self._json(out)

        if path == "/api/model/compare":
            # 80b: the same skeleton's slot in another mod, for side by side
            other = (q.get("other") or [""])[0]
            if not other or other not in self.registry.names():
                return self._err(404, "unknown mod to compare with")
            return self._json(animview.compare(mod.data, self.registry.get(other).data,
                                               (q.get("skel") or [""])[0], slot if slot is not None else 0))
        if path == "/api/model/anim" and not (q.get("rel") or [""])[0]:
            # 80: an action straight out of pack.dat, with its packed skeleton's
            # bones; `pack` is the path exactly as pack.idx and the slot hold it
            try:
                anim = animview.read(mod.data, (q.get("skel") or [""])[0],
                                     path=(q.get("pack") or [""])[0],
                                     weapons=weapons, slot=slot)
            except casanim.AnimError as exc:
                return self._err(400, str(exc))
            return anim_json(anim)
        if path == "/api/model/anim":
            # one animation's keys, Phase 55b. `rel` came out of the action list
            # below, and is resolved and held under data/ like every `rel`
            src = factions.read_path(mod, (q.get("rel") or [""])[0])
            if src is None or not src.is_file():
                return self._err(404, f"{(q.get('rel') or [''])[0]!r} is not a "
                                      f"file in {name}")
            try:
                # `skel` is what an animation from the pack needs for its bones
                anim = casanim.read_anim(src, (q.get("skel") or [""])[0], mod.data)
            except casanim.AnimError as exc:
                return self._err(400, str(exc))
            anim.weapons = animview.add_weapons(mod.data, anim, weapons, slot) if weapons else []
            # with each key's rotation as Euler degrees too, for the editor (57a)
            return anim_json(anim)

        # A .mesh under unit_models that no entry names. It is drawn the way an
        # entry is, as an entry of one LOD whose skins are guesses - the file
        # names no texture, see loosemesh.py.
        if path == "/api/model/loose":
            if meshfolder.is_folder(name):
                return self._json({"mod": name, "meshes": mod.listing()["meshes"]})
            return self._json({"mod": name, "meshes": loosemesh.loose_meshes(mod)})
        if path == "/api/model/loose/textures":
            return self._json({"mod": name, "textures": loosemesh.texture_files(mod)})
        if path == "/api/model/engine":
            # 96f: the siege engine a crew works, drawn beside them in the preview
            return self._json(engines_mod.crew_scene(mod, (q.get("engine") or [""])[0]))
        if path == "/api/model/engine_geometry":
            # its mesh, read from the mod or the game it leans on (never written)
            src = factions.read_path(mod, (q.get("rel") or [""])[0])
            if src is None or src.suffix.lower() != ".mesh":
                return self._err(404, "no such engine mesh")
            try:
                decoded = mesh.read_mesh(src)
            except mesh.MeshError as e:
                return self._err(400, str(e))
            return self._send(200, mesh.geometry_payload(decoded),
                              "application/octet-stream")
        loose = (q.get("loose") or [""])[0]
        if loose and path in ("/api/model", "/api/model/geometry"):
            # held under data/ like every `rel` this server takes
            src = factions.picture_path(mod, loose)
            if src is None or not src.is_file() or src.suffix.lower() != ".mesh":
                return self._err(404, f"{loose!r} is not a .mesh in {name}")
            if path == "/api/model":
                rel = src.relative_to(mod.data).as_posix()
                return self._json(mod.view(rel) if meshfolder.is_folder(name)
                                  else loosemesh.view(mod, rel))
            try:
                decoded = mesh.read_mesh(src)
            except mesh.MeshError as e:
                return self._err(400, str(e))
            return self._send(200, mesh.geometry_payload(decoded),
                              "application/octet-stream")

        view = mod.modeldb if meshfolder.is_folder(name) else mod.model_view
        entry = view.by_name().get((q.get("entry") or [""])[0].lower())
        if path == "/api/model/anims" and (q.get("unit") or [""])[0]:
            # a model pulled from a unit moves as the unit's soldier line does
            soldier = animview.soldier_of(mod, (q.get("unit") or [""])[0])
            entry = (view.by_name().get(soldier) if soldier else None) or entry
        if entry is None:
            return self._err(404, f"no model entry {(q.get('entry') or [''])[0]!r}"
                                  f" in {name}")
        if path == "/api/model":
            return self._json(mesh.entry_view(entry, mod.data, mod))
        if path == "/api/model/export":
            # 57b: the entry as a .glb (skeleton, skin, texture, its loose
            # actions) or an .obj zip, drawn from the same sheet the viewer drew
            hd = (q.get("hd") or ["0"])[0] == "1"
            def png_of(rel):
                src = factions.read_path(mod, rel)
                if src is None or not src.is_file():
                    return None
                try:
                    return self.registry.icons.png_bytes(
                        src, 0 if hd else self.MODEL_TEXTURE_MAX, strict=True)
                except icons.ArtUnreadable:
                    return None
            ints = lambda k: [int(x) for x in (q.get(k) or [""])[0].split(",") if x.strip().isdigit()]
            try:
                blob, fname, mime = modelexport.entry_export(
                    mod, entry, fmt=(q.get("fmt") or ["glb"])[0],
                    lod=int((q.get("lod") or ["0"])[0] or 0),
                    skin=int((q.get("skin") or ["0"])[0] or 0),
                    groups=ints("groups") or None,
                    skel=int((q.get("skel") or ["0"])[0] or 0),
                    actions=[x for x in (q.get("actions") or [""])[0].split(",") if x],
                    png_of=png_of)
            except (modelexport.ExportError, mesh.MeshError, casanim.AnimError) as e:
                return self._err(400, str(e))
            return self._send(200, blob, mime,
                              {"Content-Disposition": f'attachment; filename="{fname}"'})
        if path == "/api/model/anims":
            # 80: the entry's skeleton sets, and every filled slot of each
            # skeleton in skeletons.dat, named, grouped and playable from the pack
            return self._json(animview.entry_view(mod.data, entry))
        if path == "/api/model/mounts":
            # 80b: the mounts a rider can be shown on, with its rider_offset
            return self._json(animview.mounts_for(mod, entry, (q.get("mount") or [""])[0]))

        lod = int((q.get("lod") or ["0"])[0] or 0)
        rels = entry.mesh_files()
        if not 0 <= lod < len(rels):
            return self._err(404, f"{entry.name} has no LOD {lod}")
        src = factions.read_path(mod, rels[lod])
        if src is None or not src.is_file():
            return self._err(404, _i18n.msg(
                "eng.server.model_file_missing",
                "{path} is not in {mod} - the mod references it, ships no file "
                "of that name and its base game has none either",
                path=rels[lod], mod=name))
        try:
            decoded = rome.read_model(mod, entry, src)
        except mesh.MeshError as e:
            return self._err(400, str(e))
        return self._send(200, mesh.geometry_payload(decoded),
                          "application/octet-stream")
