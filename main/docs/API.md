# API

Every address the local server answers, by area. Written by
`python -m unittransfer.routes.apidoc` from the code: change the route, run it,
commit both. How a route is written is in `unittransfer/routes/table.py`; what the
larger ones take and answer is in [API_DETAILS.md](API_DETAILS.md).

- The server listens on 127.0.0.1 and answers the toolkit's own page only
  (`unittransfer/origin.py`): another site's request gets a 403.
- GET takes a query, POST a JSON object. `mod` is a mod's name as `/api/mods` lists it.
- An answer is JSON unless it is a picture or a file. A refusal is
  `{"error": "a sentence for the person"}` with a 4xx status; a 409 with a
  `repair` key can be mended through `/api/repair_file`.
- `.../plan` answers what would be written and writes nothing; `.../apply` writes
  it, backed up and in the log with an Undo.
- A long job takes a `job` name of the page's choosing, polled at
  `/api/progress?job=`.

## pages

The page itself: index.html, its scripts, pictures and translations.

| | Address | |
|---|---|---|
| GET | `/`<br>`/index.html` |  |
| GET | `/js/...` |  |
| GET | `/vendor/...` | 125: third-party files the page loads on demand (CodeMirror 5) |
| GET | `/favicon.ico` | 2026-11-26: Jopero's icon, which a browser asks for on its own |
| GET | `/img/...` | 2026-11-24: the card maker's experience and unit count overlay |
| GET | `/whatsnew/...` | What's new: the release notes as pages, and their pictures (dev/release/whatsnew.py) |
| GET | `/lua/guide.html` | 125: the Lua scripts guide, which also opens on its own from web/lua/ |
| GET | `/i18n/...` |  |
| GET | `/api/i18n/words` | 96f: every word of the tool for a translator, as <tag>.json |
| GET | `/i18n/catalogue.js` | Phase 88: English and the interface language's catalogue, loaded before any module so every string is there at once |
| GET | `/preview_image` | Preview of a file the user just picked in the native browse dialog - it lives outside the mod, so /icon (mod + unit) can't reach it |

## system

The running toolkit: settings, updates, progress, restart, reports, file dialogs.

| | Address | |
|---|---|---|
| GET | `/api/ping` | Identifies an already-running instance to a second launch - and identifies WHICH build it is |
| GET | `/api/updates` |  |
| GET | `/api/settings` |  |
| GET | `/api/kept` | What the page remembers between visits, all of it: ``{key: text}`` |
| POST | `/api/kept` | Remember what is in ``set``: a text under its key, or null to forget it |
| GET | `/api/progress` |  |
| GET | `/api/gamelog`<br>`/api/modreport`<br>`/api/modreport/files`<br>`/api/rehearse/sets` | 96e2: the game's own log explained |
| GET | `/api/report` |  |
| GET | `/api/graphics` | the cards and their drivers, for a 3D view that stayed blank (gl3d.js) |
| GET | `/api/report/answers` |  |
| GET | `/api/diag` |  |
| POST | `/api/activity` |  |
| POST | `/api/updates/check`<br>`/api/updates/settings` |  |
| POST | `/api/settings` |  |
| POST | `/api/browse_folder` | a browser page can't hand back a real filesystem path from its own file input, so pop the OS's native folder dialog instead - the server IS this machine, unlike a normal web app |
| POST | `/api/reveal` | "Open file location" |
| POST | `/api/open_at` | "Open in editor" on a Lua line a trait or ancillary screen lists |
| POST | `/api/report` | a problem report or an idea, saved, and sent where an address is set (report.py) |
| POST | `/api/report/reply` |  |
| POST | `/api/report/seen` |  |
| POST | `/api/browse_file` | same reason as browse_folder: the editor needs a real path to the .mesh/.texture being imported, which a file input can't give |
| POST | `/api/browse_save` | …and the other direction, for writing a unit pack out |
| POST | `/api/progress/cancel` |  |
| POST | `/api/restart` | "Keep the console window open" is read once, at launch, so a session that is already running cannot grow a console - which is why ticking the box looked like it did nothing |
| POST | `/api/quit` |  |

## mods

Mods as a whole: the list, their folders, health, the change log and Undo.

| | Address | |
|---|---|---|
| GET | `/api/detect_med2_root` | explicit re-lookup for the Settings "Auto-detect" button, on demand rather than only as an initial prefill |
| GET | `/api/detect_rome_root` |  |
| GET | `/api/mods` | `m2ex` comes off the settings table by path, not off a parsed mod: this list is the header dropdown and it has to answer before anything is read |
| GET | `/api/dirs` |  |
| GET | `/api/health` | Phase 54: every fast validator, one list |
| GET | `/api/changes` |  |
| GET | `/api/changes/export` |  |
| GET | `/api/project/campaign` | 71, D12: one campaign's map project, at its data/ paths |
| GET | `/api/changes/files` | the changed files themselves, at their data/ paths, for anyone |
| GET | `/api/file` | 62, B3: any one file under data/, as it is on disk |
| GET | `/api/mod_files` |  |
| GET | `/api/log` |  |
| POST | `/api/eop_dirs` |  |
| POST | `/api/m2ex` |  |
| POST | `/api/rehearse` | 96e2: a change set's port rehearsed on a copy, every check run |
| POST | `/api/modfork/plan`<br>`/api/modfork` | 96e7: a new mod folder, its unchanged files hard links |
| POST | `/api/project/load_plan`<br>`/api/project/load_apply` | 71, D12: any zip laid out under data/, into the mod, one Undo |
| POST | `/api/file/put_plan`<br>`/api/file/put_apply` | 62, B3: one file into the mod, replacing or adding, one Undo |
| POST | `/api/changes/...` |  |
| POST | `/api/undo` |  |
| POST | `/api/repair_file` | the mend a 409 offered (Mod._read_required): only the modeldb knows one so far |
| POST | `/api/revert` |  |
| GET | `/api/packfiles/list` | The files in the archives a mod reads, a page at a time |
| POST | `/api/packfiles/plan`<br>`/api/packfiles/apply`<br>`/api/packfiles/file` | Files out of the archives, into the mod (one Undo) or a folder |

## units

The unit editor: the unit list, edits, marks, mounts, Unit Sheets, the library.

| | Address | |
|---|---|---|
| GET | `/api/units` |  |
| GET | `/api/units/unused` |  |
| GET | `/api/units/unrecruitable` |  |
| GET | `/api/units/lookalike` |  |
| GET | `/api/unit_models` | Every battle-model entry this unit is affiliated with, and the folder each one's files live in - what the composer's "battle-model entries only" mode ticks off (see transfer.unit_model_index) |
| GET | `/api/unit_fields` |  |
| GET | `/api/edu_vocab` | what the guided field editor puts in its drop-downs: the engine's fixed sets plus everything THIS mod defines or uses |
| GET | `/api/edit/unit` | everything the unit editor needs for one unit: EDU fields, localisation, and each battle-model entry it points at |
| GET | `/api/units/typical` | 96f: the usual unit of a kind, to start a new unit from |
| GET | `/api/edu/order` |  |
| GET | `/api/mounts` |  |
| POST | `/api/builder/...` |  |
| POST | `/api/unit_sheets/...` |  |
| POST | `/api/units/bulk_stats/stats` |  |
| POST | `/api/units/bulk_stats/plan`<br>`/api/units/bulk_stats/apply` | 2026-12-09: the Unit Editor's bulk stats, the ticked units' numeric stats set, added to, multiplied or moved by a percent |
| POST | `/api/edit/model_folder` | "do all this entry's files live in one folder, and who else would a move affect" - answered before the user commits to it |
| POST | `/api/edit/plan` |  |
| POST | `/api/edit/apply` |  |
| POST | `/api/library/plan`<br>`/api/library/gather`<br>`/api/library/check`<br>`/api/library/remove` |  |
| POST | `/api/marks/set`<br>`/api/marks/plan`<br>`/api/marks/apply` |  |
| POST | `/api/units/delete_unused` |  |
| POST | `/api/units/delete` |  |
| POST | `/api/mounts/plan`<br>`/api/mounts/apply` |  |
| POST | `/api/edu/sort/plan`<br>`/api/edu/sort/apply` |  |

## transfers

Moving things between mods: unit transfer, traits and ancillaries, unit packs.

| | Address | |
|---|---|---|
| GET | `/api/base_fields` | Fields the unit would have AFTER inheriting from a destination base unit - so the editor shows what will actually be written |
| GET | `/api/port` |  |
| POST | `/api/port/plan`<br>`/api/port/apply` |  |
| POST | `/api/pack/...` |  |
| POST | `/api/plan` |  |
| POST | `/api/apply` |  |

## models

Battle models: the modeldb, the 3D viewer, animations, textures, sprites.

| | Address | |
|---|---|---|
| GET | `/api/bmdb/entries`<br>`/api/bmdb/entry`<br>`/api/bmdb/audit`<br>`/api/bmdb/skeletons`<br>`/api/bmdb/ownership`<br>`/api/bmdb/recheck`<br>`/api/bmdb/dupes` |  |
| GET | `/api/testudo` |  |
| GET | `/api/packs/housekeeping` | 85: what the mod's animation packs hold that nothing plays |
| GET | `/api/packs/duplicates`<br>`/api/packs/duplicates/compare` | 101h: one path holding different animations, one animation under several paths |
| GET | `/api/sprites` |  |
| GET | `/api/model`<br>`/api/model/geometry`<br>`/model_texture`<br>`/api/model/anims`<br>`/api/model/anim`<br>`/api/model/export`<br>`/api/model/mounts`<br>`/api/model/compare`<br>`/api/model/loose`<br>`/api/model/loose/textures`<br>`/api/model/folder`<br>`/api/model/engine`<br>`/api/model/engine_geometry` |  |
| GET | `/api/model/skeleton_names` | 86: the skeletons another mod's pack holds, to port one |
| GET | `/api/model/foot_set` | 2026-11-25: a rider off his horse, on the foot skeleton that carries his weapon (animview.foot_skeleton), as a set to play |
| GET | `/api/model/weapon_rest/parts` | 128h: a model entry's parts, the bone each follows, its weapon skeletons |
| GET | `/api/model/skeleton_bones` | 128g: a skeleton's bones, for the kitbash panel's bone map |
| GET | `/api/model/kit_names` | 128g: the kits made in this mod, to add to |
| GET | `/api/model/slot_names` | every action slot a skeleton has, named, and the presets, for the kitbash panel |
| GET | `/api/anim/projects`<br>`/api/anim/project` | 149g: the keyframe editor's keys, kept as files |
| POST | `/api/anim/project/save`<br>`/api/anim/project/delete` |  |
| POST | `/api/bmdb/organise_suggest`<br>`/api/bmdb/organise_plan`<br>`/api/bmdb/organise_apply` | 130h part two: battle model files put into folders, by faction or by hand |
| POST | `/api/bmdb/texture_dupes_plan`<br>`/api/bmdb/texture_dupes_apply` | 130h: the modeldb's byte-identical textures made one |
| POST | `/api/normals/plan`<br>`/api/normals/apply` | 130g: an entry's normal maps made again from its colour sheets |
| POST | `/api/texconv/plan`<br>`/api/texconv/apply` | 130k: a folder of pictures to .texture, or .texture back |
| POST | `/api/modeltext/convert` | an M2EX mod's battle models from its .modeldb into descr_model_battle.txt, and its caps line switched to it |
| POST | `/api/model/folder/import/scan`<br>`/api/model/folder/import/plan`<br>`/api/model/folder/import/apply` | a Blender export's models into a mod (folderimport.py), one edit record, so My Changes shows it and Undo takes it back |
| POST | `/api/model/folder/cards` |  |
| POST | `/api/bmdb/plan` |  |
| POST | `/api/bmdb/apply` |  |
| POST | `/api/bmdb/ownership_plan`<br>`/api/bmdb/ownership_apply` |  |
| POST | `/api/bmdb/dupes_plan`<br>`/api/bmdb/dupes_apply` |  |
| POST | `/api/bmdb/cleanup_plan` |  |
| POST | `/api/bmdb/cleanup_apply` |  |
| POST | `/api/bmdb/recheck_revert` |  |
| POST | `/api/convert/texture` | 57b: a local file in, the other format out - nothing touches a mod |
| POST | `/api/model/anim/preview`<br>`/api/model/anim/save_plan`<br>`/api/model/anim/save_apply` |  |
| POST | `/api/model/anim/pack_preview`<br>`/api/model/anim/pack_plan`<br>`/api/model/anim/pack_apply`<br>`/api/model/anim/bring_plan`<br>`/api/model/anim/bring_apply`<br>`/api/model/skeleton/port_plan`<br>`/api/model/skeleton/port_apply` | 86: an edit saved into the pack, another mod's animation put in a slot, and a skeleton ported on its own |
| POST | `/api/model/weapon_rest/plan`<br>`/api/model/weapon_rest/apply` | 128h: a weapon part hidden at rest, shown where its actions bring it back |
| POST | `/api/model/anim/own_packs_plan`<br>`/api/model/anim/own_packs_apply` | 2026-12-14: a mod on the base game's packs given its own, so an action can be edited and saved into them |
| POST | `/api/model/skeleton/kit_plan`<br>`/api/model/skeleton/kit_preview`<br>`/api/model/skeleton/kit_apply` | a new skeleton kitbashed from a base, other skeletons' slots and cleared slots |
| POST | `/api/stretch/plan`<br>`/api/stretch/start`<br>`/api/stretch/status`<br>`/api/stretch/stop` | 141: battle settlements made wider, built first, then written as one job |
| POST | `/api/battle_settlements/view`<br>`/api/battle_settlements/plan`<br>`/api/battle_settlements/apply` | whose towns and castles each faction fights in, and giving it another's |
| POST | `/api/boiling_oil/plan`<br>`/api/boiling_oil/apply` | boiling oil over the gates, for a mod that has none |
| POST | `/api/testudo/plan`<br>`/api/testudo/apply`<br>`/api/testudo/preview` | a shield wall and a roof of shields for the units picked, one job |
| POST | `/api/testudo/explained` | how it is done that way, with the lines and the script, to read or to do by hand |
| POST | `/api/testudo/settings` | the numbers every testudo of the mod shares, for the units that have one already |
| POST | `/api/packs/duplicates/apply` | 101h: the chosen copies and merged paths, one logged job |
| POST | `/api/packs/compact`<br>`/api/packs/forget` | 85: the animation packs written again holding only what is played, as a logged job |
| POST | `/api/sprites/...` |  |

## armory

Armory Studio.

| | Address | |
|---|---|---|
| GET | `/api/armory/...` |  |
| POST | `/api/armory/install/folder` |  |
| POST | `/api/armory/project` |  |
| POST | `/api/armory/sessions` | 99o: saved sessions, and a revert to a backup |
| POST | `/api/armory/closed` |  |
| POST | `/api/armory/transfer_weights` |  |
| POST | `/api/armory/sheet/edit`<br>`/api/armory/sheet/copy`<br>`/api/armory/sheet/export` | 100l: a sheet out to edit (a PNG copy, opened in the user's program), a copy to wear, or written in another format |
| POST | `/api/armory/optimize` | 100n: the Quick Cleanup addon's steps, per piece |
| POST | `/api/armory/lit_maps` | each object's colour, spec and normal map, for the viewport's live bake light |
| POST | `/api/armory/cycles_look` | the Keyforce Cycles bake's light for the viewport: measured in a hidden Blender once, then the payload (cycleslook.py) |
| POST | `/api/armory/lit` | the pre-rendered bake: a lit colour texture per source texture |
| POST | `/api/armory/keyforce/start`<br>`/api/armory/keyforce/status`<br>`/api/armory/keyforce/stop`<br>`/api/armory/keyforce/blender`<br>`/api/armory/keyforce/objects` | Keyforce Tools' Cycles bake of a TpacTool export, in a hidden Blender |
| POST | `/api/armory/rig_bones` | 100b: every vertex of the chosen objects on one or two bones |
| POST | `/api/armory/flagbearer` | 2026-12-08: the left forearm bent forward at the elbow, the hand and the flag on bone_Lelbow |
| POST | `/api/armory/presets` |  |
| POST | `/api/armory/keys` |  |
| POST | `/api/armory/allow_texture` |  |
| POST | `/api/armory/cards/reveal` | 2026-11-24: Open file location for a card the maker saved |
| POST | `/api/armory/poses/save` |  |
| POST | `/api/armory/poses/delete` |  |
| POST | `/api/armory/card_presets/save`<br>`/api/armory/card_presets/delete`<br>`/api/armory/card_presets/plan` | 129a/b: a preset kept or dropped, and the units a run makes cards for |
| POST | `/api/armory/cards/paths` | 129d: the .tga each gallery card was saved as, for the edit door |
| POST | `/api/armory/cards/save` | 95m: a card the maker drew, as the game reads it |
| POST | `/api/armory/library` | 95l: the library as the page edited it (names, notes, collections) |
| POST | `/api/armory/library/add` |  |
| POST | `/api/armory/install/plan`<br>`/api/armory/install/apply` | 95k: the baked model into a mod, through the edit and transfer doors, so My Changes shows it and Undo takes it back |
| POST | `/api/armory/engine/plan`<br>`/api/armory/engine/apply` | 2026-12-05: the bake as a siege engine's normal model, or a new engine copied from one (armengine.py) |
| POST | `/api/armory/swap/look`<br>`/api/armory/swap/plan`<br>`/api/armory/swap/apply` | 138: a weapon from one model into another's hands |
| POST | `/api/armory/reskin/plan`<br>`/api/armory/reskin/apply` | 2026-12-05: Reskin mode - the dyed texture saved as the chosen factions' skin of the entry |
| POST | `/api/armory/strat/plan`<br>`/api/armory/strat/apply` | 2026-12-04: the bake as a campaign map model (stratbuild.py, the Blender kit's strat pipeline), optionally worn by a faction's generals or captains (descr_character.txt's first strat_model) |
| POST | `/api/armory/check`<br>`/api/armory/uv`<br>`/api/armory/bake`<br>`/api/armory/bake_preview`<br>`/api/armory/uv_source`<br>`/api/armory/faction_skins` | 95i: the export's check, UV menu and bake, each on the project as the page holds it |

## art

Pictures: unit cards, building art, symbols, banners and flags.

| | Address | |
|---|---|---|
| GET | `/api/mod_logo` | the picture on a mod's Home card (modlogo.py) |
| GET | `/api/cards/audit` | Every unit card and info card in the mod, grouped by the dictionary they belong to - see :mod:`unittransfer.cards` |
| GET | `/api/artbrowse`<br>`/api/artbrowse/files` | 96f: every picture in the mod, kind by kind |
| GET | `/api/menusheets`<br>`/api/menusheets/page` | 96f: the menus' sprite sheets, page by page and culture by culture |
| GET | `/api/battleflags` | 65 |
| GET | `/building_icon` |  |
| GET | `/icon` |  |
| POST | `/api/image/plan`<br>`/api/image/replace`<br>`/api/image/reveal` | "Replace this picture" for any art the page shows |
| POST | `/api/emblem/plan`<br>`/api/emblem/apply` | 96e6: a faction's whole emblem set from one picture |
| POST | `/api/menusheets/replace` | 96f: a picture painted into one sprite's box on one culture's page |
| POST | `/api/bannermaker/plan`<br>`/api/bannermaker/apply` | 96e6: a faction's battle banners painted new |
| POST | `/api/artrecolour/plan`<br>`/api/artrecolour/apply`<br>`/api/artrecolour/sample` | 96e6: a faction's pictures moved from one pair of colours to another |
| POST | `/api/cards/plan` |  |
| POST | `/api/cards/apply` |  |
| POST | `/api/battleflags/plan`<br>`/api/battleflags/apply` |  |

## factions

Factions: the roster, adding and auditing one, families, hero abilities.

| | Address | |
|---|---|---|
| GET | `/api/family`<br>`/api/portraits` | 96e3: a faction's family tree |
| GET | `/api/factions/export_zip` | 56, M12: every faction file, and the art of the slots asked for |
| GET | `/api/factions/bring_list` | 96f: what another mod has to bring, and what each is made on here |
| GET | `/api/factions/start_towns` | the towns Add a Faction may start its faction in (factionstart.towns) |
| GET | `/api/radar`<br>`/api/radar/png` |  |
| GET | `/api/factions/culture_preview` | 96f: the units gained and lost, and the buildings in its towns no longer buildable, if this faction's culture changes |
| GET | `/api/factions/audit` |  |
| GET | `/api/factions`<br>`/api/faction` |  |
| GET | `/api/charmodels` |  |
| GET | `/api/heroabilities`<br>`/api/areaeffects` | 66 and 67 |
| GET | `/api/factionsites` | 63 |
| POST | `/api/radar/apply` |  |
| POST | `/api/family/plan`<br>`/api/family/apply`<br>`/api/family/portrait`<br>`/api/portraits/add` | 96e3: family edits, a portrait of one's own, new portraits for a pool |
| POST | `/api/factions/plan`<br>`/api/factions/apply` |  |
| POST | `/api/factions/clone_plan`<br>`/api/factions/clone_apply` |  |
| POST | `/api/factions/repair_plan`<br>`/api/factions/repair_apply` |  |
| POST | `/api/heroabilities/plan`<br>`/api/heroabilities/apply`<br>`/api/areaeffects/plan`<br>`/api/areaeffects/apply` |  |
| POST | `/api/factionsites/plan`<br>`/api/factionsites/apply` |  |
| GET | `/api/factions/armies` | The starting regiments of units a faction does not own, and its own unit for each |
| POST | `/api/factions/armies/plan`<br>`/api/factions/armies/apply` | Those regiments changed to the faction's own units, one Undo for all of them |

## textfiles

The mod's text files: strings, traits, guilds, scripts, sounds, raw text.

| | Address | |
|---|---|---|
| GET | `/api/codeview` | the raw text of one record plus its field->line map, for the side-by-side code view |
| GET | `/api/sounds` |  |
| GET | `/api/strings`<br>`/api/strings/entries` |  |
| GET | `/api/ancillaries`<br>`/api/ancillary` |  |
| GET | `/api/scripts` | 96e1: the add-ons and the Module builder |
| GET | `/api/voices`<br>`/api/voices/play` | 96e5: what a unit says, by accent, and one sound to hear |
| GET | `/api/raw/files`<br>`/api/raw/file` |  |
| GET | `/api/namekeys/pool` | 96f: a faction's first names and surnames, for the pickers |
| GET | `/api/minor/pip_preview` | 96f: what a new religion's drawn pip will look like, as PNG |
| GET | `/api/minor`<br>`/api/minor/record` |  |
| GET | `/api/traits`<br>`/api/trait`<br>`/api/traits/grep` |  |
| GET | `/api/guilds`<br>`/api/guild` | 18a |
| GET | `/api/soundscripts` |  |
| GET | `/api/soundbanks` | 47a |
| GET | `/api/walls`<br>`/api/characters` | 68 and 69 |
| GET | `/api/sidefiles` | 64 |
| GET | `/api/triggers/vocab` | the condition/event vocabulary the trigger builder draws its pickers from |
| GET | `/api/vegtext/status` |  |
| POST | `/api/vegtext/start` | M2EX started on the mod with --util.vegetation_decompile |
| POST | `/api/voices/namecall/plan`<br>`/api/voices/namecall/apply` | 96e5: a name call of the user's own, from a .wav |
| POST | `/api/lua/scripts`<br>`/api/lua/save`<br>`/api/lua/run` | 125: the Scripts screen's Lua tab, over luaapi (the CLI's run) |
| POST | `/api/scripts/...` | 96e1: put in / take out an add-on |
| POST | `/api/codeview/parse`<br>`/api/codeview/render`<br>`/api/codeview/repair`<br>`/api/codeview/tidy` |  |
| POST | `/api/strings/plan`<br>`/api/strings/apply` |  |
| POST | `/api/traits/plan`<br>`/api/traits/apply` |  |
| POST | `/api/ancillaries/plan`<br>`/api/ancillaries/apply` |  |
| GET | `/api/modelspot/file` | The part of battle_models.modeldb where reading stopped, with the marks on it |
| POST | `/api/modelspot/plan`<br>`/api/modelspot/apply` | Check an edit to that part against the whole file, or save it |
| POST | `/api/raw/plan`<br>`/api/raw/apply` |  |
| POST | `/api/minor/plan`<br>`/api/minor/apply` |  |
| POST | `/api/guilds/plan`<br>`/api/guilds/apply` |  |
| POST | `/api/soundscripts/plan`<br>`/api/soundscripts/apply` |  |
| POST | `/api/soundbanks/plan`<br>`/api/soundbanks/apply` |  |
| POST | `/api/walls/plan`<br>`/api/walls/apply`<br>`/api/characters/plan`<br>`/api/characters/apply` |  |
| POST | `/api/sidefiles/plan`<br>`/api/sidefiles/apply` |  |
| POST | `/api/namekeys/plan`<br>`/api/namekeys/apply` |  |
| POST | `/api/renames/plan`<br>`/api/renames/apply` |  |
| POST | `/api/sounds/plan` |  |
| POST | `/api/sounds/apply` |  |

## campaign

Campaigns: creating and importing them, events, mercenaries, settlements.

| | Address | |
|---|---|---|
| GET | `/api/campscript` |  |
| GET | `/api/mercpools` | 32a |
| GET | `/api/campdb` | 38 |
| GET | `/api/settlemech` | 59 |
| GET | `/api/campfiles/descriptions`<br>`/api/campfiles/movies`<br>`/api/campfiles/mercenaries` | 18a |
| GET | `/api/campevents/events`<br>`/api/campevents/disasters` | 18b |
| GET | `/api/settlemodel`<br>`/api/settlemodel/models` | 74 |
| GET | `/api/campimport` | 73, M7 |
| GET | `/api/campnew` | 24, M15 |
| POST | `/api/campscript/plan`<br>`/api/campscript/apply` |  |
| POST | `/api/mercpools/plan`<br>`/api/mercpools/apply` |  |
| POST | `/api/settlemech/plan`<br>`/api/settlemech/apply` |  |
| POST | `/api/campdb/plan`<br>`/api/campdb/apply` |  |
| POST | `/api/campfiles/plan`<br>`/api/campfiles/apply` |  |
| POST | `/api/campevents/plan`<br>`/api/campevents/apply` |  |
| POST | `/api/settlemodel/plan`<br>`/api/settlemodel/apply` |  |
| POST | `/api/campimport/plan`<br>`/api/campimport/apply` |  |
| POST | `/api/campnew/plan`<br>`/api/campnew/apply` |  |

## maps

The campaign map: view, paint, generate, OpenStreetMap, strat models.

| | Address | |
|---|---|---|
| GET | `/api/stratmap/entries`<br>`/api/stratmap/entry`<br>`/api/stratmap/audit` | The strat-map half of the same job: descr_model_strat.txt and data/models_strat, rather than the modeldb and unit_models |
| GET | `/api/mapdraw`<br>`/api/mapdraw/png` | 96f: a faction's select-screen map drawn from the campaign map |
| GET | `/api/map/models`<br>`/api/map/model`<br>`/api/map/model/geometry`<br>`/api/map/model/anims` | 16k, and ahead of _map_route on purpose: a strat model is a file in the mod, not a layer of a map, and a mod that ships models and no map of its own should still preview them |
| GET | `/api/map/strat_scene` | 97d: which strat model stands for each character, settlement, fort and watchtower, for the 3D campaign map |
| GET | `/api/osm`<br>`/api/osm/search`<br>`/api/osm/chunks` |  |
| GET | `/api/osm/world` | 87a |
| GET | `/api/osm/tile/...` |  |
| GET | `/api/osm/bundle` |  |
| GET | `/api/osm/picture` |  |
| GET | `/api/mapgen` | 27 |
| GET | `/api/mapnew` | 26b |
| GET | `/api/map...` |  |
| POST | `/api/mapdraw/apply` |  |
| POST | `/api/stratmap/cleanup_plan` |  |
| POST | `/api/stratmap/cleanup_apply` |  |
| POST | `/api/map/plan`<br>`/api/map/apply` |  |
| POST | `/api/map/region_start`<br>`/api/map/region_cancel`<br>`/api/map/region_vocab`<br>`/api/map/recolour`<br>`/api/map/recolour_cancel`<br>`/api/map/osm_coast`<br>`/api/map/osm_boundary`<br>`/api/map/osm_water`<br>`/api/map/paint...` |  |
| POST | `/api/map/settlement_plan`<br>`/api/map/settlement_apply` |  |
| POST | `/api/map/settlement_typical` | 139: what a settlement of this kind and size starts with here |
| POST | `/api/map/character_plan`<br>`/api/map/character_apply` |  |
| POST | `/api/map/rebel_fill_plan`<br>`/api/map/rebel_fill_apply` |  |
| POST | `/api/map/horde_plan`<br>`/api/map/horde_apply` |  |
| POST | `/api/map/object_plan`<br>`/api/map/object_apply` |  |
| POST | `/api/map/campaign_plan`<br>`/api/map/campaign_apply` |  |
| POST | `/api/map/wins_plan`<br>`/api/map/wins_apply` |  |
| POST | `/api/map/region_delete_plan`<br>`/api/map/region_delete_apply` |  |
| POST | `/api/map/spawn_export` |  |
| POST | `/api/map/rebel_plan`<br>`/api/map/rebel_apply` |  |
| POST | `/api/map/climate_plan`<br>`/api/map/climate_apply` |  |
| POST | `/api/osm/box`<br>`/api/osm/coast`<br>`/api/osm/water` |  |
| POST | `/api/osm/historic` |  |
| POST | `/api/osm/refetch` |  |
| POST | `/api/mapnew/plan`<br>`/api/mapnew/apply` |  |
| POST | `/api/map/query`<br>`/api/map/export` |  |
| POST | `/api/map/fe_view`<br>`/api/map/fe_export` |  |
| POST | `/api/map/baseline`<br>`/api/map/fix_plan`<br>`/api/map/fix_apply` |  |
| POST | `/api/map/resize_plan`<br>`/api/map/resize_apply` |  |
| POST | `/api/map/gen_area` | the land no region claims, for the generators' rectangle |
| POST | `/api/map/gen_plan`<br>`/api/map/gen_apply` |  |

## buildings

The building editor and importing buildings from another mod.

| | Address | |
|---|---|---|
| GET | `/api/buildings`<br>`/api/building`<br>`/api/buildings/checks`<br>`/api/buildings/unit`<br>`/api/buildings/variants`<br>`/api/buildings/affected`<br>`/api/buildings/discounts` |  |
| GET | `/api/edbimport/lines` | 76 |
| POST | `/api/edbimport/plan`<br>`/api/edbimport/apply` |  |
| POST | `/api/buildings/plan` |  |
| POST | `/api/buildings/apply` |  |
| POST | `/api/buildings/art/plan`<br>`/api/buildings/art/apply`<br>`/api/buildings/art/sources` | one level's pictures copied into other cultures, from this mod, another mod or the game's own art (packs included) |
| POST | `/api/buildings/hidden/plan`<br>`/api/buildings/hidden/apply` |  |
| POST | `/api/buildings/ownership` | asked on demand rather than baked into /api/building: it needs the heavy modeldb parse, and only the clause editor wants it |
