# STATE - Medieval 2 GUI Toolkit
_Updated: 2026-12-27 - v2.5.6 is the current release (2026-12-21); everything since is uncut on `master`._

Where the work stands now, and nothing else. It is rewritten, never appended to: a
session's write-up goes to the top of `STATE_ARCHIVE.md`. `tests/test_docs.py` holds
this file under 100 lines.

## Next up
The release, a v2.6 (the user, 2026-12-27), with an experimental exe of the toolkit. Waiting for it: #23, #24, #25, the
Discord suggestions and two people with blank 3D views (*Blank 3D views*, `ROADMAP.md`).

## Uncut since v2.5.6
Write-ups are in `ROADMAP_ARCHIVE.md` (phases) and `STATE_ARCHIVE.md` (the rest).

- **The audit of 2026-12-25**: the server answers only its own page (`origin.py`),
  `server.py` split into `routes/`, a lighter launcher, the documents reorganised, tests
  that skip by name what is not installed.
- **Discord, 2026-12-25**: a Packed files screen and *Unpack into this mod*; unit filters
  by attribute, weapon attribute and formation; charge distance, attributes and words in
  Bulk stats.
- **Files fetch themselves, 2026-12-25**: what a mod does not ship is read from its own
  archives, the game's unpacked `data/` or the game's archives, in that order, and no text
  asks anybody to unpack. Copying, bringing and renaming a faction take its pictures and
  lists from there too; a rename now moves all its pictures and follows the banner list.
- **A damaged modeldb, 2026-12-25** (report #25): a count of models too high is put right
  as the file is read; the errors are translated whole; *Show me the place* on the error
  opens the file at the spot to be mended by hand (`modelspot.py`).
- **Window sizes, 2026-12-25**: every screen and dialog fits from a small laptop or half a
  screen to 4K (there at 150% by itself). It loads again when Windows refuses one of its connections.
- **Discord, 2026-12-26**: every list of units shows them all (they stopped at 400, which hid
  `no_custom` units); *Battle settlements* gives a faction another's towns and castles
  (`settlefaction.py`); PBR maps for M2EX in Armory Studio's bake (`armpbr.py`). Both seen in M2EX.
- **Starting armies, 2026-12-25** (`ownarmies.py`): the starting regiments of units a
  faction does not own, changed to its own together. Asked for on Discord.
- **Rome: Total War, 2026-12-25 to 26** (Rome 1 to 8): with its folder in Settings, Rome,
  Barbarian Invasion and their mods are in the mod list. A mod made from Home is edited like
  any other (units, bulk stats, buildings, traits, ancillaries, factions, texts, regions); the
  game's own folders stay read only. Units go between Rome's mods and both ways between the
  games, riders, elephants and siege engines too, on the other game's moves or their own
  animations. Seen in battles in both games and in a started campaign.
- **Phases 132 to 143**: M2EX Total Mod's and Mylae's work, the unit library, weapon swap,
  map helpers, M2EX add-ons, wider battle settlements, a testudo for any shield unit.
- **After 143, 2026-12-25**: missing trait and ancillary texts added from Health, M2EX's
  `.sd.xml` sheets, part speed and joined actions in the animation editor, undeclared
  province colours given back to their provinces.
- **Seen in M2EX, 2026-12-25**: governor and leader conditions on buildings, all five
  add-ons (faults in four fixed), Dismount (the men keep their lances in hand, open in
  `ROADMAP.md`), the testudo in place of Spear Wall, a widened town and castle, a joined action, Light Bake. **Seen in
  M2TWEOP, 2026-12-25**: the generated testudo, two rows and three, men and dwarves; its settings since 2026-12-26, its simple window and the three ways mixed in one army since 2026-12-27 (archive).
- **Reports #23 and #24**: a faction brought into a mod on M2EX's text models.
- Three suggestions from skorpio10 (pivot axis, bones in the animation editor, texture
  names and folders); PR #2 and #3; undo brings the compiled text back.
- **Groundwork for a Windows program, 2026-12-26** (phase 144, `EXE_PLAN.md`): Undo refuses when
  its backup is gone, a moved `config/` still undoes, card sessions are kept by the server, our
  own DXT5 encoder in place of NVIDIA's files, a leaner Python in the release.
- **3D views, 2026-12-26**: Set, Trim and Speed on a loose animation no longer stop one, and a
  blank one says why, with the card and its driver; a report carries both (`gl3d.js`).
- **The keyframe editor, 2026-12-26** (149), a beta feature by the user's word "for now": in the
  Animations tab, an action posed by hand and the frames between the keys filled in; men, riders,
  mounts, weapons, sounds, projects; since 2026-12-27 speed curves, and a bone linked to another and a
  weapon hidden for a while, by keys. *Swap* beside it: another skeleton's animation put in.
- **Skeleton kits, 2026-12-27** (149m, n), for everyone: a kit fights by its own attacks and defends.
  It kept its base's, so *Relentless, no blocking* (since v2.5.0) closed the original game in the
  first fight; kits made so far are put right by themselves. What a skeleton needs was tried in battles.
- **What a mod runs on, 2026-12-27**: M2TWEOP, M2EX or both, found by itself, two ticks on its card (`modflags.found`).
- **Discord, 2026-12-27**, buildings: the picture in `construction`, a line's name, a tier added or removed, the lines shown for construction bonuses.

## Phase status
| Phase | Status | Note |
|---|---|---|
| 88, the languages | parked | by the user, 2026-12-09; new strings still go into every started language |
| 144 to 148, a Windows program | in-progress | 144 to 146 built; the window and its installer go out as an experiment beside the zip (`EXE_PLAN.md`) |
| 149, the keyframe editor | done, in beta | all of it, seen in both games; what was not seen in the game is under it in `ROADMAP.md` |
| 118, 119, 124, 128 | open ends | listed in `ROADMAP.md` under *What else is open* |

## In-progress detail
Clean.

## Releases
One line, v2.x, `--latest`. A mode still being tested is `beta:true` in `web/js/core.js`,
offered once *Opt into beta features* is ticked in Settings; now that is the Guided
designer, the Lua tab and the keyframe editor with *Swap animations*. How a release is cut is in `RELEASE.md` and nowhere else.

## Read first
- `ARCHITECTURE.md`, then `MODULE_NOTES.md` for the module you are about to change.
- `git fetch origin`: more than one person pushes to `master`. Rebase onto it.
- `main/` is the code root; every path here is relative to it. `main/dev/` never ships.

## Upstream
Mylae's editor compared at `43a21a4` (2026-12-24); the manifest's reviewed SHA is still
cbf962b, with 284 commits and 41 new files not triaged (`dev/reference/upstream_sync.py sync`).

## Decisions
- 2026-12-25: **the package stays flat, `routes/` apart.** Moving 200 modules would break
  every import, test and write-up that names them; `MODULES.md` groups them instead.
- 2026-12-25: **nobody is asked to unpack.** A reader goes through `gamepack.file_for` or
  `Mod.game_or`; a save writes the mod a whole copy of its own.
- 2026-12-25: **a missing mod is a skip with its name, never a failure**, so a red suite
  means something again.
