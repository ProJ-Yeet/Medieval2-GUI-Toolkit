"""Local web server for the Unit Transfer UI (Stage 4).

Serves a single-page app to browse a source mod's units faction-wise (with icons),
pick a destination mod, and transfer units with options + conflict resolution.
Transfers apply in-place into the destination mod (backing up first) and every
transfer is logged with an undo.

API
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
  GET  /api/map/spawns?mod=&campaign=\n                                 -> 37a. Everything the campaign script\n                                    spawns and where: the armies, their\n                                    units, the province each lands in and\n                                    which are at sea. Read-only\n  POST /api/map/spawn_export     -> the same list as a CSV in the cache\n                                    folder. The script is never written\n  GET  /api/map/rebels?mod=&campaign=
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
"""
from __future__ import annotations

import base64
import io
# the POST handler imports base64 locally further down, which makes the bare
# name local to all of it; routes above those lines use this
from base64 import b64decode as _b64decode
import json
import os
import hashlib
import re
import shutil
import threading
import time
import urllib.parse
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List, Optional

from . import (bmdb, buildings, cards, cleaner, codeview, config, dupes, edit,
               modflags, modfiles, sounds, stratmap)
from . import mapgen, mapnew, mapresize, modfork, gamelog, modreport, rehearse, voices, emblem, mapdraw, artbrowse, unittypical, bannermaker, artrecolour, stratfamily, scripts
from . import armengine, armory, armbake, armlib, armreskin, armtargets, armunit, flagbearer, stratbuild, folderimport, loosemesh, meshfolder, modeldb, modeltext, weaponswap
from . import report, vegtext, culturechange, campscript
from . import animkit
from . import engines as engines_mod
from . import menusheets
from . import stratscene
from . import manytowns
from . import packdupes
from . import ancillaries, areaeffects, campimport, edbimport, mapbundle, maphelpers, osmmap, osmsites, settlemodel, heroabilities, hordestart, walls, characters, charmodels, projectzip, campaint, campdb, campevents, campfiles, campmap, campnew, campstrat, cas, casanim, animedit, animpack, animslot, animview, modelexport, launchcheck, packhouse, settlemech, fileswap, factionsites, sidefiles, banners, changesets, health, climatenew, guilds, mapcheck, mapfe, mapquery, mapterrain, mercpools, regiondel, edusort, factionaudit, factionbring, factionclone, factions, images, mesh, minorfiles, namekeys, portrecords, rawtext, rebelpools, renames, soundbanks, soundscripts, spawns, sprites, stratcamp, stratchar, stratedit, stratobj, strings, traits, triggers, winconds
from . import lookalike, marks, unitlib, unrecruitable, unusedunits
from . import eop as _eop
from . import logutil
from . import i18n
from .logutil import log, setup as setup_logging
from . import icons
from .icons import IconCache
from .mod import Mod, ModDataError
from .transfer import (TransferOptions, plan_transfer, plan_picked, apply_transfer, undo, revert_to,
                       base_field_groups_for, compose_with_base, mount_base_import,
                       officer_base_import, unit_model_index)
from . import i18n as _i18n

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def web_stamp() -> str:
    """One short hash of the UI's own files (name, size, time), for ?v= on scripts.

    index.html is never stored and names every script with this stamp, so a
    stamped script may be kept for good: a new build, or a file edited in
    place, gives a new stamp and the browser fetches that one fresh.
    """
    h = hashlib.sha1()
    for f in sorted((WEB_DIR / "js").glob("*.js")):
        st = f.stat()
        h.update(f"{f.name}:{st.st_size}:{st.st_mtime_ns};".encode())
    return h.hexdigest()[:12]

# Liveness: the page sends /api/heartbeat every few seconds and /api/bye when its
# tab closes, so the (often windowless) server shuts down instead of lingering and
# holding the port. A watchdog thread does the actual shutdown.
#: ``last_beat`` is the page's own heartbeat and is what proves a browser really
#: rendered the UI; ``last_seen`` is any other request from it. The watchdog
#: takes the later of the two, so a page that is busy fetching cannot be
#: mistaken for a page that has gone away.
_LIVENESS: Dict[str, Optional[float]] = {"last_beat": None, "pending_close": None,
                                         "last_seen": None}


def page_ever_loaded() -> bool:
    """True once a browser has actually rendered the UI and started heartbeating.

    The one trustworthy "did a browser really open?" signal. ``webbrowser.open()``
    returns True on Windows even when nothing opens (no default browser, a broken
    file association, a blocked handler), so the launcher can't rely on it - but a
    heartbeat can only come from a real page that really loaded.
    """
    return _LIVENESS["last_beat"] is not None
_BYE_GRACE = 8.0          # seconds after a tab-close beacon before we stop (survives a refresh)
#: Seconds of total silence before we stop. Generous on purpose: the cost of
#: waiting too long is a server holding a port nobody wanted; the cost of firing
#: too early is killing the tool under someone who is still using it.
_DEAD_MAN = 300.0

#: Paths that must NOT count as a sign of life. ``/api/ping`` is how a second
#: launch asks "are you already running", and answering it is not evidence that
#: anyone still has the page open.
_NOT_ALIVE = ("/api/ping", "/api/bye")

#: (mod, unit, kind) whose missing card art the log has already noted
_NO_ART_LOGGED: set = set()


def note_request(path: str) -> None:
    """Any request from the page is proof the page is alive - not just heartbeats.

    The heartbeat used to be the only thing keeping the server up, and it is a
    ``setInterval`` in the tab: the browser throttles those in a background tab,
    and it shares the origin's ~6 connections with every unit-card request the
    grid is making. Both happened at once here - hundreds of slow icon reads out
    of a cloud-synced cache filled the connection pool, no heartbeat got through
    for two and a half minutes, and the watchdog shut down a server that was busy
    serving that very page. From the browser: black unit cards, "TypeError:
    Failed to fetch", a grey composer and a dead Settings button, all at once.

    Traffic *is* liveness, so every request now says so. The heartbeat stays as
    the proof of life for a page that is merely sitting there being read.
    """
    if path in _NOT_ALIVE:
        return
    _LIVENESS["last_seen"] = time.time()


def _restart_into(httpd, console: bool) -> None:
    """Hand this port to a fresh server, then get out of the way.

    Order matters and there is only one that works: the replacement cannot bind
    the port while we still hold it, and we cannot answer the request after we
    have stopped. So the reply goes out first, then this thread stops serving,
    closes the socket, spawns the replacement and ends the process. The page
    waits for the new server on the same address and reloads itself.
    """
    from . import startup
    app = Path(__file__).resolve().parent.parent / "app.py"
    port = httpd.server_address[1]
    # Spawn BEFORE stopping. Stopping first ends serve_forever, which unwinds
    # main() and takes the whole process with it - including this thread, before
    # it ever got to the spawn. The child is told to wait for the port instead.
    try:
        startup.spawn_server(app, ["--port", str(port), "--wait-port"],
                             console=console)
        log.info("RESTART replacement server starting%s - handing over port %d",
                 " with a console" if console else "", port)
    except Exception:
        log.error("restart: could not start the replacement - staying up",
                  exc_info=True)
        return
    try:
        httpd.shutdown()                     # stop serving (blocks until it has)
        httpd.server_close()                 # …and let go of the port
    except Exception:
        log.warning("restart: could not stop cleanly", exc_info=True)
    # This process must actually end: two servers on one port is the one outcome
    # worse than none.
    os._exit(0)


def should_stop(now: float, liveness: Optional[dict] = None) -> str:
    """'' to keep serving, otherwise why we are stopping. Pure, so it is testable.

    Two ways a server outlives its page: the tab was closed (it said so), or the
    tab went away without saying so (a crash, a killed browser). The second is a
    guess, and it used to be a bad one - see :func:`note_request`.
    """
    lv = _LIVENESS if liveness is None else liveness
    lb, pc, ls = lv["last_beat"], lv["pending_close"], lv.get("last_seen")
    alive = max(x for x in (lb, ls, 0.0) if x is not None)
    if pc is not None and now - pc > _BYE_GRACE and alive < pc:
        return "tab closed"
    if lb is not None and now - alive > _DEAD_MAN:
        return f"idle >{int(_DEAD_MAN)}s"
    return ""


def _liveness_watchdog(httpd) -> None:
    while True:
        time.sleep(2)
        why = should_stop(time.time())
        if why:
            log.info("browser %s - shutting down", why)
            threading.Thread(target=httpd.shutdown, daemon=True).start()
            return


# ---------------------------------------------------------------------------
# progress for the long jobs (the BMDB audit and the cleanup)
#
# Both are a single request that can run for many seconds, and a bar parked at a
# made-up width tells the user nothing. The page makes up a job id, passes it with
# the request and polls /api/progress?job=ID beside it; the job writes where it is
# under that id from its own thread (ThreadingHTTPServer serves the poll meanwhile).
_PROGRESS: Dict[str, dict] = {}
_PROGRESS_LOCK = threading.Lock()
_PROGRESS_TTL = 300.0        # seconds a finished job's last report is kept
_CANCELLED_JOBS = set()


def _progress_sink(job: str):
    """A ``(percent, label)`` callback the poller can read back, or ``None``."""
    job = (job or "").strip()
    if not job:
        return None

    def report(pct: int, label: str) -> None:
        now = time.time()
        with _PROGRESS_LOCK:
            for k, v in list(_PROGRESS.items()):
                if now - v["when"] > _PROGRESS_TTL:
                    _PROGRESS.pop(k, None)      # a page that never polled again
            _PROGRESS[job] = {"pct": pct, "label": label, "when": now}
    return report


def _progress_read(job: str) -> dict:
    with _PROGRESS_LOCK:
        rec = _PROGRESS.get((job or "").strip())
        return {"pct": rec["pct"], "label": rec["label"]} if rec else {}


def _progress_cancel(job: str) -> None:
    with _PROGRESS_LOCK:
        _CANCELLED_JOBS.add((job or "").strip())


def _progress_cancelled(job: str) -> bool:
    with _PROGRESS_LOCK:
        return (job or "").strip() in _CANCELLED_JOBS


def _strings_bin_wanted(body: dict) -> bool:
    """Whether to clear ``export_units.txt.strings.bin`` after this job.

    One setting, ``clear_strings_bin`` (on by default), decides it for every
    transfer / edit / voice change / cleanup - the game keeps showing the OLD
    unit text until that cache is gone, and it writes a fresh one on the next
    launch, so there is nothing to lose by clearing it every time.

    A job body may still say ``clear_strings_bin`` explicitly to override the
    setting for that one call (a batch transfer asks for it on its last unit
    only, and the tests switch it off).
    """
    if body.get("clear_strings_bin") is not None:
        return bool(body.get("clear_strings_bin"))
    return config.load_settings().get("clear_strings_bin", True)


def _clear_cache(mod_root, out: dict, rec: dict, mod_name: str,
                 rel: str = cleaner.STRINGS_BIN_REL) -> None:
    """Refresh the compiled cache for a finished job and record what it did.

    Recompiles it from the ``.txt`` the job just wrote where it can, and falls
    back to the old delete-and-let-the-game-rebuild where it cannot - see
    :func:`cleaner.refresh_strings_bin`.
    """
    cleaner.keep_compiled(mod_root, rec, rel)
    res = cleaner.refresh_strings_bin(mod_root, rel)
    out["strings_bin"] = res
    if res.get("rebuilt"):
        log.info("CACHE  rebuilt %s in %s (%d entries)", rel, mod_name,
                 res.get("entries", 0))
    elif res.get("deleted"):
        log.info("CACHE  cleared %s in %s", rel, mod_name)
    elif res.get("missing"):
        log.info("CACHE  %s not present in %s - nothing to clear", rel, mod_name)
    else:
        log.warning("CACHE  not cleared: %s", res.get("error"))
    config.update_log(rec.get("id", ""), strings_bin=res)


def _stat_sig(path: Path) -> tuple:
    """(name, size, mtime) of one file, or a miss that compares unequal to none.

    A file that is not there and a file that is are different states, and both
    have to be noticed: a layer added to a mod while the tool is open must
    invalidate what was read without it.
    """
    try:
        st = path.stat()
        return (path.name, st.st_size, int(st.st_mtime_ns))
    except OSError:
        return (path.name, -1, -1)


def _safe_stem(name: str) -> str:
    """A mod name reduced to something safe to use as a folder name."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", (name or "pack").strip()).strip("._") or "pack"


#: How long a resolved mod is trusted before its files are stat'ed again. Short
#: enough that editing a mod's file in another program still shows up on the next
#: click; long enough that a page full of unit cards resolves the mod once
#: instead of once per card.
REVALIDATE_SECONDS = 1.0


class Registry:
    def __init__(self, cache_dir: Path):
        self.icons = IconCache(cache_dir)
        self._mods: Dict[str, Mod] = {}
        self._sigs: Dict[str, tuple] = {}      # name -> on-disk signature when cached
        # name -> extracted root, for unit packs mounted this session
        self._packs: Dict[str, Path] = {}
        self._libraries: Dict[str, Path] = {}
        # ThreadingHTTPServer serves the ~dozens of icon requests of one page
        # concurrently; Mod's cached_property parsers and this dict are not
        # thread-safe, so serialise mod resolution + first-parse behind a lock.
        self._lock = threading.RLock()
        # name -> when this mod was last checked against the disk. Every request
        # used to re-scan the mods folder and stat thirteen files before it could
        # be answered, all of it inside the lock above: a screen of unit cards is
        # hundreds of requests, so they queued behind each other for no reason.
        # An on-disk edit still shows up without a restart, just up to a second
        # later - and our own writes call invalidate(), so they are immediate.
        self._checked: Dict[str, float] = {}
        # name -> (signature, CampaignMap). Its own cache rather than a field on
        # Mod: the map is half a second to read and most modes never touch it.
        self._maps: Dict[str, tuple] = {}
        #: (mod, campaign) -> (the map it was built from, the campaign
        #: files' signature, the fact table). See :meth:`map_facts`.
        self._facts: Dict[tuple, tuple] = {}

    @staticmethod
    def _signature(mod: Mod) -> tuple:
        """(size, mtime) of a mod's key data files, so an edit on disk is noticed.

        Lets a running server pick up a changed source bmdb / EDU / projectile file
        without a restart - every request rebuilds the Mod when the files move.
        """
        sig = []
        for p in (mod.edu_path, mod.export_units_path, mod.modeldb_path,
                  mod.descr_mount_path, mod.descr_projectile_path,
                  mod.descr_engines_path, mod.descr_mounted_engines_path,
                  mod.descr_engine_skeleton_path, mod.expanded_path,
                  mod.eds_path, mod.edb_path, mod.building_loc_path):
            try:
                st = p.stat()
                sig.append((p.name, st.st_size, int(st.st_mtime_ns)))
            except OSError:
                sig.append((p.name, -1, -1))
        return tuple(sig)

    # ---- mod discovery from the MED2 root ----
    def mods_root(self) -> Optional[Path]:
        root = config.get_med2_root()
        if not root:
            return None
        p = Path(root)
        # accept either the install root (has a 'mods' subfolder) or a mods folder itself
        if (p / "mods").is_dir():
            return p / "mods"
        return p

    def discover(self) -> Dict[str, Path]:
        mr = self.mods_root()
        out: Dict[str, Path] = {}
        if mr and mr.is_dir():
            for child in sorted(mr.iterdir()):
                if child.is_dir() and (child / "data").is_dir():
                    out[child.name] = child
        # A mounted unit pack is a mod like any other from here on - that is the
        # whole point of the format (see :mod:`unittransfer.pack`). Registering it
        # here means the composer, the base picker, the conflict handling, the
        # preview and the undo log all work on it with no import-specific code.
        for name, root in self._packs.items():
            if (root / "data").is_dir():
                out[name] = root
        # 136: the unit library's copies, sources that take no write
        self._libraries = unitlib.copies()
        guard = [os.path.abspath(p / "data").replace("\\", "/").lower() + "/" for p in self._libraries.values()]
        if guard != modfork.LIBRARY:
            modfork.READ_ONLY[:] = [x for x in modfork.READ_ONLY if x not in modfork.LIBRARY] + guard
            modfork.LIBRARY[:] = guard
        for name, root in self._libraries.items():
            out.setdefault(name, root)
        # The base game itself, read only: a source for transfers and a roster
        # and buildings to look at, its files read out of its packs as the
        # Kingdoms campaigns' are. Its data/ refuses every write (the write
        # guard); changing it is done in a mod made from it, unless Settings'
        # "Let me edit the base game" is ticked (base_locked).
        game = self.base_root()
        if game is not None and game.name not in out:
            out[game.name] = game
        return out

    def base_root(self) -> Optional[Path]:
        mr = self.mods_root()
        game = mr.parent if mr is not None and mr.name.lower() == "mods" else None
        if game is None or not ((game / "packs").is_dir() or (game / "data").is_dir()):
            return None
        ro = os.path.abspath(game / "data").replace("\\", "/").lower() + "/"
        if self.base_locked():
            if ro not in modfork.READ_ONLY:
                modfork.READ_ONLY.append(ro)
        elif ro in modfork.READ_ONLY:
            modfork.READ_ONLY.remove(ro)
        return game

    @staticmethod
    def base_locked() -> bool:
        """False once Settings' "Let me edit the base game" is ticked: its
        data/ then takes writes (loose files the game reads over its packs)
        and it is offered as a destination like any mod."""
        return not config.load_settings().get("edit_base_game")

    def is_base(self, name: str) -> bool:
        game = self.base_root()
        return game is not None and name == game.name

    # ---- unit packs mounted as read-only source mods ----
    def mount_pack(self, zip_path) -> dict:
        """Unpack a zip and register it as a source mod for this session."""
        from . import pack as pack_mod
        manifest = pack_mod.read_manifest(Path(zip_path))
        # named after the mod it CAME from, not the zip: the transfer engine puts
        # relocated assets in a folder named after the source, and
        # "unit_models/p-20260811-155044/" tells nobody anything
        # …and the source's name comes FIRST, because transfer._tag builds rename
        # suffixes from a mod's leading letters: "pack_Divide…" would tag every
        # renamed entry "_pack", which says nothing about where it came from.
        stem = _safe_stem(manifest.get("source_mod") or Path(zip_path).stem)
        with self._lock:
            name = f"{stem}_pack"
            n = 2
            while name in self._packs:
                name = f"{stem}_pack{n}"
                n += 1
            root = config.CONFIG_DIR / "packs" / name
            shutil.rmtree(root, ignore_errors=True)
            pack_mod.unpack(Path(zip_path), root)
            self._packs[name] = root
        log.info("PACK   mounted %s as %s", zip_path, name)
        return {"name": name, "root": str(root), "manifest": manifest}

    def unmount_pack(self, name: str) -> bool:
        with self._lock:
            root = self._packs.pop(name, None)
            self._mods.pop(name, None)
            self._sigs.pop(name, None)
        if root is None:
            return False
        shutil.rmtree(root, ignore_errors=True)
        log.info("PACK   unmounted %s", name)
        return True

    def is_library(self, name: str) -> bool:
        return name in self._libraries

    def is_pack(self, name: str) -> bool:
        return name in self._packs

    def names(self) -> List[str]:
        return list(self.discover())

    def get(self, name: str) -> Mod:
        """The mod, with its light databases already parsed."""
        return self._locate(name, warm=True)

    def describe(self, name: str) -> Mod:
        """The mod object, having read nothing.

        Home's readiness report and the M2TWEOP folder list ask only about files
        on disk. Warming the parsed databases for them meant a mod whose roster
        is missing could not even be asked WHY: the report that exists to say
        "this file is not there" was itself the request that died on it, and the
        card that should have explained the mod went blank instead.

        Deliberately does not stamp ``_checked``: the next real
        :meth:`get` must still take the slow path and warm the databases inside
        the lock, or it reopens the parse race that stamp exists to close.
        """
        return self._locate(name, warm=False)

    def _locate(self, name: str, warm: bool) -> Mod:
        with self._lock:
            fresh = self._checked.get(name)
            cached = self._mods.get(name)
            if (cached is not None and fresh is not None
                    and time.monotonic() - fresh < REVALIDATE_SECONDS):
                return cached
            paths = self.discover()
            if name not in paths:
                raise KeyError(name)
            # cache by resolved path; drop cache if the path changed OR any of the
            # mod's data files changed on disk (so edits to the source bmdb/EDU show
            # up without restarting the tool).
            key = str(paths[name])
            cached = self._mods.get(name)
            if cached is not None and str(cached.root) == key:
                if self._signature(cached) != self._sigs.get(name):
                    cached = None                # a data file changed -> reparse
            elif cached is not None:
                cached = None                    # mod path changed
            cold = cached is None
            if cold:
                cached = Mod(paths[name])
                self._mods[name] = cached
                self._sigs[name] = self._signature(cached)
            if not warm:
                # describe(): the object, not its contents - see its docstring
                return cached
            if cold:
                # The log has to say what the tool was doing while the screen was
                # still empty, and this is it: the first request for a mod reads
                # its files, everything after that is served from memory.
                log.info("PARSE  %s: reading its files (%s)", name, paths[name])
                started = time.perf_counter()
            # Warm the light parsed DBs *inside the lock* so concurrent icon /
            # units requests never trigger a cached_property parse race (which
            # would surface as sporadic 500s -> broken card images). The heavy
            # modeldb is left lazy; it's only needed by the serialised plan/apply.
            _ = cached.edu, cached.loc, cached.faction_names, cached.mounts
            if cold:
                # `faction_names` is the mod's whole name lookup, not its factions
                # (which /api/units counts) - say which, or the number reads as a
                # mod with 1941 factions in it.
                log.info("PARSE  %s: %d units, %d mounts, %d localised names in %.2fs",
                         name, len(cached.edu.units), len(cached.mounts),
                         len(cached.faction_names), time.perf_counter() - started)
            self._checked[name] = time.monotonic()
            return cached

    def invalidate(self, name: str):
        with self._lock:
            self._mods.pop(name, None)
            self._sigs.pop(name, None)
            self._checked.pop(name, None)
            self._maps.pop(name, None)
            for k in [k for k in self._facts if k[0] == name]:
                self._facts.pop(k, None)

    # ---- the campaign map, kept because building its index is not free ----

    @staticmethod
    def _map_signature(mod: Mod) -> tuple:
        """(size, mtime) of every file the map is read out of.

        The same trick as :meth:`_signature`, over a different set: the terrain
        header, the regions file and the ten layers. 16e paints through this
        server and calls :meth:`invalidate`, but a layer edited in Photoshop
        while the tool is open is a real workflow too, and this is what makes
        the next request notice.
        """
        base = mod.data / campmap.BASE_REL
        sig = []
        for rel in ("descr_terrain.txt", "descr_regions.txt"):
            sig.append(_stat_sig(base / rel))
        for ly in campmap.LAYERS:
            sig.append(_stat_sig(base / ly["file"]))
        return tuple(sig)

    @staticmethod
    def _campaign_signature(mod: Mod, campaign: str) -> tuple:
        """(size, mtime) of the campaign files the fact table is joined from.

        The map's own signature is not enough: a query reads descr_strat.txt,
        the mercenary pools and the win conditions, and none of those is a
        layer. Editing descr_strat.txt in a text editor while the panel is open
        is an ordinary workflow, and this is what makes the next query notice.
        """
        base = mod.data / campstrat.CAMPAIGN_DIR_REL / campaign
        return tuple(_stat_sig(base / rel) for rel in
                     (campstrat.STRAT_NAME, mapquery.MERCS_NAME,
                      mapquery.WIN_NAME)) + (
            _stat_sig(mod.data / mapquery.MUSIC_REL),)

    def map_facts(self, name: str, campaign: str = "") -> "mapquery.Facts":
        """This mod's campaign-map fact table, built once and kept.

        Held beside the map rather than inside it, and dropped when either the
        map object it was built from is replaced or a campaign file it was
        joined from changes on disk. The join is the expensive half of a query
        - one pass over descr_strat.txt and every settlement's buildings - and
        the filters after it are dictionary lookups, so a panel that changes a
        dropdown pays nothing.
        """
        campaign = campaign or campstrat.DEFAULT_CAMPAIGN
        mod = self.describe(name)
        cm = self.map_for(name, campaign)
        sig = self._campaign_signature(mod, campaign)
        with self._lock:
            held = self._facts.get((name, campaign))
            if held is not None and held[0] is cm and held[1] == sig:
                return held[2]
        facts = mapquery.Facts(mod, cm, campaign)
        with self._lock:
            self._facts[(name, campaign)] = (cm, sig, facts)
        log.info("QUERY  %s/%s: %d regions in %d ms", name, campaign,
                 len(facts.regions), facts.ms)
        return facts

    def map_for(self, name: str, campaign: str = "") -> "campmap.CampaignMap":
        """The map ``campaign`` is drawn and judged on.

        :meth:`campaign_map` - the base map, the object the paint tool paints -
        unless the campaign ships its own copy of a file a judgement reads, when
        it is :func:`campmap.campaign_map`'s object reading that folder first.
        Third Age Reforged's Fellowship campaign ships all thirteen; nothing else
        installed ships one that decides anything, so everywhere else this is
        :meth:`campaign_map` itself and an unsaved stroke is seen as it was.
        """
        base = self.campaign_map(name)
        with self._lock:
            return campmap.campaign_map(self.describe(name),
                                        campaign or campstrat.DEFAULT_CAMPAIGN, base)

    def campaign_map(self, name: str) -> "campmap.CampaignMap":
        """This mod's campaign map, read once and kept.

        Reading it is about half a second on DaC - the ten layers, the exact
        label image and the per-region pass - and every layer request, every
        probe and every stroke would otherwise pay it again. Held per mod,
        dropped when any file it was read from changes on disk.

        Raises :class:`campmap.MapError` when the mod has no map of its own,
        which is normal: most mods ship units and let the game's own map stand.

        :meth:`describe` rather than :meth:`get`, deliberately. A map needs
        ``data/world/maps/base`` and nothing else, and warming the unit
        databases first would mean a mod that ships only a map - or one whose
        roster is missing - could not have its map read at all, which is the
        same mistake Home's readiness report was fixed for.
        """
        mod = self.describe(name)
        with self._lock:
            held = self._maps.get(name)
            sig = self._map_signature(mod)
            if held is not None and held[0] == sig:
                return held[1]
            started = time.perf_counter()
            cm = campmap.CampaignMap(mod)
            # The expensive half, warmed inside the lock so two requests never
            # build it twice. Warmed in a try: a map whose layers disagree
            # cannot have an index, and refusing the whole map for it would
            # take away the one screen that says WHICH file is the wrong shape.
            # campmap.view degrades to the layer list; that is the answer here.
            try:
                regions = len(cm.index.regions)
            except campmap.MapError as exc:
                regions = -1
                log.info("MAP    %s: %s", name, exc)
            self._maps[name] = (sig, cm)
            # 89d: a save that re-read the map (a settlement, a character) is
            # not a reason to lose the strokes not yet saved. Carried here,
            # where the map is read, so the page's own reload after that save
            # already shows them - see campaint.PaintSession.rebase
            held = campaint.peek(name)
            # a session painting a campaign's own map is not this object's
            if (held is not None and held.cm.home is None and held.cm is not cm
                    and not held.rebase(mod, cm)):
                log.warning("MAP    %s: a painted layer changed on disk; the "
                            "unsaved strokes cannot follow the re-read", name)
        log.info("MAP    %s: %dx%d, %s, read in %.2fs", name,
                 cm.terrain.width, cm.terrain.height,
                 f"{regions} regions" if regions >= 0 else "no index (see above)",
                 time.perf_counter() - started)
        return cm


def _engine_groups(m: Mod, u) -> list:
    """Model-group names of the unit's siege engine, for the composer's summary.

    ['normal', 'dying', 'dead'] for a typical engine, [] when the unit has none or
    the engine isn't defined in this mod (a mounted engine has no model groups).
    """
    for name, defs in ((u.engine, m.engine_defs), (u.mounted_engine, m.mounted_engine_defs)):
        if not name:
            continue
        groups = [g.name for b in defs(name) for g in b.groups]
        return list(dict.fromkeys(groups))
    return []


def _mounted_engine_class(m: Mod, u) -> str:
    """The ``descr_engine_skeleton.txt`` entry a mounted engine's ``class`` names.

    A mounted engine has no model groups (the model is the mount's), so ``class``
    is the only thing pointing at an animation set - usually ``serpentine``,
    ``rocket_launcher`` or ``ballista``. '' when the unit has no mounted engine or
    this mod doesn't define it.
    """
    if not u.mounted_engine:
        return ""
    for b in m.mounted_engine_defs(u.mounted_engine):
        if b.engine_class:
            return b.engine_class
    return ""


def _unit_payload(m: Mod, u) -> dict:
    loc = m.loc.get(u.dictionary)
    disp = (loc.name.strip() if loc and loc.name else "") or u.type
    return {
        "type": u.type, "dictionary": u.dictionary, "name": disp,
        "category": u.category, "kind": u.kind(),
        "class": u.class_type, "ownership": u.ownership,
        "eras": {"0": u.era0, "1": u.era1, "2": u.era2},
        "attributes": u.attributes, "mercenary": u.mercenary_unit,
        "models": u.model_names(),
        # the soldier line's model and the armour-upgrade list separately: when the
        # upgrade list is nothing but the soldier model, "armour upgrades from the
        # source" names no model of its own and the composer ties the two rows
        # together (see transfer._follow_soldier_upgrades)
        "soldier_model": u.soldier_model, "armour_ug_models": u.armour_ug_models,
        "officers": u.officers, "mount": u.mount,
        # crew = ship / engine / mounted_engine / animal (drives the "Crew"
        # transfer option, greyed out when the unit has none). These name entries
        # in descr_ship / descr_engines / descr_mounted_engines / descr_animals,
        # NOT battle models - the siege engine is resolved separately below.
        "crew": [x for x in (u.ship, u.engine, u.mounted_engine, u.animal) if x],
        # siege engine: the descr_engines.txt / descr_mounted_engines.txt entry
        # this unit drives, and how many blocks + model groups it spans.
        "engine": u.engine, "mounted_engine": u.mounted_engine,
        "engine_groups": _engine_groups(m, u),
        # a mounted engine has no model groups: its `class` is the skeleton name
        "engine_class": _mounted_engine_class(m, u),
        # projectile(s) the unit fires (stat_pri/stat_sec slot 3); [] for melee.
        "projectiles": u.projectiles(),
        "has_card": m.find_unit_card(u) is not None,
        # 100c: the factions that wear a card of their own, and the folder a
        # card_pic_dir pins them all to
        "card_facs": m.own_card_factions(u), "card_pin": u.card_pic_dir or "",
        "has_info": m.find_unit_info(u) is not None,
        # M2TWEOP unit: defined in one of the extender's own files rather than in
        # data/export_descr_unit.txt. The UI badges these, and the 500-unit cap
        # does not apply to them.
        "eop": u.is_eop,
        "eop_file": _eop.rel_to_root(m, u.eop_file) if u.is_eop else "",
    }


#: How many log entries one page carries.
LOG_PAGE = 40
#: A summary longer than this is cut for the LIST. Nothing is lost - the whole
#: record is still in `config/transfers.json`, and the diagnostic log has the
#: detail - but one 310 KB entry (a mod-wide cleanup's file-by-file account) must
#: not decide how long the log takes to open.
LOG_SUMMARY_CAP = 4000
#: Dropped from a listed entry. `manifest` is the backup bookkeeping undo reads
#: server-side; the page has never used it, and it is most of the file's weight.
LOG_LIST_DROP = ("manifest",)


def log_page(mode: str = "", offset: int = 0, limit: int = LOG_PAGE) -> dict:
    """One page of the transfer log, newest first, plus what the filter needs.

    The log used to be sent whole, and the panel built HTML for every entry in
    it: 480 entries, 1.1 MB of JSON and 600 KB of markup for a screen that shows
    about six. It also has to be read off disk first, which on a machine where
    `config/` is inside OneDrive is where the "opening the log takes minutes"
    report comes from.

    `counts` is over the WHOLE log (a filter has to say what it would show), and
    `newer_count` is computed here because it needs the whole log too - it is
    what "Revert to here" reverts, and the page must not have to hold 480 entries
    to work out one number.
    """
    entries = config.load_log()
    counts: Dict[str, int] = {}
    for e in entries:
        counts[e.get("mode") or "transfer"] = counts.get(e.get("mode") or "transfer", 0) + 1

    # "how many applied, not-yet-undone writes to this same mod came after it"
    newer: Dict[str, int] = {}
    seen: Dict[str, int] = {}
    for e in reversed(entries):                       # newest first
        key = e.get("dest_root") or ""
        newer[e.get("id") or ""] = seen.get(key, 0)
        if e.get("applied") and not e.get("undone"):
            seen[key] = seen.get(key, 0) + 1

    picked = [e for e in reversed(entries)
              if not mode or (e.get("mode") or "transfer") == mode]
    total = len(picked)
    offset = max(0, offset)
    page = picked[offset:offset + max(1, limit)]

    out = []
    for e in page:
        item = {k: v for k, v in e.items() if k not in LOG_LIST_DROP}
        summary = item.get("summary") or ""
        if len(summary) > LOG_SUMMARY_CAP:
            item["summary"] = summary[:LOG_SUMMARY_CAP]
            item["summary_cut"] = len(summary) - LOG_SUMMARY_CAP
        item["newer_count"] = newer.get(e.get("id") or "", 0)
        out.append(item)
    return {"entries": out, "total": total, "offset": offset, "limit": limit,
            "counts": counts, "grand_total": len(entries), "mode": mode}


def build_units_response(m: Mod) -> dict:
    started = time.perf_counter()
    units = [_unit_payload(m, u) for u in m.edu.units]
    factions = sorted({f for u in m.edu.units for f in u.ownership})
    # Which units have no card is worth saying plainly: a blank card in the grid
    # is either "this mod ships no art for it" or "the conversion failed", and
    # those look identical on screen. Read off the payloads, which have just
    # looked every card up - not a second find_unit_card per unit for a log line.
    cardless = [p["type"] for p in units if not p["has_card"]]
    log.info("UNITS  %s: %d units, %d with a card, %d factions in %.2fs",
             m.name, len(units), len(units) - len(cardless), len(factions),
             time.perf_counter() - started)
    if cardless:
        log.debug("UNITS  %s: %d units ship no unit card: %s", m.name, len(cardless),
                  ", ".join(cardless)[:800])
    return {
        "mod": m.name,
        "factions": factions,
        # M2TWEOP state, so the picker can show the badge legend and the settings
        # panel can say whether the folders were configured or auto-detected
        "eop_dirs": [str(p) for p in m.eop_dirs],
        "eop_configured": [str(p) for p in _eop.configured_dirs(m)],
        "eop_count": len(m.edu.eop_units),
        "edu_count": len(m.edu.main_units),
        "faction_names": {f: m.faction_names.get(f.lower(), "") for f in factions},
        # "categories" is the refined kind (cavalry split into Cavalry /
        # Cavalry_Lance / Cavalry_Archer) - it drives the filter and the base picker.
        "categories": sorted({u.kind() for u in m.edu.units if u.kind()}),
        # 135: what has been marked to do later, by unit type
        "marks": marks.load(m),
        "classes": sorted({u.class_type for u in m.edu.units if u.class_type}),
        "units": units,
    }


def _edit_payload(plan) -> dict:
    """Preview shape of an edit plan (never the whole rewritten files -
    the modeldb alone is 20+ MB on a big mod)."""
    return {
        "mod": plan.mod.name,
        "unit_type": plan.unit_type,
        "resolved_type": plan.resolved_type,
        "resolved_dict": plan.resolved_dict,
        "action": "delete" if plan.request.delete else "edit",
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "files_written": ([f for f, on in (("export_descr_unit.txt", plan.edu_text),
                                           ("text/export_units.txt", plan.loc_text),
                                           ("unit_models/battle_models.modeldb",
                                            plan.modeldb_touched)) if on]),
        # every other file a `type` rename reaches, with how many lines in each
        "ref_counts": [{"file": f, "hits": n} for f, n in plan.ref_counts],
        "copies": [rel for _src, rel in plan.copies],
        "icon_copies": [rel for _src, rel in plan.icon_copies]
                       + [rel for _src, rel in plan.icon_converts],
        "deletes": list(plan.deletes),
        "new_entries": [n for n, _r, _p in plan.new_entries],
        "entry_updates": sorted(plan.entry_updates.keys()),
        "entry_renames": plan.entry_renames,
        "entry_deletes": list(plan.entry_deletes),
        "summary": plan.summary(),
    }


def _cleanup_payload(plan) -> dict:
    """Preview shape of a cleanup plan (file lists capped - a big mod exports
    thousands of files and the browser only needs enough to show the user)."""
    return {
        "mod": plan.mod.name,
        "target": str(plan.target or ""),
        "entry_deletes": list(plan.entry_deletes),
        "merges": [{"entry": a, "into": b} for a, b in plan.merges],
        "mount_deletes": list(plan.mount_deletes),
        "edu_rewritten": bool(plan.edu_text),
        "mounts_rewritten": bool(plan.mount_text),
        "export_count": len(plan.exports),
        "exports": [rel for _src, rel in plan.exports[:300]],
        "kept_files": plan.kept_files[:60],
        "kept_count": len(plan.kept_files),
        "orphan_count": plan.orphan_count,
        "orphan_bytes": plan.orphan_bytes,
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
    }


def _strat_payload(plan) -> dict:
    """Preview shape of a strat-map cleanup plan - the same fields the BMDB one
    answers with wherever the two mean the same thing, so the page's plan box is
    one function rather than two that drift."""
    return {
        "mod": plan.mod.name,
        "target": str(plan.target or ""),
        "file": stratmap.REL,
        "entry_deletes": list(plan.entry_deletes),
        "file_rewritten": bool(plan.strat_text),
        "export_count": len(plan.exports),
        "exports": [rel for _src, rel in plan.exports[:300]],
        "kept_files": plan.kept_files[:60],
        "kept_count": len(plan.kept_files),
        "orphan_count": plan.orphan_count,
        "orphan_bytes": plan.orphan_bytes,
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
    }


def _cards_payload(plan) -> dict:
    """Preview shape of a card cleanup plan. File lists capped: consolidating a
    big mod's info cards moves three thousand files and the browser needs enough
    to show what is happening, not all of it."""
    return {
        "mod": plan.mod.name,
        "target": str(plan.target or ""),
        "removed": plan.removed,
        "consolidated": plan.consolidated,
        "freed": plan.freed,
        "copy_count": len(plan.copies),
        "copies": [rel for _src, rel in plan.copies[:200]],
        "export_count": len(plan.exports),
        "exports": [rel for _src, rel in plan.exports[:300]],
        "delete_count": len(plan.deletes),
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
    }


def _sound_payload(plan) -> dict:
    """Preview shape of a voice-edit plan (never the whole rewritten voice bank -
    it is a megabyte of text the browser has no use for)."""
    return {
        "mod": plan.mod.name,
        "count": len(plan.ops),
        "eds_rewritten": bool(plan.eds_text),
        "edu_rewritten": bool(plan.edu_text),
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
    }


def _building_payload(plan) -> dict:
    """Preview shape of a building-edit plan.

    Like the voice-edit preview, the rewritten file itself is deliberately left
    out - the EDB is 17k lines and the page only needs the change list."""
    return {
        "mod": plan.mod.name,
        "line": plan.line,
        "edb_rewritten": bool(plan.edb_text),
        "loc_rewritten": bool(plan.loc_text),
        "edu_rewritten": bool(plan.edu_text or plan.eop_texts),
        "modeldb_rewritten": bool(plan.modeldb_text),
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
        # only a new tree carries these: it is the one building edit that has
        # something to say about art, and it says it rather than writing it
        "created": plan.created,
        "slots": plan.slots,
    }


def _sprite_prep_payload(plan) -> dict:
    return {
        "mod": plan.mod.name,
        "method": plan.request.method,
        "known": plan.known,
        "unknown": plan.unknown,
        "mounts": plan.mounts,
        "script_path": str(plan.script_path) if plan.script_path else "",
        "export_dir": str(plan.export_dir) if plan.export_dir else "",
        "cfg_edit": plan.cfg_edit,
        "lua": plan.lua,
        "warnings": plan.warnings,
        "summary": plan.summary(),
    }


def _sprite_convert_payload(plan) -> dict:
    return {
        "mod": plan.mod.name,
        "sets": [{"stem": s.stem, "model": s.model, "faction": s.faction,
                  "sheets": len(s.sheets)} for s in plan.sets],
        "install_dir": str(plan.install_dir) if plan.install_dir else "",
        "incomplete": plan.incomplete,
        "warnings": plan.warnings,
        "summary": plan.summary(),
    }


def _options_from(d: dict) -> TransferOptions:
    return TransferOptions(
        include_officers=bool(d.get("include_officers", True)),
        include_mount=bool(d.get("include_mount", True)),
        include_crew=bool(d.get("include_crew", True)),
        include_projectile=bool(d.get("include_projectile", True)),
        include_engine=bool(d.get("include_engine", True)),
        exclude_models=[str(m).lower() for m in (d.get("exclude_models") or [])],
        eop_target=d.get("eop_target", "auto"),
        banner_mode=("swap" if d.get("banner_mode") == "swap" else "port"),
        own_skins_only=bool(d.get("own_skins_only")),
        faction_map={str(k): str(v or "") for k, v in (d.get("faction_map") or {}).items()},
        mount_skins={str(k).lower(): str(v or "").lower() for k, v in (d.get("mount_skins") or {}).items()},
        import_effects=bool(d.get("import_effects")),
        set_recruitment=bool(d.get("set_recruitment")),
        on_conflict=d.get("on_conflict", "rename"),
        new_type=d.get("new_type") or None,
        new_dictionary=d.get("new_dictionary") or None,
        new_name=d.get("new_name") or None,
        base_type=d.get("base_type") or None,
        mode=d.get("mode", "new"),
        replace_type=d.get("replace_type") or None,
        models_only=[str(m).lower() for m in (d.get("models_only") or [])],
        import_card=bool(d.get("import_card", False)),
        import_info_card=bool(d.get("import_info_card", False)),
        soldier_from=d.get("soldier_from", "source"),
        officer_from=d.get("officer_from", "source"),
        mount_from=d.get("mount_from", "source"),
        crew_from=d.get("crew_from", "source"),
        upgrade_from=d.get("upgrade_from", "source"),
        import_mount_with_base=bool(d.get("import_mount_with_base", True)),
        import_officers_with_base=bool(d.get("import_officers_with_base", True)),
        bring_animations=bool(d.get("bring_animations", True)),
        keep_rebuildable=bool(d.get("keep_rebuildable", True)),
        field_overrides=dict(d.get("field_overrides") or {}),
        asset_conflict=d.get("asset_conflict", "mod_folder"),
        asset_reroute_dir=d.get("asset_reroute_dir") or None,
        icon_conflict=d.get("icon_conflict", "use_existing"),
        engine_conflict=d.get("engine_conflict", "use_existing"),
        make_mercenary=bool(d.get("make_mercenary", False)),
        merc_icons=bool(d.get("merc_icons", False)),
        sound_mode=d.get("sound_mode", "base"),
        sound_donor=d.get("sound_donor") or None,
    )


def _plan_payload(plan) -> dict:
    return {
        "unit_type": plan.unit_type,
        "resolved_type": plan.resolved_type,
        "resolved_dict": plan.resolved_dict,
        # what the player will see the unit called ("" = the source's own name)
        "resolved_name": plan.resolved_name,
        "unit_conflict": plan.unit_conflict,
        # the destination type already using this unit's dictionary ("" = none)
        "dict_conflict": plan.dict_conflict,
        # True when the TYPE itself is taken, not just the dictionary
        "type_conflict": plan.unit_conflict and not (
            plan.dict_conflict and plan.unit_type not in plan.dest.edu.by_type()),
        "skipped": plan.skipped,
        "on_conflict": plan.options.on_conflict,
        "base_type": plan.options.base_type or "",
        # "replace an existing unit": the destination unit rewritten in place
        # ("" in the normal mode). The composer uses it to say what happened and
        # to keep the 500-unit banner honest - a replacement adds no unit.
        "mode": plan.options.mode,
        # "battle-model entries only": no unit is written at all, so the composer
        # drops every panel that describes one and the summary reads differently
        "models_mode": plan.models_mode,
        "models_only": list(plan.options.models_only),
        "replace_type": plan.replace_type,
        "import_card": plan.options.import_card,
        "import_info_card": plan.options.import_info_card,
        "soldier_from": plan.options.soldier_from,
        "base_field_groups": list(dict.fromkeys(plan.base_field_groups)),
        "base_error": plan.base_error,
        "option_error": plan.option_error,
        "errors": list(plan.errors),
        "model_actions": [asdict(a) for a in plan.model_actions],
        "add_count": len(plan.add_entries),
        "asset_count": len(plan.asset_files),
        "icon_count": len(plan.icon_files),
        "asset_conflicts": [asdict(c) for c in plan.asset_conflicts],
        "asset_conflict": plan.options.asset_conflict,
        "icon_conflict": plan.options.icon_conflict,
        "mercenary": plan.mercenary,
        "sound_mode": plan.options.sound_mode,
        "sound_action": plan.sound_action,
        "sound_donor": plan.sound_donor,
        "sound_accent": plan.sound_accent,
        "sound_class": plan.sound_class,
        "sound_detail": plan.sound_detail,
        "mount_action": plan.mount_action,
        "mount_name": plan.mount_name,
        "mount_from_base_import": plan.mount_from_base_import,
        "mount_anim_donor": plan.mount_anim_donor,
        "mount_skeletons_swapped": plan.mount_skeletons_swapped,
        "officer_from_base_import": plan.officer_from_base_import,
        "officer_anim_donor": plan.officer_anim_donor,
        "officer_skeletons_swapped": plan.officer_skeletons_swapped,
        "projectile_actions": [{"name": n, "action": a, "detail": d}
                               for n, a, d in plan.projectile_actions],
        "projectile_effects_blanked": plan.projectile_effects_blanked,
        # what the M2EX destinations carry across instead of blanking
        "effect_actions": [{"name": n, "action": a, "detail": d}
                           for n, a, d in plan.effect_actions],
        "effect_assets": plan.effect_assets,
        # 92d: the banners the unit carries that the destination has not got
        "banner_actions": [{"kind": k, "name": n, "action": a, "detail": d}
                           for k, n, a, d in plan.banner_actions],
        # which destination faction each source faction lands as, and the
        # destination's factions to pick from, both with their in-game names
        "faction_rows": plan.faction_rows,
        "mount_skin_rows": plan.mount_skin_rows,
        "dest_factions": [{"code": f, "name": plan.dest.faction_names.get(f.lower(), "")}
                          for f in (plan.dest.faction_cultures if plan.faction_rows else [])],
        # 92c
        "skins_kept": plan.skins_kept, "skins_dropped": plan.skins_dropped,
        "skins_saved_files": plan.skins_saved_files,
        "skins_saved_bytes": plan.skins_saved_bytes,
        # 92b
        "recruit_pools": [{"line": a, "level": b, "requires": c}
                          for a, b, c in plan.recruit_pools],
        "recruit_none": plan.recruit_none,
        "recruit_missing_lines": list(plan.recruit_missing_lines),
        "engine_conflict": plan.options.engine_conflict,
        "engine_actions": [{"name": n, "action": a, "detail": d}
                           for n, a, d in plan.engine_actions],
        "engine_skeleton_actions": [{"name": n, "action": a, "detail": d}
                                    for n, a, d in plan.engine_skeleton_actions],
        "engine_assets": plan.engine_assets,
        "engine_vanilla_refs": plan.engine_vanilla_refs,
        "engine_dest_overrides": plan.engine_dest_overrides,
        "reroute_dir": plan.reroute_dir,
        "relocated_count": len(plan.path_map),
        "sprite_renames": plan.sprite_renames,
        # Only EDU units count against the vanilla 500 cap - M2TWEOP units are
        # loaded from the extender's own files, which is the point of them.
        "dest_unit_count": len(plan.dest.edu.main_units),
        "dest_eop_count": len(plan.dest.edu.eop_units),
        "dest_new_units": plan.dest_new_units,
        # M2TWEOP: where this unit's block will be written ("" = the EDU)
        "eop_target": plan.options.eop_target,
        "eop_file": _eop.rel_to_root(plan.dest, plan.eop_file) if plan.eop_file else "",
        "dest_has_eop": bool(plan.dest.eop_dirs),
        "source_is_eop": bool(getattr(
            plan.source.edu.by_type().get(plan.unit_type), "is_eop", False)),
        "excluded_secondaries": plan.excluded_secondaries,
        "missing_models": plan.missing_models,
        "missing_skeletons": plan.missing_skeletons,
        # which copied model asks for each missing skeleton, and the subset the
        # Soldier row owns - the composer warns beside that row, not in general
        "skeleton_models": plan.skeleton_models,
        # 79: weapon skeletons apart, and whether the pack or the modeldb was read
        "missing_weapon_skeletons": plan.missing_weapon_skeletons,
        "weapon_skeleton_models": plan.weapon_skeleton_models,
        "skeletons_from": plan.skeletons_from,
        # 83: the skeletons this transfer brings into the packs, each with what
        # happens to it, and the bytes appended; or why none could be brought
        "anim_port": ({"skeletons": [dict(x.payload(), weapon=x.name in plan.anim_port_weapons)
                                     for x in plan.anim_port.skeletons],
                       "totals": plan.anim_port.totals(), "renames": plan.anim_port.renames,
                       "source_packs": plan.anim_port.source_packs}
                      if plan.anim_port is not None else None),
        "anim_port_error": plan.anim_port_error,
        # 84: the loose files and descr_skeleton.txt blocks that keep them rebuildable
        "anim_loose": plan.anim_loose.payload() if plan.anim_loose is not None else None,
        "soldier_model_name": plan.soldier_model_name,
        "soldier_skeletons_missing": plan.soldier_skeletons_missing(),
        # graded the same way: a missing skeleton is blamed on the slot whose fix
        # is real, and an armour-upgrade one is cosmetic rather than a crash
        "mount_skeletons_missing": plan.mount_skeletons_missing(),
        "officer_skeletons_missing": plan.officer_skeletons_missing(),
        "cosmetic_skeletons_missing": plan.cosmetic_skeletons_missing(),
        "base_soldier_model": plan.base_soldier_model,
        "soldier_anim_changed": list(plan.soldier_anim_changed),
        "missing_assets": plan.missing_assets[:20],
        "warnings": plan.warnings,
        "summary": plan.summary(),
    }


def _log_summary(summary: str) -> None:
    """A finished job's plan summary under its own log line: every line but
    the first (the job's name, which the caller has just logged), indented."""
    for line in summary.splitlines()[1:]:
        line = line.strip()
        if line:
            log.info("   %s", line)


class Handler(BaseHTTPRequestHandler):
    registry: Registry = None
    # 2026-11-25: HTTP/1.1, the connection kept for the next request. One
    # connection per request (HTTP/1.0, until now) left a port pair in
    # TIME_WAIT for each, about two minutes; icons, scripts and models switched
    # fast made thousands, Windows ran short of ports and refused the
    # browser's connect (WSAEACCES, "net::ERR_NETWORK_ACCESS_DENIED", "Failed
    # to fetch"): 731 of 3,000 quick connections, measured. Safe because every
    # reply goes through _send with a Content-Length and every POST body is
    # read before the handler runs. tests/test_server_keepalive.py
    protocol_version = "HTTP/1.1"
    # An idle kept connection is let go after this long; the browser drops
    # its own sooner (5 min), so it is normally the one that closes.
    timeout = 600

    #: Requests the page makes by the dozen (scripts, pictures, unit cards, map
    #: tiles) or on a timer (progress polls, heartbeats, the activity batches).
    #: A line for each of these buried everything else in server.log and
    #: rotated the run that went wrong out of it, so only their failures are
    #: written; every other request keeps its line.
    QUIET_PATHS = frozenset({"/favicon.ico", "/icon", "/api/progress",
                             "/api/heartbeat", "/api/ping", "/api/activity"})
    QUIET_PREFIXES = ("/js/", "/vendor/", "/img/", "/i18n/", "/api/osm/tile/")

    def log_request(self, code="-", size="-"):
        try:
            ok = int(code) < 400
        except (TypeError, ValueError):
            ok = False
        if ok:
            path = getattr(self, "path", "").split("?", 1)[0]
            if path in self.QUIET_PATHS or path.startswith(self.QUIET_PREFIXES):
                return
        super().log_request(code, size)

    def log_message(self, fmt, *args):
        # http.server's per-request line. Icons are dozens per page view, so keep
        # the request log at debug level; real actions are logged explicitly below.
        try:
            log.debug("HTTP %s", fmt % args)
        except Exception:
            pass

    # ---- io helpers ----
    def _send(self, code, body: bytes, ctype: str, headers: Optional[dict] = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if not any(k.lower() == "cache-control" for k in (headers or {})):
            self.send_header("Cache-Control", "no-cache")
        # No "Connection: close" since 2026-11-25: the connection is kept for
        # the next request (HTTP/1.1, see the class). The Content-Length above
        # is what lets the browser tell where this reply ends.
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200):
        # Phase 88: which strings are engine messages with a catalogue ID, so
        # the page can show them in the interface language (i18n.annotate)
        if isinstance(obj, dict) and "_i18n" not in obj:
            marks = i18n.annotate(obj)
            if marks:
                obj = dict(obj, _i18n=marks)
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

    def _err(self, code, msg, **extra):
        self._json({"error": msg, **extra}, code)

    def _not_found(self, e: KeyError):
        """A 404 for a name that is not there: ``KeyError('Spearmen')`` says
        ``'Spearmen'`` in quotes and nothing else, which read as a code error."""
        what = e.args[0] if e.args else ""
        what = str(what).strip("'\"")
        if not what or " " in what and len(what) > 60:
            return self._err(404, str(what) or "not found")
        return self._err(404, _i18n.msg("eng.server.not_found", "“{what}” was not found in this mod - it may have been renamed or removed since this screen was opened. Reload the screen to see it as it is now.", what=what))

    def _fault(self, e: Exception):
        """A fault in the toolkit's own code, said as a person would: what it
        means for them (anything a save had already written is in the Log, with
        its Undo), and how to get it fixed. The exception's
        own line goes along as ``detail`` for a bug report; the traceback is
        in server.log already (log.exception)."""
        return self._err(500, _i18n.msg(
            "eng.server.fault",
            "Something went wrong inside the toolkit and it stopped. If you were saving, "
            "anything already written is listed in Log and can be undone there. Try again; "
            "if it happens again, use Log > Save diagnostic log and send it to us "
            "(Discord or GitHub) with what you were doing."),
            detail=f"{type(e).__name__}: {e}")

    def _mod_data_err(self, e: ModDataError):
        """409 with the sentence - and, when the parser knows the mend, the offer
        of it, which the page turns into a Repair button (core.js)."""
        repair = getattr(e, "repair", None)
        return self._err(409, str(e), **({"repair": repair} if repair else {}))

    #: One batch of UI events may not turn into a thousand log lines.
    ACTIVITY_MAX = 60
    #: How much of one event's text is kept. A field's new value can be a whole
    #: EDU line; the record of the save has the rest.
    ACTIVITY_CHARS = 300

    def _activity(self, body: dict) -> int:
        """Write what the person did into the same log as what the tool did.

        Half of "what happened" was missing: the log recorded every file the tool
        wrote and nothing at all about the clicks that led there, so reading it
        back meant inferring intent from effects. The page reports its own actions
        here - mode opened, mod picked, record opened, field changed from X to Y,
        dialog closed with edits still pending - batched, so a burst of typing is
        one request rather than one per keystroke.

        Never trusted, only recorded: each line is truncated, the whole batch is
        capped, and it is written as text at DEBUG (the file's level) rather than
        interpreted. The UI cannot make the server do anything through here.
        """
        events = body.get("events")
        if not isinstance(events, list):
            return 0
        written = 0
        for ev in events[:self.ACTIVITY_MAX]:
            if not isinstance(ev, dict):
                continue
            what = str(ev.get("what") or "")[:60].replace("\n", " ")
            detail = str(ev.get("detail") or "")[:self.ACTIVITY_CHARS].replace("\n", " ")
            if not what:
                continue
            log.debug("UI     %-16s %s", what, detail)
            written += 1
        if len(events) > self.ACTIVITY_MAX:
            log.debug("UI     (%d more events in that batch were dropped)",
                      len(events) - self.ACTIVITY_MAX)
        return written

    def _diag(self):
        """The diagnostic log as a download.

        Served rather than merely pointed at, because "send me your log file"
        fails at the first step for most people: ``config/`` is next to the app,
        the app was unzipped somewhere they don't remember, and the log may not
        even be there (see :func:`unittransfer.logutil.setup`). A button that
        hands them the file removes every one of those steps.
        """
        # Flush first - a diagnostic download that stops one line short of the
        # thing that went wrong is worse than useless.
        for h in log.handlers:
            try:
                h.flush()
            except Exception:
                pass
        text = logutil.tail()
        path = logutil.log_path()
        if not text:
            text = (f"(no log file - logutil found nowhere writable)\n"
                    f"Expected location: {path or config.CONFIG_DIR / 'server.log'}\n")
        name = f"unit-transfer-log-{time.strftime('%Y%m%d-%H%M%S')}.txt"
        log.info("DIAG   log downloaded from the UI (%d bytes from %s)", len(text), path)
        return self._send(200, text.encode("utf-8", errors="replace"),
                          "text/plain; charset=utf-8",
                          {"Content-Disposition": f'attachment; filename="{name}"'})

    def _read_body(self) -> dict:
        n = int(self.headers.get("Content-Length", 0))
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def _drain_body(self) -> None:
        """Consume and discard any request body (for beacons we don't parse)."""
        try:
            n = int(self.headers.get("Content-Length", 0))
            if n:
                self.rfile.read(n)
        except (ValueError, OSError):
            pass

    # ---- GET ----
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        note_request(u.path)
        try:
            if u.path in ("/", "/index.html"):
                page = WEB_DIR / "index.html"
                if not page.exists():
                    return self._err(404, "missing index.html")
                stamp = web_stamp()
                html = re.sub(r'(<script src="js/[^"?#]+\.js)"', r'\g<1>?v=' + stamp + '"',
                              page.read_text(encoding="utf-8"))
                return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8",
                                  {"Cache-Control": "no-store"})
            if u.path.startswith("/js/"):
                return self._web_asset(u.path, stamped="v" in q)
            if u.path.startswith("/vendor/"):
                # 125: third-party files the page loads on demand (CodeMirror 5)
                return self._web_asset(u.path)
            if u.path == "/favicon.ico":
                # 2026-11-26: Jopero's icon, which a browser asks for on its own
                return self._web_asset("/img/guitoolkit.ico")
            if u.path.startswith("/img/"):
                # 2026-11-24: the card maker's experience and unit count overlay
                return self._web_asset(u.path)
            if u.path == "/lua/guide.html":
                # 125: the Lua scripts guide, which also opens on its own from web/lua/
                page = WEB_DIR / "lua" / "guide.html"
                if not page.is_file():
                    return self._err(404, "no lua/guide.html")
                return self._send(200, page.read_bytes(), "text/html; charset=utf-8",
                                  {"Cache-Control": "no-store"})
            if u.path.startswith("/i18n/") and u.path.endswith(".json"):
                return self._web_asset(u.path)
            if u.path == "/api/i18n/words":
                # 96f: every word of the tool for a translator, as <tag>.json
                tag = (q.get("lang") or ["en"])[0]
                if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", tag or ""):
                    return self._err(400, "bad language tag")
                blob = json.dumps(i18n.words_to_translate(tag), ensure_ascii=False, indent=1).encode("utf-8")
                return self._send(200, blob, "application/json; charset=utf-8",
                                  {"Content-Disposition": f'attachment; filename="{tag}.json"'})
            if u.path == "/i18n/catalogue.js":
                # Phase 88: English and the interface language's catalogue,
                # loaded before any module so every string is there at once
                lang = i18n.pick(str(config.load_settings().get("ui_lang") or ""),
                                 self.headers.get("Accept-Language", ""))
                return self._send(200, i18n.catalogue_js(lang).encode("utf-8"),
                                  "application/javascript; charset=utf-8",
                                  {"Cache-Control": "no-store"})
            if u.path == "/api/ping":
                # Identifies an already-running instance to a second launch -
                # and identifies WHICH build it is. "A toolkit is answering on
                # this port" and "it is the copy that was just double-clicked"
                # are different questions, and answering only the first is how
                # launching the beta reopens the window of a 2.x build that was
                # left running: same port, same app, a menu without the map.
                # `root` is the folder that instance was started from, `version`
                # the build in it; app.py compares both before it reuses this.
                import os as _os
                from . import __version__ as _ver
                return self._json({"app": "unit-transfer", "pid": _os.getpid(),
                                   "version": _ver, "root": str(WEB_DIR.parent)})
            if u.path == "/api/updates":
                from . import updater
                return self._json(updater.manager().snapshot())
            if u.path == "/api/settings":
                s = config.load_settings()
                # unsaved yet -> offer the registry-detected install as a prefill
                s["med2_root"] = s.get("med2_root") or config.detect_med2_root()
                return self._json(s)
            if u.path == "/api/detect_med2_root":
                # explicit re-lookup for the Settings "Auto-detect" button, on
                # demand rather than only as an initial prefill.
                return self._json({"path": config.detect_med2_root()})
            if u.path == "/api/mods":
                # `m2ex` comes off the settings table by path, not off a parsed
                # mod: this list is the header dropdown and it has to answer
                # before anything is read.
                return self._json([{"name": n, "root": str(p),
                                    # the base game is not a destination either, unless unlocked
                                    "library": unitlib.info(p) if self.registry.is_library(n) else None,
                                    "pack": self.registry.is_pack(n) or self.registry.is_library(n) or (self.registry.is_base(n)
                                                                         and self.registry.base_locked()),
                                    "base": self.registry.is_base(n),
                                    "m2ex": modflags.is_m2ex(p),
                                    # 92a: reads descr_model_battle.txt, not the .modeldb
                                    "text_models": modeltext.reads_text(p),
                                    # and descr_vegetation.txt (vegtext.py)
                                    "veg_text": vegtext.vegetation_text(p)}
                                   for n, p in self.registry.discover().items()])
            if u.path == "/api/units":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(build_units_response(self.registry.get(name)))
            if u.path == "/api/units/unused":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                job = (q.get("job") or [""])[0]
                return self._json(unusedunits.scan(
                    self.registry.get(name),
                    (q.get("sounds") or ["1"])[0] != "0", _progress_sink(job),
                    lambda: _progress_cancelled(job)))
            if u.path == "/api/units/unrecruitable":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(unrecruitable.scan(self.registry.get(name)))
            if u.path == "/api/units/lookalike":
                names = [n for n in dict.fromkeys(
                    [(q.get("mod") or [""])[0]] + (q.get("also") or [""])[0].split("|")) if n]
                if not names or any(n not in self.registry.names() for n in names):
                    return self._err(404, "unknown mod")
                return self._json(lookalike.look([self.registry.get(n) for n in names],
                                                 progress=_progress_sink((q.get("job") or [""])[0])))
            if u.path == "/api/unit_models":
                # Every battle-model entry this unit is affiliated with, and the
                # folder each one's files live in - what the composer's
                # "battle-model entries only" mode ticks off (see
                # transfer.unit_model_index).
                name = (q.get("mod") or [None])[0]
                utype = (q.get("type") or [None])[0]
                if not name or name not in self.registry.names() or not utype:
                    return self._err(404, "unknown mod/unit")
                try:
                    models = unit_model_index(self.registry.get(name), utype)
                except KeyError as e:
                    return self._not_found(e)
                return self._json({"mod": name, "type": utype, "models": models})
            if u.path == "/api/unit_fields":
                name = (q.get("mod") or [None])[0]
                utype = (q.get("type") or [None])[0]
                if not name or name not in self.registry.names() or not utype:
                    return self._err(404, "unknown mod/unit")
                m = self.registry.get(name)
                unit = m.edu.by_type().get(utype)
                if unit is None:
                    return self._err(404, "unit not found")
                from . import edu as _edu
                return self._json({"type": utype, "fields": _edu.block_fields(unit.raw)})
            if u.path == "/api/codeview":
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
            if u.path == "/api/edu_vocab":
                # what the guided field editor puts in its drop-downs: the
                # engine's fixed sets plus everything THIS mod defines or uses
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(self.registry.get(name).edu_vocab)
            if u.path == "/api/base_fields":
                # Fields the unit would have AFTER inheriting from a destination
                # base unit - so the editor shows what will actually be written.
                return self._json(self._base_fields(q))
            if u.path == "/api/dirs":
                return self._json(self._dirs(q))
            if u.path == "/api/edit/unit":
                # everything the unit editor needs for one unit: EDU fields,
                # localisation, and each battle-model entry it points at
                name = (q.get("mod") or [None])[0]
                utype = (q.get("type") or [None])[0]
                if not name or name not in self.registry.names() or not utype:
                    return self._err(404, "unknown mod/unit")
                mod = self.registry.get(name)
                out = edit.unit_detail(mod, utype)
                # 2026-12-04: a general's bodyguard - the general himself wears his
                # character model (descr_character / descr_strat), not this soldier
                unit = mod.edu.by_type().get(utype)
                if isinstance(out, dict) and unit is not None:       # 135
                    out["mark"] = marks.load(mod).get(utype, {})
                    out["mark_levels"] = marks.levels_of(unit)
                if isinstance(out, dict) and unit is not None and any(
                        a.lower() in ("general_unit", "general_unit_upgrade") for a in unit.attributes):
                    own = {f.lower() for f in unit.ownership}
                    try:
                        out["general_models"] = [r for r in armtargets.character_rows(mod)
                                                 if r["faction"].lower() in own and r["kind"] != "captain"]
                    except Exception as exc:
                        logutil.caught("EDIT   general models of %s not listed: %s", utype, exc)
                return self._json(out)
            if u.path == "/api/progress":
                return self._json(_progress_read((q.get("job") or [""])[0]))
            if u.path in ("/api/bmdb/entries", "/api/bmdb/entry", "/api/bmdb/audit",
                          "/api/bmdb/skeletons", "/api/bmdb/ownership",
                          "/api/bmdb/recheck", "/api/bmdb/dupes"):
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
            if u.path in ("/api/stratmap/entries", "/api/stratmap/entry",
                          "/api/stratmap/audit"):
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
            if u.path == "/api/cards/audit":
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
            if u.path == "/api/sounds":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(sounds.overview(self.registry.get(name)))
            if u.path in ("/api/strings", "/api/strings/entries"):
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                mod = self.registry.get(name)
                if u.path == "/api/strings":
                    return self._json(strings.overview(mod))
                # rows are filtered and paged here, not in the page: the biggest
                # archives run to five figures (see :func:`strings.entries`)
                return self._json(strings.entries(
                    mod, (q.get("file") or [""])[0], (q.get("q") or [""])[0],
                    int((q.get("limit") or [strings.PAGE])[0] or 0),
                    int((q.get("offset") or ["0"])[0] or 0)))
            if u.path == "/api/port":
                return self._json(self._port_overview(q))
            if u.path in ("/api/ancillaries", "/api/ancillary"):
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
            if u.path == "/api/health":
                # Phase 54: every fast validator, one list. `map=1` only when the
                # build offers the map screen, so a 2.x build never pays for it.
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    mod = self.registry.get(name)
                except Exception:
                    mod = self.registry.describe(name)
                use_map = (q.get("map") or [""])[0] == "1"
                return self._json(health.run(
                    mod, (lambda c: self.registry.map_for(name, c)) if use_map else None,
                    (q.get("campaign") or [""])[0]))
            if u.path == "/api/scripts":
                # 96e1: the add-ons and the Module builder
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(scripts.overview(self.registry.get(name)))
            if u.path in ("/api/family", "/api/portraits"):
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
            if u.path in ("/api/voices", "/api/voices/play"):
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
            if u.path in ("/api/gamelog", "/api/modreport", "/api/modreport/files", "/api/rehearse/sets"):
                # 96e2: the game's own log explained; the mod's contents in one
                # report; the change sets a deep check can rehearse
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                mod = self.registry.describe(name)
                if u.path == "/api/gamelog":
                    return self._json(gamelog.read(mod))
                if u.path == "/api/modreport/files":
                    return self._send(200, modreport.files_list(mod).encode("utf-8"),
                                      "text/plain; charset=utf-8",
                                      {"Content-Disposition": 'attachment; filename="mod_files.txt"'})
                if u.path == "/api/modreport":
                    rep = modreport.build(mod, (q.get("campaign") or [""])[0])
                    rep["text"] = modreport.text(rep)
                    return self._json(rep)
                return self._json({"sets": [{"name": x.get("name"), "mod": x.get("mod")}
                                            for x in changesets.sets()]})
            if u.path == "/api/changes":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(changesets.summary(self.registry.describe(name),
                                                     (q.get("set") or [""])[0]))
            if u.path == "/api/changes/export":
                sname = (q.get("set") or [""])[0]
                try:
                    blob = changesets.export_bytes(sname)
                except changesets.ChangeSetError as e:
                    return self._err(404, str(e))
                fname = re.sub(r"[^A-Za-z0-9_.\-]+", "_", sname) + ".m2changes"
                return self._send(200, blob, "application/zip",
                                  {"Content-Disposition": f'attachment; filename="{fname}"'})
            if u.path == "/api/project/campaign":
                # 71, D12: one campaign's map project, at its data/ paths
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                camp = (q.get("campaign") or [""])[0]
                try:
                    blob, man = projectzip.export_campaign(
                        self.registry.get(name), camp, (q.get("everything") or ["0"])[0] == "1")
                except projectzip.ProjectError as e:
                    return self._err(404, str(e))
                fname = re.sub(r"[^A-Za-z0-9_.\-]+", "_", f"{name}_{man['campaign']}") + ".zip"
                return self._send(200, blob, "application/zip",
                                  {"Content-Disposition": f'attachment; filename="{fname}"'})
            if u.path == "/api/changes/files":
                # the changed files themselves, at their data/ paths, for anyone
                sname = (q.get("set") or [""])[0]
                try:
                    blob, _ = changesets.export_files_bytes(sname)
                except changesets.ChangeSetError as e:
                    return self._err(404, str(e))
                fname = re.sub(r"[^A-Za-z0-9_.\-]+", "_", sname) + "_changed_files.zip"
                return self._send(200, blob, "application/zip",
                                  {"Content-Disposition": f'attachment; filename="{fname}"'})
            if u.path in ("/api/raw/files", "/api/raw/file"):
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
            if u.path == "/api/file":
                # 62, B3: any one file under data/, as it is on disk
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                rel = (q.get("rel") or [""])[0]
                try:
                    blob = fileswap.export(self.registry.describe(name), rel)
                except fileswap.SwapError as e:
                    return self._err(404, str(e))
                fname = rel.replace("\\", "/").rsplit("/", 1)[-1] or "file"
                return self._send(200, blob, "application/octet-stream",
                                  {"Content-Disposition": f'attachment; filename="{fname}"'})
            if u.path == "/api/factions/export_zip":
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
            if u.path == "/api/factions/bring_list":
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
            if u.path == "/api/campscript":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(campscript.view(self.registry.describe(name),
                                                  (q.get("campaign") or [""])[0]))
            if u.path == "/api/namekeys/pool":
                # 96f: a faction's first names and surnames, for the pickers
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(namekeys.faction_pool(
                    self.registry.get(name), (q.get("faction") or [""])[0]))
            if u.path == "/api/units/typical":
                # 96f: the usual unit of a kind, to start a new unit from
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    return self._json(unittypical.typical(self.registry.get(name), (q.get("kind") or [""])[0]))
                except KeyError:
                    return self._err(400, "unknown kind")
            if u.path == "/api/packfiles/list":
                from . import packfiles
                return self._json(packfiles.service(self.registry, "list", {k: v[0] for k, v in q.items()}))
            if u.path in ("/api/artbrowse", "/api/artbrowse/files"):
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
            if u.path in ("/api/menusheets", "/api/menusheets/page"):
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
            if u.path in ("/api/radar", "/api/radar/png"):          # 143e
                from . import radar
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
            if u.path in ("/api/mapdraw", "/api/mapdraw/png"):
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
            if u.path == "/api/factions/culture_preview":
                # 96f: the units gained and lost, and the buildings in its towns
                # no longer buildable, if this faction's culture changes
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(culturechange.preview(
                    self.registry.get(name), (q.get("name") or [""])[0],
                    (q.get("culture") or [""])[0]))
            if u.path == "/api/factions/audit":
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
            if u.path in ("/api/factions", "/api/faction"):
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
            if u.path == "/api/edu/order":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(edusort.overview(self.registry.get(name)))
            if u.path == "/api/minor/pip_preview":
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
            if u.path in ("/api/minor", "/api/minor/record"):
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
            if u.path in ("/api/traits", "/api/trait", "/api/traits/grep"):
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
            if u.path in ("/api/guilds", "/api/guild"):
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
            if u.path == "/api/mercpools":
                # 32a. Per campaign, like every campaign-folder file.
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                camp = (q.get("campaign") or [campstrat.DEFAULT_CAMPAIGN])[0]
                try:
                    return self._json(mercpools.overview(self.registry.get(name), camp))
                except (mercpools.MercError, ValueError) as e:
                    return self._err(404, getattr(e, "message", str(e)))
            if u.path == "/api/soundscripts":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    return self._json(soundscripts.overview(
                        self.registry.get(name), (q.get("file") or ["units"])[0]))
                except soundscripts.ScriptError as e:
                    return self._err(404, str(e))
            if u.path == "/api/soundbanks":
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
            if u.path == "/api/campdb":
                # 38. One small file, read whole: the page builds its form off
                # the types the file itself declares.
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    return self._json(campdb.overview(self.registry.get(name)))
                except campdb.CampDbError as e:
                    return self._err(404, e.message)
            if u.path == "/api/charmodels":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(charmodels.faction_models(
                    self.registry.get(name), (q.get("faction") or [""])[0]))
            if u.path in ("/api/walls", "/api/characters"):
                # 68 and 69. descr_walls.txt and descr_character.txt
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                m = walls if u.path == "/api/walls" else characters
                return self._json(m.overview(self.registry.get(name)))
            if u.path == "/api/mounts":              # 143c. descr_mount.txt
                from . import mountedit
                name = (q.get("mod") or [""])[0]
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(mountedit.overview(self.registry.get(name)))
            if u.path == "/api/testudo":
                from . import testudo
                name = (q.get("mod") or [""])[0]
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(testudo.overview(self.registry.get(name)))
            if u.path in ("/api/heroabilities", "/api/areaeffects"):
                # 66 and 67. descr_hero_abilities.xml and descr_area_effects.xml
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                m = heroabilities if u.path == "/api/heroabilities" else areaeffects
                return self._json(m.overview(self.registry.get(name)))
            if u.path == "/api/battleflags":
                # 65. descr_banners_new.xml, read whole
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(banners.overview(self.registry.get(name)))
            if u.path == "/api/sidefiles":
                # 64. descr_animals, descr_standards, export_descr_advice, read whole
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(sidefiles.overview(self.registry.get(name)))
            if u.path == "/api/factionsites":
                # 63. descr_lbc_db.txt and descr_offmap_models.txt, read whole
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(factionsites.overview(self.registry.get(name)))
            if u.path == "/api/settlemech":
                # 59. descr_settlement_mechanics.xml, read whole
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    return self._json(settlemech.overview(self.registry.get(name)))
                except settlemech.SettleError as e:
                    return self._err(404, e.message)
            if u.path in ("/api/campfiles/descriptions",
                          "/api/campfiles/movies",
                          "/api/campfiles/mercenaries"):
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
            if u.path in ("/api/campevents/events", "/api/campevents/disasters"):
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
            if u.path == "/api/triggers/vocab":
                # the condition/event vocabulary the trigger builder draws its
                # pickers from. Generated data (dev/reference/trigger_vocab.py), not code,
                # and the same for every mod - so `mod` only adds that mod's own
                # trait / ancillary / faction names as operand suggestions.
                name = (q.get("mod") or [""])[0]
                mod = (self.registry.get(name)
                       if name and name in self.registry.names() else None)
                return self._json(triggers.vocab_payload(mod))
            if u.path == "/api/packs/housekeeping":
                # 85: what the mod's animation packs hold that nothing plays
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                mod = self.registry.get(name)
                return self._json(packhouse.report(mod.data, mod).payload())
            if u.path in ("/api/packs/duplicates", "/api/packs/duplicates/compare"):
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
            if u.path == "/api/mod_files":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                desc = self.registry.describe(name)
                rep = modfiles.report(desc)
                # 58: whether the GAME will start it, beside what the toolkit can do
                try:
                    rep["launch"] = launchcheck.check(desc)
                except OSError as e:
                    rep["launch"] = {"verdict": "unknown", "routes": [], "error": str(e)}
                return self._json(rep)
            if u.path in ("/api/buildings", "/api/building",
                          "/api/buildings/checks", "/api/buildings/unit",
                          "/api/buildings/variants"):
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                mod = self.registry.get(name)
                # which culture's building names to resolve - see buildings.loc_key
                culture = (q.get("culture") or [""])[0]
                if u.path == "/api/buildings":
                    return self._json(buildings.overview(mod, culture))
                if u.path == "/api/buildings/checks":
                    try:
                        return self._json(buildings.checks(mod, (q.get("line") or [""])[0]))
                    except KeyError as e:
                        return self._err(404, f"no building line {e}")
                if u.path == "/api/buildings/unit":
                    return self._json(buildings.unit_instances(
                        mod, (q.get("type") or [""])[0], culture))
                if u.path == "/api/buildings/variants":
                    # one line beside its city/castle twin, tier by tier
                    try:
                        return self._json(buildings.variant_compare(
                            mod, (q.get("line") or [""])[0], culture))
                    except KeyError as e:
                        return self._err(404, f"no building line {e}")
                return self._json(buildings.detail(mod, (q.get("line") or [""])[0],
                                                   culture))
            if u.path == "/building_icon":
                return self._building_icon(q)
            if u.path == "/preview_image":
                # Preview of a file the user just picked in the native browse
                # dialog - it lives outside the mod, so /icon (mod + unit) can't
                # reach it. Decoded to PNG rather than served raw, and only for
                # image extensions, so this can't be used to read arbitrary files.
                return self._preview_image((q.get("path") or [""])[0])
            if u.path == "/api/sprites":
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(sprites.overview(self.registry.get(name)))
            if u.path in ("/api/map/models", "/api/map/model",
                          "/api/map/model/geometry", "/api/map/model/anims"):
                # 16k, and ahead of _map_route on purpose: a strat model is a
                # file in the mod, not a layer of a map, and a mod that ships
                # models and no map of its own should still preview them.
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._strat_model_route(u.path, name, q)
            if u.path == "/api/map/strat_scene":
                # 97d: which strat model stands for each character, settlement,
                # fort and watchtower, for the 3D campaign map. No mesh is read
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(stratscene.scene(self.registry.get(name)))
            if u.path in ("/api/settlemodel", "/api/settlemodel/models"):
                # 74. Files and one text file; no map read
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                mod = self.registry.describe(name)
                if u.path.endswith("/models"):
                    return self._json({"mod": name, "models": settlemodel.sources(mod)})
                return self._json(settlemodel.view(mod))
            if u.path in ("/api/osm", "/api/osm/search", "/api/osm/chunks"):
                return self._json(self._osm_get(u.path, q))
            if u.path == "/api/osm/world":
                # 87a. The world picker's search: anywhere, no mod, no box
                try:
                    return self._json({"results": osmmap.search_world(
                        (q.get("q") or [""])[0])})
                except (OSError, ValueError) as e:
                    return self._json({"error": str(e)})
            if u.path.startswith("/api/osm/tile/"):
                return self._osm_tile(u.path, q)
            if u.path == "/api/osm/bundle":
                return self._osm_bundle(q)
            if u.path == "/api/osm/picture":
                return self._osm_picture(q)
            if u.path == "/api/edbimport/lines":
                # 76. Two EDBs and the destination's names; nothing written
                name = (q.get("mod") or [None])[0]
                src = (q.get("from") or [None])[0]
                names = self.registry.names()
                if not name or name not in names or not src or src not in names:
                    return self._err(404, "unknown mod")
                dst, frm = self.registry.describe(name), self.registry.describe(src)
                return self._json({"mod": name, "from": src,
                                   "lines": edbimport.sources(frm, dst),
                                   "targets": edbimport.targets(dst)})
            if u.path == "/api/campimport":
                # 73, M7. A folder question like /api/campnew, between two mods
                name = (q.get("mod") or [None])[0]
                src = (q.get("from") or [None])[0]
                names = self.registry.names()
                if not name or name not in names or not src or src not in names:
                    return self._err(404, "unknown mod")
                return self._json(campimport.view(self.registry.describe(src),
                                                  self.registry.describe(name)))
            if u.path == "/api/campnew":
                # 24, M15. A folder question, so it is ahead of _map_route and
                # outside it: making a campaign needs no map read at all, and a
                # mod whose layers will not decode can still be given one.
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(campnew.view(self.registry.describe(name)))
            if u.path == "/api/mapgen":
                # 27. Ahead of the /api/map prefix, like /api/mapnew
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(mapgen.view(self.registry.describe(name)))
            if u.path == "/api/mapnew":
                # 26b. Ahead of the /api/map prefix, which it also starts with
                name = (q.get("mod") or [None])[0]
                if not name or name not in self.registry.names():
                    return self._err(404, "unknown mod")
                return self._json(mapnew.view(self.registry.describe(name)))
            if u.path.startswith("/api/map"):
                return self._map_route(u.path, q)
            if u.path == "/api/vegtext/status":
                name = (q.get("mod") or [""])[0]
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    return self._json(vegtext.status(self.registry.get(name)))
                except OSError as e:
                    return self._json({"error": str(e)})
            if u.path == "/api/report":
                s = config.load_settings()
                return self._json({"can_send": report.can_send(), "relay": bool(report.relay()),
                                   "folder": str(report.REPORTS), "contact": s.get("report_contact") or "",
                                   "hide": s.get("report_hide") or "", "sent": len(report.sent_list())})
            if u.path == "/api/report/answers":
                try:
                    return self._json({"reports": report.answers()})
                except report.ReportError as e:
                    return self._json({"reports": report.sent_list(), "error": str(e)})
            if u.path == "/api/log":
                return self._json(log_page(
                    mode=(q.get("mode") or [""])[0],
                    offset=int((q.get("offset") or ["0"])[0] or 0),
                    limit=int((q.get("limit") or [str(LOG_PAGE)])[0] or LOG_PAGE)))
            if u.path == "/api/diag":
                return self._diag()
            if u.path == "/icon":
                return self._icon(q)
            if u.path in ("/api/model", "/api/model/geometry", "/model_texture",
                          "/api/model/anims", "/api/model/anim", "/api/model/export",
                          "/api/model/mounts", "/api/model/compare",
                          "/api/model/loose", "/api/model/loose/textures",
                          "/api/model/folder", "/api/model/engine",
                          "/api/model/engine_geometry"):
                return self._model_route(u.path, q)
            if u.path.startswith("/api/armory/"):
                return self._armory_get(u.path, q)
            if u.path == "/api/model/skeleton_names":
                # 86: the skeletons another mod's pack holds, to port one
                packs, whose = animpack.packs_for(self.registry.get((q.get("mod") or [""])[0]).data)
                return self._json({"packs": whose, "names": packs.skeleton_names()
                                   if packs is not None and packs.skels is not None else []})
            if u.path == "/api/model/foot_set":
                # 2026-11-25: a rider off his horse, on the foot skeleton that
                # carries his weapon (animview.foot_skeleton), as a set to play
                data = self.registry.get((q.get("mod") or [""])[0]).data
                foot = animview.foot_skeleton(data, (q.get("skel") or [""])[0])
                if not foot:
                    return self._json({"set": None, "skeletons": {}})
                return self._json(dict(animview.sets_view(data, [{"mount": "none", "primary": foot, "secondary": ""}]),
                                       set={"mount": "none", "primary": foot, "secondary": "", "foot": True}))
            if u.path == "/api/model/weapon_rest/parts":
                # 128h: a model entry's parts, the bone each follows, its weapon skeletons
                from . import weaponrest
                try:
                    mod = self.registry.get((q.get("mod") or [""])[0])
                    return self._json(weaponrest.parts(mod, (q.get("entry") or [""])[0]))
                except (KeyError, OSError, weaponrest.RestError, ValueError) as e:
                    return self._json({"error": str(e)})
            if u.path == "/api/model/skeleton_bones":
                # 128g: a skeleton's bones, for the kitbash panel's bone map
                packs, whose = animpack.packs_for(self.registry.get((q.get("mod") or [""])[0]).data)
                sk = packs.skeleton((q.get("skeleton") or [""])[0]) if packs is not None and packs.skels is not None else None
                return self._json({"bones": [b.name for b in sk.bones] if sk is not None else []})
            if u.path == "/api/model/kit_names":
                # 128g: the kits made in this mod, to add to
                return self._json({"names": animkit.kit_names(self.registry.get((q.get("mod") or [""])[0]))})
            if u.path == "/api/model/slot_names":
                # every action slot a skeleton has, named, and the presets, for the kitbash panel
                return self._json(animkit.slot_menu())
            return self._err(404, "not found")
        except ModDataError as e:
            # A file this mod needs is missing or will not parse. The sentence is
            # the whole answer - which file, and where in it - so it goes back as
            # the reply rather than into a traceback nobody reads, and the log
            # keeps one line instead of twenty.
            log.warning("GET %s: %s", u.path, e)
            return self._mod_data_err(e)
        except KeyError as e:
            # an unknown mod / unit / model entry is a 404, not a server fault
            log.warning("GET %s: not found: %s", u.path, e)
            return self._not_found(e)
        except Exception as e:
            log.exception("GET %s failed: %s", u.path, e)
            return self._fault(e)

    # `_send` already withholds the body for HEAD, so the same routing serves both
    # - without this, BaseHTTPRequestHandler answers every HEAD with a 501.
    do_HEAD = do_GET

    # ---- POST ----
    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        note_request(u.path)
        # liveness signals: no body needed, kept out of the body-parsing path so a
        # sendBeacon (empty/other content-type) can't 500.
        if u.path == "/api/heartbeat":
            _LIVENESS["last_beat"] = time.time()
            _LIVENESS["pending_close"] = None
            self._drain_body()
            return self._json({"ok": True})
        if u.path == "/api/bye":
            _LIVENESS["pending_close"] = time.time()
            self._drain_body()
            return self._json({"ok": True})
        try:
            body = self._read_body()
            if u.path == "/api/activity":
                return self._json({"ok": self._activity(body)})
            if u.path.startswith("/api/builder/"):
                from . import builder_designer, builder_contract, unit_sheets
                try:
                    mod = self.registry.get(body.get("mod") or "")
                    return self._json(builder_designer.service(mod, u.path.rsplit("/", 1)[-1], body))
                except (builder_contract.ContractError, unit_sheets.SheetError, KeyError, ValueError) as e:
                    mid = ('builder.project_version' if str(e) == 'project_version' else
                           'builder.project_schema' if str(e) == 'project_schema' else 'builder.invalid')
                    return self._err(400, i18n.catalogue('en')[mid],
                                     message_id=mid, reason=str(e))
            if u.path.startswith("/api/unit_sheets/"):
                from . import unit_sheets
                try:
                    mod = self.registry.get(body.get("mod") or "")
                    job = body.get('job') or ''
                    try:
                        result = unit_sheets.service(mod, u.path.rsplit("/",1)[-1], body,
                            cancelled=lambda: _progress_cancelled(job))
                    finally:
                        with _PROGRESS_LOCK:
                            _CANCELLED_JOBS.discard(job)
                    if u.path.endswith(('/native_apply','/balance_apply')):
                        self.registry.invalidate(body.get('mod') or '')
                    return self._json(result)
                except (unit_sheets.SheetError, KeyError, ValueError) as e:
                    return self._err(400, str(e))
            if u.path in ("/api/updates/check", "/api/updates/settings"):
                from . import updater
                if u.path.endswith("/settings"):
                    if not isinstance(body.get("enabled"), bool):
                        return self._err(400, "enabled must be true or false")
                    config.save_settings(auto_updates=body["enabled"])
                    if body["enabled"]:
                        updater.manager().start()
                    else:
                        return self._json(updater.manager().snapshot())
                return self._json(updater.manager().check(force=True))
            if u.path == "/api/settings":
                s = config.save_settings(**body)
                return self._json(s)
            if u.path in ("/api/packfiles/plan", "/api/packfiles/apply", "/api/packfiles/file"):
                from . import packfiles
                job = str(body.get("job") or "")
                try:
                    return self._json(packfiles.service(self.registry, u.path.rsplit("/", 1)[-1], body,
                                                        _progress_sink(job), lambda: _progress_cancelled(job)))
                finally:
                    with _PROGRESS_LOCK:
                        _CANCELLED_JOBS.discard(job)
            if u.path == "/api/armory/install/folder":
                from .folder_dialog import browse_for_folder
                try:
                    mod = self.registry.get(body.get("mod") or "")
                    chosen = browse_for_folder(_i18n.msg("eng.server.pick_data_folder", "Choose a folder under data"), initial_dir=str(mod.data))
                    return self._json({"path": armunit.data_folder(mod.data, chosen) if chosen else None})
                except (KeyError, armunit.InstallError, OSError) as e:
                    return self._err(400, str(e))
            if u.path in ("/api/bmdb/organise_suggest", "/api/bmdb/organise_plan", "/api/bmdb/organise_apply"):
                # 130h part two: battle model files put into folders, by faction or by hand
                from . import bmdborganise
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
            if u.path in ("/api/bmdb/texture_dupes_plan", "/api/bmdb/texture_dupes_apply"):
                # 130h: the modeldb's byte-identical textures made one
                from . import bmdbdedupe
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
            if u.path in ("/api/normals/plan", "/api/normals/apply"):
                # 130g: an entry's normal maps made again from its colour sheets
                from . import normalregen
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
            if u.path == "/api/units/bulk_stats/stats":
                from . import bulkstats
                return self._json({"stats": bulkstats.STATS, "ops": list(bulkstats.OPS)})
            if u.path in ("/api/units/bulk_stats/plan", "/api/units/bulk_stats/apply"):
                # 2026-12-09: the Unit Editor's bulk stats, the ticked units'
                # numeric stats set, added to, multiplied or moved by a percent
                from . import bulkstats
                name = body.get("mod") or ""
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                mod = self.registry.get(name)
                types, ops = body.get("types") or [], body.get("ops") or []
                try:
                    if u.path.endswith("/plan"):
                        return self._json(bulkstats.plan(mod, types, ops))
                    out = bulkstats.apply(mod, types, ops, body.get("token") or "")
                    self.registry.invalidate(name)
                    return self._json(out)
                except (ValueError, OSError) as e:
                    return self._err(400, str(e))
            if u.path in ("/api/texconv/plan", "/api/texconv/apply"):
                # 130k: a folder of pictures to .texture, or .texture back
                from . import texconv
                args = (body.get("folder") or "", body.get("to") or "",
                        bool(body.get("sub")), body.get("out") or "")
                try:
                    if u.path.endswith("/plan"):
                        return self._json(texconv.plan(*args))
                    return self._json(texconv.apply(*args, overwrite=bool(body.get("overwrite"))))
                except texconv.TexConvError as e:
                    return self._err(400, str(e))
            if u.path == "/api/browse_folder":
                # a browser page can't hand back a real filesystem path from its
                # own file input, so pop the OS's native folder dialog instead -
                # the server IS this machine, unlike a normal web app.
                from .folder_dialog import browse_for_folder
                path = browse_for_folder(body.get("title") or "Select a folder", initial_dir=body.get("dir") or "")
                return self._json({"path": path})
            if u.path == "/api/reveal":
                # "Open file location". The page sends the mod and a path
                # RELATIVE to that mod's data folder, never an absolute one, so
                # a reveal cannot be aimed at anything the mod does not own.
                name = body.get("mod") or ""
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                mod = self.registry.get(name)
                root = mod.data.resolve()
                try:
                    target = (mod.data / str(body.get("rel") or "")).resolve()
                    target.relative_to(root)
                except (ValueError, OSError):
                    return self._json({"ok": False,
                                       "error": _i18n.msg("eng.server.that_path_is_not_inside_the", "that path is not inside the mod")})
                if not target.exists():
                    return self._json({"ok": False,
                                       "error": _i18n.msg("eng.server.that_file_is_not_there_any", "that file is not there any more")})
                from .folder_dialog import reveal
                return self._json({"ok": reveal(str(target)),
                                   "path": str(target)})
            if u.path == "/api/open_at":
                # "Open in editor" on a Lua line a trait or ancillary screen
                # lists. Same guard as /api/reveal, but against the mod's ROOT:
                # the scripts live in eopData/, beside data/ rather than in it.
                name = body.get("mod") or ""
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                mod = self.registry.get(name)
                root = Path(mod.root).resolve()
                try:
                    target = (root / str(body.get("rel") or "")).resolve()
                    target.relative_to(root)
                except (ValueError, OSError):
                    return self._json({"ok": False,
                                       "error": _i18n.msg("eng.server.that_path_is_not_inside_the", "that path is not inside the mod")})
                if not target.is_file():
                    return self._json({"ok": False,
                                       "error": _i18n.msg("eng.server.that_file_is_not_there_any", "that file is not there any more")})
                from .folder_dialog import open_at_line
                try:
                    line = int(body.get("line") or 0)
                except (TypeError, ValueError):
                    line = 0
                return self._json(dict(open_at_line(str(target), line),
                                       path=str(target)))
            if u.path in ("/api/image/plan", "/api/image/replace",
                          "/api/image/reveal"):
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
                            from .folder_dialog import reveal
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
            if u.path == "/api/eop_dirs":
                return self._json(self._eop_dirs(body))
            if u.path == "/api/m2ex":
                return self._json(self._m2ex(body))
            if u.path == "/api/vegtext/start":
                # M2EX started on the mod with --util.vegetation_decompile;
                # the page asks /api/vegtext/status until the game is closed
                name = body.get("mod") or ""
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    return self._json(vegtext.start(self.registry.get(name)))
                except (vegtext.VegError, OSError) as e:
                    return self._json({"error": str(e)})
            if u.path == "/api/modeltext/convert":
                # an M2EX mod's battle models from its .modeldb into
                # descr_model_battle.txt, and its caps line switched to it
                name = body.get("mod") or ""
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    return self._json(modeltext.convert(self.registry.get(name)))
                except (ValueError, OSError) as e:
                    return self._json({"error": str(e)})
            if u.path in ("/api/voices/namecall/plan", "/api/voices/namecall/apply"):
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
            if u.path == "/api/radar/apply":
                from . import radar
                name = body.get("mod") or ""
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                camp = str(body.get("campaign") or campstrat.DEFAULT_CAMPAIGN)
                try:
                    rec = radar.apply(self.registry.get(name), self.registry.map_facts(name, camp), camp)
                    return self._json({"ok": True, "id": rec["id"]})
                except (campmap.MapError, OSError, ValueError) as e:
                    return self._json({"error": getattr(e, "message", None) or str(e)})
            if u.path == "/api/mapdraw/apply":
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
            if u.path in ("/api/emblem/plan", "/api/emblem/apply"):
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
            if u.path == "/api/menusheets/replace":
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
            if u.path in ("/api/bannermaker/plan", "/api/bannermaker/apply"):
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
            if u.path in ("/api/artrecolour/plan", "/api/artrecolour/apply", "/api/artrecolour/sample"):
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
            if u.path in ("/api/family/plan", "/api/family/apply", "/api/family/portrait", "/api/portraits/add"):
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
            if u.path in ("/api/lua/scripts", "/api/lua/save", "/api/lua/run"):
                # 125: the Scripts screen's Lua tab, over luaapi (the CLI's run)
                from . import luaapi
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
            if u.path.startswith("/api/scripts/"):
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
            if u.path == "/api/rehearse":
                # 96e2: a change set's port rehearsed on a copy, every check run
                name = body.get("mod") or ""
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    return self._json(rehearse.run(self.registry.describe(name),
                                                   str(body.get("set") or ""), body.get("picks")))
                except rehearse.RehearseError as e:
                    return self._json({"error": e.message})
            if u.path in ("/api/modfork/plan", "/api/modfork"):
                # 96e7: a new mod folder, its unchanged files hard links
                return self._json(self._modfork(body, u.path.endswith("/plan")))
            if u.path == "/api/armory/project":
                armory.save_project(body.get("project") or {})
                return self._json({"ok": True})
            if u.path == "/api/armory/sessions":
                # 99o: saved sessions, and a revert to a backup
                try:
                    return self._json(armory.session_action(body))
                except armory.ArmoryError as e:
                    return self._err(400, str(e))
            if u.path == "/api/armory/closed":
                armory.closed()
                return self._json({"ok": True})
            if u.path == "/api/armory/transfer_weights":
                try:
                    return self._json(armory.transfer_for(
                        body.get("project") or {}, body.get("id"),
                        body.get("mode") or "face", self.registry.get,
                        source_ids=body.get("sources")))
                except (armory.ArmoryError, mesh.MeshError, KeyError) as e:
                    return self._err(400, str(e))
            if u.path in ("/api/armory/sheet/edit", "/api/armory/sheet/copy", "/api/armory/sheet/export"):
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
            if u.path == "/api/armory/optimize":
                # 100n: the Quick Cleanup addon's steps, per piece
                try:
                    return self._json(armory.optimize(
                        body.get("project") or {}, body.get("ids") or [],
                        body.get("opts") or {}, self.registry.get))
                except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError) as e:
                    return self._err(400, str(e))
            if u.path == "/api/armory/lit_maps":
                # each object's colour, spec and normal map, for the viewport's live bake light
                from . import armlit
                try:
                    out = armlit.maps(body.get("project") or {}, body.get("ids") or [], self.registry.get)
                    # and what the Cycles bake's metal mix needs of each (cycleslook.py)
                    from . import cycleslook
                    for k, v in cycleslook.metal_info(body.get("project") or {}, body.get("ids") or [],
                                                      self.registry.get).items():
                        if k in out:
                            out[k] = dict(out[k], **v)
                    return self._json(out)
                except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError, OSError) as e:
                    return self._err(400, str(e))
            if u.path == "/api/armory/cycles_look":
                # the Keyforce Cycles bake's light for the viewport: measured in a
                # hidden Blender once, then the payload (cycleslook.py)
                from . import cycleslook
                try:
                    st = cycleslook.status()
                    return self._json(dict(st, look=cycleslook.look(body.get("settings") or {})) if st.get("ready") else st)
                except (OSError, ValueError, KeyError) as e:
                    return self._err(400, str(e))
            if u.path == "/api/armory/lit":
                # the pre-rendered bake: a lit colour texture per source texture
                from . import armlit
                try:
                    return self._json(armlit.bake_objects(
                        body.get("project") or {}, body.get("ids") or [],
                        self.registry.get, body.get("settings") or {},
                        preview=int(body.get("preview") or 0)))
                except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError, OSError) as e:
                    return self._err(400, str(e))
            if u.path in ("/api/armory/keyforce/start", "/api/armory/keyforce/status",
                          "/api/armory/keyforce/stop", "/api/armory/keyforce/blender",
                          "/api/armory/keyforce/objects"):
                # Keyforce Tools' Cycles bake of a TpacTool export, in a hidden Blender
                from . import keyforce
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
            if u.path == "/api/armory/rig_bones":
                # 100b: every vertex of the chosen objects on one or two bones
                try:
                    return self._json(armory.rig_to_bones(
                        body.get("project") or {}, body.get("ids") or [],
                        body.get("bones") or [], body.get("share", 1.0), self.registry.get))
                except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError) as e:
                    return self._err(400, str(e))
            if u.path == "/api/armory/flagbearer":
                # 2026-12-08: the left forearm bent forward at the elbow, the
                # hand and the flag on bone_Lelbow
                try:
                    return self._json(flagbearer.flag_rig(
                        body.get("project") or {}, body.get("flag_ids") or [], self.registry.get,
                        body.get("skeleton") or None))
                except (armory.ArmoryError, mesh.MeshError, KeyError, ValueError) as e:
                    return self._err(400, str(e))
            if u.path == "/api/armory/presets":
                armory.save_presets(body.get("presets") or [])
                return self._json({"ok": True})
            if u.path == "/api/report":
                # a problem report or an idea, saved, and sent where an address
                # is set (report.py); `preview` only says what would go
                mods = []
                for n in body.get("mods") or []:
                    try:
                        mods.append(self.registry.get(n))
                    except Exception:                    # noqa: BLE001
                        pass
                notes, kind = str(body.get("notes") or ""), str(body.get("kind") or "bug")
                contact = str(body.get("contact") or "").strip()
                hide = [w.strip() for w in str(body.get("hide") or "").split(",") if w.strip()]
                name, data = report.build(notes, body.get("log") or [], body.get("project"),
                                          str(body.get("where") or ""), kind=kind, contact=contact,
                                          mods=mods, pictures=body.get("pictures") or [], hide=hide,
                                          logs=body.get("logs", True) is not False)
                if body.get("preview"):
                    return self._json({"files": report.show(data), "bytes": len(data)})
                if body.get("remember") is not None:
                    config.save_settings(report_contact=contact if body.get("remember") else "",
                                         report_hide=str(body.get("hide") or "") if body.get("remember") else "")
                out = report.save(name, data)
                sent, why, rid = False, "", ""
                if body.get("send"):
                    try:
                        if report.relay():
                            rid = report.send_relay(data, notes, kind, contact, str(body.get("where") or ""),
                                                    [m.name for m in mods], hide).get("id", "")
                        else:
                            report.send(name, data, notes)
                        sent = True
                    except report.ReportError as e:
                        why = str(e)
                return self._json({"path": str(out), "sent": sent, "error": why, "id": rid,
                                   "bytes": len(data)})
            if u.path == "/api/report/reply":
                data = None
                if body.get("logs") or body.get("pictures"):
                    mods = []
                    for n in body.get("mods") or []:
                        try:
                            mods.append(self.registry.get(n))
                        except Exception:                # noqa: BLE001
                            pass
                    _n, data = report.build(str(body.get("message") or ""), body.get("log") or [], None,
                                            str(body.get("where") or ""), kind="reply", mods=mods,
                                            pictures=body.get("pictures") or [], logs=bool(body.get("logs")))
                try:
                    report.reply(str(body.get("id") or ""), str(body.get("message") or ""), data)
                except report.ReportError as e:
                    return self._json({"ok": False, "error": str(e)})
                return self._json({"ok": True})
            if u.path == "/api/report/seen":
                report.mark_seen(str(body.get("id") or ""))
                return self._json({"ok": True})
            if u.path == "/api/armory/keys":
                armory.save_keys(body.get("keys") or {})
                return self._json({"ok": True})
            if u.path == "/api/armory/allow_texture":
                return self._json({"ok": armory.allow_texture(body.get("path") or "")})
            if u.path == "/api/armory/cards/reveal":
                # 2026-11-24: Open file location for a card the maker saved
                target = armory.card_file(body.get("path") or "")
                if not target:
                    return self._json({"ok": False})
                from .folder_dialog import reveal
                return self._json({"ok": reveal(str(target)), "path": str(target)})
            if u.path == "/api/armory/poses/save":
                return self._json({"poses": armory.save_user_pose(body.get("name") or "", body.get("b") or {})})
            if u.path == "/api/armory/poses/delete":
                return self._json({"poses": armory.delete_user_pose(body.get("name") or "")})
            if u.path in ("/api/armory/card_presets/save", "/api/armory/card_presets/delete",
                          "/api/armory/card_presets/plan"):
                # 129a/b: a preset kept or dropped, and the units a run makes cards for
                from . import cardpreset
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
            if u.path == "/api/armory/cards/paths":
                # 129d: the .tga each gallery card was saved as, for the edit door
                from .cardpreset import saved_card
                got = []
                for c in body.get("cards") or []:
                    f = saved_card(str((c or {}).get("name") or ""), str((c or {}).get("kind") or "card"), ".tga")
                    got.append(str(f) if f else None)
                return self._json({"paths": got})
            if u.path == "/api/armory/cards/save":
                # 95m: a card the maker drew, as the game reads it
                try:
                    return self._json(armory.save_card(body.get("name") or "", body.get("kind") or "card",
                                                       body.get("png") or ""))
                except (armory.ArmoryError, OSError, ValueError) as e:
                    return self._err(400, str(e))
            if u.path == "/api/armory/library":
                # 95l: the library as the page edited it (names, notes, collections)
                try:
                    armlib.save(armlib.check_lib(body.get("library")))
                except armory.ArmoryError as e:
                    return self._err(400, str(e))
                return self._json({"ok": True})
            if u.path == "/api/armory/library/add":
                lib = armlib.load()
                got = armlib.add(lib, body.get("item") or {})
                if "item" in got:
                    armlib.save(lib)
                return self._json(dict(got, **armlib.view(self.registry.get)))
            if u.path in ("/api/armory/install/plan", "/api/armory/install/apply"):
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
            if u.path in ("/api/armory/engine/plan", "/api/armory/engine/apply"):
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
            if u.path in ("/api/armory/swap/look", "/api/armory/swap/plan", "/api/armory/swap/apply"):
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
            if u.path in ("/api/armory/reskin/plan", "/api/armory/reskin/apply"):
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
            if u.path in ("/api/armory/strat/plan", "/api/armory/strat/apply"):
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
            if u.path in ("/api/model/folder/import/scan", "/api/model/folder/import/plan",
                          "/api/model/folder/import/apply"):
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
            if u.path == "/api/model/folder/cards":
                try:
                    return self._json({"pictures": folderimport.card_pictures(
                        body.get("path") or "", [str(n) for n in body.get("names") or []])})
                except (ValueError, OSError) as e:
                    return self._err(400, str(e))
            if u.path in ("/api/armory/check", "/api/armory/uv", "/api/armory/bake",
                          "/api/armory/bake_preview", "/api/armory/uv_source", "/api/armory/faction_skins"):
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
            if u.path == "/api/browse_file":
                # same reason as browse_folder: the editor needs a real path to
                # the .mesh/.texture being imported, which a file input can't give.
                from .folder_dialog import browse_for_file
                path = browse_for_file(body.get("title") or "Select a file",
                                       body.get("filter") or "",
                                       body.get("dir") or "")
                return self._json({"path": path})
            if u.path == "/api/browse_save":
                # …and the other direction, for writing a unit pack out
                from .folder_dialog import browse_for_save
                path = browse_for_save(body.get("title") or "Save as",
                                       body.get("filter") or "",
                                       body.get("dir") or "",
                                       body.get("name") or "",
                                       body.get("ext") or "")
                return self._json({"path": path})
            if u.path == "/api/edit/model_folder":
                # "do all this entry's files live in one folder, and who else
                # would a move affect" - answered before the user commits to it.
                mod = self.registry.get(body.get("mod") or "")
                return self._json(edit.model_folder_report(
                    mod, body.get("entry") or "", body.get("target") or ""))
            if u.path in ("/api/codeview/parse", "/api/codeview/render",
                          "/api/codeview/repair", "/api/codeview/tidy"):
                return self._json(self._codeview(u.path.rsplit("/", 1)[-1], body))
            if u.path == "/api/edit/plan":
                return self._json(self._edit_plan(body))
            if u.path == "/api/edit/apply":
                return self._json(self._edit_apply(body))
            if u.path in ("/api/library/plan", "/api/library/gather", "/api/library/check", "/api/library/remove"):
                return self._json(self._library(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/marks/set", "/api/marks/plan", "/api/marks/apply"):
                return self._json(self._marks(u.path.rsplit("/", 1)[-1], body))
            if u.path == "/api/units/delete_unused":
                return self._json(self._delete_unused_units(body))
            if u.path == "/api/units/delete":
                return self._json(self._delete_units(body))
            if u.path == "/api/progress/cancel":
                _progress_cancel(body.get("job") or "")
                return self._json({"ok": True})
            if u.path == "/api/bmdb/plan":
                mod = self.registry.get(body["mod"])
                return self._json(_edit_payload(
                    edit.plan_bmdb(mod, edit.bmdb_request_from_dict(body))))
            if u.path == "/api/bmdb/apply":
                return self._json(self._bmdb_apply(body))
            if u.path == "/api/cards/plan":
                mod = self.registry.get(body["mod"])
                return self._json(_cards_payload(cards.plan_cleanup(
                    mod, cards.cleanup_request_from_dict(body))))
            if u.path == "/api/cards/apply":
                return self._json(self._cards_cleanup(body))
            if u.path == "/api/stratmap/cleanup_plan":
                mod = self.registry.get(body["mod"])
                return self._json(_strat_payload(stratmap.plan_cleanup(
                    mod, stratmap.cleanup_request_from_dict(body))))
            if u.path == "/api/stratmap/cleanup_apply":
                return self._json(self._strat_cleanup(body))
            if u.path in ("/api/bmdb/ownership_plan", "/api/bmdb/ownership_apply"):
                return self._json(self._bmdb_ownership(
                    body, apply=u.path.endswith("apply")))
            if u.path in ("/api/bmdb/dupes_plan", "/api/bmdb/dupes_apply"):
                return self._json(self._bmdb_dupes(
                    body, apply=u.path.endswith("apply")))
            if u.path == "/api/bmdb/cleanup_plan":
                mod = self.registry.get(body["mod"])
                return self._json(_cleanup_payload(bmdb.plan_cleanup(
                    mod, bmdb.cleanup_request_from_dict(body))))
            if u.path == "/api/bmdb/cleanup_apply":
                return self._json(self._bmdb_cleanup(body))
            if u.path == "/api/bmdb/recheck_revert":
                return self._json(self._bmdb_recheck_revert(body))
            if u.path in ("/api/strings/plan", "/api/strings/apply"):
                return self._json(self._strings(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/traits/plan", "/api/traits/apply"):
                return self._json(self._traits(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/ancillaries/plan", "/api/ancillaries/apply"):
                return self._json(self._ancillaries(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/port/plan", "/api/port/apply"):
                return self._json(self._port(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/factions/plan", "/api/factions/apply"):
                return self._json(self._factions(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/factions/clone_plan", "/api/factions/clone_apply"):
                return self._json(
                    self._faction_clone(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/project/load_plan", "/api/project/load_apply"):
                # 71, D12: any zip laid out under data/, into the mod, one Undo
                import base64
                try:
                    mod = self.registry.describe(body["mod"])
                    raw = base64.b64decode(str(body.get("data") or ""), validate=True)
                except (KeyError, ValueError) as e:
                    return self._json({"error": str(e)})
                plan = projectzip.plan_load(mod, raw, body.get("replace", True) is not False)
                out = {"plan": plan.payload()}
                if u.path.endswith("_plan") or plan.errors:
                    if plan.errors:
                        out["error"] = "; ".join(plan.errors)
                    return self._json(out)
                out.update(projectzip.apply_load(plan))
                self.registry.invalidate(body["mod"])
                return self._json(out)
            if u.path in ("/api/file/put_plan", "/api/file/put_apply"):
                # 62, B3: one file into the mod, replacing or adding, one Undo
                import base64
                try:
                    mod = self.registry.describe(body["mod"])
                    raw = base64.b64decode(str(body.get("data") or ""), validate=True)
                except (KeyError, ValueError) as e:
                    return self._json({"error": str(e)})
                plan = fileswap.plan_put(mod, str(body.get("rel") or ""), raw,
                                         bool(body.get("replace")))
                out = {"plan": plan.payload()}
                if u.path.endswith("_plan") or plan.errors:
                    if plan.errors:
                        out["error"] = "; ".join(plan.errors)
                    return self._json(out)
                out.update(fileswap.apply_put(plan))
                self.registry.invalidate(body["mod"])
                return self._json(out)
            if u.path == "/api/convert/texture":
                # 57b: a local file in, the other format out - nothing touches a mod
                import base64
                try:
                    raw = base64.b64decode(str(body.get("data") or ""), validate=True)
                    out = (modelexport.texture_to_dds(raw) if body.get("to") == "dds"
                           else modelexport.dds_to_texture(raw))
                except (ValueError, modelexport.ExportError, sprites.SpriteError) as e:
                    return self._json({"error": str(e)})
                return self._json({"data": base64.b64encode(out).decode("ascii"),
                                   "bytes": len(out)})
            if u.path in ("/api/model/anim/preview", "/api/model/anim/save_plan",
                          "/api/model/anim/save_apply"):
                return self._json(self._anim_edit(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/model/anim/pack_preview", "/api/model/anim/pack_plan",
                          "/api/model/anim/pack_apply", "/api/model/anim/bring_plan",
                          "/api/model/anim/bring_apply", "/api/model/skeleton/port_plan",
                          "/api/model/skeleton/port_apply"):
                # 86: an edit saved into the pack, another mod's animation put
                # in a slot, and a skeleton ported on its own
                return self._json(self._anim_pack(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/model/weapon_rest/plan", "/api/model/weapon_rest/apply"):
                # 128h: a weapon part hidden at rest, shown where its actions bring it back
                return self._json(self._weapon_rest(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/model/anim/own_packs_plan", "/api/model/anim/own_packs_apply"):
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
            if u.path in ("/api/model/skeleton/kit_plan", "/api/model/skeleton/kit_preview",
                          "/api/model/skeleton/kit_apply"):
                # a new skeleton kitbashed from a base, other skeletons' slots and cleared slots
                return self._json(self._anim_kit(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/stretch/plan", "/api/stretch/start", "/api/stretch/status", "/api/stretch/stop"):
                # 141: battle settlements made wider, built first, then written as one job
                from . import settlestretch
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
            if u.path in ("/api/testudo/plan", "/api/testudo/apply", "/api/testudo/preview"):
                # a shield wall and a roof of shields for the units picked, one job
                from . import testudo
                name = body.get("mod") or ""
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                try:
                    mod = self.registry.get(name)
                    opt = testudo.options_of(body)
                    if u.path.endswith("/preview"):
                        return self._send(200, testudo.preview_payload(mod, str(body.get("unit") or ""), opt),
                                          "application/octet-stream")
                    plan = testudo.plan(mod, [str(x) for x in body.get("units") or []], opt)
                    out = {"plan": testudo.payload(plan)}
                    if u.path.endswith("/apply"):
                        out.update(animkit.apply_kit(plan))
                        self.registry.invalidate(name)
                    return self._json(out)
                except (testudo.TestudoError, animkit.KitError, animslot.SlotError, animpack.PackError,
                        mesh.MeshError, casanim.AnimError, OSError, ValueError) as e:
                    return self._err(400, str(e))
            if u.path == "/api/packs/duplicates/apply":
                # 101h: the chosen copies and merged paths, one logged job
                try:
                    mod = self.registry.get(body["mod"])
                    rec = packdupes.apply(mod, body.get("choices") or [], body.get("merges") or [])
                except (KeyError, animpack.PackError, OSError) as e:
                    return self._json({"error": str(e)})
                return self._json({"ok": True, "id": rec["id"], "summary": rec["summary"]})
            if u.path in ("/api/packs/compact", "/api/packs/forget"):
                # 85: the animation packs written again holding only what is
                # played, as a logged job; or that job's kept packs deleted
                return self._json(self._pack_house(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/factions/repair_plan", "/api/factions/repair_apply"):
                return self._json(
                    self._faction_repair(u.path.rsplit("/", 1)[-1], body))
            if u.path.startswith("/api/changes/"):
                return self._json(self._changes(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/raw/plan", "/api/raw/apply"):
                return self._json(self._raw(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/campscript/plan", "/api/campscript/apply"):
                return self._json(self._raw(u.path.rsplit("/", 1)[-1], body, campscript))
            if u.path in ("/api/minor/plan", "/api/minor/apply"):
                return self._json(self._minor(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/guilds/plan", "/api/guilds/apply"):
                return self._json(self._guilds(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/mercpools/plan", "/api/mercpools/apply"):
                return self._json(self._mercpools(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/soundscripts/plan", "/api/soundscripts/apply"):
                return self._json(self._soundbanks(u.path.rsplit("/", 1)[-1], body,
                                                   soundscripts))
            if u.path in ("/api/soundbanks/plan", "/api/soundbanks/apply"):
                return self._json(self._soundbanks(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/mounts/plan", "/api/mounts/apply"):
                from . import mountedit
                try:
                    mod = self.registry.get(body["mod"])
                except (KeyError, OSError) as e:
                    return self._json({"error": str(e)})
                plan = mountedit.plan(mod, body)
                out = {"plan": mountedit.payload(plan)}
                if plan.errors:
                    out["error"] = "; ".join(plan.errors)
                elif u.path.endswith("/apply"):
                    out["record"] = mountedit.apply(plan)
                    self.registry.invalidate(body["mod"])
                return self._json(out)
            if u.path in ("/api/walls/plan", "/api/walls/apply",
                          "/api/characters/plan", "/api/characters/apply"):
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
            if u.path in ("/api/heroabilities/plan", "/api/heroabilities/apply",
                          "/api/areaeffects/plan", "/api/areaeffects/apply"):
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
            if u.path in ("/api/battleflags/plan", "/api/battleflags/apply"):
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
            if u.path in ("/api/sidefiles/plan", "/api/sidefiles/apply"):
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
            if u.path in ("/api/factionsites/plan", "/api/factionsites/apply"):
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
            if u.path in ("/api/settlemech/plan", "/api/settlemech/apply"):
                return self._json(self._settlemech(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/campdb/plan", "/api/campdb/apply"):
                return self._json(self._campdb(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/campfiles/plan", "/api/campfiles/apply"):
                return self._json(self._campfiles(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/campevents/plan", "/api/campevents/apply"):
                return self._json(self._campevents(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/namekeys/plan", "/api/namekeys/apply"):
                return self._json(self._namekeys(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/renames/plan", "/api/renames/apply"):
                return self._json(self._renames(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/map/plan", "/api/map/apply"):
                return self._json(self._map_write(u.path.rsplit("/", 1)[-1], body))
            if (u.path.startswith("/api/map/paint")
                    or u.path in ("/api/map/region_start", "/api/map/region_cancel",
                                  "/api/map/region_vocab", "/api/map/recolour",
                                  "/api/map/recolour_cancel", "/api/map/osm_coast",
                                  "/api/map/osm_boundary", "/api/map/osm_water")):
                return self._json(self._paint(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/map/settlement_plan", "/api/map/settlement_apply"):
                return self._json(self._settlement(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path == "/api/map/settlement_typical":
                # 139: what a settlement of this kind and size starts with here
                try:
                    facts = self.registry.map_facts(body["mod"], body.get("campaign") or "")
                    return self._json(stratedit.typical_buildings(facts, str(body.get("region") or ""), str(body.get("kind") or "city"),
                                                                  str(body.get("level") or ""), str(body.get("owner") or "")))
                except (KeyError, campmap.MapError, ModDataError, OSError) as e:
                    return self._json({"error": str(e)})
            if u.path in ("/api/map/character_plan", "/api/map/character_apply"):
                return self._json(self._character(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/map/rebel_fill_plan", "/api/map/rebel_fill_apply"):
                return self._json(self._rebel_fill(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/map/horde_plan", "/api/map/horde_apply"):
                return self._json(self._horde(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/map/object_plan", "/api/map/object_apply"):
                return self._json(self._object(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/map/campaign_plan", "/api/map/campaign_apply"):
                return self._json(self._campaign(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/map/wins_plan", "/api/map/wins_apply"):
                return self._json(self._wins(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/map/region_delete_plan",
                          "/api/map/region_delete_apply"):
                return self._json(self._region_delete(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path == "/api/map/spawn_export":
                return self._json(self._spawn_export(body))
            if u.path in ("/api/map/rebel_plan", "/api/map/rebel_apply"):
                return self._json(self._rebels(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/map/climate_plan", "/api/map/climate_apply"):
                return self._json(self._climate(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/settlemodel/plan", "/api/settlemodel/apply"):
                return self._json(self._settlemodel(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/osm/box", "/api/osm/coast", "/api/osm/water"):
                return self._json(self._osm_post(u.path.rsplit("/", 1)[-1], body))
            if u.path == "/api/osm/historic":
                return self._json(self._osm_historic(body))
            if u.path == "/api/osm/refetch":
                try:
                    return self._json(osmmap.refetch(body.get("kind"), body.get("key"),
                                                     body.get("n")))
                except (OSError, ValueError) as e:
                    return self._json({"error": str(e)})
            if u.path in ("/api/edbimport/plan", "/api/edbimport/apply"):
                return self._json(self._edbimport(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/campimport/plan", "/api/campimport/apply"):
                return self._json(self._campimport(
                    u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/campnew/plan", "/api/campnew/apply"):
                return self._json(self._campnew(
                    u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/mapnew/plan", "/api/mapnew/apply"):
                return self._json(self._mapnew(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/map/query", "/api/map/export"):
                return self._json(self._mapquery(
                    u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/map/fe_view", "/api/map/fe_export"):
                return self._json(self._mapfe(
                    u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/map/baseline", "/api/map/fix_plan",
                          "/api/map/fix_apply"):
                return self._json(self._mapcheck(u.path.rsplit("/", 1)[-1], body))
            if u.path in ("/api/map/resize_plan", "/api/map/resize_apply"):
                return self._json(self._mapresize(u.path.rsplit("_", 1)[-1], body))
            if u.path == "/api/map/gen_area":
                # the land no region claims, for the generators' rectangle
                try:
                    cm = self.registry.map_for(body["mod"], body.get("campaign") or "")
                    return self._json(mapgen.unclaimed_rect(cm))
                except (KeyError, campmap.MapError, OSError) as e:
                    return self._json({"error": str(e)})
            if u.path in ("/api/map/gen_plan", "/api/map/gen_apply"):
                return self._json(self._mapgen(u.path.rsplit("_", 1)[-1], body))
            if u.path in ("/api/edu/sort/plan", "/api/edu/sort/apply"):
                return self._json(self._edu_sort(u.path.rsplit("/", 1)[-1], body))
            if u.path == "/api/sounds/plan":
                mod = self.registry.get(body["mod"])
                return self._json(_sound_payload(
                    sounds.plan_sounds(mod, sounds.ops_from_dicts(body.get("ops")))))
            if u.path == "/api/sounds/apply":
                return self._json(self._sounds_apply(body))
            if u.path.startswith("/api/pack/"):
                return self._json(self._pack(u.path.rsplit("/", 1)[-1], body))
            if u.path == "/api/buildings/plan":
                mod = self.registry.get(body["mod"])
                return self._json(_building_payload(buildings.plan_edit(mod, body)))
            if u.path == "/api/buildings/apply":
                return self._json(self._buildings_apply(body))
            if u.path in ("/api/buildings/art/plan", "/api/buildings/art/apply",
                          "/api/buildings/art/sources"):
                # one level's pictures copied into other cultures, from this mod,
                # another mod or the game's own art (packs included)
                name = body.get("mod") or ""
                if name not in self.registry.names():
                    return self._err(404, "unknown mod")
                mod = self.registry.get(name)
                van = config.get_vanilla_ui_root()
                if u.path.endswith("/sources"):
                    return self._json(buildings.art_sources(
                        mod, self.registry, str(body.get("other") or ""), van))
                if u.path.endswith("/plan"):
                    return self._json(buildings.plan_art_copy(mod, body, self.registry, van))
                try:
                    out = buildings.apply_art_copy(mod, body, self.registry, van)
                except ValueError as exc:
                    return self._json({"ok": False, "error": str(exc)})
                self.registry.invalidate(name)
                return self._json(out)
            if u.path in ("/api/buildings/hidden/plan", "/api/buildings/hidden/apply"):
                return self._json(self._buildings_hidden(u.path.rsplit("/", 1)[-1], body))
            if u.path == "/api/buildings/ownership":
                # asked on demand rather than baked into /api/building: it needs
                # the heavy modeldb parse, and only the clause editor wants it
                mod = self.registry.get(body["mod"])
                return self._json({"rows": buildings.ownership_report(
                    mod, body.get("checks"))})
            if u.path.startswith("/api/sprites/"):
                return self._json(self._sprites(u.path.rsplit("/", 1)[-1], body))
            if u.path == "/api/plan":
                return self._json(self._plan(body))
            if u.path == "/api/apply":
                return self._json(self._apply(body))
            if u.path == "/api/undo":
                log.info("UNDO   id=%s", body.get("id"))
                rec = undo(body["id"])
                if rec.get("dest"):
                    self.registry.invalidate(rec["dest"])   # dest files changed on disk
                log.info("UNDO   restored %r in %s", rec.get("resolved_type"), rec.get("dest"))
                return self._json(rec)
            if u.path == "/api/restart":
                # "Keep the console window open" is read once, at launch, so a
                # session that is already running cannot grow a console - which
                # is why ticking the box looked like it did nothing. This puts the
                # setting into effect now: reply first, then let go of the port
                # and start a replacement, with or without a console as asked.
                want_console = bool(body.get("console"))
                log.info("RESTART requested from the UI (console=%s)", want_console)
                # 93a: a console needs the console interpreter; with none beside
                # this one a restart would come back just as it is, so it is not
                # done, and the page says the setting waits for the next launch
                from . import startup
                if want_console and startup._python_console() is None:
                    log.info("RESTART skipped: no console interpreter beside %s", startup.sys.executable)
                    return self._json({"ok": True, "console": True, "console_later": True})
                self._json({"ok": True, "console": want_console})
                threading.Thread(target=_restart_into, args=(self.server, want_console),
                                 daemon=True).start()
                return None
            if u.path == "/api/quit":
                log.info("QUIT requested from the UI - shutting down")
                # Silent mode has no console to Ctrl+C, so the UI can stop us.
                # shutdown() blocks until serve_forever returns, so it must not
                # run on this handler's thread.
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return self._json({"ok": True, "message": _i18n.msg("eng.server.server_stopping", "server stopping")})
            if u.path == "/api/repair_file":
                # the mend a 409 offered (Mod._read_required): only the modeldb
                # knows one so far
                m = self.registry.get(body["mod"])
                res = modeldb.apply_repair(m)
                self.registry.invalidate(body["mod"])
                return self._json(res)
            if u.path == "/api/revert":
                log.info("REVERT to id=%s", body.get("id"))
                res = revert_to(body["id"])
                if res.get("dest"):
                    self.registry.invalidate(res["dest"])
                log.info("REVERT %s: undid %d newer transfer(s)",
                         res.get("dest"), res.get("count", 0))
                return self._json(res)
            return self._err(404, "not found")
        except ModDataError as e:
            # see the same handler in do_GET: a mod's own broken or absent file
            # is answered with the sentence, not a stack trace
            log.warning("POST %s: %s", u.path, e)
            return self._mod_data_err(e)
        except KeyError as e:
            log.warning("POST %s: not found: %s", u.path, e)
            return self._not_found(e)
        except Exception as e:
            log.exception("POST %s failed: %s", u.path, e)
            return self._fault(e)

    def _plan_of(self, body):
        """A unit's plan, or (no `unit`) the plan of the `entries` or the
        `mount` picked in the Model entries / Mounts galleries."""
        src = self.registry.get(body["source"])
        dest = self.registry.get(body["dest"])
        opts = _options_from(body.get("options", {}))
        if "unit" not in body:
            return plan_picked(src, dest, entries=body.get("entries") or [],
                               mount=str(body.get("mount") or ""), options=opts)
        return plan_transfer(src, body["unit"], dest, opts)

    def _plan(self, body):
        return _plan_payload(self._plan_of(body))

    def _apply(self, body):
        plan = self._plan_of(body)
        log.info("APPLY  %r  %s -> %s%s", plan.unit_type, body["source"], body["dest"],
                 f" (base={plan.options.base_type})" if plan.options.base_type else "")
        rec = apply_transfer(plan)
        self.registry.invalidate(body["dest"])   # dest files changed on disk
        _log_summary(plan.summary())
        log.info("APPLY  done id=%s  (%s)", rec.get("id"),
                 "skipped" if plan.skipped else f"type={plan.resolved_type!r}")
        out = {"record": rec, "plan": _plan_payload(plan)}
        # Clear the localisation cache so the new unit's text actually shows up.
        # A batch asks for it on its final unit and no earlier.
        if _strings_bin_wanted(body) and not plan.skipped:
            _clear_cache(plan.dest.root, out, rec, plan.dest.name)
        return out

    # ---- code view ----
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

    # ---- edit mode ----
    def _edit_plan(self, body):
        mod = self.registry.get(body["mod"])
        plan = edit.plan_edit(mod, edit.request_from_dict(body))
        return _edit_payload(plan)

    def _edit_apply(self, body):
        mod = self.registry.get(body["mod"])
        plan = edit.plan_edit(mod, edit.request_from_dict(body))
        log.info("EDIT   %r in %s (%s)", plan.unit_type, mod.name,
                 "delete" if plan.request.delete else "edit")
        rec = edit.apply_edit(plan)
        self.registry.invalidate(body["mod"])       # files changed on disk
        _log_summary(plan.summary())
        log.info("EDIT   done id=%s", rec.get("id"))
        out = {"record": rec, "plan": _edit_payload(plan)}
        if _strings_bin_wanted(body):
            _clear_cache(mod.root, out, rec, mod.name)
        return out

    def _delete_unused_units(self, body):
        """Delete a scan's findings one at a time, then scan again.

        Rebuilding the Mod between deletions is intentional: the ordinary unit
        deletion planner is the authority for every write, and a unit which was
        only referenced by a just-deleted artillery unit becomes a finding on
        the following pass.
        """
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
        sounds = bool(body.get("sounds", True))
        raw_options = body.get("delete_options") or {}
        options = edit.DeleteOptions(
            remove_loc=bool(raw_options.get("remove_loc", True)),
            remove_models=bool(raw_options.get("remove_models", False)),
            remove_assets=bool(raw_options.get("remove_assets", False)),
            remove_icons=bool(raw_options.get("remove_icons", False)))
        deleted, warnings = [], []
        while True:
            mod = self.registry.get(name)
            report = unusedunits.scan(mod, sounds)
            pending = [row["type"] for row in report["units"] if row["unused"]]
            if not pending:
                break
            progressed = False
            for typ in pending:
                mod = self.registry.get(name)
                req = edit.EditRequest(unit=typ, delete=True, delete_options=options)
                plan = edit.plan_edit(mod, req)
                if plan.errors:
                    warnings.append(f"{typ}: " + "; ".join(plan.errors))
                    continue
                edit.apply_edit(plan)
                deleted.append(typ)
                progressed = True
                self.registry.invalidate(name)
            if not progressed:
                break
        self.registry.invalidate(name)
        return {"deleted": deleted, "warnings": warnings,
                "remaining": [row for row in unusedunits.scan(self.registry.get(name), sounds)["units"]
                              if row["unused"]]}

    #: the plan the dialog showed: (mod, when, plan), for the gather that follows
    _library_plan = ("", 0.0, None)

    def _library(self, action: str, body) -> dict:
        """The unit library (136): size a mod up, keep it, check a copy, delete a copy."""
        try:
            if action == "check":
                return unitlib.check(str(body.get("name") or ""))
            if action == "remove":
                name = str(body.get("name") or "")
                self.registry.invalidate(name)
                return unitlib.remove(name)
            name = body.get("mod") or ""
            if name not in self.registry.names() or self.registry.is_pack(name) or self.registry.is_library(name):
                return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
            mod, sink = self.registry.get(name), _progress_sink(body.get("job") or "")
            if action == "plan":
                p = unitlib.plan(mod, sink)
                type(self)._library_plan = (name, time.time(), p)
                return unitlib.payload(mod, p)
            held, when, p = self._library_plan
            type(self)._library_plan = ("", 0.0, None)
            return unitlib.gather(mod, full=body.get("full") is True, progress=sink,
                                  p=p if held == name and time.time() - when < 600 else None)
        except (unitlib.LibraryError, OSError) as e:
            return {"error": str(e)}

    def _marks(self, action: str, body) -> dict:
        """Marks on units (135): set one, look at them all, apply them."""
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
        mod = self.registry.get(name)
        try:
            if action == "set":
                return {"mark": marks.put(mod, str(body.get("unit") or ""), delete=body.get("delete"), note=body.get("note"),
                                          level=body.get("level"), on=body.get("on", True) is not False,
                                          clear=body.get("clear") is True)}
            opts = marks.options(body.get("options"))
            if action == "plan":
                return marks.plan(mod, opts)
            try:
                return marks.apply(mod, opts, str(body.get("token") or ""))
            finally:
                self.registry.invalidate(name)
        except marks.MarkError as e:
            return {"error": str(e)}

    def _delete_units(self, body):
        """Apply the regular unit-delete planner to an explicit selection."""
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
        raw_options = body.get("delete_options") or {}
        options = edit.DeleteOptions(
            remove_loc=bool(raw_options.get("remove_loc", True)),
            remove_models=bool(raw_options.get("remove_models", False)),
            remove_assets=bool(raw_options.get("remove_assets", False)),
            remove_icons=bool(raw_options.get("remove_icons", False)))
        deleted, errors = [], []
        for typ in dict.fromkeys(str(x) for x in (body.get("types") or []) if str(x)):
            mod = self.registry.get(name)
            plan = edit.plan_edit(mod, edit.EditRequest(
                unit=typ, delete=True, delete_options=options))
            if plan.errors:
                errors.append(f"{typ}: " + "; ".join(plan.errors))
                continue
            edit.apply_edit(plan)
            deleted.append(typ)
            self.registry.invalidate(name)
        self.registry.invalidate(name)
        return {"deleted": deleted, "errors": errors}

    # ---- sounds mode ----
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

    # ---- buildings mode ----
    def _buildings_apply(self, body):
        mod = self.registry.get(body["mod"])
        plan = buildings.plan_edit(mod, body)
        if plan.errors:
            return {"error": "; ".join(plan.errors), "plan": _building_payload(plan)}
        if not (plan.edb_text or plan.loc_text or plan.edu_text or plan.eop_texts
                or plan.modeldb_text):
            return {"error": _i18n.msg("eng.server.nothing_to_change", "nothing to change"), "plan": _building_payload(plan)}
        log.info("BUILD  %r in %s (%d change(s))", plan.line, mod.name, len(plan.changes))
        rec = buildings.apply_edit(plan)
        self.registry.invalidate(body["mod"])       # files changed on disk
        _log_summary(plan.summary())
        log.info("BUILD  done id=%s", rec.get("id"))
        out = {"record": rec, "plan": _building_payload(plan)}
        # a renamed building writes text/export_buildings.txt, whose compiled
        # .strings.bin would otherwise keep showing the old name in game
        if plan.loc_text and _strings_bin_wanted(body):
            _clear_cache(mod.root, out, rec, mod.name,
                         cleaner.BUILDINGS_STRINGS_BIN_REL)
        return out

    def _buildings_hidden(self, action, body):
        """Add to or take from the EDB's hidden_resources line (45).

        The plan carries what every removal would darken - the provinces that
        carry the name and the clauses that gate on it - and refuses a removal
        of a name still in use until the page sends it back acknowledged.
        """
        mod = self.registry.get(body["mod"])
        plan = buildings.plan_hidden(mod, body)
        out = {"plan": {**_building_payload(plan), "impact": plan.impact}}
        if plan.errors:
            out["error"] = "; ".join(plan.errors)
            return out
        if action == "plan":
            return out
        if not plan.edb_text:
            out["error"] = "nothing to change"
            return out
        rec = buildings.apply_edit(plan)
        self.registry.invalidate(body["mod"])
        out["record"] = rec
        return out

    # ---- strings archives ----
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

    # ---- traits ----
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

    # ---- guilds (18a) ----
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

    # ---- mercenary pools (32a) ----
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

    # ---- campaign constants (38) ----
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

    # ---- the campaign folder's small files (18a) ----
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

    # ---- events and disasters (18b) ----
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

    # ---- ancillaries ----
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

    # ---- porting a trait / an ancillary between two mods ----
    def _port_overview(self, q):
        """Every record the source mod has, marked with what the destination has.

        The only GET in the toolkit that names two mods, because it is the only
        answer that depends on both: "which of these 799 traits does the other
        mod already have" is the question the picker opens on.
        """
        names = self.registry.names()
        src = (q.get("source") or [""])[0]
        dst = (q.get("dest") or [""])[0]
        if src not in names or dst not in names:
            return {"error": _i18n.msg("eng.server.pick_two_mods_this_toolkit_can", "pick two mods this toolkit can see")}
        try:
            return portrecords.overview(self.registry.get(src),
                                        self.registry.get(dst),
                                        (q.get("kind") or ["traits"])[0])
        except (portrecords.PortError, OSError, ValueError) as e:
            return {"error": str(e)}

    def _port(self, action, body):
        """Preview or write a port: the blocks, their triggers and their text.

        Same plan-then-apply shape as every other editor, and the same backup
        set - one job, because a definition that lands without its text keys is
        a crash the first time anyone gets the record.
        """
        names = self.registry.names()
        src, dst = body.get("source") or "", body.get("dest") or ""
        if src not in names or dst not in names:
            return {"error": _i18n.msg("eng.server.pick_two_mods_this_toolkit_can", "pick two mods this toolkit can see")}
        try:
            plan = portrecords.plan(
                self.registry.get(src), self.registry.get(dst),
                body.get("kind") or "traits",
                [str(n) for n in (body.get("names") or [])],
                with_triggers=body.get("with_triggers", True),
                overwrite=bool(body.get("overwrite")))
        except (portrecords.PortError, KeyError, OSError, ValueError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        if not plan.text and not plan.loc_writes:
            out["error"] = "nothing to change"
            return out
        out.update(portrecords.apply(plan))
        self.registry.invalidate(dst)               # the files changed on disk
        return out

    # ---- factions ----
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

    # ---- adding a faction, by cloning one that works ----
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
        return out

    # ---- editing an animation (57a) ----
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
                return animedit.view(animedit.apply_edits(
                    casanim.read_anim(src, str(body.get("skeleton") or ""), mod.data), edits))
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
                    ms3d=ms3d, ms3d_name=ms3d_name)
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
        from . import weaponrest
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

    # ---- repairing a faction from a template (21, D6) ----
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

    # ---- change sets (52) ----
    def _changes(self, action, body):
        """Plan, apply, import, adopt or forget - see :mod:`unittransfer.changesets`.

        The apply re-plans rather than trusting ids from the page: the picks
        name records by file and key, so a file that moved between the preview
        and the click is compared again instead of written from a stale list.
        """
        try:
            if action == "import":
                raw = base64.b64decode(str(body.get("data") or ""))
                return {"set": changesets.import_bytes(raw, str(body.get("name") or ""))}
            if action == "forget":
                changesets.forget(str(body.get("set") or ""))
                return {"ok": True}
            if action == "adopt":
                mod = self.registry.describe(body["mod"])
                return {"files": changesets.adopt(str(body.get("set") or ""), mod)}
            if action == "rename":
                return {"set": changesets.rename(str(body.get("set") or ""),
                                                 str(body.get("name") or ""))}
            if action in ("switchplan", "switch"):
                mod = self.registry.describe(body["mod"])
                sw = changesets.plan_switch(mod, body.get("to") or None)
                if action == "switchplan" or sw.blocked:
                    out = {"switch": sw.payload()}
                    if sw.blocked:
                        out["error"] = (f"{len(sw.blocked)} record(s) would conflict, "
                                        "so the switch is refused - port instead")
                    return out
                out = changesets.apply_switch(sw)
                self.registry.invalidate(body["mod"])
                return out
            if action not in ("plan", "apply"):
                return {"error": _i18n.msg("eng.server.unknown_action", "unknown action {action}", action=action)}
            target = self.registry.describe(body["target"])
            port = changesets.plan_port(str(body.get("set") or ""), target)
            if action == "plan":
                return {"plan": port.payload()}
            want = {(str(p.get("rel")), str(p.get("key"))) for p in body.get("picks") or []}
            picks = {i.id: "mine" for i in port.items if (i.rel, i.key) in want}
            out = changesets.apply_port(port, picks)
            self.registry.invalidate(body["target"])
            return out
        except (changesets.ChangeSetError, KeyError, OSError, ValueError) as e:
            return {"error": str(e)}

    # ---- the raw text editor (21, D11) ----
    def _raw(self, action, body, via=rawtext):
        """Preview or write one whole text file - see :mod:`unittransfer.rawtext`.

        The plan is the confirmation's content: the lines that change, and what
        the toolkit's own reader makes of the result. The write is one backup
        and one log entry, so the Log's Undo takes it back like any other.
        """
        try:
            mod = self.registry.describe(body["mod"])
            plan = via.plan(mod, body)
        except (KeyError, OSError, rawtext.RawError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        out.update(rawtext.apply(plan))
        # any file at all may have changed, so everything cached is suspect
        self.registry.invalidate(body["mod"])
        return out

    # ---- the EDU cleanup ----
    def _edu_sort(self, action, body):
        """Preview or write a whole-file cleanup of ``export_descr_unit.txt``.

        One file, so one backup and one undo entry - but the widest single write
        in the toolkit, which is why :func:`edusort.plan` refuses to hand over a
        text that is not purely a reordering of the one it read.
        """
        try:
            mod = self.registry.get(body["mod"])
            plan = edusort.plan(
                mod,
                banners=body.get("banners", True), tidy=body.get("tidy", True),
                group=body.get("group", True), tiers=body.get("tiers", True),
                hand=body.get("hand"),
                # the ordering screen's per-unit tier / variant / classification
                marks=body.get("marks"),
                # and how the section banners it writes are drawn
                style=body.get("style"))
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
        out.update(edusort.apply(plan))
        self.registry.invalidate(body["mod"])       # the file changed on disk
        return out

    # ---- minor files ----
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

    # ---- the campaign map, written ----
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

    # ---- a province, deleted (24, G1) ----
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

    # ---- a climate declared (34) ----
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

    # ---- a settlement model put on a culture's level (74) ----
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

    # ---- the real world behind the map (25) ----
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

    # ---- building lines from another mod (76) ----
    def _edbimport(self, action, body):
        """Preview or write building lines of ``from`` into ``mod``. Only ``mod``
        is written, and its compiled building text is brought back in step."""
        try:
            names = self.registry.names()
            name, src = str(body.get("mod") or ""), str(body.get("from") or "")
            if name not in names or src not in names or src == name:
                return {"error": _i18n.msg("eng.server.pick_another_installed_mod_to_bring", "pick another installed mod to bring the lines from")}
            plan = edbimport.plan(self.registry.describe(name),
                                  self.registry.describe(src), body)
        except (KeyError, ModDataError, OSError) as e:
            return {"error": str(e)}
        out = {"plan": plan.payload()}
        if action == "plan" or plan.errors:
            if plan.errors:
                out["error"] = "; ".join(plan.errors)
            return out
        try:
            out.update(edbimport.apply(plan))
        except (ValueError, OSError) as e:
            return {"error": str(e), "plan": plan.payload()}
        self.registry.invalidate(name)
        if plan.loc_text and _strings_bin_wanted(body):
            _clear_cache(plan.dst.root, out, out["record"], name,
                         cleaner.BUILDINGS_STRINGS_BIN_REL)
        return out

    # ---- a campaign imported from another mod (73, M7) ----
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

    # ---- a whole new campaign (24, M15) ----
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

    # ---- the campaign map, painted ----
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

    # ---- the campaign map, queried (16g) ----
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
            from .folder_dialog import reveal
            got["revealed"] = bool(reveal(str(Path(out.folder)
                                              / out.files[0]["name"])))
        return got

    # ---- the front-end picture, framed (37b) ----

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
            from .folder_dialog import reveal
            got["revealed"] = bool(reveal(str(Path(out.folder)
                                              / out.files[0]["name"])))
        return got

    # ---- the campaign map's settlements, written (16h) ----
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

    # ---- the campaign map's characters, written (16i) ----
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

    # ---- fill unoccupied rebel settlement tiles (campaign map) ----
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

    # ---- a horde start for a faction that holds nothing (72, D13) ----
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

    # ---- the campaign map's forts, watchtowers and resources, written (22a, 22b) ----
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

    # ---- the campaign's own settings, written (16j) ----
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

    # ---- what a faction has to do to win (16j-2) ----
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

    # ---- the campaign map, checked (16f) ----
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

    # ---- the campaign map, resized (26a) ----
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

    # ---- the campaign map, generated (27) ----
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

    # ---- unit packs ----
    def _pack(self, action, body):
        """Export units to a zip, or mount someone else's zip as a source mod.

        There is no "import" action: mounting is the import. Once a pack is a
        registered mod, the ordinary transfer endpoints move units out of it with
        every check, option and undo step they always had.
        """
        from . import pack as pack_mod
        try:
            if action in ("plan", "write"):
                mod = self.registry.get(body["mod"])
                units = [str(t) for t in (body.get("units") or []) if str(t).strip()]
                plan = pack_mod.plan_pack(mod, units)
                out = {"units": [u.type for u in plan.units],
                       "missing": plan.missing, "models": plan.models,
                       "assets": len(plan.assets), "icons": len(plan.icons),
                       "mounts": plan.mounts, "projectiles": plan.projectiles,
                       "engines": plan.engines, "bytes": plan.bytes,
                       "warnings": plan.warnings, "summary": plan.summary()}
                if action == "plan":
                    return out
                dest = (body.get("path") or "").strip()
                if not dest:
                    return {"error": _i18n.msg("eng.server.no_destination_file_chosen", "no destination file chosen")}
                out["record"] = pack_mod.write_pack(plan, Path(dest))
                return out
            if action == "open":                 # what the import dialog previews
                return pack_mod.pack_overview(Path(body.get("path") or ""))
            if action == "mount":                # …and what makes it importable
                return self.registry.mount_pack(Path(body.get("path") or ""))
            if action == "unmount":
                return {"unmounted": self.registry.unmount_pack(body.get("name") or "")}
        except pack_mod.PackError as e:
            return {"error": str(e)}
        except (OSError, ValueError) as e:
            return {"error": f"{type(e).__name__}: {e}"}
        return {"error": _i18n.msg("eng.server.unknown_pack_action", "unknown pack action {action}", action=repr(action))}

    # ---- sprites mode ----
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

    # ---- bmdb mode ----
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

    # ---- unit / info cards ----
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

    # ---- strat-map mode ----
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

    def _base_fields(self, q):
        """EDU fields of ``unit`` after applying ``base``'s stat template.

        Also serves replace mode (``mode=replace``), where the "base" is the unit
        being replaced: the same composition, plus the icon-folder pins, so the
        editor's rows are exactly the block that will be written and each B button
        switches a field the transfer engine will actually honour.
        """
        from . import edu as _edu
        sname = (q.get("source") or [None])[0]
        dname = (q.get("dest") or [None])[0]
        utype = (q.get("unit") or [None])[0]
        btype = (q.get("base") or [None])[0]
        replacing = (q.get("mode") or [""])[0] == "replace"
        what = "unit to replace" if replacing else "base"
        names = self.registry.names()
        if not (sname in names and dname in names and utype and btype):
            return {"error": _i18n.msg("eng.server.bad_params", "bad params")}
        unit = self.registry.get(sname).edu.by_type().get(utype)
        base = self.registry.get(dname).edu.by_type().get(btype)
        if unit is None or base is None:
            return {"error": _i18n.msg("eng.server.unit_or_not_found", "unit or {what} not found", what=what)}
        if base.kind() != unit.kind():
            return {"error": _i18n.msg("eng.server.is_unit_is", "{what} is {x}, unit is {x2}", what=what, x=base.kind() or '?', x2=unit.kind() or '?')}
        # mirror the real transfer exactly, including whole groups taken from the base
        body = {k: (q.get(k) or ["source"])[0]
                for k in ("soldier_from", "officer_from", "mount_from",
                          "crew_from", "upgrade_from")}
        for k in ("import_mount_with_base", "import_officers_with_base"):
            body[k] = (q.get(k) or ["1"])[0] not in ("0", "false", "")
        opts = _options_from(body)
        keys = _edu.REPLACE_COPY_KEYS if replacing else _edu.BASE_COPY_KEYS
        groups = base_field_groups_for(opts)
        # a group goes back to the source when its models are being imported over
        # the base's (only their animations are borrowed) - the composed preview
        # has to show the same block the transfer will actually write
        if mount_base_import(base, self.registry.get(dname), unit, opts)[0]:
            groups = [g for g in groups if g != "mount"]
        if officer_base_import(base, self.registry.get(dname), unit, opts)[0]:
            groups = [g for g in groups if g != "officer"]
        composed = compose_with_base(unit.raw, base.raw, groups, copy_keys=keys)
        return {"unit": utype, "base": btype,
                "fields": _edu.block_fields(composed),
                "inherited": list(keys) + groups,
                "base_field_groups": groups}

    def _m2ex(self, body):
        """Read or set the M2EX mark on one mod.

        A POST with no ``on`` key only reads. Setting it drops the mod's caches:
        the mark decides which findings its editors report, and those are built
        from the parsed file the registry is holding.
        """
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod_2", "unknown mod {name}", name=repr(name))}
        mod = self.registry.describe(name)
        if "on" in body:
            modflags.set_m2ex(mod, bool(body.get("on")))
            self.registry.invalidate(name)
            log.info("FLAG   %s: m2ex=%s", name, bool(body.get("on")))
        return {"mod": mod.name, "root": str(mod.root),
                "m2ex": modflags.is_m2ex(mod)}

    def _modfork(self, body, dry: bool):
        if body.get("game"):
            # 96f: a mod of one's own on the plain game, its data hard links
            root = config.get_med2_root()
            if not root:
                return {"error": _i18n.msg("eng.server.no_game_root", "the game's folder is not set in Settings")}
            if dry:
                return {"plan": modfork.plan(root, body.get("name") or "", game=True)}
            try:
                out = modfork.create(root, body.get("name") or "", copy_all=bool(body.get("copy_all")), game=True)
            except (modfork.ForkError, OSError) as e:
                return {"error": getattr(e, "message", None) or str(e)}
            log.info("FORK   the game -> %s: %d linked, %d copied", out["name"], out["linked"], out["copied"])
            return out
        name = body.get("mod") or ""
        if name not in self.registry.names() or self.registry.is_pack(name):
            return {"error": _i18n.msg("eng.server.unknown_mod_2", "unknown mod {name}", name=repr(name))}
        mod = self.registry.describe(name)
        if dry:
            return {"plan": modfork.plan(mod.root, body.get("name") or "")}
        try:
            out = modfork.create(mod.root, body.get("name") or "",
                                 copy_all=bool(body.get("copy_all")))
        except (modfork.ForkError, OSError) as e:
            return {"error": getattr(e, "message", None) or str(e)}
        log.info("FORK   %s -> %s: %d linked, %d copied", name, out["name"],
                 out["linked"], out["copied"])
        if modflags.is_m2ex(mod):
            modflags.set_m2ex(self.registry.describe(out["name"]), True)
        return out

    def _eop_dirs(self, body):
        """Read or set one mod's M2TWEOP unit folders.

        A POST with no ``dirs`` key only reads (so the settings panel can show the
        auto-detected folders without saving them as an explicit choice); a POST
        that carries ``dirs`` saves it, and an empty list clears the setting and
        goes back to detection.
        """
        name = body.get("mod") or ""
        if name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod_2", "unknown mod {name}", name=repr(name))}
        # Folders on disk, so nothing has to be parsed to answer - which matters
        # for the one mod this panel is most likely to be opened on: the one
        # whose roster the toolkit just refused to read.
        mod = self.registry.describe(name)
        if "dirs" in body:
            _eop.set_configured_dirs(mod, [str(d) for d in (body.get("dirs") or [])])
            edit._invalidate(mod)             # units move between files as this changes
        out = {
            "mod": mod.name,
            "configured": [str(p) for p in _eop.configured_dirs(mod)],
            "detected": [str(p) for p in _eop.detect_dirs(mod)],
            "dirs": [str(p) for p in mod.eop_dirs],
            "files": [_eop.rel_to_root(mod, p) for p in _eop.unit_files(mod)],
        }
        try:
            out["eop_count"] = len(mod.edu.eop_units)
            out["edu_count"] = len(mod.edu.main_units)
        except ModDataError as e:
            # The folder list is the point of this panel and it is still true, so
            # an unreadable roster costs the two counts and says why - not the
            # whole answer.
            out["note"] = str(e)
        return out

    def _dirs(self, q):
        """List sub-folders under a mod's data/ dir, for the reroute browser.

        Always resolves inside data/ (never escapes it) and defaults to unit_models.
        """
        name = (q.get("mod") or [None])[0]
        rel = (q.get("path") or ["unit_models"])[0] or "unit_models"
        if not name or name not in self.registry.names():
            return {"error": _i18n.msg("eng.server.unknown_mod", "unknown mod")}
        data = self.registry.get(name).data.resolve()
        rel = rel.replace("\\", "/").strip("/")
        target = (data / rel).resolve()
        try:                                   # refuse anything outside data/
            target.relative_to(data)
        except ValueError:
            target, rel = data / "unit_models", "unit_models"
        if not target.is_dir():
            target, rel = data / "unit_models", "unit_models"
        dirs = sorted((p.name for p in target.iterdir() if p.is_dir()),
                      key=str.lower) if target.is_dir() else []
        parent = "/".join(rel.split("/")[:-1]) if "/" in rel else ""
        return {"path": rel, "parent": parent, "dirs": dirs,
                "can_up": rel.lower() != "unit_models" and bool(rel)}

    def _file(self, p: Path, ctype: str, headers: Optional[dict] = None):
        if not p.exists():
            return self._err(404, f"missing {p.name}")
        self._send(200, p.read_bytes(), ctype, headers)

    #: What a URL path under web/ is allowed to be. The UI is the only thing
    #: served from disk, so this stays deliberately short.
    WEB_TYPES = {".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8",
                 ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
                 ".json": "application/json; charset=utf-8"}

    def _web_asset(self, url_path: str, stamped: bool = False):
        """Serve a file from web/ - the UI's own scripts, nothing else.

        The path is resolved and then checked to be *inside* web/, so `..` or an
        absolute path cannot walk out of it and turn the tool into a file reader
        for whatever the browser asks for.
        """
        rel = urllib.parse.unquote(url_path.lstrip("/"))
        p = (WEB_DIR / rel).resolve()
        try:
            p.relative_to(WEB_DIR.resolve())
        except ValueError:
            return self._err(403, "outside web/")
        ctype = self.WEB_TYPES.get(p.suffix.lower())
        if not ctype or not p.is_file():
            return self._err(404, f"no such asset: {rel}")
        # A stamped script (index.html adds ?v=web_stamp()) may be kept for
        # good; anything else is never stored, so a script kept from an older
        # build can never run against a newer index.html.
        self._send(200, p.read_bytes(), ctype,
                   {"Cache-Control": "max-age=31536000, immutable" if stamped else "no-store"})

    #: what the browse dialog is allowed to preview - the formats a card can be
    #: imported from, and nothing that would turn this into a file reader
    PREVIEW_EXTS = {".tga", ".dds", ".png", ".jpg", ".jpeg", ".bmp", ".gif"}

    def _preview_image(self, path: str):
        """Decode an off-mod image to PNG for the editor's card preview.

        Same never-500 rule as :meth:`_icon`: a failure paints a blank, because a
        broken-image glyph in the editor reads as "your file is corrupt".
        """
        try:
            p = Path(path)
            if (path and p.is_file()
                    and p.suffix.lower() in self.PREVIEW_EXTS
                    and p.stat().st_size <= 64 * 1024 * 1024):
                return self._send(200, self.registry.icons.png_bytes(p), "image/png")
        except Exception:
            pass
        try:
            self._send(200, self.registry.icons.png_bytes(None), "image/png")
        except Exception:
            pass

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

    #: A model's own texture can be 2048x2048, and the viewer draws it on a
    #: soldier a few hundred pixels tall. Halving the big ones costs nothing to
    #: look at and takes a 16 MB upload down to 4.
    #:
    #: The viewer asks for ``hd=1`` when the "HD textures" toggle is on, and
    #: then the cap is lifted and the sheet is sent at the size the mod ships
    #: it. That is the size the game draws, so it is the only size worth
    #: looking at when the errand is checking a skin's own detail rather than
    #: identifying which model this is. It is off by default because the
    #: default errand is the second one, and because a 2048 sheet is four times
    #: the bytes and the memory of a 1024 one for a soldier on screen at
    #: 300 pixels. Both sizes are cached separately on disk (``max_side`` is
    #: part of the icon cache's key), so toggling back and forth converts each
    #: sheet once and never again.
    MODEL_TEXTURE_MAX = 1024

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
            decoded = mesh.read_mesh(src)
        except mesh.MeshError as e:
            return self._err(400, str(e))
        return self._send(200, mesh.geometry_payload(decoded),
                          "application/octet-stream")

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
            from .cardpreset import saved_card
            got = saved_card(arg("name"), arg("kind") or "card")
            if got is None:
                return self._err(404, "no such card")
            return self._file(got, "image/png")
        if path == "/api/armory/poses":
            # 99n: the Blender kit's IK rigs and pose library, read out of it
            return self._file(Path(__file__).resolve().parent / "data" / "m2_poses.json",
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
            from . import cardpreset
            return self._json({"presets": cardpreset.load(), "skeletons": cardpreset.skeletons(mod)})
        if path == "/api/armory/card_sizes":
            # the size the mod's own unit cards and info pictures are
            from . import cardart
            return self._json(cardart.mod_sizes(mod))
        if path == "/api/armory/card_art":
            # a piece of the game's own interface for the card maker's ground
            # and frame (cardart.NAMES only), cut from its page
            from . import cardart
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


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # A freshly rendered page fires dozens of icon requests at once; a bigger
    # listen backlog stops the OS from dropping bursts (which the browser would
    # surface as broken images).
    request_queue_size = 128
    # HTTPServer defaults this to 1, but on Windows SO_REUSEADDR lets a SECOND
    # instance bind a port that is already serving - the two then fight over
    # requests. Off on Windows so a duplicate launch fails loudly instead.
    allow_reuse_address = (os.name != "nt")


def serve(cache_dir: Path, host="127.0.0.1", port=8756, on_ready=None, verbose=False):
    setup_logging(verbose)
    logutil.banner(port)
    Handler.registry = Registry(cache_dir)
    # 96e7: a save into a hard-linked mod file stays in that mod
    modfork.install_write_guard()
    httpd = _Server((host, port), Handler)     # socket is bound + listening here
    log.info("✓ The toolkit is running at http://%s:%d/", host, port)
    names = Handler.registry.names()
    log.info("  Mods found: %s", (", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")) if names
             else "none yet - pick your Medieval II folder on the Home page")
    log.info("  To stop it: Quit in the toolkit's menu, or Ctrl+C here.")
    log.info("MED2 root: %s", config.get_med2_root() or "(not set)", extra=logutil.FILE_ONLY)
    threading.Thread(target=_liveness_watchdog, args=(httpd,), daemon=True).start()
    from . import updater
    updater.manager().start()
    if on_ready:                               # e.g. open the browser now that we're up
        try:
            on_ready()
        except Exception:
            log.debug("on_ready failed", exc_info=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log.info("interrupted - stopping")
        httpd.shutdown()
    log.info("server stopped")
    return httpd
