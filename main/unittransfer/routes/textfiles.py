"""The mod's text files: strings, traits, guilds, scripts, sounds, raw text."""
from __future__ import annotations

from base64 import b64decode as _b64decode

from .. import (
    ancillaries, characters, codeview, guilds, minorfiles, modelspot, namekeys, rawtext, renames,
    scripts, sidefiles, soundbanks, sounds, soundscripts, strings, traits, triggers,
    vegtext, voices, walls)
from ..logutil import log
from ..payloads import _log_summary, _sound_payload
from ..webstate import _clear_cache, _strings_bin_wanted
from .table import get, post


class TextfilesRoutes:
    """The mod's text files: strings, traits, guilds, scripts, sounds, raw text."""

    @get("/api/codeview")
    def _get_codeview(self, u, q):
        # the raw text of one record plus its field->line map, for the
        # side-by-side code view. `kind` names the file shape so the
        # same endpoint serves every editor that adopts the widget.
        name = (q.get("mod") or [None])[0]
        kind = (q.get("kind") or ["edu"])[0]
        ident = (q.get("id") or [None])[0]
        if not name or name not in self.registry.names() or not ident:
            return self._err(404, "unknown mod/record")
        # `describe` for the map's kind, `get` for the rest: a region
        # record needs data/world/maps/base and nothing else, and
        # warming the unit databases first would mean a mod that ships
        # only a map could not have its regions read at all. Same fix
        # the map routes and Home's readiness report already carry.
        mod = (self.registry.describe(name) if kind == "regions"
               else self.registry.get(name))
        loaders = {"edu": codeview.unit_document,
                   "bmdb": codeview.entry_document,
                   "strings": codeview.strings_document,
                   "traits": codeview.trait_document,
                   "ancillaries": codeview.ancillary_document,
                   "guilds": codeview.guild_document,
                   "factions": codeview.faction_document,
                   "sounds": codeview.sounds_document,
                   "pools": codeview.pools_document,
                   "regions": codeview.region_document,
                   "edb": lambda m, i: codeview.building_document(
                       m, i, (q.get("culture") or [""])[0])}
        # the five minor files: the kind IS the tab, one name for one
        # file shape, so a tab cannot end up pointed at another's parser
        for t in minorfiles.TABS:
            loaders[t.id] = (lambda tab_id: lambda m, i:
                             codeview.minor_document(m, tab_id, i))(t.id)
        if kind not in loaders:
            return self._err(400, f"no code view for '{kind}'")
        doc = loaders[kind](mod, ident)
        # `hide=1` asks for the comment-only lines to be left out of the
        # text the pane draws; `full` in the answer is still the record's
        # real bytes, and `hidden` is how they go back.
        out = codeview.view_payload(doc, (q.get("hide") or ["0"])[0] == "1")
        out["can_repair"] = codeview.can_repair(kind)
        out["can_tidy"] = codeview.can_tidy(kind)
        return self._json(out)

    @get("/api/sounds")
    def _get_sounds(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(sounds.overview(self.registry.get(name)))

    @get("/api/strings", "/api/strings/entries")
    def _get_strings(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        if u.path == "/api/strings":
            return self._json(strings.overview(mod))
        # rows are filtered and paged here, not in the page: the biggest
        # archives run to five figures (see :func:`strings.entries`)
        try:
            return self._json(strings.entries(
                mod, (q.get("file") or [""])[0], (q.get("q") or [""])[0],
                int((q.get("limit") or [strings.PAGE])[0] or 0),
                int((q.get("offset") or ["0"])[0] or 0)))
        except strings.StringsError as e:
            return self._err(404, str(e))

    @get("/api/ancillaries", "/api/ancillary")
    def _get_ancillaries(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        if u.path == "/api/ancillaries":
            return self._json(ancillaries.overview(mod))
        try:
            return self._json(
                ancillaries.detail(mod, (q.get("name") or [""])[0]))
        except KeyError as e:
            return self._not_found(e)

    @get("/api/scripts")
    def _get_scripts(self, u, q):
        # 96e1: the add-ons and the Module builder
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(scripts.overview(self.registry.get(name)))

    @get("/api/voices", "/api/voices/play")
    def _get_voices(self, u, q):
        # 96e5: what a unit says, by accent, and one sound to hear
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        if u.path == "/api/voices/play":
            data = voices.sound_bytes(mod, (q.get("rel") or [""])[0])
            if data is None:
                return self._err(404, "no such sound")
            return self._send(200, data, voices.content_type(data))
        try:
            return self._json(voices.unit_view(mod, (q.get("unit") or [""])[0],
                                               (q.get("accent") or [""])[0]))
        except voices.VoiceError as e:
            return self._json({"error": e.message})

    @get("/api/raw/files", "/api/raw/file")
    def _get_raw_files(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        # describe, not get: a raw file is bytes on disk, and a mod whose
        # EDU will not parse is exactly the mod that needs this screen
        mod = self.registry.describe(name)
        if u.path == "/api/raw/files":
            return self._json(rawtext.files(mod))
        try:
            return self._json(rawtext.read(mod, (q.get("rel") or [""])[0]))
        except (rawtext.RawError, OSError) as e:
            return self._err(404, str(e))

    @get("/api/namekeys/pool")
    def _get_namekeys_pool(self, u, q):
        # 96f: a faction's first names and surnames, for the pickers
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(namekeys.faction_pool(
            self.registry.get(name), (q.get("faction") or [""])[0]))

    @get("/api/minor/pip_preview")
    def _get_minor_pip_preview(self, u, q):
        # 96f: what a new religion's drawn pip will look like, as PNG
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            blob = minorfiles.draw_pip((q.get("name") or ["?"])[0], (q.get("colour") or [""])[0],
                                       minorfiles.pip_size(mod), "PNG")
        except minorfiles.MinorError as e:
            return self._err(400, e.message)
        return self._send(200, blob, "image/png")

    @get("/api/minor", "/api/minor/record")
    def _get_minor(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        which = (q.get("tab") or ["rebels"])[0]
        try:
            if u.path == "/api/minor":
                return self._json(minorfiles.overview(mod, which))
            return self._json(minorfiles.detail(
                mod, which, (q.get("name") or [""])[0]))
        except KeyError as e:
            return self._not_found(e)

    @get("/api/traits", "/api/trait", "/api/traits/grep")
    def _get_traits(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        if u.path == "/api/traits":
            return self._json(traits.overview(mod))
        if u.path == "/api/traits/grep":
            return self._json(traits.grep(mod, (q.get("q") or [""])[0]))
        try:
            return self._json(traits.detail(mod, (q.get("name") or [""])[0]))
        except KeyError as e:
            return self._not_found(e)

    @get("/api/guilds", "/api/guild")
    def _get_guilds(self, u, q):
        # 18a. One file, both halves: the definitions and the triggers
        # that feed them, because the two cross-checks that matter -
        # points awarded to a guild nothing declares, and a guild no
        # trigger ever feeds - need both at once.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path == "/api/guilds":
                return self._json(guilds.overview(mod))
            return self._json(guilds.detail(
                mod, (q.get("name") or [""])[0]))
        except guilds.GuildError as e:
            return self._err(404, e.message)

    @get("/api/soundscripts")
    def _get_soundscripts(self, u, q):
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(soundscripts.overview(
                self.registry.get(name), (q.get("file") or ["units"])[0]))
        except soundscripts.ScriptError as e:
            return self._err(404, str(e))

    @get("/api/soundbanks")
    def _get_soundbanks(self, u, q):
        # 47a. One bank at a time: the biggest is 20,000 lines, and
        # the screen shows one of the six.
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(soundbanks.overview(
                self.registry.get(name),
                (q.get("file") or ["soldier_voice"])[0]))
        except soundbanks.SoundBankError as e:
            return self._err(404, str(e))

    @get("/api/walls", "/api/characters")
    def _get_walls(self, u, q):
        # 68 and 69. descr_walls.txt and descr_character.txt
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        m = walls if u.path == "/api/walls" else characters
        return self._json(m.overview(self.registry.get(name)))

    @get("/api/sidefiles")
    def _get_sidefiles(self, u, q):
        # 64. descr_animals, descr_standards, export_descr_advice, read whole
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        return self._json(sidefiles.overview(self.registry.get(name)))

    @get("/api/triggers/vocab")
    def _get_triggers_vocab(self, u, q):
        # the condition/event vocabulary the trigger builder draws its
        # pickers from. Generated data (dev/reference/trigger_vocab.py), not code,
        # and the same for every mod - so `mod` only adds that mod's own
        # trait / ancillary / faction names as operand suggestions.
        name = (q.get("mod") or [""])[0]
        mod = (self.registry.get(name)
               if name and name in self.registry.names() else None)
        return self._json(triggers.vocab_payload(mod))

    @get("/api/vegtext/status")
    def _get_vegtext_status(self, u, q):
        name = (q.get("mod") or [""])[0]
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(vegtext.status(self.registry.get(name)))
        except OSError as e:
            return self._json({"error": str(e)})

    @post("/api/vegtext/start")
    def _post_vegtext_start(self, u, body):
        # M2EX started on the mod with --util.vegetation_decompile;
        # the page asks /api/vegtext/status until the game is closed
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(vegtext.start(self.registry.get(name)))
        except (vegtext.VegError, OSError) as e:
            return self._json({"error": str(e)})

    @post("/api/voices/namecall/plan", "/api/voices/namecall/apply")
    def _post_voices_namecall_plan(self, u, body):
        # 96e5: a name call of the user's own, from a .wav
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            wavs = [(str(f.get("name") or "sound.wav"), _b64decode(f.get("b64") or ""))
                    for f in (body.get("files") or [])]
            p = voices.plan_name_call(mod, str(body.get("unit") or ""), str(body.get("accent") or ""),
                                      str(body.get("class") or ""), wavs)
        except (voices.VoiceError, ValueError) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})
        if u.path.endswith("/plan"):
            return self._json({"changes": p["changes"], "warnings": p["warnings"],
                               "files": [n for n, _ in p["files"]], "compiled": p["compiled"]})
        rec = voices.apply_name_call(mod, p)
        self.registry.invalidate(name)
        return self._json({"ok": True, "id": rec["id"], "changes": p["changes"]})

    @post("/api/lua/scripts", "/api/lua/save", "/api/lua/run")
    def _post_lua_scripts(self, u, body):
        # 125: the Scripts screen's Lua tab, over luaapi (the CLI's run)
        from .. import luaapi
        try:
            if u.path == "/api/lua/scripts":
                return self._json(luaapi.script_list())
            if u.path == "/api/lua/save":
                return self._json({"name": luaapi.save_script(body.get("name") or "",
                                                              body.get("text") or "").name})
            name = body.get("mod") or ""
            if name not in self.registry.names():
                return self._err(404, "unknown mod")
            out = luaapi.app_run(self.registry.get(name), body.get("name") or "",
                                 body.get("text") or "", apply=bool(body.get("apply")),
                                 args=body.get("args") or {})
            self.registry.invalidate(name)   # a preview writes and puts back, too
            return self._json(out)
        except (OSError, ValueError) as e:
            return self._json({"error": str(e)})

    @post(prefix="/api/scripts/")
    def _post_scripts(self, u, body):
        # 96e1: put in / take out an add-on; read back, save or start from an example
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return self._err(404, "unknown mod")
        mod = self.registry.get(name)
        try:
            if u.path in ("/api/scripts/addon/plan", "/api/scripts/addon/apply"):
                plan = scripts.plan_addon(mod, str(body.get("key") or ""), str(body.get("action") or "install"),
                                          body.get("values") or {})
                if u.path.endswith("/plan"):
                    return self._json({"words": plan.words()})
                rec = plan.run("addon", str(body.get("key") or ""), "\n".join(plan.words()))
                self.registry.invalidate(name)
                return self._json({"ok": True, "id": rec["id"]})
            if u.path == "/api/scripts/preview":
                return self._json(scripts.preview(mod, body.get("recipe") or {}))
            if u.path == "/api/scripts/save":
                return self._json(scripts.save_module(body.get("recipe") or {}))
            if u.path == "/api/scripts/example":
                return self._json({"recipe": scripts.example(mod, str(body.get("title") or ""))})
            return self._err(404, "unknown route")
        except (ValueError, OSError, KeyError, StopIteration) as e:
            return self._json({"error": getattr(e, "message", None) or str(e)})

    @post(
        "/api/codeview/parse", "/api/codeview/render", "/api/codeview/repair",
        "/api/codeview/tidy")
    def _post_codeview_parse(self, u, body):
        return self._json(self._codeview(u.path.rsplit("/", 1)[-1], body))

    @post("/api/strings/plan", "/api/strings/apply")
    def _post_strings_plan(self, u, body):
        return self._json(self._strings(u.path.rsplit("/", 1)[-1], body))

    @post("/api/traits/plan", "/api/traits/apply")
    def _post_traits_plan(self, u, body):
        return self._json(self._traits(u.path.rsplit("/", 1)[-1], body))

    @post("/api/ancillaries/plan", "/api/ancillaries/apply")
    def _post_ancillaries_plan(self, u, body):
        return self._json(self._ancillaries(u.path.rsplit("/", 1)[-1], body))

    @get("/api/modelspot/file")
    def _get_modelspot_file(self, u, q):
        """The part of battle_models.modeldb where reading stopped, with the marks on it."""
        name = (q.get("mod") or [None])[0]
        if not name or name not in self.registry.names():
            return self._err(404, "unknown mod")
        try:
            return self._json(modelspot.read(self.registry.describe(name)))
        except (rawtext.RawError, OSError) as e:
            return self._err(404, str(e))

    @post("/api/modelspot/plan", "/api/modelspot/apply")
    def _post_modelspot_plan(self, u, body):
        """Check an edit to that part against the whole file, or save it."""
        return self._json(self._raw(u.path.rsplit("/", 1)[-1], body, via=modelspot))

    @post("/api/raw/plan", "/api/raw/apply")
    def _post_raw_plan(self, u, body):
        return self._json(self._raw(u.path.rsplit("/", 1)[-1], body))

    @post("/api/minor/plan", "/api/minor/apply")
    def _post_minor_plan(self, u, body):
        return self._json(self._minor(u.path.rsplit("/", 1)[-1], body))

    @post("/api/guilds/plan", "/api/guilds/apply")
    def _post_guilds_plan(self, u, body):
        return self._json(self._guilds(u.path.rsplit("/", 1)[-1], body))

    @post("/api/soundscripts/plan", "/api/soundscripts/apply")
    def _post_soundscripts_plan(self, u, body):
        return self._json(self._soundbanks(u.path.rsplit("/", 1)[-1], body,
                                           soundscripts))

    @post("/api/soundbanks/plan", "/api/soundbanks/apply")
    def _post_soundbanks_plan(self, u, body):
        return self._json(self._soundbanks(u.path.rsplit("/", 1)[-1], body))

    @post(
        "/api/walls/plan", "/api/walls/apply", "/api/characters/plan",
        "/api/characters/apply")
    def _post_walls_plan(self, u, body):
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return self._json({"error": str(e)})
        m = walls if u.path.startswith("/api/walls") else characters
        plan = m.plan(mod, body)
        out = {"plan": plan.payload()}
        if u.path.endswith("/plan") or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return self._json(out)
        out.update(m.apply(plan))
        self.registry.invalidate(body["mod"])
        return self._json(out)

    @post("/api/sidefiles/plan", "/api/sidefiles/apply")
    def _post_sidefiles_plan(self, u, body):
        try:
            mod = self.registry.get(body["mod"])
        except (KeyError, OSError) as e:
            return self._json({"error": str(e)})
        plan = sidefiles.plan(mod, body)
        out = {"plan": plan.payload()}
        if u.path.endswith("/plan") or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return self._json(out)
        out.update(sidefiles.apply(plan))
        self.registry.invalidate(body["mod"])
        return self._json(out)

    @post("/api/namekeys/plan", "/api/namekeys/apply")
    def _post_namekeys_plan(self, u, body):
        return self._json(self._namekeys(u.path.rsplit("/", 1)[-1], body))

    @post("/api/renames/plan", "/api/renames/apply")
    def _post_renames_plan(self, u, body):
        return self._json(self._renames(u.path.rsplit("/", 1)[-1], body))

    @post("/api/sounds/plan")
    def _post_sounds_plan(self, u, body):
        mod = self.registry.get(body["mod"])
        return self._json(_sound_payload(
            sounds.plan_sounds(mod, sounds.ops_from_dicts(body.get("ops")))))

    @post("/api/sounds/apply")
    def _post_sounds_apply(self, u, body):
        return self._json(self._sounds_apply(body))

    # ---- what the routes above call ----
    def _codeview(self, what, body):
        """Re-read hand-edited text, re-serialise GUI edits, or repair text.

        Every answer carries the same shape as ``GET /api/codeview`` so the
        widget has one code path, and a text the parser rejects comes back as
        ``{ok: false, error, line}`` rather than an HTTP error: the page shows it
        beside the offending line and keeps the state it already had.

        The per-kind context (which mod, which entry's padding, the text last
        known good) is assembled by :func:`codeview.context` - the endpoints
        deliberately don't know what each kind needs, so a new kind adds nothing
        here. ``base`` from the request wins over the on-disk text, because after
        a hand edit the pane's own last-good text is what a repair must diff
        against.
        """
        kind = body.get("kind") or "edu"
        mod_name = body.get("mod") or ""
        # The pane may be hiding this record's comment-only lines, in which case
        # `text` is the view and `hidden` holds the rest. Everything below works
        # on the REAL text: the comments go back before a parser or a serialiser
        # ever sees it, and the answer hides them again.
        hide = bool(body.get("hide"))
        text = codeview.show_comments(kind, body.get("text") or "",
                                      body.get("hidden") or [])
        try:
            ctx = (codeview.context(kind, self.registry.get(mod_name),
                                    body.get("id") or "", body.get("culture") or "")
                   if mod_name in self.registry.names() else {})
            if body.get("base"):
                ctx = dict(ctx, base=body["base"])
            if what == "parse":
                doc = codeview.parse(kind, text, ctx)
            elif what == "repair":
                doc = codeview.repair(kind, text, ctx)
            elif what == "tidy":
                doc = codeview.tidy(kind, text, ctx)
            else:
                doc = codeview.render(kind, body.get("base") or "",
                                      body.get("edits") or {}, ctx)
        except codeview.CodeViewError as e:
            # the line the parser objected to counts the comments the pane is
            # not showing, so it is moved onto the view's numbering - pointing
            # at the wrong line is worse than pointing at none
            line = e.line
            if hide and line and what != "render":
                line = codeview.line_map(kind, text).get(line, 0) or line
            return {"ok": False, "error": e.message, "line": line}
        out = codeview.view_payload(doc, hide)
        out["ok"] = True
        return out

    def _sounds_apply(self, body):
        mod = self.registry.get(body["mod"])
        plan = sounds.plan_sounds(mod, sounds.ops_from_dicts(body.get("ops")))
        if plan.errors:
            return {"error": "; ".join(plan.errors), "plan": _sound_payload(plan)}
        log.info("VOICE  %d edit(s) in %s", len(plan.ops), mod.name)
        rec = sounds.apply_sounds(plan)
        self.registry.invalidate(body["mod"])       # files changed on disk
        _log_summary(plan.summary())
        log.info("VOICE  done id=%s", rec.get("id"))
        out = {"record": rec, "plan": _sound_payload(plan)}
        # a voice change can move the `accent` / `voice_type` lines in the EDU,
        # so clear the unit-text cache here too
        if _strings_bin_wanted(body):
            _clear_cache(mod.root, out, rec, mod.name)
        return out

    def _strings(self, action, body):
        """Preview or write one ``*.strings.bin``.

        Same plan-then-apply shape as every other editor, so the page can show
        exactly what a save would do before it does it. A file or row this mod
        does not have comes back as ``{error}`` rather than an HTTP failure -
        the browser is showing a list that may be a moment out of date.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = strings.plan(mod, body)
        except strings.StringsError as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        if not plan.data:
            out["error"] = "nothing to change"
            return out
        out["record"] = strings.apply(plan)
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    def _traits(self, action, body):
        """Preview or write one trait, its triggers and its text keys together.

        Same plan-then-apply shape as every other editor. A save here can touch
        the EDCT twice over (the trait block and the triggers hundreds of lines
        below it) and ``export_VnVs.txt`` as well - one job, one backup set, one
        undo, because half of it landing is a mod that crashes.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = traits.plan(mod, body)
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
        out.update(traits.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    def _guilds(self, action, body):
        """Preview or write one guild and the triggers that feed it.

        The traits handler's shape, because it is the same job over the same
        two-halves-of-one-file grammar: the block and the triggers hundreds of
        lines below it go into one backup set and come back on one undo.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = guilds.plan(mod, body)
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
        out.update(guilds.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    def _soundbanks(self, action, body, module=None):
        """Preview or write one of the six export sound banks, or (47b) one of
        the sound scripts: the two modules share a plan's shape."""
        module = module or soundbanks
        try:
            mod = self.registry.get(body["mod"])
            plan = module.plan(mod, body)
        except (KeyError, OSError, ValueError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        if not plan.text:
            out["error"] = "nothing to change"
            return out
        out["record"] = module.apply(plan)
        self.registry.invalidate(body["mod"])
        return out

    def _namekeys(self, action, body):
        """Preview or write the text a new region or a new character needs (19a).

        Two subjects and one handler, because both are the same sentence: a
        record exists and the words the player reads for it do not. ``what``
        says which - ``region_names`` is one file, ``name_pool`` is two written
        together, and either way it is one undo entry for one visible action.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = namekeys.plan(mod, body)
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(namekeys.apply(plan))
        self.registry.invalidate(body["mod"])       # the files changed on disk
        return out

    def _renames(self, action, body):
        """Preview or write a rename of a province, a settlement or a faction (19b).

        One handler for all three because they are one engine: the name is the
        identity, the files that point at it are found by asking each file's own
        parser which of its lines may hold one, and the campaign script is
        reported line by line and never written. ``subject`` says which.

        The preview is the whole point of the split - a faction rename in a real
        mod rewrites twenty-four files and four thousand lines, and nobody should
        be asked to agree to that without seeing the list first.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = renames.plan(mod, body)
        except (KeyError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(renames.apply(plan))
        self.registry.invalidate(body["mod"])       # the whole mod changed
        return out

    def _ancillaries(self, action, body):
        """Preview or write one ancillary, its triggers and its text keys together.

        The traits handler with one word changed - the two editors share their
        request shape because they share their file format.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = ancillaries.plan(mod, body)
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
        out.update(ancillaries.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    def _minor(self, action, body):
        """Preview or write one record of one of the five small campaign files.

        The ancillaries handler with a tab on it. What is different is on the
        other side: a religion's save writes four files, so ``plan`` is what says
        which - and all four ride one backup set, because a religion that reaches
        three of them is a religion that half exists.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = minorfiles.plan(mod, body)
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
        out.update(minorfiles.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out
