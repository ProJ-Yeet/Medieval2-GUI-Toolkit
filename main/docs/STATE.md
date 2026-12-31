# STATE - Medieval 2 GUI Toolkit
_Updated: 2026-12-31 - v2.6.0 is the current release (2026-12-27)._

Where the work stands now, and nothing else. It is rewritten, never appended to: a
session's write-up goes to the top of `STATE_ARCHIVE.md`. `tests/test_docs.py` holds
this file under 100 lines.

## Next up
- Reports #23, #24 and #25 are fixed in v2.6.0 and answered; the reporters have not said yet.
- Report #26 (AGO's shields) is mended on master from the same fault in DaC's own units; AGO is not installed here, so its
  men are to be tried by the reporter once it is out.
- What people say of the experimental installer and of the testudo.
- The testudo in M2EX waits for its pull request to be merged; when a build has it, say so in the notes and on Discord.
- The shield wall (Siu, Discord, 2026-12-30): wants its men not to be pushed about. No file of a mod sets that; what to
  offer instead is the user's to say. Report #27 (a crash in Espartan's Big Map) says nothing of when, and the log
  sent with it is of another mod's run (`totalvanillab`), so it shows nothing; ask for one, and see why ours took that one.
- Two people with blank 3D views (*Blank 3D views*, `ROADMAP.md`).

## Uncut since v2.6.0
- Testudo: a shield whose part the mod calls something else (`handatt1`, `cloak`, `kite`), or that is one part with the axe or
  the body, is found by where it hangs and its shape. With none found the unit may have a testudo all the same, and the
  preview says so quietly. Not seen in the game.
- Testudo on M2TWEOP, two reports of Leo on Discord: a unit leaves it also when an order follows the press at once, and it
  stands as far apart as its own entry says until it is formed. A mod that has one gets both by giving it to the unit again.
- Testudo on M2EX: with an engine that closes the ranks only while formed, a unit keeps its own spacing and the close one is
  written beside it (`testudo_spacing`). No released M2EX reads that yet; with the others nothing changes.
- Testudo: what it is worth and the AI's use of it are set in a box *For the whole mod*, over the units, with both walls'
  numbers in it (Siu, Discord). Extra morale, the bonus and the fear now go to every testudo of the mod on Install too.
  Not tried in a battle.
- Keyframe editor: *Paste only: Right arm* (149r). The copied pose is kept when another action is opened.
- Keyframe editor: *Original keys* (149s), the action's own keys as hollow marks on the timeline.
- The server's log says why a request was refused, not only its number.
- Building editor, four suggestions by hyruleanknight: a recruit rate typed as turns, a price typed as it is after a
  discount, another building read beside this one, and the units a bonus goes to with why the others get nothing.
- Strat models: a character playing an animation, in the viewer and on the 3D map, has its joints where the game has them.
  The arms stood off the body before and the feet were under the ground (Makanyane's question on Discord).
- Strat models: the viewer paints a character in the sheet its `descr_model_strat.txt` entry gives it, with a picker where its
  factions differ. It took the name in the `.cas` before, which half of DaC's figures have from the model they were made of.
- Add a Faction puts the faction in the campaign too: a town, picked in the dialog, with its leader in it, an heir beside it and an
  army each. Without one the dialog says it is in custom battles only (Espartan's Jerusalem).
- A garrison written in a town's own block (`garrisoned_army`) is read: Add a Faction takes the old owner's out, and the faction
  audit's *Starting armies* counts it and swaps it. Before, an added faction kept regiments it does not own (Novgorod, a test).
  A campaign brought from another mod has its garrisons' units checked like its armies'.
- Unit Transfer: a unit's third weapon (`stat_ter`) brings its ammunition along. Crusades' bombard left `grape_shot` behind, and a
  mod that had it did not start. A mod that already took one needs the unit brought again, or the projectile.
- Unit Transfer, out of a mod that keeps its files packed (the Kingdoms campaigns): a siege engine brings the textures baked into its
  mesh, and a sprite that has to take a new name brings its sheets. The engine stood there black and the unit was not drawn from far
  away (Espartan's Jerusalem). An engine the mod already has gets the textures it lacks when a unit with it is brought again; a sprite
  an earlier transfer left without sheets does not.
- Building editor: *⇅* puts a capability on the tiers above and links it, *New ones on the higher tiers too* does it for each
  one added (hyruleanknight, Discord).
- Battle settlements: a faction given another's towns gets its wall textures and campaign map models too (napoleon6978, Discord).
  Not seen in the game here; he had done the same by hand in M2EX.
- Rome: a battle model is drawn at the size its own `scale` line gives it. Only `barb_berserker` differs from his skeleton.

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
