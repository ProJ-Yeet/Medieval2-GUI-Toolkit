# Module notes - read before changing one of these

What is not obvious from the code and has cost a bug: the trap, and the one place
that already handles it. The general picture is in [ARCHITECTURE.md](ARCHITECTURE.md),
every module in [MODULES.md](MODULES.md).

- `web/js/map3d.js` - **before drawing anything in 3D on this page, and before
  giving a WebGL context up anywhere.** Two things in it are not obvious and
  both cost a bug: a bare `requestAnimationFrame` never resolves in a tab the
  browser is not rendering, so anything that awaits one can hang forever; and
  `WEBGL_lose_context.loseContext()` does not free a canvas to be drawn on
  again - the element keeps that context and hands the same LOST one to the
  next `getContext`, so a canvas that is reused has to be replaced. The model
  viewer never hit either because it tears its host down with it.
- `web/js/mappin.js` - **before adding a coordinate field anywhere** (20c).
  `cpinButton(what, fn, args)` is the whole of it; 22a's and 22b's forms and
  their three Place buttons use it.
- `campaint.map_campaigns` - **before writing anything to the base map** (B1).
  A write to `world/maps/base` reaches only the campaigns that do not ship
  their own copy.
- `unittransfer/factionaudit.py` - **before adding any check about a faction.**
  `Census` already counts every slot in every file; gap or note is measured on
  the installed mods, never copied from a reference.
- `Registry.map_for` and `campmap.layer_map` - **before a module draws a
  layer.** The engine reads a campaign's own copy of a map file where it ships
  one, and so does the screen; a texture built from the base map's ground layer
  is not Fellowship's.
- `testudo.plan` and `KitPlan.extra_files` - **before writing a mod's text file as
  bytes.** `mod.edu` and the other parsed files hold bare line ends; writing them
  as text puts the file's own back, writing them as bytes does not. The game stops
  reading an `export_descr_unit.txt` with bare ones at the first `mount_effect` of
  two kinds and closes at the start: every unit after it is missing. The same
  function holds the other rule the preview cannot show: no two men stand closer
  than twice the `soldier` line's fifth number and 0.2.
- `testudo.RULES` - **an M2EX build is offered only the numbers its exe names**, and `_ex_config` keeps one the file
  has already. The `<testudo>` part is written whole, so a number left out of it there is lost. The second entry's
  morale and bonus against cavalry are the unit's own and so much more, worked out from the unit's own each time.
- `testudo._shared_clones` - **before writing a stat to the units picked.** Nothing a testudo is worth belongs to one unit:
  M2TWEOP has one number against arrows for each wall, and the second entries' morale, bonus and fear are kept the same by
  this for every unit that has one, on Install and on Save. The page has them in a box of its own (`tdWide`), not beside
  the unit shown, and sends only the numbers of the walls in use and of the one picked (`tdKeys`).
- `testudomotion.Gear` - **before asking a model for its shield by name.** The engine does not care what a shield's part is
  called, and eleven of DaC's units call it something else or have it in one part with the axe. With no `shield...` part it is
  what hangs all on the left forearm or hand, wider than a strap and flat: a part, else a piece of one (`_take_out_shield`);
  `gear.held` is what the model calls it. With none, `gear.bare`: the pose is made for an ordinary shield that is in
  `gear.points` and never in the model. M2EX's side shields still need a part called `Shield0` (`other_hand`), which the
  engine shows and hides by that name.
- `data/testudo/testudo.lua` - **before giving a unit an order from the script.** One that stands takes about 0.3 s to act
  on it, and the next order wipes it, the player's too; one that comes just after it has set off makes it forget where to.
  So nothing is asked of a unit until it has been `quiet` for half a second, and the player's press is noted (`want`) and
  made again until it is done. The distance between the men is read from the entry only as a unit leaves a Shield Wall, which itself is
  always 0.6: so the own entry keeps the unit's spacing, and `opening` passes it through one on its way out.
- `testudo.WORDS` - **`testudo2`, `testudo3` and `testudoside` make a testudo on M2EX and only mark a unit on
  M2TWEOP.** `now_of` reads them all, and the older `testudo` counts as two ranks with side shields.
- `testudo.CLOSE_LINE` - **`testudo_spacing` is for an M2EX whose exe names it (`closes_ranks`); any other stops at the line.**
  There the formation line keeps the unit's own distances and this one holds the close ones; on an older engine the close
  ones take the formation line's place. That is why `edu.known_fields` does not offer it. A unit told by a word alone needs
  none, as the engine has its own distances for it.
- `unittransfer/spawns.py` - **before reading a campaign script for anything.**
  Reading one is allowed and writing one is not, which is 19b's refusal and the
  reason this module exists. Two traps are banked in it: a `character` line
  inside a spawn is comma-separated and the `unit` line beside it is not (the
  name runs to the first of `soldiers`, `exp`, `armour`, `weapon_lvl`), and a
  coordinate is the game's y, so `CampaignMap.image_xy` is what indexes a pixel
  with it. A spawn that resolves to no province has exactly three possible
  reasons and all three are real on the installed mods; a spawn with no
  coordinate has none of them and is not resolved at all.
- `campaint.recolour` and `campaint.region_tiles` - **before assuming a change
  to the map renumbers anything.** A region ID is the order a colour is FIRST
  MET in a row-major scan, so it says where a province's pixels are and not what
  colour they carry: creating and deleting a province move pixels between
  colours and do renumber, and a recolour does not, measured at zero on both
  mods. The one recolour that renumbers is a merge into a colour already in use,
  and it is refused rather than warned about. A province is not always one
  connected blob - 8 of DaC's 200 and 10 of Reforged's 199 are not - so the
  whole colour is replaced and never bucket-filled. `_emptied` reads the pending
  record change because the two halves of this save disagree by design until
  both are written.
- `campmap.regions_rel` and `campmap.stale_rwm` - **before writing a region
  record, and before deleting a compiled map.** Which `descr_regions.txt` an
  edit belongs in is the CAMPAIGN's question, not the mod's: a campaign that
  ships its own copy is drawn and judged on it, so a write to the base file is a
  write to a file that campaign never reads. `plan_region` takes the map for
  exactly this reason and passing it nothing still means the base map, so no
  caller had to change. The compiled map beside the file that changed is always
  stale and is listed first, because the campaign list is built from the folders
  carrying a `descr_strat.txt` and a folder holding only map files is not in it.
  Reforged's Fellowship is the installed proof of both halves: its
  `descr_regions.txt` differs from the base in eleven records and its `map.rwm`
  is a different file 14 KB apart.
- `unittransfer/rebelpools.py` - **before adding anything that reads a province
  through a second file.** The reverse join is the whole module and it needs no
  layer, which is why the route asks for a map and never requires one.
  `BY_CATEGORY` is the rule that keeps three correct blocks off the orphan list
  on every mod, and `chance` is the number that decides whether an assignment
  does anything at all - it is in `descr_rebel_factions.txt` and the assignment
  is in `descr_regions.txt`, which is why the panel shows both at once. It is
  also where the ruling lives that a *wrong* assignment is not a findable one:
  nothing dangles on either installed mod, so there is no rule to write.
- `campmap.record_text` and `campmap.replace_record` - **before splicing a
  record back into a file.** A record's span runs to the line before the next
  record's header, so it owns the comments and the blank separator after it;
  hand those back or the file loses a line every save, and `plan_region`'s
  "nothing to change" - which is `replace_record`'s output against the file -
  starts lying. An all-blank block is the delete and takes the span with it.
- `campmap.RegionIndex.labels` and `CampaignMap.uncapped` - **before touching
  the label image, and before writing any check against an engine number on a
  map.** The labels are `bytes` at or under 256 colours and a 16-bit
  `array("H")` over it, so subscript them and never hand the buffer to Pillow -
  `mapquery._paint` and `regiondel._mask` are the two that map through a table
  instead, and they are the pattern. The 510-a-side cap and the 200-colour cap
  are both in the vanilla executable, so both are off on a mod marked M2EX;
  `uncapped` is the one place to ask, and `modflags.CAP_FINDINGS` is the record
  half of the same rule.
- `unittransfer/mapterrain.py` - **before anything needs a layer's colours as
  one byte a tile.** `Vocabulary.texture` is the one place the engine's four
  texture rules are applied; `_index` is the exact colour-to-index pass, in
  Pillow's C and 16x quicker than a dictionary pass, with the slow one kept
  beside it as the reference.
- `Colouring.payload`'s `bands` - **before working out anything per group.**
  Which group each province is in, `-1` for none, absent for anything that is
  not a province. The colour cannot answer it and reading it off the colour was
  a real bug: a presence map's "none" group is painted the same grey a province
  in no group is.
- `tests/test_mapquery.py` section 3b - **the pattern for anything the browser
  draws and Python exports.** Both passes, over one map, in node. It found two
  faults that had been in the tree since 16g, neither of which reading the code
  had found.
- `unittransfer/renames.py`'s `REGION_SITES` and `mentions` - **before anything
  has to follow a province name anywhere.** The site list is the measured set of
  files a province is named in and `regiondel` walks it rather than keeping a
  second one; `mentions` is the whole-mod scan that separates the scripts (which
  are listed and never written) from everything else. Both are the reason a
  delete and a rename cannot disagree about where a name lives.
- `unittransfer/campnew.py` - **before anything writes a folder the engine
  reads.** What a copy of a campaign gets wrong on its own is three things and
  they are all in one place: the compiled `map.rwm`, the `campaign <name>`
  header, and 18a's menu keys being built from the folder name.
- `unittransfer/climatenew.py` - **before adding anything to a file the engine
  indexes by position, and before believing a modding tutorial.** The twelve
  climates are a ceiling `descr_geography_new.txt` enforces by name, so a
  climate is a slot taken over and not a thirteenth entry; `VANILLA_ORDER` and
  `SPARE` are the measured list, and `GEOG_SETTINGS` is the three blocks in that
  file which are not climates. It is also where the rule lives that a declared
  list is never reordered, because the order IS the index.
- `unittransfer/mapsnap.py` - before writing any rule about where something may
  stand. The search is there; hand it the rule and put `near` on the finding.
- `unittransfer/stratobj.py` - one writer for every one-line thing on the map.
- `unittransfer/rawtext.py` - `rtOpen(rel, line)` is how any screen offers
  "open this file as text"; a parser that meets a line it does not model points
  there rather than growing a special case.
- `unittransfer/modelspot.py` - the same for `battle_models.modeldb`, which is too big
  for a text box: only the part around the spot. A reader that sets `at` on the error it
  raises gets the offer (`Mod._read_required`); `cause` is the number to mark.
- `unittransfer/icons.py`'s `fault` and `png_bytes(strict=)` - **before any
  screen shows a picture that might not be there.** Absent and unreadable are
  two answers now and collapsing them is what Phase 29 undid; absent stays
  blank and stays quiet, unreadable is a fault and only a caller that can say
  so asks for it.
- `cas.texture_path` - **before resolving any art path by name.** A mod's
  packer leaves the named `.tga` at zero bytes and the real DDS beside it as
  `<name>.tga.dds`, so "the file exists" is not "the file has a picture in
  it". 1,171 of the 1,174 zero-byte files on the installed mods are that.
- `rome.repath` - **before writing a file name into a Rome mod's text file.** Rome reads
  what a mod lacks from the game, but not a file named inside a text file: a model or sheet
  the mod ships is named `<mod>/data/models_unit/...`, one of the game's as the game names
  it. `world/maps/base` and `world/maps/campaign/<name>` do not fall back either, and
  without them no battle starts.
- `romeport.VERSION` and `romeback.VERSION` - **after changing what a port writes.** The
  small mod in the cache is named by a hash with that number in it; left as it was, a unit
  ported before the change is served as it was made then.
- `romeport._hold` and `romeback._grip` - **before trusting the viewer about a javelin or a
  shield.** The two games hold them otherwise and only a battle showed it. A sword, a spear
  and a bow are not turned.
- `romeport.dress` - **before giving a unit an animal.** A mount with no skin for a faction
  is not drawn and its riders sit in the air; nothing in the files calls that a fault.
- `cas.py`'s chunk 3 in a Rome soldier - **before writing one.** The skin two bones share at
  the shoulder is drawn only on a level the model list marks `model_flexi_m`. Without the
  mark there are holes in the shoulders.
- `rome.only_new` - **before showing a check on a Rome mod.** A finding the game's own files
  get as well is not said of the mod.
- `web/js/akcore.js` - **before changing how frames are filled in.** The page fills
  them in and sends every one (`edits.baked`), so there is no second copy of the
  arithmetic in Python to keep in step. On a key's own frame a kept foot is not
  solved for (`akPoseAt`): the key is the pose as it was left, and solving it again
  would undo a leg turned by hand. A clip opened and not touched has to pack back to
  what the pack plays; `tests/test_akbake.py` holds that.
- `buildings.py`, `images.py` - **before writing a building's picture.** A level has three per culture:
  small, `_constructed`, and the small one again in `buildings/construction/`, which the game reads from
  there only. `icon_stem(culture, level, "construction")` names it.
- `buildings.py` - **before changing the order or number of a line's levels.** Other lines count them: a
  level's `convert_to` in a line that converts into this one is a number from 0 (`_shift_convert_to`).
- `animview.py`, `v3anim.js` - **before playing anything on a strat `.cas`.** The model is full size and takes its entry's
  `scale`; a packed action already has its skeleton's in it, a loose one has none. `v3aGrow` is the one place that
  reckons with it, and `v3aSkinBind` takes the model's own bones over the skeleton's (2026-12-30).
- `animview.py` - **before reading or writing where a weapon's bone is.** What its action keys is not
  where the game puts it: `weapon_place` says where, and with `keep` what to key. Its turns are plain.
- `web/js/akcore.js` - **before looking for an action's own keys.** A file has a pose on every frame and says nothing of
  keys, so `akOwnFrames` works them out: the fewest frames the rest lie in a straight line between, but for .35 radians
  or 10 cm. They are of the action as it was opened (`AK.srcs[0]`), and `akOwnKeys` puts them on the clip's frames.
- `web/js/akcore.js` - **before reading `AK.pose` into a key.** The pose on the screen has the links and
  the hiding in it (rows `link:<bone>`, `hide:<bone>` of `clip.keys`), and a key must not: `akKeep` takes
  them out with `akUnlinked`. A pose without them is `akPoseAt(clip, f, null, true)`. Loop over `akRows`
  for every row there is, over `AK_ALL` for the body and the weapon alone.
- `web/js/akedit.js` - **before keeping something on `AK`.** What belongs to one skeleton's
  action (its clip, keys, name, Undo) goes into `akFresh`, or it is lost or shared when the
  rider and his mount change places (`akSide`). A handle's place is in the pose's own axes;
  `akDrawn` takes it to where the viewer draws it, which for a rider is where his mount carries him.
  The copied pose is the one thing kept past the action, in `AK_COPY` with its bones' names: read it through `akCopied`.
- `web/js/akswap.js` - **before touching the kit.** It is `v3.anim.kit`, the Animation panel's
  own, with its functions; in the keyframe editor `v3AnimPanel` repaints through `akSwapPaint`.
- `slotneeds.py` - **before adding or dropping a rule.** A rule a shipped skeleton breaks is a wrong
  rule until the gap is shown to be real: `tests/test_slotneeds.py` holds them against the packs. One
  battle got through is no proof that a slot may go: few men may have used it.
- `skeltables.py` - **before writing a skeleton whose slots you changed.** Behind its slots it stores
  its speeds, whether it shoots, and the tables of its attacks and defends, and the game fights by
  those: call `rebuild`, or an emptied blow closes the original game and a new one is never struck.
- `animmatch.carry` - **before changing a turn.** It works in the world, so that a bone only one
  skeleton has costs nothing; a pair is a bone's place on the body, never its index.
- `animslot.own_place` - **before carrying a bone's position keys to another skeleton.** They are
  offsets from the rest of the skeleton they came from, and many actions hold a bone off that rest
  all along: that part belongs to the old body, only what moves goes over.
- `animedit._baked` with `keep` - **before saving a weapon's action.** Its first bone is the hand
  it hangs on, with keys of its own: it is not named in the edit and must keep moving.
- `animloose.to_packed` - **before moving a man's hips sideways or ahead.** For every
  action but `default` the engine turns the hips' x and z into the unit's own travel,
  so a lunge moves the man on the field, and the place of the first frame is lost.
- `settlefaction._pick` - **before adding any `.worldpkgdesc`.** A faction with none of its own gets the first of its
  culture's, whoever that was made for, the game's before the mod's and each by path: a file that sorts early hands its
  town to every such faction. `plan` compares all of them before and after.
- `modeldb.pbr_beside` - **before copying, moving or clearing out a texture.** M2EX's `_pbr` files are named by no model;
  whatever handles a texture's file asks here for the two that go with it.
- A list to pick a unit from is **never cut short**: `unitpick.js` draws all of them, with `loading="lazy"` pictures.
