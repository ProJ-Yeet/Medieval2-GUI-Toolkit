# M2EX Total Mod (SS6.3) - comparison and staged plan

Reviewed 2026-12-23 for planning only. **Nothing is ported yet**, on the user's
word ("for now just document it and mark all the changes that we can do in
stages and dont directly go onto it"). The stages are Phases 132 to 141 in
`ROADMAP.md`; this file holds the evidence behind them.

## Source and permission

- Repository: https://github.com/bambaryla-mods/m2ex-total-mod, guides at
  https://bambaryla-mods.github.io/m2ex-total-mod/
- Reviewed `main` at `024a52d488921d3b7c7a00a35b1aa7654931d081` (2026-12-17).
- Its code and writing are MIT (`LICENSE`, copyright 2026 bambaryla-mods). Its
  `unit_viewer/` is a modified copy of this toolkit (v2.5.0) under GPLv3, and its
  `NOTICE` says so. The author, komandorbambaryla, also gave a plain yes on
  Discord on 2026-12-15 ("Do whatever you want my guy").
- What a port owes: the MIT notice kept with any copied file, a line in our
  `NOTICE` and in the credits. GPLv3 code taken back from `unit_viewer/` stays
  GPLv3, as ours is.
- **Code only.** The MIT licence covers his code. Unit names, rosters, map specs
  and art in the repository come from Medieval II and other mods and belong to
  their authors, so no data file is copied, only code and general rules.

## What he changed in our code

He took v2.5.0, removed 106 files or folders of `unittransfer/` and the whole
page, and changed **one** file that stayed: `gamepack.py`, `extract()`.
Everything else is new code beside ours (`unitlib/`, `viewer_web/`,
`viewer.py`, `gather.py`: about 5,000 lines without the tests).

### Two bugs in ours that the comparison found

| Bug | Evidence | State on master |
|---|---|---|
| **Two requests unpacking the same packed file at once fail.** `gamepack.extract` names its temporary file by process id only, and `ThreadingHTTPServer` answers each request on its own thread. | Reproduced: 12 threads after one uncached file, 30 rounds, 294 of 360 calls raised `PermissionError`. That is the worst case, all at the same instant. In use it would show as a picture or texture missing until a reload. His fix is a lock, a temporary name per thread, and a finished file counted as success. | still there |
| **A mixed-model unit (M2EX's `soldiers { }` block) reads as having no models.** | `edu.parse_text` on such a unit gives an empty `soldier_model` and `model_names() == []`; the text itself round-trips. The model cleaner builds its unused list from those names, so models only such a unit wears look unused to it unless another file names them. | still there |

## Side by side

### The unit viewer

| His feature | Where | Ours | Verdict |
|---|---|---|---|
| Every armour level's model in one view, captioned L0, L1, one action playing on all of them; every officer the same way | `model3d.js`, `app.js` `showModelGroups`, `captions` | The Unit Editor steps through levels one at a time; the gallery has still tiles; the viewer sets *mods* side by side, not levels | **Port** (133) |
| Units with the same visible mesh merged into one row, across mods, by a hash of the LOD0 mesh | `index.py` `_mesh_key`, `app.js` `mergeRows` | Identical textures and modeldb twins only, inside one mod | **Port** (134) |
| "Same body, other weapons": models sharing the vertices that sample the body sheet | `_session_tools/model_twins.py` | Nothing | **Port** (134) |
| A soldier model shared by 10 or more units treated as a stand-in, the entry named after the unit shown instead | `index.py` `PLACEHOLDER_SHARE` | Nothing | Port with 134, as a label, never as a write |
| Marks: to delete, same as the previous level, remove this model, comment; applied later in one go | `marks.py`, `samefix.py`, `yeet.py` | Each edit is made where it is; no notes on a unit | **Port the idea** (135), through our own delete, change records and Undo |
| The skeleton check before a soldier line follows a new model (missile unit needs a missile skeleton, a sidearm needs a second one, riders stay riders) | `samefix.py` `_fits` | We know the rule, but no edit checks it | **Port** (135), useful in the Unit Editor too |
| Unit library: only what units need from a mod, copied, checked twice, swapped in whole; the mod can then be deleted | `plan.py`, `gather.py`, `audit.py` | *Thin mod* and faction zips do other jobs | **Port** (136) |
| A modeldb with one broken entry still opens, that entry skipped | `modeldb_lenient.py` | The reader stops and offers a repair, right for editing | Port for read-only views (132) |
| Tags: armour, helmet, class, training, homeland, species, nation, with guesses from the same body and the armour ladder | `tags.py`, `tag_prefill.py` | Unit Sheets' classifications | Port onto the sheets (137) |
| Stat tables with a live preview, conflict checks, save history | `stattables.py`, `stattables.js` | Unit Sheets and the Designer | Merge into them (137) |
| Tiers, schools, subregions | `ss63meta.py` | - | Skip: SS6.3 only |
| His own page, launcher and card finder | `viewer_web/` | We have these | Skip |

### The Python tools (697 entries, most of them one-off jobs for SS6.3)

| His tool | Ours | Verdict |
|---|---|---|
| `stat_generator/`: stats as a sum of table rows chosen by tags, anchored on vanilla units, with a reason per number, men per unit, prices fitted on vanilla, undo back to the first values, outlier report | The Designer computes from equipment choices; bulk stats edits numbers | **Port** as a second rule set (137) |
| `build_gunmen.py`, `register_gunmen.py`: a gun moved from one model to another, its art packed into free texels, weapon groups rewired, with a sidearm | Armory kitbashes parts by hand and bakes one atlas | **Port** (138) as a weapon swap |
| `unit_cards/find_doubles.py`: units whose card is pixel-identical to another's | Missing cards are warned about, doubled ones are not | **Port** (132), a small Health rule |
| `snd_fix.py`, `sound_lists.py`: new gun, siege and elephant units added to the `unit` lists of `descr_sounds_weapons.txt`, without which they fire silently | Only the unused-unit check reads that file | **Port** (132): check it, and carry it in Unit Transfer |
| `map/fix_mountain_splits.py`: land a province's settlement cannot walk to | No reach check | **Port** (139) |
| `map/carve_regions.py`, `add_regions.py`: a province grown out of its neighbours to a fair size, port included | New province paints by hand; delete gives land back | **Port** (139) |
| `map/smooth_coast.py`: a blocky coast redrawn at height resolution, settlements, ports and armies kept | Nothing | **Port** (139) |
| `gen_merc_pools.py`: a pool split into one per province with the stock shared out | The pool editor, by hand | **Port** (139) |
| `settlement_presets.py`: starting buildings for a settlement of a given size, checked against the EDB | Placing towns gives a village | Port with 139 |
| `map/rescale2x.py`, `validate_map.py`, `make_radar.py`, `terrain_paint.py`, `landbridge.py` | Map resize, the validator, the radar maker, the brush | Have it |
| `flags`, `banners`, `card_weapon_icons.py`, `esrgan_texture.py` | Banner maker, card maker and its presets; upscaling needs an outside program | Skip, but a weapon badge is a possible card maker overlay |
| `anim_merge*.py`, `animdb.py`, `mdb.py`, `m2mesh.py`, `texio.py`, `check_*`, `log_*` | Our animation packs, modeldb, mesh, texture, Health and game log readers | Have it |
| `settlement_stretch/`: towns, castles and forts up to 1.6 times wider for large units | Nothing opens the compiled battle settlements | **Later** (141), see its risks |

### The M2EX plugin

Its scripts run in the game, so they would be add-ons on the Scripts screen,
beside *Recruitment Order*. All need M2EX. Most of the plugin is SS6.3's own
story (schools, Sejm, knightly orders, legions, letters) and is skipped.

| Script | What it does | Verdict |
|---|---|---|
| `army_sort/` | Sorts an army by role, then name, when it is selected; made to stand alone, with a tool that classes the mod's units | **First** (140a) |
| Upcoming events | Clicking the date lists the next scheduled events | 140b |
| Recruitment filter | Filters the list, and pages past the 33 cards the panel shows | 140c |
| Recruiting for forts | A fort's train button opens the nearest town's recruitment | 140d |
| Unit upgrades | A paid upgrade to the next unit of a chain, experience kept | 140e |
| Map tint, strategy map panel | Provinces coloured on the campaign map | 140f, the largest (7,241 lines) |

## Engine rules he documents

From his guides and notes. None was tried in the game by us, so each is checked
against a real mod before it becomes a rule.

| Rule | For us |
|---|---|
| A unit that can be hired as a mercenary needs a `merc` texture row on every model, or the game stops | Health rule (132). Transfer already writes the row |
| A `soldiers { }` unit cannot have `officer` lines: the game stops at startup | Health rule (132) |
| The models of a `soldiers { }` block must share the skeleton it names | Health rule (132) |
| Saves store an ancillary by its place in the file, so a new one goes last | Check where our editor puts a new one (132) |
| A mount shows only for factions with a texture row | Have it since v2.5.6 |
| The recruitment panel shows 33 cards at most | A note where a settlement offers more (132) |
| Recruitment conditions are read at the turn, not when the panel opens | For the script help |
| Never add or remove a mesh group; hide one as a single flat triangle | For 138 |

## Decisions the user still has to make

1. **Stats from tags (137):** a second rule set inside the Designer, or a screen
   of its own. Recommended: inside the Designer and Unit Sheets, so there is one
   place that writes stats.
2. **The unit library (136):** where it lives and how big it may grow. It should
   never delete a mod by itself.
3. **Settlement stretch (141):** whether to take it on at all. It is new
   (2026-12-17), its author tried it only on SS6.3 in custom battles, and how
   its file format knowledge was obtained has to be settled first.
