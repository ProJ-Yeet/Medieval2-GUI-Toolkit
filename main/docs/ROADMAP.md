# Medieval 2 GUI Toolkit - Roadmap (present and future)

**This file is what is left to do.** Everything already built has been moved to
[ROADMAP_ARCHIVE.md](ROADMAP_ARCHIVE.md), verbatim, so a session no longer
reads 3,000 lines of finished work to find the next step. What stays here is
what a session still has to act on: the locked decisions, the phase index, the
map-format reference the map modules are built on, and the schedule of what is
left. **When a phase finishes, its write-up goes to the archive and its row here
moves up into the phase index, in the same commit** - the rule in *The four documents*
below, restored on 2026-09-23 after this file had grown back to 5,000 lines.

**Where to look**

| You want | Read |
|---|---|
| the next thing to do | this file, the **schedule** below, then `STATE.md` |
| what shipped and why a rule is a rule | `ROADMAP_ARCHIVE.md` |
| what the last few sessions did | `STATE_ARCHIVE.md` |
| the reasoning behind a backlog item | `docs/upstream/REFERENCE_GAPS.md` |
| the strict release rules | `RELEASE.md` |

**Reference tool:** [Mylae's M2TW Editor](https://github.com/Machiavello-1441/m2tw-editor)
(React/Base44, ~59.6k LOC, works directly on `main`, no releases - used with the
author's permission). We port **behaviour and format knowledge**, never JSX.

**Ground truth when a format is unclear:** the TWCenter tutorial archive in
`Reference/TWCenter/` (indexed in Phase 1), then the Blender M2TW addon in
`Reference/Medieval-2-Toolkit/` for 3D formats.

Since 2026-10-06 a phase is one major feature, built start to finish (see the
schedule); its lettered pieces are commits, not stopping points. A session doing roadmap work
**must** end by updating `STATE.md` (contract at the bottom of this file),
running the test suite, and running `graphify update .`.

---

## Locked decisions

- **One engine.** `unittransfer/` (Python) is the sole owner of parsing and
  disk I/O. No second parser for the same format anywhere, ever.
- **Vanilla UI only.** Reference modules are rewritten in our stack (plain JS
  served by the Python server, zero build step). No React, no npm.
- **Code View everywhere, built once.** A shared two-pane widget (GUI ⇄ raw
  code, hover-highlight, two-way live edits, server-side parsing with a
  field→line span map). Built in Phase 4, adopted by every editor after it.
- **No AI / autogenerate features. Hard no.** Excludes porting their
  `LuaAiAssistant`, `ScriptAIAssistant` and symbol generator. **Amended
  2026-09-03:** the OSM / Köppen / land-cover fetchers were swept in here by the
  same rule and are now *deferred, not excluded* - they land in Phases 25 and 27
  (see below), opt-in and off by default, because a map editor is the one module
  where a real-world backdrop is worth the network call. The three AI assistants
  above stay a permanent no.
- **V3 is the Campaign Map Editor** (Phase 16, sessions 16a-16k). It goes as
  deep as the reference tools do - map layers, regions, painting, validation,
  and the whole `descr_strat.txt` campaign database including characters,
  family trees, diplomacy and faction creation.
- **Pillow only, for the map too.** Measured on DaC's real map: all ten TGA
  layers decode in under 100 ms, the unique-colour census is 6 ms, the region
  label image 5 ms. The reference tool's lag is repeated work, not a slow
  language, so no numpy and no C extension - see the campaign map
  reference below.
- **A rule with no evidence reports nothing.** A check that needs a vocabulary
  asks for that file first and, when it is not on disk, names the file that
  would let it run. It never reads "no climate is declared" as "every climate
  colour is undeclared". Graduated out of `STATE.md` 2026-09-05; measured in
  16f, and it is why the stock game's packed `data/` does not produce 11 faults
  and 55,755 bad tiles against a map that ships with the game and works.
- **A baseline shows and stops blocking; it never hides.** A mod is somebody
  else's work with somebody else's bugs in it - vanilla's own map has 63
  findings - so an inherited fault stays visible and counted but does not refuse
  a save. A tool that blocks on 40 of them is one nobody uses twice; a tool that
  hides them is one nobody believes. Graduated 2026-09-05.
- **Localised names first** everywhere in the UI, code name in brackets -
  `Town Hall (core_building)`.
- **Self-hosted local app.** Never a hosted browser app; file access stays
  server-side with backup/undo on every write.
- **Don't vendor their `dist/`** or any bulk assets from the reference repo.
- **Versioning:** **2.0.0 shipped at the end of Phase 14** (2026-08-19), with
  every V2 editor module complete. Release titles are "M2 GUI-Kit
  VX.Y.Z - …".
  *This supersedes the original rule, which was "stay on 1.x until the Campaign
  Map Editor lands".* The reason it changed: 1.9.9 shipped a unit-transfer tool,
  and what is in 2.0.0 is a different program - a rebrand, six new editor
  modules, a shared Code View, and a whole polish pass over them. Holding the
  major number back for one unbuilt feature would have meant shipping all of
  that as a point release. **The Campaign Map Editor is now 3.0.0** (Phase 16).

---

## Phase index

Every phase in this table is finished. The write-up for each one is in
`ROADMAP_ARCHIVE.md` under the same heading; the table is here so the numbers in
commit messages, `docs/upstream/PORT_MANIFEST.json` and `STATE.md` still resolve.
A phase from the schedule further down moves up into this table when it
finishes; the schedule holds only what is left.

| # | Phase | Shipped in |
|---|---|---|
| 0-3 | V2 kickoff, TWCenter index, upstream tracking, UI split | 2.0.0 |
| 4-5 | Code View widget + line-map API; Home module | 2.0.0 |
| 6-9 | Strings editor; trigger/condition core; Traits; Ancillaries | 2.0.0 |
| 10-12 | Minor Files; Factions editor; EDB upgrades | 2.0.0 |
| 13 | EDU + Sounds audit | 2.0.0 |
| 14a-14i | Bug-fix and polish pass | 2.0.0 |
| 14j | Replace any picture | 2.0.1 |
| 15-15d | 3D model viewer: decoder, viewer, addon audit | 2.1.0 |
| 15e-15f | Port between mods, M2EX flag, docked viewer; two cleaners | 2.1.2, 2.1.3 |
| 15g-15h | Add a faction (twelve files); recruitment on the unit; UV mode | 2.1.8, 2.1.9 |
| 15i-15j | Model beside a transfer; resizable panels; no em dashes | 2.1.10, 2.1.11 |
| 16a-16k | **Campaign Map Editor** - read, render, paint, validate, query, write, preview | 3.0.0 (uncut) |
| 17a-17i | Campaign map correction pass - Home's card, the hover trail, the marker click, the markers layer, the tooltip, one faction screen, the prose and the credits | 3.0.0 (uncut) |
| 18a | Four files nobody could edit - guilds, campaign descriptions, faction movies, the region's mercenary pool | 3.1.0 (uncut) |
| 18b | Events and disasters - `descr_events.txt`, `descr_disasters.txt`, and their positions on the marker layer | 3.1.0 (uncut) |
| 19a | The keys a new record needs - the province and settlement names, and the pool a character's name comes out of | 3.1.0 (uncut) |
| 19b | Rename, and follow it - a province, a settlement and a faction slot, position-aware over twenty-four files | 3.1.0 (uncut) |
| 20a | Three layers read properly - the river overlay, the heights as transparency, and a number key per layer | 3.1.0 (uncut) |
| 20b | Getting to the thing you want - the campaign browser and the three campaigns nothing offered, the find box, named view presets | 3.1.0 (uncut) |
| 20c | Labels, and picking a tile - settlement names placed so none covers another, and one pin that writes a clicked tile into any coordinate field | 3.1.0 (uncut) |
| B1 | A new province reaches every campaign that reads the map - a settlement, a music type, the lookup pair, a campaign's own record file and compiled map; the creator is a picker and the shown names are required | 3.1.0 (uncut) |
| 21 | Two screens over data we hold - is this faction complete, with each gap copied from a template, and a raw text editor for any file the toolkit reads | 3.1.0 (uncut) |
| 22a | Forts and watchtowers - placed on a clicked tile, dragged, changed and deleted, one line each, filed under the province they stand in | 3.2.0 (uncut) |
| 22b | Resources through the same writer, the nearest tile that would do for every placement rule, the Localize ring, and 17d's drag made to drop | 3.2.0 (uncut) |
| 22c | A campaign that ships its own map files is drawn, probed, checked and fixed on them, and the brush is refused where it would paint a map nobody can see | 3.2.0 (uncut) |
| 23a-24 | The map in the game's own ground textures, winter and the tint; delete a province, make a campaign | 3.2.0 / v2.3.0 |
| 28-31, 33-36 | The map screen's menu and toolbar; missing textures; river rules; three map wins; add a climate; rebels in place; a region's colour | uncut, beta |
| 29 + B4 | The strat model viewer | v2.3.2 |
| 32a-32c | The mercenary pools: one parser, both directions, six rules and a repair | uncut, beta |
| 37-43 | The spawn export and FE zoom; campaign constants; the engine ceilings; the new province the engine cannot read; merge a name pool; a clone's missing art; playable and unlockable | uncut |
| 44-49 | The EDB tree checked; hidden resources; the Cultures screen; the sound scripts; two strings rows; the strips and one place for models | v2.3.5 onward |
| 50-53 | The map's defaults; the EDB editor's order and insert; change sets recorded and switched | uncut |
| 54 | Health - one door to every check (M17) | v2.3.7 |
| 55 | A battle model that moves (M16, playback) | uncut |
| M18 | The map in 3D | beta |
| 56-60, 62-69, 74-76 | Several factions and the faction zip; the animation editor and converter; will this mod launch; settlement mechanics; add a religion; one file in or out; the minor files (populace and off-map models, animals, standards, advice, battle banners, hero abilities, area effects, walls, agents and generals); a settlement model imported; the `.cas` view placed by its skeleton; a building tree from another mod; and 71's `data/` zip loaded back | v2.3.9 at the latest |
| 61, 70-73 | Delete, create and copy a settlement; every tile as text; a campaign as a zip; a horde start; a campaign from another mod | beta 2026-09-25 at the latest |
| 25-27 | The OSM backdrop and coastline; map resize and a map from scratch; the layer generators | beta 2026-09-25 |
| 77-81 | The packs read; the 687 slots named; transfer held against the destination's pack; every packed animation in the Models viewer, with its weapons, its mount, `.cas` models and another mod's side by side; a port appended to a pack and taken back | v2.4.0 |
| 83 | Unit Transfer brings a unit's missing animations into the destination's packs | v2.4.0 |
| 84 | A ported unit kept rebuildable: a loose `.cas` for each animation, its cues, and a `descr_skeleton.txt` block | v2.4.0 |
| 85 | Pack housekeeping: what a mod's packs hold that nothing plays, and a compacted pack with Undo | v2.4.0 |
| 82 | In-game proof: an appended pack loads, the two counts must agree, the first duplicate plays, a loose file does not override the pack | - (answers) |
| 86 | Animations on their own: an edit saved into the pack, another mod's animation in one slot, a skeleton ported alone | v2.4.0 |
| 87 | The real world, whole: Mylae's New Map Editor, 87a-87h | beta 2026-09-26 |
| 89 | Four reports from users: the resource list open on M2EX, a new resource, a watchtower's line of sight, the real-world map | v2.4.1 (a, b); beta 2026-09-30 (c, d) |
| 90 | A layout that fits the window at every interface size | v2.4.1 |
| 91 | A cloned faction's missing faction button, shield and three campaign files | v2.4.1 |
| 92 | Four things another import tool does that Unit Transfer does not | v2.4.1 |
| 93 | Two reports on getting around | v2.4.1 |
| 94 | A recruitment screen that lags, and its turns | v2.4.1 |
| 95 | The Models Editor rebuilt around Armory Studio 3D, 95a-95m | v2.4.6 (a-d); beta 2026-10-15 (e-m) |
| 98 | Six reports: the Spanish wording, Ko-fi, the Strat map panel, building art, texture paths, vanilla out of the packs | v2.4.6 |
| 99 | Armory Studio after its first use, 99a-99o | beta 2026-10-15 |
| 100 | Armory Studio's second round, and faction cards in the Unit Editor, 100a-100n | uncut |
| 102-108 | The guided unit designer: source audit, calculator, designer, portable projects, Apply to a unit, mercenary pools, checks and docs | uncut (beta) |
| 109-116 | Unit sheets: classifications, editable views, mass edits, EDB balancing, CSV/XLSX, recruitment editing and real-data checks | uncut |
| 117 | Verified automatic GitHub release checks, downloads and deferred portable updates | uncut |
| 96 | Major III: five suggestions from the user, 96a-96f (the script builder, Health, a faction's art and banners, the thin mod, a whole faction from another mod) | v2.4.9 to v2.4.11 |
| 97 | Major II: the map viewer, 2D and 3D, with 96b-96d and 96e4 | v2.4.10 |
| 99p | SimpleBake's two ideas for the packer | v2.4.9 |
| 120-127 | Major VI: Lua scripts over the toolkit's data, from a command line and the Scripts screen's Lua tab | uncut (beta) |
| 118 | Armory Studio: pre-render lighting, a lit colour texture per PBR colour texture | uncut |
| 119 | Keyforce Tools (the user's Blender add-on) ported: its Cycles bake of a TpacTool export, run from the toolkit in a hidden Blender | done 2026-11-14, in v2.4.14 (119a-d) |
| 129 | Card maker presets per skeleton, faction and culture, made for many units at once, and a gallery of the cards | 129a-d built 2026-11-27, uncut |
| 130 | The user's eleven-item list: file buttons, faction names, big cards, card from the editor, voices heard, the panel width, normals, identical textures and folders, shoulders, rotation rings, the texture converter | built 2026-11-29 to 30, uncut |
| 131 | The designer against the original MUG Unit Builder v1.5 / Combat Reforged: what it lacks, 131a-131l | built 2026-12-02, uncut |
| 132 | Fixes and checks from the M2EX Total Mod comparison | uncut |
| 133 | Every armour level, or officer, side by side | uncut |
| 134 | Units that look the same | uncut |
| 135 | Marks on units, applied together | uncut |
| 136 | The unit library | uncut |
| 137 | Stats from tags | uncut |
| Rome 1 | Rome: Total War's own files read: models, archives, model lists, animations and skeletons | uncut |
| Rome 2 | Rome: Total War in the mod list: its units, cards and names, its models drawn and moving | uncut |
| Rome 3 | A Rome unit into a Medieval II mod, through Unit Transfer | uncut |
| Rome 4 | A mod of Rome's made, edited and undone; units transferred between Rome's mods | uncut |
| Rome 5 | A Medieval II unit into a Rome mod | uncut |
| Rome 6 | Mounts, elephants and siege engines both ways; chariots and animals inside Rome, refused by name across | uncut |
| Rome 7 | A man's own animations into the other game's packs | uncut |
| Rome 8 | The campaign screens on Rome | uncut |

Nothing below Phase 16 gates anything still to be built - the dependency rules
that mattered while V2 was being built are recorded in the archive. What *does*
gate later work is stated where it applies: 17d's markers layer is what 18b (done),
20c (done) and part of 22 build on, and Phase 22 gates the orphan-handling half of 24.

`unittransfer/flatrecord.py` (extracted in Phase 11) is the shared engine for
every file that is a run of `<head> <name>` records with `keyword value` lines -
rebel factions, resources and factions today. Check for it before writing a
parser: Phase 11 needed none at all.

---

## Campaign map reference (living - read before touching a map module)

Phase 16 built the campaign map editor across eleven sessions, 16a to 16k, and
they are all done; the write-ups are in `ROADMAP_ARCHIVE.md`. **This section is
not history.** It is the reference every map module was built on and is still
built on: which of the four tools is the arbiter for what, why this is Pillow
and not C++, the format knowledge that was banked before a line was written,
and which module owns which file. A session changing `campmap.py`, `maptga.py`,
`campaint.py`, `mapcheck.py`, `mapquery.py`, `stratedit.py`, `stratchar.py`,
`stratcamp.py`, `winconds.py` or `cas.py` reads this first.

### The four references, and what each one is for

`Reference/Map/` holds three of them; the fourth is mirrored in this repo at
`refs/upstream/editor/main` and tracked by `dev/reference/upstream_sync.py`.

- **`Reference/Map/Demir.html`** ("StratMap Forge v0.4", 350 KB, one `<script>`)
  - the deepest **validation rule set** in the folder and the only **campaign
  database editor**. Its rules are the most valuable artifact in it. It is also
  the one that lags; the anatomy is below.
- **Mylae's `src/components/map/`** - the **paint tool**: layer picker,
  pencil/bucket/pipette, per-layer colour presets (`paintPresets.jsx`), the
  three-step new-region wizard, and the one performance fix he already found
  (debounced bitmap rebuild, per-layer async `toBlob` encode).
- **`Reference/Map/TWMapReader_source/`** (Java, ~25k lines) - the
  **reverse-engineered engine behaviour** nobody else has: region ID derivation,
  port ownership, the three coordinate systems, adjacency across land bridges
  and river crossings.
- **`Reference/Map/Geomod_Tool_and_Manual/`** plus
  `Reference/TWCenter/Creating a World – Basic mapping from scratch` - the
  **format arbiter**: layer sizes, the full colour tables, the river rules, the
  200-region cap and the crash list.

### Why this is Python and not C++

Measured with Pillow against DaC's real map (`map_regions.tga` 510x487, the
2x+1 layers 1021x975):

| operation | time |
|---|---|
| decode one RLE 32-bit `map_heights.tga` | 13 ms |
| decode all ten layers | 117 ms |
| unique region colours (`Image.getcolors`) | 202 colours, 13 ms |
| region-id label image, exact | 61 ms |
| per-region count, bbox and centroid, one pass | 180 ms |
| sea mask (`ImageChops`, in C) | ~5 ms |
| centre-sample a 2W+1 layer (`Image.transform`, affine) | 3 ms |
| `map_regions.tga` to PNG for the browser | 74 ms, 22 KB |
| worst case: exact per-pixel scan in pure Python | 106 ms |

**Two of those numbers were wrong when this phase was scoped, and 16a corrected
them by measuring.** `Image.quantize` with a fixed palette builds a label image
in 3 ms and is *approximate*: its nearest-colour matching put 1,320 of DaC's
248,370 pixels on the wrong region even with every colour in the image present
in the palette exactly. An index that is 99.5% right is not an index, so the
label image is an exact dictionary pass over the raw bytes at 61 ms. The whole
read of DaC's map, index included, is about 450 ms, once, at load.

`descr_terrain.txt` caps width and height at 510, so the largest layer any mod
can have is about a megapixel. **The reference tool does not lag because the
work is large - it lags because it repeats it.** In `Demir.html`: `paintAt`
(1224) nulls the layer canvas, so the next `render()` allocates a fresh
`<canvas>` and `putImageData`s the *whole* image, and `paintLine` (1723) calls
it per Bresenham pixel, so one 40 px drag is 40 full-image uploads inside a
single input event. The water brush (1235) invalidates the terrain composite,
which then rebuilds over ~820k pixels calling `sampleMapLayer` seven times per
pixel, each call allocating a three-element array and a `join(',')` string for a
Map lookup - about **5.7 M array and 1.6 M string allocations per painted
pixel**. `validate()` (1403) runs after every edit and is O(descr_strat lines x
army objects), 30 to 180 million iterations on a real mod. `commitStratLines`
re-parses the entire file after every edit, eight to ten times to save one
faction detail. Colour keys are template-literal strings allocated per pixel in
three separate builders.

None of that is a language problem. **Decision: Pillow only** - no numpy, no C
extension - which keeps the vanilla-UI, zero-build-step, one-dependency rule,
the small release zip (50-55 MB then, about 22 MB since 98f) and the disk
headroom on `D:`. Speed comes from four
architectural rules instead:

1. **A label image, built once.** Borders, selection masks, thematic recolour,
   hit tests, unknown-colour audits and per-region counts all read a
   `region_id` byte array, never RGB triples. Packed integer keys
   (`r<<16|g<<8|b`), never strings.
2. **Dirty rectangles.** An edit touches at most `brush^2` pixels; only that
   sub-rect is re-encoded and re-sent.
3. **Parse once, splice after.** The line-index-preserving edit model is the one
   thing Demir gets right - it keeps comments, tabs and unknown directives
   intact. Keep it, add a block interval index, never re-parse the world.
4. **Nothing O(pixels) on the interaction path.** Validation, adjacency and
   region IDs run on demand, never per stroke.

### Format knowledge banked before a line is written

Every item below is either measured on DaC or sourced to the arbiter, and each
one is a rule at least one reference tool gets wrong.

- **DaC's `descr_regions.txt` uses a `legion:` line**, making the record ten
  lines, not nine. Mylae's parser hard-codes RGB at offset 4 and its resync
  guard then skips **every DaC region** silently. Demir and TWMapReader both
  handle it.
- **A wasteland short form** exists (three lines, no settlement), and a
  wasteland province must be the **last entry in the file**.
- **The two bare numbers are triumph value then base farming level.** Confirmed
  twice over: the 2026-08-20 sync measured vanilla's 112 regions, and Geomod's
  manual says "Victory ... leave it at 5, other numbers may cause a crash" and
  "Agriculture ... 4 is approximately average, 6-7 highly fertile".
- **Religion percentages must sum to 100** or the game crashes.
- **A tile is sea iff its `map_heights.tga` pixel is not greyscale, or is pure
  black**, not from ground types. River crossings are force-excluded from the
  test. Measured at tile centres on DaC, where the rule is actually applied:
  74,317 tiles come out sea and 74,247 of those are also sea by ground type, so
  the two agree to 99.9%; the 70 that disagree are the underwater-land tiles the
  region-id scan has to skip. (An earlier note here said 165 of DaC's 420 height
  colours are `(0,0,B)` blues. 165 of them are non-greyscale; only 19 are blue,
  and the rest are near-greys like `(65,64,63)` living between the tile centres.)
- **The 2x+1 layers sample the block centre**: tile `(tx,ty)` reads pixel
  `(2*tx+1, 2*ty+1)`. Corner sampling is wrong.
- **Layer sizes**: `map_regions`, `map_features`, `map_trade_routes` at `W x H`;
  `map_roughness` at `2W x 2H`; `map_heights`, `map_fog`, `map_ground_types`,
  `map_climates` at `2W+1 x 2H+1`; `water_surface` nominally 256x256, but DaC
  ships 1021x975, so that one is advisory.
- **Three coordinate systems**: image (y down), game/`descr_strat` (y up,
  `game_y = H - 1 - image_y`), and double-size. Every accessor names which.
- **The TGA descriptor byte matters.** TWMapReader's `Utils.writeTGA` carries a
  field note that M2TW *crashed* on descriptor `0x18` and `0x20`, and that
  `0x08` is what works; every real DaC layer is `0x08` or `0x00`. Demir's writer
  flattens everything to uncompressed 24-bit `0x00`. Ours preserves type, depth,
  origin, any ID field and any 26-byte v2.0 footer, and all ten of DaC's layers
  re-encode **byte for byte identically** through it, RLE included. One trap
  found in 16a: `water_surface.tga` carries a 495-byte v2.0 extension area whose
  position is an *absolute file offset* stored in the footer, so a layer that
  re-encodes to a different length has to have that offset moved or the file is
  quietly broken.
- **200 regions maximum, sea colours included.** DaC has 202 unique colours in
  `map_regions.tga`, two of them the black/white markers - it is on the cap.
- **Rivers**: no diagonal connections, no rejoins, extend two pixels past the
  coastline, white pixel at the source, `0,255,255` for a ford.
- **A settlement or port pixel may not touch another region's pixel**, not even
  at a corner, and must not sit on a river/ford/source/volcano feature pixel
  (back-to-menu crash) or on impassable ground.
- **Port ownership** is decided by the four cardinal neighbours: a direction is
  a "dock" if it is sea and the opposite neighbour is on-map and not sea. Three
  docks picks the middle, two picks the most northerly, one picks itself, zero
  or four is undeterminable.
- **Region IDs** are the order of first appearance scanning row-major over
  `map_regions.tga`, skipping settlement and port pixels, and skipping tiles
  that `map_regions` calls land but `map_heights` calls sea.
- DaC's `map_features.tga` holds one stray `(1,1,1)` pixel - a live test case.

### Module layout

**Not `unittransfer/stratmap.py`.** That name is taken by the
`descr_model_strat.txt` cleaner (1046 lines, a different concern); the earlier
draft of this phase pointed 16a at it by mistake, and 16a corrects the line.

| module | owns |
|---|---|
| `unittransfer/campmap.py` | `descr_terrain.txt`, the ten TGA layers, `descr_regions.txt`, the region index, the coordinate transforms |
| `unittransfer/maptga.py` | TGA read/write preserving type, depth, origin and footer (Pillow decodes; the header is ours) |
| `unittransfer/mapvocab.py` | ground/climate/feature/height colour tables with localised names, in `edbvocab.py`'s shape - **and `RIVER_CODES`**, which `mapcheck`'s river rules and the map screen's river overlay both read (20a) |
| `unittransfer/campstrat.py` | `descr_strat.txt` as a line-preserving block model with an interval index |
| `unittransfer/campaint.py` | strokes, the undo stack, the palettes and the paint save (16e) |
| `unittransfer/mapcheck.py` | the 35 rules, the baseline and the four auto-fixes (16f, 31) |
| `web/js/mapcheck.js` | the validator panel, its filters and jump-to-pixel (16f) |
| `unittransfer/mapquery.py` | the fact table, the 24 filters, the themes, Geomod's information maps and the TGA export (16g) |
| `web/js/mapquery.js` | the query panel, the legends and the recolour of the region layer (16g) |
| `unittransfer/stratedit.py` | the settlement block written back: its fields, its buildings, the move between faction blocks (16h) |
| `web/js/stratedit.js` | the settlement panel, its building rows and the live plan under them (16h) |
| `unittransfer/stratchar.py` | the character block written back: the line, the traits, the army, the family rules, the move between factions (16i) |
| `web/js/stratchar.js` | the people panel, its trait and regiment rows and the family tab (16i) |
| `web/js/campmap.js` | viewer, layers, legend, inspector (16c, 16d) |
| `cmapMask` / `cmapModeKey` | the one pixel pass: the hide set, the river whitelist, the height ramp. Anything that changes what a layer looks like without changing where it is drawn goes here, and the composite's cache key reads `cmapModeKey` (16d, 20a) |
| `campmap.HOTKEYS` | which number key ticks which layer, sent out with the manifest so the panel and the handler cannot drift (20a) |
| `campmap.view` / `layer_png` | the manifest and the PNG the browser is served (16c) |
| `campmap.layer_legend` / `probe_pixel` | what a colour means, and what one tile is (16d) |
| `campmap.render_block` / `plan_region` | one region's record, spliced and saved (16d) |
| `web/js/campaint.js` | the paint tool and its undo |
| `unittransfer/stratcamp.py` | the campaign header, the three rosters, the diplomacy section, a faction's scalars, and creating or deleting a faction entry (16j-1, 16j-2) |
| `web/js/stratcamp.js` | the campaign settings tabs, the diplomacy matrix and the win conditions (16j) |
| `unittransfer/winconds.py` | `descr_win_conditions.txt` as lines plus an index over them (16j-2) |
| `unittransfer/cas.py` | the `.cas` chunk list: meshes, materials, the node table and the skeleton, handed to Phase 15's viewer as a `MeshFile` (16k) |
| `web/js/stratview.js` | the strat-model picker beside the map (16k) |
| `web/js/campmark.js` | the markers layer: everything with a coordinate, drawn and grouped per tile (17d, extended by 18b) |
| `unittransfer/campfiles.py` | the campaign folder's small files: menu text, faction movies, the region's mercenary pool (18a) |
| `unittransfer/campevents.py` | `descr_events.txt` and `descr_disasters.txt`, both spliced, and the positions the marker layer draws (18b) |
| `web/js/campevents.js` | the events and disasters panel, and `＋ from the picked tile` (18b) |
| `campstrat.campaign_paths` / `campaign_rel` | every campaign the mod ships at any depth, and the one conversion from a campaign name to a path under `world/maps/campaign` - every module that builds one goes through it (20b) |
| `campfiles.browse` | D14's payload: each campaign's dates, rosters, contents, which of the folder's files it has and whether it ships map layers of its own (20b) |
| `web/js/campbrowse.js` | the campaign browser, and the pick (20b) |
| `web/js/mapfind.js` | the find box: `cfdSearch` is pure and searches the manifest, not the server (20b) |
| `web/js/mapviews.js` | named view presets: `cvwPlan` reconciles a saved one against this manifest, and is pure (20b) |
| `campaint.map_campaigns` | which copy of each map file every campaign reads - its own when it is in the folder, `world/maps/base` when not. **The engine takes each file separately**, so anything written to the base map has to ask this which campaigns see it (B1) |
| `stratedit.new_block` / `plan_new_settlement` | a new settlement block in the shape its own file writes them, last in the owner's block, guarded like 16h's edits - B1's writer, and the one B2's create is to share |
| `web/js/maplabels.js` | settlement names on the map: `clnLayout` is the pure placement - TWMapReader's candidates, biggest province first, markers as obstacles, a name with no room left off and counted - and `clnDraw` draws the cached layout for the zoom on screen (20c) |
| `web/js/mappin.js` | the pin: `cpinButton` beside any coordinate, `cpinTake` the click that answers it, flipped once into game coordinates (20c) |
| `mapquery.add_music_region` | the one write `descr_sounds_music_types.txt` gets: a name on the end of one `regions` line (B1) |
| `unittransfer/factionaudit.py` | D6: every faction against every file that should name it, one pass a file for all of them (`Census`); gap or note per row, measured on the installed mods; the repair is `factionclone.clone_file` per gap (21) |
| `web/js/facaudit.js` | the "Is it complete?" panel on the faction screen, the picker's gap counts, and the Copy-from repair (21) |
| `unittransfer/rawtext.py` | D11: any text file the toolkit reads, as text - its own encoding and line endings kept (`splice`), a stale save refused, the readers' before-and-after as warnings (21) |
| `web/js/rawtext.js` | the Raw text mode: the list, the box that is never redrawn, the plan under it (21) |
| `unittransfer/stratobj.py` | D9: a fort, a watchtower or a resource, one line, edited, added, deleted or moved; a fort between region sections, a resource between the province headings a file groups them under; where a new one goes read off the file; the rules measured on the 800 forts and 2,813 resources installed (22a, 22b) |
| `unittransfer/mapsnap.py` | D10: the nearest tile a caller's own rule accepts, nearest first, within 40 tiles. The rules stay where they are - `stratobj`, `stratchar` and `mapcheck.marker_faults` each hand theirs over (22b) |
| `web/js/campforts.js` | the forts and resources panel: place with the pin, the province's list, the form, D10's ⌖ Move button, and the drop 17d's drag hands it (22a, 22b) |
| `unittransfer/mapterrain.py` | D7 and T1: `descr_aerial_map_ground_types.txt`, and the map drawn with the mod's own aerial-map textures. `Vocabulary.texture` is the one place the engine's four rules are applied, `plan` the cheap half the validator reads, `composite` the picture, and `_index` an exact colour-to-index pass in Pillow's C (23a) |
| `cmapTerrainOn` / `cmapTerrainDraw` | whether the backdrop is being drawn, and the one blit of it - under the whole stack, at its own several pixels a tile, addressed in tiles like everything else on the screen (23a) |
| `cmapThemeDraw` | 16g's colouring over the terrain and the stack both: the fill, blended for T12's tint or laid on for a solid, and the frontiers, which are never blended. It is on the screen canvas rather than in the composite because that is one pixel a tile and the terrain is not (23b) |
| `Colouring.payload`'s `bands` / `cqGroups` | which group each province is in, `-1` for none, absent for anything that is not a province. What a border is worked out from on both sides; the colour cannot answer it, because a "none" group and no group are painted the same grey (23b) |
| `regiondel.heirs` / `regiondel.campaigns_reading` | who can inherit a province's land, ordered by shared border, and which campaigns a change to this map reaches. The first is `campaint.neighbours` with the record joined on; the second is 22c's ruling as a list (24) |
| `renames.mentions` | every line in the mod naming a thing, split into the scripts (listed, never written) and everything else (counted per file). A rename's scan, shared with the delete (24) |
| `cmapLayerState` / `cmapCampQ` / `cmapGoTile` | the one snapshot of the layer stack, the one place a request appends a campaign, and the one way of arriving at a tile (20b) |

Reuse: `keyblock.py` for the splice discipline (`flatrecord.py` does **not**
fit - `descr_regions.txt` is positional, not `keyword value`);
`IconCache.png_bytes` for the disk-cached never-raises PNG route;
`triggers.split_lines` so a line number means the same thing in every editor;
`v3UvEdDraw` / `v3UvPointers` / `v3UvAt` (`web/js/viewer3d.js:1013-1219`) for
pan, zoom, DPR and the "a press that moved under 4 px is a pick" rule.

**The browser never parses a TGA.** Python decodes, serves PNG and owns the
canonical pixel buffer; the browser paints a local RGBA preview and posts stroke
operations. That is the "one engine" rule, and it is what makes undo, backups
and server-side validation possible at all.

**The browser's own arithmetic is tested in node**, not reimplemented in Python
to be tested there. `tests/test_maplayers.py` loads the real `campmap.js` into a
bare V8 context with a stubbed canvas - the file has no top-level side effects,
so `vm.runInContext` is enough and there is no DOM library - and hands it pixels
the suite wrote and real layers projected through `campmap.tile_view`. 20a's
mask pass is measured that way, and so is 20c's label placement
(`tests/test_maplabels.py`, over every installed map at six zooms).

---

# The schedule - what is left

Set on 2026-09-23 on the user's word ("finish all phases remaining in
roadmap"), with 87 and 88 added on 2026-09-25. A finished row moves up into
the phase index. The schedule as it stood, with how it was ordered and the
notes on 74-76, is in `ROADMAP_ARCHIVE.md` under *The 2026-09-23 schedule*.

On 2026-09-30 the user moved the translations to the end ("skip the languages
phases for now and group them move it to later and do the other stages
first"): 88a-88c are done, and the catalogues themselves (several million
tokens of output) wait until 89-94 are built. On 2026-10-01 the user had them
split one language per phase, 88d-88t, so each can be done and stopped after
on its own.

**Regrouped by major feature on 2026-10-06**, when the work moved to a new
machine on a larger plan (the user: "no need to partition based on 5 hour
basis but rather partition based on major features"). A row below is one
feature, built start to finish in one go. The old letter splits (89a-89d,
90a-90c, 92a-92d, 93a-93b, 94a-94b) stay in each write-up as the **pieces**
of the feature and the order to build them in, not as places to stop; each
piece is still its own commit. The same day the user put the kitbash
workbench first ("the next major feature i want you to implement is a port
of armorystudio3d") and brought back Japanese, Korean, Turkish and
Portuguese. The order is now:

**Grouped into five major phases on 2026-10-06** (the user: "group all the
existing phases into major phases"). A major phase is the unit of work on the
new machine; the numbered phases inside it keep their numbers and write-ups,
and their lettered pieces are commits. Build the majors in this order.

| Major | Phase | Feature | Pieces | Line |
|---|---|---|---|---|
| **V. Translations** | 88 | The remaining catalogues through 88d's workflow: 88h Portuguese (Brazil), 88i Polish, 88m Russian, 88p Traditional Chinese, 88q Japanese, 88r Korean. French (88e), Simplified Chinese (88o) and Turkish (88l) are complete drafts | six catalogues | both |
| **VII. A proper Windows program** | 144-148 | The toolkit as an exe in its own window, an installer, the Microsoft Store, a free signature. Design, steps and evidence in [EXE_PLAN.md](EXE_PLAN.md) | 144 groundwork inside normal releases, 145 the window, 146 the installer, 147 the Store, 148 the signature | v2.x |

**Major VII planned on 2026-12-25** (the user: "in the future i want to start making our tool a
proper exe file rather than html", then "ok go with the free routes and write the plan").
**144 built on 2026-12-26, 145 and 146 on 2026-12-27**, as an experiment beside the normal zip; what is left of them is in `EXE_PLAN.md`.

**Phase 129 put first on 2026-11-27** (the user: "i want to be able to create presets based on the most common skeletons ... Draft this into the roadmap and start working on it"), ahead of major V. Its write-up is under *What else is open*.

**Majors I to IV and VI done.** I to IV were taken out of this table on 2026-11-14: 99p on 2026-10-20, and major II's 97, 96b-96d and 96e4 by 2026-11-02. Major VI, Lua scripts (120-127), was scoped and put first on 2026-11-15 and finished the same day; one item of 127 is left, the release zip checked with `lupa` in it at the next release. Only major V is left.

**Finished phases archived on 2026-11-15** (the user: "archive all the old completed roadmaps"): 96, 97, 99p and major VI (120-127, with its decisions and the EOP note) moved to `ROADMAP_ARCHIVE.md` verbatim, their rows up into the phase index.

**Finished phases archived on 2026-10-20** (the user: "archive the completed phases"): 77-86, 89-95, 98, 99 (but 99p) and 100 moved to `ROADMAP_ARCHIVE.md` verbatim, their rows up into the phase index. The rows this table still held for 89-94 were left over from the 2026-10-06 regroup: all six were finished on 2026-09-30, so major IV, which was 90 and 93, is gone with them.

**Phase 100 put next on 2026-10-19** (the user: "Add all these as immediate
next step to our roadmap"): Armory Studio requests, a weights bug and a
player's Unit Editor suggestion, ahead of 99p and major II.

**Phase 99 put next on 2026-10-15** (the user: "Add these as immediate next
phase"): fifteen requests after the first model out of Armory Studio, ahead
of major II.

**Phase 98 put first on 2026-10-13** (the user: "Add all these into our
roadmap as immediate next phase"): six reports, ahead of major I.

On 2026-10-13 the user first sent 98a to the end with the languages ("move
all languages to the end for now"), then took it back the same day ("i meant
only move the new languages at the end"): **the catalogues already shipped,
German and Spanish, are kept whole as work lands**, every new string
translated in the same commit; only the languages not started yet wait for
major V.

Translations stay last on the user's 2026-09-30 word, so every string the
other majors add is translated once.

Done so far in 88: 88a-88c (the plumbing, every string externalised, the
termbase), 88d German and the per-language workflow (2026-10-01), 88f
Spanish (2026-10-02). In 88, 88o comes before 88p, 88q and 88r because it
lays the CJK groundwork the other three use; the European ones can go in any
order.

**Still postponed indefinitely:** 88g Italian, 88j Czech, 88k Hungarian, 88n
Ukrainian, and 88t Arabic with 88s, the right-to-left layout, which only
Arabic needs. Their write-ups below stay as the plan for when they come back;
their termbase columns stay, and nothing offers them while they have no
catalogue. The history: all of these plus Portuguese, Polish and Turkish were
postponed on 2026-10-01 ("Postpone italian, portugese, polish, czech,
hungarian, turkish, arabic indefinitely for now"), Polish was brought back the
same day, Ukrainian, Japanese and Korean were postponed after it, and on
2026-10-06 Japanese, Korean, Turkish and Portuguese came back ("bring back
Japanese, Korean, Turkish, Portugese").

Releasing stays on request: each piece is committed to master as it lands.

# Phase 88 - every major language, scheduled 2026-09-25

**Asked for by the user on 2026-09-25**: "add a phase to add support for all
major languages. Make sure the words are correct technical words fitting for
the contexts". Unrated, both lines (it is not map work, and every screen
changes), after 87 in the table.

**What was there.** No internationalisation at all: `index.html` was
`<html lang="en">` and every string a person reads was an English literal in
one of the ~80 modules under `web/js/` or in a message the engine raises. The
crude count of ~380 and ~350 was an order of magnitude short.

**Measured by 88a, 2026-09-27** (`dev/checks/i18n_scan.py`, a lexer and the
rules for what is text): **6,927 runs of text in `web/js/` and `index.html`**
(3,280 in markup, 516 tooltips and placeholders, 3,131 plain literals, about
68,000 words before repeats), and **1,826 engine messages** in 94 of the 116
modules under `unittransfer/`, plus 159 built with `+` or `%`. After repeats
were merged the catalogue holds **8,027 strings, about 60,000 words**: 6,289
for the interface (41,000 words; 91 shared under `common.`, 64 of
index.html's under `app.`) and 1,738 engine messages (19,000 words).

**Two languages, never confused.** The *interface language* is the toolkit's
own buttons, headings and messages, and it is what this phase adds. The *mod's
language* is whatever its `data/text` files hold, and the locked decision
*Localised names first* already shows it: `Town Hall (core_building)` stays the
mod's own string whatever the interface language is. **Choosing an interface
language never changes a byte written to a mod.**

## The languages

English stays the source locale and the fallback. The targets, by BCP 47 tag:

| Group | Languages |
|---|---|
| Western and central European | German `de`, French `fr`, Spanish `es`, Italian `it`, Portuguese (Brazil) `pt-BR`, Polish `pl`, Czech `cs`, Hungarian `hu`, Turkish `tr` |
| Cyrillic | Russian `ru`, Ukrainian `uk` |
| CJK | Chinese (Simplified) `zh-Hans`, Chinese (Traditional) `zh-Hant`, Japanese `ja`, Korean `ko` |
| Right-to-left | Arabic `ar` |

Any language after these is one catalogue file and one termbase column, with
no code change; that is the test that the plumbing is right.

## The correct word, not the literal one

A literal translation is the failure this phase is built against: a mod tool
that calls a *trait* by the word for a personality quirk, or translates the
file keyword `hidden_resource`, is worse than English. So every string is
translated against a **termbase** (`web/i18n/termbase.json`), and each entry
records which of four rules it falls under and where its rendering comes from:

1. **Never translated.** File names, file-format keywords, script commands,
   condition names, attributes, code names, file extensions and product
   names (OpenStreetMap, Overpass, IWTE):
   `descr_strat.txt`, `recruit_pool`, `hidden_resource`, `export_units.txt`,
   `.cas`, `pack.dat`, EDU, EDB, modeldb. They are read exactly as written,
   by the engine or by the person searching for them, so they stay as they
   are, in the monospace style, isolated with `<bdi>` so right-to-left text cannot reorder
   them.
2. **The game's own term.** A concept the player sees in the game (faction,
   settlement, province, general, trait, ancillary, agent, building, unit,
   recruitment, mercenary, climate) takes the word the game's official release
   in that language uses, so the toolkit and the game name one thing the same
   way. The termbase cites the source string for each.
3. **The modding community's term.** A concept with no in-game name (skeleton,
   animation pack, heights map, ground types, bone weights, pivot, mesh,
   texture, UV map, strat model, the campaign map's layers) takes the
   established 3D and modding term in that language, which is often the
   English one kept as a loanword; the termbase says so rather than inventing
   a word nobody searches for.
4. **The platform's standard term.** Generic interface words (Save, Undo,
   Redo, Cancel, Settings, Import, Export, Browse, Preview, Apply) take the
   standard Windows term for that language (the Microsoft terminology
   collection), so a button reads the way it does in every other program on
   the machine.

A term with no source for its rendering is marked *unsourced* and the checker
reports it. Each catalogue carries a review status; a language no native
speaker who mods the game has read is shown as **draft** in the language
picker, never presented as finished.

## Rules the code keeps

- **Display is localised, file values are not.** Numbers, sizes and dates on
  screen go through `Intl.NumberFormat` and `Intl.DateTimeFormat`; a value
  typed into a field that is written to a file is parsed and written in the
  file's own format, ASCII digits and a `.` decimal separator, in every
  locale. A German decimal comma or Arabic-Indic digits never reach a mod.
- **Plurals by CLDR, not by `+ "s"`.** `Intl.PluralRules` picks the form
  (Polish, Russian, Ukrainian and Czech have three or four; Arabic six;
  Chinese, Japanese and Korean one), and the catalogue holds every category
  its locale needs.
- **Named placeholders only** (`{count} tiles in {region}`), never string
  concatenation, because word order changes between languages.
- **Sorting by `Intl.Collator`** in the interface language wherever a list is
  sorted by its shown name; lists sorted by code name keep code order.
- **The engine speaks message IDs.** A message the engine raises keeps its
  English text for the log and the command line, and carries an ID and its
  parameters; the interface shows the catalogue's string for that ID, or the
  English text when there is none. Logs, `server.log` and `transfer_cli.py`
  stay English, so a bug report is readable by whoever fixes it.
- **Vanilla stack.** `web/js/i18n.js` and one JSON catalogue per locale under
  `web/i18n/`, served by the Python server; no npm, no build step, no web
  fonts.

## The pieces

**88a - the plumbing and the pseudo-locales.** `i18n.js` (`t(id, params)`,
plural selection, the formatters, fallback to English per string),
`unittransfer/i18n.py` (message IDs and parameters on the engine's errors),
the interface language in Settings (defaulting to the first supported entry of
`navigator.languages`, else English), and `<html lang dir>` set from it. Two
pseudo-locales for testing: `en-XA` (accented, lengthened by about 35%,
bracketed, so a hard-coded string and a clipped button are both visible) and
`ar-XB` (English mirrored right-to-left). The real string count is measured and
recorded here. Done when: Home and Settings run fully under both
pseudo-locales, and English is unchanged.

*Done 2026-09-27.* The names the code calls are `tt(id, params)`,
`ttA` (inside an attribute) and `ttN(id, n, params)` (a plural): `t` is a
local variable in 294 places across `web/js/`, and a global of that name would
be shadowed in each. The server writes `i18n/catalogue.js` (English, the
chosen locale's catalogue and the offered list), loaded with `i18n.js` before
every other module, so a string is there when a module's first line asks for
it; the interface language is `ui_lang` in Settings, else the first entry of
`Accept-Language` with a catalogue (the server's view of
`navigator.languages`), else English, never a pseudo-locale. Choosing one
saves and reloads. The engine side is `unittransfer/i18n.py`: `msg(id,
template, **params)` is a `str` holding the English, exactly as the f-string
made it (`format(v, spec)`), and remembers its ID; `Handler._json` adds an
`_i18n` map of `{text: [id, params]}` to a reply holding one, and
`i18nFromServer` in `api.get` and `api.post` swaps each for the catalogue's
string in any language but English. index.html's own text is marked
`data-i18n` / `data-i18n-title` and so on, the English kept in the page.
`tests/test_i18n` (34).

**88b - every string externalised.** Every module under `web/js/`,
`index.html` and the engine's user-facing messages moved into `en.json` under
stable, namespaced IDs (`map.paint.brush_size`, not the English text as the
key). A lint suite fails on any prose literal outside the catalogue, with an
allowlist for rule 1's code names. Done when: the lint is clean, and every
screen in English is the same text as before, checked against a snapshot
taken first.

*Done 2026-09-27*, by two codemods rather than by hand, each proved rather
than trusted. `dev/checks/i18n_extract.py` rewrites a module's literals: a
run of text in markup becomes `${tt('id',{name:expr})}` (a quoted literal
holding markup becomes a template literal to take it), a tooltip
`${ttA('id')}`, a plain literal `tt('id')`. Every rewritten literal (5,411)
is evaluated twice in Node, old and new, with its expressions replaced by
markers and the real `i18n.js` loaded on the new catalogue, and must come out
the same string; then `node --check` on every file. A line break and its
indent inside HTML text is stored as one space (it draws as one; `<pre>`,
`<textarea>`, `<style>` and `<script>` are left out). IDs are
`<module>.<first words>`, `common.<words>` for a string three or more modules
share, `app.` for index.html, `eng.<module>.` for the engine.
`dev/checks/i18n_extract_py.py` does the engine's 1,826 messages: the first
argument of a `raise`, the arguments of a call named like a report
(`finding`, `Finding`, `fail`, any `...Error`), an `.append` onto a list
named like one (`notes`, `errors`, `warnings`...), and a report key in a dict
(`error`, `why`...), never `log.*`. The 47 literals that are code shaped like
words (`/icon?...` addresses, `onclick` handler strings, `translate()`,
`hsla()`, a media query) were found in the catalogue and put back as they
were; the rule that caught them is now in the extractor. **The lint is the
extractors' own rules**, so what one moves and the other checks cannot
disagree: `test_i18n` runs both over the tree and finds nothing left. The
before-and-after walk: every module's screen and the Settings dialog read
from a worktree of `2c5d589b` and from the result, text compared line for
line: identical but for two timings. Tests that read a module's words go
through `tests/_webtext.py`, which puts each call's English back (94.5% of
lines come back identical to the old source, the rest folded HTML text).

**Left for 88c** (done, see below), before a word is translated: 714 entries are fragments of a
sentence the code still joins with `+` (`tt('home.reading') + path + '…'`),
130 places make a plural with `+ 's'`, and 159 engine messages are built with
`+` or `%` and are still English only. Each needs its sentence whole, with
named placeholders, and its plural through `ttN`, or no translation of it can
be right.

**88c - whole sentences, then the termbase.** First what 88b left: the 714
fragments joined into sentences with named placeholders, the 130 `+ 's'`
plurals through `ttN` with a form per CLDR category, and the 159 engine
messages built with `+` or `%` given IDs. Then every technical term in `en.json` extracted and
classified under the four rules, with a rendering and its source per target
language. The checker enforces it: an English string containing a termbase
term must contain that term's rendering in each translation, a rule-1 term
must appear untranslated, and placeholders and plural categories must match
the source. Done when: every term has a rendering and a source in every
language, and the checker passes on the pseudo-locales.

*Done 2026-09-29.* **Whole sentences.** `dev/checks/i18n_joins.py` finds three
kinds of site: a `tt()` joined to other text with `+` (641 in `web/js` when it
first ran), an English plural made in code, `n===1?'':'s'` and its kin (226),
and a catalogue string that is half a sentence joined inside a template where
no `+` shows (`' after {delay}s'`, `'Could not read '`: one that opens with a
space and a lower-case word, or stops on a word and a space). With `--py` it
lists the engine's messages built with `+`, `%` or `.format` (159) and those
that make a plural in a parameter, `x='s' if n == 1 else ''` (33). All four
are at zero. A sentence is now one string with named placeholders; a clause
that was dropped in or left empty (`' and the record for {region}'`) is two
strings, one with it and one without, since a translator cannot inflect a
clause apart from its verb; a count is `ttN(id, n)` in the page and
`_i18n.msgN(id, n, one, other)` in the engine, whose `{count}` the page fills
with the right CLDR form. en.json holds **8,074 strings, 324 of them plurals**
(there was one). A site that is not a sentence at all keeps its shape with an
`// i18n-ok: <why>` on the line (14, twelve of them `undo.js`'s stack keys).
`dev/checks/i18n_params.py` holds each call to its string: every `{name}` the
string uses is passed, and every name passed is used, in the page and in the
engine, so a sentence that lost a piece on the way shows as a failure and not
as `{x}` on the screen; the few strings that show braces as text (a tile
address's `{z}/{x}/{y}`, the `{tag}text` form) are listed there by ID.

**What changed on the screen, on purpose.** English is otherwise the text it
was. A count of 1,000 or more now has its thousands separator (`ttN` formats
`{count}` for the screen). The singular now reads right where the code had only
one wording: "1 level", "1 region follows it", "1 guild gets points", "1
faction declares", "1 entry block shares", "1 tile has no texture". 88b had
moved some code into the catalogue as if it were text, and it is code again:
key prefixes (`'minor:' + tab`, a findings box's open state), and attributes
whose values are expressions (` aria-label="${...}"`, `data-vc="..."`); the
scanner now knows both shapes. About 300 strings still hedge with `file(s)`:
they are whole sentences, so each translation writes its language's own
neutral form, and turning them into plurals is left for when a count is at
hand.

**The termbase**, `web/i18n/termbase.json`: **189 terms** (80 of the game's,
43 of the modding community's, 66 of the platform's), each with the English
forms it is matched by and a gloss that says what it means here ("port" is the
verb, "tile" a square of the campaign map), and in each of the 16 languages a
rendering, a stem that every inflected form contains, its source kind (`game`,
`community`, `loan`, `ms`) and a confidence. Rule 1 has no entries: what is
inside a `<code>`, a file name, a `snake_case` name and the `keep` list (EDU,
EDB, IWTE...) are carried verbatim. **The renderings are a language model's
draft from memory, checked against nothing**: 1,835 are marked high, 922
medium, 267 low, and the file is marked draft; a native speaker who mods the
game reviews each language before 88d leans on it. `dev/checks/i18n_termbase.py`
is the checker: a translated catalogue has English's IDs and shapes, its
placeholders (a plural form may leave one out, as English's own forms do, but
uses none English does not), the CLDR categories of its language, the same
HTML tags, every rule-1 token as written, and each rule-2 and rule-3 term's
stem, a rule-4 word checked only where a string is that word alone (a button),
with an `_exempt` list per ID for a sentence worded around a term.
`tests/test_termbase` (27), and `tests/test_i18n` (37) runs the join, fragment
and parameter checks over the tree. `tests/_webtext.py` now puts English back
for a plural (the form chosen when it runs) and for an ID chosen by a ternary.
Full suite: 14 of 167 red, each failing the same way on a worktree of the
commit before (the 13 of 88b, and `modeldb_header`, which reads a mod file
with a hand edit in it).

**88d onward - one language per phase.** Split on 2026-10-01 on the user's
word ("split apart the next phases into different languages so that i can
safely do one at a time and start with one language"). Each phase is one
catalogue, about 8,000 strings and 60,000 English words, and stands alone:
stopping after any of them leaves a working toolkit with one more language in
it, and nothing in a later phase depends on an earlier one's words. The
order puts the one that tests the layout hardest first, and keeps the CJK
groundwork and the right-to-left layout in their own first phases, so a
translation phase is only ever translation.

**How a language is done safely**, set up in 88d and used by every phase
after it:

- **Work in progress is never offered.** Settings offers a locale as soon as
  `web/i18n/<tag>.json` exists (`i18n.available`), and `web/` ships whole,
  so a catalogue is built in `dev/i18n/<tag>.json`, which never ships and
  nothing serves, and moved to `web/i18n/<tag>.json` only when the checker
  passes on it whole. A half
  translated language never reaches a user, and a session that stops in the
  middle leaves nothing broken.
- **Resumable by namespace.** `dev/checks/i18n_todo.py <tag>` lists, for one
  language, the IDs still missing, the ones whose English changed since they
  were translated (`dev/i18n/<tag>.source.json` keeps a hash of the English
  each string was made from, out of the catalogue the page loads whole), and any the English no longer has, grouped by
  namespace (`map.`, `transfer.`, `eng.buildings.`...). A language is written
  a namespace at a time, so a session ends at a namespace boundary and the
  next one starts from the list. The same report is what keeps a finished
  language current after later phases add or reword text.
- **Never the whole catalogue in context.** A batch is the report's slice of
  `en.json` and the termbase's column for that language, and only the new
  strings come back.
- **Draft until reviewed.** Every language lands as `draft` in the picker
  (the termbase it leans on is a model's draft); a native speaker who mods
  the game reading it is what makes it `reviewed`.

**88d - German, and the workflow.** `i18n_todo.py`, the `dev/i18n/` work
catalogue and its promotion step, the source hashes, a style guide per
language (`dev/i18n/de.md`), and the German catalogue. German is
first because it is the longest of the sixteen (often 30% past English), so
it sets the layout: panels, toolbar and tabs wrap or truncate with a
tooltip, never clip. Done when: the checker passes on `de`, `i18n_todo.py de`
lists nothing, every screen is looked at in German at desktop width and
375 px with nothing clipped or overlapping, and a reworded English string
shows as stale in the report.

*Done 2026-10-01.* **The workflow.** `dev/checks/i18n_todo.py <tag>` reports
missing, stale and extra IDs by namespace; `--batch` writes the next strings
with the termbase renderings they use, `--merge` holds each string to the
checker on its own and merges only those that pass (under a lock, so several
batches go in at once), and `--promote` checks the whole catalogue and moves
it from `dev/i18n/` to `web/i18n/`, after which a merge writes there. The
English each string was made from is hashed in `dev/i18n/<tag>.source.json`;
a reworded English string shows as stale (checked). `dev/i18n/de.md` is
German's style guide (Sie, infinitive buttons, „…“, the terms that need
care) and holds the review notes: every `_exempt` taken, with why, and every
coined word. **German**: 8,112 strings, 0 problems, written in nine batches
(148 by hand to set the voice, the rest by helpers held to the guide and the
checker), offered in Settings as *Deutsch (German) - Entwurf*.

**What translating turned up**, fixed on the way: eight sites still made an
English plural in code (`'y':'ies'`, `' is'`/`'s are'`), now `ttN` plurals
that `i18n_joins.py` catches; eight HTML comments 88b had moved into the
catalogue as text are comments again, and both scanners pass over comments;
the checker read `<code>&lt;key&gt;</code>` two ways at once (no translation
could pass) and refused English's explicit `zero` form in other languages;
a stem may list alternatives for a vowel change (`stadt|städt`). The German
termbase column: ancillary is *Gefolge* and turn *Runde* as in the German
game, tier *Ausbaustufe*; shield, gate, ground types, sprite sheet, heights
map, UV map and checkbox now match their whole term, not the bare common
word that also means something else here.

**The layout.** Every module measured for text clipped by a box that hides
overflow, in German at the pane's desktop width and at 375 px: none from the
translation (the cards' clipped names are the mod's own unit names, as in
English). One squeeze at 375 px, the Buildings view toggle, fixed with
`flex:none`; the page never scrolls sideways. The Settings dialog read at
375 px.

**Left for a native speaker**: the review notes in `dev/i18n/de.md`, the
coined words there (*Gegenstück*, *Schmiede*, *Befund*, *Zuruf*...), and the
`{noun}s` strings, which take an English word from the code and are worded
around it. About 40 strings stay English on purpose: the unit file's own
syntax (field orders, keyword values) as the file spells it.

**88e to 88n - the other European and Cyrillic languages, one each:** 88e
French `fr`, 88f Spanish `es`, 88g Italian `it`, 88h Portuguese (Brazil)
`pt-BR`, 88i Polish `pl`, 88j Czech `cs`, 88k Hungarian `hu`, 88l Turkish
`tr`, 88m Russian `ru`, 88n Ukrainian `uk`. **88g, 88j, 88k and 88n are
postponed indefinitely** (2026-10-01; 88h and 88l came back on 2026-10-06,
see the schedule). Each is the catalogue only,
through 88d's workflow. Polish, Czech, Russian and Ukrainian carry three or
four plural forms each, and the checker holds every `ttN` string to them.
Done when, for each: the checker passes, the report is empty, and Home,
Settings, Transfer and the map are walked in it at desktop width.

*88i repair pass completed 2026-10-30; still unoffered.* All 9,739 current IDs
and plural forms were directly reviewed; 4,875 IDs repaired/added versus the
parked draft, including controls that translations could break. Coverage,
glossary, integrity and plural runtime checks pass. Native-speaker sign-off is
not claimed. Raw diagnostic reports remain English. The user's instruction not
to ship Polish remains in force; no promotion or release. Current evidence and
limits: `dev/i18n/pl-review.md`.

*88i pulled 2026-10-30, not shipped* (the user: "dont ship polish for now"). The
draft below was machine translation an audit found unfit (wrong meanings,
dropped sentences, lost symbols, spaces inside tags); it is back in
`dev/i18n/pl.json`, not offered, and needs a real translation pass.

*88i drafted 2026-10-28.* **Polish**: 9,633/9,633 strings, including 379
plural objects with one/few/many/other; zero missing, stale or extra IDs and
zero checker/strict audit problems. Was offered as *Polski (Polish) - wersja robocza*.
Machine-assisted draft with direct corrections; native review remains pending.
Home, Settings, Transfer and Campaign Map inspected at 1280 and 375 px using
isolated test fixtures, without mod writes. Polish glossary inflections have
positive/negative regression checks. Termbase 31/31, i18n 37/37, web modules
124/124. Style, provenance, limits and exceptions: `dev/i18n/pl.md` and
`dev/i18n/pl-review.md`. No release cut.

*88e done 2026-10-26.* **French**: 9,605 strings, including 378 plural
objects with one/many/other, zero missing, stale or extra IDs and zero checker
problems. Offered in Settings as *Français (French) - brouillon*. Polite
vous, infinitive buttons and the French termbase. Home, Settings, Transfer
and the campaign map walked at desktop and 375 px; the wider module review
also found narrow-layout fixes for Home, Armory Studio and My Changes.
`tests.test_i18n` 37/37 and `tests.test_web_modules` 120/120 passed.
Source-hash stale detection checked without changing English on disk.
Native review is pending; terminology, exact exceptions and remaining
source-side localization gaps are in `dev/i18n/fr-review.md`. No release cut.

*88f done 2026-10-02, ahead of 88e on the user's word ("start spanish
next").* **Spanish**: 8,120 strings, 0 problems, offered in Settings as
*Español (Spanish) - borrador*. Spain Spanish as the Spanish release of the
game, *tú* but impersonal where it can be, infinitive buttons, «…».
`dev/i18n/es.md` is the style guide and the review notes. 92 strings by hand
to set the voice, the rest in eight batches by helpers held to the guide and
the checker. The Spanish termbase column narrowed where it collided:
ancillary *séquito*, tier *grado* (level is *nivel*), log *Historial*
(record is *registro*), add *Añadir*, tooltip *descripción emergente*; the
stems of battle model, strat model, mount and view take their plurals and
participles. Every module measured for clipped text at desktop width, and
Home, Transfer, the map, My Changes, the unit editor, Buildings and Settings
at 375 px: nothing clipped but the mod's own unit names, no sideways scroll.

**What translating turned up**, fixed for every language: the trigger
editor's *and*/*or* joiner was read back from its translated label, so a
German user wrote `oder` into the trigger file (the options now carry
`value`); about thirty sites filled a placeholder with English typed in the
code (`' has'`/`'s have'`, `'an'`, `'wider'`, `'summer or winter'`,
`' to '`, `'(nobody)'`...), now whole sentences, plurals or translated
values (42 new IDs, 8,162 in all). **Still English from the server**: the
`noun` in the `eng.minorfiles`, `eng.flatrecord` and `eng.portrecords`
messages, Home's module rows (`_module_rows` in `modfiles.py`), the
`{tail}` clause `mapcheck.py` builds for an unreachable settlement, and the
terrain names in the ground messages; My Changes no longer throws when it is reopened before its first
load lands. German's 8 strings from the 2026-10-01 transfer fixes were
filled.

*88l done 2026-10-28.* **Turkish**: 9,633 strings, 379 plural objects,
zero missing/stale/extra and zero checker problems. Offered as
Türkçe (Turkish) - taslak. Machine-assisted bulk draft with direct corrections;
native review is pending. Home, Settings, Transfer and Campaign Map walked at
desktop width and 375 px. Termbase tests 29/29, i18n 37/37, web modules 124/124.
The checker handles Turkish dotted/dotless I and glossary stems accept normal
consonant softening. Review scope and exact exceptions: `dev/i18n/tr-review.md`.
No release cut.

**88o - Simplified Chinese, and the CJK groundwork.** The `zh-Hans`
catalogue, plus what all four CJK languages share: a font fallback stack of
Windows system fonts per language (Microsoft YaHei, Microsoft JhengHei, Yu
Gothic UI, Malgun Gothic), line breaking set for CJK, and no synthetic
italics or letter spacing on CJK text. Done when: the checker passes, and
every screen renders with no missing-glyph boxes and no line broken inside a
word.

*88o done 2026-10-28.* **Simplified Chinese**: 9,633 strings, including
379 plural objects with `other`, zero missing/stale/extra and zero checker
problems. Promoted as 简体中文 (Chinese (Simplified)) - 草稿. Shared CJK
font stacks, strict line breaking and suppression of synthetic italics and
tracking are in place. Home, Settings, Transfer and Campaign Map reviewed
at desktop width and 375 px. i18n tests 37/37 and web-module checks 124/124.
Native review pending; review scope and exact exemptions are recorded in
`dev/i18n/zh-Hans-review.md`. No release cut.

**88p to 88r - the other CJK languages, one each** (88q and 88r were
postponed on 2026-10-01 and brought back on 2026-10-06): 88p Chinese
(Traditional) `zh-Hant`, 88q Japanese `ja` (with `line-break: strict`), 88r
Korean `ko`. Done when, for each: the checker passes, the report is empty,
and the screens show no missing-glyph boxes.

**88s - the right-to-left layout, no translation.** *Postponed indefinitely
with Arabic (2026-10-01).* Done under the `ar-XB`
pseudo-locale (English mirrored), so the layout work is separate from any
Arabic words: `index.html` and the modules moved to CSS logical properties
(`margin-inline-start`, `inset-inline-end`, `text-align: start`), panels and
toolbars mirrored. What must **not** mirror stays left-to-right: the campaign
map, the 3D viewer and every canvas, Code View's raw pane, file paths,
coordinates and code names. Done when: every screen is walked in `ar-XB`, and
on the map a click, the tile pin and a drag land on the same tile as in
English.

**88t - Arabic.** *Postponed indefinitely (2026-10-01).* The `ar` catalogue, with its six plural forms, on 88s's
layout. Done when: the checker passes, the report is empty, and every screen
is walked in Arabic.

# What else is open

Every rated item is built: the five- and four-star rows, and the three-star
rows, which became Phases 56-73 and 25-27. Their write-ups are in
`ROADMAP_ARCHIVE.md`, with how the ratings were reconciled with the 2026-09-05
triage board.

## The Rome phases - all eight done 2026-12-26

Asked for by the user on 2026-12-25: the toolkit works on Rome: Total War too, and a
unit can be ported from either game to the other. Rome 1 to Rome 8 are done, their
write-ups and the measurements they rest on in `ROADMAP_ARCHIVE.md`.

**What Rome means here.** The original game with Barbarian Invasion, as Steam installs
it ("Rome Total War Collection"). Rome Remastered is a different set of files and is not
covered; ask the user before taking it on.

**Rules that stay**

- One parser a format still holds: `cas.py`, `edu.py`, `modeltext.py` and `animpack.py`
  learn Rome's variant. No Rome copy of a module.
- Which game a mod is for is read off its files (`Mod.game`), never asked.
- Nothing changes for Medieval II: its suites stay green.
- The game's own folders (`data/`, `bi/`, `alexander/`) are read only; a mod folder
  beside them is written like any other.
- What a port cannot carry over is said in the plan, before anything is written.

**Open, none of it asked for**

- Rome's map pictures are looked at, not painted: a change to them needs the game's own
  `map.rwm` made anew, which was not tried.
- `descr_beliefs.txt` of Barbarian Invasion, and hordes beyond the faction's own lines.
- A unit's voice into Rome: its voices come from a compiled `sounds/events.dat`.
- A camel rider and a phalanx across the games are planned right and not seen in a battle.
- In one picture from M2EX some of the Hastati's shields lean over while the men stand, on
  their own animations (Rome 7). The cause was not looked into.
- A region's record changed in a mod with no `map.rwm` of its own was not seen in the game.

## Blank 3D views on two AMD cards - open since 2026-12-26

Two people see no models. Both have AMD cards; the user's PC (NVIDIA and Intel) draws them. At
least one uses Firefox, and a Firefox user of 2026-12-11, perhaps the same, had them in Brave.
**The likely cause, not confirmed:** Firefox refuses their card or its driver, as it does for a
list of them by maker. Our drawing code refused by the card is the other one.

Since 1aa4bc80 the page and a report say which (`graphics.json`). It is not released yet, so
until then ask them two things: do the models show in Edge, and what does Firefox's
`about:support` say under *Graphics*?

- Seen in Edge: Firefox it is, and the window of Phase 145, on Edge's engine, should draw them.
- Blank in Edge too: the driver or our code, and it has to be found before that window.

## Phase 149 - the keyframe editor

Asked for by the user on 2026-12-25: "a very easy to use animations editor that uses both our
ik rigs and the exiting bones to create new animations or edit existing ones where you can
keyframe them and it will automatically interpolate between em". The editor of Phase 57 sets
one bone's angles at one key by number; this is a screen to pose a man by hand.

**How it works.** *Keyframe editor* in the Models editor's Animations tab opens the action on
the whole window: the model, a timeline under it, a panel beside it. Pull a hand, a foot, the
hips; the pose is a key at that frame, and the frames between keys are filled in.

* **Three ways to start.** *The action* keeps the motion and lays the keys over it as
  differences, eased in from the keys around them (a first key gets a key of no change at each
  end). *Its key poses* turns the motion into as few keys as follow it: within 18, 8 or 3 cm
  (*Few keys*, *Some*, *Many*), a fast attack of 33 frames in 10, 16 or 25. *One pose* starts
  from the pose on the screen, for a new animation.
* **Two sets of handles, one skeleton.** *IK rig*: the card maker's controllers (hips, chest,
  head, shoulders, hands, elbows, feet, knees). *Bones*: every joint. Both write the same bone
  turns. The kit's own armature is not used for dragging, because an action cannot be read back
  into it: the limbs are solved on the mod's skeleton, so opening an action and touching
  nothing gives the same action back. The kit's rigs and their 212 poses come in as poses.
* **IK between the keys too.** A foot (or hand) that is *kept in place* has its place in the
  world filled in between keys and its limb solved to it on every frame, so a planted foot
  does not slide while the hips move.
* **Both hands on the weapon.** The left hand's place on the weapon is filled in between its
  keys and its arm solved to it on every frame, so it goes wherever the right hand and the
  weapon go.
* **The weapon.** Where a model hangs its weapon on the weapon's own bone (all six vanilla
  skeletons looked at, about one DaC model in twenty), that bone can be pulled and turned too.
  It is saved to the weapon's skeleton, in the man's slot: its `default` is left alone. Else the
  weapon is part of the hand, and the panel says so.
* **Curves** (149q), asked for by the user on 2026-12-27: "curves that you can edit for how fast slow the
  interpolation is". *Curves* opens a strip under the timeline, on its frames, for the row picked (its
  name clicked, or one of its keys): each stretch between two keys from the bottom line to the top one,
  a dot a frame. The stretch picked has a handle at each end; pulled, its key has a curve of its own
  (`e: [x1, y1, x2, y2]`, as in CSS), which may overshoot. A smooth stretch is measured and its handles
  begin on that. A key put on a curve cuts it in two and changes nothing. It can be pulled while it plays.
* **A bone linked to another for a while** (149p), asked for by the user on 2026-12-27: "temporarily link
  bones to another ... like it is parented to that bone until you unlink it", and "keyframeable". Pick a
  handle, pick the bone (or the ground), *Link*: a key on a row of its own, *Link: Weapon*, and *Unlink*
  is another. Nothing jumps when it is linked; unlinked it goes back to its own motion over 4 frames,
  or as many as asked, 0 for at once. Pulled while it is linked it gets a key there too, and moves
  between the two places on the other bone. A hand or a foot takes its arm or leg along by IK; any
  other bone goes there whole, place and all. The hips and the inside of a limb cannot be linked, and
  what would go round in a circle is not offered.
* **A weapon hidden for a while** (149p): *Hide weapon* and *Show weapon*, keys on *Hide: Weapon*. It
  goes 100 m straight down in the world; the older button in the Animation panel goes down in the
  hand's own axes, for the whole action. Only a weapon with a bone of its own, like the link.
* **A rider and his mount** are two clips on one screen, each with its own keys and Undo, saved
  each to its own skeleton.
* **One implementation.** The page fills the frames in and sends them whole (`edits.baked`);
  `animedit` puts them in, and `animslot` packs, retimes the hit and the sounds, backs up,
  logs and undoes as for every other edit.

| Piece | What | State |
|---|---|---|
| 149a | `akcore.js`: parts, filling in, the limbs' IK, keeping in place, key poses out of a motion, mirror; run under node | built 2026-12-26 |
| 149b | `akedit.js`: the screen, handles, rings, timeline, keys, undo, a draft kept in the browser | built 2026-12-26 |
| 149c | `edits.baked`; saved over the action, onto another one or into an empty slot | built 2026-12-26 |
| 149d | The kit's poses, mirror, copy and paste | built 2026-12-26 |
| 149e | The hit and the sounds dragged on the timeline; two hands on one weapon; the keys before and after shown faint | built 2026-12-26 |
| 149f | A rider on his mount while he is posed, the mount's own handles; weapon bones | built 2026-12-26 |
| 149g | Keys kept as a project on the disk, to reopen or share; another action joined on after this one | built 2026-12-26 |
| 149h | Seen in the game: an action changed, and a new one in an empty slot | seen 2026-12-26 in M2EX |
| 149i | The kitbasher in the same screen: the skeleton's slots on the left, another skeleton's on the right, both played side by side, the swaps kept as a list and written as one job | built 2026-12-26 |
| 149j | The slots by category, what is missing among them, and what the game cannot do without (`slotneeds.py`): such a slot is not emptied | built 2026-12-26 |
| 149k | Bones paired up by the body where the names differ, an extra or a missing one made up for (`animmatch.py`) | built 2026-12-26 |
| 149l | A timeline under each of the two, played, stopped and moved together or apart; together the shorter waits for the longer | built 2026-12-26 |
| 149m | What a skeleton stores about its slots, its speeds and the tables of its attacks and defends, made anew on every change (`skeltables.py`); kits from before are put right when the mod is read | built 2026-12-27 |
| 149n | The list of what crashes the game tried in battles on M2TWEOP, a slot at a time and then together, and corrected | seen 2026-12-27 |
| 149o | *Keyframe editor* and *Swap animations* only with *Opt into beta features* ticked, by the user "for now"; without it the Animations tab has the kit panel it had before | built 2026-12-27 |
| 149p | A bone linked to another for a while, a weapon hidden for a while, both by keys on the timeline | seen 2026-12-27 in M2EX |
| 149q | Curves of a key's own, pulled into shape under the timeline | built 2026-12-27 |
| 149r | A copied pose kept when another action is opened, and only the picked part or bone of it pasted (skorpio10, Discord) | built 2026-12-28 |
| 149s | The action's own keys shown on the timeline, behind those made in the editor | built 2026-12-28 |

**Swapping (149i to k)**, asked for by the user on 2026-12-26: "see like the slots and swap it with
an animation from another skeleton and it should be able to preview side by side and replace",
the slots in categories with what is missing ("there is probably a list of essential animations
... i dont want crashes"), and "auto conversion of bones" between naming schemes.

* *Swap* beside *Keyframes*. A slot picked on the left, a skeleton of this mod, another or the base
  game on the right: its action of the same name plays beside the man at once, or any other one
  picked, or all of them taken together. A rider beside sits on a mount of his own; the mount's
  slots are swapped the same way. *Change it with keyframes first* puts the new motion under the keys.
* The swaps go into the skeleton itself, a new one the model then plays, or an earlier kit
  (`animkit.plan_kit`). A skeleton that is no kit keeps its block in `descr_skeleton.txt` but for
  the lines of the slots changed (`animloose.set_lines`).
* The blow lands where the new animation lands it, unless another frame is typed.
* What crashes the game was read off what it plays without asking whether it is there, and held
  against the 530 skeletons of vanilla and Divide and Conquer: 13 have a gap. Two are worn by
  units, Divide and Conquer's `EUR_Dwarf_Mace` and `EUR_Dwarf_Flail`: no `climb_down`.
* Seen in a battle in M2EX: Highland Nobles on 56 actions of a troll whose bones have other names,
  Mailed Knights' horses on 38 of a camel's, standing, walking, running, charging, fighting.
* Seen in two battles on M2TWEOP, on a throwaway copy of Divide and Conquer: 434 actions swapped on
  six skeletons, in the first battle every regiment of both sides on one of them, spearmen with a
  skeleton of other bone names and horses with a camel's among them. With `charge_attack` and
  `charge_jump_attack` emptied past the check the game closed as the men charged, twice out of
  twice (`charge_attack` alone is enough, 2026-12-27).
* Seen in sieges on both: walls taken by ladder and tower and left again the same way, a gate broken
  by a ram, engines pushed, loaded and fired, all with a troll's, a dwarf's, a goblin's and a
  bowman's actions. With `climb_up` emptied both games closed as the first men took the ladder;
  M2EX without `climb_down` as they were sent down again.
* Two faults the sieges showed. A troll's push put on a man pulled his head off his neck: its
  skeleton rests the head 40 cm forward, the action holds it straight up, and the difference was
  carried over. A bone held off its rest from first to last now sits at the new body's own rest
  (`animslot.own_place`); 217 of Divide and Conquer's 430 skeletons have such an action. And a crew
  without `push` was said to crash the game: it does not, in either; the men stand and slide along,
  so the list now says that, also of crews that load but cannot push (Divide and Conquer's Dourhand
  catapults). A catapult without its crew's loading actions still shoots.

**What crashes the game (149m and n)**, tried on 2026-12-27 because the user asked for the rest of
the list, one slot at a time first and then "additively": about 80 battles on a throwaway copy of Divide
and Conquer on M2TWEOP, most of them of ten regiments that stand, walk, run, shoot, charge, fight,
back out and run away; about 35 in M2EX.

* **The tables behind the slots.** Four of five skeletons stripped to the list closed the original
  game, though every slot on it was filled. A skeleton stores a table of its attacks and one of its
  defends behind its slots, made when the pack was built, and the game fights by those: a block
  taken out was still reached for. A blow put into an empty slot was in no table, so never struck,
  and a new walk kept the old one's speed. All of it is made anew now, held to the 644 skeletons of
  vanilla, Divide and Conquer and Big Map, which come out byte for byte. With it the same four went
  through the whole battle.
* **Kits already made.** Every kit since v2.5.0 kept its base's tables. The preset *Relentless, no
  blocking* takes twelve blocks out, so it closed the original game in the unit's first fight (M2EX
  leaves the block out). The kits in the Log are put right when their mod is read: one job, told
  once, undone like any other, and not made again after that.
* **What must stay.** `stand_a_idle`, setting off from a stand, from the other ways of standing and
  from the ready stance, the charge blow, the three actions of a bow, a braced pike setting off,
  `climb_up`, `climb_down` and `stand_a_to_climb_down`: each closed the game when it was missing.
* **The walk and the run** close nothing when they are missing, but the unit does not move: one metre
  in 35 seconds, measured, where the others went 55. They stay as well, and the reason says so.
* **What may go.** Coming to a stop, every attack, every defend, and either half of an attack, all of
  them at once and 183 of a swordsman's 206 slots with them. Ten skeletons stripped like that, foot,
  bows, pikes, horses and riders, went through a whole battle side by side, and four through a siege,
  up the ladder and down again. A man with one attack fights with it, one
  with none stands there.
* **One battle proves little.** `stand_b_to_walk` and `stand_c_to_walk` got through the usual battle
  and closed the game in one of six long stands. So `ready_to_retreat`, `ready_to_charge`, `stand_b_to_run`,
  `stand_c_to_run`, a horse's `stand_a_to_charge` and the pike's `intermediate_brace_stand_to_combat_jog`
  stay on the list though they got through: they are ways of setting off as well, and every one of
  those that closed the game did it at the same address.
* **Told from a crash report.** The `Address:` line in `reports/report-*.txt` of the game's folder
  (Steam's `medieval2.exe`) says what was missing: `007F1D8D` a way of setting off, `007CC446` a
  defend, `007E595C` a rider's defend, `007EAA31` an attack, `007D1ACC` the charge blow, `007CFF24`
  readying a bow, `0077761C` holding it, `00777636` letting go, `007F3EFB` climbing down, `007DCF4F`
  stepping onto the ladder from above, `0092D4F8` `stand_a_idle`.
* **Elephants**, and all that is one to the game (mumakil, warg packs, balrogs). Raised by a modder:
  they need attacks of their own. They have three. Mumakil against warg packs and foot went on to the
  end without any of the three, and stripped. At a siege engine the game waits for the frame the head
  or the foot comes down, there or not, so `attack_mid_high_1` and `attack_mid_low_1` stay on the
  list; the crash itself was not seen, for in five sieges the beasts went for the crews and hardly
  touched an engine. Medieval II's elephants do not attack gates, Rome's did.
* M2EX closes only without `stand_a_idle`, `climb_up` and `climb_down`; the list is the original's.
* A captain's signals and the cheering are asked for first. No unit of Divide and Conquer or of the
  plain game has war dogs; their skeleton falls under the elephants' rule.

**Where the game puts a weapon** (149p). The first battle with a linked sword had it 74 cm out to the
man's side in place of down at his hip. The game turns the place a weapon's action keys before it hangs
the bone on the hand: x and z for the first bone after the hand, y and z for the ones after it, in the
original and in M2EX alike; turns, and the rest place of a bone with no such keys, it takes as they are.
The viewer now shows a weapon where the game will, and the editor keys it so that it is there
(`animview.weapon_place`). No weapon of the plain game keys the first bone's place, which is why it
never showed; it is also why the swords of 128h sat off the fist. Only the first bone's rule was seen
in the game: the crossbow is the one weapon with keys on its second, and nothing hangs there.

Seen in a battle in M2EX the same way: a sword that stays at the hip while the hand goes up, hidden for
a second, and a head that goes along with the left hand. Not on M2TWEOP.

Seen in a battle in M2EX, on a throwaway mod made from the plain game: Highland Nobles with a
changed idle and a taunt made from one pose in the empty `taunt_3`, Mailed Knights with a raised
shield, a lance tilted in the hand and horses bowing their heads. Not seen in the game: a
moved hit or sound, and two actions joined.

## Dismounted men keep the lance in hand - found 2026-12-25

In M2EX a unit with `dismount_as` fights on foot with the named unit's weapon and
skeleton but is drawn with its own model, so vanilla's Mailed Knights stand there
with their lances and a swordsman's stance. The Unit Editor's note on *On foot:
fights as* says the riders take that unit's weapons, which reads as if it showed.
To do: try `dismount_model` with the foot unit's model in the game; if that draws
it, offer it beside *On foot: fights as*, and reword the note either way.

## Scenery Studio - only if the user wants it

Left over from Phase 143 (built 2026-12-24, write-up in
`ROADMAP_ARCHIVE.md`). Unique city, port,
fort, resource and watchtower models placed on the campaign map in 3D, shown
in the game by a script through M2EX's `game.models` calls. His biggest
addition, about 14,000 lines. Start with one custom city seen in the game.

## Phase 119 - Keyforce Tools ported, through a hidden Blender

The user's Keyforce Tools add-on (Blender 5.2; source, docs and tuning
history in `Keyforce\` beside the EUR unit exports: `README.md`, `STATE.md`,
`ROADMAP.md`, `CONVENTIONS.md`) imports TpacTool gallery exports (FBX +
`_d`/`_s`/`_n` DDS) and bakes one lit colour texture per source texture
with Cycles. That look was tuned for weeks against the user's SimpleBake
references and approved, so **locked (the user, 2026-11-14):** the toolkit
runs the add-on's own code in a hidden Blender, unchanged, rather than a
rewrite; the Blender-free bakes stay `armlit` (project objects) and
`pbrbake` (texture files). The UI lives in Armory Studio's Pre-render panel.
"Bake" here is the pre-rendered texture, never an atlas (the export packs
those).

* **119a - Import + Automatic Bake of an export folder. Done 2026-11-14,
  in v2.4.14.** `vendor/keyforce/keyforce_tools.py` (the add-on, v1.17.1,
  byte for byte), `vendor/keyforce/kf_job.py` (runs in Blender: import, World
  = Match Material Preview, the recommended settings, the add-on's bake,
  `progress.json` / `result.json`), `unittransfer/keyforce.py` (finds Blender:
  the `blender_path` setting, else the newest under Program Files; one hidden,
  below-normal Blender per job with `CREATE_NO_WINDOW`; status; stop),
  `/api/armory/keyforce/{start,status,stop,blender}`, Pre-render panel > *Bake
  a TpacTool export (Blender)...* (`kf*` in `armlit.js`: folder, LOD, size,
  progress bar, Stop). Output: `<folder>/Pre-rendered/<source texture>.png`,
  as the add-on writes it. Verified: Uruk at 1024 through `keyforce.start`,
  8 textures in 186 s on the GTX 1650, every one within 1/255 of the add-on's
  own v1.16.0 bakes (`Keyforce\Uruk\Bake check 2026-11-14 v1.16.0\png`),
  alpha identical; again on 2026-11-20 on Black Numenor (bracer_b, chest_b and
  gloves at LOD0, 1024): `keyforce.start` against the add-on's own Automatic
  Bake (v1.17.1, through its operators), all three within 1/255, alpha
  identical; `tests/test_keyforce.py` 13/13 (15/15 with
  `KEYFORCE_REAL=<export folder>`, a real bake; run on Rohan); the dialog
  in the app found Blender 5.2, showed progress and stopped a bake.
  Stop says "The bake was stopped." since 2026-12-23.
* **119b - Manual Bake settings. Done 2026-11-14, in v2.4.14.** The dialog's
  *Manual Bake settings* fold: Lighting (World, Ambient, World on metal,
  Surround lights, Suns on cloth & leather, Light tilt, Key light, Direction,
  Height, Softness, Shadows, Light floor), Quality (Samples, Margin, Denoise,
  Bounce light, Scene colour management), Dedupe & Spread (Match, Precision,
  Tolerance, Move UVs into 0-1), *Reset to recommended*. Schema
  `keyforce.ADVANCED` (angles in degrees); only keys the add-on's Automatic
  Bake sets (`RECOMMENDED_KEYS`), and `test_keyforce` checks every default
  against the vendored add-on's own. Blender clamps every value again to the
  add-on's property limits (`vendor/keyforce/kf_settings.py`, shared by both
  job scripts). Verified: an override (World City, Tilt 0, 8 samples) changes
  the bake (mean 2.1/255 on the Uruk helmet); unknown keys are dropped; the
  fold drawn in the app (15 sliders, 3 choices, 5 boxes, all labelled).
* **119c - Baked textures onto the export. Done 2026-11-14, in v2.4.14.**
  *Write a .glb* (on by default): after the bake the meshes wear the baked
  colour and the `_m2_norm` normal (the add-on's `apply_baked`) and go out,
  with their armature, as `<out>/<folder name>.glb`. Verified: Rohan, the
  `.glb` wears all 12 baked textures; Uruk's helmet `.glb` read by
  `armory.read_external` with its baked texture and its skin (2 bones).
* **119d - The Armory's own objects through Cycles. Done 2026-11-14,
  in v2.4.14.** Pre-render panel > *Bake in Blender (Cycles)*:
  `keyforce.start_objects` takes `armlit.gather`'s jobs (pulled out of
  `armlit.bake_objects`, unchanged; `test_armlit` passes), writes per colour
  texture the mesh arrays and the maps under the add-on's names (`c<k>`,
  `_s`, `_n` for a Bannerlord map, else `_m2_norm`; a file Blender reads goes
  as it is, a game `.texture` decoded; a two-channel normal not in a `.dds`
  gets its blue back), and `vendor/keyforce/kf_objects.py` builds one mesh
  per object (game y up -> z up, custom normals) with the add-on's material
  and bakes it. The result lands in `sheets/lit/<name>_cycles_<tag>.png` at
  the source's size with its `_norm.png`, and the objects wear it as
  `armLitRun` does (`armLitApply`, shared). Uses the export dialog's Manual
  Bake settings. Verified: the Uruk helmet as an Armory object (its `.glb`
  over the original `_d/_s/_n` DDS), 22 s, mean 62.8 against 69.1 of the
  add-on's own bake of the export (same layout; not identical: the Armory's
  mesh, baked at 1024 then compared at 512). Found on the way: with the
  toolkit's decoding of a BC5 `_n.dds` (blue empty) it baked 3x too dark;
  hence Blender reads the `.dds` itself. An object on two sheets is
  baked since 2026-12-23 (118). Not yet: the game's own `.texture` normal sheets are read as
  `_m2_norm` on the strength of the add-on's convention, not checked in game.
  Tests for 119a-d: `tests/test_keyforce.py` 25/25 without Blender, 30/30
  with `KEYFORCE_REAL=<export folder>` (real bakes: the export with a `.glb`,
  a project object through Blender), run on Uruk.
* **Not ported:** UV Stacker and UV Fold & Snap are hand work in Blender's
  UV editor, one island at a time; they stay in the add-on.
* **Keeping in step:** the add-on's source is the truth. When it changes,
  copy it over `vendor/keyforce/keyforce_tools.py`; `test_keyforce` fails
  while the two differ (on a machine that has the source). The source is
  `Keyforce\Scripts\keyforce_tools.py` since 2026-11-15; the test looked at
  the old path and skipped until 2026-11-20, when the vendored v1.16.0 was
  brought up to v1.17.1 (only the UV tools changed; the bake is the same), and
  2026-12-23, when it went to v1.27.0: the same bake at the same settings (one
  Minas Ithilien texture, within 1/255), with the add-on's new default of
  Shadows 0.5. Its Brightness setting is not offered in the dialog.

## Phase 129 - card maker presets, many cards at once, and their gallery

Asked 2026-11-27 (the user: "create presets based on the most common
skeletons that will reuse pose, lighting, camera position and all for the unit
card maker as well as ability to make multiple based on faction/culture as
required and ability to apply them on multiple units or entire factions at
once. It will then show in gallery view all the unit cards and i can then
manually do edits on them"). Left for it on 2026-11-25: "setups per skeleton
type and bulk cards in a gallery".

**Locked:**

* A **preset** is the card's settings a unit does not own: size, pose (the IK
  rig's bones, or the action and its time), camera, model rotation, lights,
  ground, finish, gear, framing. The same set "start from another unit's
  session" copies (`CG_COPY_SKIP` leaves out the parts, copies, texture and
  crew). Presets are kept by the server in `config/armory/card_presets.json`
  (`unittransfer/cardpreset.py`), not the browser, so there can be many and
  they survive a cleared browser.
* A preset is **for** one or more skeletons (the soldier line's first modeldb
  row's primary skeleton, as the game plays it; none ticked is "any"), and
  optionally a culture or a faction. The skeletons offered are the mod's own,
  most units first. A skeleton may have **several presets** (the user, the
  same day: "add multiple presets per skeleton and have it randomize among
  them if user enables that setting ... also ability to use the same presets
  on multiple skeletons too").
* **Which preset a unit gets**, automatically: of the presets whose skeleton,
  culture and faction each match or are "any", the one with its skeleton set
  wins, then its faction, then its culture (`cardpreset.fitting`); of
  equals the first saved, or one at random with the run's *Random* ticked.
  Any preset can still be applied to one card by hand. A unit's
  faction is the one the cards are being made for, else its owners.
* **Many at once**: all units, a faction's, a culture's, or units picked in
  the unit picker; with one named preset (only units on its skeleton, unless
  unticked) or each unit's best. Units that have a card session already are
  left alone unless asked. Each unit is loaded, given the preset, drawn,
  saved as its card (`config/armory/cards/<unit>/`, as Save does) and kept as
  its session, one after another in the page, with progress and Stop.
* The **gallery** shows every unit of the mod with a card session, its saved
  card, its skeleton and preset. A click opens it in the card maker on its
  session for edits by hand; back to the gallery saves the card again.

**Pieces:**

* **129a - presets. Built 2026-11-27.** `cardpreset.py` (load, save, delete, `best`, the mod's
  skeletons by count), `/api/armory/card_presets` and `/save`, `/delete`; the
  unit list carries each unit's skeleton and culture; the card maker's
  Presets section: save the card's settings as a preset for a skeleton,
  culture and faction, apply one to the card shown, delete.
* **129b - many cards at once. Built 2026-11-27.** `/api/armory/card_presets/plan` (the units of
  a target and each one's preset), the Make cards panel, the run with
  progress and Stop.
* **129c - the gallery. Built 2026-11-27.** The card maker's Gallery view, the saved card
  served by `/api/armory/cards/png`, a tile opening the unit's session, Back
  to gallery saving it.
* **129d - into the mod. Built 2026-11-27.** The gallery's *Into the mod (n)*:
  the cards it shows (its filter applies), each sent through the edit door as
  the Save menu's default (`card_src` or `info_src` only: every owner's folder
  and the mercenaries'), checked first with `/api/edit/plan`, written on
  *Write n cards*, one Log entry and one Undo per unit. A card never saved is
  named and left out. `POST /api/armory/cards/paths` gives each card's .tga
  (`cardpreset.saved_card(ext=".tga")`). Looked at in the app on DaC: two
  cards checked; Write not pressed.

Not yet decided: one unit's card made for two factions with different
textures (one card file per unit today).

## Phase 128 - weapon-bone animations and skeleton kitbashing, what is left

Asked 2026-11-23 for a modder's Star Wars mod: lightsaber blades that vanish
in idle and walk, by animating `bone_weapon01` in the weapon animation
`descr_skeleton.txt` names. GOAT 1.1 cannot: its .ms3d to .cas step
(`ms3dJointSection.makecasBoneSection`) stops at the first bone whose name has
"weapon" or "shield" in it (a `break`, case-sensitive), and `animextract` then
writes the original parent table over fewer node records. Then the user asked
for kitbashing: a skeleton built from slots of other skeletons, with bones
forced to match, slots removed, and a preview.

Built 2026-11-24, on master since then:

* **128a, the converter.** `unittransfer/animconvert.py`, a command line
  (`python -m unittransfer.animconvert to-cas | to-ms3d | hide | info`):
  .ms3d to .cas keeping every bone, weapon and shield bones included, with the
  original .cas as `--template`; `--keep` and `--all-bones` for bones the
  template has not got; `hide` moves a bone 100 m at every key, since a .cas
  has no scale track. `casanim.write_anim` now writes the header's size field
  (byte 42). `tests/test_animconvert.py` 35/35: DaC's walk, weapon pose and
  ram, vanilla's packed weapon animations, out to .ms3d and back.
* **128b, the kit engine.** `unittransfer/animkit.py`: a new skeleton, a copy
  of a base, slots taken from any skeleton, slot and mod, matched by name plus
  a bone map, slots cleared (never `default`), one job and one Undo, kept
  rebuildable. `POST /api/model/skeleton/kit_plan | kit_preview | kit_apply`,
  `GET /api/model/slot_names`. `tests/test_animkit.py` 31/31 on small packs
  cut from DaC and vanilla.
* **128c, the panel.** Model viewer > Animation > *Kitbash a new skeleton
  from ...* (`v3anim.js`, `v3AnimKit*`): name, the changes with Preview and
  remove, an add row (slot, mod or clear, skeleton, its slot, bone map),
  Check and Write. Looked at in the app on DaC's `orc_band`: MTW2_Mace's walk
  and lotr_troll's run (mapped `bone_E_platform=bone_pelvis`) previewed and
  planned; Write not pressed. Strings in all seven started languages.
* **128f, the converter in the app.** *Load .ms3d* under the slot list, or
  an .ms3d dropped on the list: converted onto the slot's own action as the
  template (`animslot.from_ms3d`, `plan_edit(ms3d=...)`), weapon and shield
  bones kept, bones the file lacks held at their bind pose and named. It plays
  in the slot and opens in the editor, and Save puts it into the pack as any
  edit does. Beside each weapon skeleton: *Hide <bone>*, the editor's new
  `hide` edit (`animedit`, through `animconvert.hide_bone`) saved into the
  action that weapon plays, and an .ms3d dropped on the weapon line goes
  straight into that action. `tests/test_animslot_ms3d.py` 28/28 on a small
  pack cut from DaC (MTW2_Mace and `mtw2_2hswordsman_primary`). Looked at in
  the app on `orc_band`: the Hide plan for MTW2_Spear_primary's idle and a
  two-joint .ms3d played and planned; Write not pressed.
* **128g, the kit, next steps.** The panel's *Kit* picker adds to a kit made
  earlier (`plan_kit(extend=True)`: the skeleton entry written again in place,
  its `descr_skeleton.txt` block replaced by `animloose.replace_block`);
  *Then* points the model entry being viewed at the kit
  (`animslot.point_entry`, shared with the port); the bone map is picked a
  pair at a time from the two skeletons' bone lists
  (`GET /api/model/skeleton_bones`); a change can set the slot's impact frame
  and turn limits. `GET /api/model/kit_names` lists the kits from the
  transfer log. `tests/test_animkit.py` 50/50. Looked at in the app: lotr_troll's
  idle, `bone_E_platform` mapped to `bone_pelvis`, impact 7, turns -40 to 40,
  `orc_band` pointed at the kit, planned; Write not pressed.

Still to do:

* **128d, animations in from other tools: glb first. Built 2026-11-27.**
  Decided by the user: an animation comes in as a **.glb** (glTF 2.0, a
  skin's joints and their translation and rotation channels, as Blender and
  the toolkit's export write them), the main door; **.dae** (COLLADA 1.4,
  whole-matrix channels or translate, rotate and scale nodes) and **.ms3d**
  are kept for older tools. `unittransfer/animimport.py` reads the first two
  into MilkShape joints on the slot's own action, so all three go through
  `animslot.from_ms3d` and `ms3d_to_anim` as 128f did; the page's *Load
  animation* and the drops on the list and the weapon lines take any of them.
  The axes are measured, never assumed: every signed permutation of X, Y, Z is
  tried and the one that puts the file's rest pivots on the skeleton's wins,
  with one scale for other units (an Armature node's own scale taken out
  first). A first frame that is the rest pose for every bone is an exporter's
  rest frame and is left out; the plan says so. Checked against DaC's
  MTW2_Mace stand_a_idle: the modder's sample .dae (Z up, Y and Z swapped, a
  rest frame, 42 frames) comes back on every key (rotation 6e-8, position
  2e-7); a toolkit-style .glb and one in centimetres under a scaled Armature
  the same. `tests/test_animimport.py` 11/11. The modder's sample .dae and
  .ms3d previewed and planned on DaC's MTW2_Mace through the routes; Write
  not pressed.
* **128h, a weapon hidden at rest (asked 2026-11-28; built 2026-11-28/29, the user's verdict in the game: "perfect").** Seen in the game
  on 128e's test: *Hide* moved `bone_weapon01`, but the unit's sword was
  weighted to `bone_rhand`, so nothing vanished. A modder's working method
  (shared by the user, from Makanyane): the weapon part weighted to
  `bone_weapon01`, the bone's rest place and the part both moved far away
  (-50, -50 m), so the weapon is hidden wherever no weapon animation brings
  it back, death included (death actions do not take weapon animations
  well); the actions that show it move the bone back by +50, +50. Found in
  the packs: a weapon skeleton's first bone is the hand at its world rest
  place, `bone_weapon01` its child; each packed bone carries its pivot and a
  3x4 inverse rest matrix (translation = minus the world rest place); packed
  position keys are absolute. So, one job and one Undo per unit: a copy of
  each LOD with the chosen parts weighted wholly to `bone_weapon01` and moved
  by d; a copy of the weapon skeleton with that bone's pivot moved by d and
  its matrix by -d, every action that keys the bone's position shifted with
  it, and the chosen actions (default: the attacks) given a weapon animation
  that brings it back by -d; the model entry pointed at both copies. Test
  unit: 128e's Golden Hall Swordsmen, sword shown only when they fight.
  Built: `unittransfer/weaponrest.py` (`parts`, `rebind`, `plan`), riding
  `animkit.plan_kit(allow_none=True)` and a kit's new `extra_files` (the
  model copies, `<lod>_wbone.mesh`), so `apply_kit` writes it all as one job.
  Each action is packed again the way its own entry was (with or without
  root deltas: a weapon skeleton's stand idle often shares its default's).
  `tests/test_weaponrest.py` 19/19, planned on DaC's `castamir`. Written into
  DaC: `rohan_royal_swordsmen` on `ut128h_golden_hall_sword`, its
  `primaryactive0` on `bone_weapon01`, 36 attack and defend actions showing
  it. Seen in the game 2026-11-28: hidden at rest and shown in a fight as
  meant, but the swords sat a little off the fist, and bare in a charge or a
  brace. So a part that followed the hand now has the bone rest on the hand
  itself (pivot 0 + d): the game evidently does not turn a weapon bone's
  8.5 cm pivot with the hand. And charge and brace show it too
  (`SHOW_FAMILIES`, `show_slots`); written again, 40 actions. Then the
  engaged stance between strikes (`ready` and its idles and turns), the
  steps in a melee and the moves into and out of one (`SHOW_NAMES`):
  80 actions. The user: "perfect". The panel, 2026-11-29: *Hide at
  rest...* beside each weapon skeleton the model viewer plays (`v3Rest*` in
  `v3anim.js`): the model's parts with the bone each follows (the
  `primaryactive`/`secondaryactive` ones ticked), the actions to show it in
  (attacking, defending, charging, braced, the ready stance and melee
  steps), the distance, the new skeleton's name; Check, then Write as one
  job. Routes `GET /api/model/weapon_rest/parts`, `POST
  /api/model/weapon_rest/plan | apply`. Tried in the app on DaC's
  `castamir`: planned, 80 actions; Write not pressed.
* **128e, in the game. Settled by 128h, the same unit, which the user called
  "perfect" in the game (closed 2026-12-25).** Golden Hall Swordsmen (`rohan_royal_swordsmen`, Rohan) now plays
  two kits: `ut128e_golden_hall_body` (MTW2_Swordsman, its stand_a_idle the
  modder's vibrosword ready-idle .ms3d through 128d) and
  `ut128e_golden_hall_sword` (MTW2_Sword_Primary, `bone_weapon01` hidden in
  its stand_a_idle). Four Log jobs, Undo in reverse order takes them out.
  Read back: the entry names both kits, the idles are the new ones. Was:
  Needs the game run by the user: a unit whose weapon
  idle has `bone_weapon01` hidden (the *Hide* button) and a unit on a
  kitbashed skeleton, played in a battle. Vanilla's crossbow moves weapon bones
  by position keys, so they should play; not yet seen. Undo in the log puts
  the packs back afterwards.

## Phase 118 - pre-render lighting, what is left

Built 2026-11-12 (`ROADMAP_ARCHIVE.md`).

**Texture files alone, 2026-11-14, in v2.4.14; removed 2026-11-25** (the user wanted two bakes in the
Lighting settings, Light Bake and PBR Bake, and this one deleted). Was (the user: a general baker
"that can bake any pbr material", "should not require blender", textures
only first, the mesh version later). `unittransfer/pbrbake.py`,
`POST /api/armory/pbr_bake`, Pre-render panel > *Bake texture files...*
(`armlit.js`, `pbr*`). Any one map of a set finds the rest by name: colour,
metallic, roughness or gloss, normal (`_normal_gl` / `_normal_dx` read their
own way), AO, opacity, emission, or packed Bannerlord `_s`, ORM/ARM,
metallicRoughness, HDRP mask map. Lit as a flat surface: ambient, its
reflection (metal takes its colour), a key light; no cast shadows. Live
preview at 512, Bake writes `<name>_lit.png` beside the colour map. Tests:
`tests/test_pbrbake.py` 40/40; `test_armlit`, `test_armory_lit_ui.js`,
`test_i18n` 45/45. Tried on three Gondor `_d/_s/_n` sets (about 1.3 s each):
metal shaded, engravings read. Not yet: the dialog looked at in the app;
strings in languages other than English; very glossy rims can clip white
(lower *Shine*). Next, by the user's order: the same from a mesh plus its
textures, with shadows (the Armory's own bake does that for project objects).

Still to do:

* Light Bake seen in the game on a game unit, 2026-12-25. Still to try: a real
  PBR asset with `_s` and `_n` maps, at 2048 and 4096. If bumps read pressed in, the default of
  *Flip normal map green* in `armlit.RANGES` / `ARM_LIT_DEFAULT` is the wrong
  way round for those assets.
* **Done 2026-11-25:** shadows, the spec map and the normal map drawn live.
* **Done 2026-12-23:** an object drawing on two sheets is baked, by Light Bake
  and by the Cycles bake: its sources are stacked on one joined sheet and its UVs
  moved onto it, as Unstack does (`armlit._join`). Still skipped: art repeating
  past a sheet's edge, and in the Cycles bake a `_n` and a `_m2_norm` normal map
  on one object. The live light leaves such an object out until it is baked.
* Objects left unselected that wear the same texture keep the unlit one: each
  bake writes its own file for the objects it was run on.

## Phase 101 - the user's list of 2026-11-03, what a local session finishes

The list came in one message (fourteen items). The ones a cloud session could
build without the mods' own files were built on `claude/vigilant-allen-ymd9dk`
and are written up in `ROADMAP_ARCHIVE.md` under *Phase 101*. Building lines
between mods (Buildings > *From another mod*, `bimOpen`) and a whole faction
from another mod (96f, `factionbring.py`) were already there. What is left needs
installed mods to read, measure or check against:

* **Done 2026-11-14** (the user: "for 101h yes i want to consolidate duplicate
  animations and give the user ability to compare and choose/merge ...
  101k standardize both ... 101l ... make me able to press install to mod
  without pressing preview ... 101m test it yourself"):
  * **101h - duplicate animations** (`packdupes.py`, `web/js/packdupes.js`, Home's
    Animation packs card > *Duplicate animations...*). One path holding different
    animations at one scale: the copies compared (frames, seconds, bones, size,
    and how far each one's rotations are from the copy played), and the one
    picked takes the first copy's place. One animation under several paths
    (every copy the same bytes, scale by scale): merged into one path, every
    skeleton slot and `descr_skeleton.txt` anim line following. One job, written
    by `animpack.write_compacted` (now with `swaps` for rewritten skeletons), the
    Log's Undo and *Forget the old packs* as for 85. `tests/test_packdupes` 14.
    Read on the installs: DaC has no path with two different animations and 598
    groups of one animation under several paths; vanilla and the expansions 23.
    Not built: playing a chosen copy in the 3D viewer (it fetches only the copy
    the game plays).
  * **101k - one armour-tier panel on both screens** (`ugPanel` in
    `modelpicker.js`, through `ugHost()`): the Unit Creator gains *take a unit's
    upgrades* and the searchable *pick an existing entry*; *new entry from a
    tier* is remembered there and set up in the Unit Editor the moment the unit
    is created (one unit at a time; a transfer between mods offers it disabled).
    The editor's own copy is gone. Entry names compare case-blind (vanilla's
    `Feudal_Knights` read as not in the modeldb before).
  * **101l - Install to mod without a bake first.** The user meant Armory
    Studio's export. Step 4 opens once the layout fits; *Show what it writes* and
    *Write into the mod* bake first when nothing is baked (`armExpEnsureBaked`).
  * **101m - tried in the app**: the faction Find box, both armour panels, Copy
    from type, the animation rows on a model card, and 101a's entry list kept
    where it was scrolled on a tick (a DaC unit's seven entries: the dialog, the
    list and the viewer's panes all stay put). **101q's card art was
    broken**: `cardart.py` read a made-up `.sd.xml` layout; it now reads the
    binary `ui/*.sd` through `spritesheet.py` and finds all five pieces on vanilla
    and DaC.
* **101m, left for the user** (needs the game, or a visible window): the 3D
  column following the tiers; Armory's *Show the baked images* and *From the source models*
  normal maps on a real bake, checked in game (if turned parts light the wrong
  way, flip the sign in `armbake.turn_normals`); the new-unit hand-off to the
  Unit Editor, which writes a unit.

## Deferred to a later version, by the user

**How automatic "automatic kitbashing" is** (Phase 95). Asked on 2026-10-06
with three answers offered: (A) random within rules the user sets (a recipe
of allowed parts, colours and a count, rolled into variants), (B) matched to
an existing unit's look (find parts of the same kind across every installed
mod and build variants that still read as that unit), or (C) both, B's
match as the default recipe that A then loosens or tightens; and whether the
result is several models or one model with many variants per slot. The user:
"I think this should be something for later versions store this question for
once we finish setting up everything." So 95 builds the workbench by hand
and leaves the one-button kitbash for a later version; ask this question
again when it comes up.

**Settlement names by the owner's culture** (96e, marked Later by the user on
2026-10-06): a per-culture table of town names, shown when ownership changes.
Check first whether M2TW reads such a table or whether it is a Rome feature.

## Unrated, and the rating is not the reason

**`battle.sd`, `strategy.sd`, `shared.sd`** - the interface skins, 23 archive
documents between them and a dedicated editor already in the archive
(`m2_sd_editor`). It was left unrated and it is the one row on the ballot that
argued against itself: this is GUI skinning rather than mod data. It stays here
so the decision is recorded rather than rediscovered.
**2026-11-02**: the pictures came in with 96f's *Menu sheets* (see major III); the layout stays out, since
it is compiled into the game rather than read from a file.

---

# How this file is kept

## The audit itself

`docs/upstream/REFERENCE_GAPS.md` holds the full write-up of all fifty-one items - what
each one is, where the reference implements it, what was verified against this
repo, and what it would cost. Every phase above names the ids it closes; the
audit is where the reasoning behind each id lives.

The classification is also live at the triage board published 2026-09-05, which
holds the priority per item in its own store. If the audit and this file ever
disagree, this file is the plan and the audit is the evidence.

---
## Explicitly out of scope for V2 and V3 (future expansion only)

Script editor (eventual Scratch-style block UI for faction events), Animations,
Unit Card Generator, Goat Tools, LUA Scripts, New Map Editor, Export/validation
dashboard. Tracked in `docs/upstream/PORT_MANIFEST.json` as `out-of-scope`; nothing in
V2 or V3.0.0 may depend on them.

**Reclassified 2026-09-03.** These were in the same bucket and are now scheduled
rather than excluded: `OsmBackground`, `OsmRegionSearch` and
`CoastlineTracer` move to **Phase 25**; `OverlayMapGenerator`,
`BboxLayerGenerator`, `FeaturesLayerGenerator`, `autoGroundTypes` and the
Köppen / land-cover fetchers move to **Phase 27**. Re-triage them in
`docs/upstream/PORT_MANIFEST.json` when Phase 25 starts. `LuaAiAssistant`,
`ScriptAIAssistant` and `SymbolGenerator` are **not** reclassified - they are
the AI/autogenerate rule and stay a permanent no.

**Reclassified again.** *Animations* became Phases 77-86 (2026-09-23), and the
*New Map Editor* became Phase 87 (2026-09-25, done). The *Script editor*
became 96e1 (2026-10-06, a WHEN / IF / DO builder). Major VI (2026-11-15,
scoped) is Lua run over the toolkit's own data from a command line, which is
not the reference tool's *LUA Scripts* module; that row stays as it is.

---
## The four documents, and what goes where

These four are about the work; the ones about the code (architecture, modules,
API, contributing) are listed in `README.md` beside this file. Each has exactly
one job. This split was made on 2026-09-05
because `ROADMAP.md` had reached 3,031 lines and `STATE.md` 2,094, and a fresh
session was reading both in full to find one sentence.

| File | Holds | Grows |
|---|---|---|
| `ROADMAP.md` | locked decisions, phase index, the map-format reference, the schedule of what is left | only when work is added or a decision is locked |
| `ROADMAP_ARCHIVE.md` | the write-up of every finished phase | when a phase finishes and is moved out of the backlog |
| `STATE.md` | where the project is **right now**, under 100 lines | rewritten, never appended to |
| `STATE_ARCHIVE.md` | the dated session log, newest first | one section per session |

The rule that keeps this working: **when a phase is finished, its write-up moves
to `ROADMAP_ARCHIVE.md` and its entry leaves the backlog in the same commit.** A
phase marked done but still sitting in the roadmap is how the old file got to
3,000 lines.

---

## STATE.md contract

`STATE.md` is the first thing a fresh session reads and the last
thing a working session writes. Format - exactly these sections, in order,
**total length under 100 lines**, which `tests/test_docs.py` checks since
2026-12-25, when it had grown to 2,665. (That number was ~60 until 2026-09-05, when
Phases 18-27 were scoped and the Phase status table gained a row per scoped-but-
unbuilt group. The bound is one screenful of scrolling, not a line count for its
own sake; if it is being fought, the thing to cut is duplication of ROADMAP.md,
which is what the Next up section is for.)

```markdown
# STATE - Medieval 2 GUI Toolkit
_Updated: YYYY-MM-DD · vX.Y.Z · after <what this session did>_

## Next up
One imperative sentence: the exact next action (phase + step).

## Uncut since vX.Y.Z
What is on master and not released, one line each.

## Phase status
| Phase | Status | Note |
|---|---|---|
Only phases that are in-progress, blocked, scoped-but-unstarted, or the newest
done one. Status ∈ {done, in-progress, blocked, scoped}. One row per phase or
per contiguous group of them, one short note. Finished phases live in
ROADMAP_ARCHIVE.md, not here.

## In-progress detail
Exact stopping point when a phase is mid-flight: files half-edited, failing
tests, the next concrete step. "Clean." when nothing is mid-flight.

## Read first
2–5 paths a fresh session must read before acting (ROADMAP.md is implied).

## Upstream
reference-tool reviewed SHA + date; "sync overdue" flag if >2 weeks old.

## Decisions
Append-only, dated, one line each. Prune into ROADMAP's Locked decisions when
a decision graduates, and into STATE_ARCHIVE.md when the list passes ~10.
```

Rules: update it even for partial sessions (that is its whole point); never let
it exceed a screen - the session write-up goes in `STATE_ARCHIVE.md`, the
reasoning goes in `docs/upstream/` notes or the roadmap, not here; phase exit criteria
live in `ROADMAP.md` only, `STATE.md` just points at them.

**Writing a session up.** At the end of a session, put the "what this session
did" section at the **top** of `STATE_ARCHIVE.md`, dated, and leave `STATE.md`
holding only the six sections above. The old habit of prepending each session's
section to `STATE.md` itself is what took it to 2,094 lines.
