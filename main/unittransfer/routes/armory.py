"""Armory Studio."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .. import (
    animview, armbake, armengine, armlib, armory, armreskin, armtargets, armunit,
    characters, config, edit, factions, flagbearer, i18n as _i18n, icons, mesh,
    meshfolder, stratbuild, weaponswap)
from ..logutil import log
from ..payloads import _edit_payload
from ..webstate import _progress_sink
from .table import get, post


class ArmoryRoutes:
    """Armory Studio."""

    @get(prefix="/api/armory/")
    def _get_armory(self, u, q):
        return self._armory_get(u.path, q)

    @post("/api/armory/install/folder")
    def _post_armory_install_folder(self, u, body):
        from ..folder_dialog import browse_for_folder
        try:
            mod = self.registry.get(body.get("mod") or "")
            chosen = browse_for_folder(_i18n.msg("eng.server.pick_data_folder", "Choose a folder under data"), initial_dir=str(mod.data))
            return self._json({"path": armunit.data_folder(mod.data, chosen) if chosen else None})
        except (KeyError, armunit.InstallError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/armory/project")
    def _post_armory_project(self, u, body):
        armory.save_project(body.get("project") or {})
        return self._json({"ok": True})

    @post("/api/armory/sessions")
    def _post_armory_sessions(self, u, body):
        # 99o: saved sessions, and a revert to a backup
        try:
            return self._json(armory.session_action(body))
        except armory.ArmoryError as e:
            return self._err(400, str(e))

    @post("/api/armory/closed")
    def _post_armory_closed(self, u, body):
        armory.closed()
        return self._json({"ok": True})

    @post("/api/armory/transfer_weights")
    def _post_armory_transfer_weights(self, u, body):
        try:
            return self._json(armory.transfer_for(
                body.get("project") or {}, body.get("id"),
                body.get("mode") or "face", self.registry.get,
                source_ids=body.get("sources")))
        except (armory.ArmoryError, mesh.MeshError, KeyError) as e:
            return self._err(400, str(e))

    @post("/api/armory/sheet/edit", "/api/armory/sheet/copy", "/api/armory/sheet/export")
    def _post_armory_sheet_edit(self, u, body):
        # 100l: a sheet out to edit (a PNG copy, opened in the user's
        # program), a copy to wear, or written in another format
        try:
            if body.get("mod"):
                src = factions.read_path(self.registry.get(body["mod"]), body.get("rel") or "")
            else:
                src = Path((body.get("path") or "").strip().strip('"'))
                if not armory.texture_allowed(str(src)):
                    return self._err(403, "not an image this workbench was given")
            if src is None or not Path(src).is_file():
                return self._err(404, "no such sheet")
            if u.path.endswith("/export"):
                out = armory.export_sheet(Path(src), Path((body.get("to") or "").strip().strip('"')))
                return self._json({"path": str(out)})
            out = armory.sheet_copy(Path(src))
            if u.path.endswith("/edit"):
                armory.open_in_editor(out, str(config.load_settings().get("image_editor") or ""))
            return self._json({"path": str(out)})
        except (armory.ArmoryError, OSError, ValueError) as e:
            return self._err(400, str(e))

    @post("/api/armory/optimize")
    def _post_armory_optimize(self, u, body):
        # 100n: the Quick Cleanup addon's steps, per piece
        try:
            return self._json(armory.optimize(
                body.get("project") or {}, body.get("ids") or [],
                body.get("opts") or {}, self.registry.get))
        except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError) as e:
            return self._err(400, str(e))

    @post("/api/armory/lit_maps")
    def _post_armory_lit_maps(self, u, body):
        # each object's colour, spec and normal map, for the viewport's live bake light
        from .. import armlit
        try:
            out = armlit.maps(body.get("project") or {}, body.get("ids") or [], self.registry.get)
            # and what the Cycles bake's metal mix needs of each (cycleslook.py)
            from .. import cycleslook
            for k, v in cycleslook.metal_info(body.get("project") or {}, body.get("ids") or [],
                                              self.registry.get).items():
                if k in out:
                    out[k] = dict(out[k], **v)
            return self._json(out)
        except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/armory/cycles_look")
    def _post_armory_cycles_look(self, u, body):
        # the Keyforce Cycles bake's light for the viewport: measured in a
        # hidden Blender once, then the payload (cycleslook.py)
        from .. import cycleslook
        try:
            st = cycleslook.status()
            return self._json(dict(st, look=cycleslook.look(body.get("settings") or {})) if st.get("ready") else st)
        except (OSError, ValueError, KeyError) as e:
            return self._err(400, str(e))

    @post("/api/armory/lit")
    def _post_armory_lit(self, u, body):
        # the pre-rendered bake: a lit colour texture per source texture
        from .. import armlit
        try:
            return self._json(armlit.bake_objects(
                body.get("project") or {}, body.get("ids") or [],
                self.registry.get, body.get("settings") or {},
                preview=int(body.get("preview") or 0)))
        except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError, OSError) as e:
            return self._err(400, str(e))

    @post(
        "/api/armory/keyforce/start", "/api/armory/keyforce/status",
        "/api/armory/keyforce/stop", "/api/armory/keyforce/blender",
        "/api/armory/keyforce/objects")
    def _post_armory_keyforce_start(self, u, body):
        # Keyforce Tools' Cycles bake of a TpacTool export, in a hidden Blender
        from .. import keyforce
        try:
            if u.path.endswith("/start"):
                return self._json(keyforce.start(body.get("root") or "", body.get("lod") or 0,
                                                 body.get("size") or 2048, body.get("out") or None,
                                                 settings=body.get("settings") or {},
                                                 glb=bool(body.get("glb"))))
            if u.path.endswith("/objects"):
                return self._json(keyforce.start_objects(
                    body.get("project") or {}, body.get("ids") or [], self.registry.get,
                    body.get("settings") or {}))
            if u.path.endswith("/status"):
                return self._json(keyforce.status(body.get("job") or ""))
            if u.path.endswith("/stop"):
                return self._json(keyforce.stop(body.get("job") or ""))
            return self._json({"path": keyforce.find_blender(), "settings": keyforce.schema()})
        except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/armory/rig_bones")
    def _post_armory_rig_bones(self, u, body):
        # 100b: every vertex of the chosen objects on one or two bones
        try:
            return self._json(armory.rig_to_bones(
                body.get("project") or {}, body.get("ids") or [],
                body.get("bones") or [], body.get("share", 1.0), self.registry.get))
        except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError) as e:
            return self._err(400, str(e))

    @post("/api/armory/flagbearer")
    def _post_armory_flagbearer(self, u, body):
        # 2026-12-08: the left forearm bent forward at the elbow, the
        # hand and the flag on bone_Lelbow
        try:
            return self._json(flagbearer.flag_rig(
                body.get("project") or {}, body.get("flag_ids") or [], self.registry.get,
                body.get("skeleton") or None))
        except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError) as e:
            return self._err(400, str(e))

    @post("/api/armory/presets")
    def _post_armory_presets(self, u, body):
        armory.save_presets(body.get("presets") or [])
        return self._json({"ok": True})

    @post("/api/armory/keys")
    def _post_armory_keys(self, u, body):
        armory.save_keys(body.get("keys") or {})
        return self._json({"ok": True})

    @post("/api/armory/allow_texture")
    def _post_armory_allow_texture(self, u, body):
        return self._json({"ok": armory.allow_texture(body.get("path") or "")})

    @post("/api/armory/cards/reveal")
    def _post_armory_cards_reveal(self, u, body):
        # 2026-11-24: Open file location for a card the maker saved
        target = armory.card_file(body.get("path") or "")
        if not target:
            return self._json({"ok": False})
        from ..folder_dialog import reveal
        return self._json({"ok": reveal(str(target)), "path": str(target)})

    @post("/api/armory/poses/save")
    def _post_armory_poses_save(self, u, body):
        return self._json({"poses": armory.save_user_pose(body.get("name") or "", body.get("b") or {})})

    @post("/api/armory/poses/delete")
    def _post_armory_poses_delete(self, u, body):
        return self._json({"poses": armory.delete_user_pose(body.get("name") or "")})

    @post(
        "/api/armory/card_presets/save", "/api/armory/card_presets/delete",
        "/api/armory/card_presets/plan")
    def _post_armory_card_presets_save(self, u, body):
        # 129a/b: a preset kept or dropped, and the units a run makes cards for
        from .. import cardpreset
        try:
            if u.path.endswith("/save"):
                return self._json({"presets": cardpreset.save(body.get("preset"))})
            if u.path.endswith("/delete"):
                return self._json({"presets": cardpreset.delete(str(body.get("name") or ""))})
            name = body.get("mod") or ""
            if name not in self.registry.names():
                return self._err(404, "unknown mod")
            return self._json({"rows": cardpreset.plan(self.registry.get(name), cardpreset.load(),
                body.get("target") or {}, str(body.get("preset") or ""),
                body.get("same_skeleton", True) is not False, [str(t) for t in body.get("skip") or []],
                shuffle=bool(body.get("random")))})
        except cardpreset.PresetError as e:
            return self._err(400, str(e))

    @post("/api/armory/cards/paths")
    def _post_armory_cards_paths(self, u, body):
        # 129d: the .tga each gallery card was saved as, for the edit door
        from ..cardpreset import saved_card
        got = []
        for c in body.get("cards") or []:
            f = saved_card(str((c or {}).get("name") or ""), str((c or {}).get("kind") or "card"), ".tga")
            got.append(str(f) if f else None)
        return self._json({"paths": got})

    @post("/api/armory/cards/save")
    def _post_armory_cards_save(self, u, body):
        # 95m: a card the maker drew, as the game reads it
        try:
            return self._json(armory.save_card(body.get("name") or "", body.get("kind") or "card",
                                               body.get("png") or ""))
        except (armory.ArmoryError, OSError, ValueError) as e:
            return self._err(400, str(e))

    @post("/api/armory/library")
    def _post_armory_library(self, u, body):
        # 95l: the library as the page edited it (names, notes, collections)
        try:
            armlib.save(armlib.check_lib(body.get("library")))
        except armory.ArmoryError as e:
            return self._err(400, str(e))
        return self._json({"ok": True})

    @post("/api/armory/library/add")
    def _post_armory_library_add(self, u, body):
        lib = armlib.load()
        got = armlib.add(lib, body.get("item") or {})
        if "item" in got:
            armlib.save(lib)
        return self._json(dict(got, **armlib.view(self.registry.get)))

    @post("/api/armory/install/plan", "/api/armory/install/apply")
    def _post_armory_install_plan(self, u, body):
        # 95k: the baked model into a mod, through the edit and
        # transfer doors, so My Changes shows it and Undo takes it back
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            if u.path.endswith("/plan"):
                return self._json(armunit.payload(armunit.plan_install(self.registry.get(name), body,
                    facts_of=lambda campaign: self.registry.map_facts(name, campaign))))
            out = armunit.apply_install(self.registry.get, name, body, self.registry.invalidate,
                facts_of=lambda campaign: self.registry.map_facts(name, campaign))
            log.info("ARMORY installed %r into %s (%s)", body.get("name"), name, body.get("choice"))
            return self._json(out)
        except (armunit.InstallError, armory.ArmoryError, KeyError, ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/armory/engine/plan", "/api/armory/engine/apply")
    def _post_armory_engine_plan(self, u, body):
        # 2026-12-05: the bake as a siege engine's normal model, or a new
        # engine copied from one (armengine.py); dying and dead stay
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            p = armengine.plan(self.registry.get(name), body)
            if u.path.endswith("/plan"):
                return self._json(p.payload())
            rec = armengine.apply(p)
            self.registry.invalidate(name)
            return self._json({"record": rec, "name": p.name})
        except (armengine.EngineError, armory.ArmoryError, mesh.MeshError, KeyError, ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/armory/swap/look", "/api/armory/swap/plan", "/api/armory/swap/apply")
    def _post_armory_swap_look(self, u, body):
        # 138: a weapon from one model into another's hands
        name = body.get("mod") or ""
        if any(n not in self.registry.names() for n in (name, body.get("from_mod") or name)):
            return self._err(404, "unknown mod")
        try:
            if u.path.endswith("/look"):
                out = weaponswap.build(self.registry.get(name), body, self.registry.get, look=True)
                meshfolder.open_folder(out["folder"], fresh=True)
                return self._json(out)
            if u.path.endswith("/plan"):
                return self._json(weaponswap.payload(weaponswap.plan(self.registry.get(name), body, self.registry.get)))
            out = weaponswap.apply(self.registry.get, name, body, self.registry.invalidate)
            log.info("ARMORY weapon of %s on %s: %s in %s", body.get("from_entry"), body.get("entry"), out["entry"], name)
            return self._json(out)
        except (weaponswap.SwapError, armunit.InstallError, armory.ArmoryError, mesh.MeshError, KeyError, ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/armory/reskin/plan", "/api/armory/reskin/apply")
    def _post_armory_reskin_plan(self, u, body):
        # 2026-12-05: Reskin mode - the dyed texture saved as the chosen
        # factions' skin of the entry; the mesh is never written
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            p, facts = armreskin.plan(self.registry.get(name), body)
            if u.path.endswith("/plan"):
                return self._json(dict(_edit_payload(p), reskin=facts))
            if p.errors:
                return self._err(400, "; ".join(str(e) for e in p.errors))
            rec = edit.apply_edit(p)
            self.registry.invalidate(name)
            log.info("ARMORY reskin of %s for %s in %s", facts["entry"], ", ".join(facts["factions"]), name)
            return self._json({"record": rec, "reskin": facts})
        except (armreskin.ReskinError, armory.ArmoryError, KeyError, ValueError, OSError) as e:
            return self._err(400, str(e))

    @post("/api/armory/strat/plan", "/api/armory/strat/apply")
    def _post_armory_strat_plan(self, u, body):
        # 2026-12-04: the bake as a campaign map model (stratbuild.py, the
        # Blender kit's strat pipeline), optionally worn by a faction's
        # generals or captains (descr_character.txt's first strat_model)
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            mod = self.registry.get(name)
            p = stratbuild.plan(mod, body)
            out = {"strat": p.payload(), "assign": None}
            wear = body.get("assign") or None
            slot = stratbuild.assign_slot(mod, wear) if wear and wear.get("faction") else None
            if wear and wear.get("faction"):
                out["assign"] = slot or {"error": _i18n.msg("eng.stratbuild.no_slot",
                    "{faction} has no {kind} strat_model line in descr_character.txt",
                    faction=wear.get("faction"), kind=wear.get("kind") or "")}
            if u.path.endswith("/plan"):
                return self._json(out)
            if not p.payload()["ok"] or (out["assign"] and out["assign"].get("error")):
                return self._err(400, "; ".join(p.errors) or out["assign"]["error"])
            records = [stratbuild.apply(p)["record"]]
            self.registry.invalidate(name)
            if slot:
                mod = self.registry.get(name)
                text = characters._read(mod)
                cp = characters.plan(mod, {"values": {str(slot["line"]): p.name},
                                           "sig": characters._sig(text)})
                if cp.errors:
                    return self._json({"records": records, "assign_error": "; ".join(cp.errors)})
                records.append(characters.apply(cp)["record"])
                self.registry.invalidate(name)
            log.info("ARMORY strat model %s into %s", p.name, name)
            return self._json({"records": records, "name": p.name})
        except (stratbuild.StratError, armory.ArmoryError, KeyError, ValueError, OSError) as e:
            return self._err(400, str(e))

    @post(
        "/api/armory/check", "/api/armory/uv", "/api/armory/bake",
        "/api/armory/bake_preview", "/api/armory/uv_source",
        "/api/armory/faction_skins")
    def _post_armory_check(self, u, body):
        # 95i: the export's check, UV menu and bake, each on the
        # project as the page holds it
        proj, scope = body.get("project") or {}, body.get("scope") or {}
        try:
            if u.path == "/api/armory/check":
                return self._json(armbake.check_model(proj, self.registry.get, scope,
                                                      body.get("skeleton") or ""))
            if u.path == "/api/armory/uv":
                return self._json(armbake.plan(proj, self.registry.get, body.get("settings") or {},
                                               scope=scope))
            if u.path == "/api/armory/uv_source":
                # the texture an island picked on the sheet is from, it marked
                return self._json(armbake.source_view(proj, self.registry.get, body.get("settings") or {},
                                                      str(body.get("block") or ""), scope=scope))
            if u.path == "/api/armory/bake_preview":
                # the images the bake would write, nothing written
                return self._json(armbake.preview(proj, self.registry.get, body.get("settings") or {},
                                                  scope=scope, side=int(body.get("side") or 1024),
                                                  skins=bool(body.get("skins"))))
            if u.path == "/api/armory/faction_skins":
                # 2026-12-08: which factions wear which skin, for the bake step
                return self._json(armbake.faction_skin_list(proj, self.registry.get, scope,
                                                            body.get("settings") or {},
                                                            stem=str(body.get("stem") or "")))
            return self._json(armbake.bake(proj, self.registry.get, body.get("settings") or {},
                                           body.get("folder") or "", body.get("stem") or "",
                                           scope=scope, progress=_progress_sink(body.get("job") or "")))
        except (armory.ArmoryError, mesh.MeshError, KeyError, OSError) as e:
            return self._err(400, str(e))

    # ---- what the routes above call ----
    def _file(self, p: Path, ctype: str, headers: Optional[dict] = None):
        if not p.exists():
            return self._err(404, f"missing {p.name}")
        self._send(200, p.read_bytes(), ctype, headers)

    def _armory_get(self, path: str, q):
        """Armory Studio's assets panel, 95e (``unittransfer/armory.py``).

        ``catalogue`` is what a mod offers to import; ``asset`` one model entry
        as its objects; ``external`` an ``.obj``/``.glb``/``.dae`` on disk read
        the same way, whose geometry is ``geometry?ext=`` and whose images are
        ``texture?path=``, served only for an image an asset found or the user
        picked. An entry's own geometry and skins are the viewer's routes.
        """
        arg = lambda k: (q.get(k) or [""])[0]
        if path == "/api/armory/project":
            return self._json(armory.load_project())
        if path == "/api/armory/presets":
            return self._json({"presets": armory.load_presets()})
        if path == "/api/armory/export_exists":
            try:
                return self._json(armunit.existing_export(arg("folder"), arg("stem")))
            except (armunit.InstallError, mesh.MeshError, OSError, ValueError) as e:
                return self._err(400, str(e))
        if path == "/api/armory/keys":
            return self._json({"keys": armory.load_keys()})
        if path == "/api/armory/sessions":
            view = armory.sessions_view()
            if arg("mark"):
                armory.opened()     # this page has it open from now, until it says goodbye
            return self._json(view)
        if path == "/api/armory/poses/saved":
            return self._json({"poses": armory.user_poses()})
        if path == "/api/armory/cards/png":
            # 129c: a card the maker saved, for its gallery
            from ..cardpreset import saved_card
            got = saved_card(arg("name"), arg("kind") or "card")
            if got is None:
                return self._err(404, "no such card")
            return self._file(got, "image/png")
        if path == "/api/armory/poses":
            # 99n: the Blender kit's IK rigs and pose library, read out of it
            return self._file(Path(__file__).resolve().parent.parent / "data" / "m2_poses.json",
                              "application/json; charset=utf-8")
        if path == "/api/armory/library":
            return self._json(armlib.view(self.registry.get))
        if path == "/api/armory/external":
            try:
                return self._json(armory.external_view(arg("path")))
            except armory.ArmoryError as e:
                return self._err(400, str(e))
        if path == "/api/armory/folder":
            # every model under a folder, for the import dialog to list
            try:
                return self._json(armory.folder_models(arg("path")))
            except armory.ArmoryError as e:
                return self._err(400, str(e))
        if path == "/api/armory/skeleton":
            # a skeleton chosen with no model loaded (the names come from
            # /api/model/skeleton_names): its actions, in the shape
            # /api/model/anims gives for an entry's skeletons
            sk_mod = arg("mod")
            if not sk_mod or sk_mod not in self.registry.names():
                return self._err(404, f"unknown mod {sk_mod!r}")
            return self._json(animview.sets_view(self.registry.get(sk_mod).data,
                                                 [{"primary": arg("skel")}]))
        if path == "/api/armory/geometry":
            hit = armory.external_by_id(arg("ext"))
            if hit is None:
                return self._err(404, "that file is no longer open; import it again")
            return self._send(200, mesh.geometry_payload(hit[0]), "application/octet-stream")
        if path == "/api/armory/sheet/stamp":
            return self._json({"stamp": armory.sheet_stamp(arg("path"))})
        if path == "/api/armory/texture":
            want = arg("path")
            if not armory.texture_allowed(want):
                return self._err(403, "not an image this workbench was given")
            side = 0 if arg("hd") == "1" else self.MODEL_TEXTURE_MAX
            # 2026-11-25: a lit sheet stacked in layers (armlit Unstack) is that
            # many sheets tall; each layer keeps the size one sheet would have
            if side and Path(want).suffix.lower() == ".png":
                try:
                    from PIL import Image as _Image
                    with _Image.open(want) as im:
                        w, h = im.size
                    if h > w:
                        side *= max(1, round(h / w))
                except OSError:
                    pass
            try:
                data = self.registry.icons.png_bytes(Path(want), side, strict=True)
            except icons.ArtUnreadable as exc:
                return self._err(415, str(exc))
            return self._send(200, data, "image/png")
        name = arg("mod")
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        if path == "/api/armory/swap/parts":
            # 138: the weapons a model could give away, and what else of it could be hidden
            try:
                return self._json({"weapons": weaponswap.weapons(mod, arg("entry")), "parts": weaponswap.parts(mod, arg("entry"))})
            except (weaponswap.SwapError, armory.ArmoryError, mesh.MeshError, ValueError, OSError) as e:
                return self._err(400, str(e))
        if path == "/api/armory/catalogue":
            return self._json(armory.catalogue(mod))
        if path == "/api/armory/templates":
            # 95k: each role as this mod plays it, and its units to duplicate
            return self._json({"templates": armunit.role_templates(mod),
                               "characters": armunit.character_targets(mod),
                               # 2026-12-04: descr_character's generals and captains, and descr_mount
                               "faction_characters": armtargets.faction_character_targets(mod),
                               "mounts": armtargets.mount_rows(mod),
                               "strat_templates": stratbuild.templates(mod),
                               "engines": [{"engine": e.type, "culture": e.culture}
                                           for e in mod.engine_file.engines if e.groups],
                               "factions": sorted(mod.faction_cultures or {}),
                               "units": armunit.card_units(mod),
                               "entries": sorted(mod.modeldb.by_name())})
        if path == "/api/armory/card_presets":
            # 129a: the card maker's presets, and this mod's skeletons by how many units play them
            from .. import cardpreset
            return self._json({"presets": cardpreset.load(), "skeletons": cardpreset.skeletons(mod)})
        if path == "/api/armory/card_sizes":
            # the size the mod's own unit cards and info pictures are
            from .. import cardart
            return self._json(cardart.mod_sizes(mod))
        if path == "/api/armory/card_art":
            # a piece of the game's own interface for the card maker's ground
            # and frame (cardart.NAMES only), cut from its page
            from .. import cardart
            im = cardart.game_sprite(mod, arg("name"), arg("culture") or "")
            if im is None:
                return self._err(404, "this mod and the game it runs on have no such piece")
            return self._send(200, cardart.png_bytes(im), "image/png")
        if path == "/api/armory/asset":
            try:
                return self._json(armory.asset_view(mod, arg("entry")))
            except armory.ArmoryError as e:
                return self._err(400, str(e))
        return self._err(404, "unknown armory route")
