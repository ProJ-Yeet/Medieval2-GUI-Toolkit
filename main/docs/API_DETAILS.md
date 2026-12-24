# API details

What the larger routes take and answer, written by hand as they were built: the
shape of a request, why a route exists, what a plan refuses. It covers about a
third of the addresses. The full list, always current, is [API.md](API.md).

```text
  GET  /                         -> SPA
  GET  /api/settings             -> {med2_root, last_source, last_dest}
  POST /api/settings             -> set {med2_root,...} (persisted)
  GET  /api/detect_med2_root     -> {path}  (registry lookup, not persisted)
  GET  /api/port?kind=&source=&dest=
                                 -> every trait / ancillary the source mod has,
                                    marked with what the destination already has
  POST /api/port/plan | /apply   -> copy them over: the block, the triggers that
                                    grant it and its text keys, in one backed-up,
                                    undoable job. See :mod:`unittransfer.portrecords`
  POST /api/m2ex                 -> {mod[, on]} -> {m2ex}. Whether the mod runs on
                                    M2EX, which replaces the engine's hardcoded
                                    ceilings - so the toolkit stops reporting
                                    them. See :mod:`unittransfer.modflags`
  POST /api/browse_folder        -> {title} -> {path}  (native OS folder dialog)
  POST /api/open_at              -> {mod, rel, line} -> open a file under the mod's
                                    root in the OS's editor for it, at that line
  POST /api/reveal               -> {mod, rel} -> show that file in the OS file
                                    manager. Mod-relative only.
  POST /api/image/plan           -> {mod, url, src} -> what the picture behind an
                                    /icon or /building_icon URL is, where a
                                    replacement lands, and every warning about it
                                    (resolution mismatch above all)
  POST /api/image/replace        -> the same, applied - backups + undo included
  POST /api/image/reveal         -> "Open file location" for that same URL, which
                                    can land outside the mod when the art is the
                                    game's own
  GET  /api/mods                 -> [{name, root, pack}]  (scanned under
                                    med2_root/mods, plus any mounted unit pack)

Unit packs (see :mod:`unittransfer.pack`)
  POST /api/pack/plan            -> what a pack of these units would hold
  POST /api/pack/write           -> write it to {path}
  POST /api/pack/open            -> read someone else's pack: manifest + units
  POST /api/pack/mount           -> register it as a source mod for this session;
                                    importing is then an ordinary transfer out of
                                    it, with every check that implies
  POST /api/pack/unmount         -> drop it again and delete what was unpacked
  GET  /api/units?mod=NAME       -> {mod, factions, categories, classes, units}
  GET  /api/units/unused?mod=&sounds=1 -> full-mod text-reference audit
  GET  /api/units/unrecruitable?mod= -> EDU types absent from all recruit pools
  GET  /api/units/lookalike?mod=&also=a|b&job= -> units drawn with the same model or body
  POST /api/library/plan|gather|check|remove -> the unit library, a mod's units kept without it
  POST /api/marks/set|plan|apply -> marks on units (delete, a level's look, a comment), applied as one job
  POST /api/units/delete_unused  -> delete unused units, re-scanning between passes
  POST /api/units/delete         -> delete selected units through the edit planner
  GET  /icon?mod=&type=&kind=    -> image/png
  GET  /api/unit_models?mod=&type= -> the battle-model entries a unit is
                                    affiliated with + the folder each lives in
                                    (the composer's "bmdb entries only" list)
  POST /api/plan                 -> {source,dest,unit,options} -> plan preview
  POST /api/apply                -> {source,dest,unit,options} -> apply + record
  GET  /api/log[?mode=&limit=&offset=]  -> a PAGE of the log, newest first
  POST /api/undo                 -> {id} -> undo a transfer
  POST /api/repair_file          -> {mod} -> make the mend a 409 offered (the modeldb's)

Unit-editor mode (edits inside ONE mod, see :mod:`unittransfer.edit`)
  GET  /api/edit/unit?mod=&type= -> fields + localisation + modeldb entries
  POST /api/edit/model_folder    -> {mod,entry,target} -> where an entry's files
                                    live + what moving them would touch
  POST /api/edit/plan            -> preview an edit / delete
  POST /api/edit/apply           -> apply it (same backups + undo as a transfer)
  POST /api/browse_file          -> native file dialog (mesh/texture import)
  POST /api/armory/keyforce/start  -> {root,lod,size,out?,settings?,glb?} -> {job,out}: Keyforce
                                    Tools' bake of a TpacTool export, hidden Blender
  POST /api/armory/keyforce/status -> {job} -> {running,fraction,status} | {done,...}
  POST /api/armory/keyforce/stop   -> {job};  .../blender -> {path, settings schema}
  POST /api/armory/keyforce/objects -> {project,ids,settings?} -> {job}: the same bake of
                                    the Armory's own objects; status gives armory/lit's answer
  GET  /api/armory/swap/parts?mod=&entry= -> the weapon parts a model could give away
  POST /api/armory/swap/look       -> {mod,entry,from_mod,from_entry,weapon,...} -> the
                                    model as a folder the viewer opens; no mod is written
  POST /api/armory/swap/plan, /apply -> the same with name,choice,unit,... -> installed
  POST /api/stretch/plan {mod}     -> the battle settlements that can be made wider;
                                    .../start {mod,names,scale,settings} -> {job},
                                    .../status and .../stop {job}
  GET  /api/testudo?mod=         -> which units can have a testudo, and what the mod's
                                    game can do (:mod:`unittransfer.testudo`)
  POST /api/testudo/preview {mod,unit,how,tiers,body,sides} -> "TDOP", a JSON header, the
                                    clips as bone matrices and the model's geometry
  POST /api/testudo/plan, /apply {mod,units,how,tiers,body,sides,missiles,name}
  POST /api/browse_save          -> native Save-As dialog (unit pack export)

BMDB mode (the whole battle_models.modeldb, see :mod:`unittransfer.bmdb`)
  GET  /api/bmdb/entries?mod=    -> every entry, light (the browser list)
  GET  /api/bmdb/skeletons?mod=  -> every entry keyed by the animation skeleton(s)
                                    it uses, plus a tally per skeleton - what the
                                    soldier-model picker searches
  GET  /api/bmdb/entry?mod=&name= -> one entry, in the editor's model-card shape
  POST /api/bmdb/plan | /apply   -> edit entries that belong to no single unit
  GET  /api/bmdb/audit?mod=      -> unused entries, soldier-merge twins, orphan files
  GET  /api/bmdb/dupes?mod=      -> names the file carries twice (the game reads the
                                    first block and ignores the rest)
  POST /api/bmdb/dupes_plan | /dupes_apply
                                 -> rename or remove the copies the game never reads
  POST /api/bmdb/cleanup_plan    -> what a cleanup would move/remove
  POST /api/bmdb/cleanup_apply   -> do it (backups + undo, assets exported first)
  GET  /api/bmdb/recheck?mod=    -> what PAST cleanups removed that today's wider
                                    safety nets say they should not have
  POST /api/bmdb/recheck_revert  -> put the ticked ones back (itself undoable)
  GET  /api/bmdb/ownership?mod=&mode=units|all
                                 -> entries with no texture record for a faction
                                    that fields a unit drawn with them (or for
                                    every faction in the roster)
  POST /api/bmdb/ownership_plan | /ownership_apply
                                 -> add those records (backups + undo, through
                                    the same planner the model card uses)
  GET  /api/progress?job=ID      -> where a long job (audit / cleanup) has got to

Strat map mode (descr_model_strat.txt + data/models_strat, see
:mod:`unittransfer.stratmap`)
  GET  /api/stratmap/entries?mod= -> every strat model, with who uses it
  GET  /api/stratmap/entry?mod=&name= -> one entry, block verbatim
  GET  /api/stratmap/audit?mod=  -> unused strat models and orphan files
  POST /api/stratmap/cleanup_plan  -> what a cleanup would move/remove
  POST /api/stratmap/cleanup_apply -> do it (backups + undo, assets exported first)

Unit / info cards (see :mod:`unittransfer.cards`)
  GET  /api/cards/audit?mod=     -> cards for units that are gone, cards copied
                                    identically into several faction folders, and
                                    the sets that really do differ per faction
  POST /api/cards/plan | /apply  -> remove them, or fold them into the merc folder

Sprites mode (far-LOD unit sprites, see :mod:`unittransfer.sprites`)
  GET  /api/sprites?mod=         -> models, CFG state, what's waiting in export/,
                                    and an audit of the modeldb's sprite lines
  POST /api/sprites/prep_plan    -> what prepping generation would touch
  POST /api/sprites/prep_apply   -> write sprite_script.txt / CFG flag (or the
                                    M2TWEOP console snippet, which writes nothing)
  POST /api/sprites/revert_cfg   -> comment the bypass flag back out
  POST /api/sprites/mark         -> mark models as sprited by hand (or unmark)
  POST /api/texconv/plan, /apply -> a folder of pictures to .texture or back (130k)
  POST /api/normals/plan, /apply -> a model entry's normal maps made again (130g)
  POST /api/bmdb/texture_dupes_plan, _apply -> identical textures made one (130h)
  POST /api/bmdb/organise_suggest, _plan, _apply -> model files into folders (130h)
  POST /api/sprites/convert_plan -> what the TGA -> .texture run would do
  POST /api/sprites/convert_apply-> run it, dedup, install into the mod
  POST /api/sprites/wire         -> point the modeldb's sprite lines at the
                                    result (backups + undo, via bmdb mode)

Home (see :mod:`unittransfer.modfiles`)
  GET  /api/mod_files?mod=       -> which of the files each module reads this mod
                                    actually has, with size + encoding, plus the
                                    campaign's in-game name

Triggers (the shared builder's vocabulary, see :mod:`unittransfer.triggers`)
  GET  /api/triggers/vocab?mod=  -> every engine condition and event, with what
                                    each condition REQUIRES and each event
                                    EXPORTS, plus this mod's own trait /
                                    ancillary / faction / culture / building
                                    names for the operand pickers

Traits mode (export_descr_character_traits.txt, see :mod:`unittransfer.traits`)
  GET  /api/traits?mod=          -> every trait, light: levels, thresholds, how
                                    many triggers feed it, how many findings
  GET  /api/trait?mod=&name=     -> one trait in full: header, levels, effects,
                                    its text keys, and the triggers that give it
  GET  /api/traits/grep?mod=&q=  -> {names} whose block or player text holds q
  POST /api/traits/plan|/apply   -> add, edit or delete a trait and the triggers
                                    that feed it, adding any missing
                                    export_VnVs.txt keys (backups + undo)

Ancillaries mode (export_descr_ancillaries.txt, see :mod:`unittransfer.ancillaries`)
  GET  /api/ancillaries?mod=     -> every ancillary, light: type, effects, how
                                    many triggers grant it, how many findings
  GET  /api/ancillary?mod=&name= -> one in full: its lines, effects, text keys,
                                    picture and the triggers that grant it
  POST /api/ancillaries/plan|/apply
                                 -> add, edit or delete an ancillary and the
                                    triggers that grant it, adding any missing
                                    export_ancillaries.txt keys (backups + undo)
  GET  /icon?mod=&kind=ancillary&image=
                                 -> that ancillary's picture as a PNG

Factions mode (descr_sm_factions.txt, see :mod:`unittransfer.factions`)
  GET  /api/factions?mod=        -> every faction, light: culture, religion, its
                                    two map colours, horde size, findings
  GET  /api/faction?mod=&name=   -> one in full: every line, the pickers its
                                    boxes need, and its expanded.txt name
  POST /api/factions/clone_plan|/clone_apply
                                 -> ADD a faction, by cloning one that already
                                    works into all thirteen files that name a slot
                                    plus its art (backups + undo, one id for the
                                    lot). See :mod:`unittransfer.factionclone`.
                                    With ``from_mod`` and ``faction``, 96f: that
                                    faction of another mod, laid over a clone of
                                    one of this mod's, its units brought by
                                    transfer (:mod:`unittransfer.factionbring`)
  GET  /api/factions/bring_list?mod=&from=
                                 -> the other mod's factions, each with the
                                    faction of this mod it would be made on
  POST /api/factions/plan|/apply -> edit one faction and its shown name together
                                    (backups + undo). Editing only: a faction
                                    slot lives in thirteen files at once
  GET  /api/i18n/words?lang=       -> 96f: every ID with its words in that language
                                    (English where none), for a community
                                    translation dropped into config/translations/
  GET  /api/units/typical?mod=&kind= -> 96f: foot_melee / foot_spear / foot_missile /
                                    horse_charge / horse_missile: each main number's
                                    middle, lowest and highest, and the unit closest
  GET  /api/model/engine?mod=&engine= -> 96f: a crew's siege engine: its mesh and
                                    the textures baked in it, said found or not
  GET  /api/model/engine_geometry?mod=&rel= -> that mesh's geometry
  GET  /api/artbrowse?mod=[&refresh=1] -> 96f: every loose picture in data/ by kind
  GET  /api/artbrowse/files?mod=&kind=&q=&offset=&limit=
                                 -> one kind's pictures, filtered, a page at a time
  GET  /api/packfiles/list?mod=&q=&folder=&offset=
                                 -> the files in the packs a mod reads, a page at a time
  POST /api/packfiles/plan|apply -> {mod, rels | all+q+folder, dest, replace, job}:
                                    unpack into the mod (one Undo) or a folder
  POST /api/packfiles/file       -> {mod, rel}: one file into the mod, and a .cas's textures
  GET  /api/menusheets?mod=          -> 96f: the menus' sprite sheets, every sprite's box
  GET  /api/menusheets/page?mod=&culture=&page= -> one culture's page, as PNG
  POST /api/menusheets/replace       -> a picture into one sprite's box (backup + undo)
  GET  /api/mapdraw?mod=&campaign=&faction= and /api/mapdraw/png?...&colour=
                                 -> 96f: a faction's select-screen map drawn from
                                    the campaign map (relief, rivers, its land)
  POST /api/artrecolour/sample  -> 96f: one picture recoloured again with its
                                    touch-ups, `touch: {rel: [{x, y, mode, alike}]}`
                                    (an area of like colour per click; apply takes
                                    the same `touch`)
  POST /api/mapdraw/apply        -> write it as the campaign's map_<faction>.tga
                                    (backup + undo)
  GET  /api/factions/culture_preview?mod=&name=&culture=
                                 -> 96f: the units it gains and loses, and the
                                    buildings in its towns it could no longer
                                    build (:mod:`unittransfer.culturechange`)
  GET  /api/factions/audit?mod=&campaign=
                                 -> 21, D6: every faction against every file
                                    that should name it, gap or note per row,
                                    and a template to repair each one from.
                                    See :mod:`unittransfer.factionaudit`
  POST /api/factions/repair_plan|/repair_apply
                                 -> copy the records one faction is missing out
                                    of a template, with the clone's own cloners
                                    (one backup set + undo)

Health (54, see :mod:`unittransfer.health`) - one door to every check
  GET  /api/health?mod=&campaign=&map=1 -> every fast validator's findings in one
                                    shape, fatal first, each naming the screen
                                    that owns it; `map=1` adds the map rules

Change sets (52, see :mod:`unittransfer.changesets`) - your edits, ported
  GET  /api/changes?mod=       -> the mod's set: every file it tracks, what
                                    changed in it record by record, and whether
                                    the disk still says what you last wrote
  GET  /api/changes/export?set=  -> the set as one file (a zip)
  GET  /api/changes/files?set=   -> every file the set changed, as you last wrote
                                    it, at data/<path>, plus CHANGED_FILES.txt
  POST /api/changes/plan         -> {set, target} -> every record the set changed,
                                    three-way against the target's files
  POST /api/changes/apply        -> {set, target, picks:[{rel,key}]} -> write the
                                    picked records (one backup set + undo)
  POST /api/changes/import       -> {name, data (base64)} -> a set from a file
  POST /api/changes/adopt|forget -> take the disk as yours / drop the set
  POST /api/changes/switchplan|switch
                                 -> {mod, to} -> take the mod's active set out and
                                    put `to` in (null: just out), refused with the
                                    records it would conflict on (53)
  POST /api/changes/rename       -> {set, name}

Hidden resources (45)
  POST /api/buildings/hidden/plan|apply
                                 -> {mod, add, remove, acknowledged} -> the
                                    hidden_resources line with names added or
                                    taken off; a removal lists every province
                                    and clause it would darken and is refused
                                    until acknowledged (one backup + undo)

Campaign script by pieces (96f, see :mod:`unittransfer.campscript`)
  GET  /api/campscript?mod=&campaign= -> campaign_script.txt's top-level pieces
                                    (monitors, loops, counters, commands)
  POST /api/campscript/plan|/apply -> take the picked pieces out, through the raw
                                    editor's writer (one backup + undo)

Raw text (21, D11, see :mod:`unittransfer.rawtext`) - the escape hatch
  GET  /api/raw/files?mod=       -> every text file the toolkit reads, grouped,
                                    with its size, encoding and which screen
                                    edits it properly
  GET  /api/raw/file?mod=&rel=   -> one file as text, its line ending and a
                                    signature the save is checked against
  POST /api/raw/plan|/apply      -> the lines a save would change and what the
                                    toolkit's own reader makes of the result;
                                    then the write (backups + undo). Refused if
                                    the file changed on disk since it was read

EDU cleanup (export_descr_unit.txt as a whole, see :mod:`unittransfer.edusort`)
  GET  /api/edu/order?mod=       -> every section and the units in it, in the
                                    order a cleanup would leave them
  POST /api/edu/sort/plan|/apply -> tidy, tier, group and reorder the whole unit
                                    file. `marks` sets a unit's tier, variant or
                                    classification; `style` is how the section
                                    banners are drawn
                                    file (one backup + undo). `plan` never
                                    returns the new text, only what would change

Campaign Map mode (the ten TGA layers and descr_regions.txt, see
:mod:`unittransfer.campmap`). Every read route below takes `&campaign=`: a
campaign that ships its own copy of a map file is drawn, probed, checked and
painted on it (`Registry.map_for`, 22c; painted since R-20261205-7BF35F). Only a
new province stays on world/maps/base.
  GET  /api/map?mod=[&campaign=] -> the manifest: tile grid, ten layers with
                                    what is wrong with each and which file each
                                    is drawn from (`rel`), the region table, and
                                    `campaign_map` - the files the campaign ships
                                    and whether the brush paints what is shown
  GET  /api/map/layer?mod=&code=&fit=[&format=rgb]
                                 -> one layer as PNG, cached on disk by mtime;
                                    with format=rgb, its raw RGB bytes and its
                                    size in X-Map-Width/-Height - what the map
                                    screen reads, because a browser may alter a
                                    picture's pixels (see campmap.layer_rgb)
  GET  /api/map/terrain?mod=&campaign=&season=[&gap=][&format=png]
                                 -> 23a, D7/T1. The map drawn with the mod's own
                                    aerial-map ground textures. Without `format`,
                                    the facts: how many textures, how many tiles
                                    have none and why each one does not. With
                                    format=png, the composite itself, built once
                                    and kept on disk under a key carrying every
                                    texture the aerial file names
  GET  /api/map/legend?mod=&code=
                                 -> that layer's colours named and counted, and
                                    which of them means "nothing here"
  GET  /api/map/probe?mod=&x=&y= -> one tile as all ten layers name it
  GET  /api/map/markers?mod=&campaign=
                                 -> everything in descr_strat.txt that stands on
                                    a tile: settlements, characters, forts,
                                    watchtowers and trade resources (17d)
  GET  /api/map/region?mod=&name=
                                 -> one region: its record, its pixels, its
                                    neighbours, the pickers its boxes need, its
                                    mercenary pool (18a) and the two names the
                                    player reads for it (19a)
  POST /api/map/plan|/apply      -> edit one region of descr_regions.txt. The
                                    save also deletes map.rwm, because the game
                                    reads the compiled map in preference to the
                                    text (one backup set + undo)

The paint tool (16e, see :mod:`unittransfer.campaint`). Every route below acts
on one unsaved paint session per mod, held in memory; the strokes go into the
very layer images the routes above are served from, so the probe and the legend
show the unsaved map rather than the one on disk.
  GET  /api/map/palette?mod=     -> what each paintable layer may be painted,
                                    and the sea colours measured off this map
  POST /api/map/paint            -> one stroke: pointer samples in, the tiles
                                    that changed out
  POST /api/map/recolour        -> 36. Repaint every tile of one province in a
                                    new colour, as one undoable stroke. The
                                    record's colour line is written by the
                                    same save, and nothing is renumbered
  POST /api/map/recolour_cancel -> forget the pending recolour; the pixels
                                    stay on the undo stack
  POST /api/map/paint_undo|_redo -> one step of the unlimited stack
  POST /api/map/paint_reach      -> land a province's town cannot walk to, and who could have it;
                                    paint_give {pieces?} hands it over, paint_carve {at,share?}
                                    grows the wizard's province there, paint_coast {box,strength,
                                    ragged} smooths a coast: each one stroke (maphelpers.py)
  POST /api/map/settlement_typical -> {region,kind,level,owner} -> the buildings most of
                                    the campaign's settlements of that kind and size start with
  POST /api/map/paint_state      -> what is unsaved, without changing anything
  POST /api/map/paint_discard    -> throw the session away and re-read the disk
  GET  /api/map/spawns?mod=&campaign=
                                 -> 37a. Everything the campaign script
                                    spawns and where: the armies, their
                                    units, the province each lands in and
                                    which are at sea. Read-only
  POST /api/map/spawn_export     -> the same list as a CSV in the cache
                                    folder. The script is never written
  GET  /api/map/rebels?mod=&campaign=
                                 -> 35. Both directions at once: every rebel
                                    faction this mod declares with its category,
                                    its chance, its units and the provinces that
                                    name it, plus the values no block declares
                                    and the provinces that name none
  POST /api/map/rebel_plan|_apply
                                 -> move a set of provinces onto one rebel
                                    faction, in the descr_regions.txt that
                                    campaign actually reads
  GET  /api/map/mercs?mod=&campaign=&faction=
                                 -> 32b. Every pool and unit line with its gates
                                    resolved for that faction (or for nobody):
                                    the EDU, religions, factions, crusading,
                                    events and years, and the reverse index
                                    from a unit to the pools selling it
  GET  /api/map/climates?mod=&campaign=
                                 -> 34. Every climate this mod declares as a
                                    slot - its colour, its tiles, whether it
                                    has a texture block and whether the battle
                                    map knows its name - plus the donors, the
                                    two spare names and the state of the lookup
  POST /api/map/climate_plan|_apply
                                 -> declare one climate across the four files
                                    that have to agree: descr_climates.txt,
                                    descr_aerial_map_ground_types.txt,
                                    text/climates.txt and the lookup list.
                                    map_climates.tga is the brush's and is not
                                    written here
  GET  /api/map/region_delete?mod=&name=&campaign=
                                 -> 24, G1. What deleting this province would
                                    have to reach: the neighbours that could
                                    inherit its land, ordered by how much border
                                    each shares, and what stands on its tiles
  POST /api/map/region_delete_plan|_apply
                                 -> the whole delete, worked out and then
                                    written: the tiles repainted to the heir,
                                    the record out of every descr_regions.txt,
                                    the settlement block, the win conditions,
                                    the pool, the music type, the lookup pair
                                    and the battle tiles. The campaign script is
                                    listed and never written
  GET  /api/campnew?mod=         -> 24, M15. The campaigns a new one could be
                                    copied from, and what copying each costs
  GET  /api/mapnew?mod=          -> 26b: what a new map can be made of - the
                                    campaigns to copy, factions, climates
  POST /api/mapnew/plan|apply    -> a new campaign on a map made from nothing
  POST /api/campnew/plan|apply   -> make a new campaign folder from one that
                                    works, minus the compiled map, with its own
                                    header and its own new-game menu keys
  GET  /api/campimport?mod=&from= -> 73, M7. The campaigns another mod has
                                    that this one could import
  POST /api/campimport/plan|apply -> a campaign of another mod made a new
                                    campaign of this one, its map with it:
                                    each faction mapped onto a slot here, and
                                    every unit, building, trait, resource,
                                    religion and rebel type this mod lacks
                                    substituted, mapped or left out and named.
                                    One backup, one Undo
  GET  /api/map/strat_scene?mod= -> 97d. The strat model of every character type
                                    per faction, each settlement level, fort and
                                    watchtower per culture, for the 3D campaign map
  GET  /api/settlemodel?mod=     -> 74. Every culture's model lines, each with
                                    whether its model is on disk
  GET  /api/settlemodel/models?mod=
                                 -> the settlement models a mod ships
  POST /api/settlemodel/plan|apply
                                 -> a model from another mod or from disk,
                                    copied with the textures it names into a
                                    folder where nothing is written over, and
                                    put on one culture's level or fort line
  GET  /api/edbimport/lines?mod=&from=
                                 -> 76. Every building line of ``from``, and
                                    whether ``mod`` has one by that name, with
                                    ``mod``'s factions and cultures to map onto
  GET  /api/osm?mod=              -> 25. The real-world map: whether it is on,
                                    the servers it would use, and this map's box
  GET  /api/osm/tile/Z/X/Y       -> one OpenStreetMap tile, cached on disk
  GET  /api/osm/tile/STYLE/Z/X/Y?year=
                                 -> 87b. a tile of another style (topo, hot,
                                    relief, ohm with its year)
  GET  /api/osm/picture?mod=&style=&year=&width=&format=png|svg
                                 -> 87b. the box as a picture in the map's frame
  GET  /api/osm/search?mod=&q=   -> places inside the box, each with its tile
  GET  /api/osm/world?q=         -> 87a. places anywhere, for the world picker
  POST /api/osm/box              -> keep, import (bbox_coords.txt) or clear the box;
                                    with fit=width|height, given the map's shape
  POST /api/osm/coast            -> the real coastline over the map, and what it
                                    says about the map's sea; nothing written
  POST /api/osm/water            -> 87c. OSM's seas, lagoons and lakes over the map,
                                    and the land tiles inside them; nothing written
  POST /api/osm/historic         -> 87f. historic sites (his 21 tags) over the map's
                                    box, each with its tile, and historic_features.txt;
                                    or, given a box and no mod, over that box alone
  GET  /api/osm/chunks?mod=       -> 87g. every Overpass fetch kept for the map's box,
                                    its chunks numbered, which failed and what each found
  GET  /api/osm/bundle?mod=&picture=&year=&width=
                                 -> 87h. the map bundle, a zip in Mylae's layout: the
                                    layers as on disk, bbox_coords.txt, reference/
                                    map_regions.txt and the historic sites kept
  POST /api/osm/refetch          -> 87g. one chunk of a kept fetch asked again alone,
                                    what it finds merged in: {kind, key, n}
  POST /api/map/osm_coast|osm_boundary|osm_water
                                 -> the water side made sea, or a place's
                                    boundary painted onto a region: one stroke
                                    of the paint tool each, undone like any other
  POST /api/edbimport/plan|apply
                                 -> building lines from another mod: the blocks
                                    with every faction mapped, what ``mod`` lacks
                                    left out and named, their text keys and
                                    cards. One backup, one Undo
  POST /api/map/region_start|_cancel
                                 -> the new-region wizard's record, decided
                                    before a pixel of it is painted
  POST /api/map/region_vocab     -> the wizard's pickers: the creator factions,
                                    the owners, the music types and which
                                    campaigns read this map (B1)
  POST /api/map/paint_plan|_apply
                                 -> write every painted layer, the new region's
                                    record, and (19a) the two names the player
                                    reads for it, in one backup set + undo

The validator (16f, see :mod:`unittransfer.mapcheck`). Run against the map the
session is holding, so it answers "would what I am about to save load?" rather
than "does what is on disk load?".
  GET  /api/map/check?mod=&campaign=
                                 -> every rule, its findings, what could not be
                                    checked and why, and the stamped baseline
  POST /api/map/baseline         -> stamp what is already wrong as inherited, or
                                    clear the stamp (`action`: take / clear)
  POST /api/map/fix_plan|fix_apply
                                 -> campaign-map repair actions, in one
                                    backup set + undo
  GET  /api/mapgen?mod=          -> 27: what the layer generators offer
  POST /api/map/gen_plan|gen_apply
                                 -> 27: heights, ground types, climates or
                                    rivers made for the map, previewed, then
                                    written with one Undo; ``rect`` keeps one
                                    inside a rectangle of tiles
  POST /api/map/gen_area         -> the box around the land no region claims
  POST /api/map/resize_plan|resize_apply
                                 -> 26a: grow or shrink the map by four margins,
                                    every coordinate in the mod moved with it

Query, themes and information maps (16g, see :mod:`unittransfer.mapquery`)
  GET  /api/map/query/vocab?mod=&campaign=
                                 -> every filter with the values it can take,
                                    every theme and information map, and the
                                    reason on each one that cannot be asked
  GET  /api/map/colouring?mod=&code=&campaign=
                                 -> one theme or information map: the region to
                                    colour table the browser paints, its legend
                                    and any faction colour that had to be swapped
  POST /api/map/query            -> {rules, match} -> which provinces match, why
                                    each one does, and the colour table for them
  POST /api/map/export           -> the same as a TGA in the cache: one picture
                                    (`what`: colouring / query) or Geomod's batch
                                    (`what`: factions, one file per faction).
                                    23b: `borders`, `border_position`
                                    (edge/inside) and `border_every` are the
                                    panel's, so the file draws the frontiers the
                                    screen does
  POST /api/map/fe_view          -> 37b: the front-end picture's own size, the
                                    frame that matches its shape and the zoom
                                    that draws it at 1:1
  POST /api/map/fe_export        -> the frame composed at that size and written
                                    as a TGA through the mod's own map_FE.tga
                                    header

Settlements and buildings (16h, see :mod:`unittransfer.stratedit`). The first of
the three sub-phases that write descr_strat.txt itself.
  GET  /api/map/settlement?mod=&campaign=&region=
                                 -> one settlement: its fields, its buildings
                                    with what the EDB says about each, who owns
                                    it, whether it is that faction's capital,
                                    and the pickers its boxes need
  POST /api/map/settlement_plan|_apply
                                 -> edit the fields, the building list and the
                                    owner. A move is one slice of lines lifted
                                    from between two faction blocks and put back
                                    between two others (one backup + undo).
                                    B2 (61): `action` delete | create (for a
                                    province with none, `owner`) | copy (into
                                    `to_mod`'s `to_campaign`, the write is there)

Characters, armies and the family tree (16i, see :mod:`unittransfer.stratchar`)
  GET  /api/map/faction?mod=&campaign=&faction=
                                 -> that faction's people: every character with
                                    their traits, ancillaries and army, the
                                    leader and heir, the character_records and
                                    the relative lines, and the pickers the
                                    boxes need
  POST /api/map/character_plan|_apply
                                 -> `action`: edit / add / delete / move. A new
                                    character is inserted after the faction's
                                    last one; a move is the block's own span
                                    lifted into another faction (one backup +
                                    undo)
  POST /api/map/rebel_fill_plan|_apply
                                 -> one generated general on every unoccupied
                                    rebel-held settlement tile, with its region
                                    creator as sub_faction (one backup + undo)

A horde start for a faction that holds nothing (72, D13, see
:mod:`unittransfer.hordestart`)
  GET  /api/map/horde?mod=&campaign=&faction=
                                 -> what the faction holds, its horde keys and
                                    roster, any emergent_faction event it has,
                                    the pickers, and a dry plan of each mode
  POST /api/map/horde_plan|_apply
                                 -> `mode` start (named characters with armies
                                    on free land in one province, and the
                                    family line) or emerge (the flag, an
                                    emergent_faction event, spawned_on_event);
                                    the horde keys written when missing. Up to
                                    three files, one backup + undo

Forts, watchtowers and resources (22a, 22b, see :mod:`unittransfer.stratobj`)
  GET  /api/map/objects?mod=&campaign=
                                 -> every fort, watchtower and trade resource
                                    in the campaign, where each is filed, the
                                    province under its tile, what is wrong with
                                    it with D10's nearest tile that would do,
                                    and the pickers the form needs
  POST /api/map/object_plan|_apply
                                 -> `kind` fort / watchtower / resource,
                                    `action` edit / add / delete / move, one
                                    line each. A new fort is filed under the
                                    province under its tile, opening that
                                    province's region section when it has none;
                                    a new resource goes where the file groups
                                    its own (one backup + undo)

The campaign's own settings (16j, see :mod:`unittransfer.stratcamp`). The third
sub-phase that writes descr_strat.txt, and the half of it that only ever
rewrites lines that are already there.
  GET  /api/map/campaign?mod=&campaign=
                                 -> the header's globals and flags, the three
                                    faction lists, the whole diplomacy matrix
                                    both ways, and every faction's own scalars
  POST /api/map/campaign_plan|_apply
                                 -> `what`: globals / rosters / standings /
                                    relationships / faction / create / delete.
                                    A save declares the runs of the file it may
                                    touch and how many lines it puts back, and
                                    the guard walks the two files rather than
                                    diffing them (one backup + undo)
  GET  /api/map/wins?mod=&campaign=
                                 -> descr_win_conditions.txt: every faction's
                                    long and short campaign, with the provinces
                                    checked against the map
  POST /api/map/wins_plan|_apply -> `action`: edit / add / delete, one faction's
                                    win conditions (one backup + undo)

Minor Files mode (the five small campaign files, see :mod:`unittransfer.minorfiles`)
  GET  /api/minor?mod=&tab=      -> one tab's whole list (rebels / religions /
                                    resources / cultures / names), with the
                                    findings counted per record
  GET  /api/minor/record?mod=&tab=&name=
                                 -> one record in full: its fields, spans, the
                                    pickers its boxes need and its text key
Guilds (18a, see :mod:`unittransfer.guilds`). ``export_descr_guilds.txt``, the
file the building side has refused against since Phase 12 and could not open.
  GET  /api/guilds?mod=          -> every guild, what it grants, how many trigger
                                    lines feed it, and the file's own findings
  GET  /api/guild?mod=&name=     -> one guild: its block, the triggers that award
                                    it points, and the pickers its boxes need
  POST /api/guilds/plan|/apply   -> add, edit or delete a guild and its triggers
                                    (one backup set + undo)

Settlement mechanics (59, :mod:`unittransfer.settlemech`). ``descr_settlement_mechanics.xml``.
  GET  /api/settlemech?mod=      -> the factor modifiers by family, the two
                                    population ladders, and the findings
  POST /api/settlemech/plan|/apply -> set, add or take out values

Campaign constants (38, see :mod:`unittransfer.campdb`). ``descr_campaign_db.xml``.
  GET  /api/campdb?mod=          -> every section and tag, typed off its own
                                    attribute, with what the archive says of it
  POST /api/campdb/plan|/apply   -> set values, or add a documented tag
                                    (one backup + undo)

The six export sound banks (47a, see :mod:`unittransfer.soundbanks`)
  GET  /api/soundbanks?mod=&file= -> one bank's blocks in file order, events inline
  POST /api/soundbanks/plan|/apply -> edit an event, or duplicate, rename or remove
                                    a block (one backup + undo)

The sound scripts (47b, see :mod:`unittransfer.soundscripts`)
  GET  /api/soundscripts?mod=&file= -> one descr_sounds_* script, blocks and lines
  POST /api/soundscripts/plan|/apply -> edit an event, a DEFAULT: or a setting, a
                                    selector's values, or copy/rename/remove a
                                    named event (one backup + undo)

The campaign folder's small files (18a, see :mod:`unittransfer.campfiles`)
  GET  /api/campfiles/descriptions?mod=&campaign=
                                 -> the campaign's menu title and one row a
                                    faction, from campaign_descriptions.txt
  GET  /api/campfiles/movies?mod=&campaign=
                                 -> descr_faction_movies.xml as one row a
                                    faction, with the four movie slots
  GET  /api/campfiles/mercenaries?mod=&campaign=&region=
                                 -> every pool in descr_mercenaries.txt and
                                    which one that province draws on
  GET  /api/map/campaigns?mod=   -> 20b, D14: every campaign the mod ships, at
                                    any depth, with its dates, its rosters,
                                    what stands in it, which of the campaign
                                    folder's files it has and whether it ships
                                    map layers of its own
  POST /api/campfiles/plan|/apply
                                 -> one save over any of the three (`what`:
                                    descriptions / movies / mercenaries). A
                                    description write goes into the .txt and
                                    recompiles the .strings.bin beside it

Mercenary pools (32a, see :mod:`unittransfer.mercpools`). The one reader and
writer of descr_mercenaries.txt; G3's pool picker above goes through it.
  GET  /api/mercpools?mod=&campaign=
                                 -> every pool, every unit line whole: exp, cost,
                                    replenish, max, initial and the optionals
  POST /api/mercpools/plan|/apply
                                 -> `action`: unit_edit / unit_add / unit_delete /
                                    pool_add / pool_delete / region_move
                                    (one backup + undo)

Events and disasters (18b, see :mod:`unittransfer.campevents`). The two files
that say what happens without anybody doing it, and the first customers for
17d's marker layer after 17d itself.
  GET  /api/campevents/events?mod=&campaign=
                                 -> every block in descr_events.txt with its
                                    dates, positions and what is wrong with it
  GET  /api/campevents/disasters?mod=
                                 -> descr_disasters.txt (under world/maps/base,
                                    not in the campaign folder), same shape
  POST /api/campevents/plan|/apply
                                 -> add, edit or delete one block in either
                                    (`what`: events / disasters). Backups + undo

The names a new record needs (19a, see :mod:`unittransfer.namekeys`). Both of
these are "a record was written and the words the player reads for it were not",
and one of them closes a finding the validator reports against our own output.
  GET  /api/namekeys/pool?mod=&faction=
                                 -> 96f: that faction's first names and surnames,
                                    each with the words names.txt shows
  POST /api/namekeys/plan|/apply -> `what`: region_names writes the province and
                                    settlement lines of
                                    imperial_campaign_regions_and_settlement_names.txt;
                                    name_pool puts a character's name in the
                                    faction's descr_names.txt section AND gives
                                    it a key in text/names.txt, which are one job
                                    because either alone still shows a token.
                                    Both recompile the .strings.bin they wrote
                                    (one backup set + undo)

Renaming a thing whose name is its identity (19b, see :mod:`unittransfer.renames`).
  POST /api/renames/plan|/apply  -> `subject`: region / settlement / faction,
                                    `old`, `new`. The plan lists every file and
                                    line it would rewrite, every occurrence in a
                                    campaign script (which it refuses to edit),
                                    and every other line in the mod that writes
                                    the word and is left alone. One backup set
                                    for all of it - a rename half applied is a
                                    mod that will not load

  GET  /api/minor/pip_preview?mod=&name=&colour=
                                 -> 96f: a new religion's pip drawn from nothing
                                    (its first letter on a disc), as PNG
  POST /api/minor/plan|/apply    -> add, edit or delete one record. A religion's
                                    save is four files at once - its block, the
                                    `religions` list, descr_religions_lookup.txt
                                    and text/religions.txt (backups + undo)

Strings mode (compiled data/text/*.strings.bin, see :mod:`unittransfer.strings`)
  GET  /api/strings?mod=         -> every archive: entry count, .txt state, size
  GET  /api/strings/entries?mod=&file=&q=&limit=&offset=
                                 -> that archive's rows, filtered and paged here
                                    rather than in the page (names.txt is 20 757)
  POST /api/strings/plan|/apply  -> edit entries, or `action: 'rebuild'` to
                                    recompile the archive from the .txt beside it
                                    (backups + undo, same as a transfer)

Sounds mode (the unit voice bank, see :mod:`unittransfer.sounds`)
  GET  /api/sounds?mod=          -> accents/classes, donors, and every unit split
                                    into "has a voice entry" / "doesn't"
  POST /api/sounds/plan | /apply -> stage voice edits, then write them (backups +
                                    undo, same as a transfer)

Buildings mode (export_descr_buildings.txt, see :mod:`unittransfer.buildings`)
  GET  /api/buildings?mod=&culture=
                                 -> every building line, light (the browser grid);
                                    `culture` picks which per-culture name shows
  GET  /api/buildings/variants?mod=&line=&culture=
                                 -> one building line beside its city/castle
                                    twin, tier by tier, with every unit marked
                                    as trained on both sides or on one
  GET  /api/building?mod=&line=&culture=
                                 -> one line in full: levels, stats, capabilities,
                                    recruit pools, which cultures have art and
                                    every culture's name / description
  GET  /api/buildings/checks?mod=&line=
                                 -> recruitment checks: units that stop being
                                    recruitable further up a chain, units one
                                    settlement type has and its city/castle twin
                                    does not, and units listed twice in a level.
                                    No `line` = every line with a finding
  GET  /api/buildings/unit?mod=&type=&culture=
                                 -> every recruit pool in the mod that trains one
                                    unit, so its numbers can be compared (and
                                    edited) across all the trees at once
  GET  /building_icon?mod=&culture=&level=&kind=&any=
                                 -> the small / constructed icon, falling back to
                                    unpacked vanilla art, then to a placeholder
  POST /api/buildings/plan|/apply-> preview then write EDB + building-name edits
  POST /api/buildings/art/plan|/apply -> copy a level's pictures into other cultures
                                    (backups + undo, same as a transfer). `also`
                                    carries edits to further building lines, saved
                                    in the same pass - mirroring into the castle
                                    variant and cross-tree pool edits both use it
```
