# Modules

Every module by area, in the first sentence of its own docstring. Written by
`python dev/docs/module_map.py`; the areas are set there. How the pieces work
together is in [ARCHITECTURE.md](ARCHITECTURE.md), the traps of single modules in
[MODULE_NOTES.md](MODULE_NOTES.md).

## The server

| Module | |
|---|---|
| `server.py` | The toolkit's local web server: one request in, one answer out |
| `origin.py` | Is this request from the toolkit's own page? |
| `webstate.py` | What the server's parts share: where the page is, whether anybody still has it open, how far the long jobs have got, and the compiled text cache after a save |
| `kept.py` | What the page remembers between visits: card maker sessions, the folders exported to, which sections are folded, a keyframe draft |
| `registry.py` | The mods the server knows, each read once and kept until its files change |
| `payloads.py` | Plans, units and log entries in the shape the page draws them in |
| `startup.py` | Startup preflight, icon prewarming, and the two-process launch |
| `updater.py` | Official-release checks and verified, deferred portable updates |
| `update_worker.py` | Transactional portable-update worker |
| `report.py` | A problem report: the user's notes, what the page logged, the model, and the server's log, in one zip - kept in `config/reports/` and, where an address is set, sent to ... |
| `folder_dialog.py` | Native Windows folder-picker dialog for the Settings "Browse..." button |

## Mods, saves and the log

| Module | |
|---|---|
| `mod.py` | Mod abstraction: locate the data files of one M2TW mod and lazily parse them |
| `config.py` | Persistent settings + transfer log for the Unit Transfer tool |
| `logutil.py` | Logging for the Unit Transfer server |
| `i18n.py` | The interface language (Phase 88) |
| `modflags.py` | Per-mod flags: whether the mod runs on **M2TWEOP**, on **M2EX**, or on both |
| `modlogo.py` | The picture that stands for a mod on its Home card |
| `modfork.py` | Make a new mod folder from an installed mod, or from the plain game |
| `modfiles.py` | What one mod actually has on disk, per module - the Home page's readiness matrix |
| `modreport.py` | Everything in a mod, by category, in one report to read or share (96e2) |
| `changesets.py` | Change sets: your edits to a mod, recorded, and ported onto its next version |
| `cleaner.py` | Keep the localisation cache M2TW reads in step, after a job has edited a mod |
| `fileswap.py` | One file out of a mod, or one file into it (Phase 62, B3) |
| `projectzip.py` | A campaign as a zip, and any `data/` zip loaded back into a mod (Phase 71, D12) |
| `gamepack.py` | The base game's `packs/*.pack`, read without unpacking them (Phase 98f) |
| `packfiles.py` | Unpack files out of the game's `.pack` archives |
| `vanilla.py` | The game's own copy of a data file, for the vanilla value beside a rule (96e7) |
| `engines.py` | Parsers for the siege-engine files: `descr_engines.txt`, `descr_mounted_engines.txt` and `descr_engine_skeleton.txt` |
| `eop.py` | EOP units: EDU blocks that live *outside* export_descr_unit.txt |
| `rawtext.py` | A raw text editor for the files the toolkit reads (Phase 21, D11) |
| `modelspot.py` | The place where battle_models.modeldb stopped reading, to be mended by hand |
| `codeview.py` | Code View - the server half of "the GUI and the raw file, side by side" |
| `gamelog.py` | Reads Medieval II's own system.log.txt (what the game said on its last run) and turns it into data for the Health screen's "Game log" panel: a crash verdict, every error ... |

## Checks

| Module | |
|---|---|
| `health.py` | One door to every check (Phase 54, M17) |
| `crashrules.py` | What the two crash guides name and nothing else here checked (Phase 54b) |
| `launchcheck.py` | Will this mod even launch? A readiness row for the Home card (Phase 58) |
| `rehearse.py` | The Health screen's deep check |
| `diplocheck.py` | The diplomacy section of descr_strat.txt, checked |
| `educeil.py` | The engine's ceilings on `export_descr_unit.txt` - Phase 39 |
| `standcalc.py` | Every faction's starting standings, worked out from who they are |

## Text and file formats

| Module | |
|---|---|
| `textdiff.py` | What changed between two versions of a file, for a file of any size |
| `flatrecord.py` | Files that are a run of `<head> <name>` records with `keyword value` lines |
| `keyblock.py` | Blocks of `Keyword value` lines whose order the engine cares about |
| `leafxml.py` | The battle XML files whose values are element text (Phases 66 and 67) |
| `localization.py` | Parser for data/text/export_units.txt (M2TW unit localisation) |
| `strings.py` | Strings mode - browse and edit a mod's compiled `data/text/*.strings.bin` |
| `stringsbin.py` | Read and write M2TW's compiled `*.txt.strings.bin` localisation archives |
| `namekeys.py` | The text that names a record somebody just created |
| `minorfiles.py` | The small campaign files: rebel factions, religions, resources, cultures, names |
| `sidefiles.py` | `descr_animals.txt`, `descr_standards.txt` and `export_descr_advice.txt` - three small files a mod ships and nothing here edited (Phase 64) |
| `maptga.py` | The campaign map's TGA layers, read and written as the game actually ships them |
| `cas.py` | Decode M2TW strat-map models (`.cas`) to plain geometry the web UI can draw |
| `casanim.py` | Read an animation `.cas`: which bones turn, and how, over time (Phase 55a) |
| `rome.py` | Rome: Total War, for the screens and the port (the Rome phases, 2026-12-25) |

## Units

| Module | |
|---|---|
| `edu.py` | Parser for data/export_descr_unit.txt (M2TW EDU) |
| `edit.py` | Unit *editing* engine - the second mode of the tool (Stage 13) |
| `vocab.py` | Value vocabularies for the guided EDU field editor |
| `edusort.py` | Whole-file cleanup of `data/export_descr_unit.txt` |
| `bulkstats.py` | The Unit Editor's bulk stats (2026-12-09, beside Unit Sheets' mass edit) |
| `marks.py` | Marks on units: decided while looking, applied together later (135) |
| `unitlib.py` | The unit library: a mod's units kept without the mod (136) |
| `unitrefs.py` | Every file in a mod that names a unit *type*, and renaming it in all of them |
| `unittypical.py` | The usual unit of a kind in a mod (96f, a unit from nothing) |
| `unrecruitable.py` | Find EDU units absent from building pools, accounting for mercenaries |
| `unusedunits.py` | Find EDU units whose type is not mentioned anywhere else in a mod |
| `lookalike.py` | Units that look the same, in one mod or across several (134) |
| `mounts.py` | Parser/writer for data/descr_mount.txt (M2TW mount definitions) |
| `mountedit.py` | `descr_mount.txt`, edited (Phase 143c) |
| `projectiles.py` | Parser/writer for data/descr_projectile.txt (M2TW projectile definitions) |
| `effects.py` | Reader for the effect files a projectile's `effect` / `end_*` lines name |
| `weaponsounds.py` | Which units the weapon sounds name: `unit` lines of `descr_sounds_weapons.txt` (132d) |
| `weaponrest.py` | A weapon hidden at rest, shown where its actions bring it back (Phase 128h) |
| `weaponswap.py` | A weapon from one model into another's hands (138) |

## Unit designer and Unit Sheets

| Module | |
|---|---|
| `builder_calculator.py` | Pure Phase 103 calculator |
| `builder_contract.py` | Phase 102 design contract, with no service registration, calculator or writer |
| `builder_designer.py` | Phase 104 draft service and the Phase 106 stage |
| `builder_mercs.py` | a mercenary design's unit put into chosen pools of descr_mercenaries.txt |
| `builder_projects.py` | Portable draft adapter |
| `unit_sheets.py` | Native unit-sheet projects: stable identities, classifications and adapters |
| `sheet_interchange.py` | Explicit, previewed sheet interchange |
| `sheet_native.py` | Typed sheet drafts -> existing EDU field patcher and backup/Undo writer |
| `sheet_ops.py` | Typed sheet columns, safe filtering and transactional staged operations |
| `sheet_recruit.py` | the recruitment sheet made editable |
| `sheet_tags.py` | Stats from tags: a unit's numbers added up from what it is (137) |
| `edb_balance.py` | Parser-backed, read-only EDB balance previews with complete per-stage outcomes |

## Transfers between mods

| Module | |
|---|---|
| `transfer.py` | Cross-mod unit transfer (Stage 4): interactive, in-place, undoable |
| `pack.py` | Unit packs: units in a zip you can hand to someone else |
| `portrecords.py` | Copy a trait or an ancillary out of one mod and into another |
| `romeback.py` | A Medieval II unit into a Rome: Total War mod (phase Rome 5) |
| `romeport.py` | A Rome: Total War unit into a Medieval II mod (phase Rome 3) |

## Battle models

| Module | |
|---|---|
| `modeldb.py` | Parser/writer for battle_models.modeldb (M2TW) |
| `bmdb.py` | Mod-wide battle_models.modeldb tools - the third mode of the app |
| `bmdbdedupe.py` | Phase 130h, part one: the modeldb's byte-identical textures made one |
| `bmdborganise.py` | Phase 130h, part two: a mod's battle model files put into folders |
| `dupes.py` | Entries `battle_models.modeldb` lists more than once |
| `mesh.py` | Decode M2TW battle models (`.mesh`) to plain geometry the web UI can draw |
| `meshwrite.py` | Write a battle model (`.mesh`) - Phase 95d |
| `meshfolder.py` | Battle models in a folder that is not a mod, for the viewer to draw |
| `loosemesh.py` | Battle meshes no modeldb entry names, and a skin to draw them in |
| `modelexport.py` | A battle model out of the game's formats: M16's converter half (Phase 57b) |
| `modeltext.py` | M2EX's text battle models: `data/descr_model_battle.txt` (Phase 92a) |
| `texconv.py` | pictures to the game's `.texture` and back, a folder at a time |
| `dxt.py` | Pictures to DXT5, the compressed form the game's `.texture` files hold |
| `normalregen.py` | a model entry's normal maps made again from its colour sheets |
| `sprites.py` | Unit sprite generation: prep the game, convert what it spat out, wire it in |
| `spritesheet.py` | The interface's sprite sheets: `ui/strategy.sd` and `ui/shared.sd` (Phase 91) |
| `skelslots.py` | The 687 slots named, and `descr_skeleton.txt` held against the packs (Phase 78) |
| `bowbones.py` | The two ways a bow is rigged, and turning one into the other |
| `testudo.py` | Give units a testudo: a shield wall in front and a roof of shields behind |
| `testudomotion.py` | The motion of a testudo, made from a unit's own animations |

## Animations

| Module | |
|---|---|
| `animconvert.py` | MilkShape `.ms3d` animations to battle `.cas` and back, every bone kept |
| `animcross.py` | One game's battle animations in the other's pack (phase Rome 7) |
| `animedit.py` | Edit a battle animation and save it: M16's editor half (Phase 57a) |
| `animimport.py` | Animations from other tools onto a battle skeleton (Phase 128d) |
| `animkit.py` | Kitbash a skeleton: a new one made from a base, slots taken from others, slots cleared |
| `animloose.py` | Keep a ported mod rebuildable: loose `.cas` files and `descr_skeleton.txt` (Phase 84) |
| `animmatch.py` | Which bone of one skeleton is which of another's, and an action carried across (Phase 149i) |
| `animpack.py` | The battle animation packs, read without unpacking them (Phase 77) |
| `animproj.py` | The keyframe editor's projects (Phase 149g): its keys kept as files |
| `animslot.py` | Animations on their own: one slot of a mod's pack written, and a skeleton ported alone (Phase 86) |
| `animview.py` | Every animation a model has, for the Models viewer, straight from the packs (Phase 80) |
| `packdupes.py` | Duplicate animations in a mod's packs: compared, chosen, merged (101h) |
| `packhouse.py` | Pack housekeeping: what a mod's animation packs hold that nothing plays, and a compacted pack (Phase 85) |
| `skeltables.py` | What a packed skeleton keeps behind its slots, made anew (Phase 149m) |
| `slotneeds.py` | The action slots a skeleton cannot do without (Phase 149i) |

## Armory Studio

| Module | |
|---|---|
| `armory.py` | Armory Studio, the kitbash workbench in the Models Editor (Phase 95e on) |
| `armbake.py` | Armory Studio's export: the check, the UV packing and the bake (Phase 95i) |
| `armengine.py` | Armory siege engines: list them, and install a model as one |
| `armlib.py` | Armory Studio's asset library (Phase 95l) |
| `armlit.py` | Armory Studio's pre-rendered bake: a lit colour texture per source texture |
| `armpbr.py` | The PBR mask M2EX reads beside a colour sheet, baked with it (Discord, 2026-12-25) |
| `armreskin.py` | Armory Reskin mode: a faction's own colours for a model, the mesh untouched |
| `armtargets.py` | Armory targets that are not an EDU unit: character models and mounts |
| `armunit.py` | Armory Studio's import unit menu (Phase 95k) |
| `cycleslook.py` | The Keyforce Cycles bake's light, made ready for the Armory's viewport to draw live |
| `keyforce.py` | Keyforce Tools' pre-rendered bake, run from the toolkit in a hidden Blender |
| `flagbearer.py` | A model made a flagbearer: the left forearm bent forward, and installed |
| `folderimport.py` | A Blender export's models brought into a mod, then a unit and its cards |

## Pictures

| Module | |
|---|---|
| `icons.py` | Decode M2TW unit icons (.tga / .dds) to PNG bytes for the web UI |
| `images.py` | Replace any picture the toolkit shows, wherever that picture lives |
| `cards.py` | Unit cards and info cards - the same picture, filed under thirty factions |
| `cardart.py` | The game's own interface pieces for the card maker, and a mod's card sizes |
| `cardpreset.py` | the card maker's presets, and which units a run of them makes |
| `artbrowse.py` | Every picture in a mod, by kind (96f, the art browser) |
| `artrecolour.py` | Move a faction's pictures from one pair of faction colours to another, keeping light and shade |
| `bannermaker.py` | Repaint a faction's battle-banner texture sheets in new colours, pattern and symbol |
| `banners.py` | `descr_banners_new.xml` - the banners a unit carries in battle (Phase 65) |
| `emblem.py` | A faction's whole set of emblem pictures from one source picture |
| `menusheets.py` | the game's menu pictures, sheet by sheet, page by page (Unit cards > Menu sheets) |

## Factions

| Module | |
|---|---|
| `factions.py` | The faction roster of `descr_sm_factions.txt` |
| `factionaudit.py` | Is this faction complete? (Phase 21, D6.) |
| `factionbring.py` | Bringing a whole faction over from another installed mod |
| `factionclone.py` | Adding a faction by cloning one that already works |
| `factionsites.py` | `descr_lbc_db.txt` and `descr_offmap_models.txt` - who walks a faction's streets, and what its fleets and settlements look like off the map (Phase 63) |
| `factionstart.py` | An added faction's place in the campaign: a town, a leader, an heir, armies |
| `characters.py` | `descr_character.txt` - what each agent is, and what it looks like (Phase 69) |
| `charmodels.py` | Read-only joins for the Models Editor's faction and character cards |
| `culturechange.py` | what a faction's culture change costs it, said before it is saved |
| `heroabilities.py` | `descr_hero_abilities.xml` - a named character's battle ability (Phase 66) |
| `radar.py` | The radar's two pictures, drawn from the campaign map (Phase 143e) |

## Buildings and settlements

| Module | |
|---|---|
| `buildings.py` | Parser + surgical editor for `data/export_descr_buildings.txt` (the EDB) |
| `bldreach.py` | What a building's bonuses reach: the units a unit bonus goes to, and what a construction discount takes off a building (hyruleanknight, Discord, 2026-12-28) |
| `edbimport.py` | A building tree brought in from another mod (Phase 76) |
| `edbvocab.py` | What a `requires` clause in the EDB is allowed to name |
| `walls.py` | `descr_walls.txt` - a settlement's walls, gates and towers in battle (Phase 68) |
| `boilingoil.py` | Boiling oil over the gates, for a mod that has none (Discord, 2026-12-27) |
| `settlemech.py` | `descr_settlement_mechanics.xml` - how a settlement grows, obeys and pays |
| `settlemodel.py` | A settlement model brought in and put on a culture's level (Phase 74) |
| `settlestretch.py` | battle settlements made wider, so large units fit their streets |
| `stretchjob.py` | One worker of `settlestretch`: battle layouts made wider, each into a folder |

## Traits, guilds, sounds and rules

| Module | |
|---|---|
| `traits.py` | The trait definitions of `export_descr_character_traits.txt` |
| `ancillaries.py` | The ancillary definitions of `export_descr_ancillaries.txt` |
| `guilds.py` | `export_descr_guilds.txt` - the guilds, and the triggers that feed them |
| `triggers.py` | The `Trigger / WhenToTest / Condition / Affects` language, parsed once |
| `winconds.py` | `descr_win_conditions.txt`: what a faction has to do to win |
| `areaeffects.py` | `descr_area_effects.xml` - what a shot does where it lands (Phase 67) |
| `vegtext.py` | M2EX's text vegetation: `data/descr_vegetation.txt`, written by the game |
| `voices.py` | Find the sounds a unit says, and give a unit a name call of its own |
| `sounds.py` | Parser + surgical editor for `data/export_descr_sounds_units_voice.txt` |
| `soundbanks.py` | The six export sound banks beside the unit voice bank (Phase 47a) |
| `soundscripts.py` | The sound scripts: `data/descr_sounds_*.txt` (Phase 47b) |
| `rebelpools.py` | Rebels right in place - the province and the rebel faction, both ways |
| `mercpools.py` | `descr_mercenaries.txt` - the pools, every gate on every unit line, and the writes |

## Campaign map

| Module | |
|---|---|
| `campmap.py` | The campaign map, read: the terrain header, the ten layers and the regions |
| `campaint.py` | The paint tool: strokes, unlimited undo, and the write |
| `mapbundle.py` | The map bundle: a campaign map as one zip in Mylae's layout |
| `mapcheck.py` | The validator: everything that stops a campaign map loading |
| `mapdraw.py` | A finished picture drawn from the campaign map (96f, "Draw from the map") |
| `mapfe.py` | The front-end picture, framed - authoring `map_FE.tga` (37b, T3) |
| `mapgen.py` | Phase 27, M11 |
| `maphelpers.py` | Work on the campaign map that is tedious with a brush (139) |
| `mapnew.py` | A new campaign on a map made from nothing |
| `mapnewreal.py` | A new campaign on the real world under a box |
| `mapquery.py` | Asking the campaign map questions about itself |
| `mapreal.py` | Ground types and climates from the real world |
| `mapresize.py` | Phase 26a, G6 |
| `mapsnap.py` | The nearest tile that would take it |
| `mapterrain.py` | The map drawn with the game's own ground textures (23a, D7 and T1) |
| `mapvocab.py` | What a pixel on each map layer is allowed to mean |
| `osmmap.py` | The real world behind a campaign map: OpenStreetMap, opt-in (Phase 25) |
| `osmsites.py` | Historic sites out of OpenStreetMap, for a map or a new one |
| `hydrorivers.py` | HydroRIVERS, read from the file a user downloaded, as the map's rivers |
| `heightsex.py` | M2EX's exact heights: `map_heights_ex.png`, and `map_heights.hgt` beside it |
| `riverfix.py` | Rivers on `map_features.tga`, repaired |
| `climatenew.py` | Declaring a climate - which is four writes, and a slot rather than a thirteenth name |
| `regiondel.py` | Phase 24, G1 |
| `renames.py` | Renaming a thing whose name IS its identity |
| `spawns.py` | Phase 37a, T7 |

## Campaigns and descr_strat

| Module | |
|---|---|
| `campnew.py` | Phase 24, M15 |
| `campimport.py` | A campaign brought out of one mod and into another (Phase 73, M7) |
| `campstrat.py` | `descr_strat.txt`, read: the whole campaign as a tree of lines |
| `campdb.py` | `descr_campaign_db.xml` - the campaign-wide constants |
| `campevents.py` | The two files that say what happens on its own: events and disasters |
| `campfiles.py` | The campaign folder's three small files: descriptions, movies and mercenaries |
| `stratcamp.py` | `descr_strat.txt`, write: the campaign's own settings, and its factions |
| `stratchar.py` | `descr_strat.txt`, write: characters, armies and the family tree |
| `stratedit.py` | `descr_strat.txt`, write: settlements and buildings |
| `stratfamily.py` | A faction's family tree in a campaign's descr_strat.txt, and the pictures that go with it |
| `ownarmies.py` | Starting armies made of units their faction does not own, and the swap for its own |
| `settlefaction.py` | The settlements a faction fights in on the battle map (Discord, 2026-12-26) |
| `stratobj.py` | `descr_strat.txt`, write: forts, watchtowers and trade resources |
| `stratmap.py` | The campaign map's models and textures - the strat-map half of the cleanup |
| `stratbuild.py` | A campaign map (strat) model from an Armory bake |
| `stratscene.py` | Which strat model stands for each thing on the campaign map - Phase 97d |
| `hordestart.py` | Phase 72, D13 |
| `manytowns.py` | Many towns at once, each with a garrison - Phase 96e4 |

## Scripts and Lua

| Module | |
|---|---|
| `scripts.py` | Provide the Scripts page overview, recipe tools and add-on plans |
| `scriptbuilder.py` | Describe, validate and compile campaign recipes into Squirrel modules |
| `scriptfiles.py` | The two file add-ons of the Scripts screen: they change the mod's own game files instead of installing a script, and need no scripting engine |
| `scriptaddons.py` | Discover add-ons, read their settings and stage installations or removals |
| `scriptcompat.py` | Connect script editing to paths, game readers, backups and Undo |
| `scriptdocs.py` | Read engine facts and validate expert command identifiers |
| `scriptwords.py` | Generated by dev/checks/scriptwords_gen.py - do not edit by hand |
| `campscript.py` | a campaign's `campaign_script.txt`, piece by piece |
| `luaapi.py` | The `toolkit` table a Lua script sees, and one script run (Phases 122-123) |
| `luarun.py` | Run a modder's Lua script in a sandbox (Phase 120, major VI) |
| `luascan.py` | Which names a mod's Lua scripts use - the safety net for the bmdb cleanup |
| `lua_cli.py` | Run a Lua script against a mod from the command line (major VI) |

## The page (`web/js/`)

Plain scripts sharing one global scope, loaded in the order `web/index.html` lists them. `core.js` holds the page's state, the modes and the API calls.

| Script | |
|---|---|
| `akcore.js` | The keyframe editor's arithmetic (Phase 149a): keys on a skeleton's bones, the frames between them filled in, and the limbs' IK |
| `akedit.js` | The keyframe editor (Phase 149b): a battle animation posed by hand |
| `akswap.js` | The kitbasher in the keyframe editor (Phase 149i): the skeleton's slots on the left, and another skeleton's animation put in one of them |
| `ancillaries.js` | Ancillaries mode: export_descr_ancillaries.txt, both halves |
| `animtab.js` | The Animations tab of the Models editor (2026-12-09, on the user's word: "turn our animation editor into a new submenu inside models editor") |
| `applog.js` | What the page did, for a problem report (the tester's notes on Armory Studio: "a detailed log system, a button to send it directly to you, with a box to write notes in") |
| `areaeffects.js` | Area effects: descr_area_effects.xml |
| `armanim.js` | Armory Studio, the animation previewer - Phase 95h |
| `armcycles.js` | Armory Studio: the Keyforce Cycles bake's look, live in the viewport |
| `armdisk.js` | Armory Studio: importing from disk, previews, and an import that waits A folder: the import dialog's "From disk" tab lists every model under a folder ... |
| `armedit.js` | Armory Studio, the viewport's shading and Edit Mode (2026-11-23) |
| `armexport.js` | Armory Studio's export (Phase 95i): check, UV packing and the bake |
| `armfac.js` | Armory Studio: faction skins (2026-12-08) |
| `armlib.js` | Armory Studio's asset library (Phase 95l) |
| `armlit.js` | Armory Studio - Pre-render lighting |
| `armnormal.js` | Armory Studio's normal maps (Phase 95j) |
| `armobj.js` | Armory Studio, the objects panel - Phase 95f (armory.js holds the rest) |
| `armopt.js` | Armory Studio - Optimize (100n) |
| `armory.js` | Armory Studio - the kitbash workbench, a tab of the Models Editor (Phase 95e on) |
| `armpbr.js` | Armory Studio's PBR maps for M2EX, in the bake step |
| `armreskin.js` | Armory Reskin mode (2026-12-05): a faction's own colours for a model the mod already has |
| `armsess.js` | Armory Studio's saved sessions and backups (Phase 99o) |
| `armswap.js` | Weapon swap (138): a weapon from one model into another's hands (weaponswap.py) |
| `armtex.js` | Armory Studio - the Textures tab (100l) |
| `armuv.js` | Armory Studio - the UV editor (100m) |
| `armview.js` | Armory Studio, the viewport - Phase 95g (armory.js draws, armobj.js picks) |
| `artbrowse.js` | 96f: every picture in the mod, kind by kind |
| `battleflags.js` | Battle banners: descr_banners_new.xml |
| `bldreach.js` | the building editor's helpers around one line (hyruleanknight, Discord, 2026-12-28): a price typed as it is after a discount, the units a bonus goes to, a capability on ... |
| `bmdb.js` | BMDB + Sprites Editor mode: the whole battle_models.modeldb as a list |
| `boot.js` | start the app |
| `builder.js` | Guided, draft-only designer using the Phase 103 calculator |
| `buildings.js` | Buildings mode: export_descr_buildings.txt - levels, recruit pools, requires clauses, upgrades and cross-tree editing |
| `bulkstats.js` | The Unit Editor's bulk stats (2026-12-09, beside Unit Sheets' mass edit) |
| `campaint.js` | Campaign Map: the paint tool, its palettes and its undo |
| `campbrowse.js` | Campaign Map: which campaign, and what is in each one |
| `campcreate.js` | Campaign creation shortcuts reuse the existing validated editors and saves |
| `campdb.js` | Campaign constants: descr_campaign_db.xml |
| `campevents.js` | Campaign Map: the things that happen on their own |
| `campforts.js` | Campaign Map: forts, watchtowers and trade resources |
| `campimport.js` | Campaign Map: a campaign imported from another mod |
| `campmap.js` | Campaign Map: the renderer |
| `campmark.js` | Campaign Map: everything descr_strat.txt stands on a tile |
| `campnew.js` | Campaign Map: making a new campaign out of one that works |
| `cardgen.js` | The card maker: unit, info and portrait cards drawn from the posed 3D model |
| `cards.js` | Unit cards tab: the two pictures a unit has, deduplicated |
| `cgpreset.js` | the card maker's presets, cards for many units at once, and the gallery of them (cardpreset.py on the server) |
| `cgrig.js` | The card maker's IK rig and pose library (Phase 99n) |
| `changes.js` | My changes: your edits to a mod, recorded and ported (Phase 52) |
| `characters.js` | Agents and generals: descr_character.txt |
| `charmodels.js` | Read-only joins; edits use characters and map character plans |
| `climates.js` | Campaign Map: declaring a climate, and the slot it goes in |
| `codeview.js` | the shared two-pane widget: the boxes on one side, the file's own text on the other |
| `compare.js` | the compare tab - the same unit table twice, side by side |
| `core.js` | shared state, the API client, the module registry and the burger menu, mod loading, filters, and the card grid every mode paints into |
| `dupes.js` | DUPLICATE MODEL ENTRIES: the blocks the game never reads |
| `edbimport.js` | Buildings: building lines brought in from another mod |
| `editor.js` | Unit Editor mode: EDU fields, identity, model entries, textures |
| `edrecruit.js` | the unit editor's Recruitment tab: every building that trains this unit, editable in place, and the ＋ that adds it to one more |
| `edusort.js` | Clean up the unit file The whole-file counterpart to the Unit Editor: it tidies, tiers, groups and reorders every block in export_descr_unit.txt at once |
| `facaudit.js` | Is this faction complete? (Phase 21, D6) |
| `factions.js` | Factions mode: descr_sm_factions.txt, the faction roster |
| `factionsites.js` | Populace and off-map models: descr_lbc_db.txt and descr_offmap_models.txt |
| `factowns.js` | the settlements a faction fights in on the battle map |
| `family.js` | Editable campaign family tree and portraits |
| `gallery.js` | Phase 95a: every battle model in the mod at once, as tiles |
| `gl3d.js` | Why a 3D view stayed blank (2026-12-26: two people, both with AMD cards, saw no models where others did, and nothing on the page said why) |
| `guided.js` | the guided field editor: an EDU line's positional slots, named |
| `guilds.js` | Guilds mode: export_descr_guilds.txt, both halves of it |
| `health.js` | Health: every check the toolkit has, over one mod (Phase 54, M17) |
| `healthx.js` | Health's other tabs: the game's own log, what is in the mod, and the deep check |
| `heroabilities.js` | Hero abilities: descr_hero_abilities.xml |
| `home.js` | Home mode: the mods this machine has, and what each one is ready for |
| `hordestart.js` | Campaign Map: a horde start for a faction that holds nothing |
| `hovercard.js` | 96f: hover a unit or building's small picture for its card |
| `i18n.js` | the interface language (Phase 88) |
| `images.js` | replace any picture the toolkit shows, from wherever it shows it |
| `kept.js` | what the page remembers between visits, kept by the server (kept.py) |
| `look.js` | 96f: the toolkit's own look, set by the person using it |
| `lookalike.js` | Phase 134: units that look the same |
| `map3d.js` | the campaign map as a mesh, orbited |
| `mapcheck.js` | Campaign Map: the validator, its baseline and its auto-fixes |
| `mapfactions.js` | Campaign Map: each faction's name lettered over its land |
| `mapfe.js` | Campaign Map: the front-end picture, framed (37b, T3) |
| `mapfind.js` | Campaign Map: one box, and the province it takes you to |
| `mapgen.js` | Campaign Map: layers made from the real world, or each other (Phase 27) |
| `maplabels.js` | Campaign Map: settlement names on the map |
| `mappin.js` | Campaign Map: pick a tile off the map into a form field |
| `mapquery.js` | Campaign Map: the query panel, the themes and the information maps |
| `mapsize.js` | Campaign Map: resizing the map (Phase 26a) |
| `mapviews.js` | Campaign Map: named views, saved and loaded |
| `marks.js` | Phase 135: marks on units, applied together later |
| `menusheets.js` | 96f: the game's menu pictures, page by page |
| `mercs.js` | Campaign Map: who can hire which mercenary, and where |
| `minorfiles.js` | Minor Files mode: the five small campaign files, one screen |
| `mixedunit.js` | several models in one unit (Phase 143d, M2EX) |
| `modelpicker.js` | the soldier-model picker (it also picks the animation set) |
| `modelspot.js` | Show me the place: a modeldb that stops reading, opened at the spot, marked, checked and saved |
| `mounttab.js` | the Mounts tab of the Models editor (Phase 143c) |
| `osmmap.js` | Campaign Map: the real world behind the map (Phase 25) |
| `osmworld.js` | Campaign Map: the world picker (Phase 87a) |
| `ownarmies.js` | a faction's starting armies, changed to units of its own |
| `packdupes.js` | duplicate animations in a mod's packs, compared and chosen (101h) |
| `packfiles.js` | the game's .pack archives, listed and unpacked |
| `packs.js` | unit packs - units in a zip you can send someone |
| `portui.js` | “Port from another mod”, shared by the Traits and Ancillaries modes |
| `projectzip.js` | a zip of files loaded back into a mod (Phase 71, D12) |
| `rawtext.js` | Raw text: any file the toolkit reads, as plain text (Phase 21, D11) |
| `rebels.js` | Campaign Map: a rebel faction, and the provinces that name it |
| `recolour.js` | Campaign Map: changing the colour a province is painted in |
| `regiondel.js` | Campaign Map: deleting a province, and who gets its land |
| `renameui.js` | renaming a province, a settlement or a faction (19b, D2 and D3) |
| `scriptblocks.js` | 96f: the Module builder as blocks, Scratch style |
| `scripts.js` | The Scripts screen: add-ons, the WHEN / IF / DO builder, the campaign script and Lua |
| `settings.js` | the settings dialog, M2TWEOP folders, and the log/undo panel |
| `settlemech.js` | Settlement mechanics: descr_settlement_mechanics.xml |
| `settlemodel.js` | Cultures: a settlement model brought in and put on a level |
| `sheettags.js` | Phase 137: stats from tags, a tab of Unit Sheets |
| `sidefiles.js` | Animals, standards and advice: descr_animals.txt, descr_standards.txt and export_descr_advice.txt |
| `soundbanks.js` | Sound banks: the six export_descr_sounds_* files beside the voice bank |
| `sounds.js` | Unit Sounds mode: which voice-bank entry a unit speaks with |
| `sprites.js` | Sprites mode: generating and wiring the far-LOD unit sprites |
| `stratcamp.js` | Campaign Map: the campaign's own settings |
| `stratchar.js` | Campaign Map: the people a faction starts the campaign with |
| `stratedit.js` | Campaign Map: the settlement a province starts with |
| `stratmap.js` | Strat map tab: descr_model_strat.txt and data/models_strat |
| `stratview.js` | the strat map's models, in 3D - 16k, moved by 49 |
| `stretch.js` | battle settlements made wider (141) |
| `strings.js` | Strings mode: the compiled .txt.strings.bin files, read and written |
| `testudo.js` | a shield wall and a roof of shields for the units picked |
| `texconv.js` | the Texture converter, a tab of the Models editor |
| `traits.js` | Traits mode: export_descr_character_traits.txt, both halves of it |
| `transfer.js` | Unit Transfer mode: the composer, base/replace, conflict resolution, the asset and icon resolvers, and batch transfers |
| `trgallery.js` | Unit Transfer's Model entries and Mounts views |
| `triggerui.js` | the shared trigger builder: WhenToTest, conditions, effects |
| `undo.js` | Ctrl+Z/Ctrl+Y across every editor, the "unsaved changes" guard, and the scroll/focus restoration that makes a redraw invisible |
| `unitfilters.js` | The unit sidebar's groups for what a unit can do: its attributes, each weapon's attributes and its formation words |
| `unitlib.js` | Phase 136: the unit library, from Home |
| `unitpick.js` | 2026-11-24: the one unit picker |
| `unitsheets.js` | Native editable unit sheets |
| `v3anim.js` | a battle model that moves (Phase 55b) |
| `v3line.js` | Phase 133: several models of one unit side by side, captioned |
| `viewer3d.js` | the 3D model viewer |
| `voices.js` | Unit voice listening and name-call uploads |
| `walls.js` | Walls, gates and towers: descr_walls.txt |
| `whatsnew.js` | What's new: the notes of every release, with their pictures |
